import { after, before, test } from 'node:test';
import assert from 'node:assert/strict';
import { chromium } from 'playwright';
import { selectTaskCard, walkCards } from '../src/card-selection.js';
import { scopedKey } from '../src/card-context.js';

const ORIGIN = 'https://mooc1.chaoxing.com';
const STUDY_URL = `${ORIGIN}/mooc-ans/mycourse/studentstudy`;
const CARD_PATH = '/knowledge/cards';

let browser;
before(async () => { browser = await chromium.launch(); });
after(() => browser?.close());

function cardDocument(id, body, attachments) {
  return `<!doctype html>
<html>
<head>
<meta charset="utf-8">
<style>
  body { margin: 0; font: 14px sans-serif; }
  .ans-job-icon { display: inline-block; width: 16px; height: 16px; }
  .ans-attach-ct iframe { display: block; width: 320px; height: 120px; }
</style>
<script>
  window.AttachmentSetting = ${JSON.stringify({ control: true, defaults: { clazzId: '12345' }, attachments })};
  window.__cardClicks = 0;
  document.addEventListener('click', () => { window.__cardClicks++; }, true);
</script>
</head>
<body data-card="${id}">
<div class="ans-cc">${body}</div>
</body>
</html>`;
}

function unknownPptCard(id) {
  const key = `ppt-${id}`;
  return cardDocument(id, `
    <div class="ans-attach-ct">
      <iframe class="insertdoc-online-ppt" data='${JSON.stringify({
        objectid: `obj-${key}`, _jobid: `origin-${key}`, type: 'ppt',
      })}' src="/ananas/modules/ppt/index.html"></iframe>
    </div>`, [
    { type: 'document', property: { objectid: `obj-${key}`, _jobid: `origin-${key}` } },
  ]);
}

function taskVideoCard(id) {
  const key = `video-${id}`;
  return cardDocument(id, `
    <div class="ans-attach-ct">
      <span class="ans-job-icon">任务点</span>
      <iframe class="insertvideo" data='${JSON.stringify({
        jobid: `job-${key}`, objectid: `obj-${key}`, _jobid: `origin-${key}`, job: true, type: 'video',
      })}' src="/ananas/modules/video/index.html"></iframe>
    </div>`, [
    { type: 'video', job: true, jobid: `job-${key}`, property: { objectid: `obj-${key}`, _jobid: `origin-${key}` } },
  ]);
}

function ordinaryVideoCard(id) {
  const key = `video-${id}`;
  return cardDocument(id, `
    <div class="ans-attach-ct">
      <iframe class="insertvideo" data='${JSON.stringify({
        objectid: `obj-${key}`, _jobid: `origin-${key}`, type: 'video',
      })}' src="/ananas/modules/video/index.html"></iframe>
    </div>`, [
    { type: 'video', isPassed: false, property: { objectid: `obj-${key}`, _jobid: `origin-${key}` } },
  ]);
}

function pdfTaskCard(id) {
  const key = `pdf-${id}`;
  return cardDocument(id, `
    <div class="ans-attach-ct">
      <span class="ans-job-icon">任务点</span>
      <iframe class="insertdoc-online-pdf" data='${JSON.stringify({
        jobid: `job-${key}`, objectid: `obj-${key}`, _jobid: `origin-${key}`, job: true, type: 'pdf',
      })}' src="/ananas/modules/pdf/index.html"></iframe>
    </div>`, [
    { type: 'document', job: true, jobid: `job-${key}`, property: { objectid: `obj-${key}`, _jobid: `origin-${key}` } },
  ]);
}

