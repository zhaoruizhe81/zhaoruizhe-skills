import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { chromium } from 'playwright';
import { storage } from '../src/store.js';
import { identity } from '../src/browser.js';
import { quiz } from '../src/quiz.js';
import { inCard } from '../src/card-context.js';
import { collectQuiz, draftQuiz, quizStore, validQuizImage } from '../src/quiz-store.js';

test('草稿拒绝空卷、带问题的缓存、缺图、空图、越界路径和各级符号链接',t=>{
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-quiz-image-'));
  t.after(()=>fs.rmSync(home,{recursive:true,force:true}));
  const courseId='1:2',chapterId='3',fingerprint='current';
  const store=quizStore(storage(home),'a'.repeat(64),courseId,chapterId);
  const dir=path.join(store.home,'shots');
  fs.mkdirSync(dir);
  const image=path.join(dir,'1.png'),empty=path.join(dir,'empty.png');
  const link=path.join(dir,'link.png'),alias=path.join(store.home,'alias');
  const outside=path.join(store.home+'-other','1.png');
  fs.mkdirSync(path.dirname(outside));
  fs.writeFileSync(image,'png');
  fs.writeFileSync(empty,'');
  fs.writeFileSync(outside,'png');
  fs.symlinkSync(image,link);
  fs.symlinkSync(dir,alias,'dir');
  const q={visual:true,image,type:'single',options:[{key:'A'},{key:'B'}]};
  const data={courseId,chapterId,fingerprint,complete:true,issues:[],questions:[q]};
  const draft={courseId,chapterId,fingerprint,answers:[['A']]};
  function reject(patch,answers=draft.answers) {
    store.write('quiz',{...data,...patch});
    assert.throws(()=>draftQuiz(store,{...draft,answers}),{code:'ARGS'});
    assert.equal(store.read('answers'),undefined);
  }
  reject({questions:[]},[]);
  reject({questions:undefined});
  reject({issues:['题量不一致']});
  for (const invalid of [undefined,null,{},path.join(dir,'missing.png'),empty,dir,link,path.join(alias,'1.png'),
    outside,`${dir}/../shots/1.png`]) {
    assert.equal(validQuizImage(store.home,invalid),false);
    reject({questions:[{...q,image:invalid}]});
  }
  assert.equal(validQuizImage(alias,path.join(alias,'1.png')),false);
  assert.equal(validQuizImage(store.home,image),true);
  store.write('quiz',data);
  draftQuiz(store,draft);
  assert.deepEqual(store.read('answers'),draft);
});

test('延迟出现的特殊字体题目保存截图，草稿核对身份、题序和题型',async t=>{
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-quiz-'));
  t.after(()=>fs.rmSync(home,{recursive:true,force:true}));
  const db=storage(home),courseId='1:2',chapterId='3';
  const browser=await chromium.launch({channel:'chromium'});
  t.after(()=>browser.close());
  const page=await browser.newPage({offline:true});
  await page.context().addCookies([{name:'_uid',value:'123',domain:'.chaoxing.com',path:'/'}]);
  const owner=identity(await page.context().storageState());
  await page.setContent(`<script>setTimeout(()=>document.body.innerHTML='<div class="TiMu font-cxsecret"><h3>单选题 1+1</h3><label><input type="radio" name="q" value="A">A. 1</label><label><input type="radio" name="q" value="B">B. 2</label></div>',400)</script>`);
  await assert.rejects(collectQuiz(db,'b'.repeat(64),page,courseId,chapterId),{code:'AUTH'});
  assert.equal(quizStore(db,'b'.repeat(64),courseId,chapterId).read('quiz'),undefined);
  const data=await collectQuiz(db,owner,page,courseId,chapterId);
  assert.equal(data.fingerprint,(await quiz(page)).fingerprint);
  assert.ok(fs.statSync(data.questions[0].image).size>100);
  const again=await collectQuiz(db,owner,page,courseId,chapterId);
  assert.equal(again.questions[0].image,data.questions[0].image);
  const store=quizStore(db,owner,courseId,chapterId);
  const draft={courseId,chapterId,fingerprint:data.fingerprint,answers:[['B']]};
  fs.truncateSync(again.questions[0].image);
  assert.throws(()=>draftQuiz(store,draft),{code:'ARGS'});
  const refreshed=await collectQuiz(db,owner,page,courseId,chapterId);
  assert.notEqual(refreshed.questions[0].image,again.questions[0].image);
  assert.ok(validQuizImage(store.home,refreshed.questions[0].image));
  for(const invalid of [{courseId:'2:1'},{chapterId:'4'},{fingerprint:'old'},{answers:[]},{answers:[['A','B']]}]) {
    assert.throws(()=>draftQuiz(store,{...draft,...invalid}),{code:'ARGS'});
  }
  assert.equal(store.read('answers'),undefined);
  assert.equal(draftQuiz(store,draft).submitted,false);
  assert.deepEqual(store.read('answers'),draft);
  assert.equal(quizStore(db,'b'.repeat(64),courseId,chapterId).read('answers'),undefined);
  assert.equal(await page.locator('input:checked').count(),0);
  const first=await inCard({id:'one'},()=>collectQuiz(db,owner,page,courseId,chapterId));
  const second=await inCard({id:'two'},()=>collectQuiz(db,owner,page,courseId,chapterId));
  assert.notEqual(first.quizId,second.quizId);
  for (const record of [first,second]) {
    const cached=quizStore(db,owner,courseId,chapterId,record.quizId).read('quiz');
    assert.deepEqual(cached,record);
    assert.ok(fs.existsSync(cached.questions[0].image));
  }
});
