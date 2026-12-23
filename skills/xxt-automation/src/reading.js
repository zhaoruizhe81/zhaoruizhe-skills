import { setTimeout as delay } from 'node:timers/promises';
import { identity,withPage } from './browser.js';
import { chapters,listCourses,openChapter } from './catalog.js';
import { key } from './runner.js';
import { contentEntries,inspectChapter,readable } from './chapter-content.js';
import { inspectReader,readOnline } from './reader.js';
import { inspectMedia } from './lesson.js';
import { traverse } from './traverse.js';
import { indexed } from './task-service.js';
import { exitCode } from './store.js';

function fail(message,code='STRUCTURE') { throw Object.assign(new Error(message),{code}); }
async function check(page,owner) {
  if (identity(await page.context().storageState())!==owner) fail('账号发生变化','AUTH');
}

export async function observeChapter(page,index,owner,cid,chapterId,signal,waitMs) {
  const view=await inspectChapter(page,signal,waitMs);
  await check(page,owner);
  signal?.throwIfAborted();
  if (view.items.some(i=>i.type==='verification')) fail('请在原网页完成验证','MANUAL');
  index.observe(cid,chapterId,view.points);
  return view;
}

async function readerFor(item,view) {
  const point=item.point;
  if (point?.done) return {reason:'completed'};
  if (point?.evidence==='conflict' || (point?.done!==false && (view.points.length>1 || !point && view.points.length)))
    return {reason:'unknown-state'};
  const frames=point?.frames??[item.frame];
  const candidates=[];
  for (const frame of frames) {
    if (!frame || view.items.some(other=>other!==item && readable(other.type) && other.frame===frame)) continue;
    const reader=await inspectReader(frame,item.type);
    if (reader) candidates.push({reader,frame});
  }
  if (candidates.length!==1) return {reason:candidates.length?'ambiguous':'unsupported'};
  return candidates[0];
}

// Re-match every item against a fresh view. A reader may replace the next iframe as it finishes.
export async function readChapter(page,index,owner,cid,chapterId,view,{target,signal,progress=()=>{},intervalMs,settleMs=5000}={}) {
  const results=[];
  const initial=view.items.filter(i=>readable(i.type));
  for (const original of initial) {
    signal?.throwIfAborted();
    if (results.length) view=await observeChapter(page,index,owner,cid,chapterId,signal);
    if (view.items.some(i=>i.type==='exam') || view.points.some(p=>p.type==='exam')) fail('考试请本人处理','MANUAL');
    const item=view.items.find(i=>i.type===original.type && i.key===original.key);
    if (!item) continue;
    const [id]=index.discover(cid,chapterId,contentEntries([item]));
    if (target && target!==id) continue;
    const {frame,reader,reason}=await readerFor(item,view);
    const result={id,type:item.type,pointId:item.point?.id??null,before:item.point?.done??null,
      beforeEvidence:item.point?.evidence??'missing',reader};
    results.push(result);
    if (!frame) {
      Object.assign(result,{reason,confirmed:reason==='completed',attempted:false});
      continue;
    }
    const save=snapshot=>{
      signal?.throwIfAborted();
      index.reading(id,snapshot);
      progress({id,type:item.type,...snapshot});
    };
    const end=await readOnline(frame,item.type,{signal,owner,intervalMs,progress:save});
    save(end);
    // 图片与外层卡片分开加载。只观察当前页，给平台时间更新同一个任务点。
    const until=Date.now()+(end.atEnd && result.pointId?settleMs:0);
    let point;
    for (;;) {
      const after=await observeChapter(page,index,owner,cid,chapterId,signal,0);
      point=after.points.find(p=>p.id===result.pointId);
      const left=until-Date.now();
      if (point?.done===true || left<=0) break;
      await delay(Math.min(left,700),undefined,{signal});
    }
    const receipt={after:point?.done??null,afterEvidence:point?.evidence??'missing'};
    Object.assign(result,{attempted:true,...end,...receipt,confirmed:point?.done===true});
    index.reading(id,result);
  }
  return results;
}

