import { execFileSync, spawnSync } from 'node:child_process';
import { randomInt } from 'node:crypto';
import { mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { setTimeout as delay } from 'node:timers/promises';
import { inspectAxure } from './axure.mjs';
import { publish } from './publish.mjs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { detectFileVersion, versionSpec } from '../../scripts/zee-rp/scripts/version.mjs';
import { audit } from '../audit/audit.mjs';
import { writeExclusive } from '../core/io.mjs';

// 仅隔离文档副本、备份和默认发布位置。Qt 窗口、系统权限等仍属当前登录会话。
export function prepareSession(input, base = tmpdir()) {
  const data = readFileSync(input);
  const version = detectFileVersion(data);
  const report = audit(data);
  if (report.verdict !== 'PASS') throw new Error('请先处理 audit_rp 报告的问题');
  const home = realpathSync(mkdtempSync(join(base, 'axure-')));
  for (const dir of ['Documents', 'Library/Preferences', 'Library/Caches', 'Library/Application Support']) {
    mkdirSync(join(home, dir), { recursive: true });
  }
  // 短名称避免发布对话框截断项目名，原文件仍由调用方保管。
  const name = 'A' + randomInt(100000, 1000000);
  const file = writeExclusive(join(home, name + '.rp'), data);
  const output = join(home, 'Documents', 'Axure', 'HTML', name);
  mkdirSync(output, { recursive: true });
  const args = ['-n', '-a', versionSpec(version).appPath, '--env', `HOME=${home}`,
    '--env', `CFFIXED_USER_HOME=${home}`, file];
  return { version, home, file, output, args };
}

export function openIsolated(input) {
  if (process.platform !== 'darwin') throw new Error('独立打开需要 macOS Axure');
  const { args, ...session } = prepareSession(input);
  execFileSync('/usr/bin/open', args, { timeout: 15000 });
  return { status: 'launched', ...session };
}

export function confirmLocal(snapshot, { file, output }, remainingMs) {
  const dir = mkdtempSync(join(tmpdir(), 'dialog-'));
  try {
    const script = fileURLToPath(new URL('./local-dialog.swift', import.meta.url));
    const result = spawnSync('/usr/bin/swift', [script, String(snapshot.pid), file, output, join(dir, 'dialog.png')],
      { encoding: 'utf8', timeout: Math.max(1, remainingMs), killSignal: 'SIGKILL' });
    if (result.status !== 0) throw result.error ?? new Error(result.stderr.trim() || '本地发布未确认');
    return true;
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

export async function publishIsolated(input) {
  const session = openIsolated(input);
  const deadline = Date.now() + 45000;
  try {
    while (Date.now() < deadline) {
      try {
        inspectAxure(session.version, Math.max(1, deadline - Date.now()), session.file);
        return { home: session.home, ...await publish({ ...session, confirmLocal }) };
      } catch (error) {
        if (!error.message.includes('AXDocument matches: 0,')) throw error;
        await delay(500);
      }
    }
    throw new Error('等待新文档超时，请检查新实例的启动窗口');
  } catch (error) {
    return { ...session, status: 'blocked', reason: error.message };
  }
}
