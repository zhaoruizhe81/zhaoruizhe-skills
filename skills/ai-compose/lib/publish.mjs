import { existsSync, linkSync, lstatSync, mkdirSync, renameSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

// 同目录硬链接备份保留旧 inode。报告最后替换，作为一次完整发布的标志。
export function publish(entries, lock) {
  mkdirSync(lock, { mode: 0o700 })
  const replaced = []
  let rollbackError
  try {
    writeFileSync(join(lock, 'owner.json'), JSON.stringify({ pid: process.pid, targets: entries.map(e => e[1]) }))
    for (const [i, [source, target]] of entries.entries()) {
      const backup = join(lock, `${i}.previous`)
      const old = lstatSync(target, { throwIfNoEntry: false })
      if (old && !old.isFile()) throw Error(`发布目标须为普通文件 ${target}`)
      if (old) linkSync(target, backup)
      else writeFileSync(join(lock, `${i}.absent`), '')
      renameSync(source, target)
      replaced.push({ target, backup })
    }
  } catch (error) {
    for (const { target, backup } of replaced.reverse()) {
      try {
        if (existsSync(backup)) renameSync(backup, target)
        else rmSync(target)
      } catch (e) { rollbackError = e }
    }
    if (rollbackError) throw Error(`请核对 ${lock} 中的备份。回滚异常 ${rollbackError.message}`, { cause: error })
    throw error
  } finally {
    if (!rollbackError) rmSync(lock, { recursive: true, force: true })
  }
}
