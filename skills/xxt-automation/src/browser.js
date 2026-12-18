import { chromium } from 'playwright';
import { createHash } from 'node:crypto';
import { setTimeout as sleep } from 'node:timers/promises';

export function identity(state) {
  const user = state?.cookies.find(c => c.name === '_uid' && /(^|\.)chaoxing\.com$/.test(c.domain) && /^[1-9]\d*$/.test(c.value));
  return user && createHash('sha256').update(user.value).digest('hex');
}

export async function launch(headless = false, managed = false) {
  return chromium.launch({channel:'chromium', headless, handleSIGINT:!managed, handleSIGTERM:!managed});
}

export async function login(db, notify = console.log) {
  const browser = await launch();
  try {
    const context = await browser.newContext();
    const page = await context.newPage();
    notify('请在浏览器选择扫码或手动登录，成功后窗口自动关闭。');
    await page.goto('https://passport2.chaoxing.com/login', {waitUntil:'domcontentloaded', timeout:db.config().timeoutMs});
    const until = Date.now() + 300000;
    while (Date.now() < until && context.pages().length) {
      const state = await context.storageState();
      const account = identity(state);
      if (account &&
          context.pages().some(p => !/passport|login/i.test(p.url()) && /^https?:\/\/[^/]*\.chaoxing\.com\//.test(p.url()))) {
        if (db.read('session')?.account !== account) {
          db.remove('courses');
          db.remove('tasks');
        }
        db.write('session', {account, state});
        notify('登录成功，执行 xxt list 查看课程');
        return;
      }
      await sleep(500);
    }
    throw Object.assign(new Error('登录取消或超时，原会话未变更'), {code:'MANUAL'});
  } finally { await browser.close(); }
}

export function session(db) {
  const saved = db.read('session');
  if (!saved?.account || identity(saved.state) !== saved.account) throw Object.assign(new Error('请登录'), {code:'AUTH'});
  return saved;
}

export async function withPage(db, signal, fn, managed = false) {
  const saved = session(db);
  const browser = await launch(false, managed);
  const close = () => browser.close().catch(() => {});
  signal.addEventListener('abort', close, {once:true});
  try {
    signal.throwIfAborted();
    const ctx = await browser.newContext({storageState:saved.state});
    ctx.setDefaultTimeout(db.config().timeoutMs);
    const page = await ctx.newPage();
    const result = await fn(page);
    const state = await ctx.storageState();
    if (identity(state) !== saved.account) throw Object.assign(new Error('账号变更'), {code:'AUTH'});
    db.write('session', {account:saved.account, state});
    return result;
  } finally {
    signal.removeEventListener('abort', close);
    await close();
  }
}
