import {before,after,test} from 'node:test';
import assert from 'node:assert/strict';
import {chromium} from 'playwright';
import {quiz} from '../src/quiz.js';
import {checkQuizzes,readQuizzes} from '../src/quiz-read.js';

let browser;
before(async()=>{browser=await chromium.launch({channel:'chromium'});});
after(()=>browser?.close());

async function fixture(t,html) {
  const page=await browser.newPage({offline:true});
  t.after(()=>page.close());
  await page.setContent(html);
  return page;
}
const read=async(page,options)=>readQuizzes(page,await checkQuizzes(page,options));
const header=text=>`<div class="newTestTitle"><span class="testTit_status">${text}</span></div>`;
const attempt=n=>`<div class="dividerCon"><p class="achievement">本次成绩：<span>${n}</span> 分</p></div>`;
const final=n=>`<div class="ceyan_name">单元测验<p class="Finalresult">最终成绩<span><i>${n}</i>分</span></p></div>`;
const single=(n=1)=>`<div class="TiMu"><h3>单选题 ${n}</h3>
  <label><input type=radio name=q${n}>A. 甲</label><label><input type=radio name=q${n}>B. 乙</label></div>`;
const reading=(count,i)=>`<div class="${i%2?'questionLi':'TiMu'}"><h3>阅读理解</h3><p>材料 ${i}</p>
  <form data-work-id="child${i}"><input type=hidden name=jobid value="child${i}">
  ${Array.from({length:count},(_,j)=>`<div class="readCompreHensionItem">Question ${j+1}
    <ul class="Zy_ulTop"><li><span class="num_option">A</span><a class="after">red</a></li>
    <li><span class="num_option">B</span><a class="after">blue</a></li></ul></div>`).join('')}</form></div>`;

test('按 6.11 核对记录复现 26+5+5+5+8+7+10，32 道大题合为一卷，保留 66 小题和本次成绩',async t=>{
  const page=await fixture(t,`${header('已完成')}<p>题量：32</p>${attempt(94)}
    ${Array.from({length:26},(_,i)=>single(i+1)).join('')}${[5,5,5,8,7,10].map(reading).join('')}`);
  const items=await read(page);
  assert.equal(items.length,1);
  const [{group,rows,quiz:sheet}]=items;
  assert.deepEqual(group.ids,[]);
  assert.equal(group.parentCount,32);
  assert.equal(group.expected,32);
  assert.equal(rows.length,66);
  assert.equal(sheet.questions.length,66);
  assert.deepEqual(sheet.questions.slice(26,32).map(q=>q.subNumber),[1,2,3,4,5,1]);
  assert.deepEqual(sheet.issues,[]);
  assert.equal(sheet.writable,false);
  for (const result of [group,sheet]) {
    assert.equal(result.status,'completed');
    assert.equal(result.statusText,'已完成');
    assert.equal(result.submitted,true);
    assert.equal(result.pendingAnswer,false);
    assert.equal(result.score,94);
    assert.equal(result.attemptScore,94);
    assert.equal(result.finalScore,null);
  }
});

test('同帧八卷的卷头位于各自表单外，状态、日期、分数与截图序号逐卷独立',async t=>{
  const cases=[['已完成','completed',attempt(97.4)+final(100)],['待批阅','awaiting_review',''],
    ['待完成','pending','<div>截止时间：2099-01-01</div>'],['已提交','submitted',''],
    ['已截止','expired',''],['已完成','completed',attempt(0)],['已完成','completed',final(97.6)],
    [null,'unknown','']];
  const page=await fixture(t,`<div hidden>${header('待完成')}${attempt(88)}${final(88)}</div>
    <p>已提交</p>${attempt(11)}${cases.map(([text,,extra],i)=>`<section data-quiz-id="${i}">
      ${text?header(text):''}${extra}<form>${single(i)}</form></section>`).join('')}`);
  const items=await read(page);
  assert.equal(items.length,8);
  assert.equal(new Set(items.map(item=>item.key)).size,8);
  for (const [i,{group,quiz:sheet,rows}] of items.entries()) {
    const [text,status]=cases[i];
    assert.equal(rows.length,1);
    assert.equal(sheet.writable,false);
    assert.deepEqual(group.ids,[['quiz',String(i)]]);
    for (const result of [group,sheet]) {
      assert.equal(result.status,status);
      assert.equal(result.statusText,text);
      assert.equal(result.submitted,['completed','submitted','awaiting_review'].includes(status));
      assert.equal(result.pendingAnswer,i===2);
      assert.equal(result.expired,i===4?true:i===2?false:null);
      assert.equal(result.attemptScore,i===0?97.4:i===5?0:null);
      assert.equal(result.finalScore,i===0?100:i===6?97.6:null);
      assert.equal(result.score,i===0?100:i===5?0:i===6?97.6:undefined);
    }
  }
  assert.deepEqual(items[0].group.regions,[{kind:'header',index:1},{kind:'title',index:1},{kind:'score',index:2}]);
  assert.deepEqual(items[5].group.regions,[{kind:'header',index:6},{kind:'score',index:3}]);
  assert.deepEqual(items[7].group.regions,[]);
});

