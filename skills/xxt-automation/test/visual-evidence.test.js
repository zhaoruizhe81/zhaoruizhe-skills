import {after, before, test} from 'node:test';
import assert from 'node:assert/strict';
import {chromium} from 'playwright';
import {captureRegion} from '../src/visual-evidence.js';

let browser;
before(async () => { browser = await chromium.launch({channel:'chromium'}); });
after(() => browser?.close());

async function fixture(t, body, options = {}) {
  const page = await browser.newPage({offline:true, viewport:{width:800, height:480}, ...options});
  t.after(() => page.close());
  await page.setContent(`<!doctype html><style>body {margin:0;font:16px/24px sans-serif}</style>${body}`);
  return page;
}

// 直接解码浏览器返回的 PNG，检查背景色、字形和边界，避免只验证 PNG 文件头。
async function pixels(page, png) {
  assert.ok(Buffer.isBuffer(png));
  assert.equal(png.subarray(0, 8).toString('hex'), '89504e470d0a1a0a');
  return page.evaluate(async encoded => {
    const bytes = Uint8Array.from(atob(encoded), ch => ch.charCodeAt(0));
    const bitmap = await createImageBitmap(new Blob([bytes], {type:'image/png'}));
    const {width, height} = bitmap;
    const ctx = new OffscreenCanvas(width, height).getContext('2d');
    ctx.drawImage(bitmap, 0, 0);
    const {data} = ctx.getImageData(0, 0, width, height);
    let ink = 0, outside = 0, green = 0, orange = 0;
    for (let i = 0; i < data.length; i += 4) {
      if (data[i] > 245 && data[i + 1] > 245 && data[i + 2] > 245) ink++;
      if (data[i] > 200 && data[i + 1] < 60) outside++;
      if (data[i] === 0 && data[i + 1] === 180 && data[i + 2] === 0) green++;
      if (data[i] === 255 && data[i + 1] === 160 && data[i + 2] === 0) orange++;
    }
    return {width, height, corner:[...data.slice(0, 4)], ink, outside, green, orange};
  }, png.toString('base64'));
}

test('滚动后精确截取目录行的真实像素，不含相邻身份信息，不点击或改造画面', async t => {
  const page = await fixture(t, `<style>body {background:red;height:2400px}</style>
    <nav style="height:1300px">账号 123456</nav>
    <div class="chapter_item" onclick="window.clicked=true" style="margin-left:35px;width:272px;height:44px;background:#176898;color:white">
      <span class="catalog_name">2.10 Test of Unit One</span><i class="catalog_state icon_yiwanc"></i></div>
    <input value="不要截取">`, {deviceScaleFactor:2});
  const original = await page.content();
  const shot = await pixels(page, await captureRegion(page.locator('.chapter_item'), {kind:'catalog'}));
  assert.deepEqual([shot.width, shot.height, shot.outside], [272, 44, 0]);
  assert.deepEqual(shot.corner, [23, 104, 152, 255]);
  assert.ok(shot.ink > 25);
  assert.equal(await page.evaluate(() => scrollY > 0 && !window.clicked), true);
  assert.equal(await page.content(), original);
});

test('分别保留卷头、标题与最终成绩、本次成绩、空提示及小状态', async t => {
  const page = await fixture(t, `<div class="newTestTitle">章节测验<span class="testTit_status" style="border-radius:12px;background:#fdf4df">待批阅</span></div>
    <div class="ceyan_name">Test of Unit One<p class="Finalresult">最终成绩<span><i>97.5</i>分</span></p></div>
    <div class="dividerCon"><div class="achievement">本次成绩 <b>94</b> 分</div></div>
    <div class="nullpage"><dl><dd>暂无内容</dd></dl></div><div class="questionLi">答案：A</div>`);
  for (const [kind, selector] of Object.entries({header:'.newTestTitle', title:'.ceyan_name', score:'.achievement', empty:'dd', status:'.testTit_status'})) {
    const png = await captureRegion(page.locator(selector), {kind});
    assert.ok(Buffer.isBuffer(png), kind);
    if (['score', 'empty', 'status'].includes(kind)) assert.ok(png.readUInt32BE(16) < 200);
  }
});

