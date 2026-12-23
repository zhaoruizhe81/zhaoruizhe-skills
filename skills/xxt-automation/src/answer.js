import fs from 'node:fs';
import path from 'node:path';
import {identity,withPage} from './browser.js';
import {listCourses} from './catalog.js';
import {key} from './runner.js';
import {clean} from './store.js';
import {localQuiz,writeQuiz} from './study-review.js';
import {indexed,onlineTask,saveDraft} from './task-service.js';
import {workDetail} from './works.js';
import * as quiz from './quiz.js';

function fail(text,code='ARGS') { throw Object.assign(new Error(text),{code}); }
function eligible(row) {
  return !row.archived && (row.type==='quiz'||(row.type==='homework' && row.workId)) && !['done','blocked','unconfirmed'].includes(row.state) &&
    !['collecting','filling','blocked','submitted','unconfirmed'].includes(row.stage) &&
    (!row.cardStatus || row.cardStatus==='visited') && !/考试|(?<!不)限时作答|倒计时/.test(row.title);
}
export function localWork(index,row) {
  if (!row.workId || !/^[a-f0-9]{32}$/.test(row.id)) return null;
  const file=path.join(index.dir.home,`work-${row.id}.json`);
  const stat=fs.lstatSync(file,{throwIfNoEntry:false});
  if (!stat?.isFile() || stat.size>16*1024*1024) return null;
  const cache=JSON.parse(fs.readFileSync(file,'utf8'));
  if (cache.courseId!==row.courseId || cache.workId!==row.workId || cache.work?.id!==row.workId ||
      clean(cache.work.title)!==row.title || !cache.work.fingerprint || !cache.work.questions?.length) return null;
  return cache.work;
}
export function workAccess(data) {
  const open=!!(data?.editable && !data.restricted && !data.submitted && data.questions?.length);
  return {writable:open && data.questions.every(q=>q.writable===true && ['single','multiple','judgment','fill','word-fill','short-answer'].includes(q.type)),
    uploadQuestions:open?data.questions.flatMap((q,i)=>q.canAttach===true?[i+1]:[]):[]};
}
function cached(index,row) {
  const data=row.workId?localWork(index,row):localQuiz(index,row);
  if (!data || data.submitted || data.restricted || (row.workId?!workAccess(data).writable:!data.complete)) return null;
  return data;
}
function ref(row,data) {
  return {courseId:row.courseId,...(row.workId?{workId:row.workId}:{chapterId:row.chapterId,quizId:row.quizId??'quiz'}),fingerprint:data.fingerprint};
}
export function packet(index,id,course) {
  let row;
  if (id) row=index.task(id);
  else {
    const rows=index.tasks({pending:true,course}).filter(t=>eligible(t) && !t.claimedBy &&
      !['drafted','review'].includes(t.state) && !['saved','filled','review'].includes(t.stage));
    const next=rows.find(r=>cached(index,r))??rows[0];
    if (!next) return {task:null,next:'idle'};
    row=index.task(next.id);
  }
  if (!eligible(row)) fail('请核对任务类型、提交状态和访问限制','MANUAL');
  const {id:taskId,courseId,chapterId,workId,title,state,stage}=row;
  const task={id:taskId,courseId,chapterId,workId,title,state,stage};
  const data=cached(index,row);
  if (!data) {
    const work=row.workId && localWork(index,row);
    if (work) return {task,next:'review',questions:work.questions,...workAccess(work),reasons:['题型或控件尚未确认可填写']};
    return {task,next:'collect',reasons:row.type==='quiz'?localQuiz(index,row)?.issues:undefined};
  }
  const materials=index.tasks({course:courseId}).filter(t=>['article','ppt','pdf'].includes(t.type) &&
    (!t.cardStatus || t.cardStatus==='visited')).sort((a,b)=>Number(b.chapterId===chapterId)-Number(a.chapterId===chapterId))
    .slice(0,12).map(({id,title,type,chapterId})=>({id,title,type,chapterId}));
  return {task,next:row.stage==='saved'?'saved':row.draft?'review':'answer',
    questions:data.questions,materials,draft:row.draft,
    template:{...ref(row,data),answers:data.questions.map(()=>[]),analysis:data.questions.map(()=>({explanation:'',source:'',confidence:'low',needsReview:true}))}};
}

export function checkAnalysis(body,{required=false}={}) {
  if (body?.needsReview!==undefined && typeof body.needsReview!=='boolean') fail('needsReview 必须为布尔值');
  if (body?.analysis===undefined && !required) return [];
  if (!Array.isArray(body?.answers) || !Array.isArray(body.analysis) || body.analysis.length!==body.answers.length) fail('每题均需提供答案和分析');
  const review=[];
  for (const [i,q] of body.analysis.entries()) {
    if (typeof q?.explanation!=='string'|| !q.explanation.trim() || typeof q.source!=='string' ||
      typeof q.needsReview!=='boolean'|| !['low','medium','high'].includes(q.confidence)) fail(`第 ${i+1} 题需提供解析、来源、置信度和复核标志`);
    if (q.needsReview || q.confidence==='low' || !q.source.trim()) review.push(i+1);
  }
  return review;
}
export function allowOnline(body) {
  if (checkAnalysis(body).length || body.needsReview) fail('答案仍需复核');
}

