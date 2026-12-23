import { setTimeout as delay } from 'node:timers/promises';
import { learning,includeVisited } from './learning.js';
import { identity,session,withPage } from './browser.js';
import { listCourses,chapters,chapterEntry,openChapter,inspect } from './catalog.js';
import {captureRegion} from './visual-evidence.js';
import {writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {randomUUID} from 'node:crypto';
import { inspectChapter,contentEntries } from './chapter-content.js';
import { inspectMedia } from './lesson.js';
import { key,select,active } from './runner.js';
import { workList,workDetail } from './works.js';
import { downloadMaterials,downloadDocument } from './materials.js';
import { workspace } from './workspace.js';
import { readWithVerification } from './verification.js';
import { collectQuizzes,quizStore,draftQuiz,waitQuiz } from './quiz-store.js';
import { clean,exitCode,message } from './store.js';
import { traverse } from './traverse.js';
import {checkQuizzes} from './quiz-read.js';
import {noteInspection} from './scan-facts.js';

function fail(text,code='ARGS') { throw Object.assign(new Error(text),{code}); }
async function check(page,owner) {
  if (identity(await page.context().storageState())!==owner) fail('登录身份发生变化','AUTH');
}

async function scanImage(index,owner,page,lesson,c,row) {
  const cid=key(c),state=index.scanState(cid,row.id);
  if (!state || state.complete && !state.conflict || state.state==='restricted') return;
  const candidates=[];
  try {
    if (lesson && !lesson.isClosed()) {
      for (const {frame} of await inspect(lesson)) {
        if (!/^https:\/\/(?:[\w-]+\.)*chaoxing\.com\//i.test(frame.url())) continue;
        const status=frame.locator('.testTit_status:visible');
        if (state.pendingSheets) candidates.push(['status',status.filter({hasText:/^\s*(?:待完成|未完成|未提交)\s*$/})]);
        candidates.push(['status',status],['header',frame.locator('.newTestTitle:visible')],
          ['empty',frame.getByText('暂无内容',{exact:true}).filter({visible:true})]);
      }
    }
    if (page!==lesson && !page.isClosed()) candidates.push(['catalog',(await chapterEntry(page,c,row)).item]);
    for (const [kind,item] of candidates) {
      if (await item.count()!==1) continue;
      const png=await captureRegion(item,{kind});
      if (!png) continue;
      await check(page,owner);
      const path=join(index.dir.home,`scan-${randomUUID()}.png`);
      writeFileSync(path,png,{mode:0o600,flag:'wx'});
      const {id,name,done,points,observedAt,state:status,complete,...details}=state;
      index.recordScan(cid,row.id,status,{...details,image:{kind,path}});
      return;
    }
  } catch(e) {
    if (['MANUAL','AUTH','LOGIN'].includes(e.code)) throw e;
    // Screenshot failures never turn an incomplete observation into a successful one.
  }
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
    draftQuiz(store,data);
  },token);
}

export async function readLesson(db,owner,index,lesson,c,row,fetchId) {
  const target=fetchId?index.task(fetchId):null;
  let result;
  const ids=[];
  await check(lesson,owner);
  await traverse(lesson,undefined,index,key(c),row.id,async(card,points)=>{
    const data=await readCard(db,owner,index,lesson,c,row,fetchId);
    if (fetchId) result=data;
    else ids.push(...data);
  },{target,initialTimeout:12000});
  return fetchId?result??{ids,changed:true}:ids;
}

