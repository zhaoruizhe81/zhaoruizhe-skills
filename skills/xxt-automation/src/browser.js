import { chromium } from 'playwright';
import { createHash, randomUUID } from 'node:crypto';
import { setTimeout as sleep } from 'node:timers/promises';
import { signIn } from './signin.js';
import { inspect, listCourses } from './catalog.js';
import * as vault from './vault.js';

export function identity(state) {
  const user = state?.cookies.find(c => c.name === '_uid' && /(^|\.)chaoxing\.com$/.test(c.domain) && /^[1-9]\d*$/.test(c.value));
  return user && createHash('sha256').update(user.value).digest('hex');
}

export async function launch({headless=true, muted=true, managed=false} = {}) {
  // Playwright 默认仅在无头模式添加 --mute-audio。
  return chromium.launch({channel:'chromium', headless, handleSIGINT:!managed, handleSIGTERM:!managed,
    ...(!headless && muted && {args:['--mute-audio']}),
    ...(headless && !muted && {ignoreDefaultArgs:['--mute-audio']})});
}

function spaceReady() {
  if (!/(^|\.)chaoxing\.com$/.test(location.hostname)) return false;
  const visible = globalThis.__xxtVisible;
  if (!visible) return false;
  for (const el of document.querySelectorAll('a[href],[data-url],[data-courseid],[courseid]')) {
    const url = el.dataset.url || el.getAttribute('href') || '';
    if ((el.dataset.courseid || el.getAttribute('courseid') || /[?&]courseid=\d+/i.test(url)) &&
        (el.dataset.clazzid || el.getAttribute('clazzid') || /[?&](clazz|class)id=\d+/i.test(url)) && visible(el)) return true;
  }
  const walker = document.createTreeWalker(document.body ?? document,NodeFilter.SHOW_TEXT);
  const labels = new Set();
  for (let node; (node=walker.nextNode());) {
    const text = node.data.trim();
    if (!/课程|收件箱/.test(text) || !visible(node.parentElement)) continue;
    if (/暂无课程|暂无加入的课程|还没有课程|^我的课程$/.test(text)) return true;
    labels.add(text);
  }
  return labels.has('课程') && labels.has('收件箱');
}

