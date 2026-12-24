import test from 'node:test'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { existsSync, readFileSync } from 'node:fs'
import { delimiter, dirname, join } from 'node:path'
import { inflateSync } from 'node:zlib'
import { readAiBytes, textToArt } from 'ai-file'
import { PDFDocument } from 'pdf-lib'
import { normalize } from '../lib/manifest.mjs'
import { nativeBytes } from '../lib/native.mjs'
import { pdfBytes } from '../lib/pdf.mjs'
import { FONT, defaultFontPath, readFontFace } from '../lib/resources.mjs'
import { embedFonts, expandText, fonts, knownFont, prepareFonts } from '../lib/typography.mjs'

const bold = 'SourceHanSansCN-Bold', mono = 'UbuntuMono-Regular'
const configured = (process.env.AI_FONTS || '').split(delimiter)
const locate = file => configured.find(path => path.endsWith(file)) ?? join(dirname(defaultFontPath()), file)
const boldPath = locate(`${bold}.otf`), monoPath = locate(`${mono}.ttf`)
const sample = name => JSON.parse(readFileSync(new URL(`../examples/${name}.json`, import.meta.url)))
const input = node => ({ version: 1, board: { name: '手记', width: 300, height: 200 }, layers: [
  { id: 'copy', name: '文字', children: [{ type: 'text', id: 'note', x: 100, y: 40, size: 20, ...node }] },
] })
const first = doc => doc.layers[0].children[0]
const expand = node => first(expandText(input(node)))

function useExtras(t, ...paths) {
  const old = process.env.AI_FONTS
  process.env.AI_FONTS = paths.join(delimiter)
  t.after(() => {
    if (old === undefined) delete process.env.AI_FONTS
    else process.env.AI_FONTS = old
  })
}

function poppler(command, args, input) {
  const proc = spawnSync(command, args, { input, encoding: 'utf8' })
  if (proc.error) throw proc.error
  assert.equal(proc.status, 0, proc.stderr)
  assert.equal(proc.stderr, '')
  return proc.stdout
}

test('v1 清单不变，缺失文件可诊断，未配置的字体不替换', t => {
  useExtras(t, join(import.meta.dirname, 'missing.otf'))
  for (const name of ['minimal', 'title']) {
    const doc = sample(name)
    assert.deepEqual(expandText(doc), doc)
  }
  const [regular, missing] = fonts()
  assert.equal(regular.postScriptName, FONT)
  assert.ok(regular.available && regular.version && regular.coverage.han > 10000)
  assert.equal(regular.flags.noSubsetting, false)
  assert.equal(missing.available, false)
  assert.match(missing.error, /missing\.otf/)
  assert.equal(knownFont(bold), false)
  assert.throws(() => expand({ runs: [{ text: '山', font: bold }] }), /note\.runs\[0\]\.font.*AI_FONTS.*missing\.otf/)
  assert.throws(() => expand({ text: '海', weight: 700 }), /note\.weight.*700/)
})

test('多行基线保留空行和原 ID，局部居中后只施加一次父级变换', () => {
  const draft = input({ name: '页眉', visible: false, locked: true, text: '山海\r\n\n潮', align: 'center',
    leading: 32, tracking: 50, transform: { scale: 2, rotate: 90, origin: [100, 40] } })
  const before = structuredClone(draft)
  const block = first(expandText(draft))
  assert.deepEqual(draft, before)
  assert.deepEqual([block.id, block.name, block.type, block.visible, block.locked], ['note', '页眉', 'group', false, true])
  assert.deepEqual(block.children.map(n => [n.id, n.text, n.x, n.y]), [
    ['note~L1R1', '山海', 79.5, 40], ['note~L3R1', '潮', 90, 104],
  ])
  const scene = normalize(expandText(draft))
  prepareFonts(scene)
  const [a, b] = first(scene).children
  assert.deepEqual([a.x, a.y, a.size, a.rotate, a.tracking, a.glyphs[1].x], [100, -1, 40, 90, 50, 42])
  assert.deepEqual([b.x, b.y], [-28, 20])
  const { text } = readAiBytes(nativeBytes(scene)).document
  const story = text.stories.find(s => s.text === '山海\r')
  assert.equal(story.chars[0].style.tracking, 50)
  assert.deepEqual(story.lines[0].positions.slice(0, 3), [0, 42, 82])
  const [line] = story.lines
  assert.deepEqual(textToArt(text, text.frames[line.frameId], line.x, line.y), [100, 1])
})