test('5.8 卷名只提取明示的截止短语，日期推算不造文案，已完成和待批阅优先',async t=>{
  const notice='<div class="ceyan_name">5.8 章节测验（已截止，不能作答）共 1 题</div>';
  const page=await fixture(t,`${notice}${single()}<button>提交</button>`);
  const [{group,data,quiz:sheet}]=await read(page);
  for (const result of [group,sheet]) {
    assert.equal(result.status,'expired');
    assert.equal(result.statusText,'已截止，不能作答');
    assert.equal(result.expired,true);
    assert.equal(result.submitted,false);
  }
  assert.equal(data.canSubmit,false);
  assert.equal(sheet.writable,false);
  await assert.rejects(quiz(page,{answers:{fingerprint:sheet.fingerprint,answers:[['A']]},submit:true}),{code:'MANUAL'});
  assert.equal(await page.locator('input:checked').count(),0);
  await page.setContent(`<section class="quiz">截止时间：2000-01-01<div hidden>${notice}</div>${single().replace('</h3>',`</h3>${notice}`)}</section>
    <section class="quiz">${header('已完成')}${notice}${single(2)}</section>
    <section class="quiz">${header('待批阅')}${notice}${single(3)}</section>`);
  assert.deepEqual((await read(page)).map(({quiz:q})=>[q.status,q.statusText,q.expired,q.submitted]),[
    ['expired',null,true,false],['completed','已完成',true,true],['awaiting_review','待批阅',true,true],
  ]);
});

test('题内、导航、隐藏和按钮文字不作回执或截图，独立状态可回退定位',async t=>{
  const noise=header('已完成')+attempt(100)+final(99)+'<p>已截止</p><p>提交成功</p>';
  const page=await fixture(t,`<nav>${noise}</nav><div style="opacity:0">${noise}</div>
    <div aria-hidden="true">${noise}</div><button>已提交</button>${single().replace('</h3>',`</h3>${noise}`)}
    <span class="testTit_status">待<span hidden>批阅</span>完成</span><button>提交</button>`);
  const [{group,quiz:sheet}]=await read(page);
  assert.deepEqual(group.regions,[{kind:'status',index:4}]);
  assert.equal(group.status,'pending');
  assert.equal(sheet.submitted,false);
  assert.equal(sheet.expired,null);
  assert.equal(sheet.attemptScore,null);
  assert.equal(sheet.finalScore,null);
});

test('无题卷头按需返回，常规采集跳过，混有另一卷时禁止填交',async t=>{
  const empty=`<section data-work-id="x">${header('待批阅')}</section>`;
  const page=await fixture(t,empty);
  assert.deepEqual((await checkQuizzes(page)).result,[]);
  const [item]=await read(page,{includeHeaders:true});
  assert.deepEqual(item.rows,[]);
  assert.equal(item.frame,page.mainFrame());
  assert.equal(item.group.status,'awaiting_review');
  assert.equal(item.quiz.submitted,true);
  assert.equal(item.quiz.complete,false);
  assert.equal(item.quiz.writable,false);
  await page.setContent(`${empty}<form data-work-id="y">${header('待完成')}${single()}</form>`);
  const regular=await read(page);
  assert.equal(regular.length,1);
  assert.equal(regular[0].group.status,'pending');
  assert.equal(regular[0].quiz.writable,false);
  assert.equal((await checkQuizzes(page,{includeHeaders:true})).result.length,2);
  await assert.rejects(quiz(page),{code:'MANUAL'});
  await page.setContent(`<iframe srcdoc="${empty.replaceAll('"','&quot;')}"></iframe>${header('待完成')}${single()}`);
  const [visible]=await read(page);
  assert.equal(visible.quiz.writable,false);
  assert.equal(visible.group.status,'pending');
  const items=await read(page,{includeHeaders:true});
  assert.equal(items.length,2);
  assert.equal(items.find(item=>item.frame!==visible.frame).group.status,'awaiting_review');
  await assert.rejects(quiz(page),{code:'MANUAL'});
});

test('回执冲突、待批阅及孤立成绩均不触发作答、提交或钩子',async t=>{
  const page=await fixture(t,single());
  const {fingerprint}=await quiz(page);
  let calls=0;
  for (const [html,status] of [[header('待完成')+header('已完成'),'conflict'],[header('待完成')+'<p>提交成功</p>','conflict'],
    [header('已完成')+header('已截止'),'conflict'],[header('已完成')+final(0)+final(90),'conflict'],
    [header('待批阅'),'awaiting_review'],[attempt(70),'unknown']]) {
    await page.setContent(`${html}${single()}<button>提交</button>`);
    await page.evaluate(()=>{window.clicks=0;document.onclick=()=>window.clicks++;});
    const [{group,data,quiz:sheet}]=await read(page);
    assert.equal(group.status,status);
    assert.equal(group.submitted,status==='awaiting_review');
    assert.equal(group.pendingAnswer,false);
    assert.equal(data.canSubmit,false);
    assert.equal(sheet.writable,false);
    if (status==='conflict') {
      assert.equal(sheet.statusText,null);
      assert.equal(sheet.finalScore,null);
      assert.equal(sheet.complete,false);
    }
    await assert.rejects(quiz(page,{answers:{fingerprint,answers:[['A']]},submit:true,beforeSubmit:()=>calls++}),{code:'MANUAL'});
    assert.equal(await page.evaluate(()=>window.clicks),0);
  }
  assert.equal(calls,0);
});