function studyDocument(tabs, { includeMenu = true } = {}) {
  const hasActive = tabs.some(tab => tab.active);
  const normalized = tabs.map((tab, index) => ({
    ...tab,
    active: hasActive ? tab.active === true : index === 0,
  }));
  const active = normalized.find(tab => tab.active) ?? normalized[0];
  const items = normalized.map(tab =>
    `<li${tab.active ? ' class="active"' : ''} data-card="${tab.card}"><span class="spanText">${tab.label}</span></li>`).join('');
  return `<!doctype html>
<html>
<head>
<meta charset="utf-8">
<style>
  body { margin: 0; font: 14px sans-serif; }
  .prev_ul { display: flex; gap: 8px; margin: 0; padding: 8px; list-style: none; }
  .prev_ul li { display: inline-block; padding: 4px 8px; cursor: pointer; }
  #iframe { display: block; width: 800px; height: 400px; }
</style>
</head>
<body>
${includeMenu ? `<ul class="prev_ul">${items}</ul>` : ''}
<iframe id="iframe" src="${CARD_PATH}?card=${encodeURIComponent(active?.card ?? '0')}"></iframe>
<script>
  window.__clicks = [];
  window.__allClicks = 0;
  document.addEventListener('click', () => { window.__allClicks++; }, true);
  for (const li of document.querySelectorAll('.prev_ul li')) {
    li.addEventListener('click', () => {
      window.__clicks.push(li.querySelector('.spanText')?.textContent.trim() ?? '');
      for (const other of document.querySelectorAll('.prev_ul li')) other.classList.remove('active');
      li.classList.add('active');
      document.querySelector('#iframe').src = '${CARD_PATH}?card=' + encodeURIComponent(li.dataset.card);
    });
  }
</script>
</body>
</html>`;
}

async function fixture(t, { tabs, cards, includeMenu = true, origin = ORIGIN, delayCard, delayMs=2100 }) {
  const context = await browser.newContext({ serviceWorkers: 'block' });
  t.after(() => context.close());
  const requests = [];
  await context.route('**/*', async route => {
    const url = new URL(route.request().url());
    requests.push(url.href);
    if (url.origin !== origin) return route.abort();
    if (url.pathname === '/mooc-ans/mycourse/studentstudy') {
      return route.fulfill({ contentType: 'text/html; charset=utf-8', body: studyDocument(tabs, { includeMenu }) });
    }
    if (url.pathname === CARD_PATH) {
      const id = url.searchParams.get('card');
      if (id === delayCard) await new Promise(resolve => setTimeout(resolve, delayMs));
      const body = cards[id];
      return body == null ? route.abort()
        : route.fulfill({ contentType: 'text/html; charset=utf-8', body });
    }
    if (url.pathname.startsWith('/ananas/modules/')) {
      return route.fulfill({ contentType: 'text/html; charset=utf-8', body: '<!doctype html><html><body></body></html>' });
    }
    return route.abort();
  });
  const page = await context.newPage();
  await page.goto(STUDY_URL.replace(ORIGIN, origin), { waitUntil: 'load' });
  await page.waitForFunction(() => {
    const frame = document.querySelector('#iframe');
    return frame?.contentDocument?.readyState === 'complete' && frame.contentDocument.body?.dataset.card != null;
  });
  return { page, requests };
}

async function pageState(page) {
  return page.evaluate(() => {
    const frame = document.querySelector('#iframe');
    const doc = frame?.contentDocument;
    return {
      clicks: [...window.__clicks],
      allClicks: window.__allClicks,
      active: [...document.querySelectorAll('.prev_ul li.active')].map(li =>
        li.querySelector('.spanText')?.textContent.trim() ?? li.innerText.trim()),
      src: frame?.getAttribute('src') ?? null,
      card: doc?.body?.dataset.card ?? null,
      cardClicks: doc?.defaultView?.__cardClicks ?? 0,
    };
  });
}

test('首卡 PPT 未知，第二卡任务视频停止', async t => {
  const { page } = await fixture(t, {
    tabs: [
      { label: '1.1 课件', card: '0' },
      { label: '1.2 视频任务', card: '1' },
      { label: '1.3 文档任务', card: '2' },
    ],
    cards: {
      '0': unknownPptCard('0'),
      '1': taskVideoCard('1'),
      '2': pdfTaskCard('2'),
    },
  });
  await selectTaskCard(page, AbortSignal.timeout(30000));
  const state = await pageState(page);
  assert.deepEqual(state.clicks, ['1.2 视频任务']);
  assert.deepEqual(state.active, ['1.2 视频任务']);
  assert.equal(state.src, '/knowledge/cards?card=1');
  assert.equal(state.card, '1');
});

