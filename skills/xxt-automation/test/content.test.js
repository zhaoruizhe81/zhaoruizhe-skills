import { after, before, test } from 'node:test';
import assert from 'node:assert/strict';
import { chromium } from 'playwright';
import { inspectContent } from '../src/content.js';

let browser;
before(async () => { browser = await chromium.launch(); });
after(() => browser?.close());

async function fixture(t, html, routes = {}) {
  const context = await browser.newContext({ serviceWorkers: 'block' });
  t.after(() => context.close());
  const requests = [];
  await context.route('**/*', route => {
    const url = new URL(route.request().url());
    requests.push(url.href);
    const body = routes[url.pathname];
    return body == null ? route.abort() : route.fulfill({ contentType: 'text/html; charset=utf-8', body });
  });
  const page = await context.newPage();
  await page.setContent(`<base href="https://lesson.invalid/course/">${html}`);
  requests.length = 0;
  return { page, requests };
}

test('已展示的投票按互动记录，不点击控件，也不把正文或隐藏问卷算成活动', async t => {
  const {page}=await fixture(t, `<article>问卷设计与投票统计</article>
    <div hidden class="ans-questionnaire">隐藏问卷</div>
    <section data-task-type="vote"><button onclick="window.voted=true">提交选择</button></section>`);
  assert.deepEqual((await inspectContent(page)).map(i=>i.type).sort(),['article','interaction']);
  assert.equal(await page.evaluate(()=>window.voted),undefined);
});

test('空白、未知、目录及纯媒体没有可提取任务', async t => {
  const { page } = await fixture(t, '');
  assert.deepEqual(await inspectContent(page), []);
  await page.setContent(`<aside><p>章节测验</p><article>图文</article></aside>
    <div class="catalog_list"><div class="questionLi">假题目</div></div>
    <div class="ans-cc"><div class="nullpage"><dl><dd>暂无内容</dd></dl></div></div>
    <nav><a href="https://other.invalid/">考试</a></nav>
    <div>未知组件</div><video controls></video><audio controls></audio>
    <iframe srcdoc="<video></video><p>播放器加载中</p>"></iframe>`);
  assert.deepEqual(await inspectContent(page), []);
});

test('混合任务按块拆分，测验在章节内唯一，题目和讨论互不串入', async t => {
  const { page } = await fixture(t, `<main>
    <video></video><article><h2>图文导读</h2><p>阅读示例</p></article>
    <section><h3>讨论主题：测量误差</h3><p>如何取样？</p></section>
    <section><h3>课后作业</h3><div class="questionLi">提交推导过程</div></section>
    <section><h3>实验一</h3><p>记录读数</p></section>
    <section><h3>期末考试</h3><div class="TiMu">试题</div></section>
    <div class="quiz"><h3>章节测验</h3><div class="TiMu">选择正确答案</div></div>
    <iframe srcdoc="<div class=questionLi>题目</div>"></iframe>
    <section><h3>外部链接</h3><a href="https://outside.invalid/guide?q=s">查阅手册</a></section>
  </main>`);
  const items = await inspectContent(page);
  assert.deepEqual(items.map(row => row.type).sort(), ['article','discussion','exam','experiment','external','homework','quiz']);
  for (const row of items) {
    assert.deepEqual(Object.keys(row).sort(), ['key','links','text','title','type']);
    assert.ok(typeof row.key === 'string' && row.key.length);
  }
  const topic = items.find(row => row.type === 'discussion');
  assert.equal(topic.title, '讨论主题：测量误差');
  assert.match(topic.text, /如何取样/);
  assert.doesNotMatch(topic.text, /试题|记录读数/);
  assert.equal(items.find(row => row.type === 'quiz').key, 'quiz');
  assert.match(items.find(row => row.type === 'quiz').text, /选择正确答案[\s\S]*题目/);
  assert.deepEqual(items.find(row => row.type === 'external').links, ['https://outside.invalid/guide']);
});

test('作业中的附件与题干都保留，嵌套小节沿用任务类型', async t => {
  const { page } = await fixture(t, `<div class="homework"><h2>第一周</h2>
    <section class="questionLi"><div class="rich-text">请完成图中练习</div></section>
    <a href="/assets/map.pdf?session=secret">查看图纸</a></div>
    <article><h2>阅读</h2><section><p>第一小节</p></section><section><p>第二小节</p></section></article>`);
  const rows = await inspectContent(page);
  assert.deepEqual(rows.map(row => row.type).sort(), ['article','homework','pdf']);
  const homework = rows.find(row => row.type === 'homework');
  assert.match(homework.text, /请完成图中练习/);
  assert.deepEqual(homework.links, ['https://lesson.invalid/assets/map.pdf']);
  assert.match(rows.find(row => row.type === 'article').text, /第一小节.*第二小节/);
});

