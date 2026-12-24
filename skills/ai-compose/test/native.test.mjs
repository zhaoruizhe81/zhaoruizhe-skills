import assert from 'node:assert/strict'
import test from 'node:test'
import { colorCss, getValue, readAiBytes, textToArt } from 'ai-file'
import { textPayload, unpack } from '../lib/inspect.mjs'
import { nativeBytes } from '../lib/native.mjs'

const board = { name: '正面 (试样)\\1', width: 361.5, height: 217 }
const item = (id, name = id) => ({ id, name, visible: true, locked: false })
const layer = (id, children) => ({ ...item(id), children })
const group = (id, children) => ({ ...layer(id, children), type: 'group' })
const identifier = node => getValue(node.dictionary, 'ai-compose:id')
const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-7, `${a} ≠ ${b}`)

function reopen(layers) {
  const scene = { board, layers }
  const original = structuredClone(scene)
  const bytes = nativeBytes(scene)
  assert.ok(bytes instanceof Uint8Array)
  assert.equal(Buffer.from(bytes.subarray(0, 5)).toString(), '%PDF-')
  assert.deepEqual(scene, original)
  const { document: doc, container } = readAiBytes(bytes)
  assert.deepEqual(doc.warnings, [])
  assert.equal(doc.artboards.length, 1)
  const { name, left, top, right, bottom } = doc.artboards[0]
  assert.deepEqual([name, left, top, right, bottom], [board.name, 0, 0, board.width, -board.height])
  const { pgf } = unpack(container.privateBlocks)
  assert.ok(pgf.equals(container.stream))
  assert.ok(pgf.equals(readAiBytes(nativeBytes(scene)).container.stream))
  return { doc, pgf }
}

test('PGF 图层视图与绘制次序、同名嵌套组、稳定标识及锁隐分别回读', () => {
  const same = '同名 (内)\\外 100% $&'
  const first = { ...group('前', []), name: same }
  const second = { ...group('后(组)\\线', [group('深层', [])]), name: same, locked: true, visible: false }
  const { doc, pgf } = reopen([
    { ...layer('隐藏锁定', []), visible: false, locked: true },
    { ...layer('隐藏', []), visible: false },
    layer('图形', [first, second]),
    { ...layer('背景', []), locked: true },
  ])
  assert.match(pgf.toString('latin1'), /%AI5_NumLayers: 4\r.*\r%AI5_OpenViewLayers: 2673\r/)
  assert.deepEqual(doc.layers.map(a => [a.layerName, identifier(a), a.visible, a.locked]), [
    ['背景', '背景', true, true], ['图形', '图形', true, false],
    ['隐藏', '隐藏', false, false], ['隐藏锁定', '隐藏锁定', false, true],
  ])
  const groups = doc.layers[1].children
  assert.deepEqual(groups.map(a => [a.type, a.name, identifier(a), a.hidden, a.locked]), [
    ['group', same, second.id, true, true], ['group', same, first.id, false, false],
  ])
  assert.deepEqual(groups[0].children.map(a => [a.name, a.hidden, a.locked]), [['深层', false, false]])
  assert.equal(doc.text, undefined)
  assert.doesNotMatch(pgf.toString('latin1'), /AI11Text|DocumentFonts/)
})

test('开放曲线保留两手柄和描边，闭合路径只补缺失的回边，填描状态互不污染', () => {
  const pen = { color: '#6AB3FF', width: 2.375 }
  const open = { ...item('曲线'), type: 'path', commands: [['M', 1e-8, 21], ['C', 23, -3, 47, 81, 90, 43]],
    fill: null, stroke: pen, visible: false, locked: true }
  const triangle = { ...item('三角'), type: 'path', commands: [['M', 7, 2], ['L', 5, 5], ['L', 22, 6], ['Z']],
    fill: '#167C40', stroke: pen }
  const loop = { ...item('回环'), type: 'path', commands: [['M', 9, 9], ['C', 89, 20, 40, 80, 9, 9], ['Z']],
    fill: '#F89302', stroke: null }
  const { doc, pgf } = reopen([layer('图案', [group('路径组', [loop, triangle, open])])])
  const paths = doc.layers[0].children[0].children
  assert.deepEqual(paths.map(a => [a.name, a.paintOp, a.closed, a.hidden, a.locked]), [
    ['曲线', 'S', false, true, true], ['三角', 'b', true, false, false], ['回环', 'f', true, false, false],
  ])
  assert.deepEqual(paths[0].segments[1], { kind: 'curve', op: 'C', smooth: false,
    x1: 23, y1: 3, x2: 47, y2: -81, x: 90, y: -43 })
  assert.deepEqual(paths[1].segments.map(s => [s.x, s.y]), [[7, -2], [5, -5], [22, -6], [7, -2]])
  assert.equal(paths[2].segments.length, 2)
  assert.equal(paths[0].style.fill, null)
  for (const p of paths.slice(0, 2)) {
    assert.equal(colorCss(p.style.stroke.color), '#6ab3ff')
    assert.equal(p.style.strokeStyle.width, pen.width)
  }
  assert.equal(colorCss(paths[1].style.fill.color), '#167c40')
  assert.equal(colorCss(paths[2].style.fill.color), '#f89302')
  assert.equal(paths[2].style.stroke, null)
  assert.match(pgf.toString('latin1'), /0\.00000001 -21 m\r23 3 47 -81 90 -43 C\rS\r/)
  assert.match(pgf.toString('latin1'), /89 -20 40 -80 9 -9 C\rf\r/)
})

