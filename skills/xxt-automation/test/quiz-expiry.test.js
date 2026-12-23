import {before,after,test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {chromium} from 'playwright';
import {identity} from '../src/browser.js';
import {storage} from '../src/store.js';
import {learning} from '../src/learning.js';
import {quiz} from '../src/quiz.js';
import {checkQuizzes,readQuizzes} from '../src/quiz-read.js';
import {collectQuiz,quizStore} from '../src/quiz-store.js';
import {capabilities} from '../src/actions.js';
import {packet} from '../src/answer.js';
import {assessmentAction} from '../src/assessment-actions.js';
import {localQuiz,quizList,writeQuiz} from '../src/study-review.js';
import {verifySheet} from '../src/task-service.js';

let browser;
before(async()=>{browser=await chromium.launch({channel:'chromium'});});
after(()=>browser?.close());

const courseId='1:2', chapterId='3';
const single=(title='红色')=>`<div class="TiMu"><h3>单选题 ${title}</h3>
  <label><input type=radio name=c>A. 红</label><label><input type=radio name=c>B. 蓝</label></div>`;
const beijing=ms=>new Date(ms+8*3600000).toISOString().slice(0,19).replace('T',' ');
const iso=wall=>new Date(wall.replace(' ','T')+'+08:00').toISOString();

async function openPage(t,html) {
  const page=await browser.newPage({offline:true});
  t.after(()=>page.close());
  await page.context().addCookies([{name:'_uid',value:'321',domain:'.chaoxing.com',path:'/'}]);
  await page.setContent(html);
  return page;
}
async function read(page) {
  return readQuizzes(page,await checkQuizzes(page));
}
function indexFixture(t) {
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-quiz-expiry-'));
  const db=storage(home,()=>{});
  const state={cookies:[{name:'_uid',value:'123',domain:'.chaoxing.com',path:'/'}],origins:[]};
  const owner=identity(state);
  db.write('session',{account:owner,state});
  const index=learning(db,owner);
  t.after(()=>{index.close();fs.rmSync(home,{recursive:true,force:true});});
  index.catalog({cid:'1',clz:'2',name:'测试课程'},[{id:chapterId,name:'第一章',points:1}]);
  return {db,owner,index};
}
function cache(db,owner,quizId,extra={}) {
  const data={courseId,chapterId,quizId,fingerprint:`fp-${quizId}`,complete:true,writable:true,issues:[],
    questions:[{number:1,text:'单选题 红色',type:'single',options:[{key:'A',text:'红'},{key:'B',text:'蓝'}],visual:false}],...extra};
  quizStore(db,owner,courseId,chapterId,quizId).write('quiz',data);
  return data;
}

test('零标记测验的目录先变绿，卷内待完成一直保留到同卷回执',async t=>{
  const {db,owner,index}=indexFixture(t);
  const course={cid:'1',clz:'2',name:'测试课程'};
  const chapter={id:chapterId,name:'8.8 生成式人工智能-章节测验',points:0};
  const html=(id,status)=>`<form data-quiz-id="${id}"><span>${status}</span>${single('已完成')}</form>`;
  const page=await openPage(t,html(88,'待完成'));
  await page.context().addCookies([{name:'_uid',value:'123',domain:'.chaoxing.com',path:'/'}]);
  index.catalog(course,[chapter]);
  const [item]=await read(page);
  assert.equal(item.quiz.pendingAnswer,true);
  const sheet=cache(db,owner,'quiz',item.quiz);
  const [id]=index.quizzes(courseId,chapterId,[sheet]);
  index.catalog(course,[{...chapter,done:true,points:null}]);
  index.confirmChapter(courseId,chapterId);
  assert.equal(index.task(id).platformState,'pending');
  assert.equal(quizList(index,{pending:true}).length,1);
  const verify=()=>verifySheet(db,owner,index,page,index.task(id));
  await page.setContent(html(99,'已完成</span><span>成绩97.5'));
  assert.equal(await verify(),false);
  await page.setContent(html(88,'待完成'));
  assert.equal(await verify(),false);
  await page.setContent(`<div class="newTestTitle"><div class="fr testTit_status testTit_status_complete">已完成</div></div>
    <div class="ceyan_name"><p class="Finalresult">最终成绩<span><i>97.5</i>分</span></p></div>${html(88,'')}`);
  assert.equal(await verify(),true);
  assert.equal(index.task(id).state,'done');
  assert.equal(localQuiz(index,index.task(id)).score,97.5);
  assert.equal(quizList(index,{pending:true}).length,0);
});

test('逐卷读取题外截止时间与状态，东八区换算，题干里的截止字样不算',async t=>{
  const past=beijing(Date.now()-2*86400000), future=beijing(Date.now()+2*86400000);
  const page=await openPage(t,[
    `<section class="quiz" data-quiz-id="past"><h3>第一章</h3><p>截止时间: ${past}</p>${single('过期')}</section>`,
    `<section class="quiz" data-quiz-id="status"><h3>第二章</h3><p>已过期</p>${single('状态')}</section>`,
    `<section class="quiz" data-quiz-id="future"><h3>第三章</h3><p>截止时间: ${future}</p>${single('未到期')}</section>`,
    `<section class="quiz" data-quiz-id="none"><h3>第四章</h3><p>请按时完成</p>${single('未知')}</section>`,
    `<section class="quiz" data-quiz-id="stem"><h3>第五章</h3><div class="TiMu"><h3>单选题 题干提到 已截止 与 截止时间: 2000-01-01 00:00:00</h3>
      <label><input type=radio name=s>A. 甲</label><label><input type=radio name=s>B. 乙</label></div></section>`,
  ].join(''));
  const rows=await read(page);
  const byId=id=>rows.find(r=>r.group.ids.some(([key,value])=>key==='quiz'&&value===id));
  const pastRow=byId('past');
  assert.equal(pastRow.group.deadline,iso(past));
  assert.equal(pastRow.group.expired,true);
  assert.equal(pastRow.quiz.deadline,iso(past));
  assert.equal(pastRow.quiz.expired,true);
  assert.equal(pastRow.quiz.writable,false);
  assert.equal(pastRow.quiz.complete,true);
  const statusRow=byId('status');
  assert.equal(statusRow.group.deadline,null);
  assert.equal(statusRow.group.expired,true);
  assert.equal(statusRow.quiz.writable,false);
  const futureRow=byId('future');
  assert.equal(futureRow.group.deadline,iso(future));
  assert.equal(futureRow.group.expired,false);
  assert.equal(futureRow.quiz.expired,false);
  const noneRow=byId('none');
  assert.equal(noneRow.group.deadline,null);
  assert.equal(noneRow.group.expired,null);
  assert.equal(noneRow.quiz.expired,null);
  const stemRow=byId('stem');
  assert.equal(stemRow.group.deadline,null);
  assert.equal(stemRow.group.expired,null);
  assert.ok(stemRow.quiz.questions[0].text.includes('截止时间'));
  // 固定示例验证北京时间：22:00 对应 UTC 14:00，不受执行机器时区影响。
  await page.setContent(`<p>截止时间: 2026-11-30 22:00:00</p>${single('固定')}`);
  const [fixed]=await read(page);
  assert.equal(fixed.quiz.deadline,'2026-11-30T14:00:00.000Z');
  assert.equal(fixed.quiz.expired,Date.parse('2026-11-30T14:00:00.000Z')<=Date.now());
});

test('单卷已截止禁填交但保留读取，未给截止时间不猜，未到期可正常填写',async t=>{
  const page=await openPage(t,single());
  const [unknown]=await read(page);
  assert.equal(unknown.quiz.complete,true);
  assert.equal(unknown.quiz.writable,true);
  assert.equal(unknown.quiz.deadline,null);
  assert.equal(unknown.quiz.expired,null);

  const past=beijing(Date.now()-86400000);
  await page.setContent(`<p>已截止</p><p>截止时间: ${past}</p>${single()}`);
  const [expired]=await read(page);
  assert.equal(expired.quiz.expired,true);
  assert.equal(expired.quiz.deadline,iso(past));
  assert.equal(expired.quiz.writable,false);
  assert.equal(expired.quiz.complete,true);
  assert.equal((await quiz(page)).fingerprint,expired.quiz.fingerprint);
  await page.evaluate(()=>{window.clicks=0;document.addEventListener('click',()=>window.clicks++);});
  await assert.rejects(quiz(page,{answers:{fingerprint:expired.quiz.fingerprint,answers:[['A']]}}),{code:'MANUAL'});
  assert.equal(await page.locator('input:checked').count(),0);
  assert.equal(await page.evaluate(()=>window.clicks),0);

  await page.setContent(`<p>已过期</p>${single()}`);
  const [status]=await read(page);
  assert.equal(status.quiz.deadline,null);
  assert.equal(status.quiz.expired,true);
  assert.equal(status.quiz.writable,false);

  const future=beijing(Date.now()+86400000);
  await page.setContent(`<p>截止时间: ${future}</p>${single()}`);
  const [open]=await read(page);
  assert.equal(open.quiz.expired,false);
  assert.equal(open.quiz.writable,true);
  const filled=await quiz(page,{answers:{fingerprint:open.quiz.fingerprint,answers:[['A']]}});
  assert.equal(filled.verified,true);
  assert.equal(await page.locator('input:checked').count(),1);

  await page.setContent(`<div class="TiMu"><h3>单选题 已截止 截止时间: 2000-01-01 00:00:00</h3>
    <label><input type=radio name=c>A. 红</label><label><input type=radio name=c>B. 蓝</label></div>`);
  const [stemOnly]=await read(page);
  assert.equal(stemOnly.quiz.deadline,null);
  assert.equal(stemOnly.quiz.expired,null);
  assert.equal(stemOnly.quiz.writable,true);
});

test('采集保存截止字段，旧缓存不猜截止时间，quiz list --pending 排除已截止',async t=>{
  const {db,owner,index}=indexFixture(t);
  const expired=cache(db,owner,'quiz',{deadline:'2020-01-01T00:00:00.000Z',expired:false});
  const status=cache(db,owner,'status',{expired:true});
  const future=cache(db,owner,'future',{deadline:'2099-01-01T00:00:00.000Z',expired:false});
  const legacy=cache(db,owner,'legacy');
  const ids=index.quizzes(courseId,chapterId,[expired,status,future,legacy]);
  const row=quizId=>quizList(index,{}).find(r=>r.quizId===quizId);
  assert.equal(row('quiz').expired,true);
  assert.equal(row('quiz').deadline,'2020-01-01T00:00:00.000Z');
  assert.equal(row('quiz').writable,false);
  assert.equal(row('status').expired,true);
  assert.equal(row('status').deadline,null);
  assert.equal(row('future').expired,false);
  assert.equal(row('legacy').expired,null);
  assert.equal(row('legacy').deadline,null);
  assert.equal(localQuiz(index,index.task(ids[0])).expired,true);
  assert.deepEqual(quizList(index,{pending:true}).map(q=>q.quizId).sort(),['future','legacy']);
  assert.deepEqual(quizList(index,{}).map(q=>q.quizId).sort(),['future','legacy','quiz','status']);
  assert.equal(quizList(index,{pending:true,missing:true}).some(q=>q.quizId==='status'),false);
  // 采集必须能把刚读到的截止状态落盘，保留完整题目。
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-quiz-expiry-collect-'));
  t.after(()=>fs.rmSync(home,{recursive:true,force:true}));
  const page=await openPage(t,`<p>已截止</p>${single()}`);
  const storeDb=storage(home,()=>{});
  const storeOwner=identity(await page.context().storageState());
  const record=await collectQuiz(storeDb,storeOwner,page,courseId,chapterId);
  assert.equal(record.expired,true);
  assert.equal(record.deadline,null);
  assert.equal(record.writable,false);
  assert.equal(record.complete,true);
  const saved=quizStore(storeDb,storeOwner,courseId,chapterId).read('quiz');
  assert.equal(saved.expired,true);
  assert.equal(saved.questions.length,1);
});

test('已截止测验保留本地历史但 capabilities 禁止填交，writeQuiz 在打开浏览器前拒绝',async t=>{
  const {db,owner,index}=indexFixture(t);
  const data=cache(db,owner,'quiz',{deadline:'2020-01-01T00:00:00.000Z',expired:false});
  const [id]=index.quizzes(courseId,chapterId,[data]);
  const before=index.task(id).stage;
  assert.equal(packet(index).next,'idle');
  assert.equal(index.tasks({onlyNext:true}).length,0);
  await assert.rejects(assessmentAction(db,'quiz','fill',id),{code:'MANUAL',message:/已截止/});
  const caps=capabilities(db,id);
  assert.equal(caps.constraints.expired,true);
  assert.equal(caps.constraints.deadline,'2020-01-01T00:00:00.000Z');
  assert.equal(caps.constraints.writable,false);
  assert.ok(caps.actions.includes('quiz show') && caps.actions.includes('quiz inspect'));
  assert.ok(!caps.actions.includes('quiz fill') && !caps.actions.includes('quiz submit'));
  const answers={courseId,chapterId,fingerprint:data.fingerprint,answers:[['A']]};
  await assert.rejects(writeQuiz(db,answers,false,owner,{taskId:id}),{code:'MANUAL',message:/已截止/});
  await assert.rejects(writeQuiz(db,answers,true,owner,{taskId:id}),{code:'MANUAL',message:/已截止/});
  assert.equal(index.task(id).stage,before);
  assert.equal(quizStore(db,owner,courseId,chapterId).read('quiz').questions.length,1);
  const legacy=cache(db,owner,'legacy');
  const [legacyId]=index.quizzes(courseId,chapterId,[legacy]);
  const oldCaps=capabilities(db,legacyId);
  assert.equal(oldCaps.constraints.expired,null);
  assert.equal(oldCaps.constraints.deadline,null);
  assert.ok(oldCaps.actions.includes('quiz show'));
});