async function readCard(db,owner,index,lesson,c,row,fetchId) {
  const cid=key(c);
  await lesson.waitForLoadState('load',{timeout:5000}).catch(()=>{});
  await delay(800);
  const {items,points}=await inspectChapter(lesson);
  if (items.some(i=>i.type==='verification')) {
    await check(lesson,owner);
    index.discover(cid,row.id,contentEntries(items));
    fail('请手动完成验证','MANUAL');
  }
  let media=await inspectMedia(lesson,points);
  let sheets=[];
  if (!fetchId && !items.some(i=>i.type==='exam')) {
    const {result,blocked}=await checkQuizzes(lesson,{includeHeaders:true});
    sheets=result.map(({key,group})=>({key,status:group.status??'unknown'}));
    noteInspection({sheets,blocked,media,points});
    if (blocked) items.push({type:'exam',title:row.name});
    if (sheets.length && !items.some(i=>i.type==='quiz')) items.push({type:'quiz',title:row.name});
  }
  if (row.points===0 || row.done) media=media.filter(m=>m.point?.assigned);
  await check(lesson,owner);
  index.observe(cid,row.id,points);
  if (!items.length && !media.length && !points.length && row.points!==0 && !row.done) items.push({type:'unknown',title:row.name});
  // A survey reads sheet headers only. Do not replace cached titles or drafts with question text.
  const entries=contentEntries(items).map(item=>!fetchId && item.type==='quiz'
    ? {type:'quiz',key:item.key,point:item.point,title:row.name,headerOnly:true}:item);
  const ids=[...index.discover(cid,row.id,entries),...index.media(cid,row.id,media)];
  if (sheets.length) index.observeSheets(cid,row.id,sheets);
  if (row.points!==0 && !row.done && !items.some(i=>i.type==='unknown')) index.reconcile(cid,row.id,ids);
  if (!fetchId) return ids;
  const target=ids.includes(fetchId)?fetchId:null;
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

// A chapter icon may turn green on the first visit. Only a receipt for the same sheet clears its pending flag.
export async function verifySheet(db,owner,index,page,item) {
  const store=quizStore(db,owner,item.courseId,item.chapterId,item.quizId??'quiz');
  const prior=store.read('quiz');
  if (!prior?.sheetKey || prior.fingerprint!==item.fingerprint) return false;
  const state=await waitQuiz(page);
  const matches=state.result.filter(r=>r.key===prior.sheetKey);
  if (state.blocked || matches.length!==1) return false;
  const {group,data}=matches[0];
  if (!group.submitted || group.failed || group.ambiguous || data.canSubmit) return false;
  await check(page,owner);
  const saved={...prior,pendingAnswer:false,submitted:true,writable:false,
    ...(Number.isFinite(group.score)?{score:group.score}:{})};
  store.write('quiz',saved);
  index.confirmSheet(item.id,prior.fingerprint);
  return true;
}

export async function onlineTask(db,id,fetch,{download=true}={}) {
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
          if (download) {
            const dir=workspace(db,owner,{id:item.courseId},item.workId);
            const materials=await downloadMaterials(page,workspace(db,owner,{id:item.courseId},item.workId,true).home);
            result={directory:dir.home,work,materials};
            dir.write('manifest',{...result,updatedAt:new Date().toISOString()});
          }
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
        if (!fetch && item.pendingAnswer && !/限时|考试/.test(row.name)) {
          const lesson=await openChapter(page,c,row);
          let confirmed=false;
          const verify=async()=>{confirmed=await verifySheet(db,owner,index,lesson,item);};
          if (!item.cardId || item.cardId==='default') await verify();
          else await traverse(lesson,undefined,index,item.courseId,row.id,verify,{target:item});
          return {scope:'quiz',confirmed,task:index.task(id)};
        }
        if (fetch && /限时|考试/.test(row.name)) fail('考试或限时任务请本人处理','MANUAL');
        if (!fetch && item.pointId && !item.pendingAnswer && (!row.done || item.pointDone===false) && !/限时|考试/.test(row.name)) {
          const lesson=await openChapter(page,c,row);
          await check(lesson,owner);
          let point;
          await traverse(lesson,undefined,index,item.courseId,row.id,async()=>{
            const {points,items}=await inspectChapter(lesson);
            await check(lesson,owner);
            if (items.some(t=>t.type==='verification')) fail('请手动完成验证','MANUAL');
            index.observe(item.courseId,row.id,points);
            point=points.find(p=>p.id===item.pointId);
          },{target:item});
          return {scope:'point',confirmed:point?.done===true,point:point??null,task:index.task(id)};
        }
        if (fetch && (!row.done || item.pendingAnswer)) {
          const lesson=await openChapter(page,c,row);
          result=await readLesson(db,owner,index,lesson,c,row,id);
          if (result.changed) return {...result,confirmed:false,scope:'chapter'};
        }
      }
      const task=index.task(id);
      return {...result,task,confirmed:task.state==='done',scope:item.workId?'work':task.pointDone===true && result.ids?'point':'chapter'};
    });
  }));
}

