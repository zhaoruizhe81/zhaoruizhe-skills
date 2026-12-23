import { createHash } from 'node:crypto';
import { setTimeout as delay } from 'node:timers/promises';
import { inspect } from './catalog.js';
import { frameChanged } from './detection.js';
import { inspectPoints } from './points.js';
import { scopedKey } from './card-context.js';

const studySite=/^https:\/\/mooc\d*(?:-\d+)?\.chaoxing\.com\//i;
const digest=value=>createHash('sha256').update(JSON.stringify(value)).digest('hex');

// 在同一次 DOM 读取中确认菜单、原选中项和目标内容，防止按旧序号点击重排后的入口。
function menuState(nodes,{expected,from,to}) {
  const restricted=/考试|限时|计时|作业|测验|测试|答题|签到|打卡|讨论|互动|闯关|实验|投票|抢答|问卷|互评|随堂练习|quiz|exam(?!ple)|homework|assignment|discussion|interactive|timed|\btest\b/i;
  const tabs=nodes.filter(el=>el.checkVisibility({opacityProperty:true,visibilityProperty:true}) && !el.closest('[inert],[aria-hidden=true]'));
  const rows=tabs.map(el=>{
    const label=(el.querySelector('.spanText') || el).innerText.replace(/\s+/g,' ').trim();
    const hints=[el,...el.querySelectorAll('[title],[aria-label],[href],[data-type]')].flatMap(n=>
      [n.title,n.getAttribute('aria-label'),n.getAttribute('href'),n.dataset.type]);
    const blocked=[el.innerText,...hints].some(h=>h && (restricted.test(h) || restricted.test(h.replace(/[\s\u200b-\u200d]/g,'')))) ||
      el.matches('[disabled],[aria-disabled=true],.disabled');
    return {label,key:el.dataset.cardid || el.dataset.cardId || el.dataset.card || el.dataset.id || label,blocked};
  });
  const selected=tabs.flatMap((el,i)=>el.matches('.active,[aria-selected=true]')?[i]:[]);
  const active=selected.length===1?selected[0]:rows.length===1?0:-1;
  if (!expected) return {rows,active};
  if (active!==from || JSON.stringify(rows)!==JSON.stringify(expected)) return false;
  if (to!==undefined) {
    if (!rows[to]?.label || rows[to].blocked || to===active) return false;
    tabs[to].click();
  }
  return true;
}

async function menu(page,action={}) {
  if (!studySite.test(page.url())) return action.expected?false:{rows:[],active:-1};
  const menus=page.locator('.prev_ul:visible');
  if (await menus.count()>1) return action.expected?false:null;
  return menus.locator('li:visible').evaluateAll(menuState,action);
}

