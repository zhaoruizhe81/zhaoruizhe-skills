import fs from 'node:fs';
import path from 'node:path';
import { workspace } from './workspace.js';
import { storage } from './store.js';
import { checkQuizzes, readQuizzes } from './quiz-read.js';
import { validatePicks,quizTiming } from './quiz.js';
import { identity } from './browser.js';
import { currentCard,scopedKey } from './card-context.js';

const fail = (message,code='MANUAL') => { throw Object.assign(new Error(message),{code}); };

// Reading the task queue must never create a workspace or use another card's cached sheet.
export function cachedSheet(home,row) {
  const quizId=row.quizId??'quiz';
  if (!/^\d+:\d+$/.test(row.courseId) || !/^\d+$/.test(row.chapterId) || !/^[a-z0-9_-]{1,128}$/.test(quizId)) return null;
  const dir=path.join(home,row.courseId.replace(':','-'),row.chapterId);
  const folder=quizId==='quiz'?dir:path.join(dir,`quiz-${quizId}`);
  const read=file=>{
    const stat=fs.lstatSync(file);
    if (!stat.isFile() || stat.size>16*1024*1024) throw new Error('缓存异常');
    return JSON.parse(fs.readFileSync(file,'utf8'));
  };
  try {
    const manifest=path.join(dir,'quiz-index.json');
    if (fs.existsSync(manifest) && !read(manifest).ids.includes(quizId)) return null;
    const data=read(path.join(folder,'quiz.json'));
    if (data.courseId!==row.courseId || data.chapterId!==row.chapterId || (data.quizId??'quiz')!==quizId ||
        !data.fingerprint || !Array.isArray(data.questions) || (row.fingerprint && row.fingerprint!==data.fingerprint)) return null;
    return {folder,data,timing:quizTiming(data)};
  } catch {return null;}
}

export function quizStore(db,owner,courseId,chapterId,quizId='quiz') {
  if (typeof quizId!=='string' || !/^[a-z0-9_-]{1,128}$/.test(quizId)) fail('测验标识无效','ARGS');
  const chapter=workspace(db,owner,{id:courseId},chapterId);
  let store=chapter;
  if (quizId!=='quiz') {
    const dir=path.join(chapter.home,`quiz-${quizId}`);
    try { fs.mkdirSync(dir,{mode:0o700}); }
    catch(e) { if (e.code!=='EEXIST') throw e; }
    if (!fs.lstatSync(dir).isDirectory()) fail('测验目录异常或为符号链接','STRUCTURE');
    store=storage(dir);
  }
  // 从单份变为多份或反向变化时保留原文件，隐藏已不属于本次采集的缓存。
  return {...store,quizId,read(key,fallback) {
    if (['quiz','answers'].includes(key) && chapter.read('quiz-index')?.ids.includes(quizId)===false) return fallback;
    return store.read(key,fallback);
  }};
}

export function validQuizImage(folder,image) {
  if (typeof folder!=='string' || !folder || typeof image!=='string' || !path.isAbsolute(image) ||
      image.split(path.sep).includes('..')) return false;
  const relative=path.relative(folder,image);
  const parts=relative.split(path.sep);
  if (!relative || path.isAbsolute(relative) || parts[0]==='..') return false;
  try {
    // 逐级 lstat，防止截图子目录本身是指向别处的链接。
    let dir=path.resolve(folder);
    if (!fs.lstatSync(dir).isDirectory()) return false;
    for (const part of parts.slice(0,-1)) {
      dir=path.join(dir,part);
      if (!fs.lstatSync(dir).isDirectory()) return false;
    }
    const file=fs.lstatSync(image);
    return file.isFile() && file.size>0;
  } catch { return false; }
}

export function draftQuiz(store,answers) {
  const data=store.read('quiz');
  const quizId=data?.quizId ?? 'quiz';
  if (!data || data.submitted || data.complete===false || quizId!==(store.quizId ?? 'quiz') ||
    !Array.isArray(data.questions) || !data.questions.length || data.issues?.length ||
    (answers?.quizId!==undefined && quizId!==answers.quizId) || !Array.isArray(answers?.answers) || data.courseId!==answers.courseId || data.chapterId!==answers.chapterId ||
    data.fingerprint!==answers.fingerprint || data.questions.length!==answers.answers.length ||
    data.questions.some((q,i)=>{
      if (!q || (q.visual && !validQuizImage(store.home,q.image))) return true;
      return !validatePicks(q,answers.answers[i]);
    })) throw Object.assign(new Error('请核对缓存题目、指纹和每题答案'),{code:'ARGS'});
  const {courseId,chapterId,fingerprint}=data;
  const ref={courseId,chapterId,...(quizId!=='quiz' || answers.quizId ? {quizId} : {})};
  store.write('answers',{...ref,fingerprint,answers:answers.answers});
  return {...ref,count:data.questions.length,draft:path.join(store.home,'answers.json'),submitted:false};
}

