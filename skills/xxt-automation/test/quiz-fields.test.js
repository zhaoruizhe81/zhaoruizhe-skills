import { before, after, test } from 'node:test';
import assert from 'node:assert/strict';
import { chromium } from 'playwright';
import { matchesAnswers, quiz, validatePicks } from '../src/quiz.js';
import { checkQuizzes, readQuizzes } from '../src/quiz-read.js';
import { draftQuiz } from '../src/quiz-store.js';

let browser;
before(async () => { browser = await chromium.launch({channel:'chromium'}); });
after(() => browser?.close());

const fill = '<div class="TiMu"><h3>填空题 两个颜色</h3><input maxlength="4"><input type="text"></div>';
const words = `<div class="questionLi"><h3 class="mark_name">选词填空</h3>
  <div class="fillBlanksChoose" onclick="window.blank=event.target">左<span class="textTarget"></span>右<span class="textTarget"></span></div>
  <div class="blanksBox" onclick="blank.dataset.chooseName=event.target.dataset.chooseName;blank.innerText=event.target.innerText">
    <span data-choose-name="C">青</span><span data-choose-name="A">蓝</span></div></div>`;
const short = '<div class="TiMu"><h3>简答题 原因</h3><textarea></textarea></div>';
const mixed = `<div class="TiMu"><h3>判断题 颜色</h3>
    <label><input type="radio" name="j">对</label><label><input type="radio" name="j">错</label></div>
  ${fill}${words}${short}<div class="TiMu"><h3>多选题 数字</h3>
    <label><input type="checkbox">一</label><label><input type="checkbox">二</label></div>`;
const answers = [['B'],['红','绿'],['A','C'],['第一行\r\n第二行'],['B','A']];

async function fixture(t, html) {
  const page = await browser.newPage({offline:true});
  t.after(() => page.close());
  await page.setContent(`<style>.textTarget{display:inline-block;min-width:24px;min-height:18px}</style>
    <script>window.sent=window.changes=0;document.onclick=document.oninput=()=>changes++</script>
    ${html}<button onclick="sent++">提交</button>`);
  return page;
}

async function collect(page) {
  const [{quiz}] = await readQuizzes(page, await checkQuizzes(page));
  return quiz;
}

test('选项显式标识相互矛盾时保留原题并阻止操作', async t => {
  const page = await fixture(t, `<div class="TiMu"><h3>单选题 Choose</h3>
    <label><input type="radio" name="q" data-key="A">B. Red</label>
    <label><input type="radio" name="q" data-key="B">A. Blue</label></div>`);
  const cached = await collect(page);
  assert.equal(cached.questions.length, 1);
  assert.deepEqual(cached.issues, ['第 1 题选项缺失或标识冲突']);
  assert.equal(cached.complete, false);
  await assert.rejects(quiz(page), {code:'MANUAL'});
  assert.equal(await page.evaluate(()=>window.changes), 0);
});

test('原生选项值已标明键时保留英文冠词，标点前缀冲突仍待核对', async t => {
  const page = await fixture(t, `<div class="TiMu"><h3>单选题 Choose</h3>
    <label><input type="radio" name="q" value="A">A red car</label>
    <label><input type="radio" name="q" value="B">A blue car</label></div>`);
  const cached = await collect(page);
  assert.deepEqual(cached.issues, []);
  assert.deepEqual(cached.questions[0].options,[{key:'A',text:'A red car'},{key:'B',text:'A blue car'}]);
  assert.equal((await quiz(page)).fingerprint,cached.fingerprint);
  await page.locator('label').last().evaluate(el=>el.lastChild.data='A. Blue');
  assert.deepEqual((await collect(page)).issues,['第 1 题选项缺失或标识冲突']);
  await assert.rejects(quiz(page), {code:'MANUAL'});
});

