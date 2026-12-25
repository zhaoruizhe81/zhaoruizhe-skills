import { chromium } from 'playwright';
import { createHash, randomUUID } from 'node:crypto';
import { signIn } from './signin.js';
import { courseSnapshot, listCourses } from './catalog.js';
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

async function cacheCourses(db,owner,rows) {
  if (!rows) return;
  const {learning}=await import('./learning.js');
  const index=learning(db,owner);
  try { index.registerCourses(rows); }
  finally { index.close(); }
  db.write('courses',rows);
}

async function checkSpace(ctx,account,timeoutMs,firstOnly=true) {
  const page = await ctx.newPage();
  try {
    const courses=await listCourses(page,{verify:true,firstOnly,timeoutMs:Math.min(timeoutMs,10000)});
    const state = await ctx.storageState();
    if (identity(state)!==account) throw Object.assign(new Error('个人空间身份不匹配'),{code:'AUTH'});
    return {state,courses};
  } finally { await page.close().catch(()=>{}); }
}

async function verifiedSignIn(browser,options,expected) {
  const ctx = await browser.newContext();
  try {
    const next=await signIn(ctx,identity,options);
    if (expected && next.account!==expected) throw Object.assign(new Error('重登身份不匹配，保留原会话'),{code:'LOGIN'});
    // The reopened page must work from the saved state alone. Never re-submit credentials to find the menu.
    const restored=await browser.newContext({storageState:next.state});
    try {
      const {state,courses}=await checkSpace(restored,next.account,options.timeoutMs,false);
      return {session:{...next,state},courses};
    } finally { await restored.close().catch(()=>{}); }
  } catch(e) {
    if (e.code==='AUTH') throw Object.assign(new Error('登录后会话无效，保留原会话'),{code:'LOGIN'});
    throw e;
  } finally { await ctx.close().catch(()=>{}); }
}

export async function login(db, notify = console.log, options = {}, keyring = vault) {
  const old = db.read('session');
  const interactive = !options.credentials || options.qr || options.waitVerification;
  const browser = await launch({...db.browserMode, ...(interactive && {headless:false})});
  try {
    const {session:next,courses} = await verifiedSignIn(browser,{...options,notify,timeoutMs:db.config().timeoutMs});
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
    await cacheCourses(db,next.account,courses);
    notify('登录成功，执行 xxt courses 查看课程');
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
    const {session:next,courses} = await verifiedSignIn(browser,{credentials,timeoutMs},saved.account);
    Object.assign(saved,next);
    db.write('session',saved);
    await cacheCourses(db,saved.account,courses);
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
    if (probe && fn===listCourses) {
      const {state,courses}=await checkSpace(ctx,saved.account,timeoutMs,false);
      db.write('session',{...saved,state});
      await cacheCourses(db,saved.account,courses);
      return courses;
    }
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
    await cacheCourses(db,saved.account,courseSnapshot(page));
    return result;
  } finally {
    signal.removeEventListener('abort', close);
    await close();
  }
}
