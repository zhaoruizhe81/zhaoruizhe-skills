import {setTimeout as delay} from 'node:timers/promises';
import {identity,withPage} from './browser.js';
import {chapters,inspect,listCourses,openChapter} from './catalog.js';
import {checkQuizzes,readQuizzes} from './quiz-read.js';
import {cachedSheet,collectQuizzes,validQuizImage} from './quiz-store.js';
import * as fields from './quiz.js';
import {scopedKey} from './card-context.js';
import {indexed,readLesson,verifySheet} from './task-service.js';
import {observeChapter} from './reading.js';
import {diagnose} from './diagnose.js';
import {workList} from './works.js';
import {key} from './runner.js';
import {exitCode,message} from './store.js';
import {traverse} from './traverse.js';

function fail(text,code='ARGS') { throw Object.assign(new Error(text),{code}); }
async function check(page,owner) {
  if (identity(await page.context().storageState())!==owner) fail('登录身份发生变化','AUTH');
}

// Pure reads must not create empty quiz directories for chapters that were never collected.
export function localQuiz(index,row) {
  const quizId=row.quizId??'quiz';
  const sheet=cachedSheet(index.dir.home,row);
  if (!sheet) return null;
  const {folder,data,timing}=sheet;
  try {
    const issues=[...(data.issues??[])];
    for (const q of data.questions) if (q.visual && !validQuizImage(folder,q.image)) {
      delete q.image;
      issues.push(`第 ${q.number} 题缺少截图`);
    }
    const complete=!!data.questions.length && data.complete!==false && !issues.length;
    // A complete legacy snapshot may have no evidence of writable controls.
    const single=quizId==='quiz' || !!row.cardId && quizId===scopedKey('quiz',{id:row.cardId});
    const writable=single && complete && !data.submitted && data.writable===true && timing.expired!==true;
    return {...data,issues,complete,writable,deadline:timing.deadline,expired:timing.expired};
  } catch { return null; }
}

export function quizList(index,opts={}) {
  const list=index?.tasks({type:'quiz',pending:opts.pending,course:opts.course})??[];
  return list.map(row=>{
    const cache=localQuiz(index,row),questions=cache?.questions??[];
    const stage=row.state==='done'?'done':row.state==='unconfirmed'?row.stage??'unconfirmed':
      cache?.submitted?'submitted':row.state==='review'?'review':!cache?(['failed','blocked','collecting'].includes(row.stage)?row.stage:'discovered'):
      !cache.complete?'partial':row.stage??(row.state==='drafted'?'drafted':'ready');
    return {...row,stage,quizId:row.quizId??'quiz',fingerprint:cache?.fingerprint??row.fingerprint,
      questionCount:questions.length,visual:questions.filter(q=>q.visual).length,types:[...new Set(questions.map(q=>q.type))],
      complete:!!cache?.complete,writable:!!cache?.writable,missing:!cache?.complete,issues:cache?.issues??['未缓存或指纹不符'],
      collectedAt:cache?.collectedAt??null,deadline:cache?.deadline??null,expired:cache?.expired??null};
  }).filter(q=>(!opts.missing || q.missing) && (!opts.review || ['review','partial','filled','failed','blocked','submitted','unconfirmed'].includes(q.stage)) &&
    !(opts.pending && (q.expired===true || q.stage==='submitted')));
}

