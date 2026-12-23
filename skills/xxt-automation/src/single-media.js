import { fork } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import path from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import lockfile from 'proper-lockfile';
import { identity, session, withPage } from './browser.js';
import { withCapacity } from './capacity.js';
import { inCard } from './card-context.js';
import { walkCards } from './card-selection.js';
import { chapters, listCourses, openChapter } from './catalog.js';
import { frameChanged } from './detection.js';
import { learning } from './learning.js';
import { study } from './lesson.js';
import { inspectPoints } from './points.js';
import { active, key } from './runner.js';
import { exitCode, message } from './store.js';
import { workspace } from './workspace.js';

const now=()=>new Date().toISOString();
const live=job=>Number.isSafeInteger(job?.pid) && job.pid>0 && active(job);
const checkpointKey=id=>`media-${id}`;
function fail(text,code='ARGS') { throw Object.assign(new Error(text),{code}); }

function currentJob(db,owner,id,runId) {
  if (session(db).account!==owner) fail('登录身份发生变化','AUTH');
  const job=db.read('media-job');
  const match=job?.owner===owner && job.taskId===id;
  if (runId!=null && (!match || job.runId!==runId)) fail('单项播放批次已变化，请核对 runId');
  return match?job:null;
}

function target(index,id) {
  if (!/^[a-f0-9]{32}$/.test(id)) fail('请指定音视频任务 ID');
  const row=index.task(id);
  if (row.queue!=='playback' || !row.chapterId || !['audio','video'].includes(row.type)) fail('请选择音视频任务');
  return row;
}

export function mediaBlock(row) {
  if (row.archived) return row.archiveReason;
  if (row.state==='done' || row.pointDone===true) return 'completed';
  if (['blocked','unconfirmed'].includes(row.state)) return row.state;
  if (row.unbound || !row.content?.mediaId) return 'unbound_checkpoint';
  if (row.pointEvidence==='conflict') return 'media_state_unknown';
  if (/限时|考试/.test(row.chapter)) return 'exam';
  return null;
}

// 批量队列已有断点时，SQLite 保留其原 runId。单项进度按身份和任务另存。
function checkpoint(dir,row) {
  const {id,type,duration,currentTime,ended,cardId,pointId}=row;
  const mediaId=row.content?.mediaId;
  if (!mediaId) return null;
  const saved=dir.read(checkpointKey(id));
  const points=[{type,mediaId,duration,currentTime,ended:!!ended,cardId,pointId},saved];
  return points.filter(p=>p && p.type===type && p.mediaId===mediaId && p.cardId===cardId && p.pointId===pointId &&
    (!duration || p.duration===duration) && Number.isFinite(p.duration) && Number.isFinite(p.currentTime) &&
    p.currentTime>0 && (p.ended?p.currentTime===p.duration:p.currentTime<p.duration))
    .sort((a,b)=>b.currentTime-a.currentTime)[0]??null;
}

function snapshot(job) {
  const {owner,ack,...data}=job;
  const running=live(job);
  const state=job.pid && !running?'interrupted':job.state;
  const heartbeatAgeMs=job.heartbeatAt?Math.max(0,Date.now()-Date.parse(job.heartbeatAt)):null;
  const stale=running && heartbeatAgeMs>20000;
  return {...data,code:0,state,active:running,pid:running?job.pid:null,heartbeatAgeMs,stale,
    media:job.media?{...job.media,playing:running && !stale && state==='running' && job.media.playing}:null};
}

async function command(db,owner,initial,action) {
  const {taskId,runId}=initial;
  const release=await lockfile.lock(path.join(db.home,'media-job.json'),{retries:{retries:100,minTimeout:60,maxTimeout:60}});
  try {
    const job=currentJob(db,owner,taskId,runId);
    if (!live(job)) fail('此单项播放已结束');
    if (action==='pause' && job.state==='paused' || action==='resume' && job.state==='running') return snapshot(job);
    const id=randomUUID(),expiresAt=Date.now()+5000;
    db.write('media-control',{taskId,runId,action,id,expiresAt});
    while (Date.now()<expiresAt) {
      await delay(80);
      const result=currentJob(db,owner,taskId,runId);
      if (result.ack===id && (action!=='stop' || !result.pid)) return snapshot(result);
      if (!live(result)) break;
    }
    fail('单项播放控制请求未获确认，请查询状态','ELOCKED');
  } finally { await release(); }
}

