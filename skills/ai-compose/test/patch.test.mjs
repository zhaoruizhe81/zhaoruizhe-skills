import test from 'node:test'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { readAiBytes } from 'ai-file'
import { patch } from '../lib/patch.mjs'
import { readFontFace, sha } from '../lib/resources.mjs'

const root = resolve(import.meta.dirname, '..')
const json = file => JSON.parse(readFileSync(file))
const save = (file, data) => writeFileSync(file, JSON.stringify(data))
const digest = file => sha(readFileSync(file))
const snapshot = dir => readdirSync(dir).sort().map(name => [name, digest(join(dir, name))])
const cli = (...args) => JSON.parse(execFileSync(process.execPath, [join(root, 'bin/aiq.mjs'), ...args], { timeout: 120000 }))

function fixture(t, name) {
  const dir = mkdtempSync(join(tmpdir(), 'aiq-patch-test-')), src = join(dir, '原件')
  mkdirSync(src)
  t.after(() => { chmodSync(src, 0o700); rmSync(dir, { recursive: true, force: true }) })
  const file = join(src, '初稿.ai'), manifest = join(src, '输入 清单.json'), edits = join(dir, '改稿.json')
  const output = join(dir, '新版', '改稿.ai')
  writeFileSync(manifest, readFileSync(join(root, `examples/${name}.json`)))
  const { report } = cli('compose', manifest, '-o', file)
  writeFileSync(join(src, '初稿.verify.json'), '保留已有复查报告')
  const apply = changes => {
    save(edits, { version: 1, changes })
    return patch(file, manifest, edits, output)
  }
  return { dir, src, file, manifest, edits, output, report, apply }
}

function checkText(file, text) {
  const { document } = readAiBytes(readFileSync(file))
  const [story] = document.text.stories, [line] = story.lines
  assert.equal(story.text, text + '\r')
  for (const run of [story.chars[0], line]) assert.deepEqual([run.start, run.length], [0, text.length + 1])
  const { face } = readFontFace()
  const glyphs = Array.from(text + ' ', ch => face.glyphForCodePoint(ch.charCodeAt(0)))
  assert.deepEqual(line.glyphIds, glyphs.map(g => g.id))
  assert.equal(line.positions.length, text.length + 2)
  let x = 0
  for (const [i, pos] of line.positions.entries()) {
    assert.ok(Math.abs(pos - x) < .01)
    if (i < glyphs.length) x += glyphs[i].advanceWidth * story.chars[0].style.size / face.unitsPerEm
  }
  const pdf = execFileSync('pdftotext', ['-enc', 'UTF-8', '-raw', file, '-'], { encoding: 'utf8' })
  assert.equal(pdf.trim(), text)
}

test('等长、变长连续改字，重排字形、位置和范围，PDF 同步，原件只读', async t => {
  const { dir, src, file, manifest, edits, output, apply } = fixture(t, 'title')
  const before = snapshot(src)
  chmodSync(src, 0o500)
  const first = await apply([{ id: 'title', set: { text: '江河 2027' } }])
  checkText(output, '江河 2027')
  assert.deepEqual(first, json(first.report))
  assert.equal(first.unchanged, 1)
  assert.equal(first.visual.left.file, file)
  assert.equal(first.visual.right.file, output)
  assert.equal(first.visual.output, first.artifacts.heatmap.path)
  assert.ok(first.visual.changedPixels > 0)
  assert.equal(readFileSync(first.visual.output).toString('hex', 0, 8), '89504e470d0a1a0a')
  for (const { path, sha256 } of Object.values(first.artifacts)) assert.equal(digest(path), sha256)
  for (const key of ['compose', 'verify']) {
    const r = json(first.artifacts[key].path)
    assert.equal(r.artifacts.ai.path, output)
    assert.equal(r.input.manifest, first.artifacts.manifest.path)
    assert.deepEqual(r.checks.structure.evidence, [output])
    assert.deepEqual(r.objects[1].baseline, [14, 90])
    if (key === 'verify') {
      assert.equal(r.generation.runId, first.checks.outputCompose)
      assert.deepEqual(r.generation.report, first.artifacts.compose)
      assert.deepEqual(r.generation.preview, first.artifacts.preview)
    }
  }
  const preserved = snapshot(dirname(output))
  await assert.rejects(patch(file, manifest, edits, output), /目录已存在/)
  save(edits, { version: 1, changes: [{ id: 'title', set: { text: '山海之间 2028' } }] })
  const second = await patch(output, first.artifacts.manifest.path, edits, join(dir, '第三版', '新.ai'))
  checkText(second.artifacts.ai.path, '山海之间 2028')
  assert.deepEqual(json(second.artifacts.verify.path).objects[1].baseline, [14, 90])
  assert.deepEqual(snapshot(dirname(output)), preserved)
  assert.deepEqual(snapshot(src), before)
})

