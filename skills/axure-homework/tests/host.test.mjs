import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, symlinkSync, utimesSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { decide } from '../src/runtime/dialogs.mjs';
import { checkPublication, project, publish } from '../src/runtime/publish.mjs';

const file = fileURLToPath(new URL('./fixtures/quick-win-rp11.rp', import.meta.url));
const cli = fileURLToPath(new URL('../scripts/axure_publish.mjs', import.meta.url));
const request = { ...project(file), output: '/private/tmp/指定目录' };
const doc = { kind: 'document', path: file, main: true, focused: true };
const menu = [{ title: '发布到 Axure Cloud(A)...', enabled: true }, { title: '生成原型文件(G)...', enabled: true }];
const ready = { version: 11, pid: 25, active: true, windows: [doc], menu };
const label = value => ({ role: 'AXStaticText', value });
const button = title => ({ role: 'AXButton', title, enabled: true });
const dialog = (output = request.output) => ({ kind: 'dialog', title: '发布项目', focused: true, controls: [
  label('Publishing "quick-win-rp11" locally to:'), { role: 'AXTextField', value: output }, button('发布到本地'),
] });
const modal = d => ({ ...ready, windows: [d, { ...doc, focused: false }], menu: [] });

function temporary(t) {
  const output = realpathSync(mkdtempSync(join(tmpdir(), 'ax-host-')));
  t.after(() => rmSync(output, { recursive: true, force: true }));
  return output;
}

function generate(output, generated = Date.now()) {
  const write = (rel, value) => writeFileSync(join(output, rel), value);
  const script = (method, fields) => `$axure.${method}(\n(function() {\nvar ${fields};\nreturn _creator();\n})());`;
  mkdirSync(join(output, 'data'), { recursive: true });
  write('index.html', '<html><body></body></html>');
  write('data/document.js', script('loadDocument', 'a="a.html",b="b.html"'));
  for (const [i, name] of ['a', 'b'].entries()) {
    mkdirSync(join(output, 'files', name), { recursive: true });
    write(`${name}.html`, `<html><body><script src="data/document.js"></script><script src="files/${name}/data.js"></script></body></html>`);
    write(`files/${name}/data.js`, script('loadCurrentPage',
      `b="url",urlVar="${name}.html",d="generationDate",e=new Date(${generated}),f="packageId",g="${request.pages[i].id}"`));
  }
}

test('RP9/11 只选指定版本的本地菜单，锁定进程、前台和完整文档路径', () => {
  assert.deepEqual(decide(ready, request), { press: 'menu', title: '生成原型文件(G)...' });
  const rp9 = { ...ready, version: 9, menu: [...menu, { title: '生成HTML文件...(H)', enabled: true }] };
  assert.equal(decide(rp9, { ...request, version: 9 }).title, '生成HTML文件...(H)');
  assert.equal(decide(rp9, request).stop, 'host-changed');
  assert.equal(decide(ready, request, 'dialog', 24).stop, 'host-changed');
  for (const change of [{ active: false }, { menu: [menu[0]] }, { menu: [...menu, menu[1]] },
    { windows: [{ ...doc, path: '/other/quick-win-rp11.rp' }] }, { windows: [{ ...doc, edited: true }] },
    { windows: [{ ...doc, focused: false }] }, { windows: [doc, doc] }, { windows: [doc, { kind: 'unknown' }] }]) {
    assert.ok(decide({ ...ready, ...change }, request).stop, JSON.stringify(change));
  }
});

test('恢复、升级、报错、保存、云发布和未知弹窗一律保留现场', () => {
  for (const [reason, text] of [
    ['recovery', 'Axure上一次可能未正常关闭。\r\n是否需要从备份中恢复文件？'], ['recovery', 'Recover Backup'],
    ['error', 'Report Error'], ['error', 'This file may be corrupted'], ['upgrade', 'Saving upgraded files'],
    ['save', '保存更改'], ['cloud', '发布到 Axure Cloud'], ['unknown', 'Warning'],
  ]) {
    const state = modal({ kind: 'dialog', title: '', controls: [label(text), button('是')] });
    for (const stage of ['ready', 'dialog', 'output']) assert.deepEqual(decide(state, request, stage), { stop: reason });
  }
});

test('预开的对话框必须能核实工程、完整路径、唯一按钮和焦点', () => {
  assert.deepEqual(decide(modal(dialog()), request), { press: 'local', title: '发布到本地' });
  for (const change of [d => { d.controls = [button(''), label('发布项目')]; }, d => { d.focused = false; },
    d => { d.controls[0] = label('Publishing "quick-win..." locally to:'); }, d => { d.controls[1].value += '/other'; },
    d => { d.controls[2].enabled = false; }, d => { d.controls.push(button('Publish Locally')); },
    d => { d.controls.push(button('Publish to Axure Cloud')); }, d => { d.controls[2] = button('Publish'); }]) {
    const d = dialog();
    change(d);
    assert.ok(decide(modal(d), request, 'dialog').stop);
  }
});

function fakeHost(states, press) {
  let time = Date.now() - 5000;
  return { now: () => time, sleep: async ms => { time += ms; }, press,
    inspect: () => states.length > 1 ? states.shift() : states[0] };
}