// One browser per batch. Catalog and work lists are each read at most once per course,
// except when the site reuses the directory tab for a chapter.
export async function batchReview(db,mode,opts={}) {
  const interval=Number(opts.interval??5);
  if (!Number.isInteger(interval)||interval<2||interval>300) fail('间隔需为 2 至 300 秒');
  return db.exclusive(()=>indexed(db,async(index,owner)=>{
    const task=db.read('tasks');
    const rows=mode==='collect'?quizList(index,{...opts,pending:true}).filter(r=>!r.claimedBy && !['submitted','unconfirmed','blocked'].includes(r.stage)):
      diagnose(task,index,opts).tasks;
    const blocked=new Set(index.tasks({pending:true}).filter(t=>['verification','exam','external'].includes(t.type) ||
      mode==='collect' && t.type==='quiz' && (t.claimedBy || t.state==='unconfirmed')).map(t=>`${t.courseId}/${t.chapterId}`));
    const results=[],issues=[];
    if (!rows.length) return {results,issues};
    return withPage(db,new AbortController().signal,async page=>{
      const courses=await listCourses(page);
      await check(page,owner);
      let next=Date.now()+interval*1000;
      async function pace() { await delay(Math.max(0,next-Date.now())); next=Date.now()+interval*1000; }
      async function part(courseId,chapterId,read) {
        try { await pace(); return await read(); }
        catch(e) {
          if (['AUTH','LOGIN','MANUAL'].includes(e.code) || e.verification) throw e;
          issues.push({courseId,chapterId,code:exitCode(e),error:message(e)});
        }
      }
      for (const [courseId,items] of Map.groupBy(rows,t=>t.courseId)) {
        const c=courses.find(c=>key(c)===courseId);
        if (!c) { issues.push({courseId,code:7,error:'课程已不在列表'}); continue; }
        if (items.some(t=>t.workId)) await part(courseId,null,async()=>{
          const works=await workList(page,c);
          await check(page,owner);
          for (const row of items.filter(t=>t.workId)) {
            const found=works.find(w=>w.id===row.workId);
            if (!found || found.title!==row.title) { issues.push({courseId,workId:row.workId,error:'作业消失或标题变化',code:7}); continue; }
            index.works(c,[found],false);
            results.push({courseId,workId:row.workId,confirmed:index.task(row.id).state==='done'});
          }
        });
        if (!items.some(t=>!t.workId)) continue;
        const refresh=async()=>{
          const list=await chapters(page,c);
          await check(page,owner);
          index.catalog(c,list);
          return list;
        };
        let list=await part(courseId,null,refresh);
        if (!list) continue;
        const targets=new Set(items.map(t=>t.chapterId).filter(Boolean));
        for (const chapterId of targets) {
          if (!list) list=await part(courseId,null,refresh);
          if (!list) break;
          const row=list.find(r=>r.id===chapterId);
          if (!row) { issues.push({courseId,chapterId,code:7,error:'目录已无此章'}); continue; }
          const pendingQuiz=items.some(t=>t.chapterId===chapterId && t.pendingAnswer);
          const pendingPoints=items.filter(t=>t.chapterId===chapterId && t.pointId && t.pointDone===false);
          const result={courseId,chapterId,confirmed:row.done && !pendingQuiz && !pendingPoints.length};
          results.push(result);
          const revisit=mode==='verify'?pendingPoints.length>0:mode==='collect' && pendingQuiz;
          if (row.done && !revisit) continue;
          if (mode==='verify' && !items.some(t=>t.chapterId===chapterId && t.pointId)) continue;
          if (/限时|考试/.test(row.name) || blocked.has(`${courseId}/${chapterId}`) || items.some(t=>t.chapterId===chapterId && ['verification','exam','external'].includes(t.type))) {
            result.skipped='manual'; continue;
          }
          await part(courseId,chapterId,async()=>{
            let before=list;
            list=null;
            let lesson;
            try { lesson=await openChapter(page,c,row); }
            catch(e) {
              // Only retry read-only verification. After a navigation timeout the directory may already be gone.
              if (mode!=='verify' || exitCode(e)!==6 || e.verification) throw e;
              await pace();
              before=await refresh();
              const fresh=before.find(r=>r.id===chapterId);
              if (!fresh || fresh.name!==row.name) fail('章节已变化，请重新扫描','STRUCTURE');
              Object.assign(row,{...fresh,points:fresh.points});
              await pace();
              lesson=await openChapter(page,c,fresh);
            }
            try {
              if (mode==='verify') {
                await check(lesson,owner);
                const observed=new Set();
                const tour=await traverse(lesson,undefined,index,courseId,chapterId,async card=>{
                  await observeChapter(lesson,index,owner,courseId,chapterId);
                  observed.add(card.id);
                },{initialTimeout:12000});
                result.points=index.points(courseId,chapterId).filter(p=>observed.has(p.cardId));
                if (row.done && !pendingQuiz && pendingPoints.length) result.confirmed=pendingPoints.every(t=>
                  result.points.some(p=>p.id===t.pointId && p.done===true));
                result.skippedCards=tour.skipped;
              } else if (mode==='collect') {
                const pending=items.filter(t=>t.chapterId===chapterId);
                result.ids=[];
                result.complete=true;
                const visited=new Set();
                const tour=await traverse(lesson,undefined,index,courseId,chapterId,async card=>{
                  const local=pending.filter(t=>(t.cardId??'default')===card.id);
                  if (!local.length) return;
                  visited.add(card.id);
                  const phase=value=>{ for (const t of local) index.quizPhase(t.id,value,t.fingerprint); };
                  phase('collecting');
                  try {
                    const records=await collectQuizzes(db,owner,lesson,courseId,chapterId);
                    if (!records.length) { phase('blocked'); result.skipped='manual'; result.complete=false; return; }
                    result.ids.push(...index.quizzes(courseId,chapterId,records));
                    result.complete &&= records.every(r=>r.complete);
                  } catch(e) { phase(e.code==='MANUAL'?'blocked':'failed'); throw e; }
                });
                result.skippedCards=tour.skipped;
                if (pending.some(t=>!visited.has(t.cardId??'default'))) { result.complete=false; result.skipped='card_changed'; }
              } else result.ids=await readLesson(db,owner,index,lesson,c,row);
            } finally {
              if (lesson!==page && !lesson.isClosed()) { await lesson.close(); list=before; }
            }
          });
        }
      }
      return {results,issues,confirmed:results.filter(t=>t.confirmed).length};
    });
  }));
}

