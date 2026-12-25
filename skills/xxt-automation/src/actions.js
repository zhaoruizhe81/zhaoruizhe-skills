import fs from 'node:fs';
import path from 'node:path';
import lockfile from 'proper-lockfile';
import { active } from './runner.js';
import { offline } from './diagnose.js';
import { indexed } from './task-service.js';
import { exitCode } from './store.js';
import { localQuiz } from './study-review.js';
import { localWork,workAccess } from './answer.js';
import { mediaBlock } from './single-media.js';

const fail=text=>{throw Object.assign(new Error(text),{code:'ARGS'});};
const groups={
  media:'inspect play pause resume stop status',
  document:'inspect read download extract page',
  quiz:'list inspect collect show image draft fill save submit verify',
  work:'list inspect collect show download draft fill upload save submit verify',
  page:'inspect screenshot evidence',
};
const remote=new Set(['media play','media resume','document inspect','document read','document download',
  'quiz collect','quiz fill','quiz save','quiz verify','quiz submit','work collect','work download','work upload',
  'work fill','work save','work submit','work verify','page inspect','page screenshot','page evidence','verify','points','scan','fetch','read']);
const options={
  play:'[--background]',pause:'[--run-id <runId>]',stop:'[--run-id <runId>]',resume:'[--background] [--run-id <runId>]',
  list:'[--course <courseId>] [--pending]',image:'<number>',page:'<number>',draft:'--stdin [--token <token>]',
  upload:'--question <number> --file <paths...>',submit:'--confirm <taskId>',
};
export const definitions=Object.entries(groups).flatMap(([group,names])=>names.split(' ').map(verb=>{
  const name=`${group} ${verb}`;
  if (name==='page evidence') return {group,verb,name,online:true,syntax:'page evidence <taskId|courseId> [chapterId]'};
  return {group,verb,name,online:remote.has(name),syntax:[name,verb==='list'?'':'<taskId>',options[verb]].filter(Boolean).join(' ')};
}));

export function sessionFacts(db) {
  if (!db) return {};
  const lock=fs.statSync(path.join(db.home,'active.lock'),{throwIfNoEntry:false});
  const job=db.read('media-job');
  const session=db.read('session');
  const media=job?.owner===session?.account && active(job)?{taskId:job.taskId,runId:job.runId,state:job.state}:null;
  return {hasSession:!!session?.account,loginPaused:!!session?.disabled,
    browserBusy:!!(lock && Date.now()-lock.mtimeMs<=10000)||!!media||active(db.read('tasks')),media};
}

export function taskKind(t) {
  if (['pdf','ppt','article'].includes(t.type)) return 'document';
  if (['video','audio'].includes(t.type)) return 'media';
  if (t.type==='quiz') return 'quiz';
  if (t.workId) return 'work';
  return null;
}

