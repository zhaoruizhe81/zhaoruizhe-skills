import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { callMcp } from '../src/generate/stdio.mjs';

const root = fileURLToPath(new URL('../', import.meta.url));
const engine = join(root, 'scripts/zee-rp');
const realCli = join(root, 'scripts/mcp_call.mjs');
const read = file => readFileSync(file, 'utf8');

// 临时服务走真实 stdio 边界，刻意把多字节字符拆到不同的写入中。
const server = String.raw`
import { createInterface } from 'node:readline';
import { writeFileSync, symlinkSync } from 'node:fs';
const { MODE, AXURE_BLANK_TEMPLATE, AXURE_TARGET_VERSION, AXURE_PANEL_TEMPLATE_NAME } = process.env;
const send = message => console.log(JSON.stringify({ jsonrpc: '2.0', ...message }));
let initialized = false;
for await (const line of createInterface({ input: process.stdin })) {
  const { id, method, params } = JSON.parse(line);
  if (MODE === 'exit') process.exit(17);
  if (MODE === 'malformed') { console.log('broken'); continue; }
  if (MODE === 'wrongId') { send({ id: 77, result: {} }); continue; }
  if (MODE === 'timeout') {
    process.on('SIGTERM', () => {});
    setInterval(() => {}, 1000);
    console.error('worker=' + process.pid);
    continue;
  }
  if (MODE === method) {
    send({ id, error: { code: -32602, message: '参数不合法', data: { detail: '完整诊断' } } });
    continue;
  }
  if (method === 'initialize') {
    send({ id, result: { serverInfo: { name: 'fake', version: '1' } } });
    continue;
  }
  if (method === 'notifications/initialized') { initialized = true; continue; }
  if (!initialized || method !== 'tools/call') process.exit(18);
  send({ method: 'notifications/message', params: { data: '处理中' } });
  const { output, text, overwrite } = params.arguments;
  if (output && MODE === 'link') symlinkSync(params.arguments.source, output);
  else if (output && MODE !== 'missing') writeFileSync(output, MODE === 'empty' ? '' : 'RP', { flag: 'wx' });
  const value = { text, overwrite, template: AXURE_BLANK_TEMPLATE, target: AXURE_TARGET_VERSION, panel: AXURE_PANEL_TEMPLATE_NAME };
  if (output) Object.assign(value, { output: MODE === 'mismatch' ? output + '.other' : output, status: 'completed' });
  if (MODE === 'queued') value.status = 'queued';
  if (MODE === 'failed') value.status = 'failed';
  const result = { isError: MODE === 'isError', content: [{ type: 'text', text: JSON.stringify(value) }] };
  if (MODE !== 'text') result.structuredContent = value;
  const data = Buffer.from(JSON.stringify({ jsonrpc: '2.0', id, result }) + '\n');
  const cut = data.indexOf('中') + 1;
  if (cut > 0) {
    process.stdout.write(data.subarray(0, cut));
    await new Promise(r => setTimeout(r, 30));
  }
  process.stdout.write(data.subarray(cut));
  if (MODE === 'lateExit') process.exitCode = 19;
}`;

