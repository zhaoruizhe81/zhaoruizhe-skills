import { after, before, test } from 'node:test';
import assert from 'node:assert/strict';
import { chromium } from 'playwright';
import { inspectPoints, taskPoints } from '../src/points.js';
import { inCard } from '../src/card-context.js';
import { inspectChapter } from '../src/chapter-content.js';
import { study } from '../src/lesson.js';

let browser;
before(async () => { browser = await chromium.launch(); });
after(() => browser?.close());

async function fixture(t, html, routes = {}) {
  const page = await browser.newPage({ serviceWorkers:'block', offline:true });
  t.after(() => page.close());
  const requests = [];
  await page.route('**/*', route => {
    const url = new URL(route.request().url());
    requests.push(url.href);
    const body = routes[url.pathname];
    return body == null ? route.abort() : route.fulfill({ contentType:'text/html; charset=utf-8', body });
  });
  await page.setContent(`<style>.ans-job-icon { display:inline-block; width:16px; height:16px }</style>${html}`);
  requests.length = 0;
  return { page, requests };
}

function card(hosts, attachments) {
  return `<script>window.mArg = ${JSON.stringify({ attachments })}</script><div class="ans-cc">${hosts}</div>`;
}

test('卡片内两段视频按 job 精确匹配乱序附件，保留内嵌 Frame，隐藏项和未挂载项不参与', async t => {
  const { page, requests } = await fixture(t, '<iframe src="https://mooc1.chaoxing.com/mooc-ans/knowledge/cards"></iframe>', {
    '/mooc-ans/knowledge/cards':card(`
      <div class="ans-attach-ct"><span class="ans-job-icon">任务点</span>
        <iframe class="insertvideo" data='{"_jobid":"job-012","objectid":"obj-private"}' src="/ananas/modules/video/index.html?sig=private"></iframe></div>
      <div class="ans-attach-ct"><iframe jobid="job-12" objectid="obj-private" src="/ananas/modules/video/index.html"></iframe></div>
      <iframe hidden jobid="job-12"></iframe><iframe hidden jobid="hidden"></iframe>`, [
      { job:true, jobid:'job-12', isPassed:false, property:{ objectid:'obj-private' } },
      { job:true, jobid:'hidden', isPassed:true },
      { job:true, jobid:'absent', isPassed:true },
      { job:true, property:{ _jobid:'job-012', objectid:'obj-private' }, isPassed:true, url:'https://file.invalid/private', enc:'private' },
    ]),
    '/ananas/modules/video/index.html':'<video></video>',
  });
  const rows = await inspectPoints(page);
  assert.deepEqual(rows.map(p => [p.type,p.done]), [['video',true],['video',false]]);
  const players = page.mainFrame().childFrames()[0].childFrames();
  assert.equal(rows[0].frame, players[0]);
  assert.equal(rows[1].frame, players[1]);
  assert.notEqual(rows[0].id, rows[1].id);
  assert.doesNotMatch(JSON.stringify(rows), /job-|private|chaoxing|https?:/);
  assert.deepEqual(requests, []);
});

test('PPT 在 40 页末页仍看平台 isPassed，当前完成图标可覆盖初始化未完成，其他冲突保留未知', async t => {
  const doc = (id, extra = '', cls = '') => `<div class="ans-attach-ct ${cls}"><iframe property='{"_jobid":"${id}","name":"讲义.pptx"}' ${extra} src="/modules/ppt/index.html"></iframe></div>`;
  const { page } = await fixture(t, '<iframe src="https://mooc1-2.chaoxing.com/knowledge/cards"></iframe>', {
    '/knowledge/cards':card(doc('a') + doc('b') + doc('c','','ans-job-finished') + doc('d','data-done="false"') +
      doc('e','data-done="true"') + doc('f') + doc('g') + doc('h','','ans-job-finished'), [
      { job:true, property:{ _jobid:'a' } }, { job:true, property:{ _jobid:'b' }, isPassed:'false' },
      { job:true, property:{ _jobid:'c' }, isPassed:0 }, { job:true, property:{ _jobid:'d' }, isPassed:1 },
      { job:true, property:{ _jobid:'e' }, isPassed:false }, { job:true, property:{ _jobid:'f' }, isPassed:null, page:40 },
      { job:true, property:JSON.stringify({ _jobid:'g', isPassed:'true' }) },
      { job:true, isPassed:false, property:{ _jobid:'h', isPassed:true } },
    ]),
    '/modules/ppt/index.html':'<iframe id="panView" srcdoc="<div class=fileBox><span class=pageNum>40 / 40</span>已阅读到底</div>"></iframe>',
  });
  const rows = await inspectPoints(page);
  assert.ok(rows.every(p => p.type === 'ppt' && p.frames.length === 2));
  assert.deepEqual(rows.map(p => p.done), [null,false,true,null,null,null,true,null]);
  assert.equal(rows[2].evidence, 'ans-job-finished');
  for (const index of [3,4,7]) assert.equal(rows[index].evidence, 'conflict');
});