// 按任务 ID 提交时只定位提交按钮。即便页面异步恢复了其他答案，也不重新填答。
async function submitSavedQuiz(page,answers,beforeSubmit) {
  const state=await checkQuizzes(page);
  if (state.blocked || state.result.length!==1) fail('测验受限或不唯一','MANUAL');
  const [{frame,data,quiz}]=await readQuizzes(page,state);
  if (fields.quizTiming(quiz).expired===true) fail('测验已截止，不能提交','MANUAL');
  if (data.uncertain || data.failed || data.submitted || !data.canSubmit || !quiz.complete ||
      quiz.fingerprint!==answers.fingerprint || !fields.matchesAnswers(quiz.questions,answers.answers))
    fail('测验、暂存答案或提交控件发生变化，请重新核对','MANUAL');
  const expected=JSON.stringify(data);
  const bound=await frame.evaluateHandle(fields.scan,{bind:true,expected});
  try {
    const handle=await frame.evaluateHandle(fields.scan,{bound,expected,submit:true});
    try {
      const button=handle.asElement();
      if (!button) fail('测验提交入口已变化','MANUAL');
      if (fields.quizTiming(quiz).expired===true) fail('测验已截止，不能提交','MANUAL');
      await beforeSubmit();
      if (!await frame.evaluate(fields.scan,{bound,expected,verify:true})) fail('提交前测验已变化，请人工核对','MANUAL');
      await button.click({timeout:3000});
    } finally { await handle.dispose(); }
  } finally { await bound.dispose(); }
  const end=Date.now()+5000;
  do {
    const current=(await inspect(page,fields.scan)).find(f=>f.frame===frame)?.data;
    if (current?.failed) break;
    if (current?.submitted) return {fingerprint:quiz.fingerprint,submitted:true,verified:true};
    await delay(100);
  } while (Date.now()<end);
  fail('测验提交回执未确认，请核对平台，勿重复提交','MANUAL');
}