test('按填空行和连续标号读取空位，隐藏编辑器及其答案不参与题干或写入', async t => {
  const items = Array.from({length:10}, (_,i)=>`<div class="blankItemDiv">
    <span class="tiankong fl">${i+1}：</span><div class="blankItemInp">
      <div class="InpDIV" style="height:24px">预存内容</div><div class="textDIV" hidden>
        <iframe id="ueditor_${i}" srcdoc="<body contenteditable=true>隐藏答案</body>"></iframe><textarea>旧答案</textarea>
      </div></div><input type="hidden"></div>`).join('');
  const sheet = (count,body=items)=>`<div class="TiMu newTiMu"><input type="hidden" name="answertype21" value="2">
    <div class="Zy_TItle">【填空题】Fill in the blanks. ${'item ____ '.repeat(count)}</div><ul class="Zy_ulTk">${body}</ul></div>`;
  const page = await fixture(t,sheet(0)+sheet(10));
  const cached = await collect(page);
  assert.deepEqual(cached.issues, []);
  assert.equal(cached.writable, false);
  assert.deepEqual(cached.questions.map(q=>q.blanks.length), [10,10]);
  assert.ok(!/预存内容|隐藏答案|旧答案/.test(JSON.stringify(cached)));
  await assert.rejects(quiz(page), {code:'MANUAL'});
  assert.equal(await page.evaluate(()=>window.changes), 0);
  await page.setContent(sheet(9)+sheet(0,items.replace('3：','2：'))+sheet(10,items.replace('InpDIV','missing')));
  const invalid = await collect(page);
  assert.deepEqual(invalid.issues,[1,2,3].map(i=>`第 ${i} 题填空数量待核对`));
});

test('第N空格式按行连续核对编号和可见控件，隐藏编辑器保持只读', async t => {
  const items = (labels = Array.from({length:10}, (_,i)=>`第${i+1}空：`).join(',')) => {
    const list = typeof labels === 'string' ? labels.split(',') : labels;
    return list.map((label,i)=>`<div class="blankItemDiv">
      <span class="tiankong fl">${label}</span><div class="blankItemInp">
        <div class="InpDIV" style="height:24px">${i+1}</div><div class="textDIV" hidden>
          <textarea>旧答案${i+1}</textarea><iframe id="ueditor_${i}" srcdoc="<body contenteditable=true>隐藏答案${i+1}</body>"></iframe>
        </div></div><input type="hidden"></div>`).join('');
  };
  const sheet = body =>`<div class="TiMu newTiMu"><input type="hidden" name="answertype21" value="2">
    <div class="Zy_TItle">【填空题】Fill in the blanks. ${'item ____ '.repeat(10)}</div><ul class="Zy_ulTk">${body}</ul></div>`;
  const page = await fixture(t,sheet(items()));
  const cached = await collect(page);
  assert.deepEqual(cached.issues, []);
  assert.equal(cached.questions[0].blanks.length, 10);
  assert.deepEqual(cached.questions[0].blanks, Array.from({length:10}, (_,i)=>({number:i+1})));
  assert.equal(cached.complete, true);
  assert.equal(cached.writable, false);
  assert.ok(!/旧答案|隐藏答案/.test(JSON.stringify(cached)));
  let saved;
  const ref = {courseId:'1:2',chapterId:'3'};
  const picks = [Array.from({length:10}, (_,i)=>`答案${i+1}`)];
  draftQuiz({home:'.',read:()=>({...ref,...cached}),write:(_,value)=>{ saved=value; }}, {...ref,fingerprint:cached.fingerprint,answers:picks});
  assert.deepEqual(saved.answers, picks);
  await assert.rejects(quiz(page), {code:'MANUAL'});
  assert.equal(await page.evaluate(()=>window.changes), 0);
  for (const labels of [
    ['第1空：','第3空：',...Array.from({length:8},(_,i)=>`第${i+4}空：`)],
    ['第1空：','第2空：','第2空：',...Array.from({length:7},(_,i)=>`第${i+4}空：`)],
    ['第1空','第2空：',...Array.from({length:8},(_,i)=>`第${i+3}空：`)],
    ['第1空：','第2空：',...Array.from({length:7},(_,i)=>`第${i+3}空：`).slice(0,-1),''],
  ]) {
    await page.setContent(sheet(items(labels)));
    const invalid = await collect(page);
    assert.deepEqual(invalid.issues, ['第 1 题填空数量待核对']);
    assert.equal(invalid.complete, false);
    assert.equal(invalid.writable, false);
    await assert.rejects(quiz(page), {code:'MANUAL'});
    assert.equal(await page.evaluate(()=>window.changes), 0);
  }
});

