import { lstatSync, readFileSync, readdirSync, realpathSync } from 'node:fs';
import { isAbsolute, join, normalize } from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';
import { readRp } from '../../scripts/zee-rp/scripts/rp-read.mjs';
import { detectFileVersion } from '../../scripts/zee-rp/scripts/version.mjs';
import { inspectAxure, pressAxure } from './axure.mjs';
import { decide } from './dialogs.mjs';

export function project(file) {
  if (!file || !isAbsolute(file) || !/\.rp$/i.test(file) || !lstatSync(file).isFile()) throw new Error('需要 .rp 文件的绝对路径');
  file = realpathSync.native(file);
  const bytes = readFileSync(file);
  const version = detectFileVersion(bytes);
  const rp = readRp(bytes);
  const keys = new Map(rp.packages.filter(p => p.className === 'Axure:Page').map(p => [p.record, p.key]));
  const pages = rp.pages.map(p => ({ name: p.name, id: keys.get(p.record) }));
  if (!pages.length || pages.some(p => !p.name || !p.id) || new Set(pages.map(p => p.id)).size !== pages.length || rp.problems.length) {
    throw new Error(`工程页面解析不完整 ${JSON.stringify(rp.problems.slice(0, 3))}`);
  }
  return { file, version, pages };
}

function directory(output) {
  if (!output || !isAbsolute(output) || !lstatSync(output).isDirectory()) throw new Error('需要已存在的独立输出目录绝对路径');
  return realpathSync.native(output);
}

function stamp(stat) {
  return [stat.dev, stat.ino, stat.size, stat.mtimeMs, stat.ctimeMs].join(':');
}

function assertSince(ms) {
  if (!Number.isSafeInteger(ms) || ms < 1e12 || ms > Date.now()) throw new Error('需要本次发布前的毫秒时间戳');
}