test('两个普通视频卡都无任务号，第三卡有 PDF 任务', async t => {
  const { page } = await fixture(t, {
    tabs: [
      { label: '1.1 视频', card: '0' },
      { label: '1.2 视频', card: '1' },
      { label: '1.3 文档任务', card: '2' },
      { label: '1.4 后续任务', card: '3' },
    ],
    cards: {
      '0': ordinaryVideoCard('0'),
      '1': ordinaryVideoCard('1'),
      '2': pdfTaskCard('2'),
      '3': taskVideoCard('3'),
    },
  });
  await selectTaskCard(page, AbortSignal.timeout(30000));
  const state = await pageState(page);
  assert.deepEqual(state.clicks, ['1.2 视频', '1.3 文档任务']);
  assert.deepEqual(state.active, ['1.3 文档任务']);
  assert.equal(state.src, '/knowledge/cards?card=2');
  assert.equal(state.card, '2');
});

test('有任务的首页不切换标签', async t => {
  const { page } = await fixture(t, {
    tabs: [
      { label: '1.1 视频任务', card: '0' },
      { label: '1.2 文档任务', card: '1' },
    ],
    cards: {
      '0': taskVideoCard('0'),
      '1': pdfTaskCard('1'),
    },
  });
  await selectTaskCard(page, AbortSignal.timeout(30000));
  const state = await pageState(page);
  assert.deepEqual(state.clicks, []);
  assert.equal(state.allClicks, 0);
  assert.deepEqual(state.active, ['1.1 视频任务']);
  assert.equal(state.src, '/knowledge/cards?card=0');
  assert.equal(state.card, '0');
});

test('不能点击考试或测验标签', async t => {
  const { page } = await fixture(t, {
    tabs: [
      { label: '1.1 视频', card: '0' },
      { label: '章节测验', card: 'quiz' },
      { label: '期末考试', card: 'exam' },
      { label: '1.2 视频任务', card: '1' },
      { label: '1.3 课后作业', card: 'homework' },
    ],
    cards: {
      '0': ordinaryVideoCard('0'),
      'quiz': cardDocument('quiz', '<div class="questionLi">章节测验</div>', []),
      'exam': cardDocument('exam', '<div class="questionLi">期末考试</div>', []),
      '1': taskVideoCard('1'),
      'homework': cardDocument('homework', '<div>作业</div>', []),
    },
  });
  await selectTaskCard(page, AbortSignal.timeout(30000));
  const state = await pageState(page);
  assert.deepEqual(state.clicks, ['1.2 视频任务']);
  assert.deepEqual(state.active, ['1.2 视频任务']);
  assert.equal(state.src, '/knowledge/cards?card=1');
  assert.equal(state.card, '1');
  assert.ok(!state.clicks.some(label => /考试|测验|作业/.test(label)));
});

test('只有考试和测验标签时保持首页不切换', async t => {
  const { page } = await fixture(t, {
    tabs: [
      { label: '1.1 视频', card: '0' },
      { label: '章节测验', card: 'quiz' },
      { label: '期末考试', card: 'exam' },
    ],
    cards: {
      '0': ordinaryVideoCard('0'),
      'quiz': cardDocument('quiz', '<div class="questionLi">章节测验</div>', []),
      'exam': cardDocument('exam', '<div class="questionLi">期末考试</div>', []),
    },
  });
  await selectTaskCard(page, AbortSignal.timeout(30000));
  const state = await pageState(page);
  assert.deepEqual(state.clicks, []);
  assert.equal(state.allClicks, 0);
  assert.deepEqual(state.active, ['1.1 视频']);
  assert.equal(state.src, '/knowledge/cards?card=0');
  assert.equal(state.card, '0');
});

for (const [name, options] of [
  ['没有 .prev_ul', { includeMenu: false }],
  ['.prev_ul 没有 li', { includeMenu: true }],
]) {
  test(`${name} 时无操作`, async t => {
    const { page } = await fixture(t, {
      ...options,
      tabs: [],
      cards: {
        '0': taskVideoCard('0'),
      },
    });
    await selectTaskCard(page, AbortSignal.timeout(30000));
    const state = await pageState(page);
    assert.deepEqual(state.clicks, []);
    assert.equal(state.allClicks, 0);
    assert.deepEqual(state.active, []);
    assert.equal(state.src, '/knowledge/cards?card=0');
    assert.equal(state.card, '0');
    assert.equal(state.cardClicks, 0);
  });
}