test('PDF 与 PPT 提取嵌入元信息，相同文件去重，地址签名和 DOM 顺序变化不影响 key', async t => {
  const { page } = await fixture(t, `<section><h2>第一讲</h2><p>可读页内容</p>
    <embed type="application/pdf" src="file.pdf?token=secret#page=2" title="讲义"></section>
    <a href="file.pdf?token=other">重复文件</a>
    <object type="application/vnd.ms-powerpoint" data="slides.pptx?auth=secret" title="课件"></object>
    <iframe title="附录" src="https://files.invalid/second.pdf?key=secret"></iframe>`, {
    '/second.pdf': '<p>附录正文</p>',
  });
  const rows = await inspectContent(page);
  assert.deepEqual(rows.map(row => row.type).sort(), ['pdf','pdf','ppt']);
  const lecture = rows.find(row => row.title === '讲义');
  assert.deepEqual(lecture.links, ['https://lesson.invalid/course/file.pdf']);
  assert.match(lecture.text, /可读页内容/);
  assert.deepEqual(rows.find(row => row.title === '课件').links, ['https://lesson.invalid/course/slides.pptx']);
  assert.match(rows.find(row => row.title === '附录').text, /附录正文/);
  assert.doesNotMatch(JSON.stringify(rows), /secret|token|#page/);
  await page.evaluate(() => {
    document.querySelector('embed').src = 'file.pdf?token=new';
    document.body.prepend(document.querySelector('object'));
  });
  const keys = items => items.map(row => row.key).sort();
  assert.deepEqual(keys(await inspectContent(page)), keys(rows));
});

test('图文保留可见内容，清除登录信息、查询串、片段和非网页链接，检查无导航或提交', async t => {
  const { page, requests } = await fixture(t, `<article><h1>学习资料</h1>
    <div class="user-info">用户 secret</div><input value="secret"><textarea>secret</textarea>
    <span style="opacity:0">secret</span><p hidden>secret</p><div aria-hidden="true">secret</div>
    <p>账号：secret</p><p>token=secret</p>
    <a href="https://alice:secret@docs.invalid/path?q=secret#secret">https://docs.invalid/path?q=secret</a>
    <a href="https://docs.invalid/path#again">重复</a><a href="../guide?a=secret">相对路径</a>
    <a href="#secret">锚点</a><a href="javascript:void(0)">脚本</a><a href="mailto:secret">邮箱</a>
    <a href="https://passport2.chaoxing.com/login">登录入口</a>
    <form action="/submit"><button type="submit">提交</button></form>
    <p>${'正文'.repeat(5000)}</p></article>
    <script>window.actions = 0; document.onclick = document.onsubmit = () => ++window.actions;</script>`);
  const items = await inspectContent(page);
  assert.equal(items.length, 1);
  assert.deepEqual(items[0].links, ['https://docs.invalid/path', 'https://lesson.invalid/guide']);
  assert.doesNotMatch(JSON.stringify(items), /secret|alice|passport2/);
  assert.match(items[0].text, /正文/);
  assert.ok(items[0].text.length <= 4000);
  assert.deepEqual(requests, []);
  assert.equal(await page.evaluate(() => window.actions), 0);
});

test('可见跨域模块使用路径识别，隐藏父框架、侧栏子框架不参与', async t => {
  const { page } = await fixture(t, `<iframe style="opacity:0" srcdoc='<iframe srcdoc="请先登录"></iframe>'></iframe>
    <aside><iframe srcdoc="<article>噪声</article>"></iframe></aside>
    <div style="height:3000px"></div>
    <iframe src="https://modules.invalid/ananas/modules/insertbbs/index.html"></iframe>
    <iframe src="https://modules.invalid/ananas/modules/insertlink/index.html"></iframe>
    <iframe src="https://modules.invalid/ananas/modules/work/index.html"></iframe>
    <iframe src="https://modules.invalid/ananas/modules/ppt/index.html?token=secret"></iframe>`, {
    '/ananas/modules/insertbbs/index.html': '<h2>如何减少误差？</h2><p>讨论正文</p>',
    '/ananas/modules/insertlink/index.html': '<a href="https://example.invalid/a?token=secret">拓展材料</a>',
    '/ananas/modules/work/index.html': '章节练习',
    '/ananas/modules/ppt/index.html': '<h1>幻灯片标题</h1><p>第三页</p>',
  });
  const items = await inspectContent(page);
  assert.deepEqual(items.map(item => item.type).sort(), ['discussion','external','ppt','quiz']);
  assert.equal(items.find(item => item.type === 'discussion').title, '如何减少误差？');
  assert.doesNotMatch(JSON.stringify(items), /secret|噪声/);
});

test('任一可见验证优先于登录失效，移除验证后抛 AUTH', async t => {
  const { page } = await fixture(t, `<article>资料</article><iframe srcdoc="请重新登录"></iframe>
    <iframe srcdoc="<p>请完成安全验证</p>"></iframe>`);
  const items = await inspectContent(page);
  assert.deepEqual(items.map(row => row.type), ['verification']);
  assert.deepEqual(items[0].links, []);
  assert.equal(items[0].text, '');
  await page.evaluate(() => document.querySelector('iframe:last-of-type').remove());
  await assert.rejects(inspectContent(page), { code: 'AUTH' });
});