test('跨域 iframe 内外都可滚动，按主视口取像素，并拒绝父页的小块穿透式遮挡', async t => {
  const page = await fixture(t, '<div style="height:950px"></div><iframe style="margin-left:60px;border:3px solid red;width:400px;height:170px"></iframe>');
  await page.route('https://quiz.invalid/**', route => route.fulfill({contentType:'text/html;charset=utf-8', body:`<!doctype html>
    <body style="margin:0;background:red;height:1800px"><div style="height:900px"></div>
    <div class="newTestTitle" style="margin-left:20px;background:#195b74;color:white;width:301px;height:40px">章节测验 已完成</div></body>`}));
  await page.locator('iframe').evaluate(frame => { frame.src = 'https://quiz.invalid/test'; });
  const header = page.frameLocator('iframe').locator('.newTestTitle');
  await header.waitFor({timeout:3000});
  assert.equal(await page.locator('iframe').evaluate(el => el.contentDocument), null);
  const shot = await pixels(page, await captureRegion(header, {kind:'header'}));
  assert.deepEqual([shot.width, shot.height, shot.outside], [301, 40, 0]);
  assert.deepEqual(shot.corner, [25, 91, 116, 255]);
  assert.ok(shot.ink > 10);
  assert.ok(await page.evaluate(() => scrollY > 0));
  assert.ok(await header.evaluate(() => scrollY > 0));
  await page.evaluate(({x, y}) => {
    const cover = document.createElement('div');
    cover.style.cssText = `position:fixed;left:${x + 67}px;top:${y + 8}px;width:4px;height:4px;pointer-events:none;background:red`;
    document.body.append(cover);
  }, await header.boundingBox());
  assert.equal(await captureRegion(header, {kind:'header'}), null);
});

test('错误类型、重复、缺失、隐藏、裁切、脱离、超大和整页目标均无图', async t => {
  const page = await fixture(t, `<div class="chapter_item">第一章</div><div class="chapter_item">第二章</div>
    <div class="newTestTitle">待完成</div>`);
  assert.equal(await captureRegion(page.locator('.chapter_item'), {kind:'catalog'}), null);
  const header = page.locator('.newTestTitle');
  for (const kind of ['catalog', 'score', 'empty', 'other', 'toString', undefined]) {
    assert.equal(await captureRegion(header, {kind}), null);
  }
  assert.equal(await captureRegion(page.locator('body'), {kind:'header'}), null);
  for (const style of ['display:none', 'opacity:0', 'visibility:hidden', 'width:5px', 'height:1px', 'height:100vh',
    'width:2000px', 'position:fixed;left:-20px', 'clip-path:inset(20%)', 'filter:blur(5px)', 'color:transparent', 'color:white;background:white']) {
    await header.evaluate((el, value) => { el.style.cssText = value; }, style);
    assert.equal(await captureRegion(header, {kind:'header'}), null, style);
  }
  await page.setContent('<div style="overflow:hidden;height:14px"><div class="newTestTitle" style="height:38px">待完成</div></div>');
  assert.equal(await captureRegion(header, {kind:'header'}), null);
  await header.evaluate(el => el.remove());
  assert.equal(await captureRegion(header, {kind:'header'}), null);
});

