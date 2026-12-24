import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { compile } from '../lib/scene.mjs'
import { expandText, prepareFonts } from '../lib/typography.mjs'
import { checkText } from '../lib/text-check.mjs'

const examples = join(import.meta.dirname, '../examples')
const board = { name: '正面', width: 240, height: 160 }
const text = (id, extra) => ({ type: 'text', id, x: 40, y: 60, text: '山海', size: 20, ...extra })
const rect = (id, extra) => ({ type: 'rect', id, x: 35, y: 35, width: 50, height: 35, ...extra })
const cover = (id, extra) => rect(id, { fill: '#775533', ...extra })
const layer = (id, ...children) => ({ id, name: id, children })
const group = (id, ...children) => ({ type: 'group', id, children })
const clip = (id, ...children) => ({ ...group(id, ...children), clipGroup: true })
const doc = (...children) => ({ version: 1, board, layers: [layer('art', ...children)] })
async function check(input) {
  const scene = await compile(input, examples)
  const font = prepareFonts(scene), before = [...scene.warnings]
  const warnings = checkText(scene, font)
  assert.deepEqual(scene.warnings, before)
  return warnings
}
const inspect = (...children) => check(doc(...children))
const summary = rows => rows.map(({ code, id, boardIndex, otherId }) => [code, id, boardIndex, otherId])

test('海报、名片、路径和图片示例无文字误报，纯路径无需字体', async () => {
  for (const name of ['poster', 'boards', 'title', 'lettering', 'images', 'minimal']) {
    const draft = JSON.parse(readFileSync(join(examples, `${name}.json`)))
    assert.deepEqual(await check(draft), [], name)
  }
})

test('按面板顺序跨图层、组检查，锁定仍绘制，隐藏祖先、透明、空心和背景均不遮挡', async () => {
  const input = doc(text('title'))
  input.layers.unshift(layer('front', group('nested', { ...cover('bar'), locked: true })))
  const result = await check(input)
  assert.deepEqual(summary(result), [['text-obscured', 'title', 0, 'bar']])
  assert.equal(result[0].ratio, 1)
  assert.match(result[0].message, /title.*bar.*遮挡/)
  input.layers.reverse()
  assert.deepEqual(await check(input), [])
  assert.deepEqual(await inspect({ ...group('hidden', cover('top'), text('off', { x: -100 })), visible: false },
    text('hidden-title', { visible: false }), cover('transparent', { opacity: 0 }), cover('faint', { opacity: .3 }),
    cover('blend', { blendMode: 'multiply' }), rect('empty'), rect('frame', { stroke: { width: 1, color: '#000000' } }),
    text('title'), cover('background')), [])
})

test('用字形和显著交叠面积排除空格、字腔、细线、外框相交但无墨迹的情况', async () => {
  assert.deepEqual(await inspect(cover('gap', { x: 62, width: 12 }), text('spaced', { tracking: 1000 })), [])
  assert.deepEqual(await inspect(cover('gap', { x: 61, width: 12 }), text('spaces', { text: '山       海' })), [])
  assert.deepEqual(await inspect(cover('center', { x: 43, y: 49, width: 8, height: 7 }), text('ring', { text: 'O' })), [])
  const line = { type: 'line', id: 'line', x1: 30, x2: 90, y1: 50, y2: 50, stroke: { width: .4, color: '#222222' } }
  assert.deepEqual(await inspect(line, text('title')), [])
  line.stroke.width = 20
  assert.equal((await inspect(line, text('title')))[0].code, 'text-obscured')
  const diagonal = { transform: { rotate: 45, origin: [40, 60] }, text: '山海之间' }
  const parallel = { ...diagonal, transform: { ...diagonal.transform, y: 36 } }
  assert.deepEqual(await inspect(text('a', diagonal), text('b', parallel)), [])
  assert.deepEqual(summary(await inspect(text('a', diagonal), text('b', diagonal))), [['text-overlap', 'b', 0, 'a']])
})

test('行距和负字距引发重叠，按对象对去重并保留展开后的行号', async () => {
  const lines = text('note', { text: '山海\n山海', leading: 2 })
  assert.deepEqual(summary(await inspect(lines)), [['text-overlap', 'note~L2R1', 0, 'note~L1R1']])
  assert.deepEqual(await inspect({ ...lines, leading: 21 }), [])
  assert.deepEqual(summary(await inspect(text('tight', { tracking: -1000, text: '山山山' }))),
    [['text-overlap', 'tight', 0, 'tight']])
})

