import { setTimeout as sleep } from 'node:timers/promises';
import { chapters, inspect } from './catalog.js';
import { identity } from './browser.js';
import { visibleQuestions } from './detection.js';
import * as workFiles from './work-files.js';
import { readQuestion } from './work-questions.js';
import { requirements } from './planner.js';
import { exitCode, message } from './store.js';

function fail(text, code = 'STRUCTURE') {
  throw Object.assign(new Error(text), {code});
}

const lab = /实验|实训|上机|实践报告|实操/;
const sanitize = s => s.replace(/https?:\/\/\S+/gi, '[网址]').trim();

function workUrl(raw) {
  const url = URL.parse(raw);
  if (!url || url.protocol !== 'https:' || !/^mooc\d*\.chaoxing\.com$/.test(url.hostname) ||
      url.username || url.password || url.port) fail('作业地址、课程或班级不匹配');
  return url;
}

function verifyUrl(raw, course, id) {
  const url = workUrl(raw);
  const param = name => url.searchParams.getAll(name);
  if (!/^\/(?:mooc-ans\/)?mooc2\/work\/(task|preview|view|dowork)$/.test(url.pathname) ||
      String(param('courseId')) !== course.cid || String(param('classId')) !== course.clz ||
      !/^\d+$/.test(String(param('workId'))) || (id && String(param('workId')) !== id))
    fail('作业地址、课程或班级不匹配');
  return url.searchParams.get('workId');
}