test('图片、输入、身份、链接、水印、答案、弹层、导航和局部遮挡全部跳过', async t => {
  const page = await fixture(t, '');
  for (const part of ['<img alt="二维码">', '<svg width="30" height="30"></svg>', '<canvas></canvas>', '<input value="123">',
    '<span contenteditable>填写</span>', '<span class="userInfo">张三</span>', '<span class="watermark">张三</span>',
    '<span class="answer">B</span>', '<span style="position:fixed;inset:0;background:white"></span>',
    '学<span>号</span>：１２３４', '135 1234 5678', 't@example.org', 'https://example.org',
    'example.com/path', '答案：D', '<span role="dialog">提示</span>', '<nav>首页</nav>', '<a href="#">前往</a>']) {
    await page.setContent(`<div class="newTestTitle">章节测验${part}</div>`);
    assert.equal(await captureRegion(page.locator('.newTestTitle'), {kind:'header'}), null, part);
  }
  for (const css of ['.newTestTitle::after{content:"姓名：张三"}', '.newTestTitle{background-image:url(data:image/png;base64,AA==)}',
    'body::before{content:"水印";position:fixed;pointer-events:none}', 'aside{position:fixed;left:33px;top:11px;background:red;width:3px;height:3px}']) {
    await page.setContent(`<style>${css}</style><div class="newTestTitle">章节测验</div><aside></aside>`);
    assert.equal(await captureRegion(page.locator('.newTestTitle'), {kind:'header'}), null, css);
  }
  for (const parent of ['nav', 'dialog open', 'div class="questionLi"', 'div class="account"']) {
    await page.setContent(`<${parent}><span>已完成</span>`);
    assert.equal(await captureRegion(page.locator('span'), {kind:'status'}), null, parent);
  }
});

test('滚动触发同位置节点替换时丢弃截图', async t => {
  const page = await fixture(t, '<div style="height:1200px"></div><div class="newTestTitle">章节测验 已完成</div>');
  await page.evaluate(() => addEventListener('scroll', () => {
    const previous = document.querySelector('.newTestTitle');
    previous.replaceWith(previous.cloneNode(true));
    window.replaced = true;
  }, {once:true}));
  assert.equal(await captureRegion(page.locator('.newTestTitle'), {kind:'header'}), null);
  assert.ok(await page.evaluate(() => window.replaced));
});

test('目录行贴近 iframe 底部时居中滚动，避开固定页脚', async t => {
  const page = await fixture(t, `<iframe style="width:1150px;height:668px;border:none" srcdoc="<!doctype html>
    <body style='margin:0;height:1800px'><div style='height:620px'></div>
    <div class='chapter_item' style='height:48px;background:#176898;color:white'>7.12 单元测验</div>
    <footer style='position:fixed;inset:auto 0 0;height:48px;background:red'>账号 123456</footer></body>"></iframe>`,
    {viewport:{width:1280, height:720}});
  const row = page.frameLocator('iframe').locator('.chapter_item');
  assert.equal(await row.evaluate(el => el.getBoundingClientRect().y), 620);
  const shot = await pixels(page, await captureRegion(row, {kind:'catalog'}));
  assert.deepEqual([shot.width, shot.height, shot.outside], [1150, 48, 0]);
  assert.equal(await row.evaluate(el => el.getBoundingClientRect().y), 310);
});

test('左侧卷名有背景图时只截右侧状态，重叠或状态自身有图片仍拒绝', async t => {
  const page = await fixture(t, `<style>
    .newTestTitle {display:flex;justify-content:space-between;background:red;width:600px;height:52px}
    .TestTitle_name {width:160px;background-image:linear-gradient(red,red)}
    .testTit_status {width:84px;height:32px;background:#176898;color:white}
  </style><div class="newTestTitle"><div class="fl TestTitle_name">章节测验</div><div class="fr testTit_status">已完成</div></div>`);
  const header = page.locator('.newTestTitle');
  const shot = await pixels(page, await captureRegion(header, {kind:'header'}));
  assert.deepEqual([shot.width, shot.height, shot.outside], [84, 32, 0]);
  assert.ok(shot.ink > 10);
  await page.locator('.TestTitle_name').evaluate(el => { el.style.cssText = 'position:absolute;width:560px;pointer-events:none'; });
  assert.equal(await captureRegion(header, {kind:'header'}), null);
  await page.locator('.TestTitle_name').evaluate(el => el.removeAttribute('style'));
  await page.locator('.testTit_status').evaluate(el => { el.style.backgroundImage = 'linear-gradient(red,red)'; });
  assert.equal(await captureRegion(header, {kind:'header'}), null);
});

