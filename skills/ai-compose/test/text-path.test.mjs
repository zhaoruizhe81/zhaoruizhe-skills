import test from 'node:test'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { readAiBytes, textToArt } from 'ai-file'
import { compile } from '../lib/scene.mjs'
import { expandLettering } from '../lib/text-path.mjs'
import { prepareFonts } from '../lib/typography.mjs'
import { nativeBytes } from '../lib/native.mjs'
import { pdfBytes } from '../lib/pdf.mjs'

const path = { type: 'pathText', id: 'wave', size: 20, text: '山海', commands: [['M', 10, 50], ['L', 110, 50]] }
const column = { type: 'verticalText', id: 'title', size: 20, text: '江水', x: 50, y: 40 }
const sceneFor = node => compile({ version: 1, board: { name: '正面', width: 300, height: 240 },
  layers: [{ id: 'copy', name: '文字', children: [node] }] }, process.cwd())
const near = (value, expected, tolerance = 1e-7) =>
  assert.ok(Math.abs(value - expected) <= tolerance, `${value} 与 ${expected} 相差超过 ${tolerance}`)

test('仅显式类型触发展开，原稿不变，定位来自各自字宽和千分字距', async () => {
  const normal = { ...path, type: 'text' }
  assert.equal(expandLettering(normal), normal)
  const draft = { ...path, text: ' i山 W ', tracking: 100, align: 'right' }
  const before = structuredClone(draft)
  const scene = await sceneFor(draft)
  prepareFonts(scene)
  const [{ children }] = scene.layers[0].children
  assert.deepEqual(draft, before)
  assert.equal(children.map(c => c.text).join(''), draft.text)
  assert.deepEqual(children.map(c => c.id), ['wave~G2', 'wave~G3', 'wave~G5'])
  const [i, mountain, w] = children
  const space = i.glyphs[0].advance
  assert.ok(i.glyphs[1].advance < w.glyphs[0].advance)
  near(mountain.x, i.x + space + i.glyphs[1].advance + 2)
  near(w.x, mountain.x + 20 + space + 4)
  near(w.x + w.glyphs[0].advance + space + 2, 110)
})

test('折线用字宽中点选切向，精确折点取出边，闭合边也可排字', async () => {
  const commands = [['M', 20, 60], ['L', 20, 60], ['L', 50, 60], ['L', 50, 90]]
  const scene = await sceneFor({ ...path, commands, text: '山海间' })
  const { children } = scene.layers[0].children[0]
  assert.deepEqual(children.map(c => [c.x, c.y, c.rotate]), [[20, 60, 0], [50, 50, 90], [50, 70, 90]])
  const back = expandLettering({ ...path, commands: [...commands, ['Z']], text: '山', align: 'right' }).children[0]
  near(back.transform.rotate, -135)
  near(back.x, 20 + Math.SQRT2 * 10)
  near(back.y, 60 + Math.SQRT2 * 10)
})

test('三次曲线按弧长排字，验证可解析的非中点位置、导数、满行和共线回折', () => {
  // 速度为 300(1-2t+2t²)，总长 200，在 t=1/4 处弧长 59.375。
  const commands = [['M', 0, 100], ['C', 0, 0, 100, 0, 100, 100]]
  const [c] = expandLettering({ ...path, commands, text: '山', size: 118.75 }).children
  const rad = c.transform.rotate * Math.PI / 180
  near(c.x + 59.375 * Math.cos(rad), 15.625, .003)
  near(c.y + 59.375 * Math.sin(rad), 43.75, .003)
  near(Math.sin(rad), -.8, .0001)
  assert.equal(expandLettering({ ...path, commands, text: '山'.repeat(10) }).children.length, 10)
  const [back] = expandLettering({ ...path, text: '海', align: 'right',
    commands: [['M', 0, 0], ['C', 100, 0, 100, 0, 0, 0]] }).children
  near(back.x, 20, .003)
  near(Math.abs(back.transform.rotate), 180)
})

