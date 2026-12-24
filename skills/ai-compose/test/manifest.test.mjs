import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { normalize } from '../lib/manifest.mjs'

const board = { name: '正面', width: 100, height: 100 }
const layer = { id: 'layer', name: '图形', children: [] }
const stroke = { color: '#aB12cd', width: 2 }
const line = { type: 'line', id: 'l', x1: 3, y1: 1, x2: 3, y2: 2, stroke }
const rect = { type: 'rect', id: 'r', x: 10, y: 20, width: 40, height: 20 }
const title = { type: 'text', id: 't', x: 3, y: 1, text: ' 山海 2026 ', size: 12 }
const manifest = (...children) => ({ version: 1, board, layers: [{ ...layer, children }] })
const item = node => normalize(manifest(node)).layers[0].children[0]
const path = commands => ({ type: 'path', id: 'p', commands, stroke })
const group = (id, ...children) => ({ type: 'group', id, children })

test('说明中的三个完整 JSON 范例都可离线归一化', () => {
  const doc = readFileSync(new URL('../MANIFEST.md', import.meta.url), 'utf8')
  const examples = [...doc.matchAll(/```json\n([\s\S]*?)\n```/g)].map(m => normalize(JSON.parse(m[1])))
  assert.equal(examples.length, 3)
  assert.deepEqual(examples.map(ex => ex.warnings), [[], [], []])
  assert.deepEqual(examples[0].layers[0].children, [])
  assert.equal(examples[1].layers[0].children[0].type, 'path')
  assert.equal(examples[2].layers[0].children[0].text, '山海 2026')
})

test('保留同名层、组及对象的从上到下顺序和各自状态，结果与输入互不共享可变数据', () => {
  const input = manifest({ ...group('组', title, line), visible: false }, rect)
  input.layers.push({ ...layer, id: 'bottom', locked: true })
  const result = normalize(input)
  const [top, bottom] = result.layers
  assert.deepEqual(result.board, board)
  assert.deepEqual(result.warnings, [])
  assert.deepEqual(bottom, { ...layer, id: 'bottom', visible: true, locked: true })
  assert.deepEqual(top.children.map(n => n.id), ['组', 'r'])
  assert.deepEqual(top.children[0], { type: 'group', id: '组', name: '组', visible: false, locked: false,
    children: [
      { type: 'text', id: 't', name: 't', visible: true, locked: false, x: 3, y: 1, text: ' 山海 2026 ',
        size: 12, font: 'SourceHanSansCN-Regular', rotate: 0, fill: '#000000' },
      { type: 'path', id: 'l', name: 'l', visible: true, locked: false, commands: [['M', 3, 1], ['L', 3, 2]],
        fill: null, stroke: { color: '#AB12CD', width: 2 } },
    ] })
  assert.deepEqual(result, normalize(input))
  result.board.width = 1
  top.children[0].children[1].stroke.width = 100
  assert.equal(input.board.width, 100)
  assert.equal(line.stroke.width, 2)
})

test('矩形以 Z 闭合，圆角与椭圆使用四段顺时针三次曲线，极限圆角无零长边', () => {
  assert.deepEqual(item(rect), { type: 'path', id: 'r', name: 'r', visible: true, locked: false,
    commands: [['M', 10, 20], ['L', 50, 20], ['L', 50, 40], ['L', 10, 40], ['Z']], fill: null, stroke: null })
  const rounded = item({ ...rect, radius: 5, fill: '#aa00fF' })
  assert.equal(rounded.fill, '#AA00FF')
  assert.equal(rounded.commands.map(c => c[0]).join(''), 'MLCLCLCLCZ')
  assert.deepEqual(rounded.commands.slice(0, 2), [['M', 15, 20], ['L', 45, 20]])
  assert.ok(Math.abs(rounded.commands[2][1] - 47.761423749) < 1e-8)
  assert.deepEqual(rounded.commands.at(-2).slice(-2), [15, 20])
  const disk = item({ ...rect, width: 20, radius: 10 })
  assert.equal(disk.commands.map(c => c[0]).join(''), 'MCCCCZ')
  const oval = item({ type: 'ellipse', id: 'e', cx: 50, cy: 40, rx: 20, ry: 10 })
  assert.deepEqual(oval.commands.slice(0, -1).map(c => c.slice(-2)), [[70, 40], [50, 50], [30, 40], [50, 30], [70, 40]])
  assert.ok(Math.abs(oval.commands[1][2] - 45.522847498) < 1e-8)
  assert.deepEqual(oval.commands.at(-1), ['Z'])
})

