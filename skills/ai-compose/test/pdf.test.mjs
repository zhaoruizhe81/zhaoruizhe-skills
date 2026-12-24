import test from 'node:test'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { inflateSync } from 'node:zlib'
import { createDocument, readAiBytes, saveAiFile } from 'ai-file'
import fontkit from '@pdf-lib/fontkit'
import { PDFDocument, PDFName } from 'pdf-lib'
import { FONT, readFontFace, fontMetrics, sha } from '../lib/resources.mjs'
import { prepareFonts, pdfBytes } from '../lib/pdf.mjs'

const board = { name: '正面', width: 320, height: 200 }
const base = id => ({ id, name: id, visible: true, locked: false })
const layer = (id, children) => ({ ...base(id), children })
const group = (id, children) => ({ ...layer(id, children), type: 'group' })
const sceneOf = (...children) => ({ board, layers: [layer('图形', children)], warnings: [] })
const point = { x: 14, y: 90, font: FONT, size: 22 }
const text = (id, text, options) => ({ ...base(id), ...point, type: 'text', text, rotate: 0, fill: '#000000', ...options })
const rect = (id, fill, x, w) => ({ ...base(id), type: 'path', fill, stroke: null,
  commands: [['M', x, 20], ['L', x + w, 20], ['L', x + w, 180], ['L', x, 180], ['Z']] })

function poppler(command, args, input) {
  const result = spawnSync(command, args, { input })
  if (result.error) throw result.error
  assert.equal(result.status, 0, result.stderr.toString())
  assert.equal(result.stderr.length, 0, result.stderr.toString())
  return result.stdout
}

function render(input) {
  const ppm = poppler('pdftoppm', ['-r', '72', '-singlefile', '-'], input)
  const header = Buffer.from('P6\n320 200\n255\n')
  assert.deepEqual(ppm.subarray(0, header.length), header)
  const pixels = ppm.subarray(header.length)
  assert.equal(pixels.length, board.width * board.height * 3)
  return pixels
}

async function pageData(bytes) {
  const pdf = await PDFDocument.load(bytes, { updateMetadata: false })
  const page = pdf.getPage(0).node
  const contents = page.Contents()?.asArray().map(ref =>
    inflateSync(pdf.context.lookup(ref).getContents()).toString('latin1')).join('\n') ?? ''
  return { contents, resources: page.Resources().toString(), privateData: page.has(PDFName.of('PieceInfo')),
    modified: page.lookup(PDFName.of('LastModified'))?.toString() }
}

test('纯图形无须加载字体，缺失文件和错误字体名定位到文字对象', () => {
  const old = process.env.AI_FONT
  try {
    process.env.AI_FONT = `${import.meta.filename}/missing.otf`
    assert.equal(prepareFonts(sceneOf(rect('蓝', '#0000FF', 10, 100))), null)
    assert.throws(() => prepareFonts(sceneOf(text('标题', '山海'))), /标题\.font.*AI_FONT.*missing\.otf/)
    assert.throws(() => prepareFonts(sceneOf(text('副题', '山海', { font: 'Other' }))), /副题\.font.*SourceHanSansCN/)
  } finally {
    if (old === undefined) delete process.env.AI_FONT
    else process.env.AI_FONT = old
  }
})

test('字体声明限制嵌入或子集化时预检失败', t => {
  const fsType = {}
  t.mock.method(fontkit, 'create', () => ({ postscriptName: point.font, 'OS/2': { fsType } }))
  for (const flag of ['noEmbedding', 'noSubsetting', 'viewOnly', 'bitmapOnly']) {
    fsType[flag] = true
    assert.throws(() => prepareFonts(sceneOf(text('标题', '山海'))), /标题\.font.*嵌入权限/)
    delete fsType[flag]
  }
})

test('逐字布局与 M1 一致，隐藏子组同样预检，旋转后越界只警告一次', () => {
  const title = text('标题', '山海 2026')
  const second = text('副题', 'office', { size: 11 })
  const rotated = text('旋转', '山海', { x: 100, y: 170, rotate: 90 })
  const scene = sceneOf(title, rotated, { ...group('隐藏', [second]), visible: false })
  const font = prepareFonts(scene)
  const { face } = readFontFace()
  const { glyphs, positions } = face.layout(title.text, { kern: false })
  let offset = 0
  assert.deepEqual(title.glyphs, glyphs.map(({ id }, i) => {
    const glyph = { id, x: offset, advance: positions[i].xAdvance * (point.size / face.unitsPerEm) }
    offset += glyph.advance
    return glyph
  }))
  assert.deepEqual(title.metrics, fontMetrics(face, point.size))
  assert.equal(second.glyphs.length, 6)
  assert.equal(second.metrics.ascent, title.metrics.ascent / 2)
  assert.equal(second.metrics.spaceAdvance, title.metrics.spaceAdvance / 2)
  assert.equal(font.info.sha256, sha(font.bytes))
  assert.deepEqual(Object.keys(font.info).sort(), ['flags', 'name', 'sha256', 'version'])
  assert.equal(font.info.flags.noSubsetting, false)
  assert.equal(font.info.version, title.metrics.version)
  prepareFonts(scene)
  assert.equal(scene.warnings.length, 1)
  assert.match(scene.warnings[0], /旋转\.text.*超出画板/)
  second.text = '山\u0378'
  assert.throws(() => prepareFonts(scene), /副题\.text\[1\].*缺字.*U\+0378/)
  second.text = '𠀀'
  assert.throws(() => prepareFonts(scene), /副题\.text.*BMP/)
})