test('仅标题中标明截止时间的有效日期免于长数字判断，其他数字及身份仍拦截', async t => {
  const page = await fixture(t, '<div class="ceyan_name">单元测验 题量：32 满分：100.0 截止时间：2026-12-31 22:00</div>');
  const title = page.locator('.ceyan_name');
  assert.ok(Buffer.isBuffer(await captureRegion(title, {kind:'title'})));
  for (const text of ['2026-12-31 22:00', '截止时间：2026-02-31 22:00', '截止时间：2026-12-31 28:00',
    '截止时间：2026-12-31 22:001234', '截止时间：2026-12-31 22:00 123456', '截止时间：2026-12-31 22:00 姓名：甲']) {
    await title.evaluate((el, value) => { el.textContent = value; }, text);
    assert.equal(await captureRegion(title, {kind:'title'}), null, text);
  }
});

test('状态和卷头都只保留文字像素，排除无类名的 i 背景图及卷名图标', async t => {
  const page = await fixture(t, `<style>
    .newTestTitle {display:flex;align-items:center;justify-content:space-between;width:600px;height:54px;background:red}
    .TestTitle_name {width:120px;background-image:linear-gradient(red,red)}
    .testTit_status {display:flex;align-items:center;gap:6px;padding:5px 12px;background:#176898;color:white}
    .testTit_status i {width:16px;height:16px;background-image:linear-gradient(red,red)}
  </style><div class="newTestTitle"><div class="fl TestTitle_name">章节测验</div>
    <div class="fr testTit_status testTit_status_complete"><i></i>已完成</div></div>`);
  const status = page.locator('.testTit_status');
  const original = await page.content();
  const expected = await status.evaluate(el => {
    const range = document.createRange();
    range.selectNodeContents(el.lastChild);
    const {left, top, right, bottom} = range.getBoundingClientRect();
    return [Math.floor(right) - Math.ceil(left), Math.floor(bottom) - Math.ceil(top)];
  });
  const png = await captureRegion(status, {kind:'status'});
  const shot = await pixels(page, png);
  assert.deepEqual([shot.width, shot.height], expected);
  assert.equal(shot.outside, 0);
  assert.ok(shot.ink > 10);
  const header = await captureRegion(page.locator('.newTestTitle'), {kind:'header'});
  assert.ok(header?.equals(png), '卷头递归应与直接截取的文字 PNG 完全一致');
  assert.equal(await page.content(), original);
});

test('状态图标与文字重叠、有阴影、含其他内容或敏感标记时不截取', async t => {
  const page = await fixture(t, `<style>
    .testTit_status {display:flex;width:120px;height:32px;align-items:center}
    i {width:16px;height:16px;margin-right:6px;background-image:linear-gradient(red,red)}
  </style><div class="newTestTitle"><div class="testTit_status"><i></i><span>待批阅</span></div></div>`);
  const status = page.locator('.testTit_status');
  assert.ok(Buffer.isBuffer(await captureRegion(page.locator('.newTestTitle'), {kind:'header'})));
  for (const icon of ['<i style="margin-right:-4px;pointer-events:none"></i>', '<i style="box-shadow:14px 0 red"></i>',
    '<i class="icon"></i>', '<i data-watermark></i>', '<i><input></i>', '<i></i><i></i>', '<i></i><img>', '<i></i><span class="answer"></span>']) {
    await status.evaluate((el, value) => { el.innerHTML = `${value}<span>待批阅</span>`; }, icon);
    assert.equal(await captureRegion(status, {kind:'status'}), null, icon);
  }
  assert.equal(await captureRegion(page.locator('.newTestTitle'), {kind:'header'}), null);
});