test('展开的 UEditor 隐藏占位后可读可写，单空和多空逐行对应', async t => {
  const row = (i,label) => `<div class="blankItemDiv">
    <span class="tiankong fl">${label}</span><div class="XztiHover1 fl blankItemInp">
      <div class="InpDIV" hidden>占位${i}</div>
      <iframe id="ueditor_${i}" srcdoc="<body contenteditable=true><p><br></p></body>"></iframe>
      <textarea hidden>隐藏旧答案${i}</textarea>
    </div><input type="hidden"></div>`;
  const sheet = rows => `<div class="TiMu newTiMu"><input type="hidden" name="answertype21" value="2">
    <div class="Zy_TItle">【填空题】Fill in every blank.</div><ul class="Zy_ulTk">${rows}</ul></div>`;
  const single = await fixture(t, sheet(row(0,'第1空：')));
  const one = await collect(single);
  assert.deepEqual(one.issues, []);
  assert.equal(one.complete, true);
  assert.equal(one.writable, true);
  assert.equal(one.questions[0].blanks.length, 1);
  assert.ok(!/占位0|隐藏旧答案0/.test(JSON.stringify(one)));
  const singleResult = await quiz(single, {answers:{fingerprint:one.fingerprint,answers:[['first answer']]}});
  assert.equal(singleResult.verified, true);
  assert.equal(await single.frames()[1].locator('body').innerText(), 'first answer');
  assert.equal(await single.evaluate(()=>window.changes), 0);

  const multi = await fixture(t, sheet(row(0,'第1空：')+row(1,'第2空：')));
  const two = await collect(multi);
  assert.deepEqual(two.issues, []);
  assert.equal(two.writable, true);
  assert.equal(two.questions[0].blanks.length, 2);
  const multiResult = await quiz(multi, {answers:{fingerprint:two.fingerprint,answers:[['first','second']]}});
  assert.equal(multiResult.verified, true);
  assert.deepEqual(await Promise.all(multi.frames().slice(1).map(frame=>frame.locator('body').innerText())), ['first','second']);
  assert.equal(await multi.evaluate(()=>window.changes), 0);
});

test('占位与编辑器同时可见、重复、未知、隐藏或只读时保持不可写', async t => {
  const sheet = body => `<div class="TiMu newTiMu"><input type="hidden" name="answertype21" value="2">
    <div class="Zy_TItle">【填空题】Fill the blank.</div><ul class="Zy_ulTk"><div class="blankItemDiv">
      <span class="tiankong fl">第1空：</span>${body}<input type="hidden"></div></ul></div>`;
  const page = await fixture(t, '');
  const cases = [
    {body:`<div class="blankItemInp"><div class="InpDIV" hidden>占位</div><iframe hidden id="ueditor_0" srcdoc="<body contenteditable=true></body>"></iframe></div>`, complete:false},
    {body:`<div class="blankItemInp"><div class="InpDIV">占位</div><iframe hidden id="ueditor_0" srcdoc="<body contenteditable=true></body>"></iframe></div>`, complete:true},
    {body:`<div class="blankItemInp"><div class="InpDIV" hidden>占位</div><iframe id="unknown_0" srcdoc="<body contenteditable=true></body>"></iframe></div>`, complete:false},
    {body:`<div class="blankItemInp"><div class="InpDIV" hidden>占位</div><iframe id="ueditor_0" srcdoc="<body contenteditable=true></body>"></iframe><iframe id="ueditor_1" srcdoc="<body contenteditable=true></body>"></iframe></div>`, complete:false},
    {body:`<div class="blankItemInp"><div class="InpDIV">占位</div><iframe id="ueditor_0" srcdoc="<body contenteditable=true></body>"></iframe></div>`, complete:false},
    {body:`<div class="blankItemInp"><div class="InpDIV" hidden>占位</div><iframe id="ueditor_0" srcdoc="<body contenteditable=false><p>只读</p></body>"></iframe></div>`, complete:true},
  ];
  for (const {body,complete} of cases) {
    await page.setContent(sheet(body));
    const cached = await collect(page);
    assert.equal(cached.complete, complete);
    assert.equal(cached.writable, false);
    await assert.rejects(quiz(page, {answers:{fingerprint:cached.fingerprint,answers:[['写入']]}}), {code:'MANUAL'});
    assert.equal(await page.evaluate(()=>window.changes), 0);
  }
});

