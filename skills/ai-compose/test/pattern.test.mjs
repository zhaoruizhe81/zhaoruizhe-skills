import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { spawnSync } from 'node:child_process'
import { getValue, readAiBytes } from 'ai-file'
import { expandPattern } from '../lib/pattern.mjs'
import { compile } from '../lib/scene.mjs'
import { nativeBytes } from '../lib/native.mjs'
import { pdfBytes } from '../lib/pdf.mjs'

const red = { type: 'rect', id: 'red', x: 0, y: 0, width: 12, height: 10, fill: '#FF0000' }
const pattern = { type: 'pattern', id: 'p', x: 10, y: 10, width: 26, height: 14, stepX: 20, stepY: 14, tile: [red] }
const manifest = (...children) => ({ version: 1, board: { name: '样张', width: 64, height: 48 },
  layers: [{ id: 'art', name: '图形', children }] })
const id = art => getValue(art.dictionary, 'ai-compose:id')

test('只展开显式图案，逐行生成稳定标识，实例与原稿相互独立', () => {
  for (const other of [null, undefined, red, { type: 'group', children: [pattern] }, { type: 'other' }]) {
    assert.equal(expandPattern(other), other)
  }
  const path = { type: 'path', id: 'wave', commands: [['M',1,2],['L',5,6]], stroke: { width: 1, color: '#000000' } }
  const input = { ...pattern, height: 15, name: '波纹', locked: true, visible: false, transform: { x: 5 }, tile: [path, red] }
  const original = structuredClone(input), group = expandPattern(input)
  assert.deepEqual(group, expandPattern(input))
  assert.deepEqual([group.type, group.id, group.name, group.clipGroup, group.locked, group.visible],
    ['group','p','波纹',true,true,false])
  assert.deepEqual(group.children.map(c => c.id), ['p/mask','p/r0c0','p/r0c1','p/r1c0','p/r1c1'])
  assert.deepEqual(group.children.at(-1).transform, { x: 30, y: 24 })
  assert.deepEqual(group.children[1].children.map(c => c.id), ['p/r0c0/wave','p/r0c0/red'])
  group.transform.x = 0
  group.children[1].children[0].commands[0][1] = 55
  group.children[1].children[0].stroke.width = 2
  assert.deepEqual(group.children[2].children[0], { ...path, id: 'p/r0c1/wave' })
  assert.deepEqual(input, original)
  assert.equal(expandPattern({ ...pattern, width: 2.1, stepX: .3 }).children.length, 8)
})

test('组件内的单位、色板、局部变换和 ID 前缀只应用一次', async () => {
  const input = manifest({ type: 'instance', component: 'block', id: 'a', transform: { x: 2 } })
  input.swatches = { ink: '#123456' }
  input.components = { block: [{ ...pattern, stepX: '24px', transform: { scale: 2 },
    tile: [{ ...red, x: '2pt', fill: '$ink', blendMode: 'multiply', transform: { y: 1 } }] }] }
  const s = await compile(input, '.')
  const [mask, first, second] = s.layers[0].children[0].children[0].children
  assert.deepEqual([mask.id, mask.clip, mask.fill, mask.stroke], ['a/p/mask',true,null,null])
  assert.deepEqual(first.children[0].commands[0], ['M',26,22])
  assert.deepEqual(second.children[0].commands[0], ['M',62,22])
  assert.equal(second.children[0].id, 'a/p/r0c1/red')
  assert.equal(second.children[0].fill, '#123456')
  assert.equal(second.children[0].blendMode, 'multiply')
})

