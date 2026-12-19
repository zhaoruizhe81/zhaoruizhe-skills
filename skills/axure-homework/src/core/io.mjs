import { closeSync, fsyncSync, linkSync, lstatSync, mkdtempSync, openSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { detectFileVersion } from '../../scripts/zee-rp/scripts/version.mjs';
import { audit } from '../audit/audit.mjs';

export function checkDestination(dst) {
  if (!dst) throw new Error('请指定新的输出文件');
  const path = resolve(dst);
  if (lstatSync(path, { throwIfNoEntry: false })) throw new Error(`输出已存在，禁止覆盖 ${path}`);
  return path;
}

// link 在同一文件系统内原子发布，另一进程抢先写入时返回 EEXIST。
export function writeExclusive(dst, data) {
  const path = checkDestination(dst);
  const dir = mkdtempSync(join(dirname(path), '.axure-'));
  try {
    const tmp = join(dir, 'output');
    const fd = openSync(tmp, 'wx', 0o600);
    try {
      writeFileSync(fd, data);
      fsyncSync(fd);
    } finally {
      closeSync(fd);
    }
    linkSync(tmp, path);
    return path;
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

function validatedReport(buffer) {
  const report = audit(buffer);
  const error = report.parseErrors[0] ?? report.coverageIssues[0];
  if (error) throw new Error(`文件解析不完整 ${JSON.stringify(error)}`);
  return report;
}

function verifyRepair(before, after) {
  // 支持分步修复。即使总数不变，换了位置的损坏也必须拦截。
  for (const key of ['danglingObjref', 'danglingExtref', 'orphanPaths', 'synthPages']) {
    const counts = new Map();
    const identity = issue => JSON.stringify([issue.record, issue.holder, issue.field, issue.target, issue.guid, issue.reason]);
    for (const issue of before[key]) {
      const id = identity(issue);
      counts.set(id, (counts.get(id) ?? 0) + 1);
    }
    for (const issue of after[key]) {
      const id = identity(issue);
      if (!counts.get(id)) throw new Error(`回读发现新增 ${key} ${JSON.stringify(issue)}`);
      counts.set(id, counts.get(id) - 1);
    }
  }
}

export function transformFile(src, dst, transform) {
  if (!src || !dst) throw new Error('需要输入路径和独立的输出路径');
  const path = checkDestination(dst);
  const original = readFileSync(src);
  const version = detectFileVersion(original);
  const before = validatedReport(original);
  const result = transform(Buffer.from(original));
  if (!Buffer.isBuffer(result) || detectFileVersion(result) !== version) throw new Error('变换结果无效或改变了文件版本');
  verifyRepair(before, validatedReport(result));
  if (!readFileSync(src).equals(original)) throw new Error('处理期间输入文件已改变');
  return writeExclusive(path, result);
}
