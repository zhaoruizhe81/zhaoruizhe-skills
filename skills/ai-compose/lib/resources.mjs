import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { homedir } from 'node:os'
import { createHash } from 'node:crypto'
import { join } from 'node:path'
import { inflateSync } from 'node:zlib'
import fontkit from '@pdf-lib/fontkit'
import { PDFDocument, PDFName, PDFObjectCopier } from 'pdf-lib'

export const FONT = 'SourceHanSansCN-Regular'
export const sha = bytes => createHash('sha256').update(bytes).digest('hex')

export async function copyPrivateData(pdf, page, bytes) {
  const src = await PDFDocument.load(bytes, { updateMetadata: false })
  assert.equal(src.getPageCount(), 1, '需要单页 AI 文件')
  const copier = PDFObjectCopier.for(src.context, pdf.context)
  for (const name of ['PieceInfo', 'LastModified']) {
    const key = PDFName.of(name)
    const value = src.getPage(0).node.get(key)
    assert.ok(value, `AI 页面缺少 ${name}`)
    page.node.set(key, copier.copy(value))
  }
}

export function readFontFace(path = process.env.AI_FONT || join(homedir(), 'Library/Fonts/SourceHanSansCN-Regular.otf')) {
  const bytes = readFileSync(path)
  const face = fontkit.create(bytes)
  assert.equal(face.postscriptName, FONT, `请用 AI_FONT 指定 ${FONT} 的 OTF 文件`)
  const flags = face['OS/2'].fsType
  assert.ok(!flags.noEmbedding && !flags.noSubsetting && !flags.bitmapOnly && !flags.viewOnly, '嵌入权限不符')
  const info = { name: face.postscriptName, version: face.version, sha256: sha(bytes), flags }
  return { bytes, face, info }
}

export function fontMetrics(face, size) {
  const scale = size / face.unitsPerEm
  const space = face.glyphForCodePoint(32)
  return { spaceId: space.id, spaceAdvance: space.advanceWidth * scale,
    ascent: face.ascent * scale, descent: -face.descent * scale, version: face.version, fontType: 0 }
}

// fontkit 1.1.1 将重访的字形错误归到最后一个字典。让同字典的字形在
// 子集内连续排列（.notdef 已占首位），正文继续按原来的顺序编码。
function prepareSubset(embedded, glyphs) {
  const { subset } = embedded.embedder
  assert.deepEqual(subset.glyphs, [0])
  const fd = id => subset.cff.fdForGlyph(id)
  const groups = new Map([[fd(0), new Set()]])
  for (const { id } of glyphs) {
    const key = fd(id)
    assert.ok(Number.isInteger(key))
    if (!groups.has(key)) groups.set(key, new Set())
    groups.get(key).add(id)
  }
  for (const ids of groups.values()) for (const id of ids) subset.includeGlyph(id)
}

// @pdf-lib/fontkit 1.1.1 在 CFF1 头的 offSize 写入表长度的低字节。
// 保留子集数据，仅将非法偏移宽度修正为 CFF 允许的最大值。
export async function normalizeCff(pdf) {
  await pdf.flush()
  const streams = pdf.context.enumerateIndirectObjects().filter(([, obj]) =>
    obj.dict?.get(PDFName.of('Subtype'))?.toString() === '/CIDFontType0C')
  assert.equal(streams.length, 1)
  const [[ref, stream]] = streams
  const data = inflateSync(stream.getContents())
  assert.equal(data[0], 1)
  assert.equal(data[2], 4)
  if (data[3] < 1 || data[3] > 4) {
    data[3] = 4
    pdf.context.assign(ref, pdf.context.flateStream(data, { Subtype: 'CIDFontType0C' }))
  }
}

export async function embedSubset(pdf, font, glyphs, seed, features = { kern: false }) {
  pdf.registerFontkit(fontkit)
  const tag = [...Buffer.from(sha(seed).slice(0, 12), 'hex')].map(b => String.fromCharCode(65 + b % 26)).join('')
  const embedded = await pdf.embedFont(font.bytes, { subset: true, features, customName: `${tag}+${font.info.name}` })
  prepareSubset(embedded, glyphs)
  return embedded
}