async function checkSpace(ctx,account,timeoutMs) {
  const page = await ctx.newPage();
  try {
    const response = await page.goto('https://i.mooc.chaoxing.com/space/index',{waitUntil:'load',timeout:timeoutMs});
    if (!response?.ok()) throw new Error('会话检查失败');
    // 初始页面可能先显示缓存课程，再异步提示登录失效。
    const start = Date.now();
    for (;;) {
      const elapsed = Date.now()-start;
      const frames = await inspect(page,spaceReady);
      if (elapsed>=1000 && /^https:\/\/i\.mooc\.chaoxing\.com\/space\//.test(page.url()) && frames.some(f=>f.data)) break;
      if (elapsed>=Math.min(timeoutMs,5000)) throw Object.assign(new Error('未能确认个人空间'),{code:'STRUCTURE'});
      await sleep(200);
    }
    const state = await ctx.storageState();
    if (identity(state)!==account) throw Object.assign(new Error('个人空间身份不匹配'),{code:'AUTH'});
    return state;
  } finally { await page.close().catch(()=>{}); }
}

async function verifiedSignIn(browser,options,expected) {
  const ctx = await browser.newContext();
  let next;
  try { next = await signIn(ctx,identity,options); }
  finally { await ctx.close().catch(()=>{}); }
  if (expected && next.account!==expected) throw Object.assign(new Error('重登身份不匹配，保留原会话'),{code:'LOGIN'});
  const restored = await browser.newContext({storageState:next.state});
  try {
    next.state = await checkSpace(restored,next.account,options.timeoutMs);
    return next;
  } catch(e) {
    if (e.code==='AUTH') throw Object.assign(new Error('登录后会话无效，保留原会话'),{code:'LOGIN'});
    throw e;
  } finally { await restored.close().catch(()=>{}); }
}

export async function login(db, notify = console.log, options = {}, keyring = vault) {
  const old = db.read('session');
  const interactive = !options.credentials || options.qr || options.waitVerification;
  const browser = await launch({...db.browserMode, ...(interactive && {headless:false})});
  try {
    const next = await verifiedSignIn(browser,{...options,notify,timeoutMs:db.config().timeoutMs});
    if (options.remember) {
      next.ref = randomUUID();
      await keyring.put(db,next.ref,options.credentials);
    }
    try {
      if (old?.ref) await keyring.drop(db,old.ref);
      if (old?.account !== next.account) {
        for (const name of ['courses','tasks','control','media-job','media-control']) db.remove(name);
      }
      db.write('session',next);
    } catch (e) {
      if (next.ref) await keyring.drop(db,next.ref);
      throw e;
    }
    notify('登录成功，执行 xxt list 查看课程');
  } finally { await browser.close().catch(()=>{}); }
}

export async function forget(db,keyring=vault) {
  const saved = db.read('session');
  if (!saved?.ref) return;
  await keyring.drop(db,saved.ref);
  delete saved.ref;
  delete saved.disabled;
  db.write('session',saved);
}

export async function authStatus(db) {
  const saved = db.read('session');
  const status = {hasSession:!!saved, remembered:!!saved?.ref, autoLogin:!!saved?.ref && !saved.disabled};
  try {
    await withPage(db,new AbortController().signal,listCourses,false,{probe:true});
    return {...status,authenticated:true};
  } catch(e) {
    e.authStatus = {...status,authenticated:e.code==='AUTH'?false:null};
    if (e.code==='AUTH') {
      e.code='LOGIN';
      e.message=status.hasSession?'会话失效或身份变化，请核对登录账号':'当前账号尚未登录，请运行 xxt login';
    }
    throw e;
  }
}

export function session(db) {
  const saved = db.read('session');
  if (!saved?.account || identity(saved.state) !== saved.account) throw Object.assign(new Error('请登录'), {code:'AUTH'});
  return saved;
}

async function refresh(db,browser,saved,keyring,timeoutMs) {
  const credentials = await keyring.get(db,saved.ref);
  if (!credentials) throw Object.assign(new Error('未找到已保存的凭据，请重新登录'),{code:'LOGIN'});
  try {
    const next = await verifiedSignIn(browser,{credentials,timeoutMs},saved.account);
    Object.assign(saved,next);
    db.write('session',saved);
  } catch(e) {
    if (['LOGIN','MANUAL'].includes(e.code)) db.write('session',{...saved,disabled:true});
    throw e;
  }
}

export async function withPage(db, signal, fn, managed = false, {probe=false,keyring=vault}={}) {
  const saved = session(db);
  if (!probe && saved.disabled) throw Object.assign(new Error('自动重登已暂停，请重新登录或执行 xxt auth forget'),{code:'LOGIN'});
  const browser = await launch({...db.browserMode, managed});
  const close = () => browser.close().catch(() => {});
  signal.addEventListener('abort', close, {once:true});
  try {
    signal.throwIfAborted();
    const {timeoutMs} = db.config();
    let ctx = await browser.newContext({storageState:saved.state});
    // 在业务回调之前检查会话，避免重放上传、暂存或提交。
    if (probe || saved.ref) {
      try {
        await checkSpace(ctx,saved.account,timeoutMs);
      } catch(e) {
        if (probe || e.code!=='AUTH') throw e;
        const current = identity(await ctx.storageState());
        if (current && current!==saved.account) throw Object.assign(new Error('账号变更'),{code:'LOGIN'});
        await ctx.close();
        await refresh(db,browser,saved,keyring,timeoutMs);
        ctx = await browser.newContext({storageState:saved.state});
      }
      if (identity(await ctx.storageState())!==saved.account) throw Object.assign(new Error('账号变更'),{code:'AUTH'});
    }
    ctx.setDefaultTimeout(timeoutMs);
    const page = await ctx.newPage();
    const result = await fn(page);
    const state = await ctx.storageState();
    if (identity(state) !== saved.account) throw Object.assign(new Error('账号变更'), {code:'AUTH'});
    db.write('session', {...saved, state});
    return result;
  } finally {
    signal.removeEventListener('abort', close);
    await close();
  }
}