function sandbox(t) {
  const preferred = join(tmpdir(), 'opencode');
  const dir = realpathSync(mkdtempSync(join(existsSync(preferred) ? preferred : tmpdir(), 'mcp-test-')));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const scripts = join(dir, 'scripts');
  const cli = join(scripts, 'mcp_call.mjs');
  mkdirSync(join(scripts, 'zee-rp/bin'), { recursive: true });
  mkdirSync(join(dir, 'src/core'), { recursive: true });
  copyFileSync(realCli, cli);
  symlinkSync(join(root, 'src/generate'), join(dir, 'src/generate'), 'dir');
  symlinkSync(join(root, 'src/core/io.mjs'), join(dir, 'src/core/io.mjs'));
  writeFileSync(join(dir, 'src/core/templates.mjs'), `export const prepareTemplate = version => ({ version, path: '/blank-' + version + '.rp' });`);
  writeFileSync(join(scripts, 'zee-rp/bin/mcp.mjs'), server);
  const source = join(dir, '源码.json');
  writeFileSync(source, '{"pages":[{"id":"home"}]}');
  let index = 0;
  function invoke({ args = {}, mode = '', tool = 'other', flags = [], env = {}, real = false } = {}) {
    const file = `args-${index++}.json`;
    writeFileSync(join(scripts, file), JSON.stringify(args));
    const argv = [real ? realCli : cli, tool, real ? join(scripts, file) : file, ...flags];
    const child = spawn(process.execPath, argv, { cwd: dir, timeout: 10_000, env: {
      ...process.env, TMPDIR: dir, TEMP: dir, TMP: dir, MODE: mode, AXURE_TARGET_VERSION: '11',
      AXURE_BLANK_TEMPLATE: join(dir, '不存在.rp'), AXURE_PANEL_TEMPLATE_NAME: '', ...env,
    } });
    let stdout = '', stderr = '';
    child.stdout.setEncoding('utf8').on('data', text => { stdout += text; });
    child.stderr.setEncoding('utf8').on('data', text => { stderr += text; });
    return new Promise((resolve, reject) => {
      child.on('error', reject);
      child.on('close', code => {
        try {
          const path = stderr.match(/^\[mcp\] result=(.+)$/m)?.[1];
          assert.ok(path?.startsWith(dir), stderr);
          resolve({ code, stdout, stderr, path, record: JSON.parse(read(path)) });
        } catch (error) { reject(error); }
      });
    });
  }
  const generate = (name, options = {}) => invoke({ tool: 'generate_prototype', ...options,
    args: { source, output: join(dir, `${name}.rp`), ...options.args } });
  return { dir, scripts, invoke, generate, source };
}

test('并行 CLI 相对 scripts 取参，保留跨块中文和完整长结果，旧结果只读', async t => {
  const { scripts, invoke } = sandbox(t);
  const old = join(scripts, 'mcp_last_result.json');
  writeFileSync(old, '旧结果');
  const text = '中文内容'.repeat(2000);
  const [a, b] = await Promise.all([invoke({ args: { text } }), invoke({ mode: 'text', args: { text: '中文' } })]);
  assert.equal(a.code, 0);
  assert.equal(b.code, 0);
  assert.notEqual(a.path, b.path);
  assert.equal(a.record.text, text);
  assert.equal(b.record.text, '中文');
  assert.equal(a.record.response.structuredContent.text, text);
  assert.ok(a.stdout.length < text.length);
  assert.equal(read(old), '旧结果');
});

test('指定结果文件竞争时只允许一个写入，失败者另存诊断', async t => {
  const { invoke, dir } = sandbox(t);
  const path = join(dir, '结果.json');
  const calls = await Promise.all(['甲', '乙'].map(text => invoke({ args: { text }, flags: ['--result', path] })));
  assert.deepEqual(calls.map(c => c.code).sort(), [0, 1]);
  assert.equal(calls.find(c => !c.code).path, path);
  assert.notEqual(calls.find(c => c.code).path, path);
  assert.deepEqual(JSON.parse(read(path)), calls.find(c => !c.code).record);
});

test('初始化和工具调用的 JSON-RPC 错误、工具失败和进程异常均非零退出', async t => {
  const { invoke } = sandbox(t);
  for (const mode of ['initialize', 'tools/call', 'isError', 'failed', 'exit', 'lateExit', 'malformed', 'wrongId']) {
    const { code, record } = await invoke({ mode });
    assert.equal(code, 1, mode);
    assert.equal(record.status, 'failed');
    if (['initialize', 'tools/call'].includes(mode)) {
      assert.match(record.message, /-32602/);
      assert.equal(record.response.error.data.detail, '完整诊断');
    }
    if (mode === 'exit') assert.match(record.message, /17/);
    if (mode === 'lateExit') assert.match(record.message, /19/);
  }
});

test('超时会清理忽略 SIGTERM 的服务', async t => {
  const { invoke } = sandbox(t);
  const { code, record, stderr } = await invoke({ mode: 'timeout', flags: ['--timeout-ms', '600'] });
  assert.equal(code, 1);
  assert.match(record.message, /超时/);
  const pid = Number(stderr.match(/worker=(\d+)/)?.[1]);
  assert.ok(pid > 0, stderr);
  assert.throws(() => process.kill(pid, 0), { code: 'ESRCH' });
  await assert.rejects(callMcp(join(engine, '不存在'), 'other', {}, { timeoutMs: 500 }), { code: 'ENOENT' });
});