// 合成字形用于核验索引、排版及度量传递，不依赖本机字体。
function text(id, value, size, rotate, fill) {
  const glyphs = [...value].map((ch, i) => ({ id: ch.charCodeAt(0), x: i * size, advance: size }))
  const metrics = { spaceId: 1, spaceAdvance: size / 4, ascent: size * .81, descent: size * .21,
    version: 'Version 2.005', fontType: 0 }
  return { ...item(id), type: 'text', x: 5.25 + size, y: 12 + size * 2, text: value,
    font: 'SourceHanSansCN-Regular', size, rotate, fill, glyphs, metrics }
}

test('多层多字号共用字体，AI11Text、story、排版框和旋转基线一一对应', () => {
  const a = text('底', '山海', 20, 0, '#F89702')
  const b = { ...text('中', 'A(山)\\', 12.75, -90, '#000000'), visible: false, locked: true }
  const c = text('顶', '星河 26', 30.15, 27.35, '#118CDF')
  const { doc, pgf } = reopen([layer('标题', [c, group('注释组', [b])]), layer('底层', [a])])
  const [notes, top] = doc.layers[1].children
  const arts = [doc.layers[0].children[0], notes.children[0], top]
  const td = doc.text
  assert.deepEqual(doc.header.documentFonts, [a.font])
  assert.deepEqual(td.fonts, [{ postScriptName: a.font, version: a.metrics.version, fontType: 0 }])
  assert.equal(td.stories.length, 3)
  assert.equal(td.frames.length, 3)
  assert.equal(new Set(td.frames.map(f => f.uuid)).size, 3)
  const raw = textPayload(pgf).toString('latin1')
  assert.equal(raw.match(/\/99 \/CoolTypeFont /g).length, 1)
  assert.equal(raw.match(/\/99 \/G /g).length, 3)
  for (const [i, spec] of [a, b, c].entries()) {
    const art = arts[i]
    assert.deepEqual([art.type, art.name, identifier(art), art.hidden, art.locked],
      ['text', spec.name, spec.id, !spec.visible, spec.locked])
    assert.deepEqual([art.storyIndex, art.frameIndex, art.undoFree], [i, 0, false])
    assert.match(pgf.toString('latin1'), new RegExp(`0 /FrameIndex ,\r${i} /StoryIndex ,`))
    const story = td.stories[art.storyIndex], frame = td.frames[story.frameIds[art.frameIndex]]
    assert.equal(story.text, spec.text + '\r')
    assert.deepEqual(story.frameIds, [i])
    assert.equal(frame.kind, 'point')
    const [run] = story.chars, [line] = story.lines
    assert.deepEqual([story.chars.length, story.lines.length, line.length], [1, 1, spec.text.length + 1])
    assert.equal(run.length, spec.text.length + 1)
    assert.equal(run.style.size, spec.size)
    assert.equal(run.style.font.postScriptName, spec.font)
    assert.equal(run.style.fill.space, 'rgb')
    assert.deepEqual(run.style.fill.values.map(v => Math.round(v * 255)), [...Buffer.from(spec.fill.slice(1), 'hex')])
    assert.equal(colorCss(art.style.fill.color), spec.fill.toLowerCase())
    assert.equal(line.frameId, frame.id)
    assert.deepEqual(line.glyphIds, [...spec.glyphs.map(g => g.id), spec.metrics.spaceId])
    assert.equal(line.positions.length, spec.glyphs.length + 2)
    for (const [j, glyph] of spec.glyphs.entries()) near(line.positions[j], glyph.x)
    near(line.positions.at(-1), spec.size * spec.text.length + spec.metrics.spaceAdvance)
    const angle = spec.rotate * Math.PI / 180
    for (const step of [0, 100]) {
      const [x, y] = textToArt(td, frame, line.x + step, line.y)
      near(x, spec.x + step * Math.cos(angle))
      near(y, -spec.y - step * Math.sin(angle))
    }
  }
})

test('同文档不同字体不会被静默合并', () => {
  const a = text('原字', '山', 18, 0, '#000000')
  const b = { ...a, id: '异字', font: 'Example-Regular' }
  assert.throws(() => nativeBytes({ board, layers: [layer('文字', [b, a])] }), /异字.*font/)
})