export function capabilities(db,id,facts=sessionFacts(db)) {
  const constraints={...facts,submissionNeedsConfirmation:true};
  const global=['capabilities','status','report','doctor','account list'];
  if (!facts.hasSession || facts.loginPaused) global.push('login');
  else global.push('courses','chapters','cards','inventory','tasks','task','events','diagnose','quiz list','work list');
  if (!facts.browserBusy && !facts.loginPaused && facts.hasSession) global.push('scan','points','evidence','resources');
  if (!id) return {actions:global,constraints};
  return offline(db,(index,owner)=>{
    if (!owner) throw Object.assign(new Error('请先登录'),{code:'AUTH'});
    if (!index) fail('未找到任务库');
    const task=index.task(id),kind=taskKind(task);
    const restricted=['exam','verification','external','interaction'].includes(task.type)||
      [task.title,task.chapter,task.cardLabel].some(t=>/考试|(?<!不)限时|倒计时|监考/.test(t));
    const limited=restricted || task.cardStatus && task.cardStatus!=='visited';
    const writable=!limited && !['done','blocked','unconfirmed'].includes(task.state) &&
      !['submitted','unconfirmed','filling','collecting','blocked'].includes(task.stage);
    const current=facts.media?.taskId===id;
    const last=kind==='media'?db.read('media-job'):null;
    const cache=kind==='quiz'?localQuiz(index,task):kind==='work'?localWork(index,task):null;
    const access=kind==='work'?workAccess(cache):kind==='quiz'?{writable:!!cache?.writable}:null;
    const ready=kind==='quiz'?cache?.complete&&!cache.submitted:access?.writable;
    const playable=writable && !mediaBlock(task);
    Object.assign(constraints,{taskId:id,kind,limited:!!limited,claimed:!!task.claimedBy,unbound:task.unbound,
      platformState:task.platformState,localState:task.localState,...(task.cardStatus&&{cardStatus:task.cardStatus}),
      ...(['quiz','work'].includes(kind)&&{cached:!!cache,complete:!!ready}),
      ...access,...(kind==='quiz'&&{deadline:cache?.deadline??null,expired:cache?.expired??null}),
      ...(kind==='media'&&{playable,reason:mediaBlock(task)}),
      ...(task.archived&&{archived:true,reason:task.archiveReason,replacementId:task.replacementId??null})});
    const actions=['task','events','capabilities'];
    if (task.chapterId) actions.push('cards');
    if (task.archived) return {actions:[...actions,...(kind==='media'?['media inspect','media status']:['quiz show'])],constraints};
    if (!facts.browserBusy && !facts.loginPaused) {
      actions.push('verify');
      // A directory-only verify cannot restore a skipped card with no known point ID.
      if (!restricted && task.chapterId && ['skipped:unstable','skipped:empty'].includes(task.cardStatus)) actions.push('points');
    }
    for (const {group,verb,name,online} of definitions) {
      if (verb==='list'||group!==kind && group!=='page') continue;
      if (online && (facts.browserBusy || facts.loginPaused) && !(current && name==='media resume')) continue;
      if (group==='page' && limited) continue;
      if (name==='page evidence' && !task.chapterId) continue;
      if (group==='media') {
        if (verb==='play' && (!playable || current)) continue;
        if (['stop','pause'].includes(verb) && (!current || verb==='pause' && facts.media.state!=='running')) continue;
        const previous=last?.taskId===id && last.owner===owner;
        if (verb==='resume' && !(current?facts.media.state==='paused':playable && (previous?
            !!last.pid || ['stopped','failed','interrupted'].includes(last.state):task.state==='paused'))) continue;
      }
      if (group==='document' && (verb==='read' && !writable || online && limited)) continue;
      if (group==='quiz'||group==='work') {
        if (verb==='image' && !cache?.questions?.some(q=>q.image)) continue;
        if (['inspect','collect'].includes(verb) && !writable || verb==='download'&&limited) continue;
        if (['draft','fill','save','submit','upload'].includes(verb)) {
          if (verb==='upload' && !access?.uploadQuestions.length) continue;
          if (kind==='quiz' && ['fill','submit'].includes(verb) && (!access.writable || cache?.expired===true)) continue;
          if (!writable || !ready && verb!=='upload' || task.claimedBy && verb!=='draft') continue;
          if (['fill','save','submit'].includes(verb) && (task.state!=='drafted' || !task.draft || task.stage==='review' ||
              task.fingerprint!==task.draft.fingerprint || task.fingerprint!==cache?.fingerprint)) continue;
          if (verb==='submit' && task.stage!=='saved' || ['fill','save'].includes(verb) && task.stage!=='drafted' && !(name==='quiz save' && task.stage==='saved')) continue;
        }
      }
      actions.push(name);
    }
    return {actions,constraints};
  });
}

export function resultStatus(action,data) {
  if (data.issues?.[0]?.code) return [data.issues[0].code,data.issues[0].error];
  if (data.materials?.some(m=>m.error)) return [2,'部分素材下载失败'];
  if (action.endsWith(' submit') && data.confirmed!==true) return [4,'提交结果待核对，请勿重复提交'];
  if (data.saved===false && / (save|fill)$/.test(action)) return [2,'平台未确认保存'];
  if (action==='document read' && !data.confirmed) return [2,'平台未确认阅读完成'];
  if (action.startsWith('document ') && (data.missing || data.scanned)) return [2,data.scanned?'扫描页缺少可提取文字':'材料或页码缺失'];
  if ((action.startsWith('page ')||action==='document inspect') && data.changed) return [2,'未匹配原任务，请核对最新页面结构'];
  if (data.changed && / (download|collect)$/.test(action)) return [2,'任务标识已变化'];
  if (action.endsWith(' collect') && data.complete===false) return [2,'题目采集不完整，请核对缺项'];
  if (action.startsWith('media ') && Number.isInteger(data.code)) return [data.code,data.error??null];
  return [0,null];
}

// A worker may outlive the CLI. Keep the SQLite connection, never a transaction, across the action.
export async function tracked(db,name,id,fn) {
  if (!id || !remote.has(name) && !/(^| )(draft|pause|stop)$/.test(name)) return fn();
  return indexed(db,async index=>{
    const task=index.task(id);
    const [group,verb]=name.split(' ');
    if (verb && group!=='page' && taskKind(task)!==group) fail('动作与任务类型不匹配');
    let release;
    if (verb==='submit') {
      try { release=await lockfile.lock(index.dir.home,{lockfilePath:path.join(index.dir.home,`submit-${id}.lock`)}); }
      catch(e) { if (e.code==='ELOCKED') throw Object.assign(new Error('当前任务正在提交'),{code:e.code}); throw e; }
    }
    const event=name.replace(' ','.');
    try {
      index.emit(id,event,0,'start');
      let code=1;
      try {
        const data=await fn();
        [code]=resultStatus(name,data);
        return data;
      } catch(e) { code=exitCode(e); throw e; }
      finally { index.emit(id,event,code); }
    } finally { await release?.(); }
  });
}
