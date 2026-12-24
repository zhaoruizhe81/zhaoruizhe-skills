import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { existsSync, readFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import test from 'node:test'
import { checkSample } from '../scripts/compat.mjs'

const root = resolve(import.meta.dirname, '..')
const references = join(root, 'out/references')
const { adobe, web, history } = JSON.parse(readFileSync(join(root, 'test/fixtures/illustrator.json'), 'utf8'))
const samples = [...adobe, ...web]
const byId = Object.fromEntries(samples.map(s => [s.id, s]))

function cli(code, ...args) {
  const result = spawnSync(process.execPath, ['scripts/compat.mjs', ...args], { cwd: root, encoding: 'utf8' })
  assert.equal(result.status, code, result.stderr || result.stdout.slice(0, 800))
  if (code === 2) return result.stderr
  return JSON.parse(result.stdout)
}

test('固定原件、PGF 与 PDF 内容流摘要，保留 Adobe 保存版本和真实对象特征', () => {
  assert.deepEqual(adobe.map(s => s.id), ['D', 'multi-export', 'layers'])
  assert.equal(web.length, 10)
  for (const key of ['id', 'file', 'sha256']) assert.equal(new Set(samples.map(s => s[key])).size, samples.length)
  for (const s of samples) {
    assert.match(s.file, /^[\w-]+(?:\/[\w-]+)+\.ai$/)
    assert.match(s.sha256, /^[0-9a-f]{64}$/)
    assert.match(s.expected.pdf.contentSha256, /^[0-9a-f]{64}$/)
    if (s.id !== 'C') assert.match(s.expected.native.pgfSha256, /^[0-9a-f]{64}$/)
  }
  assert.deepEqual(adobe.map(s => s.expected.native.creatorVersion), [27, 31, 31])
  const [d, multi, layers] = adobe.map(s => s.expected)
  assert.deepEqual(d.native.layers[0][2][1], ['Sublayer 1_2', false, []])
  assert.deepEqual(d.native.objects, { layer: 6, group: 1, path: 2 })
  assert.deepEqual(multi.native.stories.map(s => s.size), [20, 32, 32, 32])
  assert.equal(layers.pdf.placeholder, true)
  assert.equal(layers.pdf.pages, 1)
  assert.equal(layers.native.boards.length, 2)
  assert.equal(layers.native.hiddenPaths.length, 2)
  assert.deepEqual(layers.native.objects, { layer: 7, path: 22, text: 6 })
})

test('历史 Web 的同流对照、失败样本和首次编辑与另存重开分开计证', () => {
  const { A, B, C, chinese, 'chinese-original': original } = byId
  assert.deepEqual(A.expected.native, B.expected.native)
  assert.notEqual(A.expected.pdf.contentSha256, B.expected.pdf.contentSha256)
  assert.deepEqual(B.expected.pdf, C.expected.pdf)
  assert.equal(C.expected.native, null)
  assert.deepEqual(original.expected.pdf, chinese.expected.pdf)
  assert.notEqual(original.expected.native.pgfSha256, chinese.expected.native.pgfSha256)
  assert.equal(original.web.firstOpen, 'failed')
  assert.deepEqual(samples.filter(s => s.web.firstOpen === 'untested').map(s => s.id), ['multi-export', 'layers'])
  assert.deepEqual(samples.filter(s => s.web.firstEdit === 'passed').map(s => s.id), ['A', 'chinese'])
  for (const s of samples) {
    assert.equal(s.web.saveOrExport, s.web.firstEdit === 'passed' ? 'trial-prompt' : 'untested')
    assert.equal(s.web.evidence.length > 0, s.web.firstOpen !== 'untested')
  }
  for (const key of ['desktop', 'reopenFromDisk', 'editAfterReopen']) assert.equal(history[key], 'untested')
})

test('独立目录缺样时命令失败，历史项可选，显式指定历史目录则要求齐全', () => {
  const { status, offline, history } = cli(1, '--root', 'test/fixtures')
  assert.equal(status, 'failed')
  assert.equal(offline.failed, 3)
  assert.equal(offline.skipped, 10)
  assert.equal(offline.passed, 0)
  assert.ok(offline.adobe.every(s => s.status === 'failed' && s.reason === '缺少样本'))
  assert.ok(offline.web.every(s => s.status === 'skipped' && !s.actual))
  assert.equal(history.observations.length, samples.length)
  assert.equal(cli(1, '--root', 'test/fixtures', '--web-root', 'test/fixtures').offline.failed, 13)
  assert.match(cli(2, '--root'), /用法/)
})

test('可选文件存在但摘要错误时停止解析，禁止以跳过代替失败', () => {
  const row = checkSample(root, { ...byId.A, file: 'test/fixtures/illustrator.json' }, true)
  assert.equal(row.status, 'failed')
  assert.match(row.reason, /SHA-256/)
  assert.notEqual(row.sha256, row.expectedSha256)
  assert.equal(row.actual, undefined)
})

test('本地存在对照目录时检查全套原件，缺少整个目录时验证缺样报告', () => {
  const present = existsSync(references)
  const { status, offline, history } = cli(present ? 0 : 1)
  assert.equal(status, present ? 'local-passed' : 'failed')
  assert.equal(offline.failed, present ? 0 : 3)
  assert.equal(offline.adobe.length, adobe.length)
  assert.equal(offline.web.length, web.length)
  for (const row of [...offline.adobe, ...offline.web]) {
    const sample = byId[row.id]
    const isAdobe = adobe.includes(sample)
    const available = isAdobe ? present : existsSync(join(root, 'out', sample.file))
    assert.equal(row.status, available ? 'passed' : isAdobe ? 'failed' : 'skipped', row.reason)
    if (available) {
      assert.equal(row.sha256, sample.sha256)
      assert.deepEqual(row.actual, sample.expected)
    }
    const observation = history.observations.find(o => o.id === row.id)
    assert.deepEqual(observation, { id: row.id, sha256: sample.sha256, ...sample.web })
  }
  if (present) {
    const changed = structuredClone(byId.D)
    changed.expected.native.layers[0][2][1][1] = true
    const row = checkSample(references, changed)
    assert.equal(row.status, 'failed')
    assert.deepEqual(row.actual, byId.D.expected)
  }
})
