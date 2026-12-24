import test from 'node:test'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { existsSync, readFileSync } from 'node:fs'
import { mkdtemp, readdir, readFile, rm, symlink, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { inflateSync } from 'node:zlib'
import { PDFDocument, PDFName } from 'pdf-lib'
import { normalize } from '../lib/manifest.mjs'
import { prepareFonts } from '../lib/pdf.mjs'
import { exportPrint } from '../lib/print.mjs'
import { compile } from '../lib/scene.mjs'
import { sha } from '../lib/resources.mjs'

const profile = process.env.AI_PRINT_TEST_ICC || '/System/Library/ColorSync/Profiles/Generic CMYK Profile.icc'
const arial = '/System/Library/Fonts/Supplemental/Arial.ttf'
const example = name => JSON.parse(readFileSync(new URL(`../examples/${name}.json`, import.meta.url)))
const inks = example('print')
const key = PDFName.of
const contents = (pdf, page = 0) => pdf.getPage(page).node.Contents().asArray().map(ref =>
  inflateSync(pdf.context.lookup(ref).getContents()).toString('latin1')).join('\n')

async function directory(t) {
  const dir = await mkdtemp(join(tmpdir(), 'aiq-print-'))
  t.after(() => rm(dir, { recursive: true, force: true }))
  return dir
}

async function checked(scene, options) {
  const report = await exportPrint(scene, options)
  const bytes = await readFile(options.output)
  assert.equal(report.sha256, sha(bytes))
  assert.equal(report.bytes, bytes.length)
  assert.equal(report.press, 'untested')
  execFileSync('qpdf', ['--check', options.output])
  const pdf = await PDFDocument.load(bytes, { updateMetadata: false })
  assert.equal(report.pages, pdf.getPageCount())
  assert.doesNotMatch(bytes.toString('latin1'), /\/Subtype\s*\/Image\b|\/PieceInfo\b/)
  return { pdf, report, stream: contents(pdf) }
}

function render(file, page, width, height, dpi = 72) {
  const data = execFileSync('pdftoppm', ['-singlefile', '-f', String(page), '-r', String(dpi), file], { maxBuffer: 8 << 20 })
  const header = `P6\n${width} ${height}\n255\n`
  assert.equal(data.subarray(0, header.length).toString(), header)
  assert.equal(data.length, header.length + width * height * 3)
  return data.subarray(header.length)
}

test('海报使用显式 CMYK 和同一专色的两档网点，隐藏对象不进入印刷内容', async t => {
  const scene = normalize(example('poster'))
  prepareFonts(scene)
  scene.layers.unshift({ visible: false, children: [{ id: 'hidden', type: 'image' }] })
  const output = join(await directory(t), 'poster.pdf')
  const { pdf, stream, report } = await checked(scene, { output, inks, bleed: 8.5 })
  assert.equal(report.colorSpace, 'CMYK')
  assert.deepEqual(report.spots, ['Coast Orange'])
  const page = pdf.getPage(0)
  assert.deepEqual(page.getMediaBox(), { x: 0, y: 0, width: 737, height: 497 })
  assert.deepEqual(page.getBleedBox(), page.getMediaBox())
  assert.deepEqual(page.getTrimBox(), { x: 8.5, y: 8.5, width: 720, height: 480 })
  assert.match(stream, /0\.87 0\.4 0\.45 0\.5 k/)
  assert.match(stream, /0\.87 0\.4 0\.45 0\.5 K/)
  assert.doesNotMatch(stream, /\b(?:RG|rg)\b/)
  assert.match(stream, /\/Ink1 cs 1 scn/)
  assert.match(stream, /\/Ink1 CS 0\.72 SCN/)
  const space = page.node.Resources().lookup(key('ColorSpace')).lookup(key('Ink1'))
  assert.equal(space.lookup(0).toString(), '/Separation')
  assert.equal(space.lookup(1).decodeText(), 'Coast Orange')
  assert.equal(space.lookup(2).toString(), '/DeviceCMYK')
  const fn = space.lookup(3)
  assert.equal(fn.lookup(key('FunctionType')).asNumber(), 2)
  assert.deepEqual(fn.lookup(key('C1')).asArray().map(v => v.asNumber()), [0, 0.8, 0.95, 0])
  const pixels = render(output, 1, 737, 497)
  const i = (187 * 737 + 564) * 3
  assert.ok(pixels[i] > pixels[i + 1] + 70, '专色日轮在替代色预览中应偏红')
})

test('CLI 导出完整海报，思源黑体 FDSelect 区间首字形「·」在原版和转曲版均可见', async t => {
  const dir = await directory(t)
  for (const outline of [true, false]) {
    const output = join(dir, outline ? 'test-print.pdf' : 'live.pdf')
    const report = JSON.parse(execFileSync(process.execPath, ['bin/aiq.mjs', 'export', 'examples/poster.json',
      '-o', output, '--inks', 'examples/print.json', ...(outline ? ['--outline'] : []), '--bleed', '9'],
    { cwd: new URL('../', import.meta.url) }))
    assert.equal(report.outline, outline)
    execFileSync('qpdf', ['--check', output])
    const pixels = render(output, 1, 1476, 996, 144)
    // 海报的“青岚湾 · 潮汐草坪”在深色底上，点心应为纸色，两侧应为底色。
    const red = x => pixels[(846 * 1476 + x) * 3]
    assert.ok(red(753) > 180 && red(744) < 100 && red(763) < 100)
    if (outline) {
      assert.equal(execFileSync('pdffonts', [output]).toString().trim().split('\n').length, 2)
      const pdf = await PDFDocument.load(await readFile(output))
      assert.doesNotMatch(contents(pdf), /NaN|Infinity|\bBT\b/)
    }
  }
})

test('两画板偏移与出血实测，保留 RGB 时明确标记', async t => {
  const scene = normalize(example('minimal'))
  scene.boards = [{ name: '左', x: 100, y: 60, width: 40, height: 40 },
    { name: '右', x: 210, y: 95, width: 20, height: 32 }]
  const output = join(await directory(t), 'boards.pdf')
  const { report, pdf } = await checked(scene, { output, bleed: 2 })
  assert.equal(report.pages, 2)
  assert.equal(report.colorSpace, 'RGB')
  assert.match(report.warnings.join(' '), /RGB/)
  assert.deepEqual(pdf.getPage(1).getTrimBox(), { x: 2, y: 2, width: 20, height: 32 })
  assert.equal(render(output, 1, 44, 44).subarray(0, 3).toString('hex'), 'ef4822')
  assert.ok(render(output, 2, 24, 36).every(n => n === 255))
})

test('复合路径内孔保留，偶奇填充、线帽、连接、虚线以及偏移写入 PDF', async t => {
  const scene = normalize(example('minimal'))
  const path = scene.layers[0].children[0]
  path.subpaths = [path.commands, [['M', 110, 70], ['L', 130, 70], ['L', 130, 90], ['L', 110, 90], ['Z']]]
  path.fillRule = 'evenodd'
  path.stroke = { color: '#000000', width: 2, cap: 'round', join: 'bevel', dash: [5, 2], dashOffset: 1 }
  const output = join(await directory(t), 'hole.pdf')
  const { stream } = await checked(scene, { output, inks })
  assert.match(stream, /1 J\n2 j\n\[5 2\] 1 d/)
  assert.match(stream, /\nB\*\n/)
  const image = render(output, 1, 240, 160)
  const i = (80 * 240 + 120) * 3
  assert.equal(image.subarray(i, i + 3).toString('hex'), 'ffffff')
  assert.notEqual(image.subarray(i + 90, i + 93).toString('hex'), 'ffffff')
})

test('转曲中文、空格、旋转和字距。原版有可提取文字，副本无字体，两版轮廓接近', async t => {
  const scene = normalize(example('title'))
  const label = scene.layers[0].children[0]
  label.rotate = 13
  label.y = 65
  prepareFonts(scene)
  for (const g of label.glyphs.slice(1)) g.x += 18
  const snapshot = JSON.stringify(scene)
  const dir = await directory(t), live = join(dir, 'live.pdf'), curves = join(dir, 'curves.pdf')
  const original = await checked(scene, { output: live, inks, outline: false })
  const copy = await checked(scene, { output: curves, inks, outline: true })
  assert.equal(JSON.stringify(scene), snapshot)
  assert.equal(sha(await readFile(live)), original.report.sha256)
  assert.match(original.stream, /1 0 0 1 40 0 Tm/)
  assert.match(copy.stream, /0\.022 0 0 0\.022 40 0 cm/)
  assert.match(copy.stream, / c\nh/)
  assert.doesNotMatch(copy.stream, /\b(?:BT|Tf|Tj|TJ)\b/)
  assert.equal(copy.pdf.getPage(0).node.Resources().has(key('Font')), false)
  const extract = file => execFileSync('pdftotext', ['-raw', file, '-'], { encoding: 'utf8' }).replace(/\s/g, '')
  assert.equal(extract(live), '山海2026')
  assert.equal(extract(curves), '')
  assert.match(execFileSync('pdffonts', [live]).toString(), /SourceHanSansCN-Regular.*yes\s+yes\s+yes/)
  assert.equal(execFileSync('pdffonts', [curves]).toString().trim().split('\n').length, 2)
  const a = render(live, 1, 960, 640, 288), b = render(curves, 1, 960, 640, 288)
  let dark = 0, delta = 0
  for (let i = 0; i < a.length; i++) {
    dark += 255 - a[i]
    delta += Math.abs(a[i] - b[i])
  }
  assert.ok(dark > 1e6 && delta / dark < 0.16, `轮廓差异 ${delta / dark}`)
  t.diagnostic(`288 dpi，两版像素绝对差之和 / 原版总暗度 = ${(delta / dark).toFixed(4)}`)
})

test('混排静态 CFF 和 TrueType，第二页引用正确字体，转曲保留二次曲线的内孔', {
  skip: !existsSync(arial) && '本机缺少 Arial.ttf',
}, async t => {
  const old = process.env.AI_FONTS
  process.env.AI_FONTS = arial
  t.after(() => {
    if (old === undefined) delete process.env.AI_FONTS
    else process.env.AI_FONTS = old
  })
  const input = example('title')
  input.boards = [input.board, { name: '副页', width: 100, height: 100 }]
  delete input.board
  input.layers[0].children.push({ type: 'text', id: 'latin', font: 'ArialMT', text: 'O', size: 80, x: 20, y: 80, boardIndex: 1 })
  const dir = await directory(t)
  const scene = await compile(input, dir)
  prepareFonts(scene)
  for (const outline of [false, true]) {
    const output = join(dir, `${outline}.pdf`)
    const { pdf, stream } = await checked(scene, { output, inks, outline })
    if (!outline) assert.equal(pdf.getPage(1).node.Resources().lookup(key('Font')).keys().length, 2)
    else assert.doesNotMatch(stream, /\bBT\b/)
    const image = render(output, 2, 100, 100)
    const row = image.subarray(50 * 300, 51 * 300)
    assert.ok(row.subarray(60, 120).some(n => n < 100))
    assert.ok(row.subarray(135, 165).every(n => n === 255))
    assert.ok(row.subarray(180, 240).some(n => n < 100))
  }
})

test('真实 CMYK ICC 嵌入 OutputIntent，解压后字节与源文件一致', {
  skip: !existsSync(profile) && !process.env.AI_PRINT_TEST_ICC && '可设置 AI_PRINT_TEST_ICC 指定本机印刷 ICC',
}, async t => {
  const output = join(await directory(t), 'profile.pdf')
  const { pdf, report } = await checked(normalize(example('path')), { output, inks, profile })
  const intent = pdf.catalog.lookup(key('OutputIntents')).lookup(0)
  assert.equal(intent.lookup(key('S')).toString(), '/GTS_PDFX')
  const embedded = intent.lookup(key('DestOutputProfile'))
  assert.equal(embedded.dict.lookup(key('N')).asNumber(), 4)
  const source = await readFile(profile)
  assert.equal(report.profile.sha256, sha(source))
  assert.deepEqual(inflateSync(embedded.getContents()), source)
})

test('颜色、ICC、未支持对象与出血异常在落盘前报错', async t => {
  const dir = await directory(t), output = join(dir, 'bad.pdf'), profile = join(dir, 'truncated.icc')
  await writeFile(profile, 'acsp')
  const scene = normalize(example('minimal'))
  const fail = (options, reason) => assert.rejects(exportPrint(scene, { output, ...options }), reason)
  await fail({ output: join(dir, 'source.ai') }, /\.pdf/)
  await fail({ bleed: -1 }, /bleed/)
  await fail({ profile }, /inks/)
  await fail({ inks, profile }, /ICC/)
  await fail({ inks: {} }, /sun.*#EF4822/)
  await fail({ inks: { '#EF4822': [0, 0, 0, 90] } }, /CMYK/)
  await fail({ inks: { '#EF4822': { spot: 'None', cmyk: [0, 0, 0, 1] } } }, /专色/)
  await fail({ inks: { ...inks, '#FFFFFF': { spot: 'Coast Orange', cmyk: [1, 1, 1, 1] } } }, /同名专色/)
  const node = scene.layers[0].children[0]
  node.fill = { type: 'linear' }
  await fail({}, /sun.*纯色/)
  node.type = 'image'
  await fail({}, /sun.*image/)
  scene.layers[0].clipGroup = true
  await fail({}, /蒙版/)
  assert.deepEqual(await readdir(dir), ['truncated.icc'])
})

test('已有原件、悬空符号链接、并发写入均不覆盖，暂存目录无残留', async t => {
  const dir = await directory(t), scene = normalize(example('minimal'))
  const output = join(dir, 'original.pdf'), alias = join(dir, 'alias.pdf'), race = join(dir, 'race.pdf')
  await writeFile(output, 'original')
  await symlink(join(dir, 'absent.pdf'), alias)
  for (const file of [output, alias]) await assert.rejects(exportPrint(scene, { output: file }), { code: 'EEXIST' })
  assert.equal(await readFile(output, 'utf8'), 'original')
  const results = await Promise.allSettled([true, false].map(outline => exportPrint(scene, { output: race, outline })))
  assert.equal(results.filter(r => r.status === 'fulfilled').length, 1)
  assert.equal(results.find(r => r.status === 'rejected').reason.code, 'EEXIST')
  assert.equal(sha(await readFile(race)), results.find(r => r.status === 'fulfilled').value.sha256)
  assert.deepEqual((await readdir(dir)).sort(), ['alias.pdf', 'original.pdf', 'race.pdf'])
})
