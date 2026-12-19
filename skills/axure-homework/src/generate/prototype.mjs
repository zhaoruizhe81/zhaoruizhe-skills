import { execFileSync } from 'node:child_process';
import { lstatSync, readFileSync, readdirSync, realpathSync, statSync } from 'node:fs';
import { basename, dirname, extname, isAbsolute, join, relative, resolve, sep } from 'node:path';
import { checkDestination } from '../core/io.mjs';

// 兼容 /tmp → /private/tmp 等目录别名。末级始终用 lstat 检查，拒绝悬空链接。
function physicalDirectory(path) {
  if (lstatSync(path, { throwIfNoEntry: false })) return realpathSync.native(path);
  return join(physicalDirectory(dirname(path)), basename(path));
}

export function newDestination(engine, file) {
  const path = checkDestination(file);
  const physical = join(physicalDirectory(dirname(path)), basename(path));
  const rel = relative(realpathSync.native(engine), physical);
  if (!isAbsolute(rel) && rel !== '..' && !rel.startsWith(`..${sep}`)) {
    throw new Error(`禁止写入共享引擎 ${path}`);
  }
  return physical;
}

function sourceTarget(engine, args, timeoutMs) {
  const { spec, source, sourcePath, recipe } = args;
  if ([spec, source, sourcePath, recipe].filter(v => v !== undefined).length !== 1) {
    throw new Error('请指定且仅指定一个 source、sourcePath、spec 或 recipe');
  }
  if (recipe !== undefined) return 9;
  if (typeof spec === 'object' && spec !== null) return spec.target ?? 9;
  if (typeof spec === 'string' && spec.trimStart().startsWith('{')) return JSON.parse(spec).target ?? 9;
  const file = source ?? sourcePath ?? spec;
  if (!isAbsolute(file)) throw new Error('源码必须使用绝对路径');
  if (!statSync(file).isFile()) throw new Error(`源码必须是普通文件 ${file}`);
  // 与引擎使用同一个 DSL 解析器，避免把页面交互里的 target 当成版本。
  const text = file.endsWith('.rp1')
    ? execFileSync('python3', ['-B', join(engine, 'scripts/rp_language_cli.py'), 'dsl-to-json', '--spec', file], {
      encoding: 'utf8', timeout: timeoutMs, maxBuffer: 32 * 1024 * 1024, cwd: engine,
    })
    : readFileSync(file, 'utf8');
  return JSON.parse(text).target ?? 9;
}

export function prepareGeneration(engine, args, prepareTemplate, timeoutMs) {
  if (args.async) throw new Error('generate_prototype 必须同步完成，请移除 async');
  for (const key of ['output', 'source', 'sourcePath', 'template', 'baseRp']) {
    if (key === 'output' || args[key] !== undefined) {
      if (typeof args[key] !== 'string' || !isAbsolute(args[key])) throw new Error(`${key} 必须使用绝对路径`);
    }
  }
  if (extname(args.output).toLowerCase() !== '.rp') throw new Error('output 必须是新的 .rp 文件');
  const output = newDestination(engine, args.output);
  checkDestination(`${output}.baseline.json`);
  if (args.recipe) checkDestination(`${output.slice(0, -3)}.rp1`);
  // 引擎发布成功时会递归删除同前缀的旧构建目录，也可能删掉放在里面的源码。
  const prefix = `.${basename(output).slice(0, -3)}.build-`;
  if (lstatSync(dirname(output), { throwIfNoEntry: false }) &&
      readdirSync(dirname(output)).some(entry => entry.startsWith(prefix))) {
    throw new Error(`存在 ${prefix}* 构建产物，请换用新的 output 文件名`);
  }
  const target = sourceTarget(engine, args, timeoutMs);
  const { path, version } = prepareTemplate(target);
  if (args.template && realpathSync(args.template) !== realpathSync(path)) {
    throw new Error(`template 与已验证的 RP${version} 模板不同，请设置 AXURE_BLANK_TEMPLATE_RP${version}`);
  }
  const env = { ...process.env, AXURE_TARGET_VERSION: String(version), AXURE_BLANK_TEMPLATE: path };
  if (version === 9) env.AXURE_PANEL_TEMPLATE_NAME ||= '*';
  // 旧参数文件可能带 overwrite:true，显式关闭后引擎以 COPYFILE_EXCL 发布。
  return { args: { ...args, overwrite: false, output }, env };
}

export function verifyGeneration({ status, output }, expected) {
  if (status !== 'completed') throw new Error(`generate_prototype 需要 status=completed，收到 ${status}`);
  if (typeof output !== 'string' || !isAbsolute(output) || resolve(output) !== expected) {
    throw new Error(`generate_prototype 返回的 output 与请求不符，期望 ${expected}，收到 ${output}`);
  }
  const info = lstatSync(expected, { throwIfNoEntry: false });
  if (!info?.isFile() || !info.size || info.nlink !== 1) throw new Error(`未生成独立、非空的 .rp 文件 ${expected}`);
}
