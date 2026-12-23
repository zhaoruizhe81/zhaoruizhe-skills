import {currentCard} from './card-context.js';
import {visibleFrame} from './detection.js';

const observations=new WeakMap();
export function noteContent(types,points) {
  const card=currentCard();
  if (card) observations.set(card,{...observations.get(card),types,points});
}

export function noteInspection({sheets,blocked,media,points}) {
  const card=currentCard();
  if (!card) return;
  const initial=observations.get(card)??{};
  const types=new Set(initial.types);
  if (sheets.length) types.add('quiz');
  if (blocked) types.add('exam');
  for (const m of media) types.add(m.type);
  observations.set(card,{types,sheets,points,unassigned:media.some(m=>!m.point?.assigned && !m.point?.resource)});
}

export async function observeCard(page,card,initial) {
  const {types:content=[],sheets=[],unassigned,points=initial}=observations.get(card)??{};
  const types=new Set([...points.map(p=>p.type),...content]);
  let empty=false;
  if (!points.length && ![...types].some(t=>!['article','unknown'].includes(t))) {
    let other=false;
    for (const frame of page.frames()) {
      if (!await visibleFrame(frame)) continue;
      const state=await frame.evaluate(()=>{
        const root=document.querySelector('.ans-cc')??document.body;
        if (!root) return 'unknown';
        if (root.querySelector('iframe')) return 'container';
        // 学习通的空卡片含一幅装饰图。其它图片和任何任务容器仍需保留核查。
        if (root.querySelector('video,audio,.ans-attach-ct,embed,object') ||
          [...root.querySelectorAll('img')].some(img=>!img.closest('.nullpage'))) return 'other';
        return /^暂无内容[。！!]?$/u.test(root.innerText.trim())?'empty':'other';
      });
      if (state==='empty') empty=true;
      else if (state!=='container') other=true;
    }
    empty=empty && !other;
  }
  if (empty) types.clear();
  return {types:[...types],empty,assigned:points.some(p=>p.assigned),
    sheets:sheets.map(({status})=>({cardId:card.id,status})),
    uncertain:unassigned || points.some(p=>!p.assigned && !p.resource || p.type==='unknown'),
    mismatch:points.some(p=>p.evidence==='conflict') || sheets.some(s=>s.status==='conflict')};
}

// Menu text identifies a possible activity, never an observed task or a receipt.
function skippedCard({reason,label}) {
  const skipped={reason,label};
  if (reason!=='restricted') return skipped;
  const text=(label??'').replace(/[\s\u200b-\u200d]/g,'');
  if (/考试|限时|计时|exam(?!ple)|timed/i.test(text)) skipped.hint='exam';
  else if (/互动|签到|打卡|投票|问卷|抢答|闯关|互评|interactive/i.test(text)) skipped.hint='interaction';
  else if (/讨论|discussion/i.test(text)) skipped.hint='discussion';
  else if (/测验|测试|答题|随堂练习|quiz|\btest\b/i.test(text)) skipped.hint='quiz';
  else if (/作业|homework|assignment/i.test(text)) skipped.hint='homework';
  else if (/实验/i.test(text)) skipped.hint='experiment';
  return skipped;
}

export function scanFacts(tour,observations,points) {
  const types=[...new Set(observations.flatMap(c=>c.types))];
  const skipped=tour.skipped.map(skippedCard);
  const requiredPending=points.filter(p=>p.required && p.done===false).length;
  const hasTasks=observations.some(c=>c.assigned)||types.some(t=>['quiz','discussion','homework','experiment','interaction'].includes(t));
  let state;
  if (types.includes('exam') || skipped.length && skipped.every(c=>c.reason==='restricted') && !observations.length) state='restricted';
  else if (!tour.complete || skipped.length) state=observations.length?'partial':'failed';
  else if (!observations.length || observations.some(c=>!c.empty && !c.types.length || c.types.includes('unknown'))) state='unknown';
  else if (hasTasks) state='tasks';
  else if (observations.some(c=>c.uncertain)) state='unknown';
  else state=types.length?'resources':'empty';
  const sheets=observations.flatMap(c=>c.sheets??[]);
  return {state,types,requiredPending,skipped,visited:observations.length,conflict:observations.some(c=>c.mismatch),
    ...(sheets.length && {sheets,pendingSheets:sheets.filter(s=>s.status==='pending').length})};
}
