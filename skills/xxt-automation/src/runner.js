import { randomUUID } from 'node:crypto';
import { setTimeout as sleep } from 'node:timers/promises';
import path from 'node:path';
import lockfile from 'proper-lockfile';
import { clean, message, exitCode } from './store.js';
import { frameChanged } from './detection.js';
import { readable } from './chapter-content.js';

export const key = course => `${course.cid}:${course.clz}`;
const itemsRestricted=view=>view?.items?.some(i=>i.type==='exam') || view?.points?.some(p=>p.type==='exam');
const mediaPoint=p=>p.type==='audio' || p.type==='video';
const assignedPending=p=>p?.id && p.assigned===true && p.done===false && !p.resource && p.evidence!=='conflict';
const isVerification=e=>!!e.verification || /验证|人脸识别|滑块/.test(e.message);
const manualReason=e=>/考试|限时/.test(e.message)?'exam':'manual';
// 仅用于缺少逐卡识别的旧接口。
const quizTitle = name => /(?:章节|随堂|单元|课程|第?\s*[一二三四五六七八九十\d]+\s*(?:章|单元))\s*(?:测验|测试)|(?:^|[\s\-–—_:：·（(])(?:测验|测试)(?:$|[\s\-–—_:：·）)])|\bquiz\b|\btest\s+of\s+unit\b|\bunit\s+(?:[\w-]+\s+)?test\b|\bchapter\s+(?:quiz|test)\b/i.test(String(name ?? ''));

export function deferredChapters(task) {
  const rows=[];
  for (const course of task?.queue??[]) {
    const courseId=key(course);
    for (const [chapterId,item] of Object.entries(task.results?.[courseId]?.items??{})) {
      const pendingAnswer=item.pendingAnswer===true;
      if (!['manual','quiz','failed'].includes(item.state) && !pendingAnswer) continue;
      const reason=item.reason??(pendingAnswer?'quiz':item.state==='manual'?'unknown':item.state);
      const state=pendingAnswer && !['manual','quiz','failed'].includes(item.state)?'quiz':item.state;
      const reasons=new Set([reason]);
      for (const card of item.cards??[]) if (['manual','suspended','quiz'].includes(card.state) && card.reason) reasons.add(card.reason);
      rows.push({courseId,chapterId,name:clean(item.name),state,reason,reasons:[...reasons]});
    }
  }
  return rows;
}

export function select(courses, input, all) {
  const args = text => Object.assign(new Error(text), {code:'ARGS'});
  if (!courses.length) throw args('未找到课程');
  if (all && !input) return courses;
  if (!input || typeof input !== 'string' || all) throw args('请选择课程编号、名称或 --all');
  const chosen = input.split(/[,，]/).map(s => {
    const q = s.trim();
    const matches = /^\d+$/.test(q) ? [courses[Number(q)-1]].filter(Boolean)
      : courses.filter(c => q && c.name.toLowerCase().includes(q.toLowerCase()));
    if (matches.length !== 1) throw args(`课程「${q}」匹配 ${matches.length} 项，请用 xxt list 确认编号`);
    return matches[0];
  });
  return [...new Set(chosen)];
}

export function active(task) {
  if (!task?.pid) return false;
  try { process.kill(task.pid, 0); return true; } catch { return false; }
}

export async function control(db, action) {
  const initial = db.read('tasks');
  if (!active(initial)) {
    if (action === 'stop') return;
    throw new Error('当前没有运行中的任务');
  }
  if (action === 'pause' && initial.state !== 'running') return;
  if (action === 'resume' && initial.state === 'running') return;
  // 单槽命令文件须持锁到确认，使用独立于运行锁的路径。
  const release = await lockfile.lock(path.join(db.home,'tasks.json'), {
    retries:{retries:100, minTimeout:60, maxTimeout:60},
  });
  try {
    const task = db.read('tasks');
    if (action==='skip' && (task?.run!==initial.run || task.state!=='manual' || task.chapterType!=='quiz' ||
        task.chapterId!==initial.chapterId || task.ack!==initial.ack || !task.quizMode)) {
      throw Object.assign(new Error('只能跳过新版队列正在等待的测验'),{code:'ARGS'});
    }
    if (task?.run !== initial.run || !active(task)) {
      if (action === 'stop' || (task?.run === initial.run && task.ack !== initial.ack)) return;
      throw new Error('当前没有运行中的任务');
    }
    if (task.state === 'stopped' || (action === 'pause' && task.state !== 'running')) return;
    if (action === 'resume' && (task.state !== initial.state || task.ack !== initial.ack)) return;
    const id = randomUUID();
    db.write('control', {run:task.run, action, id, state:task.state});
    for (let i=0; i<50; i++) {
      await sleep(100);
      const current = db.read('tasks');
      if (current?.ack === id) return;
      if (current?.run !== task.run || !active(current)) break;
    }
    throw new Error('控制请求未获确认，请用 xxt status 检查');
  } finally { await release(); }
}

