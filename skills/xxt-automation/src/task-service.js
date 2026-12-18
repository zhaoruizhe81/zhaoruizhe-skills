import { setTimeout as delay } from 'node:timers/promises';
import { learning } from './learning.js';
import { identity,session,withPage } from './browser.js';
import { listCourses,chapters,openChapter,inspect } from './catalog.js';
import { inspectContent } from './content.js';
import { inspectMedia } from './lesson.js';
import { key,select,active } from './runner.js';
import { workList,workDetail } from './works.js';
import { downloadMaterials,downloadDocument } from './materials.js';
import { workspace } from './workspace.js';
import { readWithVerification } from './verification.js';
import { collectQuizzes,quizStore,draftQuiz } from './quiz-store.js';
import { clean,exitCode,message } from './store.js';

function fail(text,code='ARGS') { throw Object.assign(new Error(text),{code}); }
async function check(page,owner) {
  if (identity(await page.context().storageState())!==owner) fail('登录身份发生变化','AUTH');
}

export async function indexed(db,fn) {
  const owner=session(db).account;
  const index=learning(db,owner);
  try {
    const last=db.read('tasks');
    if (session(db).account!==owner) fail('登录身份发生变化','AUTH');
    if (!active(last)) index.migrate(last);
    return await fn(index,owner);
  } finally { index.close(); }
}

export function saveDraft(db,owner,index,id,body,token) {
  return index.draft(id,body,(row,data)=>{
    if (row.type!=='quiz') return;
    if (data.needsReview!==undefined && typeof data.needsReview!=='boolean') fail('needsReview 必须是布尔值');
    if (data.analysis!==undefined && (!Array.isArray(data.analysis) || data.analysis.length!==data.answers?.length ||
      data.analysis.some(q=>!q || typeof q.explanation!=='string' || typeof q.source!=='string' ||
        !['high','medium','low'].includes(q.confidence) || typeof q.needsReview!=='boolean'))) fail('逐题提供 explanation、source、confidence 和 needsReview');
    if (row.fingerprint && row.fingerprint!==data.fingerprint) fail('测验指纹已更改，请重新读取');
    const store=quizStore(db,owner,row.courseId,row.chapterId,row.quizId??'quiz');
    draftQuiz(store,data,(q,picks)=>{
      if (!Array.isArray(picks) || !picks.length || !picks.every(s=>typeof s==='string' && s.trim())) return false;
      if (q.type==='short-answer') return picks.length===1;
      if (picks.length!==q.blanks?.length) return false;
      return q.type==='fill' || q.type==='word-fill' && picks.every(s=>q.wordBank.some(w=>w.label===s));
    });
  },token);
}

export function contentEntries(items) {
  return items.map(({type,key,title,text,links})=>({type,key,title,content:{text,links}}));
}

export async function readLesson(db,owner,index,lesson,c,row,fetchId) {
  const cid=key(c);
  await lesson.waitForLoadState('load',{timeout:5000}).catch(()=>{});
  await delay(800);
  const items=await inspectContent(lesson);
  if (items.some(i=>i.type==='verification')) {
    await check(lesson,owner);
    index.discover(cid,row.id,contentEntries(items));
    fail('请手动完成验证','MANUAL');
  }
  const media=await inspectMedia(lesson);
  await check(lesson,owner);
  if (!items.length && !media.length) items.push({type:'unknown',title:row.name});
  const ids=[...index.discover(cid,row.id,contentEntries(items)),...index.media(cid,row.id,media)];
  if (!items.some(i=>i.type==='unknown')) index.reconcile(cid,row.id,ids);
  if (!fetchId) return ids;
  const target=ids.includes(fetchId)?fetchId:ids.length===1?ids[0]:null;
  if (!target) return {ids,changed:true};
  const task=index.task(target);
  const store=workspace(db,owner,{id:cid},row.id);
  let questions,materials=[];
  if (task.type==='quiz' && !items.some(i=>i.type==='exam')) {
    const records=await collectQuizzes(db,owner,lesson,cid,row.id);
    if (!records.length) fail('考试或限时任务请本人处理','MANUAL');
    const current=index.quizzes(cid,row.id,records);
    if (!current.includes(target)) return {ids:index.tasks({course:cid}).filter(t=>t.chapterId===row.id).map(t=>t.id),changed:true};
    questions=records[current.indexOf(target)];
  } else if (['pdf','ppt'].includes(task.type)) {
    materials=await downloadDocument(lesson,workspace(db,owner,{id:cid},row.id,true).home,task.content.links);
  }
  const result={id:target,type:task.type,content:task.content,questions,materials};
  store.write(`content-${target}`,result);
  return {...result,ids,directory:store.home,changed:fetchId!==target};
}

