import { before, after, test } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { chromium } from 'playwright';
import { inspectMedia, study } from '../src/lesson.js';
import { inspectChapter } from '../src/chapter-content.js';
import { identifyMedia, mediaItems } from '../src/media.js';

const frameUrl = 'https://fixture.invalid/modules/video/index.html?job=1&token=old';
const source = 'https://cdn.invalid/play?file=1&sign=old&expires=123#track';
const video = { type:'video', frameUrl, source, elementId:'player', index:0, duration:1 };
const legacyId = createHash('sha256').update(JSON.stringify(['video', frameUrl, 'player', 0, source])).digest('hex');

test('签名轮换保留断点，旧完整哈希只匹配原地址，不合并不同来源、参数或片段', () => {
  const old = { type:'video', mediaId:legacyId, duration:1, currentTime:0.4, ended:false };
  const [player] = identifyMedia([video], [old]);
  assert.equal(player.point, old);
  assert.equal(player.legacyId, legacyId);
  assert.notEqual(player.mediaId, legacyId);
  const point = { ...old, mediaId:player.mediaId };
  const renewed = { ...video, frameUrl:frameUrl.replace('old', 'new'),
    source:'https://cdn.invalid/play?expires=456&file=1&sign=new#track' };
  assert.equal(identifyMedia([renewed], [old, point])[0].point, point);
  for (const change of [
    { source:source.replace('cdn.', 'cdn2.') }, { source:source.replace('https:', 'http:') },
    { frameUrl:frameUrl.replace('fixture.', 'other.') }, { frameUrl:frameUrl.replace('job=1', 'job=2') },
    { source:source.replace('file=1', 'file=2') }, { source:source.replace('file=1', 'file=1&file=2') },
    { source:source.replace('#track', '#other') }, { source:source.replace('sign=', 'key=') },
    { elementId:'second' }, { type:'audio' }, { index:1 }, { duration:2 },
  ]) assert.equal(identifyMedia([{ ...video, ...change }], [old, point])[0].point, undefined);
});

test('重复 iframe、空源与临时 blob 参与清单，均不读写断点身份', () => {
  const players = identifyMedia([video, { ...video, source:source.replace('old','new') },
    { ...video, source:'' }, { ...video, source:'blob:https://fixture.invalid/once' }],
  [{ type:'video', mediaId:legacyId, currentTime:0.4, duration:1, ended:false }]);
  assert.ok(players.every(v => !v.point));
  assert.deepEqual(mediaItems(players), [1,2,3,4].map(index=>({ type:'video', mediaId:null, duration:1, index })));
});

// 一秒静音 PCM。所有请求在隔离页面内响应，使用真实媒体时钟与事件。
const wav = Buffer.alloc(8044, 128);
wav.write('RIFF');
wav.write('WAVEfmt ', 8);
wav.write('data', 36);
for (const [offset, value] of [[4,8036],[16,16],[24,8000],[28,8000],[40,8000]]) wav.writeUInt32LE(value,offset);
for (const [offset, value] of [[20,1],[22,1],[32,1],[34,8]]) wav.writeUInt16LE(value,offset);

let browser;
before(async () => { browser = await chromium.launch({ channel:'chromium', headless:true }); });
after(() => browser?.close());