test('无 job 的宿主只按双向唯一 object 匹配，标识矛盾、非任务和重复记录均不认定', async t => {
  const { page } = await fixture(t, '<iframe src="https://mooc1.chaoxing.com/knowledge/cards"></iframe>', {
    '/knowledge/cards':card(`
      <iframe data='{"property":{"objectid":"solo"}}'></iframe>
      <iframe jobid="missing" objectid="different"></iframe>
      <iframe objectid="several"></iframe>
      <iframe jobid="other" objectid="wrong"></iframe>
      <iframe jobid="no"></iframe><iframe jobid="twice"></iframe>
      <iframe objectid="same"></iframe><iframe objectid="same"></iframe>
      <iframe jobid="dup"></iframe><iframe jobid="dup"></iframe>
      <iframe jobid="odd" data='{"jobid":"else"}'></iframe>
      <iframe jobid="mixed"></iframe><iframe jobid="none"></iframe>`, [
      { job:true, jobid:'task', property:{ objectid:'solo' }, isPassed:true },
      { job:true, jobid:'d', objectid:'different', isPassed:true },
      { job:true, objectid:'several', isPassed:true }, { job:true, objectid:'several', isPassed:false },
      { job:true, jobid:'other', objectid:'expected', isPassed:true },
      { job:false, jobid:'no', isPassed:true },
      { job:true, jobid:'twice', isPassed:true }, { job:true, jobid:'twice', isPassed:true },
      { job:true, objectid:'same', isPassed:true }, { job:true, jobid:'dup', isPassed:true },
      { job:true, jobid:'odd', isPassed:true },
      { job:true, jobid:'mixed', property:{ jobid:'conflict' }, isPassed:true },
      { job:true, jobid:'none', isPassed:'unknown', status:'done', progress:100 },
    ]),
  });
  const rows = await inspectPoints(page);
  assert.deepEqual(rows.map(p => p.done), [true,...Array(12).fill(null)]);
});

test('卡片状态限可信同文档，第三方同名对象、兄弟卡片和隐藏框架不影响结果', async t => {
  const host = '<iframe data-type="video" jobid="same"></iframe>';
  const attachments = [{ job:true, jobid:'same', isPassed:true }];
  const { page } = await fixture(t, `<iframe src="https://mooc1.chaoxing.com.invalid/knowledge/cards"></iframe>
    <iframe src="https://mooc1.chaoxing.com/knowledge/cards"></iframe>
    <iframe src="https://mooc1.chaoxing.com/mooc-ans/knowledge/cards"></iframe>
    <iframe hidden src="https://mooc1.chaoxing.com/knowledge/cards"></iframe>`, {
    '/knowledge/cards':card(host, attachments),
    '/mooc-ans/knowledge/cards':card(host, [{ job:true, jobid:'same' }]),
  });
  assert.deepEqual((await inspectPoints(page)).map(p => p.done), [null,true,null]);
});

function controlled(hosts, attachments, options = {}) {
  const setting = { control:true, defaults:{ clazzId:'12345' }, attachments, ...options };
  return `<script>window.AttachmentSetting = ${JSON.stringify(setting)}</script><div class="ans-cc">${hosts}</div>`;
}

