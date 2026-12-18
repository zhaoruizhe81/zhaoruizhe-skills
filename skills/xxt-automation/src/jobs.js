import { fork } from 'node:child_process';
import { identity, session, withPage } from './browser.js';
import { listCourses, chapters, openChapter } from './catalog.js';
import { study } from './lesson.js';
import { active, key, run, select } from './runner.js';
import { clean } from './store.js';
import { withCapacity } from './capacity.js';
import { collectQuiz } from './quiz-store.js';
import { indexed, contentEntries } from './task-service.js';
import { inspectContent } from './content.js';

export function snapshot(task, detailed = false) {
  const live = active(task);
  const heartbeatAt = task?.heartbeatAt ?? null;
  const heartbeatAgeMs = heartbeatAt && Number.isFinite(Date.parse(heartbeatAt)) ? Math.max(0,Date.now()-Date.parse(heartbeatAt)) : null;
  const stale = live && heartbeatAgeMs !== null && heartbeatAgeMs > 20000;
  const point = task?.checkpoint;
  const state = task?.pid && !live ? 'interrupted' : task?.state ?? 'idle';
  const courses = (task?.queue ?? []).map(c => {
    const r = task.results?.[key(c)];
    const items = Object.entries(r?.items ?? {}).map(([id,i]) => ({id,name:clean(i.name),state:i.state}));
    return {id:key(c), name:clean(c.name), state:r?.state ?? 'waiting', completed:r?.done ?? null,
      total:r?.total ?? null, error:r?.error ? clean(r.error) : null, errorCode:r?.errorCode ?? null,
      quizzes:items.filter(i=>i.state==='quiz'),manual:items.filter(i => i.state === 'manual'), ...(detailed && {chapters:items})};
  });
  const course = courses.find(c => c.id === task?.courseKey) ?? courses.find(c => c.name === task?.course) ?? null;
  return {state, active:live, pid:live ? task.pid : null, runId:task?.run ?? null,
    headless:task?.headless ?? null, muted:task?.muted ?? null,
    heartbeatAt,heartbeatAgeMs,stale,quizMode:task?.quizMode??null,mediaOnly:!!task?.mediaOnly,
    mediaResume:task?.mediaResume ?? null,
    checkpoint:point ? {courseId:point.courseKey,chapterId:point.chapterId,type:point.type,currentTime:point.currentTime,duration:point.duration} : null,
    startedAt:task?.startedAt ?? null, updatedAt:task?.updatedAt ?? null,
    course:course && {id:course.id,name:course.name,completed:course.completed,total:course.total}, courses,
    chapter:task?.chapter ? {id:task.chapterId ?? null,name:clean(task.chapter),type:task.chapterType ?? 'unknown'} : null,
    media:task?.media ? {...task.media,playing:!stale && state === 'running' && task.media.playing} : null,
    requiresHuman:state === 'manual' || [3,4].includes(task?.errorCode) || courses.some(c => c.manual.length),
    taskErrorCode:task?.errorCode ?? null, detail:task?.detail ? clean(task.detail) : null};
}

export function expandQueue(previous,rows) {
  const remaining=new Map(rows.map(c=>[key(c),c]));
  const ordered=[];
  for (const c of previous) {
    if (!remaining.has(key(c))) throw Object.assign(new Error('原队列课程已不在当前列表，请先核对账号和课程'),{code:'ARGS'});
    ordered.push(remaining.get(key(c)));
    remaining.delete(key(c));
  }
  return [...ordered,...remaining.values()];
}

export async function execute(db, {resume,input,all,quizMode,mediaOnly,root=db.home}, onReady) {
  return db.exclusive(async () => {
    const task = resume && db.read('tasks');
    if (resume && !task?.queue?.length) throw Object.assign(new Error('没有可恢复的任务'), {code:'ARGS'});
    if (task?.state === 'done' && !all) return task;
    const owner=session(db).account;
    return withCapacity(root,async()=>{
      let queue = task?.queue;
      if (!resume || all) {
        let rows = !all && db.read('courses');
        if (!rows) {
          rows = await withPage(db,new AbortController().signal,listCourses);
          db.write('courses',rows);
        }
        queue = resume ? expandQueue(queue,rows) : select(rows,input,all);
      }
      async function checked(page,read) {
        const value=await read();
        if (identity(await page.context().storageState())!==owner) throw Object.assign(new Error('账号变更'),{code:'AUTH'});
        return value;
      }
      return indexed(db,index=>run(db,queue,{index,withPage,openChapter,study,onReady,resume,quizMode,mediaOnly,
        chapters:(page,c)=>checked(page,()=>chapters(page,c)),
        content:async page=>contentEntries(await checked(page,()=>inspectContent(page))),
        collectQuiz:async(page,course,chapter)=>{
          const data=await collectQuiz(db,owner,page,key(course),chapter.id);
          index.quizObserved(key(course),chapter.id,data);
        }}));
    });
  });
}

export function background(db,options) {
  return new Promise((resolve,reject) => {
    const child = fork(new URL('./worker.js', import.meta.url), [JSON.stringify(options)], {
      env:{...process.env,XXT_HOME:db.home}, detached:true, stdio:['ignore','ignore','ignore','ipc']
    });
    child.once('error',reject);
    child.once('exit',() => reject(new Error('后台进程在确认启动前退出')));
    child.once('message',result => {
      child.unref();
      resolve(result);
    });
  });
}