test('混合卷采集、草稿、填写、重新采集用同一指纹和答案格式，重复核查零改动', async t => {
  const page = await fixture(t, mixed);
  const cached = await collect(page);
  const {fingerprint} = cached;
  assert.deepEqual(cached.issues, []);
  assert.equal(cached.writable, true);
  assert.equal((await quiz(page)).fingerprint, fingerprint);
  let saved;
  const ref = {courseId:'1:2',chapterId:'3'};
  const store = {home:'.', read:()=>({...ref,...cached}), write:(_,value)=>{ saved=value; }};
  draftQuiz(store, {...ref, fingerprint, answers});
  assert.deepEqual(saved.answers, answers);
  assert.equal(matchesAnswers(cached.questions, answers), false);
  const result = await quiz(page, {answers:saved});
  assert.equal(result.verified, true);
  assert.equal(result.submitted, false);
  assert.deepEqual(await page.locator('.textTarget').allInnerTexts(), ['蓝','青']);
  assert.equal(await page.locator('textarea').inputValue(), '第一行\n第二行');
  const current = await collect(page);
  assert.equal(current.fingerprint, fingerprint);
  assert.equal(matchesAnswers(current.questions, answers), true);
  assert.ok(!JSON.stringify(current).includes('第一行'));
  for (const i of [1,2]) {
    const reversed = answers.with(i, answers[i].toReversed());
    assert.equal(matchesAnswers(current.questions, reversed), false);
  }
  const changes = await page.evaluate(()=>window.changes);
  await quiz(page, {answers:saved});
  assert.deepEqual(await page.evaluate(()=>[window.changes,window.sent]), [changes,0]);
  await page.locator('textarea').evaluate(el=>el.value='');
  assert.equal(matchesAnswers((await collect(page)).questions, answers), false);
});

test('末题错误、越界、未知词、已有不同文本或标签一律在首题操作前停止', async t => {
  const page = await fixture(t, mixed);
  const {fingerprint,questions} = await quiz(page);
  for (const [i,picks] of [[1,['红']],[2,['蓝','青']],[3,['  ']],[3,['a','b']],[4,['A','A']]]) {
    assert.equal(validatePicks(questions[i],picks), false);
    await assert.rejects(quiz(page,{answers:{fingerprint,answers:answers.with(i,picks)}}), {code:'ARGS'});
  }
  for (const bad of ['12345','a\nb']) {
    await assert.rejects(quiz(page,{answers:{fingerprint,answers:answers.with(1,[bad,'绿'])}}), {code:'ARGS'});
  }
  await page.locator('textarea').evaluate(el=>el.value='保留');
  await assert.rejects(quiz(page,{answers:{fingerprint,answers}}), {code:'MANUAL'});
  assert.equal(await page.locator('textarea').inputValue(), '保留');
  await page.locator('textarea').evaluate(el=>el.value='');
  await page.locator('.textTarget').first().evaluate(el=>{ el.dataset.chooseName='C'; el.innerText='青'; });
  await assert.rejects(quiz(page,{answers:{fingerprint,answers}}), {code:'MANUAL'});
  await page.locator('.textTarget').first().evaluate(el=>el.innerText='冲突');
  assert.equal((await collect(page)).writable, false);
  await assert.rejects(quiz(page,{answers:{fingerprint,answers}}), {code:'MANUAL'});
  assert.equal(await page.evaluate(()=>window.changes), 0);
});

