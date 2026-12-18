import { before, after, test } from 'node:test';
import assert from 'node:assert/strict';
import { chromium } from 'playwright';
import { quiz } from '../src/quiz.js';

let browser;
before(async () => { browser = await chromium.launch({ channel: 'chromium', headless: true }); });
after(() => browser?.close());

test('重开页面忽略时间戳和外层目录，章节变化使指纹失效', async t => {
  const page = await browser.newPage({offline:true});
  t.after(() => page.close());
  await page.route('**/*', route => route.fulfill({ contentType:'text/html; charset=utf-8',
    body: `<div class="chapter_item">期末考试</div><iframe srcdoc="${single.replaceAll('"','&quot;')}"></iframe>` }));
  async function read(query) {
    await page.goto('https://fixture.invalid/study?' + query);
    return (await quiz(page)).fingerprint;
  }
  const first = await read('courseId=1&knowledgeId=2&t=10');
  assert.equal(await read('t=20&knowledgeid=2&courseid=1'), first);
  assert.notEqual(await read('t=20&knowledgeid=3&courseid=1'), first);
});

const single = `<div class="TiMu"><div class="Zy_TItle">单选题 颜色</div>
  <label><input type=radio name=color>A. 红</label><label><input type=radio name=color checked>B. 蓝</label></div>`;
const multi = `<li class="questionLi"><div class="mark_name">多选题 数字</div>
  ${['一','二','三'].map((s,i) => `<label><input type=checkbox ${i ? '' : 'checked'}>${s}</label>`).join('')}</li>`;
const send = `<button onclick="window.sent++;document.querySelector('output').textContent='提交成功'">提交</button><output></output>`;
async function fixture(t, body = single + multi + send) {
  const page = await browser.newPage({offline:true});
  t.after(() => page.close());
  await page.setContent(`<iframe hidden srcdoc="请登录"></iframe><iframe></iframe>`);
  const frame = page.frames().at(-1);
  await frame.setContent(`<script>window.sent=window.clicks=0; document.onclick=()=>window.clicks++</script>${body}`);
  return { page, frame };
}

test('可见题目按顺序读取，修正预选，重复核对不再点击，显式提交仅一次', async t => {
  const { page, frame } = await fixture(t);
  const { fingerprint, questions } = await quiz(page);
  assert.deepEqual(questions[0].options, [{key:'A',text:'红'}, {key:'B',text:'蓝'}]);
  assert.deepEqual(questions.map(q => q.text), ['单选题 颜色','多选题 数字']);
  assert.equal(await frame.evaluate(() => window.clicks), 0);
  const answers = { fingerprint, answers: [['A'], ['C','B']] };
  const result = await quiz(page, { answers });
  assert.deepEqual(result.questions.map(q => q.selected), [['A'],['B','C']]);
  assert.equal(result.submitted, false);
  assert.deepEqual(await frame.evaluate(() => [window.sent, window.clicks]), [0,4]);
  assert.equal((await quiz(page, { answers, submit:true })).verified, true);
  await assert.rejects(quiz(page, { answers, submit:true }), { code:'MANUAL' });
  assert.deepEqual(await frame.evaluate(() => [window.sent, window.clicks]), [1,5]);
});

test('错误指纹、缺题、重复、越界和单选多答均零点击', async t => {
  const { page, frame } = await fixture(t);
  const { fingerprint } = await quiz(page);
  for (const answers of [[['A']], [['A'],[]], [['A'],['C','C']], [['A'],['D']], [['A','B'],['C']]])
    await assert.rejects(quiz(page, { answers: { fingerprint, answers } }), { code:'ARGS' });
  await frame.locator('.mark_name').evaluate(el => el.textContent = '多选题 已替换');
  await assert.rejects(quiz(page, { answers: { fingerprint, answers:[['A'],['B']] } }), { code:'ARGS' });
  assert.equal(await frame.evaluate(() => window.clicks), 0);
});

test('判断题自定义选项按选中样式回读，未响应的点击停止', async t => {
  const { page } = await fixture(t, `<div class=TiMu><h3>判断题 天空</h3><ul class=Zy_ulTop>
    <li onclick="this.classList.add('selected')">正确</li><li>错误</li></ul></div>`);
  const { fingerprint } = await quiz(page);
  const result = await quiz(page, { answers:{ fingerprint, answers:[['A']] } });
  assert.deepEqual(result.questions[0].selected, ['A']);
  await assert.rejects(quiz(page, { answers:{ fingerprint, answers:[['B']] } }), { code:'MANUAL' });
});