export async function run(db, queue, api) {
  const cfg = db.config();
  const index=api.index;
  const previous = api.resume === true ? db.read('tasks') : null;
  const saved = Array.isArray(previous?.checkpoints) ? previous.checkpoints : [previous?.checkpoint];
  if (previous && index) for (const point of index.checkpoints(previous.run)) {
    const i=saved.findIndex(p=>p?.courseKey===point.courseKey && p.chapterId===point.chapterId && p.mediaId===point.mediaId);
    if (i<0) saved.push(point);
    else if (saved[i].duration===point.duration && saved[i].currentTime<point.currentTime) saved[i]=point;
  }
  const checkpoints = saved.filter(p => p && !index?.retired?.(p) && queue.some(c => key(c) === p.courseKey) &&
    p.chapterId != null && ['video','audio'].includes(p.type) && typeof p.mediaId === 'string' && p.mediaId &&
    Number.isFinite(p.duration) && Number.isFinite(p.currentTime) && p.currentTime > 0 &&
    (p.ended === true ? p.currentTime === p.duration : p.currentTime < p.duration));
  let targets=api.targets??(!api.all && ['stopped','interrupted','running','paused','manual'].includes(previous?.state) ? previous.targets : undefined);
  const continuingRepair=!!targets && !api.targets && previous?.round>1;
  const repairRounds=targets && !continuingRepair?0:api.repairRounds??previous?.repairRounds??(api.traverse?1:0);
  const task = {run:randomUUID(), pid:process.pid, state:'running', queue, results:targets?previous?.results??{}:{},
    ...(targets && {targets}),
    round:continuingRepair?previous.round:1,phase:continuingRepair?'repair':'study',repairRounds,
    headless:db.browserMode?.headless ?? true, muted:db.browserMode?.muted ?? true,
    checkpoints, heartbeatAt:new Date().toISOString(),
    startedAt:new Date().toISOString(), courseKey:queue.length ? key(queue[0]) : null,
    mediaOnly:api.mediaOnly ?? previous?.mediaOnly ?? false,
    quizMode:api.quizMode ?? previous?.quizMode ?? 'defer',
    chapterId:null, chapterType:'unknown', media:null, errorCode:null};
  if (task.mediaOnly) task.quizMode='defer';
  index?.begin(task);
  const save = () => {
    task.checkpoint = checkpoints.findLast(p => !p.ended) ?? null;
    task.updatedAt = new Date().toISOString();
    db.write('tasks', task);
  };
  const report = text => {
    task.detail = clean(text);
    save();
    db.log(task.detail);
  };
  let controller, playback;
  function change(action, expected) {
    if (task.state === 'stopped') return;
    if (action === 'stop' || (action === 'pause' && task.state === 'running')) {
      task.state = action === 'stop' ? 'stopped' : 'paused';
      index?.activity(task.courseKey,task.chapterId,'paused');
      if (task.media) task.media.playing = false;
      if (action === 'pause' && playback) playback.abort();
      else controller?.abort();
    } else if (action === 'resume' && task.state === expected) task.state = 'running';
    else if (action==='skip' && task.state==='manual' && task.chapterType==='quiz') task.state='running';
    save();
  }
  const stop = () => change('stop');
  process.on('SIGINT', stop);
  process.on('SIGTERM', stop);
  const timer = setInterval(() => {
    try {
      const cmd = db.read('control');
      if (cmd?.run !== task.run || cmd.id === task.ack) return;
      task.ack = cmd.id;
      change(cmd.action, cmd.state);
    } catch (e) { console.error(message(e)); stop(); }
  }, 200);
  const heartbeat = setInterval(() => {
    task.heartbeatAt = new Date().toISOString();
    try { save(); } catch (e) { console.error(message(e)); controller?.abort(); task.state = 'stopped'; }
  }, 5000);

  async function manual(page, reason, signal) {
    task.media = null;
    task.state = 'manual';
    report(task.headless ? `${reason}。当前无头运行，需窗口时执行 xxt stop，待 active=false 后执行 xxt resume --headed` :
      `${reason}。请在浏览器处理后，另开终端执行 xxt resume`);
    while (task.state === 'manual') {
      if (page.isClosed()) {
        task.state = 'running';
        throw Object.assign(new Error('人工处理期间浏览器窗口已关闭'), {code:'MANUAL', windowClosed:true});
      }
      await sleep(250, null, {signal});
    }
    signal.throwIfAborted();
  }

  function syncCatalog(course,result,rows,visited) {
      if (!rows.length) throw new Error('未读取到章节');
      index?.catalog(course,rows);
      result.total = rows.length;
      result.done = rows.filter(r => r.done).length;
      const done = new Set(rows.filter(r => r.done).map(r => r.id));
      for (let i=checkpoints.length-1; i>=0; i--) {
        const p = checkpoints[i];
        if (p.courseKey === key(course) && done.has(p.chapterId)) checkpoints.splice(i,1);
      }
      result.items = Object.fromEntries(rows.map(r => {
        const previous=result.items?.[r.id];
        const pendingAnswer=previous?.pendingAnswer===true;
        return [r.id, {
          ...(!r.done && (!visited || visited.has(r.id) || (targets && !targets[key(course)]?.includes(r.id))) && previous),
          ...(pendingAnswer && {pendingAnswer:true,
            ...(previous.reason!==undefined && {reason:previous.reason}),
            ...(previous.collection!==undefined && {collection:previous.collection}),
            ...(previous.types!==undefined && {types:previous.types})}),
          name:r.name,points:r.points??null, state:r.done ? 'done' : visited?.get(r.id) ??
            ((!visited || targets && !targets[key(course)]?.includes(r.id)) && previous?.state!=='done' ? previous?.state : null) ?? 'pending'}];
      }));
      result.readingCatalog=false;
      if (result.done===result.total) Object.assign(result,{state:'done',errorCode:null,error:null});
      else if (result.state==='done') result.state='pending';
      save();
  }

  const inspectZero=!!(api.traverse && api.content);
  function inScope(cid,id,row) {
    if (targets && !targets[cid]?.includes(id)) return false;
    if (row.points!==0) return true;
    if (/限时|考试/.test(row.name)) return false;
    if (!inspectZero) return !task.mediaOnly && task.round===1 && !!api.collectQuiz && quizTitle(row.name);
    if (task.round>1 || task.mediaOnly && !targets) return eligiblePoints(cid).some(t=>t.chapterId===id);
    const scan=index?.scanState?.(cid,id);
    return !['empty','resources'].includes(scan?.state) || scan.complete===false;
  }

  async function visit(page, course, result, signal, visited) {
    const catalog = async () => {
      result.readingCatalog=true;
      const rows = await api.chapters(page, course);
      syncCatalog(course,result,rows,visited);
      return rows;
    };
    let rows = await catalog();
    while (true) {
      signal.throwIfAborted();
      const chapter = rows.find(r => !r.done && !visited.has(r.id) && inScope(task.courseKey,r.id,r));
      if (!chapter) break;
      task.chapter = chapter.name;
      task.chapterId = chapter.id;
      task.reading = null;
      task.mediaResume = null;
      task.chapterType = 'unknown';
      task.media = null;
      task.card = null;
      report(`${course.name} ${result.done}/${result.total} · ${chapter.name}`);
      if (/限时|考试/.test(chapter.name)) {
        visited.set(chapter.id,'manual');
        Object.assign(result.items[chapter.id],{state:'manual',reason:'exam',types:['exam']});
        report('考试留待本人处理');
        continue;
      }
      const lesson = await api.openChapter(page, course, chapter);
      const record=result.items[chapter.id];
      record.cards=[];
      const zero=chapter.points===0 && inspectZero;
      const planned=new Map();
      const endedMedia=[];
      const mediaScope=zero && (task.round>1 || task.mediaOnly && !targets)
        ? new Set(eligiblePoints(task.courseKey).filter(t=>t.chapterId===chapter.id).map(t=>t.pointId)):null;

      async function zeroContent(signal) {
        const items=await api.content(lesson,task.courseKey,chapter.id,signal);
        signal.throwIfAborted();
        if (items.some(i=>i.type==='verification') || items.view?.items?.some(i=>i.type==='verification'))
          throw Object.assign(new Error('请在原网页完成安全验证'),{code:'MANUAL'});
        if (items.some(i=>i.type==='exam') || itemsRestricted(items.view))
          throw Object.assign(new Error('考试请本人处理'),{code:'MANUAL'});
        return items;
      }

      // 整章只读巡卡结束前，仅索引内容、采集测验和记下可复查的任务点。
      async function probeCard(card,initial=[]) {
        task.card=card;
        const entry={...card,state:'pending'};
        record.cards.push(entry);
        if (initial.some(p=>p.type==='exam')) return Object.assign(entry,{state:'manual',reason:'exam'});
        const items=await zeroContent(signal);
        const points=items.view?.points??initial;
        const content=items.filter(i=>!i.point?.resource && !mediaPoint(i) && (!readable(i.type) || i.point?.assigned));
        index?.discover(task.courseKey,chapter.id,content);
        const media=points.filter(p=>mediaPoint(p) && p.assigned===true && !p.resource);
        const endedPoints=new Set();
        if (media.length && api.inspectMedia) {
          const players=(await api.inspectMedia(lesson,points)).filter(m=>m.point?.assigned===true &&
            media.some(p=>p.id===m.point.id && p.type===m.type));
          signal.throwIfAborted();
          const ids=index?.media(task.courseKey,chapter.id,players)??[];
          // 新队列不会继承旧队列断点。同一任务的多段听力仍须按片段排除自然结束记录。
          const remaining=new Set();
          for (const [i,m] of players.entries()) {
            if (m.mediaId && m.duration && ids[i] && index?.task?.(ids[i])?.ended) {
              endedPoints.add(m.point.id);
              endedMedia.push({cardId:card.id,type:m.type,mediaId:m.mediaId,duration:m.duration,currentTime:m.duration,ended:true});
            } else remaining.add(m.point.id);
          }
          for (const id of remaining) endedPoints.delete(id);
        }
        record.types=[...new Set([...(record.types??[]),...content.map(i=>i.type),...media.map(p=>p.type)])];
        const ordinary=!task.mediaOnly && task.round===1;
        const candidates=points.filter(p=>assignedPending(p) && (mediaPoint(p)
          ? !endedPoints.has(p.id) && (!mediaScope || mediaScope.has(p.id)) : ordinary && readable(p.type)));
        if (candidates.length) planned.set(card.id,candidates.map(p=>p.id));
        const quiz=content.some(i=>i.type==='quiz' && i.point?.done!==true) || points.some(p=>p.type==='quiz' && !p.resource && p.done!==true);
        if (quiz && ordinary) {
          entry.state=await collectZeroQuiz();
          if (entry.state==='quiz') entry.reason='quiz';
        } else {
          const pending=content.find(i=>!readable(i.type) && i.point?.done!==true);
          if (pending) Object.assign(entry,{state:'manual',reason:pending.type});
          else if (points.length && points.every(p=>p.resource)) entry.state='resource';
        }
      }

      async function processCard(card,points=[]) {
      const mediaIds=new Set(), observed=new Map();
      task.card=card??null;
      const entry=zero?record.cards.find(e=>e.id===card.id):card && {...card,state:'pending'};
      if (entry && !zero) record.cards.push(entry);
      const allowed=zero && planned.get(card.id)?.filter(id=>points.some(p=>p.id===id && assignedPending(p)));
      if (zero && !allowed?.length) return;
      if (points.length && points.every(p=>p.resource)) {
        entry.state='resource';
        return;
      }
      if (points.some(p=>p.type==='exam')) {
        Object.assign(entry,{state:'manual',reason:'exam'});
        return;
      }
      let repairPointIds=!zero && task.round>1?eligiblePoints(task.courseKey).filter(t=>t.chapterId===chapter.id &&
        points.some(p=>p.id===t.pointId && p.assigned && p.done===false)).map(t=>t.pointId):undefined;
      if (repairPointIds && !repairPointIds.length) return;
      let outcome;
      while (true) {
        while (task.state === 'paused') await sleep(200, null, {signal});
        signal.throwIfAborted();
        playback = new AbortController();
        try {
          const studySignal = AbortSignal.any([signal,playback.signal]);
          const matches = p => p.courseKey === task.courseKey && p.chapterId === chapter.id && (!p.cardId || p.cardId===card?.id);
          let view,readings=[];
          if (zero) {
            const items=await zeroContent(studySignal);
            view=items.view??{points,items};
            const eligible=p=>assignedPending(p) && allowed.includes(p.id);
            if (api.readChapter && task.round===1 && !task.mediaOnly) {
              for (const id of allowed) {
                const item=view.items.find(i=>readable(i.type) && i.point?.id===id && readable(i.point.type) && eligible(i.point));
                if (!item || item.frame && view.items.some(i=>i!==item && readable(i.type) && i.frame===item.frame)) continue;
                const results=await api.readChapter(lesson,task.courseKey,chapter.id,{...view,items:[item]},
                  {signal:studySignal,progress:reading=>{task.chapterType=reading.type;task.reading=reading;save();}});
                task.reading=null;
                record.readings=[...(record.readings??[]),...results];
                view=(await zeroContent(studySignal)).view??{points:[],items:[]};
              }
            }
            repairPointIds=view.points.filter(p=>mediaPoint(p) && eligible(p)).map(p=>p.id);
            if (!repairPointIds.length) return;
          } else if (api.content) {
            const items=await api.content(lesson,task.courseKey,chapter.id,studySignal);
            view=items.view;
            studySignal.throwIfAborted();
            for (const item of items) if (item.type!=='verification') observed.set(`${item.type}/${item.key??''}`,item);
            index.discover(task.courseKey,chapter.id,items);
            if (!task.mediaOnly && task.round===1 && view && api.readChapter && !items.some(i=>['exam','verification'].includes(i.type)) && !view.points?.some(p=>p.type==='exam')) {
              readings=await api.readChapter(lesson,task.courseKey,chapter.id,view,{signal:studySignal,progress:snapshot=>{
                task.chapterType=snapshot.type;
                task.reading=snapshot;
                save();
              }});
              task.reading=null;
              if (readings.length) {
                record.readings=[...(record.readings??[]),...readings];
                view=(await api.content(lesson,task.courseKey,chapter.id,studySignal)).view;
              }
            }
          }
          outcome = itemsRestricted(view)?{manual:'考试请本人处理',reason:'exam'}:await api.study(lesson, {signal:studySignal, stallMs:cfg.stallMs, report,points:view?.points,
            repair:zero || task.round>1,repairPointIds,
            readAll:readings.length>0 && readings.every(r=>r.confirmed || r.atEnd),
            checkpoints:[...endedMedia.filter(p=>p.cardId===card?.id),...checkpoints.filter(matches)],
            onStart() { if (!studySignal.aborted) task.mediaResume = null; },
            onMedia(items,points) {
              if (studySignal.aborted || !items.length) return;
              if (points?.length) index?.observe(task.courseKey,chapter.id,points);
              if (zero) items=items.filter(m=>m.point?.assigned && !m.point.resource && m.type===m.point.type);
              for (const id of index?.media(task.courseKey,chapter.id,items)??[]) mediaIds.add(id);
              record.types=[...new Set([...(record.types??[]),...items.map(m=>m.type)])];
              for (const item of items) {
                const old=checkpoints.find(p=>matches(p) && p.type===item.type && p.mediaId===item.legacyId);
                if (old && item.mediaId && old.duration===item.duration) old.mediaId=item.mediaId;
              }
            },
            onResume(info) { if (!studySignal.aborted) task.mediaResume = info; },
            checkpoint(point) {
              if (studySignal.aborted) return;
              const i = checkpoints.findIndex(p => matches(p) && p.mediaId === point.mediaId && p.type === point.type);
              if (i >= 0 && !checkpoints[i].ended && checkpoints[i].duration === point.duration &&
                  checkpoints[i].currentTime > point.currentTime) return;
              if (i >= 0) checkpoints.splice(i,1);
              checkpoints.push({...point,courseKey:task.courseKey,chapterId:chapter.id,...(card && {cardId:card.id})});
              index?.point(task.courseKey,chapter.id,point);
              save();
            },
            progress(chapterType, media = null) {
              if (studySignal.aborted) return;
              task.chapterType = chapterType;
              task.media = media;
              save();
            }});
          studySignal.throwIfAborted();
        } catch (e) {
          if (playback.signal.aborted) continue;
          throw e;
        } finally { playback = undefined; }
        signal.throwIfAborted();
        task.media = null;
        index?.activity(task.courseKey,chapter.id,'paused');
        if (zero && !outcome.verification && !outcome.manual) return;
        if (api.content && !zero) {
          const found=await api.content(lesson,task.courseKey,chapter.id,signal);
          for (const item of found) if (item.type!=='verification') observed.set(`${item.type}/${item.key??''}`,item);
          const items=found.some(i=>i.type==='verification')?found:[...observed.values()];
          signal.throwIfAborted();
          if (items.some(i=>i.type==='verification')) outcome={verification:true,manual:'请在原网页完成安全验证'};
          if (!outcome.verification && items.some(i=>i.type==='exam')) outcome={reason:'exam',manual:'考试请本人处理'};
          if (!outcome.verification && !items.some(i=>i.type==='exam') && items.some(i=>i.type==='quiz' && !i.point?.done))
            outcome={quiz:true,manual:'请在原网页手动完成测验'};
          if (!items.length && outcome.manual) items.push({type:outcome.verification?'verification':outcome.quiz?'quiz':'unknown',title:chapter.name});
          const ids=index.discover(task.courseKey,chapter.id,items);
          record.types=[...new Set([...(record.types??[]).filter(t=>t!=='verification'),...items.map(i=>i.type)])];
          if (!outcome.verification) index.reconcile(task.courseKey,chapter.id,[...mediaIds,...ids]);
        }
        if (outcome.verification) task.chapterType = 'verification';
        record.reason=outcome.verification?'verification':outcome.quiz?'quiz':outcome.reason??
          record.types?.find(t=>!['audio','video','verification'].includes(t))??(outcome.manual?'unknown':'unconfirmed');
        if (outcome.quiz && !outcome.verification) {
          task.chapterType='quiz';
          if (api.collectQuiz && task.round===1) {
            try {
              const records=await api.collectQuiz(lesson,course,chapter);
              if (Array.isArray(records)) record.collection=records.length && records.every(r=>r.complete!==false)?'ready':'partial';
            }
            catch(e) {
              if (e.code==='AUTH' || e.verification || e.code==='MANUAL' && isVerification(e) || signal.aborted) throw e;
              record.collection='failed';
              report('测验题目未能完整读取，已保留章节编号');
            }
          }
          signal.throwIfAborted();
          if (task.quizMode==='defer') {
            report(`测验 ${chapter.id} 留待 Agent 作答`);
            break;
          }
        }
        if (outcome.verification) {
          await manual(lesson,outcome.manual??'请完成安全验证',signal);
          continue;
        }
        if (outcome.quiz && task.quizMode==='wait') await manual(lesson,outcome.manual,signal);
        else if (outcome.manual || outcome.reason==='media_state_unknown') report(`${chapter.name} 挂起（${record.reason}），继续后续内容`);
        else save();
        break;
      }
      const state=outcome.quiz?'quiz':outcome.manual || outcome.reason==='media_state_unknown'?'manual':'pending';
      if (entry) Object.assign(entry,{state,reason:record.reason});
      return state;
      }
      async function handleCard(card,points,probe=false) {
        try { return probe?await probeCard(card,points):await processCard(card,points); }
        catch(e) {
          if (e.code!=='MANUAL' || isVerification(e) || e.windowClosed || signal.aborted) throw e;
          record.reason=manualReason(e);
          if (card) Object.assign(record.cards.find(e=>e.id===card.id),{state:'manual',reason:record.reason});
          task.media=task.reading=null;
          index?.activity(task.courseKey,chapter.id,'paused');
          report(`${chapter.name} 挂起（${record.reason}），继续后续内容`);
          return 'manual';
        }
      }
      // 旧接口没有逐卡遍历能力，只允许核实测验。
      async function handleZeroQuiz() {
        for (;;) {
          signal.throwIfAborted();
          let items=null;
          if (api.content) {
            items=await api.content(lesson,task.courseKey,chapter.id,signal);
            if (items.some(i=>i.type==='verification')) {
              task.chapterType='verification';
              record.reason='verification';
              await manual(lesson,'请在原网页完成安全验证',signal);
              continue;
            }
            task.chapterType='unknown';
            if (items.some(i=>i.type==='exam') || itemsRestricted(items.view)) {
              Object.assign(record,{state:'manual',reason:'exam',types:['exam']});
              report('考试请本人处理');
              return 'manual';
            }
          }
          if (items && !items.some(i=>i.type==='quiz' && !i.point?.done)) {
            record.state='pending';
            return 'pending';
          }
          return collectZeroQuiz();
        }
      }
      async function collectZeroQuiz() {
          task.chapterType='quiz';
          record.types=[...new Set([...(record.types??[]),'quiz'])];
          let collected=null;
          if (api.collectQuiz) {
            try {
              const records=await api.collectQuiz(lesson,course,chapter);
              if (Array.isArray(records)) {
                collected=records;
                if (!['failed','partial'].includes(record.collection))
                  record.collection=records.length && records.every(r=>r.complete!==false)?'ready':'partial';
              }
            } catch(e) {
              if (e.code==='AUTH' || e.verification || e.code==='MANUAL' && isVerification(e) || signal.aborted) throw e;
              record.collection='failed';
              report('测验题目未能完整读取，已保留章节编号');
            }
          }
          signal.throwIfAborted();
          if (collected?.length) {
            const pendingAnswer=collected.some(r=>r?.pendingAnswer===true && !r.expired && !r.submitted);
            record.pendingAnswer ||= pendingAnswer;
            if (!pendingAnswer) return 'pending';
          }
          record.reason='quiz';
          if (task.quizMode==='defer') report(`测验 ${chapter.id} 留待 Agent 作答`);
          else if (task.quizMode==='wait') await manual(lesson,'请在原网页手动完成测验',signal);
          return 'quiz';
      }
      let state;
      if (chapter.points === 0 && !zero) state=await handleZeroQuiz();
      else if (api.traverse) {
        const tour=await api.traverse(lesson,signal,task.courseKey,chapter.id,(card,points)=>handleCard(card,points,zero));
        if (zero && planned.size && tour.complete && !tour.skipped.length && !record.cards.some(c=>c.reason==='exam')) {
          const preferred=[...planned.values()].flat();
          const revisit=await api.traverse(lesson,signal,task.courseKey,chapter.id,handleCard,{preferred});
          tour.skipped.push(...revisit.skipped);
        }
        for (const skipped of tour.skipped) record.cards.push({...skipped,state:'suspended',reason:
          skipped.reason==='restricted'?'restricted_card':skipped.reason==='empty'?'card_empty':'card_unstable'});
        if (!record.cards.length) record.cards.push({state:'suspended',reason:'card_unstable'});
        const blocked=record.cards.find(r=>r.state==='manual'||r.state==='suspended');
        const quiz=record.cards.find(r=>r.state==='quiz');
        state=quiz?'quiz':blocked?'manual':'pending';
        record.reason=quiz?.reason??blocked?.reason??record.reason;
        for (let i=checkpoints.length-1;i>=0;i--) {
          const p=checkpoints[i];
          if (p.courseKey===task.courseKey && p.chapterId===chapter.id && tour.retired?.includes(p.type)) checkpoints.splice(i,1);
        }
      } else state=await handleCard();
      task.card=null;
      // 回查目录时断线也保留本轮已经处理过的章节，下一次显式恢复再重试。
      visited.set(chapter.id,state);
      record.state=state;
      await sleep(cfg.settleMs, null, {signal});
      if (lesson !== page && !lesson.isClosed()) await lesson.close();
      rows = await catalog();
      const updated = rows.find(r => r.id === chapter.id);
      if (!updated) throw new Error('章节目录发生变化，请重新同步');
      // A mixed chapter can stay incomplete even when the reader saved its own progress.
      if (!updated.done && record.readings?.some(r=>r.attempted && r.pointId) && updated.name===chapter.name) {
        signal.throwIfAborted();
        const fresh=await api.openChapter(page,course,updated);
        try {
          const verified=new Map();
          const verify=async()=>{
            const {view}=await api.content(fresh,task.courseKey,chapter.id,signal);
            for (const p of view.points) verified.set(p.id,p);
          };
          if (api.traverse) await api.traverse(fresh,signal,task.courseKey,chapter.id,verify,
            {preferred:record.readings.filter(r=>r.attempted && r.pointId).map(r=>r.pointId)});
          else await verify();
          for (const r of record.readings) if (r.pointId && r.attempted) {
            const point=verified.get(r.pointId);
            r.verified=point?.done??null;
            r.verifiedEvidence=point?.evidence??'missing';
            r.catalogPointsBefore=chapter.points??null;
            r.catalogPoints=updated.points??null;
            r.confirmed=r.verified===true;
            index.reading(r.id,r);
          }
        } finally {
          if (fresh!==page && !fresh.isClosed()) await fresh.close();
        }
        if (fresh===page) rows=await catalog();
        else save();
      }
      if (!rows.find(r=>r.id===chapter.id)?.done) report(`${chapter.name} 平台尚未确认完成`);
    }
    for (const [id,state] of visited) {
      if (result.items[id]?.state === 'pending') result.items[id].state = state;
    }
    result.state = result.done === result.total ? 'done' : Object.values(result.items).some(i=>i.state==='failed')?'error':
      Object.values(result.items).some(i => i.state === 'manual') ? 'manual' : 'pending';
    report(`${course.name} 已完成 ${result.done}/${result.total}`);
  }

  async function round() {
    task.phase=task.round===1?'study':'repair';
    for (const course of queue) {
      if (targets && !targets[key(course)]?.length) continue;
      task.courseKey = key(course);
      if (!targets && task.results[task.courseKey]?.state==='done') continue;
      const prior=task.results[task.courseKey];
      const result = task.results[task.courseKey] = {state:'pending',errorCode:null,items:prior?.items,done:prior?.done,total:prior?.total};
      task.course = course.name;
      task.chapter = '';
      task.chapterId = null;
      task.mediaResume = null;
      task.chapterType = 'unknown';
      task.reading = null;
      task.media = null;
      save();
      const attempts=new Map();
      const visited = new Map();
      while (true) {
        while (task.state === 'paused') await sleep(200);
        if (task.state === 'stopped') return task;
        controller = new AbortController();
        const {signal} = controller;
        try {
          const action = await api.withPage(db, signal, async page => {
            try { await visit(page, course, result, signal, visited); }
            catch (e) {
              if (e.code !== 'MANUAL' || signal.aborted || e.windowClosed || page.isClosed?.()) throw e;
              if (!isVerification(e) && !result.readingCatalog && result.items?.[task.chapterId]) {
                visited.set(task.chapterId,'manual');
                Object.assign(result.items[task.chapterId],{state:'manual',reason:manualReason(e)});
                report(`${task.chapter} 挂起，继续后续章节`);
                return 'refresh';
              }
              task.chapterType = 'verification';
              await manual(page, message(e), signal);
              return 'refresh';
            }
          }, true);
          if (signal.aborted || action === 'refresh') continue;
          break;
        } catch (e) {
          if (signal.aborted) continue;
          task.media = null;
          const human = ['AUTH','LOGIN','MANUAL'].includes(e.code);
          const transient = e.retryable || frameChanged(e) || exitCode(e) === 6 || ['ENETUNREACH','EHOSTUNREACH','ENETDOWN','EPIPE'].includes(e.code) ||
            /crashed|has been closed|(?:target|browser|page) closed|disconnected|浏览器.*(?:关闭|崩溃)|断网|网络断开/i.test(e.message);
          const chapterId=result.readingCatalog?null:task.chapterId;
          const failures=(attempts.get(chapterId)??0)+1;
          attempts.set(chapterId,failures);
          if (human || !transient || failures > cfg.retries) {
            result.state = 'error';
            result.error = message(e);
            task.errorCode = result.errorCode = !human && transient ? 6 : exitCode(e);
            index?.failure(task.courseKey,chapterId,task.errorCode,failures,false);
            if (human) throw e;
            report(`${course.name} 异常 · ${result.error}`);
            if (chapterId && result.items?.[chapterId] && !visited.has(chapterId)) {
              const reason=/frame|框架|document/i.test(e.message)?'frame_error':transient?'media_error':'read_error';
              visited.set(chapterId,'failed');
              Object.assign(result.items[chapterId],{state:'failed',reason,errorCode:result.errorCode});
              save();
              if ((transient || e.code==='STRUCTURE') && Object.entries(result.items).some(([id,item])=>
                item.state!=='done' && !visited.has(id) && inScope(task.courseKey,id,item))) continue;
            }
            break;
          }
          const seconds = Math.min(8, 2 ** (failures-1));
          index?.failure(task.courseKey,chapterId,6,failures,true);
          report(`${message(e)}，${seconds} 秒后重连 ${failures}/${cfg.retries}`);
          await sleep(seconds * 1000, null, {signal}).catch(() => {});
        }
      }
    }
  }

  function eligiblePoints(cid) {
    return (index?.tasks?.({course:cid,pending:true,queue:'playback'})??[]).filter(t=>!t.unbound && t.required && t.pointDone===false &&
      !t.ended && !['unconfirmed','blocked','review'].includes(t.state));
  }

  async function review(phase) {
    task.phase=phase;
    task.chapter=''; task.chapterId=null; task.media=null; task.reading=null; task.card=null; task.chapterType='unknown';
    const repairs={};
    let lastRequest=0;
    for (const course of queue) {
      const cid=key(course);
      if (targets && !targets[cid]) continue;
      task.courseKey=cid;
      task.course=course.name;
      const result=task.results[cid]??={state:'waiting'};
      if (phase==='review' && result.state==='done') continue;
      while (true) {
        while (task.state==='paused') await sleep(200);
        if (task.state==='stopped') return {};
        controller=new AbortController();
        const {signal}=controller;
        try {
          const wait=lastRequest+Math.min(cfg.settleMs,5000)-Date.now();
          if (wait>0) await sleep(wait,null,{signal});
          if (task.state!=='running') continue;
          lastRequest=Date.now();
          report(`${phase==='review'?'复核':'预扫描'} · ${course.name}`);
          const rows=await api.withPage(db,signal,async page=>{
            for (;;) {
              try { return await api.chapters(page,course); }
              catch(e) {
                if (e.code!=='MANUAL' || signal.aborted || page.isClosed?.()) throw e;
                task.chapterType='verification';
                await manual(page,message(e),signal);
              }
            }
          },true);
          if (signal.aborted) continue;
          delete result.reviewError;
          syncCatalog(course,result,rows);
          if (phase==='review' && task.round<=task.repairRounds) {
            const eligible=new Set(eligiblePoints(cid).map(t=>t.chapterId));
            const ids=rows.filter(r=>!r.done && (r.points!==0 || inspectZero) && eligible.has(r.id) && (!targets || targets[cid]?.includes(r.id)) &&
              !/考试|限时/.test(r.name) && !['manual','quiz'].includes(result.items[r.id].state)).map(r=>r.id);
            if (ids.length) repairs[cid]=ids;
          }
          break;
        } catch(e) {
          if (signal.aborted) continue;
          if (['AUTH','LOGIN','MANUAL'].includes(e.code)) throw e;
          result.reviewError=message(e);
          report(`${course.name} 目录核对未成功，保留已有记录`);
          break;
        }
      }
    }
    return repairs;
  }

  try {
    save();
    await api.onReady?.(task);
    if (api.traverse && queue.length>1 && !targets) await review('prescan');
    while (task.state!=='stopped') {
      if (task.round<=task.repairRounds+1) await round();
      if (!api.traverse || task.state==='stopped' || api.targets) break;
      const repairs=await review('review');
      if (!Object.keys(repairs).length) break;
      // Persist the narrowed scope before opening any repair chapter. A stopped repair must not restart the full queue.
      task.targets=targets=repairs;
      task.round++;
      task.phase='repair';
      save();
    }
    if (task.state==='stopped') return task;
    task.phase='finished';
    task.state = queue.every(c=>task.results[key(c)]?.state==='done') ? 'done' : 'incomplete';
    if (task.state==='done' || task.round>1 && !queue.some(c=>task.results[key(c)]?.state==='error')) task.errorCode=null;
    const count=deferredChapters(task).length;
    report(task.state === 'done' ? '平台已确认全部完成' : `仍有未完成任务${count?`，其中 ${count} 章挂起、待答或失败`:''}，请查看 xxt report --json`);
    return task;
  } catch (e) {
    task.state = 'error';
    task.media = null;
    task.errorCode = exitCode(e);
    report(message(e));
    throw e;
  } finally {
    clearInterval(timer);
    clearInterval(heartbeat);
    process.off('SIGINT', stop);
    process.off('SIGTERM', stop);
    delete task.pid;
    task.reading = null;
    task.media = null;
    save();
    index?.finish(task);
  }
}
