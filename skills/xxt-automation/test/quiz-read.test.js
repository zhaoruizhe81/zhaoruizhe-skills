import {before,after,test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {chromium} from 'playwright';
import {identity} from '../src/browser.js';
import {storage} from '../src/store.js';
import {quiz} from '../src/quiz.js';
import {collectQuiz,collectQuizzes,draftQuiz,quizStore} from '../src/quiz-store.js';

let browser;
before(async()=>{browser=await chromium.launch({channel:'chromium'});});
after(()=>browser?.close());

const courseId='1:2', chapterId='3';
const single=(title='红色')=>`<div class="TiMu"><h3>单选题 ${title}</h3>
  <label><input type=radio name=c>A. 红</label><label><input type=radio name=c>B. 蓝</label></div>`;
const frame=(attrs,html)=>`<iframe ${attrs} srcdoc="${html.replaceAll('"','&quot;')}"></iframe>`;
const answers=q=>({courseId,chapterId,fingerprint:q.fingerprint,answers:[['A']]});

async function fixture(t,body) {
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-quiz-read-'));
  t.after(()=>fs.rmSync(home,{recursive:true,force:true}));
  const page=await browser.newPage({offline:true});
  t.after(()=>page.close());
  await page.context().addCookies([{name:'_uid',value:'321',domain:'.chaoxing.com',path:'/'}]);
  const owner=identity(await page.context().storageState()), db=storage(home);
  await page.setContent(body);
  return {page,store:id=>quizStore(db,owner,courseId,chapterId,id),
    collect:()=>collectQuizzes(db,owner,page,courseId,chapterId),one:()=>collectQuiz(db,owner,page,courseId,chapterId)};
}

test('单份沿用历史指纹和目录，切换多份后停用旧缓存，重复题干按宿主隔离',async t=>{
  const {page,store,one,collect}=await fixture(t,single());
  const q=await one();
  const url=['null','blank',[]];
  const legacy=[{number:1,text:'单选题 红色',type:'single',options:[{key:'A',text:'红'},{key:'B',text:'蓝'}],visual:false}];
  assert.equal(q.fingerprint,createHash('sha256').update(JSON.stringify([url,url,legacy])).digest('hex'));
  assert.equal(q.fingerprint,(await quiz(page)).fingerprint);
  assert.equal(q.quizId,'quiz');
  assert.equal(q.complete,true);
  assert.equal(path.basename(store().home),chapterId);
  draftQuiz(store(),answers(q));
  const a=frame('data-job-id="A"',single()), b=frame('data-job-id="B"',single());
  await page.setContent(a+b+frame('style="opacity:0"',single('隐藏')));
  const [x,y]=await collect();
  assert.ok(x.complete && y.complete);
  assert.notEqual(x.quizId,y.quizId);
  assert.notEqual(x.fingerprint,y.fingerprint);
  assert.notEqual(store(x.quizId).home,store(y.quizId).home);
  assert.equal(store().read('quiz'),undefined);
  assert.equal(store().read('answers'),undefined);
  assert.throws(()=>draftQuiz(store(y.quizId),answers(x)),{code:'ARGS'});
  assert.throws(()=>draftQuiz(store(y.quizId),{...answers(y),quizId:x.quizId}),{code:'ARGS'});
  draftQuiz(store(y.quizId),answers(y));
  assert.equal(store(y.quizId).read('answers').quizId,y.quizId);
  assert.equal(store(x.quizId).read('answers'),undefined);
  await page.setContent(b+frame('data-job-id="A"',single('更新')));
  const [nextY,nextX]=await collect();
  assert.equal(nextX.quizId,x.quizId);
  assert.notEqual(nextX.fingerprint,x.fingerprint);
  assert.equal(nextY.quizId,y.quizId);
  assert.equal(nextY.fingerprint,y.fingerprint);
  await assert.rejects(one(),{code:'MANUAL'});
  await assert.rejects(quiz(page,{answers:answers(x)}),{code:'MANUAL'});
  assert.throws(()=>store('../escape'),{code:'ARGS'});
});

test('重复且无标识的测验保留两份只读题目，同页多份单独读提交状态并跳过考试',async t=>{
  const {page,collect,store}=await fixture(t,frame('',single())+frame('',single()));
  const rows=await collect();
  assert.equal(rows.length,2);
  assert.notEqual(rows[0].quizId,rows[1].quizId);
  for (const q of rows) {
    assert.equal(q.complete,false);
    assert.ok(q.issues.join().includes('标识'));
    assert.equal(store(q.quizId).read('quiz').questions.length,1);
    assert.throws(()=>draftQuiz(store(q.quizId),answers(q)),{code:'ARGS'});
  }
  await page.setContent(`<section data-quiz-id="a">${single()}<p>已提交</p></section>
    <section data-quiz-id="b">${single()}</section><section class="quiz">倒计时 2:00${single('计时')}</section>
    ${frame('',`<header>期末考试</header>${single('考试')}`)}`);
  const visible=await collect();
  assert.deepEqual(visible.map(q=>q.submitted),[true,false]);
  assert.ok(visible.every(q=>q.complete));
  await assert.rejects(quiz(page),{code:'MANUAL'});
  await page.setContent(`<header>剩余时间 01:20</header>${frame('',single())}`);
  assert.deepEqual(await collect(),[]);
});

test('填空、选词、阅读子题和简答保留结构，已选词不影响内容指纹，在线禁止点击',async t=>{
  const {page,collect}=await fixture(t,`<div class="TiMu"><h3>填空题 颜色</h3><input value="答案"><input></div>
    <div class="questionLi"><h3 class="mark_name">选词填空</h3>
    <div class="fillBlanksChoose"><pre>x = <span class="textTarget"></span>;<br>  y = <span class="textTarget hasFill">false</span>;</pre></div>
    <div class="blanksBox"><span data-choose-name="A">true</span><span data-choose-name="B">false</span></div></div>
    <div class="TiMu"><h3>阅读理解</h3><p>天空的颜色</p>${single('晴天')}
      <div class="subQuestion"><h4>简答题 为什么</h4><textarea>暂存答案</textarea></div></div>`);
  const [q]=await collect();
  assert.deepEqual(q.issues,[]);
  assert.deepEqual(q.questions.map(q=>q.type),['fill','word-fill','single','short-answer']);
  const [fill,word,child,short]=q.questions;
  assert.equal(fill.blanks.length,2);
  assert.equal(word.stem,'x = 【空1】;\n  y = 【空2】;');
  assert.deepEqual(word.blanks.map(b=>b.selected),[null,'B']);
  assert.deepEqual(word.wordBank.map(w=>w.label),['A','B']);
  assert.ok(child.passage.includes('天空的颜色'));
  assert.equal(short.passage,child.passage);
  assert.deepEqual([child.subNumber,short.subNumber],[1,2]);
  assert.ok(!JSON.stringify(q).includes('暂存答案'));
  await page.locator('.textTarget').first().evaluate(el=>{el.dataset.chooseName='A';el.innerText='true';});
  const [again]=await collect();
  assert.equal(again.fingerprint,q.fingerprint);
  assert.equal(again.questions[1].blanks[0].selected,'A');
  await assert.rejects(quiz(page,{answers:answers(q)}),{code:'MANUAL'});
  assert.equal(await page.locator('input:checked').count(),0);
});

test('未知题型、残缺词库、少选项和题量不符均留存并报告',async t=>{
  const {one}=await fixture(t,`<div>题量：4</div><div class="TiMu"><h3>匹配题 左右配对</h3></div>
    <div class="questionLi"><h3 class="mark_name">选词填空</h3><div class="fillBlanksChoose">x = <span class="textTarget"></span></div></div>
    <div class="TiMu"><h3>单选题 未加载</h3><label><input type=radio>A. 甲</label></div>`);
  const q=await one();
  assert.equal(q.complete,false);
  assert.deepEqual(q.questions.map(q=>q.type),['unsupported','word-fill','single']);
  for (const text of ['4 题','第 1 题','第 2 题','第 3 题']) assert.ok(q.issues.join().includes(text));
});

test('题型和正文分离时保留材料与各子题选项，排除编辑器文字',async t=>{
  const {one}=await fixture(t,`<div class="questionLi"><h3 class="mark_name">阅读理解</h3><p>这是一段材料。</p>
    ${['问题一','问题二'].map(title=>`<div class="stem_answer"><div class="stem_title">${title}</div>
      <div class="answerBg"><span class="answer_p">A. 甲</span></div><div class="answerBg"><span class="answer_p">B. 乙</span></div></div>`).join('')}</div>
    <div class="TiMu"><h3>简答题</h3><p>说明理由。</p><div contenteditable="true">未提交答案</div></div>`);
  const q=await one();
  assert.deepEqual(q.issues,[]);
  assert.deepEqual(q.questions.map(q=>q.text),['问题一','问题二','简答题 说明理由。']);
  assert.deepEqual(q.questions[0].options,[{key:'A',text:'甲'},{key:'B',text:'乙'}]);
  assert.equal(q.questions[1].passage,'阅读理解 这是一段材料。');
});

test('同题数的不同卷按原节点截图，透明模板不占序号，公式、题图和特殊字体都保留',async t=>{
  const img=`<img width="16" height="16" src="data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs=">`;
  const {page,collect,store}=await fixture(t,`<div style="opacity:0">${single('模板')}</div>
    <form id="abc">${single(img)}</form><form id="xyz">${single('<math><mi>x</mi></math>')}</form>
    ${frame('id=font',single('<span class=font-cxsecret>特殊</span>'))}`);
  const rows=await collect();
  assert.equal(rows.length,3);
  for (const q of rows) {
    assert.deepEqual(q.issues,[]);
    const [question]=q.questions;
    assert.equal(question.visual,true);
    assert.ok(question.image.startsWith(store(q.quizId).home+path.sep));
    assert.ok(fs.statSync(question.image).size>100);
  }
  assert.equal(new Set(rows.map(q=>fs.readFileSync(q.questions[0].image,'base64'))).size,3);
  await assert.rejects(quiz(page),{code:'MANUAL'});
});

test('唯一卷的题图和公式按同一指纹填答，图形变化或分卷后旧答案零点击',async t=>{
  const image=color=>`data:image/svg+xml,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16"><rect width="16" height="16" fill="${color}"/></svg>`)}`;
  const body=single(`<img src="${image('red')}">`)+
    `<div class="TiMu"><h3>多选题 <span data-latex="x+1">公式</span></h3>
      <label><input type=checkbox>A. 甲</label><label><input type=checkbox>B. 乙</label></div>
     <div class="TiMu"><h3>判断题 <math><msup><mi>x</mi><mn>2</mn></msup></math></h3>
      <label><input type=radio name=j>A. 对</label><label><input type=radio name=j>B. 错</label></div>`;
  const {page,one}=await fixture(t,body);
  const cached=await one();
  assert.equal(cached.complete,true);
  assert.deepEqual(cached.questions.map(q=>q.type),['single','multiple','judgment']);
  assert.ok(cached.questions.every(q=>q.visual && q.image));
  assert.equal((await quiz(page)).fingerprint,cached.fingerprint);
  const picks={fingerprint:cached.fingerprint,answers:[['A'],['A','B'],['B']]};
  const filled=await quiz(page,{answers:picks});
  assert.deepEqual(filled.questions.map(q=>q.selected),picks.answers);
  assert.equal((await quiz(page)).fingerprint,cached.fingerprint);
  await page.evaluate(()=>{window.clicks=0; document.onclick=()=>window.clicks++;});
  const stale={...picks,answers:[['B'],['A'],['A']]};
  await page.locator('img').evaluate(async(el,src)=>{el.src=src;await el.decode();},image('blue'));
  await assert.rejects(quiz(page,{answers:stale}),{code:'ARGS'});
  await page.locator('img').evaluate(async(el,src)=>{el.src=src;await el.decode();},image('red'));
  await page.locator('[data-latex]').evaluate(el=>el.dataset.latex='x-1');
  await assert.rejects(quiz(page,{answers:stale}),{code:'ARGS'});
  await page.locator('[data-latex]').evaluate(el=>el.dataset.latex='x+1');
  assert.equal((await quiz(page)).fingerprint,cached.fingerprint);
  await page.evaluate(()=>{
    const group=document.createElement('form');
    group.append(document.querySelector('.TiMu'));
    document.body.prepend(group);
  });
  await assert.rejects(quiz(page,{answers:stale}),{code:'MANUAL'});
  assert.equal(await page.evaluate(()=>window.clicks),0);
});
