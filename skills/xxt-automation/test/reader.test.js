import { after, before, test } from 'node:test';
import assert from 'node:assert/strict';
import { chromium } from 'playwright';
import { inspectReader, readOnline } from '../src/reader.js';

let browser;
before(async () => { browser = await chromium.launch(); });
after(() => browser?.close());

const fast = {intervalMs:10,stallMs:500,maxSteps:20};
async function fixture(t, html) {
  const context = await browser.newContext({offline:true,serviceWorkers:'block',viewport:{width:640,height:320}});
  t.after(() => context.close());
  const page = await context.newPage();
  const requests = [];
  page.on('request', r => requests.push(r.url()));
  t.after(() => assert.deepEqual(requests, []));
  await page.setContent(`<!doctype html><style>body{margin:0}</style>${html}`);
  return page.mainFrame();
}

test('PPT 只点阅读器内可见下一页，等页码变化，末页停留后返回位置', async t => {
  const frame = await fixture(t, `<button>下一页</button><div class="ppt-reader">
    <div style="opacity:0"><span>4/4</span><button>下一页</button></div>
    <span id="counter">第 1 页，共 3 页</span><button id="turn" title="下一页">›</button>
    <button>下一章</button><button>完成阅读</button></div>
    <script>
      window.events = [];
      document.onclick = e => events.push([e.target.id,e.isTrusted]);
      let n = 1;
      turn.onclick = () => setTimeout(() => counter.textContent = '第 ' + (++n) + ' 页，共 3 页', 60);
    </script>`);
  assert.equal(await inspectReader(frame,'pdf'), null);
  const start = await inspectReader(frame,'ppt');
  assert.equal(start.mode,'pages');
  assert.equal(start.page,1);
  assert.equal(start.total,3);
  assert.equal(start.atEnd,false);
  assert.deepEqual(await frame.evaluate(() => events), []);
  const seen = [];
  const result = await readOnline(frame,'ppt',{...fast,progress(s) { seen.push(s.page); s.page = 99; }});
  assert.deepEqual(seen,[1,2,3]);
  assert.equal(result.atEnd,true);
  assert.equal(result.reason,'end');
  assert.equal(result.progress,1);
  assert.equal(result.page,3);
  assert.equal('done' in result || 'completed' in result || 'confirmed' in result,false);
  assert.deepEqual(await frame.evaluate(() => events), [['turn',true],['turn',true]]);
});

test('PDF.js 读取当前页输入框与可见总页数，沿用初始页，不填写也不跳页', async t => {
  const frame = await fixture(t, `<div id="outerContainer"><button onclick="window.outside=true">下一页</button><div id="toolbarViewer">
    <input id="pageNumber" value="2"><span id="numPages">of 4</span>
    <button id="next" class="toolbarButton" title="Next Page">Next</button></div>
    <div id="viewerContainer"><div id="viewer" class="pdfViewer">讲义</div></div></div>
    <script>pageNumber.oninput = () => window.edited = true; next.onclick = () => ++pageNumber.value;</script>`);
  const seen = [];
  const result = await readOnline(frame,'pdf',{...fast,progress:s => seen.push(s.page)});
  assert.deepEqual(seen,[2,3,4]);
  assert.equal(result.total,4);
  assert.equal(result.atEnd,true);
  assert.equal(await frame.evaluate(() => !!(window.edited || window.outside)),false);
});

test('连续 PDF 按视口滚动，看到最后一页仍要滚至页底，不点工具栏或后续任务', async t => {
  const frame = await fixture(t, `<div id="viewerContainer" style="height:120px;overflow:auto">
    <div class="pdfViewer">${[1,2,3].map(i=>`<div class="page" data-page-number="${i}" style="height:210px">第 ${i} 页</div>`).join('')}</div>
    </div><button onclick="window.clicked=true">下一页</button><div style="height:2000px">测验</div>`);
  const seen = [];
  const result = await readOnline(frame,'pdf',{...fast,progress:s => seen.push(s)});
  assert.equal(result.mode,'scroll');
  assert.equal(result.atEnd,true);
  assert.equal(result.scrollTop,510);
  assert.equal(result.total,3);
  assert.deepEqual([...new Set(seen.map(s => s.page))],[1,2,3]);
  assert.ok(seen.some(s => s.page === 3 && !s.atEnd));
  for (const [i,s] of seen.entries()) if (i) {
    assert.ok(s.scrollTop > seen[i-1].scrollTop && s.scrollTop - seen[i-1].scrollTop < 120);
    assert.ok(s.progress > seen[i-1].progress);
  }
  assert.deepEqual(await frame.evaluate(() => [scrollY,!!window.clicked]),[0,false]);
});

