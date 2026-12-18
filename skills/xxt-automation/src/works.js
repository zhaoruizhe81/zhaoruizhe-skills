import { setTimeout as sleep } from 'node:timers/promises';
import { chapters, inspect } from './catalog.js';
import { identity } from './browser.js';
import { visibleQuestions } from './detection.js';
import { uploadWork, editorNames } from './work-files.js';
import { requirements } from './planner.js';
import { exitCode, message } from './store.js';

function fail(text, code = 'STRUCTURE') {
  throw Object.assign(new Error(text), {code});
}

const lab = /实验|实训|上机|实践报告|实操/;
const sanitize = s => s.replace(/https?:\/\/\S+/gi, '[网址]').trim();

function verifyUrl(raw, course, id) {
  const url = URL.parse(raw);
  const param = name => url?.searchParams.getAll(name);
  if (!url || url.protocol !== 'https:' || !/^mooc\d*\.chaoxing\.com$/.test(url.hostname) ||
      !/^\/(?:mooc-ans\/)?mooc2\/work\/(task|preview|view|dowork)$/.test(url.pathname) ||
      String(param('courseId')) !== course.cid || String(param('classId')) !== course.clz ||
      !/^\d+$/.test(String(param('workId'))) || (id && String(param('workId')) !== id))
    fail('作业地址、课程或班级不匹配');
  return url.searchParams.get('workId');
}

function readRows() {
  if (!location.pathname.endsWith('/work/list') || document.readyState==='loading' || !document.body) return null;
  const text = document.body?.innerText || '';
  const rows = [...document.querySelectorAll('li[data]')].filter(globalThis.__xxtVisible).map(el => ({
    url:el.getAttribute('data'), title:el.querySelector('.right-content .overHidden2')?.innerText.trim(),
    status:[...el.querySelectorAll('.status')].find(globalThis.__xxtVisible)?.innerText.trim(),
    time:el.innerText.split('\n').find(s=>/剩余|截止|已结束/.test(s))?.trim() ?? null,
  }));
  return {rows, empty:/暂无作业/.test(text), total:text.match(/(?:^|\n)\s*\d+\s*\/\s*(\d+)\s*(?:\n|$)/)?.[1]};
}

async function assignments(page, course) {
  await page.goto(course.url, {waitUntil:'domcontentloaded'});
  await inspect(page);
  const tab = page.locator('.nav_content').filter({hasText:/^\s*作业\s*$/,visible:true});
  try { await tab.click({timeout:6500}); }
  catch { await inspect(page); fail('未找到课程作业入口'); }
  const items = new Map();
  const end = Date.now()+15000;
  while (Date.now()<end) {
    const result = (await inspect(page,readRows)).find(r=>r.data);
    if (!result) { await sleep(200); continue; }
    const {frame,data:{rows,empty,total}} = result;
    if (!rows.length && empty && !Number(total)) return [];
    const before = items.size;
    for (const row of rows) {
      const id = verifyUrl(row.url,course);
      if (!row.title || !row.status) fail('作业标题或状态缺失');
      items.set(id,{id,title:sanitize(row.title),status:row.status,time:row.time && sanitize(row.time),
        pending:/^(未交|未提交|待重做|待完成|未完成|待提交)$/.test(row.status),
        lab:lab.test(row.title),url:row.url,...(row.time?.includes('剩余') && {observedAt:new Date().toISOString()})});
    }
    if (items.size && items.size>=Number(total)) break;
    const next = frame.locator('a[rel=next],.next,a:text-is("下一页"),button:text-is("下一页")').filter({visible:true}).first();
    if (items.size>before && await next.count() && !await next.evaluate(e=>e.closest('.disabled,[disabled],[aria-disabled=true]')!==null)) {
      await next.click();
    } else if (items.size && total===undefined && !await next.count()) break;
    else await frame.evaluate(()=>window.scrollTo(0,document.body.scrollHeight));
    await sleep(250);
  }
  if (!items.size) fail('未读到作业列表');
  if (Date.now()>=end) fail('作业列表加载不完整');
  return [...items.values()];
}

export async function workList(page,course) {
  return (await assignments(page,course)).map(({url,...entry})=>entry);
}

export async function listWorks(page, course, pending=false, details=false, pace=async()=>{}) {
  const result = {works:null,labs:null};
  try {
    await pace();
    const rows=(await assignments(page,course)).filter(w=>!pending || w.pending);
    result.works=[];
    for (const row of rows) {
      const {url,...entry}=row;
      if (details && row.pending) {
        try {
          await pace();
          const detail=await openDetail(page,course,row);
          Object.assign(entry,{period:detail.period,mode:detail.mode,editable:detail.editable,requirements:detail.requirements});
        } catch(e) {
          if (['AUTH','MANUAL'].includes(e.code)) throw e;
          entry.detailError=message(e);
        }
      }
      result.works.push(entry);
    }
  } catch (e) {
    if (['AUTH','MANUAL'].includes(e.code)) throw e;
    Object.assign(result,{error:message(e),errorCode:exitCode(e)});
  }
  try {
    await pace();
    result.labs = (await chapters(page,course)).filter(c=>lab.test(c.name) && (!pending || !c.done))
      .map(c=>({...c,name:sanitize(c.name)}));
  } catch (e) {
    if (['AUTH','MANUAL'].includes(e.code)) throw e;
    result.warning='章节实验未能读取';
  }
  return result;
}

