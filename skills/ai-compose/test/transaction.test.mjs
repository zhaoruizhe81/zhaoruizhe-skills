import test from 'node:test'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { appendFileSync, existsSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { begin, recover } from '../lib/transaction.mjs'

const root = resolve(import.meta.dirname, '..')
const cli = join(root, 'bin/aiq.mjs')
const json = file => JSON.parse(readFileSync(file))
const hash = file => createHash('sha256').update(readFileSync(file)).digest('hex')

function fixture(t) {
  const dir = mkdtempSync(join(tmpdir(), 'aiq-transaction-'))
  t.after(() => rmSync(dir, { recursive: true, force: true }))
  const stem = join(dir, '同名 作品'), file = stem + '.ai', lock = stem + '.aiq-lock'
  const preview = stem + '.preview.png', report = stem + '.report.json', receipt = stem + '.verify.json'
  const manifest = join(dir, 'input.json')
  const load = name => writeFileSync(manifest, readFileSync(join(root, `examples/${name}.json`)))
  load('minimal')
  const compose = ['compose', manifest, '-o', file], verify = ['verify', file, '--manifest', manifest]
  function run(args, code = 0, hook = '') {
    const preload = hook ? ['--import', 'data:text/javascript,' + encodeURIComponent(hook)] : []
    const p = spawnSync(process.execPath, [...preload, cli, ...args], { cwd: dir, encoding: 'utf8', timeout: 30000 })
    assert.ifError(p.error)
    if (code === 'SIGKILL') return assert.equal(p.signal, code, p.stderr + p.stdout)
    assert.equal(p.status, code, p.stderr + p.stdout)
    const summary = JSON.parse(p.stderr || p.stdout)
    return summary.report ? json(summary.report) : summary
  }
  const files = [file, preview, report, receipt]
  const snapshot = () => files.map(path => existsSync(path) ? hash(path) : null)
  return { dir, file, preview, report, receipt, lock, manifest, files, load, compose, verify, run, snapshot }
}

for (const name of ['minimal', 'path']) {
  test(`同名重建 ${name} 失败保留四份原件，成功注销旧复查`, t => {
    const f = fixture(t)
    const first = f.run(f.compose)
    f.run(f.verify)
    const before = f.snapshot()
    f.load(name)
    f.run(f.compose, 2, intercept(f, f.report, `throw Error('模拟报告写入失败')`, false))
    assert.deepEqual(f.snapshot(), before)
    assert.ok(!existsSync(f.lock))
    const next = f.run(f.compose)
    assert.notEqual(next.runId, first.runId)
    assert.ok(!existsSync(f.receipt), '旧复查报告残留')
    assert.equal(next.objects.length, name === 'path' ? 3 : 2)
  })
}

// 仅在测试子进程拦截指定文件操作。生产代码无需故障注入选项。
function intercept(f, target, action, after = true) {
  return `
    import fs from 'node:fs'
    import { syncBuiltinESMExports } from 'node:module'
    const f = ${JSON.stringify(f)}
    for (const [name, index] of [['renameSync', 1], ['unlinkSync', 0]]) {
      const original = fs[name]
      fs[name] = (...args) => {
        if (args[index] !== ${JSON.stringify(target)}) return original(...args)
        fs[name] = original
        syncBuiltinESMExports()
        ${after ? 'original(...args)' : ''}
        ${action}
      }
    }
    syncBuiltinESMExports()
  `
}

test('复查绑定生成批次、清单、AI、预览与报告，单独复查明确未关联', t => {
  const f = fixture(t)
  const build = f.run(f.compose), verify = f.run(f.verify)
  assert.notEqual(verify.runId, build.runId)
  assert.deepEqual(verify.generation, { status: 'linked', runId: build.runId,
    report: { path: f.report, sha256: hash(f.report) }, preview: { path: f.preview, sha256: hash(f.preview) } })
  assert.equal(verify.input.aiSha256, hash(f.file))
  assert.equal(verify.input.sha256, hash(f.manifest))
  const saved = hash(f.receipt)
  for (const [path, error] of [[f.manifest, /清单/], [f.preview, /预览/], [f.report, /AI/]]) {
    const bytes = readFileSync(path)
    if (path === f.report) {
      const changed = json(path)
      changed.input.aiSha256 = changed.artifacts.ai.sha256 = '0'.repeat(64)
      writeFileSync(path, JSON.stringify(changed))
    } else appendFileSync(path, ' ')
    assert.match(f.run(f.verify, 1).error, error)
    assert.equal(hash(f.receipt), saved)
    writeFileSync(path, bytes)
  }
  rmSync(f.preview)
  assert.match(f.run(f.verify, 1).error, /缺失/)
  rmSync(f.report)
  assert.deepEqual(f.run(f.verify).generation, { status: 'unlinked', runId: null })
})

test('同名普通 JSON 保留，复查期间生成批次被替换时拒绝关联', t => {
  const f = fixture(t)
  writeFileSync(f.receipt, readFileSync(f.manifest))
  const previous = f.snapshot()
  assert.match(f.run(f.compose, 1).error, /同名文件/)
  assert.deepEqual(f.snapshot(), previous)
  rmSync(f.receipt)
  f.run(f.compose)
  const hook = `
    import fs from 'node:fs'
    import { syncBuiltinESMExports } from 'node:module'
    const f = ${JSON.stringify(f)}, read = fs.readFileSync
    fs.readFileSync = (path, ...rest) => {
      if (path === f.manifest) {
        const report = JSON.parse(read(f.report))
        report.runId = 'another-run'
        fs.writeFileSync(f.report, JSON.stringify(report))
      }
      return read(path, ...rest)
    }
    syncBuiltinESMExports()
  `
  assert.match(f.run(f.verify, 1, hook).error, /生成报告已改变/)
  assert.ok(!existsSync(f.receipt))
})

test('首次读取清单时已持锁，同名生成与复查交错均被挡住', t => {
  const f = fixture(t)
  // 在首个进程读清单的同步调用栈内启动竞争者，避免依赖进程调度或延时。
  const hook = `
    import fs from 'node:fs'
    import { spawnSync } from 'node:child_process'
    import { syncBuiltinESMExports } from 'node:module'
    const f = ${JSON.stringify(f)}, read = fs.readFileSync
    let entered = false
    fs.readFileSync = (path, ...rest) => {
      if (path === f.manifest && !entered) {
        entered = true
        const results = [f.compose, f.verify].map(args => {
          const p = spawnSync(process.execPath, [process.argv[1], ...args], {encoding:'utf8', timeout:10000})
          return [p.status, JSON.parse(p.stderr || p.stdout).error]
        })
        fs.writeFileSync('competing.json', JSON.stringify(results))
      }
      return read(path, ...rest)
    }
    syncBuiltinESMExports()
  `
  const log = join(f.dir, 'competing.json')
  for (const args of [f.compose, f.verify]) {
    f.run(args, 0, hook)
    for (const [status, error] of json(log)) {
      assert.equal(status, 2)
      assert.match(error, /发布锁/)
    }
    rmSync(log)
  }
  assert.equal(json(f.receipt).generation.runId, json(f.report).runId)
})

test('最后一次重命名期间清单或原件改变时撤销发布', t => {
  const f = fixture(t)
  f.run(f.compose)
  f.run(f.verify)
  const before = f.snapshot()
  f.load('path')
  f.run(f.compose, 1, intercept(f, f.report, `fs.appendFileSync(f.manifest, ' ')`))
  assert.deepEqual(f.snapshot(), before)
  f.load('minimal')
  f.run(f.verify, 1, intercept(f, f.receipt, `fs.appendFileSync(f.file, ' ')`))
  assert.deepEqual(f.snapshot().slice(1), before.slice(1))
  assert.notEqual(hash(f.file), before[0])
})

const kill = (f, path) => intercept(f, path, `process.kill(process.pid, 'SIGKILL')`)

test('有旧版时逐步强杀，注销复查、替换 AI、预览后回滚，报告替换后确认新版', t => {
  const f = fixture(t)
  f.run(f.compose)
  f.run(f.verify)
  const before = f.snapshot()
  f.load('path')
  for (const path of [f.receipt, f.file, f.preview]) {
    f.run(f.compose, 'SIGKILL', kill(f, path))
    assert.ok(!existsSync(f.receipt))
    assert.equal(recover(f.file).status, 'rolled-back')
    assert.deepEqual(f.snapshot(), before)
    assert.ok(!existsSync(f.lock))
  }
  f.run(f.compose, 'SIGKILL', kill(f, f.report))
  assert.equal(f.run(['recover', f.file]).status, 'committed')
  const build = json(f.report)
  assert.equal(build.artifacts.ai.sha256, hash(f.file))
  assert.equal(build.artifacts.preview.sha256, hash(f.preview))
  assert.equal(build.input.sha256, hash(f.manifest))
  assert.ok(!existsSync(f.receipt))
  f.run(f.verify, 'SIGKILL', kill(f, f.receipt))
  assert.equal(recover(f.file).status, 'committed')
  assert.equal(json(f.receipt).generation.runId, build.runId)
  assert.equal(recover(f.file).status, 'clean')
})

test('首次生成强杀按 absent 回滚，证据缺失、目标不明或文件被改时保留现场', t => {
  const f = fixture(t)
  for (const path of [f.file, f.preview]) {
    f.run(f.compose, 'SIGKILL', kill(f, path))
    assert.equal(recover(f.file).status, 'rolled-back')
    assert.deepEqual(f.snapshot(), [null, null, null, null])
  }
  f.run(f.compose)
  f.load('path')
  f.run(f.compose, 'SIGKILL', kill(f, f.preview))
  const owner = join(f.lock, 'owner.json'), backup = join(f.lock, '1.previous')
  const saved = readFileSync(owner), old = readFileSync(backup)
  const preserve = () => {
    const before = f.snapshot(), files = readdirSync(f.lock).map(name => [name, hash(join(f.lock, name))])
    assert.throws(() => recover(f.file))
    assert.deepEqual(f.snapshot(), before)
    assert.deepEqual(readdirSync(f.lock).map(name => [name, hash(join(f.lock, name))]), files)
  }
  const changed = json(owner)
  changed.targets[1] = f.manifest
  writeFileSync(owner, JSON.stringify(changed))
  preserve()
  writeFileSync(owner, saved)
  rmSync(backup)
  preserve()
  writeFileSync(backup, old)
  appendFileSync(f.file, '外部改动')
  preserve()
})

test('活跃锁保留，读取期间强杀可解锁，重复 close 不释放下一轮锁', t => {
  const f = fixture(t)
  const opts = { file: f.file, manifest: f.manifest, build: true }
  const tx = begin(opts)
  assert.throws(() => recover(f.file), /仍在运行/)
  assert.throws(() => begin(opts), /发布锁/)
  tx.close()
  const next = begin(opts)
  tx.close()
  assert.throws(() => recover(f.file), /仍在运行/)
  next.close()
  const child = spawnSync(process.execPath, ['--input-type=module', '-e', `
    import { begin } from ${JSON.stringify(new URL('../lib/transaction.mjs', import.meta.url).href)}
    begin(${JSON.stringify(opts)})
    process.kill(process.pid, 'SIGKILL')
  `])
  assert.equal(child.signal, 'SIGKILL')
  assert.equal(recover(f.file).status, 'unchanged')
  assert.ok(!existsSync(f.lock))
})