// The caller owns the account lock and has already matched this chapter against the live catalog.
export async function scanChapter(db,owner,index,page,c,row,waitVerification=false) {
  const cid=key(c);
  if (/限时|考试/.test(row.name)) {
    index.recordScan(cid,row.id,'restricted');
    return false;
  }
  const inspectTarget=target=>readWithVerification(target,async()=>{
    if (target.url().startsWith('chrome-error:')) throw Object.assign(new Error('章节页面加载超时'),{retryable:true});
    return inspect(target);
  },waitVerification);
  let lesson;
  try {
    lesson=await openChapter(page,c,row,inspectTarget);
    await readWithVerification(lesson,()=>readLesson(db,owner,index,lesson,c,row),waitVerification);
    if (index.scanState(cid,row.id)?.state==='failed') throw Object.assign(new Error('章节标签加载超时'),{retryable:true});
    await scanImage(index,owner,page,lesson,c,row);
    return lesson===page;
  } catch(e) {
    if (!['AUTH','LOGIN','MANUAL'].includes(e.code)) {
      await check(page,owner);
      index.recordScan(cid,row.id,'failed',{code:exitCode(e)});
      await scanImage(index,owner,page,lesson,c,row);
    }
    throw e;
  } finally {
    if (lesson && lesson!==page && !lesson.isClosed()) await lesson.close();
  }
}

export async function scan(db,input,opts) {
  const seconds=Number(opts.interval??5);
  if (!Number.isInteger(seconds)||seconds<2||seconds>300) fail('扫描间隔需为 2 至 300 秒整数');
  if (!!input===!!opts.all) fail('请提供选课范围或 --all');
  const limit=opts.limit===undefined?Infinity:Number(opts.limit);
  if (opts.limit!==undefined && (!Number.isSafeInteger(limit)||limit<1)) fail('章节上限需为正整数');
  if (opts.catalogOnly && (opts.includeDone || opts.zeroOnly || opts.incremental || opts.limit!==undefined)) fail('仅目录模式不支持章内筛选');
  return db.exclusive(()=>indexed(db,(index,owner)=>withPage(db,new AbortController().signal,async page=>{
    await page.setViewportSize({width:1600,height:960});
    const read=fn=>readWithVerification(page,fn,opts.waitVerification);
    const chosen=select(await read(()=>listCourses(page)),input,opts.all);
    const scope=JSON.stringify([chosen.map(key),!!opts.catalogOnly,!!opts.chaptersOnly,
      ...((opts.includeDone||opts.zeroOnly||opts.incremental)?[!!opts.includeDone,!!opts.zeroOnly,!!opts.incremental]:[])]);
    const progress=opts.resume?index.dir.read('scan'):{scope,completed:[],finished:false};
    if (!progress || progress.finished || progress.scope!==scope) fail('没有相同范围和选项的未完成扫描');
    const seen=new Set(progress.completed),issues=[];
    const visited=includeVisited({},seen);
    let attempted=0,reused=0,limited=false;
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
      if (attempted>=limit && !seen.has(`${cid}/catalog`)) { limited=true; break; }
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
      const matches=row=>(opts.includeDone || !row.done) && (!opts.zeroOnly || row.points===0);
      progress.plan??={};
      if (!opts.catalogOnly) {
        const planned=progress.plan[cid]??rows.filter(matches).map(r=>r.id);
        progress.plan[cid]=[...new Set([...planned,...(visited[cid]??[])])];
      }
      const selected=new Set(progress.plan[cid]);
      save();
      let reload=false, complete=true;
      const known=new Set(rows.map(r=>r.id));
      for (const id of selected) if (!known.has(id)) {
        issues.push({token:`${cid}/${id}`,error:'原名单章节已从目录消失，请重新扫描',code:7});
        complete=false;
      }
      for (const row of opts.catalogOnly?[]:rows) {
        if (!selected.has(row.id) || seen.has(`${cid}/${row.id}`)) continue;
        if (/限时|考试/.test(row.name)) { index.recordScan(cid,row.id,'restricted'); continue; }
        if (opts.incremental && index.scanState(cid,row.id)?.complete) { reused++; continue; }
        if (attempted>=limit) { limited=true; complete=false; break; }
        attempted++;
        const success=await part(`${cid}/${row.id}`,async()=>{
          if (reload) {
            const fresh=(await refresh()).find(r=>r.id===row.id);
            if (!fresh || fresh.name!==row.name) fail('章节已变化，请重新扫描','STRUCTURE');
            Object.assign(row,{...fresh,points:fresh.points});
            await pace();
          }
          reload=true;
          reload=await scanChapter(db,owner,index,page,c,row,opts.waitVerification);
        });
        if (!success) {
          complete=false;
          if (index.scanState(cid,row.id)?.state!=='failed') index.recordScan(cid,row.id,'failed',{code:issues.at(-1).code});
        }
      }
      if (complete) {
        seen.add(`${cid}/catalog`);
        save();
      }
    }
    progress.finished=!limited && !issues.length;
    save();
    return {finished:progress.finished,selection:chosen.map(key),issues,scanned:seen.size,attempted,reused,limited,
      courses:index.summary().courses.filter(c=>chosen.some(row=>key(row)===c.id))};
  })));
}