test('只有受控学生卡片中双标识唯一匹配的普通素材才带不可枚举标记', async t => {
  const property={_jobid:'original',objectid:'object'};
  const item={type:'audio',property,isPassed:false};
  const host=`<iframe class="insertaudio" data='${JSON.stringify(property)}' srcdoc="<audio controls></audio>"></iframe>`;
  const variants=[
    card('',[item])+controlled(host,[item]),
    controlled(host,[item],{isPreview:true}), controlled(host,[item],{control:false}),
    controlled(host,[item,item]), controlled(host,[{...item,property:{_jobid:'original'}}]),
    controlled(host,[{...item,job:false}]), controlled(host,[{...item,isJob:true}]),
    controlled(host,[{...item,property:{...property,objectid:'other'}}]),
    card('',[{...item,job:true}])+controlled(host,[item]), card(host,[item]), controlled(host,[item]),
  ];
  const routes=Object.fromEntries(variants.map((body,i)=>[`/${i}/knowledge/cards`,body]));
  const {page}=await fixture(t,variants.map((_,i)=>`<iframe src="https://${i===variants.length-1?'other.invalid':'mooc1.chaoxing.com'}/${i}/knowledge/cards"></iframe>`).join(''),routes);
  const rows=await inspectPoints(page);
  assert.equal(rows.length,variants.length);
  assert.deepEqual(rows.map(p=>p.resource),[true,...variants.slice(1).map(()=>undefined)]);
  assert.deepEqual([rows[0].assigned,rows[0].done,rows[0].evidence],[false,null,'unknown']);
  assert.equal(Object.getOwnPropertyDescriptor(rows[0],'resource').enumerable,false);
  assert.deepEqual(taskPoints(rows).map(p=>p.id),rows.slice(1).map(p=>p.id));
  assert.equal(rows.at(-2).done,false);
  assert.doesNotMatch(JSON.stringify(rows),/resource|objectid|original/);
});

test('相同任务在默认卡片沿用原 ID，在不同卡片中独立且重读稳定',async t=>{
  const {page}=await fixture(t,'<iframe jobid="listening" data-type="audio" data-done="false"></iframe>');
  const read=async()=> (await inspectPoints(page))[0].id;
  const original=await read();
  const ids=await Promise.all(['default','a','b','a'].map(id=>inCard({id},read)));
  assert.equal(ids[0],original);
  assert.equal(new Set(ids).size,3);
  assert.equal(ids[1],ids[3]);
  assert.equal(await read(),original);
});

test('学生卡片按 jobid 识别文档待做和完成，_jobid 独立核对，当前完成标记优先于旧待做', async t => {
  const doc = (jobid, original, cls = '') => `<div class="ans-attach-ct ${cls}">
    <iframe class="insertdoc-online-pdf" data='{"jobid":"${jobid}","_jobid":"${original}","type":"ppt"}' src="/ananas/modules/pdf/index.html"></iframe></div>`;
  const { page, requests } = await fixture(t, '<iframe src="https://mooc1.chaoxing.com/knowledge/cards"></iframe>', {
    '/knowledge/cards':controlled(doc('job-a','old-a') + doc('job-b','old-b') + doc('job-c','old-c','ans-job-finished') +
      doc('job-d','old-d') + doc('job-e','old-e') + doc('job-f','old-f') + doc('job-g','old-g') + doc('','old-h'), [
      { type:'document', jobid:'job-b', property:{ _jobid:'old-b' }, job:false },
      { type:'document', jobid:'job-a', property:{ _jobid:'old-a' }, job:true },
      { jobid:'job-c', job:true }, { jobid:'job-d', property:{ _jobid:'different' }, job:false },
      { jobid:'other', property:{ _jobid:'old-e' }, job:true }, { jobid:'job-f' },
      { jobid:'job-g', job:'false' }, { jobid:'old-h', property:{ _jobid:'old-h' }, job:false },
    ]),
    '/ananas/modules/pdf/index.html':'<iframe id="panView" srcdoc="<span class=pageNum>40 / 40</span>"></iframe>',
  });
  const rows = await inspectPoints(page);
  assert.deepEqual(rows.map(p => p.done), [false,true,true,null,null,null,null,null]);
  assert.deepEqual(rows.slice(0,3).map(p => p.evidence), ['AttachmentSetting.job','AttachmentSetting.job','ans-job-finished']);
  assert.ok(rows.every(p => p.frames.length === 2 && p.type === 'ppt'));
  assert.doesNotMatch(JSON.stringify(rows), /\b(?:job|old)-[a-h]\b|12345|chaoxing|https?:/);
  assert.deepEqual(requests, []);
});

