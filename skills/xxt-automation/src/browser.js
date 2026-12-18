import { chromium } from 'playwright';
import { createHash, randomUUID } from 'node:crypto';
import { signIn } from './signin.js';
import { inspect, listCourses } from './catalog.js';
import * as vault from './vault.js';

export function identity(state) {
  const user = state?.cookies.find(c => c.name === '_uid' && /(^|\.)chaoxing\.com$/.test(c.domain) && /^[1-9]\d*$/.test(c.value));
  return user && createHash('sha256').update(user.value).digest('hex');
}

export async function launch(headless = false, managed = false) {
  return chromium.launch({channel:'chromium', headless, handleSIGINT:!managed, handleSIGTERM:!managed});
}

export async function login(db, notify = console.log, options = {}, keyring = vault) {
  const old = db.read('session');
  const browser = await launch();
  try {
    const context = await browser.newContext();
    const next = await signIn(context,identity,{...options,notify,timeoutMs:db.config().timeoutMs});
    if (options.remember) {
      next.ref = randomUUID();
      await keyring.put(db,next.ref,options.credentials);
    }
    try {
      if (old?.ref) await keyring.drop(db,old.ref);
      if (old?.account !== next.account) {
        for (const name of ['courses','tasks','control']) db.remove(name);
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
  const ctx = await browser.newContext();
  try {
    const next = await signIn(ctx,identity,{credentials,timeoutMs});
    if (next.account!==saved.account) throw Object.assign(new Error('重登身份不匹配，保留原会话'),{code:'LOGIN'});
    Object.assign(saved,next);
    db.write('session',saved);
  } catch(e) {
    if (['LOGIN','MANUAL'].includes(e.code)) db.write('session',{...saved,disabled:true});
    throw e;
  } finally { await ctx.close().catch(()=>{}); }
}

export async function withPage(db, signal, fn, managed = false, {probe=false,keyring=vault}={}) {
  const saved = session(db);
  if (!probe && saved.disabled) throw Object.assign(new Error('自动重登已暂停，请重新登录或执行 xxt auth forget'),{code:'LOGIN'});
  const browser = await launch(false, managed);
  const close = () => browser.close().catch(() => {});
  signal.addEventListener('abort', close, {once:true});
  try {
    signal.throwIfAborted();
    const {timeoutMs} = db.config();
    let ctx = await browser.newContext({storageState:saved.state});
    // 在业务回调之前检查会话，避免重放上传、暂存或提交。
    if (!probe && saved.ref && !saved.disabled) {
      const check = await ctx.newPage();
      try {
        const response = await check.goto('https://i.mooc.chaoxing.com/space/index',{waitUntil:'load',timeout:timeoutMs});
        if (!response?.ok()) throw new Error('会话检查失败');
        const current = identity(await ctx.storageState());
        if (current && current!==saved.account) throw Object.assign(new Error('账号变更'),{code:'LOGIN'});
        await inspect(check);
        await check.close();
      } catch(e) {
        if (e.code!=='AUTH') throw e;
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