test('子对象先绕局部原点缩放旋转再平移，父组变换作用于全部手柄、线宽和文字', () => {
  const inner = { origin: [2, 1], x: 4, y: 5, rotate: -90, scale: 2 }
  const outer = { origin: [10, 10], x: 20, y: 20, rotate: 90, scale: 3 }
  const curve = path([['M', 3, 1], ['L', 3, 2], ['C', 3, 3, 4, 2, 5, 2], ['Z']])
  const child = { ...group('inner', curve, { ...title, fill: '#fe12af' }), transform: inner }
  const [g, text] = item({ ...group('outer', child, { ...title, id: 'other' }), transform: outer }).children
  const [shape, label] = g.children
  assert.deepEqual(shape.commands, [['M', 48, 18], ['L', 48, 24], ['C', 48, 30, 54, 24, 60, 24], ['Z']])
  assert.equal(shape.stroke.width, 12)
  assert.deepEqual([label.x, label.y, label.rotate, label.size, label.fill], [48, 18, 0, 72, '#FE12AF'])
  assert.deepEqual([text.x, text.y, text.rotate, text.size], [57, 9, 90, 36])
  assert.equal('transform' in shape || 'transform' in text || 'transform' in g, false)
  assert.deepEqual(curve.commands[1], ['L', 3, 2])
})

test('非直角旋转与默认原点，开放填充保留开放状态，原始回边保持不变', () => {
  const commands = [['M', 1, 0], ['L', 2, 1], ['L', 0, 1]]
  const p = item({ type: 'path', id: 'p', fill: '#012abc', commands, transform: { rotate: 30 } })
  assert.ok(Math.abs(p.commands[0][1] - Math.sqrt(3) / 2) < 1e-12)
  assert.ok(Math.abs(p.commands[0][2] - .5) < 1e-12)
  assert.equal(p.commands.length, 3)
  const closed = [...commands, ['L', 1, 0], ['Z']]
  assert.deepEqual(item(path(closed)).commands, closed)
})

test('越界按实际曲线极值和半线宽预警，保留负坐标，每条路径告警一次，文字交给排版检查', () => {
  const curve = y => path([['M', 5, 10], ['C', 20, y, 40, y, 60, 10]])
  assert.deepEqual(normalize(manifest(curve(-2), { ...title, x: -100 })).warnings, [])
  const result = normalize(manifest(curve(-4), { ...line, y1: .9 },
    { ...rect, transform: { x: -11 }, visible: false }))
  assert.equal(result.warnings.length, 3)
  assert.match(result.warnings[0], /children\[0\].*\(p\).*超出画板/)
  assert.match(result.warnings[1], /\(l\)/)
  assert.match(result.warnings[2], /\(r\)/)
  assert.equal(result.layers[0].children[2].commands[0][1], -1)
})

test('严格检查文档、图层、全局标识及未知字段，错误定位到原始字段', () => {
  for (const [input, location] of [
    [null, /\$.*对象/], [{ ...manifest(), version: '1' }, /version/], [{ ...manifest(), extra: 0 }, /extra/],
    [{ ...manifest(), board: { ...board, width: Infinity } }, /board.width/],
    [{ ...manifest(), board: { ...board, height: 0 } }, /board.height/],
    [{ ...manifest(), board: { ...board, dpi: 72 } }, /board.dpi/],
    [{ ...manifest(), layers: [] }, /layers/], [{ ...manifest(), layers: [{ ...layer, name: '' }] }, /name/],
    [{ ...manifest(), layers: [{ ...layer, transform: {} }] }, /transform/],
    [manifest(group('a', { ...line, id: 'layer' })), /children\[0\]\.children\[0\]\.id.*重复/],
    [{ ...manifest(), layers: [{ ...layer, children: [rect] }, { ...layer, id: 'r' }] }, /layers\[1\]\.id.*重复/],
    [manifest({ ...rect, visible: 0 }), /visible/], [manifest({ ...title, locked: null }), /locked/],
    [manifest({ ...rect, id: ' ' }), /id/], [manifest({ ...rect, type: '__proto__' }), /type/],
    [manifest({ ...group('g'), fill: null }), /fill/], [manifest({ ...group('g'), children: null }), /children/],
    [manifest({ ...rect, opacity: 1 }), /opacity/], [manifest({ ...line, stroke: { ...stroke, dash: 2 } }), /stroke.dash/],
  ]) assert.throws(() => normalize(input), location)
})