test('panView 的 13 张图片按容器顺序滚动，外层模块、隐藏预览和底部控件均不参与', async t => {
  const host = await fixture(t, `<div class="docContainer doc-viewer"><div id="img" class="imglook">
    <iframe id="panView" width="844" height="546"></iframe><iframe id="wpsView" hidden></iframe>
    </div><button>下一页</button></div><script>window.clicks=0;document.onclick=()=>++clicks</script>`);
  const [pan,wps] = host.childFrames();
  await wps.setContent('<div class="reader"><span>1/2</span></div>');
  await pan.setContent(`<!doctype html><style>body,ul{margin:0;padding:0}li{height:654px}li:last-child{height:655px}
    .preview-dialog__footer{position:fixed;bottom:0}</style><div class="fileBox"><ul>
    ${Array.from({length:13},(_,i)=>`<li><img width="800" height="620"><span class="pageNum">${i+1}</span></li>`).join('')}
    </ul></div><div class="preview-dialog__footer"><button>缩放</button><button>下一页</button></div>
    <script>document.onclick=()=>++parent.clicks</script>`);
  assert.equal(await inspectReader(host,'pdf'),null);
  assert.equal(await inspectReader(wps,'pdf'),null);
  const seen = [];
  const result = await readOnline(pan,'pdf',{...fast,progress:s => seen.push(s)});
  assert.equal(result.mode,'scroll');
  assert.equal(result.total,13);
  assert.equal(result.atEnd,true);
  assert.equal(result.scrollTop,8503-546);
  assert.deepEqual([...new Set(seen.map(s => s.page))],Array.from({length:13},(_,i)=>i+1));
  assert.deepEqual(await host.evaluate(() => [scrollY,clicks]),[0,0]);
});

test('隔离源 panView 的 40 页 PPT 继续滚过图片下沿至文档页尾，混合视频所在外层保持原位', async t => {
  const preview = `<!doctype html><style>body,ul{margin:0;padding:0}li{height:494px}footer{height:820px}</style>
    <div class="fileBox"><ul>${Array.from({length:40},(_,i) =>
      `<li><img width="420" height="450"><span class="pageNum">${i+1}</span></li>`).join('')}</ul></div>
    <footer class="preview-dialog__footer"><button>缩放</button></footer>`;
  const host = await fixture(t, `<iframe id="panView" sandbox="allow-scripts" width="550" height="556" srcdoc='${preview}'></iframe>
    <video controls></video><article style="height:1500px">下一任务</article>`);
  const [pan] = host.childFrames();
  assert.equal(await host.evaluate(() => document.querySelector('iframe').contentDocument),null);
  const seen = [];
  const result = await readOnline(pan,'ppt',{...fast,maxSteps:55,progress:s => seen.push(s)});
  assert.equal(result.reason,'end');
  assert.equal(result.scrollTop,19204+820);
  assert.equal(result.scrollTop,await pan.evaluate(() => document.documentElement.scrollHeight-document.documentElement.clientHeight));
  assert.deepEqual([...new Set(seen.map(s => s.page))],Array.from({length:40},(_,i) => i+1));
  assert.ok(seen.some(s => s.scrollTop >= 19204 && !s.atEnd));
  assert.deepEqual(await host.evaluate(() => [scrollY,document.querySelector('video').paused]),[0,true]);
});

test('同源 panView 复核动态增长的页尾，普通图片任务停在正文下沿', async t => {
  const host = await fixture(t, '<iframe id="panView" height="320"></iframe>');
  const [pan] = host.childFrames();
  const html = `<!doctype html><style>body,ul{margin:0;padding:0}li{height:480px}</style>
    <div class="fileBox"><ul><li><img width="180" height="420"><span class="pageNum">1</span></li></ul></div>
    <footer style="height:100px">尾部</footer>`;
  await pan.setContent(html);
  let expanded;
  const result = await readOnline(pan,'pdf',{...fast,progress(s) {
    if (s.atEnd) expanded ??= pan.evaluate(() => document.querySelector('footer').style.height = '500px');
  }});
  await expanded;
  assert.equal(result.scrollTop,660);
  assert.equal(result.reason,'end');
  await host.setContent(html + '<article style="height:1000px">外部正文</article>');
  assert.equal((await readOnline(host,'pdf',fast)).scrollTop,160);
});