test('英语 3.1.4 已完成视频旁的三页 PDF 素材不会被再次识别为阅读任务，正式文档仍保留',async t=>{
  const attachments=[{type:'video',jobid:'film',isPassed:true},
    {type:'document',property:{_jobid:'original',objectid:'object'},isPassed:false}];
  const hosts=`<div class="ans-attach-ct ans-job-finished"><iframe jobid="film" src="/modules/video/index.html"></iframe></div>
    <div class="ans-attach-ct"><iframe class="insertdoc" data='${JSON.stringify(attachments[1].property)}' src="/modules/pdf/index.html"></iframe></div>`;
  const {page}=await fixture(t,'<iframe src="https://mooc1.chaoxing.com/knowledge/cards"></iframe>',{
    '/knowledge/cards':card('',attachments)+controlled(hosts,attachments),
    '/modules/video/index.html':'<video controls></video>',
    '/modules/pdf/index.html':'<iframe id="panView" src="/preview"></iframe>',
    '/preview':`<div class="fileBox"><ul>${[1,2,3].map(i=>`<li><img width="200" height="200"><span class="pageNum">${i}</span></li>`).join('')}</ul></div>`,
  });
  const view=await inspectChapter(page);
  assert.deepEqual(view.points.map(p=>[p.type,p.done]),[['video',true]]);
  assert.deepEqual(view.items.filter(i=>i.type==='pdf'),[]);
  const frame=page.mainFrame().childFrames()[0];
  const pdf=frame.childFrames()[1];
  assert.equal(view.points.resourceFrames.has(pdf),true);
  assert.equal(view.points.resourceFrames.has(pdf.childFrames()[0]),true);
  assert.deepEqual(await study(page,{points:view.points,stallMs:1500,onStart:()=>assert.fail('重播已完成视频')}),{});
  await frame.evaluate(()=>{
    document.querySelector('iframe.insertdoc').setAttribute('jobid','assigned');
    Object.assign(window.AttachmentSetting.attachments[1],{jobid:'assigned',job:true});
  });
  const required=await inspectChapter(page);
  assert.deepEqual(required.items.filter(i=>i.type==='pdf').map(i=>i.point?.done),[false]);
});

test('同页九段视频只有两段带正式任务编号，普通素材 isPassed=false 不计入任务',async t=>{
  const attachments=Array.from({length:9},(_,i)=>({type:'video',isPassed:false,
    property:{_jobid:`original-${i}`,objectid:`object-${i}`},
    ...([6,7].includes(i)?{jobid:`job-${i}`,job:true}:{})}));
  const hosts=attachments.map(({property,jobid})=>`<div class="ans-attach-ct">
    ${jobid?'<span class="ans-job-icon" title="任务点未完成">任务点</span>':''}
    <iframe class="insertvideo" data='${JSON.stringify({...property,jobid})}' srcdoc="<video controls></video>"></iframe></div>`).join('');
  const {page}=await fixture(t,'<iframe src="https://mooc1.chaoxing.com/knowledge/cards"></iframe>',{
    '/knowledge/cards':card('',attachments)+controlled(hosts,attachments),
  });
  const rows=await inspectPoints(page);
  const siblings=page.mainFrame().childFrames()[0].childFrames();
  assert.deepEqual(rows.map(p=>[siblings.indexOf(p.frame)+1,p.assigned,p.done]),[[7,true,false],[8,true,false]]);
});