test('拒绝非法几何、样式、变换和单行文字，包括嵌套放大后的超限值', () => {
  for (const [node, location] of [
    [{ ...line, x2: NaN }, /x2/], [{ ...line, stroke: undefined }, /stroke/],
    [{ ...line, stroke: { ...stroke, width: 0 } }, /stroke.width/], [{ ...line, y2: 1 }, /退化/],
    [{ ...rect, width: -1 }, /width/], [{ ...rect, radius: 11 }, /radius/], [{ ...rect, radius: -1 }, /radius/],
    [{ ...rect, fill: '#abc' }, /fill/], [{ ...rect, stroke: { ...stroke, color: 'red' } }, /stroke.color/],
    [{ ...rect, transform: { scale: 0 } }, /scale/], [{ ...rect, transform: { skew: 5 } }, /skew/],
    [{ ...rect, transform: { origin: [0] } }, /origin/], [{ ...rect, transform: { origin: [0, NaN] } }, /origin\[1\]/],
    [{ ...group('g', { ...rect, transform: { scale: 1e5 } }), transform: { scale: 1e5 } }, /scale/],
    [{ ...title, stroke }, /stroke/], [{ ...title, font: 'Arial' }, /font.*SourceHanSansCN-Regular/],
    [{ ...title, fill: null }, /fill/], [{ ...title, size: '12' }, /size/], [{ ...title, text: 'a\nb' }, /text/],
    [{ ...title, text: '\ud800' }, /text/], [{ ...title, text: '' }, /text/],
  ]) assert.throws(() => item(node), location)
})

test('只允许单一起点、正确元数、有限坐标、有效线段和可选末尾 Z', () => {
  const m = ['M', 1, 1], l = ['L', 2, 3], z = ['Z']
  for (const commands of [null, [], [m], [m, z], [l, m], [m, l, m], [m, z, l], [m, l, z, z],
    [m, ['C', 2, 3]], [m, ['L', 3]], [m, ['Q', 3, 4, 5, 6]], [m, l, ['Z', 0]], [m, ['L', 1, 1]],
    [m, ['L', '0', 3]], [m, null], [m, ['C', 1, 2, NaN, 4, 5, 6]]]) {
    assert.throws(() => item(path(commands)), /children\[0\]\.commands/)
  }
  assert.throws(() => item({ ...path([m, l]), stroke: undefined, fill: null }), /stroke/)
})

test('支持数千条路径，深度、节点数、命令数和文字总量分别设限', () => {
  const many = Array.from({ length: 5000 }, (_, i) => ({ ...rect, id: `r${i}`, radius: 3 }))
  const result = normalize(manifest(...many))
  assert.equal(result.layers[0].children[4999].id, 'r4999')
  assert.deepEqual(result.warnings, [])
  let deep = rect
  for (let i = 0; i < 33; i++) deep = group(`g${i}`, deep)
  assert.throws(() => item(deep), /嵌套组/)
  assert.throws(() => item({ ...group('g'), children: Array(20_000) }), /children.*预算/)
  assert.throws(() => item(path(Array(200_001))), /commands.*预算/)
  const rest = Array(199_996)
  assert.throws(() => normalize(manifest(rect, path(rest))), /children\[1\]\.commands.*预算/)
  const long = Array.from({ length: 25 }, (_, i) => ({ ...title, id: `t${i}`, text: '海'.repeat(4096) }))
  assert.throws(() => normalize(manifest(...long)), /text.*预算/)
})
