import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { chromium } from 'playwright';
import { storage } from '../src/store.js';
import { identity } from '../src/browser.js';
import { collectQuiz, draftQuiz, quizStore } from '../src/quiz-store.js';

test('延迟出现的特殊字体题目保存截图，草稿核对身份、题序和题型',async t=>{
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-quiz-'));
  t.after(()=>fs.rmSync(home,{recursive:true,force:true}));
  const db=storage(home),courseId='1:2',chapterId='3';
  const browser=await chromium.launch({channel:'chromium'});
  t.after(()=>browser.close());
  const page=await browser.newPage();
  await page.context().addCookies([{name:'_uid',value:'123',domain:'.chaoxing.com',path:'/'}]);
  const owner=identity(await page.context().storageState());
  await page.setContent(`<script>setTimeout(()=>document.body.innerHTML='<div class="TiMu font-cxsecret"><h3>单选题 1+1</h3><label><input type="radio" name="q" value="A">A. 1</label><label><input type="radio" name="q" value="B">B. 2</label></div>',400)</script>`);
  await assert.rejects(collectQuiz(db,'b'.repeat(64),page,courseId,chapterId),{code:'AUTH'});
  assert.equal(quizStore(db,'b'.repeat(64),courseId,chapterId).read('quiz'),undefined);
  const data=await collectQuiz(db,owner,page,courseId,chapterId);
  assert.ok(fs.statSync(data.questions[0].image).size>100);
  const again=await collectQuiz(db,owner,page,courseId,chapterId);
  assert.equal(again.questions[0].image,data.questions[0].image);
  const store=quizStore(db,owner,courseId,chapterId);
  const draft={courseId,chapterId,fingerprint:data.fingerprint,answers:[['B']]};
  for(const invalid of [{courseId:'2:1'},{chapterId:'4'},{fingerprint:'old'},{answers:[]},{answers:[['A','B']]}]) {
    assert.throws(()=>draftQuiz(store,{...draft,...invalid}),{code:'ARGS'});
  }
  assert.equal(store.read('answers'),undefined);
  assert.equal(draftQuiz(store,draft).submitted,false);
  assert.deepEqual(store.read('answers'),draft);
  assert.equal(quizStore(db,'b'.repeat(64),courseId,chapterId).read('answers'),undefined);
  assert.equal(await page.locator('input:checked').count(),0);
});
