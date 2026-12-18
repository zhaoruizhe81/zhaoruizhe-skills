import { setTimeout as sleep } from 'node:timers/promises';
import { inspect } from './catalog.js';

export async function classify(page) {
  for (const frame of page.frames()) {
    const type=await frame.evaluate(()=>{
      const text=document.body?.innerText ?? '';
      const visible=selector=>[...document.querySelectorAll(selector)].some(el=>el.getClientRects().length);
      if (/人脸验证|请完成人脸识别/.test(text)) return 'face';
      if (/短信验证码|短信验证/.test(text)) return 'sms';
      if (/拖动滑块|滑动验证|拖动.*拼图/.test(text) || visible('.geetest_slider_button,.captcha-slider')) return 'slider';
      if (/依次点击|请点选|按顺序点击/.test(text)) return 'click';
      if (visible('input[placeholder*="验证码"],input[name*=captcha i]') && visible('img[src*=captcha i],img[id*=code i],canvas')) return 'image';
    }).catch(()=>null);
    if (type) return type;
  }
  return 'unknown';
}

// 只观察当前页面。验证期间不刷新、不提交，也不向平台探测状态。
export async function readWithVerification(page,read,wait,onChange=()=>{}) {
  try { return await read(); }
  catch (error) {
    if (error.code!=='MANUAL') throw error;
    const blocked=async()=>{
      try { await inspect(page); return false; }
      catch(e) { if (e.code==='MANUAL') return true; throw e; }
    };
    if (!await blocked()) throw error;
    const until=Date.now()+300000;
    let type=await classify(page);
    // 验证页的控件可能晚于页面主体渲染。
    if (type==='unknown' && !page.isClosed()) {
      await sleep(1200);
      type=await classify(page);
    }
    const verification=error.verification={type,waiting:!!wait};
    onChange(verification);
    if (!wait) throw error;
    console.error(`请在浏览器完成验证（${verification.type}），最多等待 5 分钟`);
    let clear=0;
    while (!page.isClosed() && Date.now()<until) {
      await sleep(1000);
      if (page.isClosed()) break;
      clear=await blocked()?0:clear+1;
      if (!clear && verification.type==='unknown') {
        const current=await classify(page);
        if (current!=='unknown') {
          verification.type=current;
          onChange(verification);
          console.error(`已识别验证类型（${current}）`);
        }
      }
      if (clear>=2) {
        onChange(null);
        try { return await read(); }
        catch(e) {
          if (e.code==='MANUAL') {
            e.verification={type:await classify(page),waiting:false};
            onChange(e.verification);
          }
          throw e;
        }
      }
    }
    verification.waiting=false;
    onChange(verification);
    throw error;
  }
}