export async function writeQuiz(db,answers,submit,expectedOwner,{taskId,checkSaved=false}={}) {
  const {courseId,chapterId,fingerprint}=answers;
  if (answers.needsReview || answers.analysis!==undefined && (!Array.isArray(answers.analysis) ||
    answers.analysis.length!==answers.answers.length || answers.analysis.some(r=>!r || r.needsReview!==false || !['medium','high'].includes(r.confidence)))) fail('答案仍需复核');
  return db.exclusive(()=>indexed(db,(index,owner)=>{
    if (expectedOwner && owner!==expectedOwner) fail('账号已变更','AUTH');
    const requested=answers.quizId??'quiz';
    const selected=index.tasks({course:courseId,type:'quiz'}).find(r=>r.chapterId===chapterId && (r.quizId??'quiz')===requested);
    if (!(checkSaved && !submit && taskId) && selected && localQuiz(index,selected)?.expired===true)
      fail('测验已截止，不能填写或提交','MANUAL');
    return withPage(db,new AbortController().signal,async page=>{
    function checkDraft() {
      if (!taskId) return;
      if (selected?.id!==taskId) fail('测验与授权任务 ID 不一致');
      const task=index.task(taskId);
      const stages=submit?['saved']:checkSaved?['drafted','saved']:['drafted'];
      if (task.state!=='drafted' || !stages.includes(task.stage) || task.fingerprint!==fingerprint ||
          JSON.stringify(task.draft)!==JSON.stringify(answers)) fail('请重新核对测验草稿和暂存状态');
    }
    checkDraft();
    if (requested!=='quiz' && (!selected?.cardId || scopedKey('quiz',{id:selected.cardId})!==requested)) fail('同页多份测验请本人核对','MANUAL');
    if (selected?.cardStatus && selected.cardStatus!=='visited') fail('原标签暂不可用','MANUAL');
    const c=(await listCourses(page)).find(c=>key(c)===courseId);
    if (!c) fail('没有匹配的课程与班级');
    async function chapter(source) {
      const rows=await chapters(source,c);
      await check(source,owner);
      index.catalog(c,rows);
      const row=rows.find(r=>r.id===chapterId);
      if (!row || /限时|考试/.test(row.name)) fail('章节已变化或为限时考试','MANUAL');
      return row;
    }
    const row=await chapter(page);
    if (row.done && !selected?.pendingAnswer) fail('该章已完成');
    async function locate(target,register) {
      let record,id;
      async function read() {
        const records=await collectQuizzes(db,owner,target,courseId,chapterId);
        if (records.length!==1 || !records[0].complete || records[0].submitted || records[0].quizId!==requested) fail('测验不唯一、已提交或缺题','MANUAL');
        record=records[0];
        if (row.done && !record.pendingAnswer) fail('卷内未确认待完成，请核对测验状态','MANUAL');
        if (record.fingerprint!==fingerprint) fail('测验指纹变化，请重新核对');
        if (register) [id]=index.quizzes(courseId,chapterId,records);
      }
      if (!selected?.cardId || selected.cardId==='default') await read();
      else await traverse(target,undefined,index,courseId,chapterId,read,{target:selected});
      if (!record || register && selected && selected.id!==id) fail('原测验标签或任务发生变化','MANUAL');
      return {record,id};
    }
    const target=await openChapter(page,c,row);
    const {id,record}=await locate(target,true);
    const item=index.task(id);
    if (checkSaved && !submit && taskId) {
      const saved=fields.matchesAnswers(record.questions,answers.answers);
      if (saved) checkDraft();
      const stage=saved?'saved':'review';
      index.quizPhase(id,stage,fingerprint);
      return {courseId,chapterId,id,fingerprint,stage,saved,verified:saved,submitted:false,confirmed:false,checkOnly:true};
    }
    if (fields.quizTiming(record).expired===true) fail('测验已截止，不能填写或提交','MANUAL');
    if (!checkSaved && record.writable===false) fail('当前题目可读取，但填写控件尚未核实','MANUAL');
    checkDraft();
    if (item.state==='review' || item.draft && (item.draft.fingerprint!==fingerprint || JSON.stringify(item.draft.answers)!==JSON.stringify(answers.answers))) fail('请先更新并复核本地草稿');
    index.quizPhase(id,'filling',fingerprint);
    let attempted=false;
    let result;
    try {
      const beforeSubmit=async()=>{
        await check(target,owner);
        if (taskId) {
          const current=index.task(taskId);
          if (taskId!==id || current.stage!=='filling' || current.state!=='drafted' ||
              JSON.stringify(current.draft)!==JSON.stringify(answers)) fail('提交前测验草稿或任务已变化');
        }
        index.quizPhase(id,'unconfirmed',fingerprint);
        attempted=true;
      };
      result=submit && taskId ? await submitSavedQuiz(target,answers,beforeSubmit) :
        await fields.quiz(target,{answers:{...answers,quizId:'quiz'},submit,beforeSubmit});
      await check(target,owner);
    } catch(e) {
      if (!attempted) index.quizPhase(id,'failed',fingerprint);
      if (attempted && taskId && !['MANUAL','AUTH','LOGIN'].includes(e.code)) fail('提交结果未确认，请核对平台，勿重复提交','MANUAL');
      throw e;
    }
    index.quizPhase(id,submit?'submitted':'filled',fingerprint);
    const data={courseId,chapterId,id,...result,stage:submit?'submitted':'filled',saved:null,confirmed:false};
    try {
      if (target!==page && !target.isClosed()) await target.close();
      const verification=taskId?await page.context().newPage():page;
      const fresh=await chapter(verification);
      if (fresh.done && !record.pendingAnswer) return {...data,stage:'done',confirmed:true};
      if (!submit) {
        const reopened=await openChapter(verification,c,fresh);
        const {record}=await locate(reopened,false);
        data.saved=fields.matchesAnswers(record.questions,answers.answers);
        data.stage=data.saved?'saved':'review';
      } else if (record.pendingAnswer && record.sheetKey) {
        const reopened=await openChapter(verification,c,fresh);
        const verify=async()=>{data.confirmed=await verifySheet(db,owner,index,reopened,index.task(id));};
        if (!selected?.cardId || selected.cardId==='default') await verify();
        else await traverse(reopened,undefined,index,courseId,chapterId,verify,{target:selected});
        if (data.confirmed) return {...data,stage:'done'};
        data.stage='unconfirmed';
      } else data.stage='unconfirmed';
    } catch(e) {
      index.quizPhase(id,submit?'unconfirmed':'review',fingerprint);
      if (['AUTH','LOGIN'].includes(e.code)) throw e;
      fail('已操作，平台回查中断，请先核对，勿重复提交','MANUAL');
    }
    index.quizPhase(id,data.stage,fingerprint);
    return data;
    });
  }));
}