async function fixture(t, body, url = frameUrl) {
  const page = await browser.newPage();
  t.after(() => page.close());
  await page.route('**/*', route => {
    if (!route.request().url().startsWith('https://cdn.invalid/'))
      return route.fulfill({ contentType:'text/html; charset=utf-8', body });
    const range = route.request().headers().range?.match(/^bytes=(\d+)-(\d*)$/);
    const start = Number(range?.[1] || 0), end = Math.min(Number(range?.[2] || wav.length-1), wav.length-1);
    const headers = { 'Accept-Ranges':'bytes' };
    if (range) headers['Content-Range'] = `bytes ${start}-${end}/${wav.length}`;
    return route.fulfill({ status:range ? 206 : 200, headers, contentType:'audio/wav', body:wav.subarray(start,end+1) });
  });
  await page.goto(url);
  await page.evaluate(async () => {
    window.events = [];
    await Promise.all([...document.querySelectorAll('video,audio')].map(async (v, i) => {
      v.onplaying = () => events.push([i, 'play', v.playbackRate]);
      v.onseeking = () => events.push([i, 'seek']);
      v.onended = () => events.push([i, 'end']);
      if (v.src && v.readyState < 3 && v.preload !== 'none') await new Promise((resolve, reject) => {
        const failed = () => reject(new Error(v.error?.message || `媒体加载超时，readyState=${v.readyState}`));
        if (v.error) return failed();
        const timer = setTimeout(failed, 5000);
        v.onerror = failed;
        v.oncanplay = () => { clearTimeout(timer); resolve(); };
      });
    }));
  });
  return page;
}

const player = `<video id="player" muted preload="auto" src="${source}"></video>`;
const two = `${player}<video muted preload="auto" src="${source.replace('file=1','file=2')}"></video>`;

test('跨域同址播放器没有时长时，重开后任务状态跟随宿主编号而非位置',async t=>{
  const page=await browser.newPage({serviceWorkers:'block'});
  t.after(()=>page.close());
  const card='https://mooc1.chaoxing.com/knowledge/cards';
  const url='https://player.invalid/modules/video/index.html';
  let order=['first','second'];
  await page.route('**/*',route=>{
    const address=route.request().url();
    if (address===url) return route.fulfill({contentType:'text/html',body:'<video controls preload="none"></video>'});
    if (address!==card) return route.abort();
    const body=`<script>window.AttachmentSetting={control:true,defaults:{clazzId:12},attachments:[
      {jobid:'second',isPassed:false},{jobid:'first',isPassed:true}]}</script>`+
      order.map(key=>`<div class="ans-attach-ct"><iframe class="insertvideo" jobid="${key}" src="${url}"></iframe></div>`).join('');
    return route.fulfill({contentType:'text/html',body});
  });
  const load=async()=>{
    await page.goto(card);
    const {points}=await inspectChapter(page);
    const videos=await inspectMedia(page,points);
    assert.ok(videos.every(v=>v.duration===null && v.mediaId===null));
    return videos.map(v=>[v.point.id,v.point.done]);
  };
  const first=await load();
  assert.deepEqual(first.map(v=>v[1]),[true,false]);
  order.reverse();
  assert.deepEqual(await load(),first.toReversed());
});

test('两个未预载的内嵌视频按受控任务记录选片，完成项不加载，旧断点不串片',async t=>{
  const page=await fixture(t,`<script>window.AttachmentSetting={control:true,defaults:{clazzId:12},attachments:[
    {type:'video',jobid:'second',job:true},{type:'video',jobid:'first',job:false,isJob:true}]}</script>`+
    ['first','second'].map((job,i)=>`<div class="ans-attach-ct"><iframe class="insertvideo" jobid="${job}"
    srcdoc='<video controls muted preload="none" src="${source.replace('file=1',`file=${i+1}`)}"></video>'></iframe></div>`).join(''),
    'https://mooc1.chaoxing.com/knowledge/cards');
  const samples=[],resumes=[];
  const result=await study(page,{signal:AbortSignal.timeout(30000),stallMs:5000,
    checkpoints:[{type:'video',mediaId:'old',currentTime:0.5,duration:1}],onResume:r=>resumes.push(r),
    onMedia:items=>samples.push(items.map(m=>[m.point?.done,m.duration]))});
  assert.deepEqual(result,{});
  assert.deepEqual(samples[0],[[true,null],[false,null]]);
  assert.deepEqual(samples.at(-1),[[true,null],[false,1]]);
  assert.deepEqual(resumes,[]);
  const states=await Promise.all(page.mainFrame().childFrames().map(f=>f.locator('video').evaluate(v=>[v.preload,v.ended])));
  assert.deepEqual(states,[['none',false],['metadata',true]]);
});