const greenIcon = 'https://mooc2-ans.chaoxing.com/mooc2-ans/images/courselist/icon_yiwanc.png';

async function catalogFixture(t) {
  const page = await fixture(t, '', {viewport:{width:1600, height:960}});
  // 在离线上下文内生成一张可验证颜色的替身图，所有资源请求均就地响应。
  const image = await page.evaluate(() => {
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 24;
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#00b400';
    ctx.fillRect(0, 0, 24, 24);
    return canvas.toDataURL().split(',')[1];
  });
  await page.route('**/*', route => route.fulfill({contentType:'image/png', body:Buffer.from(image, 'base64')}));
  const row = done => `<div class="chapter_item"><div class="catalog_title"><div class="catalog_task">
    <div class="${done ? 'catalog_state icon_yiwanc catalog_tishi56' : 'catalog_jindu catalog_tishi120'}">
      ${done ? '' : '<span class="catalog_points_yi">2</span>'}
      <span class="bntHoverTips" style="width:${done ? 56 : 120}px">${done ? '已完成' : '还有两个任务点'}<i></i></span>
    </div></div><span class="catalog_name">2.10 章节测验</span></div></div>`;
  await page.setContent(`<!doctype html><style>
    .chapter_item {width:1150px;height:48px;background:#eee}
    .catalog_title {display:flex;align-items:center;height:100%;gap:14px;padding-left:24px}
    .catalog_tishi56,.catalog_tishi120 {position:relative;width:24px;height:24px;line-height:24px;text-align:center}
    .icon_yiwanc {background-image:url("${greenIcon}")}
    .catalog_jindu {background:#ffa000;color:white;border-radius:50%}
    .bntHoverTips {position:absolute;left:26px;top:0;visibility:hidden;opacity:0;background:red}
    .bntHoverTips i {display:inline-block;width:8px;height:8px;background-image:linear-gradient(red,red)}
  </style>${row(true)}${row(false)}`);
  return page;
}

test('目录仅保留官方 24px 绿勾或橙色任务数，不含隐藏提示的像素', async t => {
  const page = await catalogFixture(t);
  const rows = page.locator('.chapter_item');
  const done = await pixels(page, await captureRegion(rows.first(), {kind:'catalog'}));
  assert.deepEqual([done.width, done.height, done.green, done.outside], [1150, 48, 24 * 24, 0]);
  const pending = await pixels(page, await captureRegion(rows.last(), {kind:'catalog'}));
  assert.ok(pending.orange > 200 && pending.green === 0 && pending.outside === 0);
});

test('目录拒绝仿冒资源、额外背景层、过大或带文字的勾选标记', async t => {
  const page = await catalogFixture(t);
  const row = page.locator('.chapter_item').first();
  const icon = row.locator('.icon_yiwanc');
  for (const style of [
    `background-image:url("${greenIcon.replace('.com/', '.com.invalid/')}")`,
    `background-image:url("${greenIcon}?token=123")`, `background-image:url("${greenIcon}"),linear-gradient(red,red)`,
    `background-image:url("${greenIcon.replace('icon_yiwanc', 'avatar')}")`, 'width:25px', 'height:120px',
  ]) {
    await icon.evaluate((node, value) => { node.style.cssText = value; }, style);
    assert.equal(await captureRegion(row, {kind:'catalog'}), null, style);
  }
  await icon.evaluate(node => { node.removeAttribute('style'); node.prepend('甲'); });
  assert.equal(await captureRegion(row, {kind:'catalog'}), null);
});

