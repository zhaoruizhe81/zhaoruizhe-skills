import {before,after,test} from 'node:test';
import assert from 'node:assert/strict';
import {chromium} from 'playwright';
import {workList} from '../src/works.js';
import {readQuestion} from '../src/work-questions.js';
import {install} from '../src/detection.js';

let browser;
before(async()=>{browser=await chromium.launch({channel:'chromium'});});
after(()=>browser?.close());

const course={url:'https://mooc1.chaoxing.com/course',cid:'1',clz:'2'};
const row=(route,id,title)=>`<li data="/mooc-ans/mooc2/work/${route}?courseId=1&classId=2&workId=${id}">
  <div class="right-content"><p class="overHidden2">${title}</p><p class="status">未交</p></div></li>`;
async function list(t,first,second) {
  const page=await browser.newPage({offline:true});
  t.after(()=>page.close());
  await page.route('**/*',route=>{
    const path=new URL(route.request().url()).pathname;
    const body=path==='/course' ? `<a class="nav_content" href="/mooc2/work/list">作业</a>` :
      path==='/mooc2/work/list' ? first : second;
    return route.fulfill({contentType:'text/html; charset=utf-8',body});
  });
  return workList(page,course);
}

test('互评独占首页时继续翻页，同名作业按 ID 区分，末页禁用下一页',async t=>{
  const review=row('eval-list',1,'实验');
  const works=await list(t,`<div>1/3</div>${review}<a rel="next" href="/next/work/list">下一页</a>`,
    `<div>2/3</div>${row('dowork',1,'实验')}${row('view',2,'实验')}<button disabled>下一页</button>`);
  assert.deepEqual(works.map(w=>w.id),['1','2']);
  assert.ok(works.every(w=>w.title==='实验' && !('url' in w)));
});

test('只有互评时返回空数组，其他未知路由和伪造域仍报错',async t=>{
  const review=row('eval-list',1,'互评');
  assert.deepEqual(await list(t,'<div>1/1</div>'+review),[]);
  for (const html of [review.replace('eval-list','eval-unknown'),review.replace('/mooc-ans','https://example.org/mooc-ans')]) {
    await assert.rejects(list(t,html),{code:'STRUCTURE'});
  }
});

test('选词区与词库并列、空白占位、代码换行和暂存值逐空读取',async t=>{
  const page=await browser.newPage({offline:true});
  t.after(()=>page.close());
  await page.setContent(`<div class="questionLi"><h3 class="mark_name">选词填空</h3>
    <div class="fillBlanksChoose"><pre>x = <span class="textTarget"></span>;<br>  y = <span class="textTarget hasFill">false</span>;</pre></div>
    <div class="blanksBox"><span data-choose-name="A">true</span><span data-choose-name="B">false</span></div></div>`);
  await install(page);
  const read=()=>page.locator('.questionLi').evaluate(readQuestion,0);
  const q=await read();
  assert.equal(q.missing,false);
  assert.equal(q.stem,'x = 【空1】;\n  y = 【空2】;');
  assert.deepEqual(q.blanks.map(b=>b.selected),[null,'B']);
  assert.equal(q.answered,false);
  await page.locator('.textTarget').first().evaluate(el=>{el.innerText='false';el.dataset.chooseName='A';});
  assert.equal((await read()).answered,false);
  await page.locator('.blanksBox span').first().evaluate(el=>{el.dataset.chooseName='B';});
  assert.equal((await read()).missing,true);
});

test('纯答案核对区分已填写、缺项和不明控件，题干内示例控件不算答案',async t=>{
  const page=await browser.newPage({offline:true});
  t.after(()=>page.close());
  await page.setContent(['<textarea>文字</textarea>','<input value="A"><input value="">',
    '<input type=radio checked><input type=radio>','<div>未知内容</div>',
    '<div class="stem_answer"><span class="answerBg selected">甲</span></div><div class="stem_answer"><span class="answerBg">乙</span></div>',
    '<div class="stem_answer"><span class="answerBg selected">甲</span></div>'].map(html=>
    `<div class="questionLi"><h3 class="mark_name">题干<input value="示例"></h3>${html}</div>`).join(''));
  await install(page);
  const rows=await Promise.all((await page.locator('.questionLi').all()).map((q,i)=>q.evaluate(readQuestion,i)));
  assert.deepEqual(rows.map(q=>q.answered),[true,false,true,null,false,true]);
});