test('两个任务均明确未完成时，本地 ended 不能排除其中一个',async t=>{
  const body=[1,2].map(i=>`<div class="ans-attach-ct" jobid="job${i}" data-done="false">${player.replace('file=1',`file=${i}`)}</div>`).join('');
  const page=await fixture(t,body);
  const [first]=await inspectMedia(page);
  assert.ok(first.mediaId);
  const checkpoints=[{...first,currentTime:1,ended:true}];
  await study(page,{stallMs:5000,checkpoints,signal:AbortSignal.timeout(30000)});
  assert.deepEqual(await page.evaluate(()=>events.filter(e=>e[1]==='end').map(e=>e[0])),[0,1]);
});

test('播放中换成另一段或只剩外链时不跳章，保留原片段并交给有界重连',async t=>{
  for (const replace of [false,true]) {
    const page=await fixture(t,player+'<iframe src="about:blank"></iframe>');
    await page.route('**/modules/insertlink/**', r=>r.fulfill({contentType:'text/html',body:'link'}));
    await page.frames()[1].goto('https://link.invalid/modules/insertlink/index.html');
    const [original]=await inspectMedia(page);
    await page.evaluate(replace=>{
      const v=document.querySelector('video');
      v.addEventListener('playing',()=>{
        v.pause();
        if (replace) v.src=v.src.replace('file=1','file=2');
        else v.remove();
      },{once:true});
    },replace);
    const items=[],reports=[];
    await assert.rejects(study(page,{stallMs:500,signal:AbortSignal.timeout(5000),
      onMedia:rows=>items.push(rows),report:text=>reports.push(text)}),{retryable:true,message:/播放器消失或被替换/});
    assert.deepEqual(items,[[original]]);
    assert.deepEqual(reports,['播放视频 1/1']);
  }
});

test('定位范围不足、赋值被拒绝和播放器回退分别报告，均按实播位置继续',async t=>{
  for (const reason of ['outside-range','rejected','reset','applied']) {
    const page=await fixture(t,player);
    const [item]=await inspectMedia(page);
    await page.evaluate(reason=>{
      const v=document.querySelector('video');
      if (reason==='outside-range') Object.defineProperty(v,'seekable',{value:{length:1,start:()=>0,end:()=>0.25}});
      if (reason==='rejected') Object.defineProperty(v,'currentTime',{
        get:Object.getOwnPropertyDescriptor(HTMLMediaElement.prototype,'currentTime').get,
        set:()=>{throw new Error('禁止定位');}
      });
      if (reason==='reset') v.addEventListener('playing',()=>{v.currentTime=0;},{once:true});
    },reason);
    const resumes=[],samples=[];
    await study(page,{stallMs:1000,signal:AbortSignal.timeout(15000),checkpoints:[{...item,currentTime:0.75,ended:false}],
      onResume:r=>resumes.push(r),progress:(_,m)=>{if(m)samples.push(m);}});
    assert.equal(resumes[0].reason,reason);
    assert.equal(resumes[0].state,reason==='applied'?'resumed':'fallback');
    if (reason==='outside-range') assert.deepEqual(samples[0].seekable,[[0,0.25]]);
    assert.equal(await page.evaluate(()=>document.querySelector('video').ended),true);
  }
});

