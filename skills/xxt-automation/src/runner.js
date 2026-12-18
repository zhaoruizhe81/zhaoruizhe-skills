import { randomUUID } from 'node:crypto';
import { setTimeout as sleep } from 'node:timers/promises';
import path from 'node:path';
import lockfile from 'proper-lockfile';
import { clean, message, exitCode } from './store.js';
import { frameChanged } from './detection.js';

export const key = course => `${course.cid}:${course.clz}`;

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
  const checkpoints = saved.filter(p => p && queue.some(c => key(c) === p.courseKey) &&
    p.chapterId != null && ['video','audio'].includes(p.type) && typeof p.mediaId === 'string' && p.mediaId &&
    Number.isFinite(p.duration) && Number.isFinite(p.currentTime) && p.currentTime > 0 &&
    (p.ended === true ? p.currentTime === p.duration : p.currentTime < p.duration));
  const targets=api.targets??(!api.all && ['stopped','interrupted','running','paused','manual'].includes(previous?.state) ? previous.targets : undefined);
  const task = {run:randomUUID(), pid:process.pid, state:'running', queue, results:targets?previous?.results??{}:{},
    ...(targets && {targets}),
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

  async function visit(page, course, result, signal, visited) {
    const catalog = async () => {
      result.readingCatalog=true;
      const rows = await api.chapters(page, course);
      if (!rows.length) throw new Error('未读取到章节');
      index?.catalog(course,rows);
      result.total = rows.length;
      result.done = rows.filter(r => r.done).length;
      const done = new Set(rows.filter(r => r.done).map(r => r.id));
      for (let i=checkpoints.length-1; i>=0; i--) {
        const p = checkpoints[i];
        if (p.courseKey === task.courseKey && done.has(p.chapterId)) checkpoints.splice(i,1);
      }
      result.items = Object.fromEntries(rows.map(r => [r.id, {
        ...(!r.done && (visited.has(r.id) || (targets && !targets[task.courseKey]?.includes(r.id))) && result.items?.[r.id]),
        name:r.name,points:r.points??null, state:r.done ? 'done' : visited.get(r.id) ??
          (targets && !targets[task.courseKey]?.includes(r.id) && result.items?.[r.id]?.state!=='done' ? result.items?.[r.id]?.state : null) ?? 'pending'}]));
      result.readingCatalog=false;
      save();
      return rows;
    };
    let rows = await catalog();
    while (true) {
      signal.throwIfAborted();
      const chapter = rows.find(r => !r.done && r.points !== 0 && !visited.has(r.id) &&
        (!targets || targets[task.courseKey]?.includes(r.id)));
      if (!chapter) break;
      task.chapter = chapter.name;
      task.chapterId = chapter.id;
      task.mediaResume = null;
      task.chapterType = 'unknown';
      task.media = null;
      report(`${course.name} ${result.done}/${result.total} · ${chapter.name}`);
      if (/限时|考试/.test(chapter.name)) {
        visited.set(chapter.id,'manual');
        Object.assign(result.items[chapter.id],{state:'manual',reason:'exam',types:['exam']});
        report('考试留待本人处理');
        continue;
      }
      const lesson = await api.openChapter(page, course, chapter);
      const mediaIds=new Set(), observed=new Map();
      const record=result.items[chapter.id];
      let outcome;
      while (true) {
        while (task.state === 'paused') await sleep(200, null, {signal});
        signal.throwIfAborted();
        playback = new AbortController();
        try {
          const studySignal = AbortSignal.any([signal,playback.signal]);
          const matches = p => p.courseKey === task.courseKey && p.chapterId === chapter.id;
          if (api.content) {
            const items=await api.content(lesson);
            studySignal.throwIfAborted();
            for (const item of items) if (item.type!=='verification') observed.set(`${item.type}/${item.key??''}`,item);
            index.discover(task.courseKey,chapter.id,items);
          }
          outcome = await api.study(lesson, {signal:studySignal, stallMs:cfg.stallMs, report,
            checkpoints:checkpoints.filter(matches),
            onStart() { if (!studySignal.aborted) task.mediaResume = null; },
            onMedia(items) {
              if (studySignal.aborted || !items.length) return;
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
              checkpoints.push({...point,courseKey:task.courseKey,chapterId:chapter.id});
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
        if (api.content) {
          const found=await api.content(lesson);
          for (const item of found) if (item.type!=='verification') observed.set(`${item.type}/${item.key??''}`,item);
          const items=found.some(i=>i.type==='verification')?found:[...observed.values()];
          signal.throwIfAborted();
          if (items.some(i=>i.type==='verification')) outcome={verification:true,manual:'请在原网页完成安全验证'};
          if (!outcome.verification && items.some(i=>i.type==='exam')) outcome={reason:'exam',manual:'考试请本人处理'};
          if (!outcome.verification && !items.some(i=>i.type==='exam') && items.some(i=>i.type==='quiz'))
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
          if (api.collectQuiz) {
            try {
              const records=await api.collectQuiz(lesson,course,chapter);
              if (Array.isArray(records)) record.collection=records.length && records.every(r=>r.complete!==false)?'ready':'partial';
            }
            catch(e) {
              if (e.code==='AUTH' || e.verification || /请手动完成验证/.test(e.message) || signal.aborted) throw e;
              record.collection='failed';
              report('测验题目未能完整读取，已保留章节编号');
            }
          }
          signal.throwIfAborted();
          if (task.quizMode==='defer') {
            visited.set(chapter.id,'quiz');
            result.items[chapter.id].state='quiz';
            report(`测验 ${chapter.id} 留待 Agent 作答，继续下一章`);
            break;
          }
        }
        if (task.mediaOnly && outcome.manual && !outcome.verification && task.chapterType!=='verification') {
          report('非音视频任务，保留待处理');
          break;
        }
        if (outcome.manual) await manual(lesson, outcome.manual, signal);
        else save();
        if (!outcome.verification) break;
      }
      // 回查目录时断线也保留本轮已经处理过的章节，下一次显式恢复再重试。
      visited.set(chapter.id, outcome.quiz ? 'quiz' : outcome.manual ? 'manual' : 'pending');
      await sleep(cfg.settleMs, null, {signal});
      if (lesson !== page && !lesson.isClosed()) await lesson.close();
      rows = await catalog();
      const updated = rows.find(r => r.id === chapter.id);
      if (!updated) throw new Error('章节目录发生变化，请重新同步');
      if (!updated.done) report(`${chapter.name} 平台尚未确认完成`);
    }
    for (const [id,state] of visited) {
      if (result.items[id]?.state === 'pending') result.items[id].state = state;
    }
    result.state = result.done === result.total ? 'done' : Object.values(result.items).some(i=>i.state==='failed')?'error':
      Object.values(result.items).some(i => i.state === 'manual') ? 'manual' : 'pending';
    report(`${course.name} 已完成 ${result.done}/${result.total}`);
  }

  try {
    save();
    await api.onReady?.(task);
    for (const course of queue) {
      if (targets && !targets[key(course)]?.length) continue;
      task.courseKey = key(course);
      const result = task.results[task.courseKey] = {state:'pending',errorCode:null,items:task.results[task.courseKey]?.items};
      task.course = course.name;
      task.chapter = '';
      task.chapterId = null;
      task.mediaResume = null;
      task.chapterType = 'unknown';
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
                item.state!=='done' && item.points!==0 && !visited.has(id) && (!targets || targets[task.courseKey]?.includes(id)))) continue;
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
    task.state = queue.every(c=>task.results[key(c)]?.state==='done') ? 'done' : 'incomplete';
    report(task.state === 'done' ? '平台已确认全部完成' : '仍有未完成任务，请查看 xxt status');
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
    task.media = null;
    save();
    index?.finish(task);
  }
}
