import { walkCards } from './card-selection.js';
import { inCard } from './card-context.js';
import { inspectPoints } from './points.js';
import { identity } from './browser.js';
import {observeCard,scanFacts} from './scan-facts.js';

// Only a complete tour can retire pre-card rows. A targeted verification cannot.
export async function traverse(page,signal,index,cid,chapterId,visit,{target,preferred=[],initialTimeout}={}) {
  const ordinary=new Set();
  const observations=[];
  async function check() {
    signal?.throwIfAborted();
    if (!index.owns(identity(await page.context().storageState()))) throw Object.assign(new Error('登录身份发生变化'),{code:'AUTH'});
  }
  await check();
  let uncertain=false;
  const full=!target && !preferred.length;
  if (full) index.startInventory(cid,chapterId);
  const tour=await walkCards(page,signal,async(card,initial)=>inCard(card,async()=>{
    if (target?.cardId && card.id!==target.cardId) return;
    const points=card.id==='default' && initial?.length?initial:await inspectPoints(page,signal);
    if (target?.pointId && !points.some(p=>p.id===target.pointId)) return;
    await check();
    if (points.length) index.observe(cid,chapterId,points);
    for (const p of points) if (p.resource) ordinary.add(p.type);
    if (points.some(p=>!p.resource && (!p.assigned || p.done==null))) uncertain=true;
    const result=await visit(card,points);
    if (full && index.recordScan) observations.push(await observeCard(page,card,points));
    if (target || result===false) return false;
  }),{preferred:target?.pointId?[target.pointId]:preferred,initialTimeout});
  if (full) {
    await check();
    tour.retired=index.inventory(cid,chapterId,tour,uncertain?[]:ordinary);
    if (index.recordScan) {
      const {state,...details}=scanFacts(tour,observations,index.points(cid,chapterId));
      index.recordScan(cid,chapterId,state,details);
    }
  }
  return tour;
}