test('末图加载中不报到底，加载成功后重新测量，失败和超时返回明确原因', async t => {
  const context = await browser.newContext({offline:true,serviceWorkers:'block'});
  t.after(() => context.close());
  const page = await context.newPage();
  await page.setContent('<iframe id="panView" width="420" height="320"></iframe>');
  const [pan] = page.mainFrame().childFrames();
  await pan.setContent(`<!doctype html><style>body,ul{margin:0;padding:0}img{display:block;min-height:60px}</style>
    <div class="fileBox"><ul><li><img width="120"><span class="pageNum">1</span></li></ul></div>`);
  async function startImage(name) {
    const request = Promise.withResolvers();
    await context.route(`https://fixture.invalid/${name}`,request.resolve);
    await pan.evaluate(name => { document.querySelector('img').src = 'https://fixture.invalid/' + name; },name);
    return request.promise;
  }
  const slide = await startImage('slide');
  const seen = [];
  let response;
  const result = await readOnline(pan,'ppt',{...fast,stallMs:2000,progress(s) {
    seen.push(s);
    response ??= slide.fulfill({contentType:'image/svg+xml',
      body:'<svg xmlns="http://www.w3.org/2000/svg" width="120" height="540"/>'});
  }});
  await response;
  assert.equal(seen[0].lastImage,'loading');
  assert.equal(seen[0].atEnd,false);
  assert.equal(seen[0].scrollMax,0);
  assert.equal(result.lastImage,'loaded');
  assert.equal(result.atEnd,true);
  assert.ok(result.scrollTop >= 220);
  const lost = await startImage('lost');
  const timeout = await readOnline(pan,'pdf',{...fast,stallMs:80});
  assert.equal(timeout.atEnd,false);
  assert.equal(timeout.reason,'image-timeout');
  const failed = page.waitForEvent('requestfailed');
  await lost.abort();
  await failed;
  const broken = await readOnline(pan,'pdf',fast);
  assert.equal(broken.reason,'image-failed');
  assert.equal(broken.atEnd,false);
  assert.equal((await inspectReader(pan,'pdf')).atEnd,false);
});

test('单页 PPT 图片预览可识别，普通文件列表和缺页码的混合列表不作为阅读器', async t => {
  const frame = await fixture(t, `<div class="fileBox"><ul><li><img width="180" height="90"><span class="pageNum">1/1</span></li></ul></div>`);
  const result = await readOnline(frame,'ppt',fast);
  assert.equal(result.page,1);
  assert.equal(result.total,1);
  assert.equal(result.atEnd,true);
  assert.equal(result.reason,'end');
  await frame.evaluate(() => document.querySelector('ul').insertAdjacentHTML('beforeend','<li><img width="300" height="500">附件</li>'));
  assert.equal(await inspectReader(frame,'ppt'),null);
  await frame.evaluate(() => document.querySelector('li').remove());
  assert.equal(await inspectReader(frame,'pdf'),null);
});

test('连续预览的短末页与前页同时可见时能识别页底', async t => {
  const frame = await fixture(t, `<div class="pdfViewer" style="height:200px;overflow:auto">
    <div class="page" style="height:370px">第一页</div><div class="page" style="height:40px">附注</div></div>`);
  const result = await readOnline(frame,'pdf',fast);
  assert.equal(result.page,2);
  assert.equal(result.total,2);
  assert.equal(result.atEnd,true);
  assert.equal(result.scrollTop,210);
});

test('图文共用页面滚动条时止于正文下沿，末次停留复核懒加载内容', async t => {
  const frame = await fixture(t, `<aside><article>噪声</article></aside>
    <article id="story" style="height:790px">图文正文<button onclick="window.clicked=true">下一页</button></article>
    <footer style="height:1000px">下一任务</footer>`);
  const seen = [];
  let expanded;
  const result = await readOnline(frame,'article',{...fast,intervalMs:50,progress:s => {
    seen.push(s);
    if (s.atEnd) expanded ??= frame.evaluate(() => story.style.height = '1100px');
  }});
  await expanded;
  assert.equal(result.atEnd,true);
  assert.equal(result.page,null);
  assert.equal(result.total,null);
  assert.equal(seen.filter(s => s.atEnd).length,2);
  assert.deepEqual(await frame.evaluate(() => [document.querySelector('footer').getBoundingClientRect().top,!!window.clicked]),[320,false]);
});

