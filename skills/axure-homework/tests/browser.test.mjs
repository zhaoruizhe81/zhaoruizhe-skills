import assert from 'node:assert/strict';
import { existsSync, mkdirSync, mkdtempSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { findChromeExecutable } from '../scripts/zee-rp/studio/cdp.mjs';
import { createBrowser } from '../src/runtime/browser.mjs';

let skip = false;
try { findChromeExecutable(); } catch (error) { skip = error.message; }

function fixture(t) {
  const preferred = join(tmpdir(), 'opencode');
  const temp = mkdtempSync(join(existsSync(preferred) ? preferred : tmpdir(), 'browser-test-'));
  t.after(() => rmSync(temp, { force: true, recursive: true }));
  const dir = join(temp, '发布');
  mkdirSync(dir);
  writeFileSync(join(dir, '起 点.html'), `<!doctype html>
    <link rel="stylesheet" href="style.css">
    <div id="title">起点</div>
    <div id="panel">
      <div class="panel_state" data-label="first">
        <div data-label="field"><input value="初始值"></div>
        <select id="choice"><option>A</option><option>B</option></select>
        <button class="switch">切换</button>
      </div>
      <div class="panel_state" data-label="second" style="visibility:hidden">
        <a class="switch" href="终点.html?q=1#anchor">下一页</a>
      </div>
    </div>
    <div id="result">未触发</div>
    <input type="checkbox" id="check">
    <div id="disabled"><input disabled></div>
    <div id="covered"><button>遮挡</button><span></span></div>
    <script src="actions.js"></script>`);
  writeFileSync(join(dir, 'style.css'), `
    #covered {position:relative}
    #covered span {position:absolute;inset:0}
    .switch {display:block;margin-top:1200px}`);
  writeFileSync(join(dir, 'actions.js'), `
    const result = document.querySelector('#result');
    for (const type of ['input', 'change']) {
      document.addEventListener(type, e => result.textContent = type + '-' + e.target.value);
    }
    result.addEventListener('load', () => result.textContent = '加载');
    document.querySelector('button.switch').onclick = e => {
      if (!e.isTrusted) return;
      const states = document.querySelectorAll('.panel_state');
      states[0].style.visibility = 'hidden';
      states[1].style.visibility = 'visible';
    };`);
  writeFileSync(join(dir, '终点.html'), `<!doctype html><h1>终点</h1><div id="origin"></div>
    <script>
      document.querySelector('#origin').textContent = location.origin;
      window.onload = () => document.querySelector('h1').append('!');
    </script>`);
  return {
    dir, start: 'a', pages: { a: '起 点.html', b: '终点.html' }, timeoutMs: 4000,
    widgets: {
      a: { title: '#title' }, b: { title: 'h1' }, panel: '#panel', next: '.switch',
      field: '[data-label="field"]', result: '#result', choice: '#choice', disabled: '#disabled',
      covered: '#covered button', many: 'input[type=checkbox], select', missing: '#missing', invalid: '[',
      check: '#check', origin: '#origin',
    },
  };
}

test('发布目录之外的页面、重复映射和未知起点在启动前失败', async t => {
  const options = fixture(t);
  await assert.rejects(createBrowser({ ...options, start: 'absent' }), /未知初始页/);
  await assert.rejects(createBrowser({ ...options, pages: { a: '终点.html', b: '终点.html' } }), /映射重复/);
  await assert.rejects(createBrowser({ ...options, pages: { a: '../外部.html' } }), /无效的发布页/);
  if (process.platform !== 'win32') {
    writeFileSync(join(options.dir, '..', '外部.html'), '外部');
    symlinkSync('../外部.html', join(options.dir, '链接.html'));
    await assert.rejects(createBrowser({ ...options, pages: { a: '链接.html' } }), /无效的发布文件/);
  }
});

test('无头 Chrome 读取页面和面板，向控件发送事件并点击唯一可见项跨页', { skip, timeout: 30000 }, async t => {
  const browser = await createBrowser(fixture(t));
  t.after(() => browser.close());
  const read = (widget, property = 'text') => browser.read({ widget, property });
  assert.equal(await browser.read({ page: true }), 'a');
  assert.equal(await read('title'), '起点');
  assert.equal(await read('panel', 'state'), 'first');
  assert.equal(await read('field', 'enabled'), true);
  assert.equal(await read('disabled', 'enabled'), false);
  assert.equal(await read('field', 'value'), '初始值');
  await browser.act({ event: 'load', target: 'result' });
  assert.equal(await read('result'), '加载');
  const value = `中文 ' " \\ \\n`;
  await browser.act({ event: 'input', target: 'field', value });
  assert.equal(await read('result'), `input-${value}`);
  assert.equal(await read('field', 'value'), value);
  assert.equal(await read('field'), value);
  await browser.act({ event: 'change', target: 'choice', value: 'B' });
  assert.equal(await read('result'), 'change-B');
  await browser.act({ event: 'change', target: 'check', value: true });
  assert.equal(await read('check', 'value'), true);
  await browser.act({ event: 'click', target: 'next' });
  assert.equal(await read('panel', 'state'), 'second');
  assert.equal(await read('field', 'visible'), false);
  await assert.rejects(read('field', 'value'), /可见 0 个/);
  await browser.act({ event: 'click', target: 'next' });
  assert.equal(await browser.read({ page: true }), 'b');
  assert.equal(await read('title'), '终点!');
  await browser.act({ event: 'load', target: 'page' });
  assert.equal(await read('title'), '终点!!');
  const origin = await read('origin');
  assert.match(origin, /^http:\/\/127\.0\.0\.1:\d+$/);
  await browser.close();
  await browser.close();
  await assert.rejects(fetch(origin, { signal: AbortSignal.timeout(1000) }), error => error.cause?.code === 'ECONNREFUSED');
  await assert.rejects(browser.read({ page: true }), /已关闭/);
});

test('文本输入通过真实按键解除占位，提交只触发一次，支持替换和清空', { skip, timeout: 30000 }, async t => {
  const options = fixture(t);
  writeFileSync(join(options.dir, '起 点.html'), `<!doctype html>
    <div data-label="field"><input value="提示"></div>
    <button>确认</button><div id="result">等待</div>
    <textarea>原文</textarea><pre id="commit">等待</pre>
    <script>
      const field = document.querySelector('input');
      let hint = true, edits = 0, clicks = 0, saved;
      field.onkeydown = e => {
        if (e.isTrusted && hint) { field.value = ''; hint = false; }
      };
      field.oninput = e => { if (e.isTrusted) edits++; };
      field.onkeyup = e => { if (e.isTrusted && !hint) saved = field.value; };
      document.querySelector('button').onclick = () => {
        document.querySelector('#result').textContent = [++clicks, edits, hint ? '' : saved].join('/');
      };
      document.querySelector('textarea').onchange = e => {
        if (e.isTrusted) document.querySelector('#commit').textContent = e.target.value || '空';
      };
    </script>`);
  Object.assign(options.widgets, { submit: 'button', notes: 'textarea', commit: '#commit' });
  const browser = await createBrowser(options);
  t.after(() => browser.close());
  await browser.act({ event: 'input', target: 'field', value: '分组讨论' });
  assert.equal(await browser.read({ widget: 'field', property: 'value' }), '分组讨论');
  await browser.act({ event: 'click', target: 'submit' });
  assert.equal(await browser.read({ widget: 'result', property: 'text' }), '1/1/分组讨论');
  for (const value of ['两行\n文本', '']) {
    await browser.act({ event: 'change', target: 'notes', value });
    assert.equal(await browser.read({ widget: 'notes', property: 'value' }), value);
    assert.equal(await browser.read({ widget: 'commit', property: 'text' }), value || '空');
  }
});

test('查找和属性错误不会变成假值，禁用或遮挡的控件不会被点击', { skip, timeout: 30000 }, async t => {
  const browser = await createBrowser(fixture(t));
  t.after(() => browser.close());
  const read = (widget, property) => browser.read({ widget, property });
  await assert.rejects(read('unknown', 'visible'), /未配置/);
  await assert.rejects(read('invalid', 'visible'), /selector/i);
  await assert.rejects(read('missing', 'visible'), /匹配 0 个/);
  await assert.rejects(read('many', 'text'), /可见 2 个/);
  await assert.rejects(read('title', 'value'), /表单控件/);
  await assert.rejects(read('title', 'state'), /面板状态/);
  await assert.rejects(read('title', 'unknown'), /未知操作/);
  await assert.rejects(browser.act({ event: 'click', target: 'disabled' }), /禁用/);
  await assert.rejects(browser.act({ event: 'click', target: 'covered' }), /遮挡/);
  await assert.rejects(browser.act({ event: 'input', target: 'disabled', value: 'X' }), /禁用/);
});

test('渲染停滞时页面加载在限时内失败', { skip, timeout: 30000 }, async t => {
  const options = fixture(t);
  writeFileSync(join(options.dir, '起 点.html'), '<script>window.requestAnimationFrame = () => 0</script>');
  await assert.rejects(createBrowser({ ...options, timeoutMs: 800 }), /timeout|超时/);
});