test('图层和组从底部绘制，锁定不影响显示，开放三次曲线无回边', async () => {
  const curve = { ...base('曲线'), type: 'path', fill: null, stroke: { width: 6, color: '#FFFF00' },
    commands: [['M', 40, 140], ['C', 40, 60, 240, 60, 240, 140]] }
  const top = { ...rect('红', '#FF0000', 60, 80), stroke: { width: 6, color: '#000000' } }
  const scene = sceneOf({ ...rect('隐藏路径', '#000000', 0, 320), visible: false }, curve,
    group('外组', [group('内组', [top]), rect('绿', '#00FF00', 100, 100)]))
  scene.layers.unshift({ ...layer('隐藏图层', [rect('挡板', '#FF00FF', 0, 320)]), visible: false })
  scene.layers.push({ ...layer('锁定', [rect('蓝', '#003380', 20, 280)]), locked: true })
  const input = await pdfBytes(scene, null, null)
  const { contents } = await pageData(input)
  assert.match(contents, /6 w\n40 60 m\n40 140 240 140 240 60 c\nS/)
  assert.equal(contents.match(/^h$/gm).length, 3)
  assert.doesNotMatch(contents, /\bBT\b|\bTf\b/)
  const pixels = render(input)
  function pixel(x, y, color) {
    const start = 3 * (y * board.width + x)
    assert.equal(pixels.subarray(start, start + 3).toString('hex'), color, `(${x},${y})`)
  }
  pixel(10, 40, 'ffffff')
  pixel(30, 40, '003380')
  pixel(60, 40, '000000')
  pixel(110, 40, 'ff0000')
  pixel(160, 40, '00ff00')
  pixel(140, 80, 'ffff00')
  pixel(160, 140, '00ff00')
})

test('隐藏文字保留原生布局，PDF 空页不含字体或文字', async () => {
  const label = text('隐藏标题', '不可见')
  const scene = sceneOf({ ...group('隐藏', [label]), visible: false })
  const input = await pdfBytes(scene, prepareFonts(scene), null)
  assert.equal(label.glyphs.length, 3)
  assert.doesNotMatch(Buffer.from(input).toString('latin1'), /SourceHanSans|\/ToUnicode/)
  assert.equal((await pageData(input)).contents, '')
  assert.ok(render(input).every(value => value === 255))
})

test('共用一个 CFF 子集，基线顺时针旋转，纯 PDF 与 AI 的资源、画面和文本一致', async () => {
  const scene = sceneOf(text('混排', '山海，City 2028！', { y: 50, fill: '#FF0000' }),
    text('英文', 'office 2026', { size: 16 }), text('竖排', '山海', { x: 260, y: 110, rotate: 90, fill: '#0000FF' }),
    { ...group('隐藏', [text('密文', '不可见')]), visible: false })
  const font = prepareFonts(scene)
  const native = saveAiFile(createDocument({ artboards: [board], layerName: '仅保留私有字典' }))
  const expected = await pdfBytes(scene, font, null)
  const actual = await pdfBytes(scene, font, native)
  assert.ok(actual instanceof Uint8Array)
  assert.deepEqual(actual, await pdfBytes(scene, font, native))
  assert.deepEqual(readAiBytes(actual).container.stream, readAiBytes(native).container.stream)
  const pure = await pageData(expected)
  const ai = await pageData(actual)
  const source = await PDFDocument.load(native, { updateMetadata: false })
  assert.equal(ai.modified, source.getPage(0).node.lookup(PDFName.of('LastModified')).toString())
  assert.ok(ai.privateData && ai.modified)
  assert.ok(!pure.privateData && !pure.modified)
  assert.equal(ai.contents, pure.contents)
  assert.equal(ai.resources, pure.resources)
  assert.match(ai.contents, /0 -1 1 0 260 90 Tm/)
  assert.equal(ai.contents.match(/\bTj\b/g).length, 3)
  const fonts = poppler('pdffonts', ['-'], actual).toString().trim().split('\n').slice(2)
  assert.equal(fonts.length, 1)
  assert.match(fonts[0], /^[A-Z]{6}\+SourceHanSansCN-Regular\s+CID Type 0C\s+Identity-H\s+yes\s+yes\s+yes/)
  const extracted = poppler('pdftotext', ['-raw', '-', '-'], actual).toString()
  assert.match(extracted, /山海，City 2028！/)
  assert.match(extracted, /office 2026/)
  assert.doesNotMatch(extracted, /不可见/)
  const pixels = render(actual)
  assert.deepEqual(pixels, render(expected))
  const blue = [], red = []
  for (let i = 0; i < pixels.length; i += 3) {
    if (pixels[i + 2] === 255 && pixels[i] < 100) blue.push([i / 3 % board.width, Math.floor(i / 3 / board.width)])
    if (pixels[i] === 255 && pixels[i + 2] < 100) red.push(i / 3 % board.width)
  }
  const title = scene.layers[0].children[0]
  for (const [i, glyph] of title.glyphs.entries()) {
    if (title.text[i] === ' ') continue
    const left = title.x + glyph.x
    assert.ok(red.some(x => x >= left && x < left + glyph.advance), `未渲染 ${title.text[i]}`)
  }
  assert.ok(blue.length > 50)
  assert.ok(blue.every(([x, y]) => x >= 255 && x < 285 && y >= 110 && y < 154))
  assert.ok(blue.some(([, y]) => y >= 132))
})
