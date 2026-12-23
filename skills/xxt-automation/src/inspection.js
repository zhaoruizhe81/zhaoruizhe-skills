import {createHash,randomUUID} from 'node:crypto';
import {writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {identity,session,withPage} from './browser.js';
import {chapters,inspect,listCourses,openChapter} from './catalog.js';
import {scopedKey} from './card-context.js';
import {inspectChapter,readable} from './chapter-content.js';
import {extractMaterial} from './extract.js';
import {learning} from './learning.js';
import {inspectMedia} from './lesson.js';
import {checkQuizzes,readQuizzes} from './quiz-read.js';
import {inspectReader} from './reader.js';
import {onlineReading} from './reading.js';
import {key} from './runner.js';
import {clean,exitCode} from './store.js';
import {onlineTask} from './task-service.js';
import {traverse} from './traverse.js';
import {workList} from './works.js';
import {workspace} from './workspace.js';

function fail(message,code='ARGS') { throw Object.assign(new Error(message),{code}); }
function guard(label) {
  if (/考试|限时|倒计时|答题时长|监考|exam(?!ple)|timed|testpaper/i.test(label?.replace(/[\s\u200b-\u200d]/g,'')))
    fail('考试和限时任务请本人处理','MANUAL');
}

function lookup(db,id,{document=false,offline=false}={}) {
  if (typeof id!=='string' || !/^[a-f0-9]{32}$/.test(id)) fail('请指定任务 ID');
  const {account:owner,disabled}=session(db);
  if (disabled && !offline) fail('请重新登录','LOGIN');
  workspace(db,owner);
  const index=learning(db,owner,{readOnly:true});
  try {
    const original=index.task(id);
    const task=original.replacementId?index.task(original.replacementId):original;
    if (['exam','verification','external','interaction'].includes(task.type)) fail('该任务请本人处理','MANUAL');
    if (!offline && task.cardStatus==='skipped:restricted') fail('该标签请本人处理','MANUAL');
    for (const label of [task.title,task.chapter,task.cardLabel]) guard(label);
    if (document && (!readable(task.type) || !task.chapterId)) fail('请选择 PDF、PPT 或图文任务');
    if (!/^\d+:\d+$/.test(task.courseId) || !/^\d+$/.test(task.chapterId??task.workId)) fail('请核对任务归属');
    return {task,owner};
  } finally { index.close(); }
}

// 浏览器异常可能附带完整请求地址、页面片段和选择器。
async function online(run) {
  try { return await run(); }
  catch (e) {
    if (exitCode(e)===6) fail('页面加载超时','ETIMEDOUT');
    const messages={AUTH:'登录已失效或身份变化',LOGIN:'请重新登录',MANUAL:'请本人核对页面限制或验证',
      ELOCKED:'已有任务占用会话',ARGS:'请核对当前账号的任务 ID',STRUCTURE:'页面结构变化，请重新检查任务'};
    if (Object.hasOwn(messages,e.code)) fail(messages[e.code],e.code);
    fail('任务页面检查失败','STRUCTURE');
  }
}

function pageNumber(value) {
  if (typeof value==='string' && /^\d+$/.test(value)) value=Number(value);
  if (!Number.isSafeInteger(value) || value<1) fail('页码应为正整数');
  return value;
}

export async function documentAction(db,action,id,opts={}) {
  if (!['inspect','read','download','extract','page'].includes(action)) fail('请核对文档动作');
  const number=action==='page'?pageNumber(opts.page):null;
  if (action==='inspect') return {action,...await inspectTarget(db,id,opts,true)};
  const {task,owner}=lookup(db,id,{document:true,offline:action==='page'||action==='extract'});
  const base={action,id,taskId:id,type:task.type};
  if (action==='read') {
    const {cards,points,...result}=await online(()=>onlineReading(db,{id}));
    return {...base,...result,cards:cards.map(({label,...card})=>card),points:points.map(({title,...point})=>point)};
  }
  if (action==='download') {
    const result=await online(()=>onlineTask(db,id,true));
    const materials=result.materials??[];
    const downloaded=materials.some(m=>m.path && !m.error);
    const cached=task.type==='article' && !!result.content?.text;
    const missing=!downloaded && !cached;
    const reason=result.changed?'target-changed':!missing?null:materials.length?'download-failed':
      result.task?.state==='done'?'completed':task.type==='article'?'no-text':'preview-only';
    return {...base,changed:!!result.changed,downloaded,cached,missing,reason,materials,directory:result.directory??null};
  }
  const dir=workspace(db,owner,{id:task.courseId},task.chapterId);
  const result=await extractMaterial(task,dir.home);
  delete result.links;
  if (session(db).account!==owner) fail('登录身份发生变化','AUTH');
  if (action==='extract') return {...base,...result};
  // 图文本身是一段连续正文，PDF/PPT 的预览摘录没有可靠页码。
  const {format,truncated,diagnostics}=result;
  const article=task.type==='article' && !!result.text;
  const pageCount=article?1:result.pageCount;
  if (pageCount && number>pageCount) fail('页码超出文档范围');
  const page=article?{number,title:result.title,text:result.text,images:0}:result.pages.find(p=>p.number===number)??null;
  return {...base,format,pageCount,number,page,missing:!page,scanned:!!page?.images && !page.text,truncated,diagnostics};
}

// 只采集已知控件的类型、数量和几何位置，不采集文本、属性、样式或像素。
function layout() {
  const selectors={card:'.ans-attach-ct,.prev_ul li',frame:'iframe',media:'audio,video',
    reader:'article,.pdf-reader,.ppt-reader,.pdfViewer,.fileBox,.doc-reader,[data-reader],embed,object',
    question:'.questionLi,.TiMu',control:'button,[role=button],input,select,textarea',loading:'.loading,[aria-busy=true]'};
  const boxes=[],counts={};
  for (const [kind,selector] of Object.entries(selectors)) {
    const elements=[...document.querySelectorAll(selector)].filter(el=>globalThis.__xxtVisible(el) &&
      !el.closest('[aria-hidden=true],[inert],nav,aside,header,footer,.user-info,.login'));
    counts[kind]=elements.length;
    for (const el of elements.slice(0,64)) {
      const {x,y,width,height}=el.getBoundingClientRect();
      boxes.push({kind,x,y,width,height});
    }
  }
  return {counts,boxes,width:innerWidth,height:innerHeight};
}

// 在独立离线上下文重绘结构。跨域 iframe、画布、图片和动态浮层都不会进入截图。
async function screenshot(page,rows) {
  const context=await page.context().browser().newContext({offline:true,javaScriptEnabled:false});
  try {
    const view=await context.newPage();
    const colors={card:'#137d69',frame:'#516080',media:'#ae5e14',reader:'#075ea6',question:'#8a49ac',control:'#536272',loading:'#bf3333'};
    const panels=rows.slice(0,24).map(({data},i)=>{
      const size=n=>Number.isFinite(n)?Math.round(n):0;
      const boxes=data.boxes.map(({kind,x,y,width,height})=>{
        if (!Object.hasOwn(colors,kind)) return '';
        return `<rect x="${size(x)}" y="${size(y)}" width="${size(width)}" height="${size(height)}" fill="${colors[kind]}" fill-opacity="0.14" stroke="${colors[kind]}" stroke-width="2"/>`;
      });
      return `<section>Frame ${i+1}<svg viewBox="0 0 ${size(data.width)} ${size(data.height)}">${boxes.join('')}</svg></section>`;
    });
    await view.setContent(`<style>body{font:16px sans-serif;color:#24344a}section{display:inline-block;width:600px;margin:12px}svg{display:block;background:#f3f6fa;width:100%;height:320px}</style>
      <div>${Object.entries(colors).map(([k,c])=>`<b style="color:${c}">${k}</b>`).join(' · ')}</div>${panels.join('')}`);
    return await view.screenshot({fullPage:true,timeout:5000});
  } finally { await context.close(); }
}

async function locate(page,task,owner,view) {
  if (task.source==='catalog') return {type:task.type};
  if (task.queue==='playback') {
    const media=await inspectMedia(page,view.points);
    const eligible=media.filter(m=>m.type===task.type && (!task.pointId || m.point?.id===task.pointId));
    const exact=eligible.filter(m=>task.content?.mediaId && m.mediaId===task.content.mediaId);
    if (exact.length===1) return exact[0];
    // A visible task host can precede both its player and the player's source.
    const points=view.points.filter(p=>p.id===task.pointId && p.type===task.type && !p.resource);
    if (points.length===1 && eligible.length<=1 && (!eligible[0]?.mediaId || !task.content?.mediaId))
      return {pointOnly:true};
    return null;
  }
  if (task.quizId) {
    const state=await checkQuizzes(page);
    if (state.blocked) fail('该测验请本人处理','MANUAL');
    return (await readQuizzes(page,state)).find(item=>scopedKey(item.quiz.quizId)===task.quizId);
  }
  // 与 learning.put 的任务键一致，避免用 discover 写入任务或使草稿进入复核。
  return view.items.find(item=>{
    if (item.type!==task.type || task.pointId && item.point?.id!==task.pointId) return false;
    const parts=[owner,task.courseId,task.chapterId,null,item.type,scopedKey(item.key)];
    return createHash('sha256').update(JSON.stringify(parts)).digest('hex').slice(0,32)===task.id;
  });
}

async function inspectLesson(page,course,task,owner,signal,result) {
  const {courseId,chapterId}=task;
  const row=(await chapters(page,course)).find(r=>r.id===chapterId);
  if (!row) { result.reason='chapter-missing'; return; }
  guard(row.name);
  result.chapterDone=row.done;
  result.catalogPoints=row.points??null;
  if (identity(await page.context().storageState())!==owner) fail('身份变化','AUTH');
  const lesson=await openChapter(page,course,row);
  // 定向巡检不更新任务状态，不将局部观察写作整章清单。
  const observer={owns:value=>value===owner,observe(){}};
  const tour=await traverse(lesson,signal,observer,courseId,chapterId,async card=>{
    guard(card.label);
    const view=await inspectChapter(lesson,signal);
    if ([...view.items,...view.points].some(item=>['exam','verification'].includes(item.type)))
      fail('请本人核对受限页面','MANUAL');
    result.cardId=card.id;
    result.points=view.points.map(p=>({id:p.id,cardId:card.id,type:p.type,required:p.assigned,done:p.done,evidence:p.evidence}));
    result.items=view.items.map(i=>({type:i.type,pointId:i.point?.id??null}));
    if (task.pointId && !view.points.some(p=>p.id===task.pointId && !p.resource)) {
      result.reason='point-missing';
      return;
    }
    const item=await locate(lesson,task,owner,view);
    if (!item) {
      if (task.queue==='playback' && task.pointId) {
        result.matchScope='point';
        result.reason='media-mismatch';
      } else result.reason='task-missing';
      return;
    }
    result.matched=true;
    if (item.pointOnly) result.matchScope='point';
    if (!readable(task.type)) return;
    const readers=[];
    for (const frame of item.point?.frames??[item.frame]) {
      if (!frame || view.items.some(i=>i!==item && readable(i.type) && i.frame===frame)) continue;
      const reader=await inspectReader(frame,item.type);
      if (reader) readers.push(reader);
    }
    if (readers.length===1) result.reader=readers[0];
    else result.reason=readers.length?'ambiguous':'unsupported';
  },{target:task.cardId?{cardId:task.cardId}:task});
  result.cards=[...tour.cards,...tour.skipped].map(({id,index,reason})=>({id,index,status:reason?'skipped':'visited',reason:reason??null}));
  if (!result.matched && !result.reason) {
    const card=result.cards.find(c=>c.id===task.cardId);
    result.reason=card?.reason??(card?'point-missing':'card-missing');
  }
  return lesson;
}

export async function inspectTask(db,id,opts={}) {
  return inspectTarget(db,id,opts,false);
}

function inspectTarget(db,id,opts,document) {
  return online(()=>db.exclusive(async()=>{
    const {task,owner}=lookup(db,id,{document});
    const {type,courseId,chapterId,workId,cardId,pointId}=task;
    const result={id:task.id,taskId:task.id,...(task.id!==id&&{requestedId:id}),type,courseId,chapterId,workId,cardId,pointId,matched:false,reason:null,
      cards:[],points:[],items:[],frames:[],reader:null,screenshot:null};
    const signal=new AbortController().signal;
    const png=await withPage(db,signal,async page=>{
      const course=(await listCourses(page)).find(c=>key(c)===courseId);
      if (!course) fail('课程已变化','STRUCTURE');
      if (identity(await page.context().storageState())!==owner) fail('身份变化','AUTH');
      let target=page;
      if (workId) {
        const work=(await workList(page,course)).find(w=>w.id===workId && clean(w.title)===task.title);
        if (work?.restricted) fail('请本人核对受限作业','MANUAL');
        result.scope='work-list';
        result.matched=!!work;
        if (!work) result.reason='work-missing';
        else result.pending=work.pending;
      } else target=await inspectLesson(page,course,task,owner,signal,result);
      if (!target || !result.matched) return;
      const rows=await inspect(target,layout);
      result.frames=rows.map(({frame,data},i)=>({index:i+1,parent:rows.findIndex(r=>r.frame===frame.parentFrame())+1||null,
        counts:data.counts,width:data.width,height:data.height}));
      if (opts.screenshot!==true) return;
      const png=await screenshot(target,rows);
      await inspect(target);
      return png;
    },false,{probe:true});
    if (session(db).account!==owner) fail('身份变化','AUTH');
    if (png) {
      const dir=workspace(db,owner,{id:courseId},chapterId??workId);
      result.screenshot=join(dir.home,`inspection-${id}-${randomUUID()}.png`);
      writeFileSync(result.screenshot,png,{mode:0o600,flag:'wx'});
      result.screenshotMode='layout';
    }
    return {...result,changed:!result.matched};
  }));
}
