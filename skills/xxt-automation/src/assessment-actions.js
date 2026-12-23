import {answer,evaluate,localWork,packet} from './answer.js';
import {identity,session,withPage} from './browser.js';
import {listCourses} from './catalog.js';
import {offline} from './diagnose.js';
import {key} from './runner.js';
import {localQuiz,quizList,writeQuiz} from './study-review.js';
import {indexed,onlineTask} from './task-service.js';
import {workDetail} from './works.js';

function fail(message,code='ARGS') { throw Object.assign(new Error(message),{code}); }
function number(value) {
  if (!['string','number'].includes(typeof value) || !/^[1-9]\d*$/.test(value) || !Number.isSafeInteger(Number(value)))
    fail('请指定从 1 开始的题号');
  return Number(value);
}
function isKind(row,kind) {
  return kind==='quiz' ? row.type==='quiz' && !!row.chapterId : row.type==='homework' && !!row.workId;
}
function target(index,kind,id,course) {
  const row=index.task(id);
  if (!isKind(row,kind) || (course!==undefined && row.courseId!==course)) fail('任务类型或课程与任务 ID 不匹配');
  return row;
}

async function reviewed(index,row,action) {
  if (row.claimedBy) fail('任务已被认领','ELOCKED');
  if (row.type==='quiz' && action!=='save') {
    const quiz=localQuiz(index,row);
    if (quiz?.expired) fail('测验已截止，请跳过','MANUAL');
    if (quiz?.writable===false) fail('题目可读取，但填写控件尚未核实','MANUAL');
  }
  const stages=action==='submit'?['saved']:action==='save' && row.type==='quiz'?['drafted','saved']:['drafted'];
  if (row.state!=='drafted' || !stages.includes(row.stage) || !row.draft || row.fingerprint!==row.draft.fingerprint)
    fail(action==='submit'?'仅可提交已复核且已核实暂存的草稿，请先核对平台状态':'请先更新并复核草稿，避免重复写入');
  if (row.draft.submit || (row.draft.taskId!==undefined && row.draft.taskId!==row.id) ||
      (await evaluate(index,row.id,row.draft)).needsReview) fail('请复核草稿及任务标识');
  return row.draft;
}

async function workWrite(db,id,action,opts) {
  const submit=action==='submit';
  const question=submit?undefined:number(opts.question);
  if (!submit && (!Array.isArray(opts.file) || !opts.file.length || opts.file.some(f=>typeof f!=='string' || !f.trim())))
    fail('上传需指定题号和非空文件列表');
  const files=submit?null:[...opts.file];
  return db.exclusive(()=>indexed(db,async(index,owner)=>{
    const task=target(index,'work',id,opts.course);
    if (task.claimedBy) fail('任务已被认领','ELOCKED');
    if (['done','unconfirmed','blocked'].includes(task.state) || ['submitted','unconfirmed'].includes(task.stage))
      fail('请核对作业状态，勿重复操作','MANUAL');
    const options=submit ? {task,submit:true,savedDraft:await reviewed(index,task,action),
      beforeSubmit:()=>index.beginSubmission(id,task.draft)} :
      {task,question,file:files,submit:false,fingerprint:localWork(index,task)?.fingerprint};
    return withPage(db,new AbortController().signal,async page=>{
      const course=(await listCourses(page)).find(c=>key(c)===task.courseId);
      if (!course) fail('未找到原课程和班级','STRUCTURE');
      if (identity(await page.context().storageState())!==owner) fail('账号已变更','AUTH');
      const result=await workDetail(page,course,task.workId,options,owner);
      if (identity(await page.context().storageState())!==owner) fail('账号已变更','AUTH');
      if (result.id!==task.workId || result.verified!==true || result.submitted!==submit)
        fail('新页未核实作业操作，请人工核对，勿重复操作','MANUAL');
      index.works(course,[result],false);
      return {...result,workId:task.workId,confirmed:submit,...(submit?{stage:'done'}:{saved:true})};
    });
  }));
}

export async function assessmentAction(db,kind,action,id,opts={},body) {
  if (!['quiz','work'].includes(kind)) fail('请选择 quiz 或 work');
  if (action==='submit' && (!id || opts.confirm!==id)) fail('提交须用 --confirm 重复完整任务 ID');
  if (opts.submit || opts.answers!==undefined || (action!=='submit' && opts.confirm!==undefined) || (action!=='draft' && body!==undefined) ||
      (action!=='upload' && (opts.question!==undefined || opts.file!==undefined)) || opts.existing!==undefined)
    fail('草稿、附件和正式提交必须分开操作');
  const owner=session(db).account;
  if (action==='list') return offline(db,index=>{
    if (!index) return {count:0,tasks:[]};
    const filter={course:opts.course,pending:opts.pending};
    const rows=kind==='quiz'?quizList(index,filter):index.tasks({...filter,type:'homework'}).filter(r=>isKind(r,kind));
    return {count:rows.length,tasks:rows.map(row=>({...row,taskId:row.id}))};
  });
  if (typeof id!=='string' || !/^[a-f0-9]{32}$/.test(id)) fail('请使用列表中的完整任务 ID');
  const local=offline(db,index=>{
    if (!index) fail('本地尚未建立任务库');
    let row=target(index,kind,id,opts.course);
    if (row.replacementId) {
      if (!['show','image','inspect','verify','collect'].includes(action)) fail('任务已重新关联，请使用新任务 ID 复核后操作');
      id=row.replacementId;
      row=target(index,kind,id,opts.course);
    }
    if (!['show','image','verify'].includes(action) && [row.chapter,row.title,row.cardLabel].some(s=>/考试|(?<!不)限时|倒计时|监考/.test(s)))
      fail('考试或限时任务请本人核对','MANUAL');
    if (action==='show') {
      const cache=kind==='quiz'?localQuiz(index,row):localWork(index,row);
      return {task:row,[kind]:cache,questions:cache?.questions??[]};
    }
    if (action==='inspect') return packet(index,id);
    if (action==='image' && kind==='quiz') {
      const n=number(opts.number);
      const q=localQuiz(index,row)?.questions[n-1];
      if (!q?.visual || !q.image) fail('该题没有有效的缓存截图，请核对题号或重新采集');
      return {number:n,image:q.image,path:q.image};
    }
  });
  if (local) return {...local,id,taskId:id};
  async function run() {
    if (action==='draft') {
      if ((body?.taskId!==undefined && body.taskId!==id) || body?.confirm!==undefined) fail('请核对草稿任务 ID，草稿不可夹带提交确认');
      return answer(db,id,{stdin:true,token:opts.token},body);
    }
    if (action==='collect') return answer(db,id,{collect:true});
    if (action==='verify') return onlineTask(db,id,false);
    if (kind==='work') {
      if (action==='download') return onlineTask(db,id,true);
      if (action==='upload' || action==='submit') return workWrite(db,id,action,opts);
      if (action==='fill' || action==='save') return answer(db,id,{apply:true,taskId:id,transient:action==='fill'});
    } else if (['fill','save','submit'].includes(action)) {
      const draft=await indexed(db,index=>reviewed(index,target(index,kind,id,opts.course),action));
      const data=await writeQuiz(db,draft,action==='submit',owner,{taskId:id,checkSaved:action==='save'});
      if (action==='submit') data.verified=data.confirmed;
      return data;
    }
    fail('该任务不支持此操作');
  }
  return {...await run(),id,taskId:id};
}