export async function waitQuiz(page) {
  const end=Date.now()+7000;
  let last, since;
  do {
    const state=await checkQuizzes(page);
    if (state.result.length || state.blocked) {
      const signature=JSON.stringify(state.result.map(({key,rows})=>[key,rows.map(({question:q})=>[q.type,q.text,q.options.length])]));
      if (last!==signature) { last=signature; since=Date.now(); }
      const pending=state.result.some(({group,rows})=>group.expected>rows.length || rows.some(r=>r.info.pending));
      if (Date.now()-since>=(pending ? 1500 : 300) || Date.now()>=end) return state;
    } else last=undefined;
    await page.waitForTimeout(160);
  } while (Date.now()<end);
  fail('未加载可见章节测验');
}

async function capture(store,{quiz,rows,frame,data},dirs) {
  if (!quiz.questions.some(q=>q.visual)) return;
  const cached=store.read('quiz');
  const reuse=cached?.complete!==false && cached?.fingerprint===quiz.fingerprint;
  const roots=frame.locator(data.selector);
  let dir;
  for (const [i,q] of quiz.questions.entries()) {
    if (!q.visual) continue;
    const image=reuse && cached.questions?.[i]?.image;
    if (!rows[i].info.graphics.length && validQuizImage(store.home,image)) { q.image=image; continue; }
    if (!dir) {
      dir=fs.mkdtempSync(path.join(store.home,'quiz-'));
      dirs.push(dir);
    }
    const png=await roots.nth(rows[i].info.capture).screenshot({timeout:4000}).catch(()=>null);
    if (!png) {
      quiz.issues.push(`第 ${q.number} 题截图失败`);
      quiz.complete=false;
      continue;
    }
    q.image=path.join(dir,`${q.number}.png`);
    fs.writeFileSync(q.image,png,{mode:0o600,flag:'wx'});
  }
}

export async function collectQuizzes(db,owner,page,courseId,chapterId) {
  async function checkOwner() {
    if (identity(await page.context().storageState())!==owner) fail('登录身份发生变化','AUTH');
  }
  const state=await waitQuiz(page);
  await checkOwner();
  const items=await readQuizzes(page,state);
  const cardId=currentCard()?.id??'default';
  for (const {quiz} of items) quiz.quizId=scopedKey(quiz.quizId??'quiz');
  const stores=items.map(({quiz})=>quizStore(db,owner,courseId,chapterId,quiz.quizId));
  const dirs=[];
  try {
    for (const [i,item] of items.entries()) await capture(stores[i],item,dirs);
    if (dirs.length || items.some(item=>item.quiz.questions.some(q=>q.type==='word-fill'))) {
      const current=await readQuizzes(page,await checkQuizzes(page));
      if (current.length!==items.length || current.some(({frame,quiz},i)=>frame!==items[i].frame ||
          quiz.fingerprint!==items[i].quiz.fingerprint || quiz.submitted!==items[i].quiz.submitted)) {
        fail('采集期间测验发生变化，请重新读取','STRUCTURE');
      }
    }
    await checkOwner();
  } catch(e) {
    for (const dir of dirs) fs.rmSync(dir,{recursive:true,force:true});
    throw e;
  }
  const collectedAt=new Date().toISOString();
  const results=items.map(({quiz})=>({courseId,chapterId,...quiz,collectedAt}));
  for (const [i,data] of results.entries()) stores[i].write('quiz',data);
  const chapter=quizStore(db,owner,courseId,chapterId);
  const previous=chapter.read('quiz-index');
  const cards={...previous?.cards,[cardId]:results.map(q=>q.quizId)};
  chapter.write('quiz-index',{cards,ids:Object.values(cards).flat()});
  return results;
}

export async function collectQuiz(db,owner,page,courseId,chapterId) {
  const results=await collectQuizzes(db,owner,page,courseId,chapterId);
  if (results.length!==1) fail(results.length ? '未找到唯一可见的章节测验' : '考试或限时任务请手动处理');
  return results[0];
}