test('混合媒体的 job=false 需独立任务依据，显式 isPassed 优先，非任务与重复项不误认', async t => {
  const media = (jobid, icon = '', type = 'video') => `<div class="ans-attach-ct">${icon}
    <iframe data='{"jobid":"${jobid}","_jobid":"origin-${jobid}"}' class="insert${type}" srcdoc="<${type} controls></${type}>"></iframe></div>`;
  const { page } = await fixture(t, '<iframe src="https://mooc1.chaoxing.com/mooc-ans/knowledge/cards"></iframe>', {
    '/mooc-ans/knowledge/cards':controlled(media('a') + media('b','<i class="ans-job-icon">任务点</i>') +
      media('c','<i hidden class="ans-job-icon">任务点</i>') + media('d','','audio') + media('e') + media('f') +
      media('g') + media('h') + media('i','<i class="ans-job-icon">任务点</i>'), [
      { jobid:'b', job:false, type:'video' }, { jobid:'a', job:true, type:'video' },
      { jobid:'c', job:false }, { jobid:'d', job:false, isJob:true },
      { jobid:'e', job:true, isPassed:true }, { jobid:'f', job:false, isPassed:false },
      { jobid:'g', job:true }, { jobid:'g', job:false }, { jobid:'h', job:false },
      { jobid:'i', job:false, isJob:false },
    ]),
  });
  const rows = await inspectPoints(page);
  assert.deepEqual(rows.map(p => p.done), [false,true,null,true,true,false,null,null,null]);
  assert.equal(rows[3].type, 'audio');
  assert.equal(rows[4].evidence, 'AttachmentSetting.isPassed');
});

test('缺少控制、班级、学生视图或可信域时不解释布尔 job，mArg 单独的 job 无完成语义', async t => {
  const host = '<iframe data-type="ppt" jobid="x"></iframe>';
  const list = [{ jobid:'x', job:true }];
  const variants = [
    controlled(host,list,{ control:false }), controlled(host,list,{ control:'false' }),
    controlled(host,list,{ defaults:{} }), controlled(host,list,{ defaults:{ clazzId:'0' } }),
    controlled(host,list,{ defaults:{ clazzId:15, isTeacher:true } }), controlled(host,list,{ isPreview:true }),
    card(host,list), card(host,[{ jobid:'x', job:false }]), controlled(host,list),
  ];
  const routes = Object.fromEntries(variants.map((body,i) => [`/${i}/knowledge/cards`,body]));
  const { page } = await fixture(t, variants.map((_,i) => `<iframe src="https://${i === variants.length-1 ? 'other.invalid' : 'mooc1.chaoxing.com'}/${i}/knowledge/cards"></iframe>`).join(''), routes);
  assert.deepEqual((await inspectPoints(page)).map(p => p.done), variants.map(() => null));
});

test('双来源显式状态矛盾留待核对，精确 isPassed 优先于 job，地址参数不代替宿主 jobid', async t => {
  const hosts = `<iframe class="insertvideo" data='{"jobid":"one","_jobid":"orig-one"}'></iframe>
    <iframe class="insertvideo" data='{"jobid":"two","_jobid":"orig-two"}'></iframe>
    <iframe class="insertdoc" src="/modules/pdf/index.html?jobid=three"></iframe>
    <iframe class="insertdoc" data='{"jobid":"four","_jobid":"orig-four"}'></iframe>`;
  const { page } = await fixture(t, '<iframe src="https://mooc1.chaoxing.com/knowledge/cards"></iframe>', {
    '/knowledge/cards':card('', [
      { jobid:'one', isPassed:true }, { jobid:'two', isPassed:true },
      { jobid:'four', property:{ _jobid:'other' }, isPassed:true },
    ]) + controlled(hosts, [
      { jobid:'two', job:true }, { jobid:'three', job:false }, { jobid:'one', job:true, isPassed:false },
    ]),
    '/modules/pdf/index.html':'<p>40 / 40</p>',
  });
  const rows = await inspectPoints(page);
  assert.deepEqual(rows.map(p => [p.done,p.evidence]), [[null,'conflict'],[true,'mArg.isPassed'],[null,'unknown'],[null,'unknown']]);
});

