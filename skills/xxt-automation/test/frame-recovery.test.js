import { before, after, test } from 'node:test';
import assert from 'node:assert/strict';
import { chromium } from 'playwright';
import { inspect, openChapter } from '../src/catalog.js';
import { signals } from '../src/detection.js';
import { inspectMedia, study } from '../src/lesson.js';

const adoption = 'frame.frameElement: Unable to adopt element handle from a different document';
let browser;
before(async () => { browser=await chromium.launch({channel:'chromium',headless:true}); });
after(() => browser?.close());

async function fixture(t, body='<iframe srcdoc="旧页面"></iframe>') {
  const page=await browser.newPage();
  t.after(()=>page.close());
  await page.route('**/*',route=>route.fulfill({contentType:'text/html; charset=utf-8',body}));
  await page.goto('https://fixture.invalid/course');
  return page;
}

test('跨文档句柄失效后重取整棵 frame 树，丢弃上一轮已读的部分数据',async t=>{
  const page=await fixture(t,'<p>旧目录</p><iframe srcdoc="已移除"></iframe>');
  const old=page.frames()[1];
  old.frameElement=async()=>{
    await page.evaluate(()=>new Promise(resolve=>{
      const fresh=document.createElement('iframe');
      fresh.onload=()=>resolve();
      fresh.srcdoc='新页面';
      document.body.replaceChildren('新目录',fresh);
    }));
    throw new Error(adoption);
  };
  const rows=await inspect(page,()=>document.body.innerText);
  assert.deepEqual(rows.map(r=>r.data),['新目录','新页面']);
  assert.notEqual(rows[1].frame,old);
});

test('持续变化的 iframe 不返回空清单或人工任务，读三次后交给重连',async t=>{
  const page=await fixture(t);
  for (const read of [signals,inspect,inspectMedia,study]) {
    let calls=0;
    page.frames()[1].frameElement=async()=>{
      calls++;
      throw new Error([adoption,'Execution context was destroyed','Frame has been detached'][calls-1]);
    };
    await assert.rejects(read(page),{retryable:true,message:/页面框架/});
    assert.equal(calls,3);
  }
});

test('同一批次有失效句柄时仍优先报告可见验证和过期登录',async t=>{
  const page=await fixture(t,'<iframe></iframe><p>请重新登录</p><div>请拖动滑块</div>');
  page.frames()[1].frameElement=async()=>{throw new Error(adoption);};
  assert.equal((await signals(page))[0].type,'slider');
  await assert.rejects(inspect(page),{code:'MANUAL'});
  await assert.rejects(inspectMedia(page),{code:'MANUAL'});
  const outcome=await study(page);
  assert.equal(outcome.reason,'verification');
  assert.equal(outcome.verification,true);
  await page.evaluate(()=>document.querySelector('div').remove());
  for (const read of [inspect,inspectMedia,study]) await assert.rejects(read(page),{code:'AUTH'});
});

test('带业务错误码的异常及其他读取错误保持原样，不触发重试',async t=>{
  const page=await fixture(t);
  for (const error of [Object.assign(new Error(adoption),{code:'AUTH'}),Object.assign(new Error(adoption),{code:'MANUAL'}),new Error('读取结构异常')]) {
    let calls=0;
    page.frames()[1].frameElement=async()=>{calls++;throw error;};
    for (const read of [inspect,study]) await assert.rejects(read(page),e=>e===error);
    assert.equal(calls,2);
  }
});

test('只读重试期间停止时原样抛出取消原因，不重取下一批',async t=>{
  const page=await fixture(t);
  const controller=new AbortController(), reason=new Error('用户停止');
  let calls=0;
  page.frames()[1].frameElement=async()=>{
    calls++;
    controller.abort(reason);
    throw new Error(adoption);
  };
  await assert.rejects(study(page,{signal:controller.signal}),e=>e===reason);
  assert.equal(calls,1);
});

test('打开章节后的只读检查可以重取，章节入口只点击一次',async t=>{
  const page=await fixture(t,`<button id="cur1" class="chapter_item" onclick="window.clicks++;location.hash='study'">章节</button>
    <script>window.clicks=0</script><iframe></iframe>`);
  const frame=page.frames()[1], original=frame.frameElement.bind(frame);
  let failed=false;
  frame.frameElement=async()=>{
    if (!failed && page.url().endsWith('#study')) {
      failed=true;
      throw new Error(adoption);
    }
    return original();
  };
  assert.equal(await openChapter(page,{}, {id:'1'}),page);
  assert.ok(failed);
  assert.equal(await page.evaluate(()=>window.clicks),1);
});

test('文档滚动前宿主句柄失效时重新识别页面，及时交还验证',async t=>{
  const page=await fixture(t);
  const frame=page.frames()[1];
  await page.route('**/modules/pdf/**',route=>route.fulfill({contentType:'text/html',body:'page'}));
  await frame.goto('https://fixture.invalid/modules/pdf/index.html');
  const original=frame.frameElement.bind(frame);
  let calls=0;
  frame.frameElement=async()=>{
    if (++calls===2) {
      await page.evaluate(()=>document.body.prepend('请完成人脸验证'));
      throw new Error(adoption);
    }
    return original();
  };
  assert.equal((await study(page)).reason,'verification');
});