function readRows() {
  if (!location.pathname.endsWith('/work/list') || document.readyState==='loading' || !document.body) return null;
  const text = document.body?.innerText || '';
  const rows = [...document.querySelectorAll('li[data]')].filter(globalThis.__xxtVisible).map(el => ({
    url:URL.parse(el.getAttribute('data'),location.href)?.href, title:el.querySelector('.right-content .overHidden2')?.innerText.trim(),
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
  const reviews = new Set();
  const visited = new Set();
  let complete = false;
  const end = Date.now()+15000;
  while (Date.now()<end) {
    const result = (await inspect(page,readRows)).find(r=>r.data);
    if (!result) { await sleep(200); continue; }
    const {frame,data:{rows,empty,total}} = result;
    if (!rows.length && empty && !Number(total) && !visited.size) return [];
    // 互评和原作业可同名、同 ID。只计入列表加载数量，永远不导航到互评入口。
    const duplicates = new Map();
    for (const row of rows) {
      const url=URL.parse(row.url);
      if (url && /^\/(?:mooc-ans\/)?mooc2\/work\/eval-list\/?$/.test(url.pathname)) {
        // 个人空间也会直接承载列表，只在此处接受其相对互评链接。
        if (url.origin!=='https://i.mooc.chaoxing.com' || url.username || url.password) workUrl(row.url);
        const count=(duplicates.get(row.url)??0)+1;
        duplicates.set(row.url,count);
        reviews.add(`${row.url}\n${count}`);
        continue;
      }
      const id = verifyUrl(row.url,course);
      if (!row.title || !row.status) fail('作业标题或状态缺失');
      items.set(id,{id,title:sanitize(row.title),status:row.status,time:row.time && sanitize(row.time),
        pending:/^(未交|未提交|待重做|待完成|未完成|待提交)$/.test(row.status),
        lab:lab.test(row.title),url:row.url,...(row.time?.includes('剩余') && {observedAt:new Date().toISOString()})});
    }
    const next = frame.locator('a[rel=next],.next,a:text-is("下一页"),button:text-is("下一页")').filter({visible:true}).first();
    const more = await next.count() && !await next.evaluate(e=>e.closest('.disabled,[disabled],[aria-disabled=true]')!==null);
    const signature=JSON.stringify(rows.map(row=>row.url));
    if (rows.length && more && !visited.has(signature)) {
      visited.add(signature);
      await next.click();
    } else if (!more && rows.length && (total===undefined || items.size+reviews.size>=Number(total))) {
      complete=true;
      break;
    }
    else await frame.evaluate(()=>window.scrollTo(0,document.body.scrollHeight));
    await sleep(250);
  }
  if (!items.size && !reviews.size) fail('未读到作业列表');
  if (!complete) fail('作业列表加载不完整');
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

async function questionRows(page,header) {
  const count = Number(header.match(/题量\s*[:：]\s*(\d+)/)?.[1]);
  const until=Date.now()+3500;
  while (true) {
    const items=await visibleQuestions(page);
    const questions=await Promise.all(items.map((item,i)=>item.evaluate(readQuestion,i)));
    const missing=questions.find(q=>q.missing);
    if (questions.length && (!count || count===questions.length) && !missing) {
      for (const q of questions) {
        q.text=sanitize(q.text);
        q.options=q.options.map(sanitize);
        if (q.type==='word-fill') {
          delete q.missing;
          q.stem=sanitize(q.stem);
          q.text=[q.text,q.stem].join('\n');
          for (const word of q.wordBank) word.text=sanitize(word.text);
        }
      }
      return {items,questions};
    }
    if (Date.now()>=until) {
      await inspect(page);
      if (missing) fail(`第 ${missing.number} 题选词填空的题干、候选词或空位未加载完整`);
      fail('题目未加载完整');
    }
    await sleep(150);
  }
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
  const {items,questions}=await questionRows(page,header);
  const editable = mode==='dowork' && work.pending && await page.locator('.completeBtn').evaluateAll(els=>els.filter(globalThis.__xxtVisible).length===1);
  if (editable && questions.some(q=>q.answered===null)) await page.locator('.questionLi .edui-for-attachment_new').first().waitFor({timeout:4000}).catch(()=>{});
  const editors = await Promise.all(items.map(item=>item.locator('.edui-for-attachment_new').evaluateAll(nodes=>nodes.some(globalThis.__xxtVisible))));
  for (const [i,q] of questions.entries()) {
    q.canAttach=editable && editors[i];
    const frames = items[i].locator('.mark_name iframe.attach-iframe,.fillBlanksChoose iframe.attach-iframe');
    for (const frame of await frames.all()) {
      const name = await frame.contentFrame().locator('.attach').innerText({timeout:3000}).catch(()=>null);
      q.attachments.push(name ? sanitize(name.split('\n')[0]) : null);
    }
  }
  const blanks=questions.flatMap(q=>q.blanks??[]);
  return {...info,mode,editable,period:header.match(/作答时间\s*[:：]\s*([^\n]+)/)?.[1] ?? null,questions,
    ...(blanks.length && {blankCount:blanks.length,filledCount:blanks.filter(b=>b.selected!==null).length}),
    requirements:requirements(questions)};
}

export async function workDetail(page,course,id,options={},account) {
  const work = (await assignments(page,course)).find(w=>w.id===id);
  if (!work) fail('当前课程中未找到该作业 ID','ARGS');
  const detail=await openDetail(page,course,work);
  const answersOnly=!options.file && !options.existing;
  if (answersOnly && options.submit!==true) return detail;
  const {questions}=detail;
  if (answersOnly) {
    if (options.question!==undefined || options.download) fail('单独提交整份作业时请去掉题号和下载选项','ARGS');
    if (!detail.editable) fail('作业未开放提交或已提交，请核对平台状态','MANUAL');
    await inspect(page);
    const header=await page.locator('.detailsHead').innerText();
    const current=await questionRows(page,header);
    if (current.questions.length!==questions.length || sanitize(await page.locator('.mark_title').innerText())!==work.title ||
        /限时作答|倒计时|正在考试/.test(header)) fail('作业已变化或存在计时提示，请本人核对','MANUAL');
    for (const [i,q] of current.questions.entries()) {
      const old=questions[i];
      if (q.answered!==true || old.answered!==true) fail(`第 ${i+1} 题未答完整或未能核实暂存答案，请本人核对`,'MANUAL');
      if (q.type!==old.type || q.text!==old.text || JSON.stringify(q.options)!==JSON.stringify(old.options) ||
          JSON.stringify(q.blanks)!==JSON.stringify(old.blanks)) fail('提交前题目或答案发生变化，请重新核对','MANUAL');
    }
    verifyUrl(page.url(),course,id);
    if (!new URL(page.url()).pathname.endsWith('/dowork')) fail('作业已离开作答页','MANUAL');
    if (!account || identity(await page.context().storageState())!==account) fail('账号发生变化','AUTH');
    const result=await workFiles.submitSavedWork(page);
    return confirmWork(page,course,work,null,result,account);
  }
  const question = Number(options.question ?? (questions.length===1?1:0));
  if (!Number.isSafeInteger(question) || !questions[question-1]) fail('请用 --question 指定题号','ARGS');
  if (!questions[question-1].canAttach) fail('该作业或题目未开放附件编辑','MANUAL');
  verifyUrl(page.url(),course,id);
  if (!account || identity(await page.context().storageState())!==account) fail('账号发生变化','AUTH');
  const result=await workFiles.uploadWork(page,{files:options.file,existing:options.existing,submit:options.submit,question});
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
      const names=await workFiles.editorNames(editor);
      if (!result.files.every(name=>names.filter(n=>n===name).length===1)) fail('暂存附件不一致');
    }
    return {...info,...(question!=null && {question}),...result,verified:true};
  } catch {
    fail(`已尝试${result.submitted?'提交':'暂存'}，但重新查询未确认，请人工核对，勿重复操作`,'MANUAL');
  } finally { await check?.close().catch(()=>{}); }
}