test('目录提示或子元素可见、透明度未归零时两种状态都拒绝', async t => {
  const page = await catalogFixture(t);
  for (const row of await page.locator('.chapter_item').all()) {
    const tip = row.locator('.bntHoverTips');
    for (const style of ['visibility:visible;opacity:1', 'visibility:hidden;opacity:.1', 'visibility:visible;opacity:0']) {
      await tip.evaluate((node, value) => { node.style.cssText = value; }, style);
      assert.equal(await captureRegion(row, {kind:'catalog'}), null, style);
    }
    await tip.evaluate(node => { node.removeAttribute('style'); node.querySelector('i').style.visibility = 'visible'; });
    assert.equal(await captureRegion(row, {kind:'catalog'}), null);
  }
});

async function catalogWithDivider(t) {
  const page = await catalogFixture(t);
  await page.addStyleTag({content:`body {margin:430px 0 0 50px}
    .chapter_item {width:1310px;position:relative}
    .catalog_title {padding-left:64px}
    .chapter_verticalLine {position:absolute;left:96px;top:-9868px;width:2px;height:20806px;background:red;pointer-events:none}
    .number {position:absolute;left:4px;top:12px;font:14px/24px sans-serif}`});
  await page.evaluate(() => {
    const line = document.createElement('div');
    line.className = 'chapter_verticalLine';
    document.body.append(line);
  });
  return page;
}

test('目录竖线右侧裁剪保留两类标记和全部文字，编号位于左侧时保留完整行', async t => {
  const page = await catalogWithDivider(t);
  const rows = page.locator('.chapter_item');
  assert.deepEqual(await rows.first().boundingBox(), {x:50, y:430, width:1310, height:48});
  const done = await pixels(page, await captureRegion(rows.first(), {kind:'catalog'}));
  assert.deepEqual([done.width, done.height, done.green, done.outside], [1262, 48, 576, 0]);
  const pending = await pixels(page, await captureRegion(rows.last(), {kind:'catalog'}));
  assert.equal(pending.width, 1262);
  assert.ok(pending.orange > 200 && pending.outside === 0);
  await rows.first().evaluate(row => row.insertAdjacentHTML('afterbegin', '<span class="number">2.10</span>'));
  const full = await pixels(page, await captureRegion(rows.first(), {kind:'catalog'}));
  assert.deepEqual([full.width, full.height, full.green, full.outside], [1310, 48, 576, 96]);
});

test('竖线与编号或标记相交、线内有其他内容或额外遮挡时不截图', async t => {
  const page = await catalogWithDivider(t);
  const row = page.locator('.chapter_item').first();
  await row.evaluate(el => el.insertAdjacentHTML('afterbegin', '<span class="number">2.10</span>'));
  const line = page.locator('.chapter_verticalLine');
  for (const style of ['left:64px', 'left:120px', 'width:3px', 'background:linear-gradient(red,red)', 'box-shadow:24px 0 red']) {
    await line.evaluate((node, css) => { node.style.cssText = css; }, style);
    assert.equal(await captureRegion(row, {kind:'catalog'}), null, style);
  }
  await line.evaluate(el => el.removeAttribute('style'));
  for (const html of ['甲', '<span></span>', '<img>']) {
    await line.evaluate((node, value) => { node.innerHTML = value; }, html);
    assert.equal(await captureRegion(row, {kind:'catalog'}), null, html);
  }
  await line.evaluate(el => el.replaceChildren());
  const pseudo = await page.addStyleTag({content:'.chapter_verticalLine::before {content:"";position:absolute;inset:0}'});
  assert.equal(await captureRegion(row, {kind:'catalog'}), null);
  await pseudo.evaluate(el => el.remove());
  await row.locator('.number').evaluate(el => el.remove());
  await page.evaluate(() => document.body.insertAdjacentHTML('beforeend', '<div style="position:absolute;left:200px;top:445px;width:2px;height:2px;pointer-events:none;background:red"></div>'));
  assert.equal(await captureRegion(row, {kind:'catalog'}), null);
});

