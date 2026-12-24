import { createHash, randomUUID } from 'node:crypto'
import { closeSync, linkSync, lstatSync, mkdirSync, openSync, readFileSync, readdirSync, readSync,
  renameSync, rmdirSync, rmSync, unlinkSync, writeFileSync } from 'node:fs'
import { hostname } from 'node:os'
import { join } from 'node:path'

const stat = path => lstatSync(path, { throwIfNoEntry: false })
const evidence = (lock, i, hash) => join(lock, `${i}.${hash === null ? 'absent' : 'previous'}`)
const ownerPath = lock => join(lock, 'owner.json')

// null 专指不存在。旧产物的大小未必受当前版本限制，分块计算摘要。
export function digest(path) {
  const info = stat(path)
  if (!info) return null
  if (!info.isFile()) throw Error(`发布目标须为普通文件 ${path}`)
  const hash = createHash('sha256'), buffer = Buffer.allocUnsafe(128 * 1024)
  const fd = openSync(path, 'r')
  try {
    let size
    while ((size = readSync(fd, buffer))) hash.update(buffer.subarray(0, size))
    return hash.digest('hex')
  } finally { closeSync(fd) }
}

function ownerText(lock) {
  if (!stat(lock)?.isDirectory() || !stat(ownerPath(lock))?.isFile()) throw Error(`发布锁或 owner.json 异常 ${lock}`)
  return readFileSync(ownerPath(lock), 'utf8')
}

function checkOwner(lock, owner) {
  if (ownerText(lock) !== JSON.stringify(owner)) throw Error(`发布锁已改变 ${lock}`)
}

function release(lock, owner) {
  checkOwner(lock, owner)
  // 先原子地让出锁名，再清理本轮备份，避免删到下一轮的文件。
  const done = join(lock, '..', `.aiq-done-${owner.id}`)
  renameSync(lock, done)
  rmSync(done, { recursive: true })
}

function validate(lock, { targets, before, after }) {
  const current = targets.map(digest)
  for (const [i, old] of before.entries()) {
    const path = evidence(lock, i, old)
    if (old === null ? !stat(path)?.isFile() || stat(path).size !== 0 : digest(path) !== old) {
      throw Error(`备份证据缺失或已改变 ${path}`)
    }
  }
  // 正向发布、逆向回滚的中间状态都只能是新版前缀加旧版后缀。
  const possible = Array.from({ length: targets.length + 1 }, (_, n) => n).some(n =>
    current.every((hash, i) => hash === (i < n ? after[i] : before[i])))
  if (!possible) throw Error(`产物与发布顺序或摘要不符，保留现场 ${lock}`)
  return current
}

function restore(lock, owner, current) {
  const { targets, before } = owner
  for (let i = targets.length - 1; i >= 0; i--) {
    if (before[i] === current[i]) continue
    if (before[i] === null) unlinkSync(targets[i])
    else {
      // 保留原始备份，回滚过程再次中断时仍有证据。
      const copy = join(lock, `${i}.restore`)
      linkSync(evidence(lock, i, before[i]), copy)
      renameSync(copy, targets[i])
    }
  }
  if (targets.some((path, i) => digest(path) !== before[i])) throw Error(`回滚后摘要不符 ${lock}`)
}