export async function evaluate(index,id,body) {
  const row=index.task(id);
  if (!eligible(row)) fail('任务尚未开放或需本人核对','MANUAL');
  const data=cached(index,row);
  if (!data || !body) fail('请先采集题目并提供草稿');
  for (const [k,v] of Object.entries(ref(row,data))) if (body[k]!==v) fail(`请核对答案的 ${k}`);
  const review=checkAnalysis(body,{required:true});
  if (row.workId) {
    const {validateWorkAnswers}=await import('./work-answers.js');
    validateWorkAnswers(data,body);
  } else if (body.answers.length!==data.questions.length || data.questions.some((q,i)=>!quiz.validatePicks(q,body.answers[i]))) {
    fail('题数、空位、答案格式或选项与测验不匹配');
  }
  const needsReview=!!body.needsReview||review.length>0;
  return {id,count:data.questions.length,review,needsReview,next:needsReview?'review':'ready',submitted:false};
}

export async function answer(db,id,opts,body) {
  if (opts.stdin && (!body || typeof body!=='object' || Array.isArray(body) || body.submit)) fail('请提供非空的答案对象，填写和提交需分开操作');
  if (opts.collect) {
    const target=await indexed(db,index=>packet(index,id,opts.course));
    if (!target.task) return target;
    id=target.task.id;
    const result=await onlineTask(db,id,true,{download:false});
    if (result.changed || result.confirmed) return {id,changed:!!result.changed,confirmed:result.confirmed,ids:result.ids,next:'refresh'};
    if (result.questions?.complete===false) {
      const {questions,issues}=result.questions;
      const {courseId,chapterId,title,state,stage}=result.task;
      return {id,task:{id,courseId,chapterId,title,state,stage},complete:false,questions,reasons:issues,next:'review'};
    }
  }
  if (!body && !opts.review && !opts.apply) return indexed(db,index=>packet(index,id,opts.course));
  const checked=await indexed(db,async(index,owner)=>{
    const row=index.task(id);
    const draft=body??row.draft;
    const result=await evaluate(index,id,draft);
    if (body) {
      const saved=saveDraft(db,owner,index,id,{...body,needsReview:result.needsReview},opts.token);
      return {...result,state:saved.state};
    }
    if (!opts.apply) return {...result,state:row.state,stage:row.stage,next:row.stage==='saved'?'saved':row.state==='review'?'review':result.next};
    if (opts.taskId && (opts.taskId!==id || row.stage!=='drafted' || row.fingerprint!==draft.fingerprint || row.claimedBy))
      fail('请核对授权任务、认领和草稿版本');
    if (result.needsReview || row.state!=='drafted' || ['filled','saved','review'].includes(row.stage)) fail('请先核对并更新待复核草稿，避免重复写入');
    return {draft,owner,workId:row.workId};
  });
  if (!opts.apply) return checked;
  const {draft,owner,workId}=checked;
  if (!workId) return writeQuiz(db,draft,false,owner);
  return db.exclusive(()=>indexed(db,(index,current)=>{
    const row=index.task(id);
    if (owner!==current || row.state!=='drafted' || (opts.taskId && row.stage!=='drafted') || JSON.stringify(row.draft)!==JSON.stringify(draft)) fail('账号或草稿已变更');
    return withPage(db,new AbortController().signal,async page=>{
      const c=(await listCourses(page)).find(c=>key(c)===draft.courseId);
      if (!c) fail('课程已不在列表');
      const transient=opts.transient===true;
      if (!transient) index.startWorkFill(id,draft);
      const data=await workDetail(page,c,workId,{answers:draft,transient},owner);
      if (identity(await page.context().storageState())!==owner) fail('账号已变更','AUTH');
      if (transient) {
        const latest=index.task(id);
        if (latest.state!=='drafted' || latest.stage!=='drafted' || JSON.stringify(latest.draft)!==JSON.stringify(draft))
          fail('页面已填，期间草稿变更，请核对平台自动保存情况','MANUAL');
        return {id,transient:true,verified:data.verified,saved:null,submitted:false,stage:'drafted',
          message:'仅核实当页填写结果，页面已关闭，平台是否自动保存未知。'};
      }
      index.works(c,[data],false);
      index.finishWorkFill(id,draft,data.saved===true);
      return {id,verified:data.verified,saved:data.saved,stage:data.saved?'saved':'review',submitted:false};
    });
  }));
}