// 不执行发布物的 JS。两版均以页面 packageId 对应 .rp 清单 key，避免同名项目或错页通过。
export function checkPublication({ output, pages }, sinceMs) {
  assertSince(sinceMs);
  const root = directory(output);
  const files = new Map();
  const issues = [];
  const found = [];
  function validate(rel, fresh) {
    if (isAbsolute(rel) || normalize(rel) !== rel || rel.startsWith('../')) throw new Error(`资源路径无效 ${rel}`);
    const path = join(root, rel);
    const stat = lstatSync(path);
    if (!stat.isFile() || stat.nlink !== 1 || realpathSync.native(path) !== path || !stat.size) throw new Error(`无效文件 ${rel}`);
    if (fresh && Math.floor(stat.mtimeMs) < sinceMs) throw new Error(`历史文件 ${rel}`);
    files.set(rel, stamp(stat));
    return path;
  }
  function html(rel, fresh) {
    const body = readFileSync(validate(rel, fresh), 'utf8').trim().replace(/<!--[\s\S]*?-->/g, '').trim();
    if (!/<html\b/i.test(body) || !/<\/body>\s*<\/html>$/i.test(body)) throw new Error(`HTML 不完整 ${rel}`);
    for (const [, ref] of body.matchAll(/<(?:script|img|link)\b[^>]*?\s(?:src|href)=["']([^"']+)["']/gi)) {
      if (/^(?:https?:|data:|\/\/|#)/i.test(ref)) continue;
      const local = decodeURIComponent(ref.split(/[?#]/)[0]);
      if (!files.has(local)) validate(local, false);
    }
    return body;
  }
  function script(rel, method) {
    const js = readFileSync(validate(rel, true), 'utf8').trim();
    if (!js.startsWith(`$axure.${method}(`) || !js.endsWith('})());')) throw new Error(`脚本不完整 ${rel}`);
    return js;
  }
  try {
    // 播放器入口从安装包复制，保留了模板的 mtime。生成时间只检查动态文件。
    html('index.html', false);
    const manifest = script('data/document.js', 'loadDocument');
    const htmlNames = readdirSync(root).filter(n => /\.html$/i.test(n) && !/^(?:index|start|start_c_1|start_with_pages)\.html$/i.test(n));
    if (htmlNames.length !== pages.length) issues.push(`页面 HTML 数量 ${htmlNames.length}/${pages.length}`);
    const base = join(root, 'files');
    if (!lstatSync(base).isDirectory()) throw new Error('files 目录无效');
    const folders = readdirSync(base, { withFileTypes: true }).filter(e => e.name !== '.DS_Store');
    if (folders.length !== pages.length) issues.push(`页面目录数量 ${folders.length}/${pages.length}`);
    for (const folder of folders) {
      const name = folder.name;
      const url = `${name}.html`, data = `files/${name}/data.js`;
      try {
        if (!folder.isDirectory() || !htmlNames.includes(url)) throw new Error(`缺少匹配的页面 ${url}`);
        const body = html(url, true);
        const js = script(data, 'loadCurrentPage');
        const id = /="packageId",\w+="([a-f0-9]{32})"/i.exec(js)?.[1];
        const page = pages.find(p => p.id === id);
        if (!page || found.some(p => p.id === id)) throw new Error(`页面标识不匹配 ${data}`);
        const generated = Number(/="generationDate",\w+=new Date\(([\d.]+)\)/.exec(js)?.[1]);
        if (!Number.isFinite(generated) || generated < sinceMs) throw new Error(`生成时间无效 ${data}`);
        const sources = [...body.matchAll(/<script\b[^>]*\bsrc=["']([^"']+)["']/gi)].map(m => m[1]);
        const pageUrl = /="url",[\w$]+=("(?:[^"\\]|\\.)*")/.exec(js)?.[1];
        if (!sources.includes(data) || !sources.includes('data/document.js') || !manifest.includes(JSON.stringify(url)) ||
            pageUrl !== JSON.stringify(url)) throw new Error(`页面引用不匹配 ${url}`);
        found.push({ ...page, html: url, data });
      } catch (error) { issues.push(error.message); }
    }
  } catch (error) { issues.push(error.message); }
  const missing = pages.filter(p => !found.some(f => f.id === p.id)).map(p => p.name);
  return { ok: !issues.length && !missing.length, issues, missing, pages: found, signature: JSON.stringify([...files].sort()) };
}

const system = { inspect: inspectAxure, press: pressAxure, now: Date.now, sleep };

// confirmLocal(snapshot, request, remainingMs) 仅供 Qt 外部识别器同步复核并执行一次本地发布，失败应抛错。
export async function publish({ file, output, mode = 'publish', timeoutMs = 120000, confirmLocal }, host = system) {
  if (!['publish', 'watch'].includes(mode) || !Number.isSafeInteger(timeoutMs) || timeoutMs < 1 || timeoutMs > 2147483647) {
    throw new Error('模式或超时参数无效');
  }
  const request = { ...project(file), output: directory(output) };
  const original = stamp(lstatSync(request.file));
  const dir = lstatSync(request.output);
  const deadline = host.now() + timeoutMs;
  const remaining = () => deadline - host.now();
  let stage = mode === 'watch' ? 'output' : 'ready';
  let sinceMs = host.now(), pid, snapshot, last, signature;
  const actions = [];
  const result = (status, reason) => ({ status, reason, stage, mode, pid, file: request.file, version: request.version,
    output: request.output, sinceMs, actions, publication: last, snapshot: reason ? snapshot : undefined });
  try {
    if (readdirSync(request.output).length) return result('blocked', 'output-not-empty');
    do {
      const current = lstatSync(request.output);
      if (dir.dev !== current.dev || dir.ino !== current.ino || directory(request.output) !== request.output) {
        return result('blocked', 'output-changed');
      }
      if (stamp(lstatSync(request.file)) !== original) return result('blocked', 'input-changed');
      if (stage !== 'output' && readdirSync(request.output).length) return result('blocked', 'output-not-empty');
      let action = { check: true };
      if (mode === 'publish') {
        if (remaining() <= 0) break;
        snapshot = host.inspect(request.version, remaining(), request.file);
        action = decide(snapshot, request, stage, pid);
        // 只有 decide 通过宿主、文档、单一发布弹窗和焦点检查后才可能返回此原因。
        if (action.stop === 'unverified-project' && typeof confirmLocal === 'function') action = { press: 'confirmLocal' };
        if (action.stop) return result('blocked', action.stop);
        pid ??= snapshot.pid;
      }
      if (remaining() <= 0) break;
      if (action.press) {
        if (action.press !== 'menu') sinceMs = host.now();
        actions.push({ ...action, at: host.now() });
        if (action.press === 'confirmLocal') {
          const confirmed = confirmLocal(snapshot, request, remaining());
          if (confirmed === false || confirmed?.then) throw new Error('confirmLocal 需要同步确认');
        } else host.press(snapshot, action, request, remaining());
        stage = action.press === 'menu' ? 'dialog' : 'output';
      } else if (action.check) {
        const check = checkPublication(request, sinceMs);
        const { signature: next, ...report } = check;
        last = report;
        if (last.ok && signature === next && remaining() > 0) return result('completed');
        signature = last.ok ? next : undefined;
      } else signature = undefined;
      if (remaining() > 0) await host.sleep(Math.min(500, remaining()));
    } while (remaining() > 0);
    return result('timeout', 'deadline');
  } catch (error) {
    return result(error.code === 'ETIMEDOUT' ? 'timeout' : 'blocked', error.message);
  }
}