test('所有卡片均无任务标记时回到首页', async t => {
  const { page } = await fixture(t, {
    tabs: [
      { label: '1.1 视频', card: '0' },
      { label: '1.2 课件', card: '1' },
    ],
    cards: {
      '0': ordinaryVideoCard('0'),
      '1': unknownPptCard('1'),
    },
  });
  await selectTaskCard(page, AbortSignal.timeout(30000));
  const state = await pageState(page);
  assert.deepEqual(state.clicks, ['1.2 课件', '1.1 视频']);
  assert.deepEqual(state.active, ['1.1 视频']);
  assert.equal(state.src, '/knowledge/cards?card=0');
  assert.equal(state.card, '0');
});

for (const [name, options] of [
  ['无菜单', { includeMenu: false }],
  ['空菜单', {}],
  ['其他站点', { origin: 'https://example.invalid', tabs: [{label:'首页',card:'0'}, {label:'文档',card:'1'}] }],
]) {
  test(`walkCards 在${name}上仅观察 default`, async t => {
    const { page } = await fixture(t, { tabs: [], cards: { '0': taskVideoCard('0') }, ...options });
    const visits = [];
    const result = await walkCards(page, AbortSignal.timeout(10000), (card, points) => {
      visits.push(card);
      assert.deepEqual(points.map(p => p.type), ['video']);
    });
    assert.deepEqual(visits, [{ id: 'default', label: '', index: 1 }]);
    assert.deepEqual(result, { cards: visits, skipped: [], complete: true });
    assert.equal((await pageState(page)).allClicks, 0);
  });
}

test('多标签的首卡和中间卡为空壳时跳过回调，继续访问后面的任务', async t => {
  const { page } = await fixture(t, {
    tabs: [{label:'导言',card:'a'}, {label:'视频',card:'b'}, {label:'补充',card:'c'}, {label:'课件',card:'d'}],
    cards: { a:cardDocument('a','',[]), b:taskVideoCard('b'), c:cardDocument('c','<div></div>',[]), d:pdfTaskCard('d') },
  });
  const visits = [];
  const result = await walkCards(page, AbortSignal.timeout(15000), async (card, points) => {
    visits.push([card.index, (await pageState(page)).card, points.map(p => p.type)]);
  });
  assert.deepEqual(visits, [[2,'b',['video']], [4,'d',['pdf']]]);
  assert.deepEqual(result.cards.map(c => c.index), [2,4]);
  assert.deepEqual(result.skipped.map(c => [c.index,c.label,c.reason]), [[1,'导言','empty'],[3,'补充','empty']]);
  assert.equal(result.complete, false);
  assert.deepEqual((await pageState(page)).clicks, ['视频','补充','课件']);
});

test('无菜单空白单页仍回调一次 default，保留不完整标记', async t => {
  const { page } = await fixture(t, { includeMenu:false, tabs:[], cards:{ '0':cardDocument('0','',[]) } });
  const visits = [];
  const result = await walkCards(page, AbortSignal.timeout(10000), (card, points) => {
    visits.push(card);
    assert.deepEqual(points, []);
  });
  assert.deepEqual(visits, [{id:'default',label:'',index:1}]);
  assert.deepEqual(result, {cards:visits,skipped:[],complete:false});
});

test('首次等待期间插入菜单，按实际选中项遍历且不产生 default 记录', async t => {
  const { page } = await fixture(t, {
    tabs: [{label:'视频',card:'a'}, {label:'课件',card:'b',active:true}],
    cards: { a:taskVideoCard('a'), b:pdfTaskCard('b') },
  });
  await page.evaluate(() => {
    const menu = document.querySelector('.prev_ul');
    menu.remove();
    setTimeout(() => document.body.prepend(menu), 350);
  });
  const visits = [];
  const result = await walkCards(page, AbortSignal.timeout(12000), (card, points) => {
    assert.notEqual(card.id, 'default');
    visits.push([card.index, card.label, points.map(p => p.type)]);
  });
  assert.deepEqual(visits, [[2,'课件',['pdf']], [1,'视频',['video']]]);
  assert.deepEqual(result.cards.map(c => c.index), [2,1]);
  assert.deepEqual(result.skipped, []);
  assert.equal(result.complete, true);
  assert.deepEqual((await pageState(page)).clicks, ['视频']);
});