export async function onlineTask(db,id,fetch) {
  return db.exclusive(()=>indexed(db,async(index,owner)=>{
    const item=index.task(id);
    if (fetch && ['verification','exam'].includes(item.type)) fail('请本人打开该任务','MANUAL');
    return withPage(db,new AbortController().signal,async page=>{
      const c=(await listCourses(page)).find(c=>key(c)===item.courseId);
      if (!c) fail('当前列表没有匹配的课程与班级','STRUCTURE');
      let result={};
      if (item.workId) {
        if (fetch) {
          const work=await workDetail(page,c,item.workId);
          await check(page,owner);
          const dir=workspace(db,owner,{id:item.courseId},item.workId);
          const materials=await downloadMaterials(page,workspace(db,owner,{id:item.courseId},item.workId,true).home);
          result={directory:dir.home,work,materials};
          dir.write('manifest',{...result,updatedAt:new Date().toISOString()});
          index.works(c,[work],false);
        } else {
          const rows=await workList(page,c);
          await check(page,owner);
          const found=rows.find(w=>w.id===item.workId);
          if (!found || clean(found.title)!==item.title) fail('作业消失或标题已变，请重新扫描','STRUCTURE');
          index.works(c,rows);
        }
      } else {
        const rows=await chapters(page,c);
        await check(page,owner);
        const row=rows.find(r=>r.id===item.chapterId);
        if (!row) fail('章节已变化，请重新扫描','STRUCTURE');
        index.catalog(c,rows);
        if (fetch && /限时|考试/.test(row.name)) fail('考试或限时任务请本人处理','MANUAL');
        if (fetch && !row.done) {
          const lesson=await openChapter(page,c,row);
          result=await readLesson(db,owner,index,lesson,c,row,id);
          if (result.changed) return {...result,confirmed:false,scope:'chapter'};
        }
      }
      const task=index.task(id);
      return {...result,task,confirmed:task.state==='done',scope:item.workId?'work':'chapter'};
    });
  }));
}

export async function scan(db,input,opts) {
  const seconds=Number(opts.interval??5);
  if (!Number.isInteger(seconds)||seconds<2||seconds>300) fail('扫描间隔需为 2 至 300 秒整数');
  if (!!input===!!opts.all) fail('请提供选课范围或 --all');
  return db.exclusive(()=>indexed(db,(index,owner)=>withPage(db,new AbortController().signal,async page=>{
    const read=fn=>readWithVerification(page,fn,opts.waitVerification);
    const chosen=select(await read(()=>listCourses(page)),input,opts.all);
    const scope=JSON.stringify([chosen.map(key),!!opts.catalogOnly,!!opts.chaptersOnly]);
    const progress=opts.resume?index.dir.read('scan'):{scope,completed:[],finished:false};
    if (!progress || progress.finished || progress.scope!==scope) fail('没有相同范围和选项的未完成扫描');
    const seen=new Set(progress.completed),issues=[];
    let next=Date.now()+seconds*1000;
    async function pace() {
      await delay(Math.max(0,next-Date.now()));
      next=Date.now()+seconds*1000;
    }
    function save() { index.dir.write('scan',{...progress,completed:[...seen],updatedAt:new Date().toISOString()}); }
    save();
    async function part(token,fn) {
      if (seen.has(token)) return true;
      try {
        await pace();
        await fn();
        seen.add(token); save();
        return true;
      } catch(e) {
        if (['AUTH','LOGIN','MANUAL'].includes(e.code)) throw e;
        issues.push({token,error:message(e),code:exitCode(e)});
        return false;
      }
    }
    for (const c of chosen) {
      const cid=key(c);
      if (!opts.chaptersOnly) await part(`${cid}/works`,async()=>{
        const rows=await read(()=>workList(page,c));
        await check(page,owner);
        index.works(c,rows);
      });
      if (seen.has(`${cid}/catalog`)) continue;
      const refresh=async()=>{
        const rows=await read(()=>chapters(page,c));
        await check(page,owner);
        index.catalog(c,rows);
        return rows;
      };
      let rows;
      // Reopen unfinished directories to locate any remaining chapters by ID.
      seen.delete(`${cid}/directory`);
      if (!await part(`${cid}/directory`,async()=>{rows=await refresh();})) continue;
      let reload=false, complete=true;
      for (const row of opts.catalogOnly?[]:rows) {
        if (row.done || /限时|考试/.test(row.name)) continue;
        const success=await part(`${cid}/${row.id}`,async()=>{
          if (reload) {
            const fresh=(await refresh()).find(r=>r.id===row.id);
            if (!fresh || fresh.name!==row.name) fail('章节已变化，请重新扫描','STRUCTURE');
            if (fresh.done) return;
            await pace();
          }
          reload=true;
          const inspectTarget=target=>readWithVerification(target,()=>inspect(target),opts.waitVerification);
          const lesson=await openChapter(page,c,row,inspectTarget);
          try {
            await readWithVerification(lesson,()=>readLesson(db,owner,index,lesson,c,row),opts.waitVerification);
          } finally {
            if (lesson!==page && !lesson.isClosed()) { await lesson.close(); reload=false; }
          }
        });
        if (!success) complete=false;
      }
      if (complete) {
        seen.add(`${cid}/catalog`);
        save();
      }
    }
    progress.finished=!issues.length;
    save();
    return {finished:progress.finished,selection:chosen.map(key),issues,scanned:seen.size,
      courses:index.summary().courses.filter(c=>chosen.some(row=>key(row)===c.id))};
  })));
}