test('探测不播放，清单以 1 编号且无地址，双视频独立续播，结束后才提示外链', async t => {
  const page = await fixture(t, two + '<iframe src="about:blank"></iframe>');
  const items = await inspectMedia(page);
  assert.deepEqual(items.map(v=>[v.index,v.type,v.duration]), [[1,'video',1],[2,'video',1]]);
  assert.equal(items[0].legacyId, legacyId);
  assert.notEqual(items[0].mediaId, items[1].mediaId);
  assert.doesNotMatch(JSON.stringify(items), /https|token|sign|file=|invalid/);
  assert.deepEqual(await page.evaluate(()=>events), []);
  await page.route('**/modules/insertlink/**', r => r.fulfill({ contentType:'text/html', body:'link' }));
  await page.evaluate(()=>new Promise(resolve=>{
    const frame = document.querySelector('iframe');
    frame.onload = () => resolve();
    frame.src = 'https://link.invalid/modules/insertlink/index.html';
  }));
  const changes = [], points = new Map(), resumes = [];
  const result = await study(page, { stallMs:1000, onMedia:items=>changes.push(items),
    checkpoints:items.map(({type,mediaId,duration},i)=>({ type, mediaId:i ? mediaId : legacyId,
      duration, currentTime:i ? 0.3 : 0.4, ended:false })),
    checkpoint:p=>points.set(p.mediaId,p), onResume:r=>resumes.push([r.state,r.target]) });
  assert.match(result.manual, /外链/);
  assert.equal(result.reason,'external');
  assert.deepEqual(changes, [items]);
  assert.deepEqual(resumes, [['resumed',0.4],['resumed',0.3]]);
  assert.deepEqual(items.map(v=>points.get(v.mediaId)?.ended), [true,true]);
  assert.deepEqual(await page.evaluate(()=>events), [0,1].flatMap(i=>[[i,'seek'],[i,'play',1],[i,'end']]));
});

test('有断点的后项优先，未播放过的首项仍播放，全部本地 ended 时重新尝试', async t => {
  for (const allEnded of [false, true]) {
    const page = await fixture(t, two);
    const items = await inspectMedia(page);
    const checkpoints = allEnded ? items.map(v=>({...v,currentTime:1,ended:true}))
      : [{...items[1],currentTime:0.4,ended:false}];
    const result = await study(page,{stallMs:1000, checkpoints});
    assert.deepEqual(result, {});
    assert.deepEqual(await page.evaluate(()=>events.filter(e=>e[1]==='end').map(e=>e[0])), allEnded ? [0,1] : [1,0]);
  }
});

test('平台位置低于或高于断点均不干预，位置回退留下记录', async t => {
  for (const time of [0.15,0.55]) {
    const page = await fixture(t, player);
    await page.evaluate(async time => {
      const v = document.querySelector('video');
      v.currentTime = time;
      await new Promise(resolve => v.onseeked = resolve);
      events.length = 0;
      if (time > 0.4) v.addEventListener('playing',()=>{ v.currentTime=0; },{once:true});
    },time);
    const reports = [], resumes = [];
    await study(page, {stallMs:1000, report:s=>reports.push(s), onResume:r=>resumes.push(r),
      checkpoints:[{type:'video', mediaId:legacyId, duration:1, currentTime:0.4, ended:false}]});
    assert.deepEqual(resumes, []);
    assert.match(reports.join('\n'), time < 0.4 ? /低于本地断点/ : /高于本地断点[\s\S]*回退/);
    assert.equal(await page.evaluate(()=>events.filter(e=>e[1]==='seek').length), time < 0.4 ? 0 : 1);
  }
});

test('加载中更新时长和身份，进度变化不重复发送清单', async t => {
  const page = await fixture(t, '<audio muted></audio>');
  const changes = [];
  await study(page, {stallMs:2000, async onMedia(items) {
    changes.push(items);
    if (changes.length === 1) await page.evaluate(src => { document.querySelector('audio').src=src; }, source);
    if (items[0].duration === 1) await page.evaluate(()=>{
      Object.defineProperty(document.querySelector('audio'),'duration',{value:2});
    });
  }});
  assert.deepEqual(changes[0],[{type:'audio',index:1,mediaId:null,duration:null}]);
  assert.deepEqual(changes.filter(([v])=>v.duration).map(([v])=>v.duration),[1,2]);
  assert.deepEqual(changes.at(-1), await inspectMedia(page));
});