test('从当前页开始，遍历同名卡及没有任务点的正文，匿名 ID 与访问顺序无关', async t => {
  const { page } = await fixture(t, {
    tabs: [{label:'资料',card:'private-a'}, {label:'资料',card:'private-b',active:true}, {label:'正文',card:'c'}],
    cards: { 'private-a': taskVideoCard('private-a'), 'private-b': pdfTaskCard('private-b'), c: cardDocument('c','<p>仅有正文</p>',[]) },
  });
  const visits = [];
  const result = await walkCards(page, AbortSignal.timeout(15000), async (card, points) => {
    const current = await pageState(page);
    visits.push([card.index, card.label, current.card, points.map(p => p.type)]);
  });
  assert.deepEqual(visits, [[2,'资料','private-b',['pdf']], [1,'资料','private-a',['video']], [3,'正文','c',[]]]);
  assert.equal(result.complete, true);
  assert.deepEqual(result.skipped, []);
  assert.equal(new Set(result.cards.map(c => c.id)).size, 3);
  assert.doesNotMatch(JSON.stringify(result.cards), /private-/);
  const stopped = await walkCards(page, AbortSignal.timeout(10000), async card => card.index !== 1);
  assert.deepEqual(stopped.cards, [result.cards[2], result.cards[1]]);
  assert.equal(stopped.complete, false);
  assert.equal((await pageState(page)).card, 'private-a');
});

test('受限默认卡只观察，其他受限入口不点击也不加载，保留原序号和原因', async t => {
  const labels = ['章节测验','期末考试','限 时','互动','课后作业','讨论','签到','Quiz','普通资料','阅读'];
  const { page, requests } = await fixture(t, {
    tabs: labels.map((label,i) => ({label,card:String(i)})),
    cards: { '0':cardDocument('0','<div class="questionLi">章节测验</div>',[]), '9':pdfTaskCard('9') },
  });
  await page.evaluate(() => { document.querySelectorAll('.prev_ul li')[8].title = '计时答题'; });
  const visits = [];
  const result = await walkCards(page, AbortSignal.timeout(10000), card => { visits.push(card.index); });
  assert.deepEqual(visits, [1,10]);
  assert.deepEqual(result.skipped.map(c => c.index), [2,3,4,5,6,7,8,9]);
  assert.ok(result.skipped.every(c => c.reason === 'restricted' && c.id && c.label === labels[c.index-1]));
  assert.equal(result.complete, false);
  assert.deepEqual((await pageState(page)).clicks, ['阅读']);
  assert.deepEqual(requests.filter(url => url.includes(CARD_PATH)).map(url => new URL(url).searchParams.get('card')), ['0','9']);
});

test('preferred 只回调命中的页，兼容原始和带卡片作用域的任务点 ID', async t => {
  const { page } = await fixture(t, {
    tabs: [{label:'视频',card:'a'}, {label:'资料',card:'b'}],
    cards: { a:taskVideoCard('a'), b:pdfTaskCard('b') },
  });
  const seen = [];
  await walkCards(page, AbortSignal.timeout(10000), (card, [point]) => { seen.push({card, id:point.id}); });
  for (const [target, preferred] of [[seen[0], [seen[0].id]], [seen[1], [scopedKey(seen[1].id,seen[1].card)]], [null, ['missing']]]) {
    const matches = [];
    const result = await walkCards(page, AbortSignal.timeout(10000), (card, [point]) => {
      matches.push({card,id:point.id});
    }, { preferred });
    assert.deepEqual(matches, target ? [target] : []);
    assert.equal(result.cards.length, 2);
    assert.equal(result.complete, false);
  }
});