export async function onlineReading(db,{courseId,chapterId,id}={}) {
  return db.exclusive(()=>indexed(db,async(index,owner)=>{
    const target=id?index.task(id):null;
    if (target) {
      if (!readable(target.type) || !target.chapterId) fail('请选择 PDF、PPT 或图文任务','ARGS');
      ({courseId,chapterId}=target);
    }
    const signal=new AbortController().signal;
    return withPage(db,signal,async page=>{
      const course=(await listCourses(page)).find(c=>key(c)===courseId);
      if (!course) fail('请核对课程和班级 ID');
      async function directory() {
        const rows=await chapters(page,course);
        await check(page,owner);
        const row=rows.find(r=>r.id===chapterId);
        if (!row) fail('请核对章节 ID');
        index.catalog(course,rows);
        return row;
      }
      const row=await directory();
      let catalogPoints=row.points??null;
      const summary=()=>({courseId,chapterId,catalogPoints,complete:index.inventoryComplete(courseId,chapterId),cards:index.cards(courseId,chapterId),points:index.points(courseId,chapterId)});
      if (row.done && id) return {...summary(),id,confirmed:true,chapterDone:true,scope:'chapter',attempted:false,reason:'completed'};
      if (/限时|考试/.test(row.name)) fail('考试请本人处理','MANUAL');
      const open=async (row,visit)=>{
        const lesson=await openChapter(page,course,row);
        await check(lesson,owner);
        await traverse(lesson,signal,index,courseId,chapterId,async(card,points)=>{
          if (points.length && points.every(p=>p.resource)) return;
          const view=await observeChapter(lesson,index,owner,courseId,chapterId,signal);
          await visit(lesson,view,card);
        },{target});
        return lesson;
      };
      if (!id) {
        const readers=[],ids=[];
        await open(row,async(lesson,view,card)=>{
          const media=await inspectMedia(lesson,view.points);
          await check(lesson,owner);
          const current=[...index.discover(courseId,chapterId,contentEntries(view.items)),...index.media(courseId,chapterId,media)];
          if (!view.items.some(i=>i.type==='unknown')) index.reconcile(courseId,chapterId,current);
          ids.push(...current);
          for (const item of view.items.filter(i=>readable(i.type))) {
            const [taskId]=index.discover(courseId,chapterId,contentEntries([item]));
            const {reader,reason}=await readerFor(item,view);
            readers.push({taskId,cardId:card.id,type:item.type,reader,reason});
          }
        });
        if (row.done) index.confirmChapter(courseId,chapterId);
        return {...summary(),ids,readers,chapterDone:row.done};
      }
      let result;
      const lesson=await open(row,async(lesson,view)=>{
        [result]=await readChapter(lesson,index,owner,courseId,chapterId,view,{target:id,signal});
      });
      if (!result) return {...summary(),id,changed:true,confirmed:false,attempted:false};
      result.catalogPointsBefore=catalogPoints;
      catalogPoints=null;
      if (lesson!==page && !lesson.isClosed()) await lesson.close();
      let chapterDone=null,point;
      // 目录和任务点共享一次只读重试。重新定位时不调用 readChapter。
      for (let attempt=0;attempt<2;attempt++) {
        try {
          const fresh=await directory();
          if (fresh.name!==row.name) fail('章节标题已变化，请核对');
          catalogPoints=fresh.points??null;
          if (fresh.done) return {...summary(),...result,scope:'chapter',confirmed:true,chapterDone:true};
          chapterDone=false;
          if (result.pointId && result.attempted) await open(fresh,async(_,view)=>{
            point=view.points.find(p=>p.id===result.pointId);
          });
          break;
        } catch (error) {
          if (exitCode(error)!==6) throw error;
          if (attempt) return {...summary(),...result,scope:result.pointId?'point':'chapter',chapterDone,verified:null,
            issues:[{code:6,error:'阅读后回查超时，请稍后用 verify 核实'}]};
          point=undefined;
          await delay(1200);
        }
      }
      if (!result.attempted) point=index.points(courseId,chapterId).find(p=>p.id===result.pointId);
      const receipt={...result,scope:result.pointId?'point':'chapter',chapterDone:false,catalogPoints,
        verified:point?.done??null,verifiedEvidence:point?.evidence??'missing',confirmed:point?.done===true};
      if (result.attempted) index.reading(id,receipt);
      return {...summary(),...receipt};
    });
  }));
}