export function acquire(lock, targets) {
  try { mkdirSync(lock, { mode: 0o700 }) }
  catch (e) {
    if (e.code === 'EEXIST') throw Error(`检测到发布锁 ${lock}，请核对进程及恢复状态`)
    throw e
  }
  let owner = { version: 1, id: randomUUID(), host: hostname(), pid: process.pid, targets, state: 'reading' }
  try { writeFileSync(ownerPath(lock), JSON.stringify(owner), { flag: 'wx' }) }
  catch (e) { rmSync(lock, { recursive: true, force: true }); throw e }
  let closed = false, preserve = false, started = false
  return {
    commit(entries, check = () => {}) {
      if (closed || started) throw Error('发布事务已结束')
      started = true
      checkOwner(lock, owner)
      if (entries.length !== targets.length || entries.some((e, i) => e[1] !== targets[i])) throw Error('发布目标不一致')
      const after = entries.map(([source]) => {
        if (source === null) return null
        const hash = digest(source)
        if (hash === null) throw Error(`ENOENT 暂存文件缺失 ${source}`)
        return hash
      })
      const before = targets.map(digest)
      for (const [i, old] of before.entries()) {
        const backup = evidence(lock, i, old)
        if (old === null) writeFileSync(backup, '', { flag: 'wx' })
        else linkSync(targets[i], backup)
      }
      // 全部备份和新旧摘要就绪后才允许替换，最后一个目标始终为报告。
      const prepared = { ...owner, state: 'prepared', before, after }
      const tmp = join(lock, 'prepared.json')
      writeFileSync(tmp, JSON.stringify(prepared), { flag: 'wx' })
      renameSync(tmp, ownerPath(lock))
      owner = prepared
      check(false)
      try {
        for (const [i, [source, target]] of entries.entries()) {
          if (i === entries.length - 1) check(true)
          if (digest(target) !== before[i]) throw Error(`发布目标已改变 ${target}`)
          if (source !== null) renameSync(source, target)
          else if (before[i] !== null) unlinkSync(target)
        }
        if (targets.some((path, i) => digest(path) !== after[i])) throw Error('发布后摘要不符')
        check(true)
      } catch (error) {
        try {
          checkOwner(lock, owner)
          restore(lock, owner, validate(lock, owner))
        } catch (e) {
          preserve = true
          throw Error(`请核对 ${lock} 中的备份。回滚异常 ${e.message}`, { cause: error })
        }
        throw error
      }
    },
    close() {
      if (!closed && !preserve) release(lock, owner)
      closed = true
    },
  }
}

export function publish(entries, lock) {
  const tx = acquire(lock, entries.map(e => e[1]))
  try { tx.commit(entries) } finally { tx.close() }
}

// 由调用方从命令行路径推导允许的目标，不按锁内的任意路径读写。
export function recoverPublication(lock, layouts, confirm) {
  if (!stat(lock)) return 'clean'
  const owner = JSON.parse(ownerText(lock))
  const { version, id, host, pid, targets, state, before, after } = owner
  const layout = layouts.find(row => JSON.stringify(row.targets) === JSON.stringify(targets))
  if (version !== 1 || typeof id !== 'string' || !/^[\da-f-]{36}$/.test(id) || host !== hostname() ||
      !Number.isInteger(pid) || pid <= 0 || !layout) throw Error(`发布锁来源或目标不明 ${lock}`)
  try { process.kill(pid, 0); throw Error(`进程 ${pid} 仍在运行，保留发布锁 ${lock}`) }
  catch (e) { if (e.code !== 'ESRCH') throw e }

  const claim = join(lock, 'recovering')
  mkdirSync(claim, { mode: 0o700 })
  let released = false
  try {
    checkOwner(lock, owner)
    const allowed = new Set(['owner.json', 'recovering'])
    let result = 'unchanged'
    if (state === 'prepared') {
      const valid = hash => typeof hash === 'string' && /^[0-9a-f]{64}$/.test(hash)
      if (!Array.isArray(before) || !Array.isArray(after) || before.length !== targets.length || after.length !== targets.length ||
          before.some(h => h !== null && !valid(h)) || after.some((h, i) => i === layout.remove ? h !== null : !(i===layout.optional && h===null) && !valid(h))) {
        throw Error(`发布摘要证据不完整 ${lock}`)
      }
      before.forEach((old, i) => allowed.add(`${i}.${old === null ? 'absent' : 'previous'}`))
    } else if (state !== 'reading' || before || after) throw Error(`发布状态不明 ${lock}`)
    if (readdirSync(lock).some(name => !allowed.has(name))) throw Error(`发布锁内证据不明 ${lock}`)
    if (state === 'prepared') {
      const current = validate(lock, owner)
      if (current.every((hash, i) => hash === after[i])) {
        confirm(layout)
        result = 'committed'
      } else {
        restore(lock, owner, current)
        result = 'rolled-back'
      }
    }
    release(lock, owner)
    released = true
    return result
  } finally {
    if (!released) rmdirSync(claim)
  }
}