async function playOnce(db,row,job,signal,cfg,save,index) {
  const {courseId,chapterId,pointId,cardId,type}=row;
  const mediaId=row.content.mediaId;
  return withPage(db,signal,async page=>{
    async function check() {
      signal.throwIfAborted();
      if (!index.owns(identity(await page.context().storageState())) || !index.owns(session(db).account))
        fail('登录身份发生变化','AUTH');
      signal.throwIfAborted();
    }
    const course=(await listCourses(page)).find(c=>key(c)===courseId);
    await check();
    if (!course) fail('课程或班级已变化，请重新扫描','STRUCTURE');
    const chapter=(await chapters(page,course)).find(c=>c.id===chapterId);
    await check();
    if (!chapter) fail('章节已变化，请重新扫描','STRUCTURE');
    if (chapter.done) return {confirmed:true,scope:'chapter'};
    if (/限时|考试/.test(chapter.name)) fail('考试或限时任务请本人处理','MANUAL');
    const lesson=await openChapter(page,course,chapter);
    await check();
    let outcome;
    await walkCards(lesson,signal,async card=>{
      if (card.id!==(cardId??'default')) return;
      await inCard(card,async()=>{
        const points=await inspectPoints(lesson,signal);
        await check();
        const point=points.find(p=>p.id===pointId && !p.resource);
        if (pointId && !point) fail('原任务点已变化，请重新扫描','STRUCTURE');
        if (point?.done) { outcome={confirmed:true,scope:'point'}; return; }
        const result=await study(lesson,{
          signal,points,stallMs:cfg.stallMs,singleMedia:{type,mediaId,pointId,duration:row.duration,check},
          checkpoints:job.checkpoint?[job.checkpoint]:[],
          onStart() { job.started=true; job.mediaResume=null; },
          onResume(info) { job.mediaResume=info; },
          progress(_,media) { signal.throwIfAborted(); job.media=media; save(); },
          checkpoint(p) {
            signal.throwIfAborted();
            if (p.mediaId!==mediaId || p.type!==type) fail('播放器已变化','STRUCTURE');
            job.checkpoint={...p,cardId,pointId};
            job.ended=p.ended;
            index.dir.write(checkpointKey(row.id),job.checkpoint);
            index.singleMedia(row.id,'running',{...p,runId:job.runId});
            save();
          },
        });
        if (result.manual) fail(result.manual,'MANUAL');
        if (result.reason==='media_changed') fail('未找到唯一匹配的媒体片段，请重新扫描','STRUCTURE');
        if (result.reason) { outcome=result; return; }
        job.ended=!!result.ended;
        if (job.ended && cfg.settleMs) await delay(cfg.settleMs,undefined,{signal});
        const after=pointId && (await inspectPoints(lesson,signal)).find(p=>p.id===pointId && !p.resource);
        await check();
        outcome={confirmed:result.confirmed || after?.done===true,scope:pointId?'point':null};
      });
      return false;
    },{preferred:pointId?[pointId]:[]});
    if (!outcome) fail('目标标签或任务点已变化，请重新扫描','STRUCTURE');
    if (job.ended && !outcome.confirmed) {
      const after=(await chapters(page,course)).find(c=>c.id===chapterId);
      await check();
      if (after?.done) return {confirmed:true,scope:'chapter'};
    }
    return outcome;
  },true);
}

