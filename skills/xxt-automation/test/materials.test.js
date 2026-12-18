import { after, before, test } from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { mkdtemp, readFile, readdir, rm, symlink, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { chromium } from 'playwright';
import { downloadDocument, downloadMaterials } from '../src/materials.js';
import { inspectContent } from '../src/content.js';

let browser, server, origin;
const png = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';
before(async () => {
  browser = await chromium.launch({ channel: 'chromium', headless: true });
  server = createServer((req, res) => {
    const path = req.url.split('?')[0];
    if (path === '/') return res.writeHead(200, { 'Set-Cookie': 'id=local; HttpOnly' }).end('<body></body>');
    if (path === '/jump') return res.writeHead(302, { location: '/file?sign=SECRET' }).end();
    if (path === '/file' && req.headers.cookie === 'id=local') return res.end('local file');
    if (req.url === '/%E8%AF%BE.pdf?sign=SECRET' && req.headers.cookie === 'id=local') return res.end('%PDF-1.5');
    if (path === '/large') return res.writeHead(200, { 'content-length': 70000000 }).flushHeaders();
    if (path === '/login') return res.end('\ufeff <html><form>SECRET</form></html>');
    res.writeHead(403).end('denied');
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  origin = `http://127.0.0.1:${server.address().port}`;
});
after(async () => {
  server?.closeAllConnections();
  server?.close();
  await browser?.close();
});

async function fixture(t, body) {
  const dir = await mkdtemp(join(tmpdir(), 'xxt-materials-'));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const page = await browser.newPage();
  t.after(() => page.close());
  await page.goto(origin);
  await page.setContent(body);
  return { dir, page };
}

test('课件直链只从可见页面取签名，清单不保存签名，地址不匹配时不下载',async t=>{
  const {page,dir}=await fixture(t,`<iframe hidden srcdoc='<a href="/课.pdf?sign=OLD">旧版</a>'></iframe>
    <iframe srcdoc='<a href="/课.pdf?sign=SECRET">讲义</a>'></iframe>`);
  const docs=await inspectContent(page);
  assert.equal(docs.length,1);
  assert.equal(docs[0].type,'pdf');
  assert.deepEqual(await downloadDocument(page,dir,[origin+'/other.pdf']),[]);
  const [file]=await downloadDocument(page,dir,docs[0].links);
  assert.equal(file.name,'课.pdf');
  assert.equal(await readFile(file.path,'utf8'),'%PDF-1.5');
  assert.doesNotMatch(JSON.stringify({docs,file}),/SECRET|OLD/);
});

test('只取题干，保留题号，带 Cookie 跟随直链，跳过既有文件及符号链接', async t => {
  const { page, dir } = await fixture(t, `
    <div class=questionLi><img src="${png}"><div class=mark_name></div></div>
    <div class=questionLi><div class=mark_name><img src="${png}">
      <iframe class=attach-iframe srcdoc='<div class=attach>../../实验.zip<br>12 KB<br><a href="/jump?sign=SECRET">下载</a></div>
      <div class=attach>实验.zip<br><a download href="/file">取回</a></div>'></iframe></div></div>`);
  await writeFile(join(dir, '实验.zip'), 'old');
  await symlink('实验.zip', join(dir, '实验 (1).zip'));
  const files = await downloadMaterials(page, dir);
  assert.deepEqual(files.map(f => [f.question, f.kind, f.name]), [
    [2, 'image', '第2题-图1.png'], [2, 'attachment', '实验 (2).zip'], [2, 'attachment', '实验 (3).zip'],
  ]);
  assert.deepEqual(await readFile(files[0].path), Buffer.from(png.split(',')[1], 'base64'));
  assert.equal(await readFile(join(dir, '实验.zip'), 'utf8'), 'old');
  for (const file of files.slice(1)) {
    assert.equal(file.path, join(dir, file.name));
    assert.equal(await readFile(file.path, 'utf8'), 'local file');
  }
  assert.doesNotMatch(JSON.stringify(files), /SECRET|https?:/);
});

test('拒收伪登录页、超限响应和 HTTP 错误，隐藏签名并继续下载', async t => {
  const { page, dir } = await fixture(t, `<div class=questionLi><div class=mark_name>
    <iframe class=attach-iframe srcdoc='${['login', 'large', 'missing', 'file'].map(path =>
      `<div class=attach>https://example.invalid/${path}?sign=SECRET<br><a href="/${path}?sign=SECRET">下载</a></div>`).join('')}'></iframe>
    </div></div>`);
  const files = await downloadMaterials(page, dir);
  assert.match(files[0].error, /HTML/);
  assert.match(files[1].error, /64 MiB/);
  assert.match(files[2].error, /403/);
  assert.deepEqual(await readdir(dir), ['附件.bin']);
  assert.equal(await readFile(files[3].path, 'utf8'), 'local file');
  assert.doesNotMatch(JSON.stringify(files), /SECRET|https?:/);
});

test('整行点击经父页触发 download，过期预览无响应时继续下一行', async t => {
  const { page, dir } = await fixture(t, `<script>
    window.clicks = [];
    onmessage = e => {
      clicks.push(e.data);
      if (e.data === '过期') return;
      const a = document.createElement('a');
      a.download = 'SECRET.txt';
      a.href = URL.createObjectURL(new Blob(['test']));
      a.click();
    };
  </script><div class=questionLi><div class=mark_name>
    <iframe class=attach-iframe filename="备用.txt" srcdoc='${['过期', '资料.txt'].map(name =>
      `<div class=attach onclick="parent.postMessage(this.firstChild.innerText)"><div class=dataName>${name}</div><div class=dataSize>4 B</div></div>`).join('')}'></iframe>
    </div></div>`);
  const files = await downloadMaterials(page, dir);
  assert.deepEqual(await page.evaluate(() => clicks), ['过期', '资料.txt']);
  assert.match(files[0].error, /未收到下载事件/);
  assert.equal(files[1].name, '资料.txt');
  assert.equal(await readFile(files[1].path, 'utf8'), 'test');
  assert.doesNotMatch(JSON.stringify(files), /SECRET|blob:/);
});

test('图片标题不误判为登录页，纯下载控件回退到 iframe 文件名', async t => {
  const svg = '<svg xmlns="http://www.w3.org/2000/svg"><title>示意图</title></svg>';
  const { page, dir } = await fixture(t, `<div class=questionLi><div class=mark_name>
    <img src="data:image/svg+xml,${encodeURIComponent(svg)}">
    <iframe class=attach-iframe filename="参考资料.txt" srcdoc='<div class=attach><a href="/file">下载</a></div>'></iframe>
    </div></div>`);
  const files = await downloadMaterials(page, dir);
  assert.equal(await readFile(files[0].path, 'utf8'), svg);
  assert.equal(files[1].name, '参考资料.txt');
});

test('线上页逐跳校验可信域，旧 HTTP 题图升级，内网和伪造域在发请求前拦截', async t => {
  const { page, dir } = await fixture(t, '');
  const blocked = [origin + '/file', 'https://[::1]/', 'https://10.0.0.1/',
    'https://chaoxing.com.example.org/', 'https://fakechaoxing.cn/',
    'https://chaoxing.com@127.0.0.1/', 'https://cdn.cxstar.com:8443/',
    'data:text/plain,SECRET', 'file:///SECRET'];
  const body = `<div class=questionLi><div class=mark_name>
    ${blocked.map(url => `<img data-src="${url}">`).join('')}
    <img data-src="http://p.897new.com/pic"><img data-src="https://ananas.chaoxing.com/jump">
    <iframe class=attach-iframe srcdoc='<div class=attach>资料.zip<br><a href="http://chaoxing.cn/file">下载</a></div>
      <div class=attach>文件.zip<br><a href="${png}">下载</a></div>'></iframe>
    </div></div>`;
  await page.route('**/*', route => route.fulfill({ contentType: 'text/html; charset=utf-8', body }));
  await page.goto('https://mooc.chaoxing.com/work');
  const requests = [];
  t.mock.method(globalThis, 'fetch', async url => {
    requests.push(url.href);
    if (url.pathname === '/jump') return Response.redirect(`${origin}/file?sign=SECRET`);
    if (url.pathname === '/pic') return Response.redirect('https://img.chaoxing.com.cn/ok');
    return new Response(Buffer.from(png.split(',')[1], 'base64'), { headers: { 'Content-Type': 'image/png' } });
  });
  const files = await downloadMaterials(page, dir);
  assert.deepEqual(requests, ['https://p.897new.com/pic', 'https://img.chaoxing.com.cn/ok', 'https://ananas.chaoxing.com/jump']);
  assert.equal(files.length, blocked.length + 4);
  assert.ok(files[blocked.length].path);
  for (const file of files.filter(f => !f.path)) assert.match(file.error, /可信/);
  assert.doesNotMatch(JSON.stringify(files), /SECRET|https?:/);
});

test('本地模拟页只允许同源回环地址', async t => {
  const { page, dir } = await fixture(t, `<div class=questionLi><div class=mark_name>
    <img data-src="http://127.0.0.1:1/test"><img data-src="http://localhost:${server.address().port}/file">
    </div></div>`);
  const request = t.mock.method(globalThis, 'fetch', () => { throw new Error('请求越界'); });
  const files = await downloadMaterials(page, dir);
  assert.equal(request.mock.callCount(), 0);
  assert.equal(files.length, 2);
  for (const file of files) assert.match(file.error, /可信/);
});
