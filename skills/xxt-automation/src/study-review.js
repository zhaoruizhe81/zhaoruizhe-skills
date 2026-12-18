import fs from 'node:fs';
import path from 'node:path';
import {setTimeout as delay} from 'node:timers/promises';
import {identity,withPage} from './browser.js';
import {chapters,listCourses,openChapter} from './catalog.js';
import {collectQuizzes,validQuizImage} from './quiz-store.js';
import {quiz} from './quiz.js';
import {indexed,readLesson} from './task-service.js';
import {diagnose} from './diagnose.js';
import {workList} from './works.js';
import {key} from './runner.js';
import {exitCode,message} from './store.js';

function fail(text,code='ARGS') { throw Object.assign(new Error(text),{code}); }
async function check(page,owner) {
  if (identity(await page.context().storageState())!==owner) fail('登录身份发生变化','AUTH');
}

// Pure reads must not create empty quiz directories for chapters that were never collected.
export function localQuiz(index,row) {
  const quizId=row.quizId??'quiz';
  if (!/^\d+:\d+$/.test(row.courseId) || !/^\d+$/.test(row.chapterId) || !/^[a-z0-9_-]{1,128}$/.test(quizId)) return null;
  const dir=path.join(index.dir.home,row.courseId.replace(':','-'),row.chapterId);
  const folder=quizId==='quiz'?dir:path.join(dir,`quiz-${quizId}`);
  try {
    const read=file=>{
      const stat=fs.lstatSync(file);
      if (!stat.isFile() || stat.size>16*1024*1024) throw new Error('缓存异常');
      return JSON.parse(fs.readFileSync(file,'utf8'));
    };
    const manifest=path.join(dir,'quiz-index.json');
    if (fs.existsSync(manifest) && !read(manifest).ids.includes(quizId)) return null;
    const data=read(path.join(folder,'quiz.json'));
    if (data.courseId!==row.courseId || data.chapterId!==row.chapterId || (data.quizId??'quiz')!==quizId ||
        !data.fingerprint || !Array.isArray(data.questions) || (row.fingerprint && row.fingerprint!==data.fingerprint)) return null;
    const issues=[...(data.issues??[])];
    for (const q of data.questions) if (q.visual && !validQuizImage(folder,q.image)) issues.push(`第 ${q.number} 题缺少截图`);
    return {...data,issues,complete:!!data.questions.length && data.complete!==false && !issues.length};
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
      complete:!!cache?.complete,missing:!cache?.complete,issues:cache?.issues??['未缓存或指纹不符'],collectedAt:cache?.collectedAt??null};
  }).filter(q=>(!opts.missing || q.missing) && (!opts.review || ['review','partial','filled','failed','blocked','submitted','unconfirmed'].includes(q.stage)));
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
          const result={courseId,chapterId,confirmed:row.done};
          results.push(result);
          if (mode==='verify' || row.done) continue;
          if (/限时|考试/.test(row.name) || blocked.has(`${courseId}/${chapterId}`) || items.some(t=>t.chapterId===chapterId && ['verification','exam','external'].includes(t.type))) {
            result.skipped='manual'; continue;
          }
          await part(courseId,chapterId,async()=>{
            const before=list;
            list=null;
            const lesson=await openChapter(page,c,row);
            try {
              if (mode==='collect') {
                const pending=items.filter(t=>t.chapterId===chapterId);
                const phase=value=>{ for (const t of pending) index.quizPhase(t.id,value,t.fingerprint); };
                phase('collecting');
                try {
                  const records=await collectQuizzes(db,owner,lesson,courseId,chapterId);
                  if (!records.length) { phase('blocked'); result.skipped='manual'; return; }
                  result.ids=index.quizzes(courseId,chapterId,records);
                  result.complete=records.every(r=>r.complete);
                } catch(e) { phase(e.code==='MANUAL'?'blocked':'failed'); throw e; }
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

export async function writeQuiz(db,answers,submit) {
  const {courseId,chapterId,fingerprint}=answers;
  if (answers.quizId && answers.quizId!=='quiz') fail('多份测验请本人核对','MANUAL');
  if (answers.needsReview || answers.analysis!==undefined && (!Array.isArray(answers.analysis) ||
    answers.analysis.length!==answers.answers.length || answers.analysis.some(r=>!r || r.needsReview!==false || !['medium','high'].includes(r.confidence)))) fail('答案仍需复核');
  return db.exclusive(()=>indexed(db,(index,owner)=>withPage(db,new AbortController().signal,async page=>{
    const c=(await listCourses(page)).find(c=>key(c)===courseId);
    if (!c) fail('没有匹配的课程与班级');
    async function chapter() {
      const rows=await chapters(page,c);
      await check(page,owner);
      index.catalog(c,rows);
      const row=rows.find(r=>r.id===chapterId);
      if (!row || /限时|考试/.test(row.name)) fail('章节已变化或为限时考试','MANUAL');
      return row;
    }
    const row=await chapter();
    if (row.done) fail('该章已完成');
    const target=await openChapter(page,c,row);
    const records=await collectQuizzes(db,owner,target,courseId,chapterId);
    if (records.length!==1 || !records[0].complete || records[0].submitted) fail('测验不唯一、已提交或缺题','MANUAL');
    if (records[0].fingerprint!==fingerprint) fail('测验指纹变化，请重新核对');
    const [id]=index.quizzes(courseId,chapterId,records);
    const item=index.task(id);
    if (item.state==='review' || item.draft && (item.draft.fingerprint!==fingerprint || JSON.stringify(item.draft.answers)!==JSON.stringify(answers.answers))) fail('请先更新并复核本地草稿');
    index.quizPhase(id,'filling',fingerprint);
    let attempted=false;
    let result;
    try {
      result=await quiz(target,{answers,submit,beforeSubmit:async()=>{
        await check(target,owner);
        index.quizPhase(id,'unconfirmed',fingerprint);
        attempted=true;
      }});
      await check(target,owner);
    } catch(e) {
      if (!attempted) index.quizPhase(id,'failed',fingerprint);
      throw e;
    }
    index.quizPhase(id,submit?'submitted':'filled',fingerprint);
    const data={courseId,chapterId,id,...result,stage:submit?'submitted':'filled',saved:null,confirmed:false};
    try {
      if (target!==page && !target.isClosed()) await target.close();
      const fresh=await chapter();
      if (fresh.done) return {...data,stage:'done',confirmed:true};
      if (!submit) {
        const reopened=await openChapter(page,c,fresh);
        const current=await collectQuizzes(db,owner,reopened,courseId,chapterId);
        const [record]=current;
        data.saved=current.length===1 && record.complete && record.fingerprint===fingerprint && record.questions.every((q,i)=>
          q.selected.length===answers.answers[i].length && q.selected.every(k=>answers.answers[i].includes(k)));
        data.stage=data.saved?'saved':'review';
      } else data.stage='unconfirmed';
    } catch(e) {
      index.quizPhase(id,submit?'unconfirmed':'review',fingerprint);
      if (['AUTH','LOGIN'].includes(e.code)) throw e;
      fail('已操作，平台回查中断，请先核对，勿重复提交','MANUAL');
    }
    index.quizPhase(id,data.stage,fingerprint);
    return data;
  })));
}