test('区域换行保留所有字符，精确容纳、右对齐、英数和标点均可重复排版', () => {
  const note = { text: '山海之间，潮', x: 0, width: 80, align: 'right', leading: 24 }
  const group = expand(note)
  assert.deepEqual(group.children.map(n => [n.text, n.x, n.y]), [['山海之', 20, 40], ['间，潮', 20, 64]])
  assert.deepEqual(expand(note), group)
  assert.equal(expand({ ...note, text: '山海之间' }).x, 0)
  assert.equal(expand({ text: '山海', tracking: -50, width: 39 }).type, 'text')
  const text = '山海，City 2027！'
  for (const width of [24, 48, 60]) {
    const rows = expand({ text, width, size: 12 }).children
    assert.equal(rows.map(row => row.text).join(''), text)
  }
  const long = expand({ text: '海'.repeat(4096), width: 2000 })
  assert.equal(long.children.length, 41)
  assert.equal(long.children.at(-1).text.length, 96)
})

test('样式段编辑后重排，插入换行不沿用原来的字形、范围或位置', () => {
  const draft = input({ leading: 30, runs: [{ text: '山' }, { text: '潮', size: 12, fill: '#bf4031' }] })
  const build = () => {
    const scene = normalize(expandText(draft))
    prepareFonts(scene)
    return readAiBytes(nativeBytes(scene)).document.text.stories.toReversed()
  }
  const [initial, next] = build()
  const [base] = first(draft).runs
  base.text = '海'
  assert.notDeepEqual(build()[0].lines[0].glyphIds, initial.lines[0].glyphIds)
  base.text = '山海\n'
  const [changed, moved] = build()
  assert.equal(changed.chars[0].length, 3)
  assert.equal(moved.text, '潮\r')
  assert.equal(moved.lines[0].x, next.lines[0].x - 20)
  assert.equal(moved.lines[0].y, next.lines[0].y + 30)
  assert.deepEqual(moved.chars[0].style, next.chars[0].style)
  base.text = '山'
  assert.deepEqual(build()[1].lines[0].positions, next.lines[0].positions)
})

test('禁止截断、漏字、未知样式、无效间距或超预算文字', () => {
  for (const [node, error] of [
    [{ width: 19 }, /note\.width.*山/], [{ height: 29, leading: 30 }, /note\.height.*第 2 行/],
    [{ maxLines: 1 }, /note\.maxLines.*第 2 行/], [{ leading: 0 }, /note\.leading/],
    [{ tracking: 0.1 }, /note\.tracking/], [{ align: 'end' }, /note\.align/],
    [{ runs: [{ text: '海' }] }, /二选一/], [{ text: '海'.repeat(4097), width: 200 }, /4096/],
    [{ text: undefined, runs: [{ text: '山', colr: '#eeeeee' }] }, /runs\[0\]\.colr/],
    [{ text: undefined, runs: [{ text: '山\u0378' }] }, /runs\[0\]\.text\[1\].*U\+0378/],
    [{ text: '山\n𠀀' }, /BMP/], [{ text: '山\n\n', maxLines: 2 }, /第 3 行/],
  ]) assert.throws(() => expand({ text: '山\n海', ...node }), error)
})