test('Qt 预开发布框只调用一次同步 confirmLocal，返回后只验收输出', async t => {
  const output = temporary(t);
  const qt = modal({ ...dialog(), controls: [button(''), label('发布项目')] });
  const host = fakeHost([qt, qt, { ...ready, active: false }], assert.fail);
  let calls = 0;
  const result = await publish({ file, output, timeoutMs: 3000, confirmLocal(snapshot, input, remainingMs) {
    calls++;
    assert.equal(snapshot, qt);
    assert.deepEqual(input, { ...request, output });
    assert.equal(remainingMs, 3000);
    generate(output);
  } }, host);
  assert.equal(result.status, 'completed', JSON.stringify(result));
  assert.equal(result.stage, 'output');
  assert.equal(calls, 1);
});

test('confirmLocal 仅在目标前台且唯一发布框无法从 AX 读取项目时启用，失败不重试', async t => {
  const output = temporary(t);
  const qt = modal({ ...dialog(), controls: [] });
  let calls = 0;
  function confirmLocal() { calls++; throw new Error('图像核实失败'); }
  for (const state of [modal(dialog('/other')), { ...qt, active: false }, { ...qt, windows: [...qt.windows, doc] },
    { ...qt, windows: [qt.windows[0], { ...doc, path: '/other.rp' }] },
    modal({ ...dialog(), title: 'Report Error', controls: [] }), modal({ ...dialog(), title: 'Axure Cloud', controls: [] })]) {
    const result = await publish({ file, output, confirmLocal }, fakeHost([state], assert.fail));
    assert.equal(result.status, 'blocked');
  }
  assert.equal(calls, 0);
  assert.equal((await publish({ file, output }, fakeHost([qt], assert.fail))).reason, 'unverified-project');
  const failed = await publish({ file, output, confirmLocal }, fakeHost([qt], assert.fail));
  assert.equal(failed.reason, '图像核实失败');
  assert.equal(calls, 1);
});

test('菜单只发一次，浏览器抢焦点后只读，连续两轮验证全部页面', async t => {
  const output = temporary(t), pressed = [];
  const host = fakeHost([ready, ready, modal(dialog(output)), { ...ready, active: false }], (_, action) => {
    pressed.push(action.press);
    if (action.press === 'local') generate(output);
  });
  const result = await publish({ file, output }, host);
  assert.equal(result.status, 'completed', JSON.stringify(result));
  assert.deepEqual(pressed, ['menu', 'local']);
  assert.equal(result.publication.pages.length, 2);
  assert.equal((await publish({ file, output }, host)).reason, 'output-not-empty');
  assert.deepEqual(pressed, ['menu', 'local']);
});

test('焦点抢占暂停，修正后从预开对话框重试，残缺输出超时保留缺页诊断', async t => {
  const output = temporary(t), pressed = [];
  const send = (_, action) => pressed.push(action.press);
  const lost = await publish({ file, output }, fakeHost([ready, { ...modal(dialog(output)), active: false }], send));
  assert.equal(lost.reason, 'focus-lost');
  assert.deepEqual(pressed, ['menu']);
  const retry = await publish({ file, output, timeoutMs: 1500 }, fakeHost([modal(dialog(output)), ready], send));
  assert.equal(retry.status, 'timeout');
  assert.deepEqual(retry.publication.missing, request.pages.map(p => p.name));
  assert.deepEqual(pressed, ['menu', 'local']);
});

test('拒绝历史时间、错页、额外 HTML、截断和符号链接，播放器允许保留模板时间', t => {
  const output = temporary(t), since = Date.now() - 10000;
  const verify = () => checkPublication({ ...request, output }, since);
  generate(output, since - 1);
  assert.equal(verify().ok, false);
  generate(output);
  utimesSync(join(output, 'index.html'), 1, 1);
  assert.equal(verify().ok, true);
  const data = join(output, 'files/b/data.js');
  for (const path of [data, join(output, 'b.html'), join(output, 'data/document.js')]) {
    utimesSync(path, 1, 1);
    assert.equal(verify().ok, false);
    generate(output);
  }
  const content = readFileSync(data, 'utf8');
  writeFileSync(data, content.replace(request.pages[1].id, request.pages[0].id));
  assert.deepEqual(verify().missing, [request.pages[1].name]);
  writeFileSync(data, content.slice(0, -1));
  assert.equal(verify().ok, false);
  generate(output);
  writeFileSync(join(output, 'other.html'), '<html></html>');
  assert.equal(verify().ok, false);
  rmSync(join(output, 'other.html'));
  rmSync(data);
  writeFileSync(join(output, 'outside.js'), content);
  symlinkSync(join(output, 'outside.js'), data);
  assert.equal(verify().ok, false);
});

test('watch 不调用 GUI，CLI 验证返回 0/1/2，缺失 data.js 可定位到源页', async t => {
  const output = temporary(t), host = fakeHost([], assert.fail);
  host.inspect = assert.fail;
  const advance = host.sleep;
  host.sleep = async ms => { generate(output); host.sleep = advance; await advance(ms); };
  const result = await publish({ mode: 'watch', file, output }, host);
  assert.equal(result.status, 'completed');
  const run = since => spawnSync(process.execPath, [cli, 'verify', file, '--output', output, '--since-ms', String(since)], { encoding: 'utf8' });
  assert.equal(run(result.sinceMs).status, 0);
  rmSync(join(output, 'files/a/data.js'));
  const partial = run(result.sinceMs);
  assert.equal(partial.status, 1);
  assert.deepEqual(JSON.parse(partial.stdout).publication.missing, ['Quick win']);
  assert.equal(run('NaN').status, 2);
});
