import {randomUUID} from 'node:crypto';
import {writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {identity,session,withPage} from './browser.js';
import {listCourses,chapters,chapterEntry,openChapter,inspect} from './catalog.js';
import {walkCards} from './card-selection.js';
import {scopedKey} from './card-context.js';
import {offline} from './diagnose.js';
import {checkQuizzes} from './quiz-read.js';
import {cachedSheet} from './quiz-store.js';
import {clean,exitCode} from './store.js';
import {captureRegion} from './visual-evidence.js';
import {workspace} from './workspace.js';

const now=()=>new Date().toISOString();
const fail=(message,code='ARGS')=>{throw Object.assign(new Error(message),{code});};
const guarded=text=>/考试|(?<!不)限时|倒计时|答题时长|监考|exam(?!ple)|timed|testpaper/i.test((text??'').replace(/[\s\u200b-\u200d]/g,''));
const selectors={header:'.newTestTitle',title:'.ceyan_name',score:'.dividerCon .achievement',status:'.testTit_status'};

function resolveTask(db,id) {
  return offline(db,index=>{
    if (!index) fail('未找到本地任务，请用课程 ID 和章节 ID 查询');
    const original=index.task(id);
    const task=original.replacementId?index.task(original.replacementId):original;
    if (!task.chapterId || task.workId) fail('请指定章内任务');
    if (['exam','verification','external'].includes(task.type) || task.cardStatus==='skipped:restricted' ||
        [task.title,task.cardLabel,task.chapter].some(guarded)) fail('该任务请本人核对','MANUAL');
    const sheetKey=task.type==='quiz'?cachedSheet(index.dir.home,task)?.data.sheetKey:null;
    return {...task,sheetKey};
  });
}

// 即使卷内解析失败，仍从独立的可见控件收集截图候选。绝不按题号猜测卷的对应关系。
function visibleRegions(selectors) {
  const regions=[];
  const visible=el=>globalThis.__xxtVisible(el) && !el.closest('.TiMu,.questionLi,nav,aside,.chapter_item,[aria-hidden=true],[inert]');
  for (const [kind,selector] of Object.entries(selectors)) {
    document.querySelectorAll(selector).forEach((el,index)=>{
      if (!visible(el) || kind==='status' && el.closest('.newTestTitle')) return;
      // 已截止的卷可能只在标题下方显示提示，空的通用栏没有状态证据。
      if (kind==='header' && el.innerText.trim()==='章节测验' && !el.querySelector('.testTit_status')) return;
      regions.push({kind,index});
    });
  }
  const empty=[...document.querySelectorAll('p,div,span,li,h3,h4,dd,strong')].find(el=>visible(el) && !el.childElementCount && el.innerText?.trim()==='暂无内容');
  return {regions,empty:!!empty};
}

function trusted(frame) {
  while (frame && /^about:(blank|srcdoc)$/.test(frame.url())) frame=frame.parentFrame();
  return !!frame && /^https:\/\/(?:[\w-]+\.)*chaoxing\.com\//i.test(frame.url());
}

function sheetFor(task,cardId,key) {
  if (!task || task.type!=='quiz' || !key || task.cardId && task.cardId!==cardId) return false;
  return task.sheetKey?task.sheetKey===key:task.quizId===scopedKey(key,{id:cardId});
}

async function collectCard(lesson,card,task,out,shot) {
  const cardId=card.id;
  const frames=await inspect(lesson);
  let state;
  try { state=await checkQuizzes(lesson,{includeHeaders:true}); }
  catch (e) {
    if (['AUTH','LOGIN','MANUAL'].includes(e.code)) throw e;
    out.gaps.push({reason:'parse-failed',cardId});
    state={result:[]};
  }
  if (state.blocked) fail('受限页面请本人核对','MANUAL');
  const entries=state.result.filter(r=>trusted(r.frame));
  const links=new Map();
  for (const {frame,group,rows,key} of entries) {
    const number=out.page.sheets.length+1;
    const unique=key && entries.filter(r=>r.key===key).length===1;
    const sheet={number,cardId,title:group.title?clean(group.title):null,sheetKey:unique?key:null,
      status:group.status??'unknown',statusText:group.statusText??null,deadline:group.deadline??null,expired:group.expired??null,
      attemptScore:group.attemptScore??null,finalScore:group.finalScore??null,questionCount:rows.length,observedAt:now()};
    out.page.sheets.push(sheet);
    if (!links.has(frame)) links.set(frame,new Map());
    const map=links.get(frame);
    for (const {kind,index} of group.regions??[]) {
      const k=`${kind}-${index}`;
      map.set(k,map.has(k)?null:number);
    }
    if (out.catalog.greenCheck && sheet.status==='pending') out.conflicts.push({reason:'green-with-pending',sheet:number});
    if (sheet.status==='conflict') out.conflicts.push({reason:'sheet-status-conflict',sheet:number});
    if (sheet.status==='unknown') out.gaps.push({reason:'unknown-status',sheet:number});
  }
  let empty=false;
  for (const {frame} of frames) {
    if (!trusted(frame)) continue;
    const regions=await frame.evaluate(visibleRegions,selectors);
    for (const {kind,index} of regions.regions) {
      const sheet=links.get(frame)?.get(`${kind}-${index}`)??null;
      const locator=frame.locator(selectors[kind]).nth(index);
      const saved=await shot(locator,{kind,cardId,sheet});
      if (!saved && kind==='header') {
        const badge=locator.locator('.testTit_status:visible');
        if (await badge.count()===1) await shot(badge,{kind:'status',cardId,sheet});
      }
    }
    if (regions.empty) {
      empty=true;
      await shot(frame.getByText('暂无内容',{exact:true}).filter({visible:true}),{kind:'empty',cardId});
    }
  }
  out.page.cards.push({cardId,index:card.index,label:clean(card.label),empty,sheetCount:entries.length});
  await inspect(lesson);
}

async function observe(page,owner,task,out,shot) {
  const {courseId,chapterId}=out;
  // 目录 iframe 需容纳完整的 1150px 章节行和左侧导航，否则右端的绿勾会被裁掉。
  await page.setViewportSize({width:1600,height:960});
  const check=async()=>{
    if (identity(await page.context().storageState())!==owner) fail('登录身份变化','AUTH');
  };
  const course=(await listCourses(page)).find(c=>`${c.cid}:${c.clz}`===courseId);
  if (!course) fail('未找到指定班级','STRUCTURE');
  const rows=(await chapters(page,course)).filter(r=>r.id===chapterId);
  if (rows.length!==1) fail('目录中未找到唯一章节','STRUCTURE');
  const [row]=rows;
  if (guarded(row.name)) fail('考试或限时任务请本人核对','MANUAL');
  await check();
  const {frame,item}=await chapterEntry(page,course,row);
  if (!trusted(frame) || await item.count()!==1 || !await item.isVisible()) fail('目录行不可见或不唯一','STRUCTURE');
  const data=await item.evaluate(el=>{
    const shown=n=>n.checkVisibility({opacityProperty:true,visibilityProperty:true}) && !n.closest('[hidden],[aria-hidden=true]');
    const greenCheck=[...el.querySelectorAll('.catalog_state[class*="icon_yiwanc"]')].some(shown);
    const markers=[...el.querySelectorAll('.catalog_points_yi')].filter(shown);
    const count=markers.length===1?markers[0].innerText.trim():'';
    return {greenCheck,points:/^\d+$/.test(count)?Number(count):null};
  });
  out.catalog={name:clean(row.name),...data,observedAt:now()};
  await shot(item,{kind:'catalog'});
  await check();
  const lesson=await openChapter(page,course,row);
  const tour=await walkCards(lesson,new AbortController().signal,async card=>{
    if (task?.cardId && card.id!==task.cardId) return;
    if (guarded(card.label)) fail('受限页面请本人核对','MANUAL');
    await check();
    await collectCard(lesson,card,task,out,shot);
    if (task?.cardId) return false;
  },{initialTimeout:12000});
  out.page.skipped=tour.skipped.map(({id,reason})=>({cardId:id,reason}));
  // 一个旧标识可能在不同标签中重复，须等本次遍历结束后才可确认归属。
  const matches=out.page.sheets.filter(s=>sheetFor(task,s.cardId,s.sheetKey));
  if (matches.length===1) out.page.targetSheet=matches[0].number;
  if (!out.page.cards.length) out.gaps.push({reason:'card-unavailable'});
  if (task?.type==='quiz' && !out.page.targetSheet) out.gaps.push({reason:'sheet-unlinked'});
  if (!out.page.sheets.length) out.gaps.push({reason:out.page.cards.some(c=>c.empty)?'empty-page':'no-sheet'});
  await check();
}

export async function chapterEvidence(db,target,chapterId) {
  const byTask=chapterId===undefined;
  if (byTask?!/^[a-f0-9]{32}$/.test(target):!/^\d+:\d+$/.test(target)||!/^\d+$/.test(chapterId))
    fail('请提供任务 ID 或课程ID:班级ID 与章节 ID');
  return db.exclusive(async()=>{
    const {account:owner,disabled}=session(db);
    if (disabled) fail('请先登录','LOGIN');
    const task=byTask?resolveTask(db,target):null;
    const courseId=task?.courseId??target;
    chapterId=task?.chapterId??chapterId;
    if (!/^\d+:\d+$/.test(courseId)||!/^\d+$/.test(chapterId)) fail('任务归属不完整');
    const out={courseId,chapterId,...(task&&{taskId:task.id}),catalog:null,
      page:{cards:[],sheets:[],targetSheet:null,skipped:[]},visual:{mode:'browser',screenshots:[]},conflicts:[],gaps:[]};
    const buffers=[];
    const shot=async(locator,ref)=>{
      if (buffers.length>=80) {
        if (!out.gaps.some(g=>g.reason==='image-limit')) out.gaps.push({reason:'image-limit'});
        return;
      }
      const png=await captureRegion(locator,{kind:ref.kind});
      if (png) buffers.push({png,ref:{...ref,capturedAt:now()}});
      else out.gaps.push({...ref,reason:'image-unavailable'});
      return !!png;
    };
    try {
      await withPage(db,new AbortController().signal,page=>observe(page,owner,task,out,shot),false,{probe:true});
    } catch(e) {
      if (['AUTH','LOGIN'].includes(e.code)) fail('请核对登录状态','AUTH');
      if (e.code==='MANUAL') fail('请本人核对受限页面或验证','MANUAL');
      const timed=exitCode(e)===6;
      const error=timed?'页面加载超时':'未能核实当前章节页面';
      if (!out.catalog) fail(error,timed?'ETIMEDOUT':'STRUCTURE');
      out.issues=[{code:timed?6:7,error}];
      out.gaps.push({reason:'page-unavailable'});
    }
    if (session(db).account!==owner) fail('登录身份变化','AUTH');
    const dir=workspace(db,owner,{id:courseId},chapterId);
    const batch=randomUUID();
    for (const {png,ref} of buffers) {
      const path=join(dir.home,`evidence-${batch}-${out.visual.screenshots.length+1}-${ref.kind}.png`);
      writeFileSync(path,png,{mode:0o600,flag:'wx'});
      out.visual.screenshots.push({...ref,path});
    }
    return out;
  });
}
