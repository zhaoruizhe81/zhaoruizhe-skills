import fs from 'node:fs';
import path from 'node:path';
import { clean, maxLogBackups } from './store.js';

function readTail(file, n) {
  let fd;
  try { fd = fs.openSync(file, 'r'); }
  catch (e) {
    if (e.code === 'ENOENT') return [];
    throw e;
  }
  try {
    const {size} = fs.fstatSync(fd);
    // 写入时正文最多 180 个 UTF-16 码元，预留一行以丢弃窗口开头的残段。
    const buffer = Buffer.alloc(Math.min(size, (n + 1) * 1024));
    const start = size - buffer.length;
    let offset = 0;
    while (offset < buffer.length) {
      const count = fs.readSync(fd, buffer, offset, buffer.length - offset, start + offset);
      if (!count) break;
      offset += count;
    }
    const lines = buffer.toString('utf8', 0, offset).split(/\r?\n/);
    if (start) lines.shift();
    return lines.filter(Boolean).slice(-n).map(clean);
  } finally { fs.closeSync(fd); }
}

export function tailLogs(home, n) {
  if (!Number.isInteger(n) || n < 1 || n > 1000) throw new RangeError('行数应为 1 至 1000');
  const lines = [];
  for (let i = 0; i <= maxLogBackups && lines.length < n; i++) {
    const file = path.join(home, i ? `run.log.${i}` : 'run.log');
    lines.unshift(...readTail(file, n - lines.length));
  }
  return lines;
}