test('剪切嵌套与复合路径孔洞影响文字和前景，蒙版本身不着色', async () => {
  const title = text('title'), hole = { type: 'compound', id: 'hole', fillRule: 'evenodd', subpaths: [
    { type: 'rect', x: 0, y: 0, width: 150, height: 130 }, { type: 'ellipse', cx: 60, cy: 53, rx: 34, ry: 25 },
  ] }
  assert.deepEqual(await inspect({ ...hole, fill: '#CC0033' }, title), [])
  assert.deepEqual(await inspect(clip('outer', rect('mask'), clip('inner', hole, cover('bar'))), title), [])
  assert.deepEqual(summary(await inspect(clip('outer', rect('mask'), clip('inner', hole, title)), text('behind'))),
    [['text-clipped', 'title', 0, 'hole']])
  assert.deepEqual(summary(await inspect(clip('outer', rect('cut', { width: 25 }), title))),
    [['text-clipped', 'title', 0, 'cut']])
  assert.deepEqual(summary(await inspect(clip('outer', rect('left', { x: 43 }),
    clip('inner', rect('right', { width: 12 }), title)))), [['text-clipped', 'title', 0, 'right']])
  assert.deepEqual(await inspect(clip('group', rect('mask'), title)), [])
})

test('旋转位图按逆矩阵采样实际 alpha', async () => {
  const scene = await compile(doc(cover('photo'), text('label', { text: '山' })), examples)
  const raw = Buffer.alloc(16)
  const image = { type: 'raster', id: 'photo', visible: true, matrix: [0, -20, 20, 0, 78, -40], img: { raw, alpha: 1, w: 2, h: 2 } }
  scene.layers[0].children[0] = image
  const font = prepareFonts(scene)
  assert.deepEqual(checkText(scene, font), [])
  raw[14] = 255
  assert.deepEqual(summary(checkText(scene, font)), [['text-obscured', 'label', 0, 'photo']])
})

test('按实际字形检查越界，忽略度量留白和尾空格，重复检查不追加字符串', async () => {
  assert.deepEqual(await inspect(text('edge', { text: 'A       ', y: 16, x: 225 })), [])
  const scene = await compile(doc(text('rotated', { y: 140, transform: { rotate: 90, origin: [40, 140] } }),
    { ...group('hidden', text('invisible', { x: -100 })), visible: false }), examples)
  const font = prepareFonts(scene), first = checkText(scene, font)
  assert.deepEqual(summary(first), [['text-overflow', 'rotated', 0, undefined]])
  assert.equal(first[0].index, 1)
  assert.deepEqual(checkText(scene, prepareFonts(scene)), first)
  assert.deepEqual(scene.warnings, [first[0].message])
})

test('多板按所属板检查后代，未绑定文字按实际落点查遮挡和间隙', async () => {
  const input = doc({ ...group('bound', text('outside', { x: -8 })), boardIndex: 1 },
    text('free', { x: 245, text: 'i' }), cover('banner', { boardIndex: 1 }), text('name', { x: 300 }))
  delete input.board
  input.boards = [board, { ...board, name: '背面' }]
  input.gap = 20
  assert.deepEqual(summary(await check(input)), [
    ['text-overflow', 'outside', 1, undefined], ['text-overflow', 'free', 0, undefined], ['text-obscured', 'name', 1, 'banner'],
  ])
})

test('缺字、缺字体文件、未知字体和排版框限制仍以对象 ID 报错，隐藏文字也校验', async t => {
  await assert.rejects(inspect(text('missing', { text: '山\u0378', visible: false })), /missing\.text\[1\].*U\+0378/)
  await assert.rejects(inspect(text('unknown', { font: 'NoSuchFace-XYZ' })), /unknown.*NoSuchFace-XYZ/)
  for (const [key, value] of [['width', 10], ['height', 8], ['maxLines', 1]]) {
    assert.throws(() => expandText(doc(text('body', { text: '山\n海', [key]: value }))), new RegExp(`body\\.${key}.*溢出`))
  }
  const old = process.env.AI_FONT
  t.after(() => {
    if (old === undefined) delete process.env.AI_FONT
    else process.env.AI_FONT = old
  })
  process.env.AI_FONT = join(import.meta.dirname, 'no-such-font.otf')
  await assert.rejects(inspect(text('missing-file')), /missing-file\.font.*AI_FONT/)
})

test('稀疏文字不耗尽预算，密集同位文字明确报告截断', async () => {
  const labels = Array.from({ length: 1500 }, (_, i) => text(`t${i}`, { text: '山', size: 2, x: 5 + i%50*4, y: 5 + Math.floor(i/50)*4 }))
  assert.deepEqual(await inspect(...labels), [])
  const result = await inspect(...labels.map(item => ({ ...item, x: 10, y: 10 })))
  assert.equal(result[0].code, 'text-overlap')
  assert.equal(result.at(-1).code, 'text-check-limit')
  assert.ok(result.length <= 257)
})