test('中文直立，窄字按实际宽度居中，保留组属性，单位与组变换各应用一次', async () => {
  const scene = await sceneFor({ ...column, name: '竖题', visible: false, locked: true, text: '江i水',
    size: '20pt', leading: '32px', x: '1in', transform: { scale: 2, x: '8px', y: 3 } })
  prepareFonts(scene)
  const [group] = scene.layers[0].children
  assert.deepEqual([group.type, group.id, group.name, group.visible, group.locked], ['group', 'title', '竖题', false, true])
  assert.deepEqual(group.children.map(c => c.y), [83, 131, 179])
  for (const c of group.children) {
    assert.equal(c.rotate, 0)
    assert.equal(c.size, 40)
    near(c.x + c.glyphs[0].advance / 2, 150)
  }
  const changed = expandLettering({ ...column, text: '江河水', id: '字'.repeat(256) })
  assert.deepEqual(changed.children.map(c => c.y), [40, 64, 88])
  assert.ok(changed.children.every(c => c.id.length <= 256))
})

test('短路径、缺字、无效命令和未支持字段均有诊断，不裁字或降级', () => {
  for (const [node, error] of [
    [{ ...path, commands: [['M', 0, 0], ['L', 39, 0]] }, /wave\.text.*溢出/],
    [{ ...path, commands: [['M', 0, 0], ['C', 0, 0, 0, 0, 0, 0]] }, /wave\.commands.*零/],
    [{ ...path, commands: [['M', 0, 0], ['M', 40, 0]] }, /commands\[1\]/],
    [{ ...path, commands: [['M', 0, 0], ['C', 1, 2]] }, /commands\[1\].*6/],
    [{ ...path, commands: [['M', 0, 0], ['L', Infinity, 1]] }, /commands\[1\]\[1\]/],
    [{ ...path, text: '山\u0378' }, /wave\.text\[1\].*U\+0378/],
    [{ ...path, text: '山\n海' }, /wave\.text.*单行/], [{ ...path, tracking: 0.2 }, /wave\.tracking/],
    [{ ...path, align: 'end' }, /wave\.align/], [{ ...column, leading: 0 }, /title\.leading/],
    [{ ...column, children: [] }, /title\.children/], [{ ...column, text: '水'.repeat(4097) }, /title\.text.*4096/],
    [{ ...column, text: '  ' }, /title\.text/], [{ ...column, runs: [] }, /title\.runs/],
  ]) assert.throws(() => expandLettering(node), error)
})

test('示例经项目编译和 PDF 合成，私有数据回读为独立点文字及正确的基线和旋转', async () => {
  const draft = JSON.parse(readFileSync(new URL('../examples/lettering.json', import.meta.url)))
  const scene = await compile(draft, process.cwd())
  const font = prepareFonts(scene)
  assert.deepEqual(scene.warnings, [])
  const [title, verse] = scene.layers[0].children
  assert.ok(title.children.every(n => n.rotate === 0 && n.fill === draft.swatches.ink))
  assert.ok(verse.children.some(n => n.rotate > 10) && verse.children.some(n => n.rotate < -5))
  const bytes = await pdfBytes(scene, font, nativeBytes(scene))
  const { document: doc } = readAiBytes(bytes)
  assert.deepEqual(doc.warnings, [])
  const points = [title, verse].flatMap(g => g.children)
  assert.equal(points.map(n => n.text).join(''), '江上春色一江春水向东流')
  // 独立字框按绘制顺序输出，PDF 提取顺序可能与清单不同。
  const pdf = spawnSync('pdftotext', ['-raw', '-', '-'], { input: bytes, encoding: 'utf8' })
  assert.equal(pdf.status, 0, pdf.error?.message ?? pdf.stderr)
  assert.deepEqual([...pdf.stdout.replace(/\s/g, '')].sort(), points.map(n => n.text).sort())
  assert.equal(doc.text.frames.length, points.length)
  assert.equal(doc.text.stories.length, points.length)
  for (const [i, story] of doc.text.stories.toReversed().entries()) {
    const frame = doc.text.frames[story.frameIds[0]], [line] = story.lines
    const point = points[i]
    assert.equal(frame.kind, 'point')
    assert.equal(story.text, point.text + '\r')
    const [x, y] = textToArt(doc.text, frame, line.x, line.y)
    near(x, point.x, .001)
    near(y, -point.y, .001)
    near(frame.matrix[1], Math.sin(point.rotate * Math.PI / 180))
  }
})