test('同页内联任务按最近容器区别完成状态，序号与播放器在整页中的索引一致', async t => {
  const { page } = await fixture(t, `<video hidden></video><audio controls id="auditionAudio"></audio>
    <div class="ans-attach-ct ans-job-finished" data-job-id="one"><h2>演示</h2><video></video></div>
    <video></video><audio controls id="audio1_html5_white"></audio>
    <div class="ans-attach-ct" data-jobid="two"><i class="ans-job-icon" title="任务点未完成"></i>
      <h2>听力</h2><audio controls></audio><video style="opacity:0"></video></div>`);
  const rows = await inspectPoints(page);
  assert.deepEqual(rows.map(p => [p.title, p.type, p.done]), [['演示','video',true],['听力','audio',false]]);
  assert.deepEqual(rows.map(p => p.mediaSlots.map(slot => slot.index)), [[1],[3]]);
  for (const point of rows) {
    assert.equal(point.frame, page.mainFrame());
    assert.equal(point.mediaSlots[0].frame, point.frame);
    assert.deepEqual(Object.keys(point).sort(), ['done','evidence','id','title','type']);
  }
});

test('跨域同址任务关联各自的真实 Frame，嵌套页面随所属任务，独立子任务单列', async t => {
  const { page } = await fixture(t, `<div class="ans-attach-ct ans-job-finished">
      <iframe name="first" jobid="a" title="讲解" src="https://static.invalid/modules/video/index.html"></iframe></div>
    <div class="ans-attach-ct"><i class="ans-job-icon"></i>
      <iframe name="second" data-job-id="b" title="示例" src="https://static.invalid/modules/video/index.html"></iframe></div>
    <iframe name="parent" data-jobid="c" srcdoc='<iframe name="quiz" jobid="d" data-type="quiz" data-done="false"></iframe>'></iframe>`, {
    '/modules/video/index.html':'<iframe srcdoc="<video></video>"></iframe><iframe hidden srcdoc="干扰项"></iframe>',
  });
  const rows = await inspectPoints(page);
  assert.deepEqual(rows.map(p => p.done), [true,null,null,false]);
  assert.equal(new Set(rows.map(p => p.id)).size, 4);
  for (const [index, name] of ['first','second','parent','quiz'].entries()) {
    const point = rows[index];
    assert.equal(point.frame, page.frame({ name }));
    assert.equal(point.frames[0], point.frame);
    assert.deepEqual(point.mediaSlots, []);
    assert.equal(point.frames.length, index < 2 ? 2 : 1);
    if (index < 2) {
      assert.equal(point.type, 'video');
      assert.equal(point.frames[1], point.frame.childFrames()[0]);
    }
  }
});

test('忽略全局目录、不可见祖先、隐藏状态和文本，读到底或普通图标均不确认完成', async t => {
  const { page } = await fixture(t, `<div class="catalog_list"><i class="catalog_state icon_yiwanc"></i>
      <iframe srcdoc="<div class='ans-attach-ct ans-job-finished'>目录</div>"></iframe></div>
    <aside><i class="ans-job-icon ans-job-finished"></i></aside>
    <iframe style="opacity:0" srcdoc='<iframe jobid="hidden" data-finished="true"></iframe>'></iframe>
    <div aria-hidden="true"><iframe jobid="ignored"></iframe></div>
    <div class="ans-attach-ct ans-job-finished" hidden>占位</div>
    <p>任务点已完成 ans-job-finished</p><div style="height:3000px"></div>
    <div class="ans-attach-ct" data-type="article"><i class="ans-job-icon"></i>
      <span style="opacity:0" class="ans-job-finished">完成</span>已完成，已阅读到底 100%</div>
    <iframe jobid="doc" srcdoc="<p>任务点已完成</p><div data-progress=100>已读至最后一页</div>"></iframe>`);
  assert.deepEqual((await inspectPoints(page)).map(p => p.done), [null,null]);
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
  const rows = await inspectPoints(page);
  assert.deepEqual(rows.map(p => p.done), [null,null]);
  assert.equal(rows[0].type, 'article');
});