function describe(rows) {
  const counts=new Map();
  return rows.map(({label,key},i)=>{
    const occurrence=counts.get(key) || 0;
    counts.set(key,occurrence+1);
    const clean=label.replace(/(?:https?:)?\/\/\S+|\S*[?#]\S+|(?:token|enc|sign|cookie|password|cpi)\s*=.*/gi,'').trim();
    return {id:digest([key,occurrence]),label:clean.slice(0,180),index:i+1};
  });
}

// 只看已提交的文档。父页的 active、iframe.src 可能在旧文档仍可读时就已更新。
function documentState() {
  const ready=document.readyState==='complete' && !location.href.startsWith('chrome-error:');
  if (window!==top && parent!==top) return {ready};
  const visible=globalThis.__xxtVisible;
  if (!visible) throw new Error('页面文档已切换');
  const frames=[...document.querySelectorAll('iframe')];
  const hosts=frames.filter(el=>!el.closest('.ans-attach-ct') && visible(el));
  const host=document.querySelector('iframe#iframe') || (hosts.length===1 && document.querySelector('.prev_ul')?hosts[0]:null);
  const root=document.querySelector('.ans-cc,[role=tabpanel]:not([hidden]),main') || document.body;
  const text=(root?.innerText || '').replace(document.querySelector('.prev_ul')?.innerText || '','').trim();
  const loading=/^(?:正在加载|加载中|loading)[.。…\s]*$/i.test(text) ||
    [...document.querySelectorAll('[aria-busy=true],.loading')].some(visible);
  const media=[...root?.querySelectorAll('video,audio,img,embed,object,iframe') || []].filter(visible);
  return {ready:ready && !loading,host:frames.indexOf(host),origin:performance.timeOrigin,text:text.slice(0,4096),length:text.length,
    media:media.map(el=>[el.tagName,el.getAttribute('src')?.split(/[?#]/)[0]])};
}

async function sample(page,signal) {
  const frames=await inspect(page,documentState);
  if (!frames.length || frames.some(f=>!f.data.ready)) return;
  const main=frames.find(f=>f.frame===page.mainFrame());
  if (!main) return;
  let root=main;
  if (main.data.host>=0) {
    root=undefined;
    for (const row of frames.filter(f=>f.frame.parentFrame()===main.frame)) {
      const host=await row.frame.frameElement();
      try { if (await host.evaluate((el,i)=>document.querySelectorAll('iframe')[i]===el,main.data.host)) root=row; }
      finally { await host.dispose(); }
    }
    if (!root || root.frame.url()==='about:blank') return;
  }
  const points=await inspectPoints(page,signal);
  const ids=points.map(p=>p.id).join(',');
  const {frame,data}=root;
  if (frame.isDetached() || await frame.evaluate(()=>performance.timeOrigin)!==data.origin) return;
  const signature=digest([data,points.map(p=>[p.id,p.type,p.done,p.assigned,p.evidence])]);
  return {frame,origin:data.origin,ids,signature,points,content:digest([data.text,data.length,data.media]),
    empty:!data.length && !data.media.length && !points.length};
}

function changed(old,next) {
  if (!old) return true;
  if (old.frame.parentFrame() && !next.frame.parentFrame()) return false;
  if (old.frame!==next.frame || old.origin!==next.origin) return true;
  if (old.ids || next.ids) return old.ids!==next.ids;
  return old.content!==next.content && !next.empty;
}

async function settle(page,signal,rows,active,old,timeout=5000) {
  const end=Date.now()+timeout;
  let previous,since;
  do {
    signal?.throwIfAborted();
    try {
      const current=await sample(page,signal);
      if (current && changed(old,current) && (!rows.length || await menu(page,{expected:rows,from:active}))) {
        if (previous?.frame!==current.frame || previous.signature!==current.signature) since=Date.now();
        // 无标记的壳页和迟到的附件表需要更长的观察窗口。
        const wait=current.points.length && current.points.every(p=>p.done!==null)?800:1600;
        if (Date.now()-since>=wait) return current;
        previous=current;
      } else previous=undefined;
    } catch (error) {
      if (!frameChanged(error) && !error.unstableFrame) throw error;
      previous=undefined;
    }
    await delay(160,undefined,{signal});
  } while (Date.now()<end);
}

async function switchCard(page,signal,rows,from,to,timeout) {
  // 回调可能耗时或改变页面，点击前重新核实登录状态并采集当前卡基线。
  let old;
  for (let attempt=0;!old && attempt<3;attempt++) {
    signal?.throwIfAborted();
    if (attempt) await delay(160,undefined,{signal});
    try { old=await sample(page,signal); }
    catch (error) { if (!frameChanged(error) && !error.unstableFrame) throw error; }
  }
  signal?.throwIfAborted();
  if (!old || !await menu(page,{expected:rows,from,to})) return;
  return settle(page,signal,rows,to,old,timeout);
}

const matches=(points,preferred,card)=>points.some(p=>preferred.includes(p.id) || preferred.includes(scopedKey(p.id,card)));

async function traverse(page,signal,visit,preferred,select,initialTimeout) {
  const cards=[],skipped=[];
  const result={cards,skipped,complete:false};
  signal?.throwIfAborted();
  await page.waitForLoadState('load',{timeout:5000}).catch(()=>{});
  let initial=await menu(page),current;
  if (!select && initial?.rows.length===0) {
    // 首次加载期间菜单可能晚于正文挂载。仅复查一次，出现标签时按实际选中项重新确认文档。
    current=await settle(page,signal,initial.rows,0,undefined,initialTimeout);
    initial=await menu(page);
  }
  if (!initial) { await inspect(page); return result; }
  const {rows,active:first}=initial;
  if (select && (rows.length<2 || first<0 || rows[first].blocked)) return result;
  const list=rows.length?describe(rows):[{id:'default',label:'',index:1}];
  if (rows.length && first<0) {
    await inspect(page);
    skipped.push(...list.map(card=>({...card,reason:'ambiguous'})));
    return result;
  }
  let active=rows.length?first:0;
  if (rows.length) current=await settle(page,signal,rows,active,undefined,initialTimeout);
  const order=[active,...Array.from(list.keys()).filter(i=>i!==active)];
  let complete=!preferred.length && (!rows.length || !!rows[first].label && !rows[first].blocked);
  for (const i of order) {
    const card=list[i];
    if (i!==active && (rows[i].blocked || !rows[i].label)) {
      skipped.push({...card,reason:rows[i].blocked?'restricted':'unlabelled'});
      continue;
    }
    if (i!==active) current=await switchCard(page,signal,rows,active,i,initialTimeout);
    if (!current) {
      if (select) throw Object.assign(new Error('章节标签未稳定切换'),{retryable:true});
      for (const j of order.slice(order.indexOf(i))) skipped.push({...list[j],reason:rows[j]?.blocked?'restricted':'unstable'});
      return result;
    }
    active=i;
    signal?.throwIfAborted();
    if (current.empty) {
      complete=false;
      if (!select && rows.length>1) {
        skipped.push({...card,reason:'empty'});
        continue;
      }
    }
    cards.push(card);
    if (!preferred.length || matches(current.points,preferred,card)) {
      if (await visit(card,current.points)===false) return result;
      signal?.throwIfAborted();
    }
  }
  if (select) {
    if (active!==first && !await switchCard(page,signal,rows,active,first)) {
      throw Object.assign(new Error('章节首页未恢复'),{retryable:true});
    }
    return result;
  }
  // 空菜单也可能是异步插入前的中间态，回调期间变化的菜单不得据以归档旧记录。
  if (complete && !skipped.length) {
    result.complete=studySite.test(page.url())?await menu(page,{expected:rows,from:rows.length?active:-1}):!rows.length;
  }
  return result;
}

export async function walkCards(page,signal,visit,{preferred=[],initialTimeout}={}) {
  return traverse(page,signal,visit,preferred,false,initialTimeout);
}

export async function selectTaskCard(page,signal,preferred=[]) {
  if (!studySite.test(page.url())) return;
  try {
    await traverse(page,signal,(card,points)=>{
      if (points.some(p=>['quiz','exam','discussion','homework'].includes(p.type))) return false;
      if (preferred.length?matches(points,preferred,card):points.some(p=>p.assigned && p.done!==true)) return false;
    },[],true);
  } catch (error) {
    if (!['AUTH','MANUAL'].includes(error.code)) throw error;
  }
}