test('考试路径与考试标题优先于页面题目，均不进入测验', async t => {
  for (const [path, heading] of [['exam',''],['work','<h2>期末考试</h2>']]) {
    const page = await fixture(t, `${heading}<div class="TiMu">题目</div>`, `https://fixture.invalid/modules/${path}/`);
    const result = await study(page, {stallMs:500});
    assert.match(result.manual,/考试/);
    assert.equal(result.reason,'exam');
    assert.ok(!result.quiz);
  }
});

test('人工结果区分文档、讨论、测验和普通未知任务',async t=>{
  for (const [path,reason] of [['pdf','document'],['insertbbs','discussion'],['work','quiz'],['other','unknown']]) {
    const page=await fixture(t,'内容',`https://fixture.invalid/modules/${path}/`);
    const result=await study(page,{stallMs:120});
    assert.equal(result.reason,reason);
    assert.ok(result.manual);
    assert.equal(!!result.quiz,reason==='quiz');
  }
});

test('同一播放器自然结束后立即换源，分别记录两段的真实结束位置',async t=>{
  const page=await fixture(t,player);
  const [first]=await inspectMedia(page);
  await page.evaluate(()=>{
    const v=document.querySelector('video');
    v.addEventListener('ended',()=>{v.src=v.src.replace('file=1','file=2');},{once:true});
  });
  const ended=[], changes=[];
  await study(page,{stallMs:1200,signal:AbortSignal.timeout(25000),
    checkpoint:p=>{if(p.ended)ended.push(p.mediaId);},onMedia:items=>changes.push(items)});
  const [second]=await inspectMedia(page);
  assert.notEqual(first.mediaId,second.mediaId);
  assert.deepEqual(ended,[first.mediaId,second.mediaId]);
  assert.deepEqual(changes.filter(items=>items[0]?.duration),[[first],[second]]);
  assert.deepEqual(await page.evaluate(()=>events),[[0,'play',1],[0,'end'],[0,'play',1],[0,'end']]);
});

test('未播完时换源保留两个已有断点，回退采样和伪造结束事件均不覆盖原位置',async t=>{
  const page=await fixture(t,two);
  const items=await inspectMedia(page);
  const checkpoints=items.map((item,i)=>({...item,currentTime:i?0.6:0.85,ended:false}));
  const saved=structuredClone(checkpoints);
  await page.evaluate(()=>{
    const v=document.querySelector('video');
    Object.defineProperty(v,'seekable',{value:{length:0}});
    v.addEventListener('playing',()=>setTimeout(()=>{
      v.pause();
      v.dispatchEvent(new Event('ended'));
      v.src=v.src.replace('file=1','file=3');
    },350),{once:true});
  });
  const updates=[],changes=[];
  await assert.rejects(study(page,{stallMs:700,signal:AbortSignal.timeout(5000),checkpoints,
    checkpoint:p=>updates.push(p),onMedia:items=>changes.push(items)}),{retryable:true,message:/播放器消失或被替换/});
  assert.deepEqual(changes,[items]);
  assert.deepEqual(updates,[]);
  assert.deepEqual(checkpoints,saved);
});

test('启动播放后回执丢失时不在帧读取重试中重放',async t=>{
  const page=await fixture(t,player);
  const frame=page.mainFrame(), evaluate=frame.evaluate.bind(frame);
  const failure=new Error('Execution context was destroyed');
  let starts=0;
  frame.evaluate=async(fn,arg)=>{
    const result=await evaluate(fn,arg);
    if (fn.name==='startMedia') {
      starts++;
      throw failure;
    }
    return result;
  };
  await assert.rejects(study(page,{stallMs:1000}),e=>e===failure);
  assert.equal(starts,1);
  assert.equal(await evaluate(()=>document.querySelector('video').paused),true);
});
