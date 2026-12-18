import fs from 'node:fs';
import path from 'node:path';
import { workspace } from './workspace.js';
import { quiz } from './quiz.js';
import { inspect } from './catalog.js';
import { identity } from './browser.js';

export function quizStore(db,owner,courseId,chapterId) {
  return workspace(db,owner,{id:courseId},chapterId);
}

export function draftQuiz(store,answers) {
  const data=store.read('quiz');
  if (!data || data.submitted || !Array.isArray(answers?.answers) || data.courseId!==answers.courseId || data.chapterId!==answers.chapterId ||
    data.fingerprint!==answers.fingerprint || data.questions.length!==answers.answers.length ||
    data.questions.some((q,i)=>{
      const picks=answers.answers[i];
      return !Array.isArray(picks) || !picks.length || (q.type!=='multiple' && picks.length!==1) ||
        q.options.filter(o=>picks.includes(o.key)).length!==picks.length;
    })) throw Object.assign(new Error('请核对缓存题目、指纹和每题选项'),{code:'ARGS'});
  const {courseId,chapterId,fingerprint}=data;
  store.write('answers',{courseId,chapterId,fingerprint,answers:answers.answers});
  return {courseId,chapterId,count:data.questions.length,draft:path.join(store.home,'answers.json'),submitted:false};
}

export async function waitQuiz(page) {
  const end=Date.now()+7000;
  do {
    const frames=await inspect(page,()=>document.readyState!=='loading' &&
      [...document.querySelectorAll('.TiMu,.questionLi')].some(globalThis.__xxtVisible));
    if (frames.some(f=>f.data)) return;
    await page.waitForTimeout(300);
  } while (Date.now()<end);
  throw Object.assign(new Error('未加载可见章节测验'),{code:'MANUAL'});
}

export async function collectQuiz(db,owner,page,courseId,chapterId) {
  const store=quizStore(db,owner,courseId,chapterId);
  await waitQuiz(page);
  const result=await quiz(page);
  if (identity(await page.context().storageState())!==owner) throw Object.assign(new Error('登录身份发生变化'),{code:'AUTH'});
  const cached=store.read('quiz');
  const reuse=cached?.fingerprint===result.fingerprint && result.questions.every((q,i)=>!q.visual ||
    (cached.questions[i]?.image && fs.existsSync(cached.questions[i].image)));
  if (reuse) for (const q of result.questions) if (q.visual) q.image=cached.questions[q.number-1].image;
  if (!reuse && result.questions.some(q=>q.visual)) {
    const frames=await inspect(page,()=>[...document.querySelectorAll('.TiMu,.questionLi')].filter(globalThis.__xxtVisible).length);
    const frame=frames.find(f=>f.data===result.questions.length)?.frame;
    if (!frame) throw Object.assign(new Error('测验截图定位失败'),{code:'STRUCTURE'});
    await frame.evaluate(()=>document.fonts.ready.then(()=>true));
    const roots=frame.locator('.TiMu:visible,.questionLi:visible');
    if (await roots.count()!==result.questions.length) throw Object.assign(new Error('测验截图数量不一致'),{code:'STRUCTURE'});
    const dir=fs.mkdtempSync(path.join(store.home,'quiz-'));
    try {
      for (const q of result.questions) {
        if (!q.visual) continue;
        const png=await roots.nth(q.number-1).screenshot({timeout:4000});
        q.image=path.join(dir,`${q.number}.png`);
        fs.writeFileSync(q.image,png,{mode:0o600,flag:'wx'});
      }
      if ((await quiz(page)).fingerprint!==result.fingerprint) throw new Error('截图期间题目发生变化');
    } catch(e) { fs.rmSync(dir,{recursive:true,force:true}); throw e; }
  }
  const data={courseId,chapterId,...result,collectedAt:new Date().toISOString()};
  store.write('quiz',data);
  return data;
}