test('修改步距重算原生锚点和 PDF，保留边缘完整对象，只裁切其显示范围', async () => {
  async function render(stepX) {
    const scene = await compile(manifest({ ...pattern, stepX }), '.')
    const bytes = await pdfBytes(scene, null, nativeBytes(scene))
    const group = readAiBytes(bytes).document.layers[0].children[0]
    const [right, left, mask] = group.children
    assert.deepEqual(group.children.map(id), ['p/r0c1','p/r0c0','p/mask'])
    assert.deepEqual([group.clipGroup, mask.clip, mask.paintOp], [true,true,'n'])
    assert.equal(left.children[0].segments[0].x, 10)
    assert.equal(right.children[0].segments[0].x, 10 + stepX)
    assert.equal(right.children[0].segments[1].x, 22 + stepX)
    assert.equal(mask.segments[1].x, 36)
    const { status, stdout, stderr, error } = spawnSync('pdftoppm', ['-singlefile','-r','72','-'],
      { input: bytes, timeout: 15000 })
    if (error) throw error
    assert.equal(status, 0, stderr.toString())
    const header = Buffer.from('P6\n64 48\n255\n')
    assert.deepEqual(stdout.subarray(0, header.length), header)
    const row = stdout.subarray(header.length + 12 * 64 * 3)
    return [12, 28, 34, 38].map(x => row.toString('hex', x * 3, x * 3 + 3))
  }
  assert.deepEqual(await render(20), ['ff0000','ffffff','ff0000','ffffff'])
  assert.deepEqual(await render(16), ['ff0000','ff0000','ff0000','ffffff'])
})

test('拒绝递归入口、无效步距、标识冲突与超预算复制', async () => {
  for (const [changes, reason] of [
    [{ tile: [] }, /tile/], [{ tile: [red,red] }, /重复/], [{ tile: [{ ...red, id: ' ' }] }, /id/],
    [{ id: 'x'.repeat(250) }, /id/], [{ clipGroup: false }, /clipGroup/], [{ blendMode: 'screen' }, /blendMode/],
    [{ stepX: 0 }, /stepX/], [{ stepY: Infinity }, /stepY/], [{ width: -1 }, /width/], [{ x: NaN }, /\.x/],
    [{ stepX: Number.MIN_VALUE }, /预算/], [{ width: 4097, stepX: 1 }, /预算/],
    [{ width: 4000, stepX: 1, tile: Array(4).fill(red) }, /节点/],
    [{ width: 4000, stepX: 1, tile: [{ type: 'path', id: 'a', commands: Array(51).fill(['L',0,1]) }] }, /复制预算/],
    [{ width: 4000, stepX: 1, tile: [{ ...red, name: 'a'.repeat(2200) }] }, /复制预算/],
    [{ tile: [{ ...red, children: [pattern] }] }, /无子节点/],
    ...['pattern','instance','group','text','image'].map(type => [{ tile: [{ ...red, type }] }, /tile\[0\]/]),
  ]) assert.throws(() => expandPattern({ ...pattern, ...changes }), reason)
  await assert.rejects(compile(manifest(pattern, { ...red, id: 'p/mask' }), '.'), /重复/)
  await assert.rejects(compile(manifest({ ...pattern, radius: 8 }), '.'), /radius/)
  await assert.rejects(compile(manifest({ ...pattern, tile: [{ ...red, shadow: true }] }), '.'), /shadow/)
  let nested = pattern
  for (let i = 0; i < 30; i++) nested = { type: 'group', id: `g${i}`, children: [nested] }
  await assert.rejects(compile(manifest(nested), '.'), /预算|深度/)
})

test('郁金香样张保留 24 组、96 个独立对象和圆角蒙版，两次原生流一致', async () => {
  const input = JSON.parse(readFileSync(new URL('../examples/pattern.json', import.meta.url)))
  const s = await compile(input, '.')
  assert.deepEqual(s.warnings, [])
  const { document: doc, container } = readAiBytes(nativeBytes(s))
  assert.deepEqual(doc.warnings, [])
  assert.equal(doc.patterns.size, 0)
  assert.deepEqual(container.stream, readAiBytes(nativeBytes(await compile(input, '.'))).container.stream)
  const group = doc.layers[0].children.at(-1), copies = group.children.slice(0, -1)
  assert.equal(group.children.at(-1).clip, true)
  assert.ok(group.children.at(-1).segments.length > 4)
  assert.equal(copies.length, 24)
  assert.ok(copies.every(node => node.type === 'group' && node.children.length === 4))
  assert.equal(new Set(copies.flatMap(node => node.children.map(id))).size, 96)
  assert.deepEqual(copies[0].children.map(id), ['stem','leaf','heart','cup'].map(key => `tulips/r3c5/${key}`))
})