test('目录提示类名数字必须和状态匹配', async t => {
  const page = await catalogFixture(t);
  const rows = page.locator('.chapter_item');
  await rows.first().locator('.catalog_state').evaluate(el => el.classList.replace('catalog_tishi56', 'catalog_tishi120'));
  await rows.last().locator('.catalog_jindu').evaluate(el => el.classList.replace('catalog_tishi120', 'catalog_tishi56'));
  for (const row of await rows.all()) assert.equal(await captureRegion(row, {kind:'catalog'}), null);
});

async function catalogWithDashedLine(t) {
  const page = await catalogWithDivider(t);
  await page.addStyleTag({content:`
    .chapter_verticalLine {box-sizing:border-box;border-left:1px dashed rgb(218,223,230);background:transparent;pointer-events:auto}
    .chapter_item {background:transparent}
    .catalog_title {position:relative;padding-left:74px}
    .catalog_task {position:absolute;z-index:2;left:34px;top:12px;width:24px;height:24px}
    .catalog_task > div {top:2px}
    .catalog_points_yi {display:block}
  `});
  await page.evaluate(() => document.body.prepend(document.querySelector('.chapter_verticalLine')));
  return page;
}

test('状态标记下沿超出父框时，背面虚线不影响完整绿勾、任务数和正文', async t => {
  const page = await catalogWithDashedLine(t);
  const rows = page.locator('.chapter_item');
  assert.deepEqual(await page.locator('.chapter_verticalLine').boundingBox(), {x:96, y:-9868, width:2, height:20806});
  assert.deepEqual(await rows.first().locator('.catalog_task').boundingBox(), {x:84, y:442, width:24, height:24});
  assert.deepEqual(await rows.first().locator('.catalog_state').boundingBox(), {x:84, y:444, width:24, height:24});
  assert.equal(await page.evaluate(() => document.elementsFromPoint(96, 467).some(el => el.matches('.catalog_task'))), false);
  assert.equal((await rows.first().locator('.catalog_name').boundingBox()).x, 124);
  const done = await pixels(page, await captureRegion(rows.first(), {kind:'catalog'}));
  assert.deepEqual([done.width, done.height, done.green], [1310, 48, 576]);
  const pending = await pixels(page, await captureRegion(rows.last(), {kind:'catalog'}));
  assert.deepEqual([pending.width, pending.height], [1310, 48]);
  assert.ok(pending.orange > 200 && pending.ink > 0);
});

test('相同坐标的前景虚线、无法命中检测的线及额外小块遮挡仍拒绝', async t => {
  const page = await catalogWithDashedLine(t);
  const rows = await page.locator('.chapter_item').all();
  const line = page.locator('.chapter_verticalLine');
  // 保持虚线本身为 z-index:auto，通过父级层叠上下文把它提升到图标之上。
  await line.evaluate(node => {
    const wrapper = document.createElement('div');
    wrapper.style.cssText = 'position:absolute;left:0;top:0;z-index:3;width:0;height:0';
    document.body.append(wrapper);
    wrapper.append(node);
  });
  assert.equal(await line.evaluate(node => document.elementFromPoint(96, 454) === node), true);
  for (const row of rows) assert.equal(await captureRegion(row, {kind:'catalog'}), null);
  await line.evaluate(node => document.body.prepend(node));
  for (const style of ['pointer-events:none', 'z-index:3', 'border-left-style:solid', 'border-left-color:red']) {
    await line.evaluate((node, css) => { node.style.cssText = css; }, style);
    assert.equal(await captureRegion(rows[0], {kind:'catalog'}), null, style);
  }
  await line.evaluate(node => node.removeAttribute('style'));
  await page.evaluate(() => document.body.insertAdjacentHTML('beforeend', '<div style="position:absolute;left:96px;top:454px;width:1px;height:1px;background:red;z-index:4;pointer-events:none"></div>'));
  assert.equal(await captureRegion(rows[0], {kind:'catalog'}), null);
});
