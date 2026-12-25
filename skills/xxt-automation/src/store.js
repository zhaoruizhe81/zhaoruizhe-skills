import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { randomUUID } from 'node:crypto';
import lockfile from 'proper-lockfile';

export const defaults = {
  timeoutMs: 30000, stallMs: 60000, retries: 2, settleMs: 5000,
  logMaxBytes: 5 * 1024 * 1024, logBackups: 3,
};
export const maxLogBackups = 10;
const ranges = {
  timeoutMs: [1000, 600000], stallMs: [1000, 600000], retries: [0, 5], settleMs: [0, 600000],
  logMaxBytes: [1024, 100 * 1024 * 1024], logBackups: [0, maxLogBackups],
};

function rotate(file, backups) {
  for (let i = maxLogBackups; i > backups; i--) fs.rmSync(`${file}.${i}`, {force:true});
  if (!backups) return fs.unlinkSync(file);
  for (let i = backups; i > 1; i--) {
    const previous = `${file}.${i - 1}`;
    if (fs.existsSync(previous)) fs.renameSync(previous, `${file}.${i}`);
    else fs.rmSync(`${file}.${i}`, {force:true});
  }
  fs.renameSync(file, `${file}.1`);
}

export function storage(dir = process.env.XXT_HOME || path.join(os.homedir(), '.xxt'), notify = console.log) {
  const home = path.resolve(dir);
  fs.mkdirSync(home, { recursive: true, mode: 0o700 });
  const file = key => path.join(home, `${key}.json`);
  const logFile = path.join(home, 'run.log');
  let logConfig;
  function read(key, fallback) {
    try { return JSON.parse(fs.readFileSync(file(key), 'utf8')); }
    catch (e) {
      if (e.code === 'ENOENT') return fallback;
      throw new Error(`读取失败，请检查 ${file(key)}`);
    }
  }
  function write(key, value) {
    const temp = file(key) + '.' + randomUUID();
    fs.writeFileSync(temp, JSON.stringify(value, null, 2) + '\n', { mode: 0o600 });
    fs.renameSync(temp, file(key));
    if (key === 'config') logConfig = undefined;
  }
  function remove(key) {
    fs.rmSync(file(key), {force:true});
    if (key === 'config') logConfig = undefined;
  }
  function config() {
    logConfig = undefined;
    const cfg = { ...defaults, ...read('config', {}) };
    for (const [key, [min, max]] of Object.entries(ranges)) {
      if (!Number.isInteger(cfg[key]) || cfg[key] < min || cfg[key] > max)
        throw new Error(`配置值无效 ${key}`);
    }
    logConfig = {logMaxBytes:cfg.logMaxBytes, logBackups:cfg.logBackups};
    return cfg;
  }
  async function exclusive(fn) {
    let release;
    const lockfilePath=path.join(home,'active.lock');
    // A busy event loop can delay heartbeat updates while the player still owns Chromium.
    if (fs.existsSync(lockfilePath)) {
      for (const key of ['media-job','tasks']) {
        const pid=read(key)?.pid;
        if (!Number.isSafeInteger(pid) || pid<=0) continue;
        try { process.kill(pid,0); } catch (e) { if (e.code==='ESRCH') continue; throw e; }
        throw Object.assign(new Error('播放进程仍在运行并占用会话，请先核对任务状态'),{code:'ELOCKED'});
      }
    }
    try { release = await lockfile.lock(home, {lockfilePath, stale: 10000}); }
    catch (e) {
      if (e.code === 'ELOCKED') throw Object.assign(new Error('已有任务占用会话。异常退出后请等 10 秒再试'), {code:e.code});
      throw e;
    }
    try { return await fn(); } finally { await release(); }
  }
  function log(text) {
    const {logMaxBytes, logBackups} = logConfig ?? config();
    const safe = clean(text);
    const line = `${new Date().toISOString()} ${safe}\n`;
    const size = fs.statSync(logFile, {throwIfNoEntry:false})?.size ?? 0;
    if (size + Buffer.byteLength(line) > logMaxBytes) rotate(logFile, logBackups);
    fs.appendFileSync(logFile, line, {mode: 0o600});
    notify(safe);
  }
  return { home, read, write, config, exclusive, log, remove };
}

export function clean(text) {
  return String(text).replace(/https?:\/\/\S+/gi, '[网址]').replace(/[\x00-\x1f\x7f]/g, ' ').slice(0, 180);
}

export function message(e) {
  if (e.code === 'AUTH') return '登录失效，请运行 xxt login，再执行 xxt resume';
  if (e.name === 'TimeoutError') return '页面加载超时';
  if (/Executable doesn't exist/.test(e.message)) return '缺少浏览器，请在项目目录执行 npx playwright install chromium';
  return clean(e.message.split('\n')[0]);
}

export function exitCode(e) {
  const code = {AUTH:3, LOGIN:3, MANUAL:4, ELOCKED:5, STRUCTURE:7, ARGS:8}[e.code];
  if (Number.isInteger(code)) return code;
  if (e.name === 'TimeoutError' || /net::ERR_|加载超时|播放卡顿/.test(e.message) ||
      /^(ECONNRESET|ECONNREFUSED|ETIMEDOUT|ENOTFOUND|EAI_AGAIN)$/.test(e.code)) return 6;
  if (/章节目录发生变化|未读取到章节/.test(e.message)) return 7;
  return 1;
}