test('预检和子集分别按 CFF FDSelect 的真实边界取字典', async () => {
  const { face } = readFontFace()
  const scene = normalize(input({ text: '山 · 海，A · B' }))
  const pdf = await PDFDocument.create()
  const embedded = await embedFonts(pdf, pdf.addPage(), prepareFonts(scene), [first(scene)])
  for (const cff of [face['CFF '], embedded.get(FONT).subset.embedder.subset.cff]) {
    const { ranges, sentinel } = cff.topDict.FDSelect
    for (const [i, { first, fd }] of ranges.entries()) {
      assert.equal(cff.fdForGlyph(first), fd)
      assert.equal(cff.fdForGlyph((ranges[i + 1]?.first ?? sentinel) - 1), fd)
    }
  }
})

test('示例中两种 CFF 字体各有一个 Txt2 资源与可提取 PDF 子集', {
  skip: !existsSync(boldPath) && `请配置 ${bold}.otf`,
}, async t => {
  useExtras(t, boldPath)
  assert.equal(knownFont(bold), true)
  const scene = normalize(expandText(sample('typography')))
  const font = prepareFonts(scene)
  assert.deepEqual(scene.warnings, [])
  assert.deepEqual(font.infos.map(f => f.name), [FONT, bold])
  const bytes = await pdfBytes(scene, font, nativeBytes(scene))
  const { document: doc } = readAiBytes(bytes)
  assert.deepEqual(doc.warnings, [])
  assert.deepEqual(doc.header.documentFonts, [FONT, bold])
  assert.deepEqual(doc.text.fonts.map(f => f.postScriptName), [FONT, bold])
  const stories = doc.text.stories
  const story = value => stories.find(s => s.text === `${value}\r`)
  assert.equal(story('潮水').chars[0].style.fontIndex, 1)
  assert.equal(story('退去之后').chars[0].style.fontIndex, 0)
  assert.equal(story('  06:10').chars[0].style.size, 17)
  assert.equal(story('FIELD NOTES   /   07').chars[0].style.tracking, 140)
  const names = poppler('pdffonts', ['-'], bytes).trim().split('\n').slice(2)
  assert.equal(names.length, 2)
  for (const name of [FONT, bold]) assert.ok(names.some(line => line.includes(`+${name} `) && /CID Type 0C.*yes\s+yes\s+yes/.test(line)))
  const text = poppler('pdftotext', ['-layout', '-', '-'], bytes).replace(/\s/g, '')
  assert.match(text, /潮水退去之后06:10/)
  assert.match(text, /水底的白沙忽然动了。一只寄居蟹/)
  const pdf = await PDFDocument.load(bytes)
  const content = pdf.getPage(0).node.Contents().asArray().map(ref =>
    inflateSync(pdf.context.lookup(ref).getContents()).toString('latin1')).join('\n')
  assert.match(content, /1\.4 Tc\n[^\n]+ Tm\n[^\n]+ Tj\n0 Tc/)
})

test('静态 TrueType 单独生成时不加载默认字体，缺字定位到样式段', {
  skip: !existsSync(monoPath) && `请配置 ${mono}.ttf`,
}, async t => {
  useExtras(t, monoPath)
  const original = process.env.AI_FONT
  process.env.AI_FONT = join(import.meta.dirname, 'missing.otf')
  t.after(() => {
    if (original === undefined) delete process.env.AI_FONT
    else process.env.AI_FONT = original
  })
  assert.throws(() => expand({ runs: [{ text: 'A山', font: mono }] }), /note\.runs\[0\].*UbuntuMono.*U\+5C71/)
  const scene = normalize(expandText(input({ text: 'Café 2027!', tracking: 40, font: mono })))
  const font = prepareFonts(scene)
  const bytes = await pdfBytes(scene, font, nativeBytes(scene))
  assert.equal(readAiBytes(bytes).document.text.fonts[0].fontType, 1)
  assert.match(poppler('pdffonts', ['-'], bytes), /\+UbuntuMono-Regular\s+CID TrueType.*yes\s+yes\s+yes/)
  assert.equal(poppler('pdftotext', ['-raw', '-', '-'], bytes).trim(), 'Café 2027!')
})