test('简答支持可编辑区及同源编辑器，内容按纯文本写入，保留已有相同答案', async t => {
  const page = await fixture(t, `<div class="TiMu"><h3>简答题 甲</h3><div contenteditable="true"><br></div></div>
    <div class="TiMu"><h3>简答题 乙</h3><iframe id="ueditor_1" srcdoc="<body contenteditable=true><p><br></p></body>"></iframe></div>
    ${short.replace('<textarea>','<textarea oninput="window.rewritten=true">原文')}`);
  const {fingerprint} = await quiz(page);
  const picks = [['<b>甲</b>'],['乙'],['原文']];
  const result = await quiz(page,{answers:{fingerprint,answers:picks}});
  assert.equal(matchesAnswers(result.questions,picks), true);
  assert.equal(await page.locator('b').count(), 0);
  assert.equal(await page.frames()[1].locator('body').innerText(), '乙');
  assert.equal(await page.evaluate(()=>window.rewritten), undefined);
  assert.equal((await collect(page)).fingerprint, fingerprint);
});

test('聚焦时才恢复的简答内容也不得被覆盖', async t => {
  const page = await fixture(t, short.replace('<textarea>',`<textarea onfocus="this.value='刚恢复的内容'">`));
  const {fingerprint} = await quiz(page);
  await assert.rejects(quiz(page,{answers:{fingerprint,answers:[['替换内容']]}}), {code:'MANUAL'});
  assert.equal(await page.locator('textarea').inputValue(), '刚恢复的内容');
  assert.equal(await page.evaluate(()=>window.changes), 0);
});

test('选词点击未生效或填到别的空不再继续', async t => {
  for (const action of ['',`document.querySelectorAll('.textTarget')[1].dataset.chooseName='A';
      document.querySelectorAll('.textTarget')[1].innerText='蓝'`]) {
    const page = await fixture(t, words + short);
    await page.locator('.blanksBox').evaluate((el,code)=>el.setAttribute('onclick',code), action);
    const {fingerprint} = await quiz(page);
    await assert.rejects(quiz(page,{answers:{fingerprint,answers:[['A','C'],['后续']]}}), {code:'MANUAL'});
    assert.deepEqual(await page.evaluate(()=>[window.changes,window.sent]), [2,0]);
    assert.equal(await page.locator('textarea').inputValue(), '');
  }
});

test('未支持、计时、只读、隐藏、题量残缺及具有提交行为的控件均不操作', async t => {
  for (const extra of [short.replace('简答题','编程题'), short.replace('textarea>','textarea readonly>'),
    short.replace('textarea>','textarea hidden>'), '<header>期末考试</header>', '<div id="timer">01:20</div>',
    '<div class="TiMu"><h3>填空题 ___ 和 ___</h3><input></div>',
    words.replace('<span data-choose-name="C">青</span>','<button type="submit" data-choose-name="C">青</button>')]) {
    const page = await fixture(t, fill+extra);
    await assert.rejects(quiz(page), {code:'MANUAL'});
    assert.equal(await page.evaluate(()=>window.changes), 0);
  }
});

test('首空输入后控件被同形替换、题干变化或其它空被写入，停止后续操作', async t => {
  for (const change of ['next.replaceWith(next.cloneNode())', 'next.value="预填"', 'document.querySelector("h3").innerText="填空题 新"']) {
    const page = await fixture(t, fill+short);
    const {fingerprint} = await quiz(page);
    await page.locator('input').first().evaluate((el, code)=>el.setAttribute('oninput',`const next=this.nextElementSibling;${code}`), change);
    await assert.rejects(quiz(page,{answers:{fingerprint,answers:[['红','蓝'],['后续']]}}), {code:'MANUAL'});
    assert.equal(await page.locator('input').first().inputValue(), '红');
    assert.notEqual(await page.locator('input').last().inputValue(), '蓝');
    assert.equal(await page.locator('textarea').inputValue(), '');
  }
});