test('独立任务图标与内嵌页明确状态可识别，多项共用的容器标记不分摊', async t => {
  const { page } = await fixture(t, `<div class="ans-job-finished"><iframe data-jobid="one" data-type="video"></iframe></div>
    <iframe jobid="two" srcdoc='<span class="ans-job-icon" aria-label="任务点：未完成">标记</span>'></iframe>
    <div class="ans-attach-ct ans-job-finished">
      <iframe jobid="three" data-type="article"></iframe>
      <iframe jobid="four" data-type="quiz" data-is-passed="false"></iframe>
    </div>
    <div class="ans-attach-ct"><span class="ans-job-icon" title="任务点：已完成"></span><article>阅读</article></div>`);
  const rows = await inspectPoints(page);
  assert.deepEqual(rows.map(p => p.done), [true,false,null,false,true]);
  assert.equal(rows[0].frame, page.mainFrame().childFrames()[0]);
  assert.equal(rows[1].frame, page.mainFrame().childFrames()[1]);
  assert.equal(rows[4].type, 'article');
});

test('读取独立标识和明确状态，签名与顺序变化保持 id，状态冲突保留未知', async t => {
  const { page, requests } = await fixture(t, `<iframe title="讲义 https://files.invalid/x?token=secret" src="https://docs.invalid/modules/doc/index.html?jobId=J1&sign=secret"></iframe>
    <iframe data='{"_jobid":"J2","objectid":"same","name":"课件.pptx","isPassed":false,"signature":"secret"}'></iframe>
    <iframe objectid="same" data-finished="true" title="练习 sig=secret"></iframe>
    <div class="ans-attach-ct ans-job-finished"><iframe property='{"jobid":"J3","isPassed":false}'></iframe></div>
    <iframe data="{broken" title="与任务无关"></iframe>`, {
    '/modules/doc/index.html':'<p>最后一页</p>',
  });
  const before = await page.content();
  const rows = await inspectPoints(page);
  assert.deepEqual(rows.map(p => p.done), [null,false,true,null]);
  assert.equal(rows[0].type, 'pdf');
  assert.equal(rows[1].type, 'ppt');
  assert.equal(rows[3].evidence, 'conflict');
  assert.equal(new Set(rows.map(p => p.id)).size, 4);
  assert.doesNotMatch(JSON.stringify(rows), /secret|invalid|sign=|J1|J2|same/);
  assert.equal(await page.content(), before);
  assert.deepEqual(requests, []);
  for (const frame of page.frames()) assert.equal(await frame.evaluate(() => '__xxtVisible' in globalThis), false);
  await page.evaluate(() => new Promise(resolve => {
    const first = document.querySelector('iframe');
    document.body.prepend(document.querySelector('iframe[objectid]'));
    first.onload = () => resolve();
    first.src = first.src.replace('secret','renewed');
    first.dataset.done = 'true';
  }));
  const next = await inspectPoints(page);
  assert.deepEqual(next.map(p => p.id), [rows[2].id,rows[0].id,rows[1].id,rows[3].id]);
  assert.equal(next[1].done, true);
});

test('取消原样抛出，读取期间框架失效时重取整批', async t => {
  const { page } = await fixture(t, '<iframe jobid="x" data-done="false"></iframe>');
  const stop = new Error('停止扫描');
  await assert.rejects(inspectPoints(page, AbortSignal.abort(stop)), error => error === stop);
  const child = page.frames()[1];
  const original = child.frameElement.bind(child);
  let calls = 0;
  child.frameElement = async () => {
    if (++calls === 1) {
      await page.evaluate(() => { document.querySelector('iframe').dataset.done = 'true'; });
      throw new Error('Frame has been detached');
    }
    return original();
  };
  const [row] = await inspectPoints(page);
  assert.equal(row.done, true);
  assert.equal(calls, 2);
});
