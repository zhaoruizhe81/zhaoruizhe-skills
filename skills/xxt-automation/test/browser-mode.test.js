import test from 'node:test';
import assert from 'node:assert/strict';
import { chromium } from 'playwright';
import { launch } from '../src/browser.js';

// 读取 chrome://version 展示的真实启动参数；调用方只输出布尔值，不输出参数全文。
async function browserArgs(browser) {
  const page = await browser.newPage();
  try {
    await page.goto('chrome://version/');
    const raw = await page.$eval('#command_line', el => el.textContent);
    return raw.trim().split(/\s+/);
  } finally {
    await page.close().catch(() => {});
  }
}

test('launch() 默认真实 Chromium 无头且静音', async t => {
  const browser = await launch();
  try {
    assert.equal(browser.browserType().name(), 'chromium');
    const args = await browserArgs(browser);
    const headless = args.includes('--headless');
    const muted = args.includes('--mute-audio');
    t.diagnostic(`默认启动：--headless=${headless} --mute-audio=${muted}`);
    assert.ok(headless, '默认启动应带 --headless');
    assert.ok(muted, '默认启动应带 --mute-audio');
  } finally {
    await browser.close().catch(() => {});
  }
});

test('launch({headless:true,muted:false}) 无头时不带 --mute-audio', async t => {
  const browser = await launch({ headless: true, muted: false });
  try {
    const args = await browserArgs(browser);
    const headless = args.includes('--headless');
    const muted = args.includes('--mute-audio');
    t.diagnostic(`显式有声无头：--headless=${headless} --mute-audio=${muted}`);
    assert.ok(headless, '显式无头应带 --headless');
    assert.equal(muted, false, 'muted:false 时实际进程参数不应含 --mute-audio');
  } finally {
    await browser.close().catch(() => {});
  }
});

test('launch({headless:false}) 有窗口仍默认静音', async () => {
  const original = chromium.launch;
  let captured;
  const fake = { marker: 'mock-browser' };
  chromium.launch = async options => {
    captured = options;
    return fake;
  };
  try {
    const browser = await launch({ headless: false });
    assert.equal(browser, fake, '应返回 chromium.launch 的结果');
  } finally {
    chromium.launch = original;
  }
  assert.equal(captured?.headless, false, '显式有窗口应传 headless:false');
  const args = Array.isArray(captured?.args) ? captured.args : [];
  assert.ok(args.includes('--mute-audio'), '有窗口默认仍应带 --mute-audio');
  if (Array.isArray(captured?.ignoreDefaultArgs)) {
    assert.equal(captured.ignoreDefaultArgs.includes('--mute-audio'), false, '不应忽略静音参数');
  }
});