test('iframe 请求超过两秒且任务点分批出现时，等新文档和任务标记稳定再回调', async t => {
  const dynamic = cardDocument('b', `<p>学习资料</p><script>
    setTimeout(() => document.querySelector('.ans-cc').insertAdjacentHTML('beforeend',
      '<div class="ans-attach-ct" data-type="pdf" data-jobid="later"><span class="ans-job-icon">任务点</span></div>'), 650);
    setTimeout(() => document.querySelector('.ans-job-icon').classList.add('ans-job-finished'), 1050);
  </script>`, []);
  const { page } = await fixture(t, {
    tabs: [{label:'视频',card:'a'}, {label:'课件',card:'b'}],
    cards: { a:taskVideoCard('a'), b:dynamic }, delayCard:'b',
  });
  const seen = [];
  const result = await walkCards(page, AbortSignal.timeout(12000), async (card, points) => {
    seen.push([card.label, (await pageState(page)).card, points.map(p => [p.type,p.done])]);
  });
  assert.deepEqual(seen, [['视频','a',[['video',false]]], ['课件','b',[['pdf',true]]]]);
  assert.equal(result.complete, true);
  assert.deepEqual((await pageState(page)).clicks, ['课件']);
});

test('深扫给后续标签相同加载预算，超过五秒的参考视频页也只点一次',async t=>{
  const {page}=await fixture(t,{
    tabs:[{label:'课件',card:'a'},{label:'视频',card:'b'}],
    cards:{a:cardDocument('a','<p>材料</p>',[]),b:taskVideoCard('b')},delayCard:'b',delayMs:5200,
  });
  const seen=[];
  const result=await walkCards(page,AbortSignal.timeout(22000),(card,points)=>{
    seen.push([card.label,points.length]);
  },{initialTimeout:12000});
  assert.equal(result.complete,true);
  assert.deepEqual(seen,[['课件',0],['视频',1]]);
  assert.deepEqual((await pageState(page)).clicks,['视频']);
});

test('只切换 active 且旧文档仍在时，有限等待后停止，不重放点击或回调旧内容', async t => {
  const { page } = await fixture(t, {
    tabs: [{label:'视频',card:'a'}, {label:'课件',card:'b'}, {label:'后续',card:'c'}],
    cards: { a:taskVideoCard('a') },
  });
  await page.evaluate(() => {
    document.addEventListener('click',event => {
      event.stopImmediatePropagation();
      document.querySelector('.active').classList.remove('active');
      event.target.closest('li').classList.add('active');
    }, true);
  });
  const visits = [];
  const result = await walkCards(page, AbortSignal.timeout(10000), card => { visits.push(card.index); });
  assert.deepEqual(visits, [1]);
  assert.deepEqual(result.skipped.map(c => c.index), [2,3]);
  assert.equal(result.complete, false);
  assert.equal((await pageState(page)).allClicks, 1);
});

test('沿用同一 iframe 文档时，等待正文替换，菜单改成受限入口后停止', async t => {
  const { page } = await fixture(t, {
    tabs: [{label:'一',card:'a'}, {label:'二',card:'b'}, {label:'三',card:'c'}],
    cards: { a:cardDocument('a','<p>原正文</p>',[]) },
  });
  await page.evaluate(() => {
    document.addEventListener('click',event => {
      event.stopImmediatePropagation();
      document.querySelector('.active').classList.remove('active');
      event.target.closest('li').classList.add('active');
      setTimeout(() => { document.querySelector('#iframe').contentDocument.querySelector('p').textContent = '新正文'; }, 350);
    }, true);
  });
  const visits = [];
  const result = await walkCards(page, AbortSignal.timeout(12000), async card => {
    visits.push(await page.evaluate(() => document.querySelector('#iframe').contentDocument.querySelector('p').innerText));
    if (card.index === 2) await page.evaluate(() => { document.querySelector('li:last-child span').textContent = '考试'; });
  });
  assert.deepEqual(visits, ['原正文','新正文']);
  assert.equal(result.complete, false);
  assert.equal((await pageState(page)).allClicks, 1);
});

for (const [code, html] of [['MANUAL','<div>请完成安全验证</div>'], ['AUTH','<input type="password">']]) {
  test(`切卡后遇到 ${code} 即短路，保留受阻页面`, async t => {
    const { page } = await fixture(t, {
      tabs: [{label:'视频',card:'a'}, {label:'资料',card:'b'}, {label:'后续',card:'c'}],
      cards: { a:taskVideoCard('a'), b:cardDocument('b',html,[]) },
    });
    const visits = [];
    await assert.rejects(walkCards(page, AbortSignal.timeout(10000), card => { visits.push(card.index); }), {code});
    assert.deepEqual(visits, [1]);
    assert.deepEqual((await pageState(page)).clicks, ['资料']);
  });
}