test('父页验证、登录、考试和限时提示阻止操作，未知控件停下', async t => {
  const { page, frame } = await fixture(t);
  await page.evaluate(() => document.body.prepend(document.createElement('header')));
  for (const text of ['请完成验证','请重新登录','期末考试','剩余时间 12:00']) {
    await page.locator('header').evaluate((el,s) => el.textContent=s, text);
    await assert.rejects(quiz(page), { code: text.includes('登录') ? 'AUTH' : 'MANUAL' });
  }
  await page.locator('header').evaluate(el => el.remove());
  await frame.setContent(single + '<div class=TiMu><textarea></textarea></div>');
  await assert.rejects(quiz(page), { code:'MANUAL' });
});

test('题干成功字样不作回执，提交失败不重试', async t => {
  const { page, frame } = await fixture(t, single.replace('单选题 颜色','提交成功') + send.replace('提交成功','提交失败'));
  const { fingerprint } = await quiz(page);
  await assert.rejects(quiz(page, { answers:{ fingerprint, answers:[['B']] }, submit:true }), { code:'MANUAL' });
  assert.equal(await frame.evaluate(() => window.sent), 1);
});

test('提交钩子只在全卷回读正确后等待一次，持久化失败时零提交',async t=>{
  const {page,frame}=await fixture(t);
  const {fingerprint}=await quiz(page);
  const answers={fingerprint,answers:[['A'],['B']]};
  let calls=0;
  const beforeSubmit=async()=>{
    calls++;
    assert.deepEqual((await quiz(page)).questions.map(q=>q.selected),answers.answers);
    assert.equal(await frame.evaluate(()=>window.sent),0);
  };
  await assert.rejects(quiz(page,{answers:{...answers,answers:[]},submit:true,beforeSubmit}),{code:'ARGS'});
  await quiz(page,{answers,beforeSubmit});
  assert.equal(calls,0);
  const error=Object.assign(new Error('写入失败'),{code:'EIO'});
  await assert.rejects(quiz(page,{answers,submit:true,beforeSubmit:async()=>{await beforeSubmit();throw error;}}),error);
  assert.equal(calls,1);
  assert.equal(await frame.evaluate(()=>window.sent),0);
  await quiz(page,{answers,submit:true,beforeSubmit});
  assert.equal(calls,2);
  assert.equal(await frame.evaluate(()=>window.sent),1);
});

test('同页多个可见测验容器禁止填答，即使答案来自旧单份也不触发钩子',async t=>{
  const {page,frame}=await fixture(t,`<div class="quiz">${single}${multi}</div>${send}`);
  const {fingerprint}=await quiz(page);
  await frame.setContent(`<div class="quiz">${single}</div><div class="quiz">${multi}</div>${send}`);
  await frame.evaluate(()=>{window.clicks=0;document.onclick=()=>window.clicks++;});
  let calls=0;
  const answers={fingerprint,answers:[['A'],['B']]};
  await assert.rejects(quiz(page,{answers,submit:true,beforeSubmit:()=>calls++}),{code:'MANUAL'});
  assert.equal(calls,0);
  assert.equal(await frame.evaluate(()=>window.clicks),0);
});

test('newTiMu 密文字体标记、独立字母与正文、单选判断及多选回读', async t => {
  const body = ['单选','多选','判断'].map((type,i) => `<div class="TiMu newTiMu">
    <div class="Zy_TItle"><div class="fontLabel"><span class="newZy_TItle">【${type}题】</span>题${i}</div></div>
    <ul class="Zy_ulTop">${(i === 2 ? ['对','错'] : ['A 字母','乙','丙','丁']).map((text,j) =>
      `<li class="font-cxsecret before-after" onclick="addChoice(this,'${i === 1 ? 'check_answer_dx' : 'check_answer'}')"><label><span class="num_option">${'ABCD'[j]}</span><a class="after">${text}</a></label></li>`
    ).join('')}</ul></div>`).join('');
  const { page, frame } = await fixture(t, `<script>function addChoice(li,cls){li.querySelector('span').classList.toggle(cls)}</script>${body}`);
  const { fingerprint, questions } = await quiz(page);
  assert.ok(questions.every(q => q.visual));
  assert.deepEqual(questions.map(q => q.type), ['single','multiple','judgment']);
  assert.deepEqual(questions[0].options[0], {key:'A',text:'A 字母'});
  assert.deepEqual(questions[2].options, [{key:'A',text:'对'},{key:'B',text:'错'}]);
  const answers = [['D'],['B','C'],['A']];
  await assert.rejects(quiz(page, { answers: { answers } }), { code:'ARGS' });
  assert.equal(await frame.evaluate(() => window.clicks), 0);
  const result = await quiz(page, { answers: { fingerprint, answers } });
  assert.deepEqual(result.questions.map(q => q.selected), answers);
  assert.equal((await quiz(page)).fingerprint, fingerprint);
});