async function openDetail(page,course,work) {
  const id=work.id;
  const {url,...info} = work;
  if (/未开始|限时作答/.test(work.status)) fail('作业尚未开放或需本人开始计时','MANUAL');
  await page.goto(url,{waitUntil:'domcontentloaded'});
  await inspect(page);
  verifyUrl(page.url(),course,id);
  const mode = new URL(page.url()).pathname.split('/').at(-1);
  if (!['preview','view','dowork'].includes(mode)) fail('请本人确认作业入口或计时提示','MANUAL');
  try { await page.locator('.questionLi .mark_name:visible').first().waitFor({timeout:8000}); }
  catch(e) { await inspect(page); throw e; }
  await inspect(page);
  const title = await page.locator('.mark_title').innerText();
  if (sanitize(title)!==work.title) fail('作业标题发生变化');
  const header = await page.locator('.detailsHead').innerText();
  const items=await visibleQuestions(page);
  if (!items.length) fail('未找到可见题目');
  const questions = await Promise.all(items.map((item,i)=>item.evaluate((el,i)=>({
    number:i+1,text:el.querySelector('.mark_name')?.innerText.trim() || '',
    options:[...el.querySelectorAll('.answerBg .answer_p,.mark_letter li,.stem_answer .answer_p')].map(e=>e.innerText.trim()),
    images:el.querySelectorAll('.mark_name img').length, attachments:[],
  }),i)));
  const count = Number(header.match(/题量\s*[:：]\s*(\d+)/)?.[1]);
  if (count && count!==questions.length) fail('题目未加载完整');
  const editable = mode==='dowork' && work.pending && await page.locator('.completeBtn').evaluateAll(els=>els.filter(globalThis.__xxtVisible).length===1);
  if (editable) await page.locator('.questionLi .edui-for-attachment_new').first().waitFor({timeout:4000}).catch(()=>{});
  const editors = await Promise.all(items.map(item=>item.locator('.edui-for-attachment_new').evaluateAll(nodes=>nodes.some(globalThis.__xxtVisible))));
  for (const [i,q] of questions.entries()) {
    q.text=sanitize(q.text); q.options=q.options.map(sanitize); q.canAttach=editable && editors[i];
    const frames = items[i].locator('.mark_name iframe.attach-iframe');
    for (const frame of await frames.all()) {
      const name = await frame.contentFrame().locator('.attach').innerText({timeout:3000}).catch(()=>null);
      q.attachments.push(name ? sanitize(name.split('\n')[0]) : null);
    }
  }
  return {...info,mode,editable,period:header.match(/作答时间\s*[:：]\s*([^\n]+)/)?.[1] ?? null,questions,requirements:requirements(questions)};
}

export async function workDetail(page,course,id,options={},account) {
  const work = (await assignments(page,course)).find(w=>w.id===id);
  if (!work) fail('当前课程中未找到该作业 ID','ARGS');
  const detail=await openDetail(page,course,work);
  if (!options.file && !options.existing) return detail;
  const {questions}=detail;
  const question = Number(options.question ?? (questions.length===1?1:0));
  if (!Number.isSafeInteger(question) || !questions[question-1]) fail('请用 --question 指定题号','ARGS');
  if (!questions[question-1].canAttach) fail('该作业或题目未开放附件编辑','MANUAL');
  verifyUrl(page.url(),course,id);
  if (!account || identity(await page.context().storageState())!==account) fail('账号发生变化','AUTH');
  const result=await uploadWork(page,{files:options.file,existing:options.existing,submit:options.submit,question});
  return confirmWork(page,course,work,question,result,account);
}

// 只在新页面回读，不重放上传或提交动作。
export async function confirmWork(page,course,work,question,result,account) {
  let check;
  try {
    check=await page.context().newPage();
    const fresh=(await assignments(check,course)).find(w=>w.id===work.id && w.title===work.title);
    if (!fresh || identity(await check.context().storageState())!==account) fail('作业或登录身份变化');
    const {url,...info}=fresh;
    if (result.submitted) {
      if (!/^(已交|已提交|已完成|待批阅|已批阅|待批改|已批改)$/.test(fresh.status)) fail('平台状态未更新');
    } else {
      const detail=await openDetail(check,course,fresh);
      if (!detail.questions[question-1]?.canAttach) fail('暂存题目不可读');
      const editor=(await visibleQuestions(check))[question-1].locator('iframe[id^="ueditor_"]').contentFrame();
      await editor.locator('iframe.attach-iframe').first().waitFor({state:'attached',timeout:6000});
      const names=await editorNames(editor);
      if (!result.files.every(name=>names.filter(n=>n===name).length===1)) fail('暂存附件不一致');
    }
    return {...info,question,...result,verified:true};
  } catch {
    fail(`已收到${result.submitted?'提交':'暂存'}回执，但重新查询未确认，请人工核对，勿重复操作`,'MANUAL');
  } finally { await check?.close().catch(()=>{}); }
}