async function run(db,index,row,owner,ready) {
  const cfg=db.config(), taskId=row.id, runId=randomUUID();
  const job={taskId,runId,owner,pid:process.pid,state:'running',startedAt:now(),heartbeatAt:now(),
    type:row.type,courseId:row.courseId,chapterId:row.chapterId,cardId:row.cardId,pointId:row.pointId,
    headless:db.browserMode?.headless??true,muted:db.browserMode?.muted??true,
    checkpoint:checkpoint(index.dir,row),started:false,ended:false,confirmed:false,retries:0};
  let controller,fatal;
  function save() {
    job.updatedAt=now();
    db.write('media-job',job);
  }
  function change(action) {
    if (job.state==='stopped') return;
    if (action==='stop' || action==='pause') {
      job.state=action==='stop'?'stopped':'paused';
      controller?.abort();
      if (job.media) job.media.playing=false;
    } else if (action==='resume' && job.state==='paused') job.state='running';
    index.singleMedia(taskId,job.state);
    save();
  }
  const stop=()=>change('stop');
  index.singleMedia(taskId,'running');
  save();
  process.on('SIGINT',stop);
  process.on('SIGTERM',stop);
  const timer=setInterval(()=>{
    try {
      currentJob(db,owner,taskId,runId);
      const req=db.read('media-control');
      if (req?.taskId===taskId && req.runId===runId && req.id!==job.ack && req.expiresAt>Date.now()) {
        job.ack=req.id;
        change(req.action);
      }
      if (Date.now()-Date.parse(job.heartbeatAt)>=5000) { job.heartbeatAt=now(); save(); }
    } catch(e) { fatal=e; controller?.abort(); }
  },150);
  try {
    ready?.(snapshot(job));
    while (job.state!=='stopped') {
      if (fatal) throw fatal;
      if (job.state==='paused') { await delay(120); continue; }
      if (job.ended) { job.state='unconfirmed'; break; }
      controller=new AbortController();
      const {signal}=controller;
      try {
        currentJob(db,owner,taskId,runId);
        const result=await playOnce(db,row,job,signal,cfg,save,index);
        if (signal.aborted) continue;
        Object.assign(job,result,{state:result.confirmed?'done':'unconfirmed'});
        break;
      } catch(e) {
        if (signal.aborted) continue;
        const transient=e.retryable || frameChanged(e) || exitCode(e)===6 || /crashed|has been closed|disconnected/i.test(e.message);
        if (['AUTH','LOGIN','MANUAL'].includes(e.code) || !transient) throw e;
        if (job.ended || job.retries>=cfg.retries) { job.taskErrorCode=6; throw e; }
        job.media=null;
        job.retries++;
        save();
        await delay(Math.min(8000,1000*2**(job.retries-1)),undefined,{signal}).catch(()=>{});
      }
    }
  } catch(e) {
    job.state='failed';
    job.taskErrorCode??=exitCode(e);
    job.error=message(e);
  } finally {
    clearInterval(timer);
    process.off('SIGINT',stop);
    process.off('SIGTERM',stop);
    job.pid=null;
    if (job.media) job.media.playing=false;
    job.finishedAt=now();
    const stored=db.read('media-job');
    if (stored?.runId===runId && stored.taskId===taskId && stored.owner===owner) save();
  }
  const code=job.taskErrorCode??(job.state==='unconfirmed'?2:0);
  index.singleMedia(taskId,job.state);
  index.emit?.(taskId,'media.finished',code);
  return {...snapshot(job),code};
}

export function executeMedia(db,{id,owner,root,runId},ready) {
  return db.exclusive(async()=>{
    currentJob(db,owner,id,runId);
    const existing=db.read('media-job');
    if (existing?.owner===owner && live(existing) || live(db.read('tasks'))) fail('已有播放任务占用会话','ELOCKED');
    const index=learning(db,owner);
    try {
      const row=target(index,id);
      const reason=mediaBlock(row);
      if (reason) fail(`该音视频暂不可播放（${reason}）`,reason==='exam'?'MANUAL':'ARGS');
      return await withCapacity(root,()=>run(db,index,row,owner,ready));
    } finally { index.close(); }
  });
}

function background(db,options) {
  return new Promise((resolve,reject)=>{
    const child=fork(new URL('./media-worker.js',import.meta.url),[JSON.stringify(options)],{
      env:{...process.env,XXT_HOME:db.home},detached:true,stdio:['ignore','ignore','ignore','ipc'],
    });
    child.once('error',reject);
    child.once('exit',()=>reject(new Error('单项播放进程在确认启动前退出')));
    child.once('message',({data,error,code})=>{
      child.unref();
      if (error) reject(Object.assign(new Error(error),{code}));
      else resolve(data);
    });
  });
}

export async function mediaAction(db,action,id,opts={}) {
  if (!['inspect','status','play','pause','resume','stop'].includes(action)) fail('单项播放操作无效');
  const owner=session(db).account;
  const index=learning(db,owner,{readOnly:true});
  let row,job;
  try {
    row=target(index,id);
    job=currentJob(db,owner,id,opts.runId);
    if (action==='inspect' || action==='status') {
      const data=snapshot(job??{taskId:id,runId:null,state:'idle',type:row.type,courseId:row.courseId,
        chapterId:row.chapterId,cardId:row.cardId,pointId:row.pointId,checkpoint:checkpoint(workspace(db,owner),row)});
      if (action==='inspect') return {...data,task:row,playable:!mediaBlock(row),reason:mediaBlock(row)};
      return data;
    }
  } finally { index.close(); }
  if (action!=='play') {
    if (!job && !(action==='resume' && row.state==='paused')) fail('当前单项播放与目标任务不匹配');
    if (live(job)) return command(db,owner,job,action);
    if (action!=='resume' || job && !['interrupted','stopped','failed'].includes(snapshot(job).state)) fail('此单项播放未在运行');
  }
  const options={owner,id,root:opts.root??db.home,runId:action==='resume'?job?.runId:opts.runId,browserMode:db.browserMode};
  return opts.background?background(db,options):executeMedia(db,options);
}