test('活动卡通过稳定 ID 改文字、位置、尺寸和颜色，逐项核对其余对象与字体', t => {
  const { src, file, manifest, report, output } = fixture(t, 'poster')
  const initial = snapshot(src), original = json(report)
  const result = cli('patch', file, '--manifest', manifest, '--changes', join(root, 'examples/changes.json'), '-o', output)
  const current = json(result.artifacts.verify.path)
  assert.deepEqual(result, json(result.report))
  assert.deepEqual(current.warnings, original.warnings)
  assert.deepEqual(result.targets, ['title', 'sun', 'wave'])
  assert.equal(result.unchanged, original.objects.length - 3)
  assert.deepEqual(current.font, original.font)
  for (const [i, row] of current.objects.entries()) {
    const old = original.objects[i]
    if (row.id === 'title') assert.deepEqual(row, { ...old, text: '山海之间 2027', size: 52, baseline: [40, 132], fill: '#164D50' })
    else if (row.id === 'sun') {
      assert.notEqual(row.geometrySha256, old.geometrySha256)
      assert.equal(row.fill, '#E94C29')
    } else if (row.id === 'wave') assert.deepEqual(row.stroke, { ...old.stroke, color: '#FFEDD1' })
    else assert.deepEqual(row, old)
  }
  const sun = json(result.artifacts.manifest.path).layers[1].children[0].children.find(n => n.id === 'sun')
  assert.deepEqual([sun.cx, sun.rx, sun.ry], [576, 80, 80])
  assert.deepEqual(snapshot(src), initial)
})

test('缺少报告、清单或报告不匹配、追加未知结构并同步伪造摘要时停止写入', async t => {
  const { file, manifest, output, report, src, apply } = fixture(t, 'minimal')
  const raw = readFileSync(manifest), receipt = json(report)
  async function blocked(reason) {
    const before = snapshot(src)
    await assert.rejects(apply([{ id: 'sun', set: { cx: 132 } }]), reason)
    assert.deepEqual(snapshot(src), before)
    assert.ok(!existsSync(dirname(output)))
  }
  rmSync(report)
  await blocked(/缺少.*compose/)
  save(report, { ...receipt, command: 'verify' })
  await blocked(/报告.*不匹配/)
  save(report, receipt)
  const preview = receipt.artifacts.preview.path, png = readFileSync(preview)
  writeFileSync(preview, '旧预览')
  await blocked(/预览.*不匹配/)
  writeFileSync(preview, png)
  writeFileSync(manifest, Buffer.concat([raw, Buffer.from('\n')]))
  await blocked(/报告.*不匹配/)
  writeFileSync(manifest, raw)
  save(report, { ...receipt, objects: receipt.objects.slice(1) })
  await blocked(/对象数量/)
  writeFileSync(file, '\n% vendor-private: preserve this record\n', { flag: 'a' })
  receipt.input.aiSha256 = receipt.artifacts.ai.sha256 = digest(file)
  save(report, receipt)
  await blocked(/未知结构/)
})

test('原稿有发布锁、版本不支持或新版排版失败时，旧报告完整且不创建输出目录', async t => {
  const { src, file, manifest, edits, output, apply } = fixture(t, 'title')
  const before = snapshot(src), lock = file.slice(0, -3) + '.aiq-lock'
  const edit = [{ id: 'title', set: { text: '标题\u{1f30a}' } }]
  mkdirSync(lock)
  await assert.rejects(apply(edit), /发布锁/)
  rmSync(lock, { recursive: true })
  save(edits, { version: 2, changes: edit })
  await assert.rejects(patch(file, manifest, edits, output), /version 1/)
  await assert.rejects(apply(edit), /compose 失败.*(BMP|缺字|代理|字形)/)
  assert.deepEqual(snapshot(src), before)
  assert.ok(!existsSync(dirname(output)))
})

test('拒绝未知 ID、重复 ID、改层级、越界字段及无效数值，已有空目录也保留', async t => {
  const { src, output, apply } = fixture(t, 'minimal')
  const before = snapshot(src), edit = { id: 'sun', set: { rx: 24 } }
  await assert.rejects(apply([{ ...edit, id: 'missing' }]), /未找到/)
  await assert.rejects(apply([edit, edit]), /重复/)
  await assert.rejects(apply([{ ...edit, id: 'main' }]), /仅支持/)
  for (const set of [{ id: 'x' }, { children: [] }, { transform: { rotate: 30 } }, { rx: -1 }, { fill: null }]) {
    await assert.rejects(apply([{ id: 'sun', set }]), /不支持|正数|纯色/)
  }
  assert.ok(!existsSync(dirname(output)))
  mkdirSync(dirname(output))
  await assert.rejects(apply([edit]), /目录已存在/)
  assert.deepEqual(readdirSync(dirname(output)), [])
  assert.deepEqual(snapshot(src), before)
})
