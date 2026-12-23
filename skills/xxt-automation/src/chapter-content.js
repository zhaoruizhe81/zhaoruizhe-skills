import { setTimeout as delay } from 'node:timers/promises';
import { inspectContent } from './content.js';
import { inspectPoints, taskPoints } from './points.js';
import {noteContent} from './scan-facts.js';

export const readable = type => ['pdf','ppt','article'].includes(type);
const inFrame=(p,frame)=>p.frames.includes(frame);

export function mediaPoint(points,player) {
  const compatible=p=>[player.type,'unknown'].includes(p.type);
  const candidates=points.filter(p=>compatible(p) && p.mediaSlots?.some(s=>s.frame===player.frame && s.index===player.index));
  if (candidates.length) return candidates.length===1?candidates[0]:null;
  // 空的内联容器不能认领同文档里其它位置的播放器。
  const hosts=points.filter(p=>!p.inline && compatible(p) && inFrame(p,player.frame) && !p.mediaSlots?.length);
  return hosts.length===1?hosts[0]:null;
}

// Keep live frames on the inspection result only. The database stores a stable point key and clean preview.
export async function inspectChapter(page,signal,waitMs=1800) {
  const until=Date.now()+waitMs;
  let raw,points;
  for (;;) {
    signal?.throwIfAborted();
    raw=await inspectContent(page);
    if (raw.some(i=>i.type==='verification')) return {points:[],items:raw};
    points=await inspectPoints(page,signal);
    const left=until-Date.now();
    if (left<=0 || !taskPoints(points).some(p=>p.done==null && p.evidence!=='conflict' && ['audio','video','pdf','ppt'].includes(p.type))) break;
    await delay(Math.min(left,400),undefined,{signal});
  }
  const items=[], matched=new Set();
  for (const item of raw) {
    if (readable(item.type) && points.resourceFrames?.has(item.frame)) continue;
    const hosts=points.filter(p=>inFrame(p,item.frame) && (p.type===item.type || p.type==='unknown' ||
      (['pdf','ppt'].includes(p.type) && ['pdf','ppt'].includes(item.type))));
    const point=hosts.length===1?hosts[0]:null;
    if (point?.resource) continue;
    if (point && readable(item.type)) {
      if (matched.has(point.id)) continue;
      matched.add(point.id);
      items.push({...item,type:point.type==='ppt'?'ppt':item.type,key:point.id,frame:item.frame,point});
    } else items.push({...item,frame:item.frame,point});
  }
  for (const point of taskPoints(points)) {
    if (!readable(point.type) || matched.has(point.id)) continue;
    items.push({type:point.type,key:point.id,title:point.title,text:'',links:[],frame:point.frame,point});
  }
  // A viewer without text may only be found by its host. Keep the chapter's task order.
  const order=new Map(points.map((p,i)=>[p.id,i]));
  items.sort((a,b)=>(order.get(a.point?.id)??points.length)-(order.get(b.point?.id)??points.length));
  noteContent(items.map(item=>item.type),points);
  return {points,items};
}

export function contentEntries(items) {
  return items.map(({type,key,title,text,links,point})=>({type,key,title,point,content:{text,links}}));
}