test('无阅读证据、隐藏宿主、侧栏、多个阅读器、混杂页码均不选取', async t => {
  const frame = await fixture(t, `<aside><iframe srcdoc="<article>图文</article>"></iframe></aside>
    <iframe style="opacity:0" srcdoc="<div class=reader><span>1/2</span></div>"></iframe>
    <div>1/3</div><button>下一页</button><div style="height:1000px"></div>`);
  assert.equal(await inspectReader(frame.childFrames()[0],'article'),null);
  assert.equal(await inspectReader(frame.childFrames()[1],'pdf'),null);
  assert.equal(await inspectReader(frame,'pdf'),null);
  assert.deepEqual(await readOnline(frame,'ppt',fast),{atEnd:false,reason:'unsupported'});
  assert.equal(await frame.evaluate(() => scrollY),0);
  await frame.setContent('<div class="reader"><span>1/2</span></div><div class="reader"><span>1/2</span></div>');
  assert.equal(await inspectReader(frame,'pdf'),null);
  await frame.setContent('<div class="reader"><span>1/3</span><span>2/3</span></div>');
  assert.equal(await inspectReader(frame,'pdf'),null);
  await frame.setContent('<article style="height:60px;overflow:hidden"><div style="height:600px">受限预览</div></article>');
  assert.equal(await inspectReader(frame,'article'),null);
});

test('链接、提交、禁用、歧义以及非阅读器控件均不点击，未到末页不报到底', async t => {
  const frame = await fixture(t, '');
  for (const html of ['<a href="https://other.invalid/">下一页</a>','<form><button>下一页</button></form>',
    '<a href="https://other.invalid/"><span title="下一页">›</span></a>',
    '<button disabled>下一页</button>','<button aria-disabled="true">下一页</button>',
    '<button>下一页</button><button>下一页</button>','<button title="下一页">提交</button>',
    '<div class="quiz"><button>下一页</button></div>']) {
    await frame.setContent(`<div class="reader"><span>1 / 2</span>${html}</div><button>下一页</button>
      <script>window.clicks = 0; document.onclick = () => ++clicks;</script>`);
    const result = await readOnline(frame,'pdf',fast);
    assert.equal(result.atEnd,false,html);
    assert.equal(result.reason,'blocked',html);
    assert.equal(await frame.evaluate(() => clicks),0,html);
  }
});

test('翻页未响应只点一次，页码异常变化时不再动作', async t => {
  const frame = await fixture(t, `<div class="reader"><span id="counter">1/3</span>
    <button onclick="window.clicks++">下一页</button></div><script>window.clicks=0</script>`);
  const result = await readOnline(frame,'pdf',{...fast,stallMs:90});
  assert.equal(result.reason,'stalled');
  assert.equal(result.atEnd,false);
  assert.equal(await frame.evaluate(() => clicks),1);
  await frame.evaluate(() => document.querySelector('button').onclick = () => counter.textContent = '3/3');
  assert.equal((await readOnline(frame,'pdf',fast)).reason,'changed');
});

test('翻页后父页面出现验证或登录失效时先停止，隐藏提示不影响读取', async t => {
  for (const [prompt,code] of [['请拖动滑块','MANUAL'],['请重新登录','AUTH']]) {
    const host = await fixture(t, `<div hidden>请完成安全验证</div><iframe></iframe>`);
    const frame = host.childFrames()[0];
    await frame.setContent(`<div class="reader"><span id="counter">1/2</span>
      <button onclick="counter.textContent='2/2';parent.document.body.append('${prompt}')">下一页</button></div>`);
    const seen = [];
    await assert.rejects(readOnline(frame,'ppt',{...fast,progress:s => seen.push(s.page)}), error =>
      error.code === code && (code !== 'MANUAL' || error.verification.type === 'slider'));
    assert.deepEqual(seen,[1]);
  }
});

test('隔离上下文中模拟身份变更，下一步之前抛 AUTH', async t => {
  const frame = await fixture(t, '<article style="height:800px">正文</article>');
  const ctx = frame.page().context();
  const setUser = value => ctx.addCookies([{name:'_uid',value,domain:'.chaoxing.com',path:'/'}]);
  await setUser('101');
  let updated;
  await assert.rejects(readOnline(frame,'article',{...fast,intervalMs:80,progress() { updated = setUser('202'); }}),{code:'AUTH'});
  await updated;
  assert.equal(await frame.evaluate(() => scrollY),0);
});

test('进度回调同步取消、停留中取消和步数限制均中止后续动作', async t => {
  const frame = await fixture(t, '<article style="height:1500px">正文</article>');
  for (const wait of [0,20]) {
    const control = new AbortController();
    const reason = new Error('中止阅读');
    await assert.rejects(readOnline(frame,'article',{signal:control.signal,intervalMs:5000,progress() {
      if (wait) setTimeout(() => control.abort(reason),wait);
      else control.abort(reason);
    }}),error => error === reason);
    assert.equal(await frame.evaluate(() => scrollY),0);
  }
  const result = await readOnline(frame,'article',{...fast,maxSteps:1});
  assert.equal(result.reason,'limit');
  assert.equal(result.atEnd,false);
  assert.ok(result.scrollTop > 0 && result.scrollTop < 320);
});