test('源码默认 RP9，支持显式 RP11，覆盖环境旧值并尊重自定义面板名', async t => {
  const { generate, source } = sandbox(t);
  const a = await generate('默认', { args: { overwrite: true } });
  assert.equal(a.code, 0, a.stderr);
  assert.equal(a.record.target, '9');
  assert.equal(a.record.template, '/blank-9.rp');
  assert.equal(a.record.panel, '*');
  assert.equal(a.record.overwrite, false);
  assert.equal(read(a.record.output), 'RP');
  writeFileSync(source, '{"target":11}');
  const b = await generate('新版', { env: { AXURE_PANEL_TEMPLATE_NAME: 'Hours' } });
  assert.equal(b.code, 0, b.stderr);
  assert.equal(b.record.target, '11');
  assert.equal(b.record.template, '/blank-11.rp');
  assert.equal(b.record.panel, 'Hours');
});

test('生成需要 completed、匹配的 output 和独立非空文件', async t => {
  const { generate } = sandbox(t);
  for (const mode of ['queued', 'mismatch', 'empty', 'link', 'missing', 'isError']) {
    const { code, record } = await generate(mode, { mode });
    assert.equal(code, 1, mode);
    assert.equal(record.status, 'failed');
    assert.ok(record.response.structuredContent.output.endsWith(mode === 'mismatch' ? '.other' : '.rp'));
  }
});

test('生成预检保护原件、基线、旧构建目录、引擎和悬空链接，拒绝相对编译参数', async t => {
  const { generate, scripts, source, dir } = sandbox(t);
  const original = join(dir, '客户.rp');
  const baseline = join(dir, 'old.rp.baseline.json');
  writeFileSync(original, '原件');
  writeFileSync(baseline, '基线');
  mkdirSync(join(dir, '.prior.build-abc'));
  symlinkSync(join(dir, 'none'), join(dir, 'link.rp'));
  for (const args of [
    { output: original, overwrite: true }, { output: original, source: original }, { output: source },
    { output: join(scripts, 'zee-rp/test.rp') }, { output: 'relative.rp' }, { source: 'spec.json' },
    { output: join(dir, 'old.rp') }, { output: join(dir, 'prior.rp') }, { output: join(dir, 'link.rp') },
    { template: 'blank.rp' }, { async: true },
  ]) {
    const { code, record } = await generate('blocked', { args });
    assert.equal(code, 1, JSON.stringify(args));
    assert.equal(record.response, undefined);
  }
  assert.equal(read(original), '原件');
  assert.equal(read(baseline), '基线');
  assert.equal(read(source), '{"pages":[{"id":"home"}]}');
  const old = join(scripts, 'mcp_last_result.json');
  const misused = await generate('legacy', { flags: ['--result', old] });
  assert.equal(misused.code, 1);
  assert.equal(existsSync(old), false);
  assert.equal(existsSync(join(dir, 'legacy.rp')), false);
});

test('真实服务拒绝缺少 output 的生成请求，真实 CLI 转发工具错误并单独执行模板预检', async t => {
  const { invoke, generate, dir } = sandbox(t);
  const result = await callMcp(engine, 'generate_prototype', {}, {
    env: { ...process.env, AXURE_WRITE_ROOT: dir, PYTHONDONTWRITEBYTECODE: '1' }, timeoutMs: 10_000,
  });
  assert.equal(result.isError, true);
  assert.equal(result.structuredContent.status, 'failed');
  assert.match(result.structuredContent.message, /output/);
  const invalid = await invoke({ real: true, tool: 'nonexistent_mcp_tool' });
  assert.equal(invalid.code, 1);
  assert.equal(invalid.record.response.isError, true);
  assert.match(invalid.record.message, /nonexistent_mcp_tool/);
  const diagnostic = join(dir, '预检失败.json');
  const noTemplate = await generate('预检', { real: true, flags: ['--result', diagnostic] });
  assert.equal(noTemplate.code, 1);
  assert.match(noTemplate.record.message, /RP9/);
  assert.equal(noTemplate.path, diagnostic);
  assert.equal(existsSync(join(dir, '预检.rp')), false);
});
