import { fork } from 'node:child_process';
import { session, withPage } from './browser.js';
import { listCourses, chapters, openChapter } from './catalog.js';
import { study } from './lesson.js';
import { active, key, run, select } from './runner.js';
import { clean } from './store.js';
import { withCapacity } from './capacity.js';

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
      manual:items.filter(i => i.state === 'manual'), ...(detailed && {chapters:items})};
  });
  const course = courses.find(c => c.id === task?.courseKey) ?? courses.find(c => c.name === task?.course) ?? null;
  return {state, active:live, pid:live ? task.pid : null, runId:task?.run ?? null,
    heartbeatAt,heartbeatAgeMs,stale,
    mediaResume:task?.mediaResume ?? null,
    checkpoint:point ? {courseId:point.courseKey,chapterId:point.chapterId,type:point.type,currentTime:point.currentTime,duration:point.duration} : null,
    startedAt:task?.startedAt ?? null, updatedAt:task?.updatedAt ?? null,
    course:course && {id:course.id,name:course.name,completed:course.completed,total:course.total}, courses,
    chapter:task?.chapter ? {id:task.chapterId ?? null,name:clean(task.chapter),type:task.chapterType ?? 'unknown'} : null,
    media:task?.media ? {...task.media,playing:!stale && state === 'running' && task.media.playing} : null,
    requiresHuman:state === 'manual' || [3,4].includes(task?.errorCode) || courses.some(c => c.manual.length),
    taskErrorCode:task?.errorCode ?? null, detail:task?.detail ? clean(task.detail) : null};
}

export async function execute(db, {resume,input,all,root=db.home}, onReady) {
  return db.exclusive(async () => {
    const task = resume && db.read('tasks');
    if (resume && !task?.queue?.length) throw Object.assign(new Error('没有可恢复的任务'), {code:'ARGS'});
    if (task?.state === 'done') return task;
    session(db);
    return withCapacity(root,async()=>{
      let queue = task?.queue;
      if (!resume) {
        let rows = !all && db.read('courses');
        if (!rows) {
          rows = await withPage(db,new AbortController().signal,listCourses);
          db.write('courses',rows);
        }
        queue = select(rows,input,all);
      }
      return run(db,queue,{withPage,chapters,openChapter,study,onReady,resume});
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
