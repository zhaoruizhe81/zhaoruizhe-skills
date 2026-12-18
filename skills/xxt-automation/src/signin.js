import { setTimeout as sleep } from 'node:timers/promises';
import { signals } from './detection.js';

const url = 'https://passport2.chaoxing.com/login';
const failure = (code, message) => Object.assign(new Error(message), {code});

export async function readPassword(input) {
  const invalid = () => failure('ARGS','请通过管道提供一行非空密码');
  if (input.isTTY) throw invalid();
  let text = '';
  input.setEncoding('utf8');
  for await (const chunk of input) {
    text += chunk;
    if (text.length > 4096) throw invalid();
  }
  text = text.replace(/\r?\n$/, '');
  if (!text || /[\r\n\0]/.test(text)) throw invalid();
  return text;
}

async function submit(page, credentials) {
  const {username,password} = credentials;
  // 只在官方登录文档内填写，重定向后旧句柄失效，避免向其他页面输入凭据。
  const fields = await page.evaluateHandle(() => [document.querySelector('#phone'),
    document.querySelector('#pwd[type=password]'), document.querySelector('#loginBtn')]);
  const [user,pass,button] = await Promise.all([0,1,2].map(async i => (await fields.getProperty(String(i))).asElement()));
  if (!await fields.evaluate(() => location.origin === 'https://passport2.chaoxing.com' && location.pathname === '/login') || !user || !pass || !button)
    throw failure('STRUCTURE','未找到官方账号密码登录表单');
  try {
    await user.fill(username);
    await pass.fill(password);
    if (await user.inputValue() !== username || await pass.inputValue() !== password)
      throw failure('ARGS','账号或密码超过登录表单限制');
    await button.click();
  } catch (e) {
    if (e.code === 'ARGS') throw e;
    throw failure('STRUCTURE','登录表单操作失败，请检查页面或手动登录');
  }
}

export async function signIn(context, identity, {credentials,qr,waitVerification,timeoutMs,notify}) {
  const page = await context.newPage();
  page.setDefaultTimeout(timeoutMs);
  await page.goto(url,{waitUntil:'domcontentloaded'});
  if (credentials) await submit(page,credentials);
  else if (qr) {
    const code = page.locator('#quickCode');
    await code.waitFor({state:'visible'});
    await code.scrollIntoViewIfNeeded();
    notify('请使用学习通 App 扫码登录');
  } else notify('请在浏览器扫码或手动登录');
  const until = Date.now()+300000;
  let verification;
  while (context.pages().length && Date.now()<until) {
    const state = await context.storageState();
    const account = identity(state);
    const landing = context.pages().find(p => /^https:\/\/(?!passport\d*\.)[\w.-]+\.chaoxing\.com\//i.test(p.url()) && !/\/login/i.test(p.url()));
    const current = landing ?? context.pages().at(-1);
    if (!current) break;
    const states = await signals(current);
    const info = states.find(s=>s.error);
    if (states.some(s=>s.code==='MANUAL')) {
      if (!verification) {
        verification = {type:states.find(s=>s.type!=='unknown')?.type ?? 'unknown',waiting:false};
        if (credentials && !waitVerification) throw Object.assign(failure('MANUAL','需要本人验证，请使用 --wait-verification 登录'),{verification});
        console.error(`请在浏览器完成验证（${verification.type}），最多等待 5 分钟`);
      }
    } else if (states.some(s=>s.code==='AUTH') && landing) throw failure('LOGIN','登录未完成，原会话未变更');
    else if (states.length && account && landing) return {account,state};
    else if (credentials && info?.error) throw failure('LOGIN',info.locked?'登录受限，请稍后再试':'登录失败，请核对账号和密码');
    await sleep(500);
  }
  throw Object.assign(failure('MANUAL','登录取消或超时，原会话未变更'),{verification});
}
