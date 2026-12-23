import { before, after, test } from 'node:test';
import assert from 'node:assert/strict';
import { chromium } from 'playwright';
import { inspectMedia, study } from '../src/lesson.js';
import { inspectChapter } from '../src/chapter-content.js';
import { inspectPoints } from '../src/points.js';

let browser, clip;
before(async () => {
  browser = await chromium.launch({ channel: 'chromium', headless: true });
  const page = await browser.newPage();
  // 在内存中录制短片，使用真实解码、播放时钟和 ended 事件。
  clip = await page.evaluate(async () => {
    const canvas = document.createElement('canvas');
    const ctx = canvas.getContext('2d');
    const recorder = new MediaRecorder(canvas.captureStream(25), { mimeType: 'video/webm' });
    const data = new Promise(resolve => { recorder.ondataavailable = e => resolve(e.data); });
    recorder.start();
    for (let i = 0; i < 12; i++) {
      ctx.fillRect(i * 10, 0, 10, 50);
      await new Promise(resolve => setTimeout(resolve, 50));
    }
    recorder.stop();
    const bytes = new Uint8Array(await (await data).arrayBuffer());
    return 'data:video/webm;base64,' + btoa(String.fromCharCode(...bytes));
  });
  await page.close();
});
after(() => browser?.close());

async function fixture(t, body, module = 'video', origin = 'https://fixture.invalid') {
  const page = await browser.newPage({ offline:true, serviceWorkers:'block' });
  t.after(() => page.close());
  await page.route('**/*', route => route.fulfill({ contentType: 'text/html; charset=utf-8', body }));
  await page.setContent(`<div style="height:1500px"></div><iframe src="${origin}/ananas/modules/${module}/index.html"></iframe>`);
  return { page, frame: page.frames()[1] };
}

test('混合同页只播放明确未完成的视频，跳过已完成和状态缺失的视频',async t=>{
  const {page,frame}=await fixture(t,['true','false',''].map((state,i)=>
    `<div class="ans-attach-ct" jobid="m${i}" data-done="${state}"><video muted src="${clip}"></video></div>`).join(''));
  const points=await inspectPoints(page);
  assert.deepEqual(points.map(p=>p.done),[true,false,null]);
  await study(page,{points,signal:AbortSignal.timeout(12000),stallMs:8000});
  assert.deepEqual(await frame.evaluate(()=>Array.from(document.querySelectorAll('video'),v=>v.ended)),[false,true,false]);
});

test('同页播放器切换前重新读取平台标记，不重播刚确认完成的下一项',async t=>{
  const {page,frame}=await fixture(t,[1,2].map(i=>
    `<div class="ans-attach-ct" jobid="m${i}" data-done="false"><video muted src="${clip}"></video></div>`).join(''));
  await frame.evaluate(()=>document.querySelector('video').addEventListener('ended',()=>{
    document.querySelector('[jobid="m2"]').dataset.done='true';
  }));
  await study(page,{signal:AbortSignal.timeout(12000),stallMs:8000});
  assert.deepEqual(await frame.evaluate(()=>Array.from(document.querySelectorAll('video'),v=>v.played.length)),[1,0]);
});

test('混合章节中的无归属预览视频不作为独立未完成任务启动',async t=>{
  const {page,frame}=await fixture(t,`<div class="ans-attach-ct ans-job-finished" data-type="article"><article>正文</article></div>
    <video muted src="${clip}"></video>`);
  await study(page,{signal:AbortSignal.timeout(12000),stallMs:8000});
  assert.equal(await frame.evaluate(()=>document.querySelector('video').played.length),0);
});

test('两个播放器地址未变时等待延迟任务标记，只启动待做项',async t=>{
  const {page,frame}=await fixture(t,[1,2].map(i=>
    `<div class="ans-attach-ct" jobid="m${i}"><video muted src="${clip}"></video></div>`).join(''));
  const inventory=[];
  const outcome=await study(page,{signal:AbortSignal.timeout(12000),stallMs:6000,onMedia:async items=>{
    inventory.push(items.map(m=>m.point?.done));
    if (inventory.length===1) await frame.evaluate(()=>{
      setTimeout(()=>{
        document.querySelector('[jobid="m1"]').dataset.done='true';
        document.querySelector('[jobid="m2"]').dataset.done='false';
      },420);
    });
  }});
  assert.deepEqual(outcome,{});
  assert.deepEqual(inventory[0],[null,null]);
  assert.deepEqual(inventory.at(-1),[true,false]);
  assert.deepEqual(await frame.evaluate(()=>Array.from(document.querySelectorAll('video'),v=>v.ended)),[false,true]);
});

test('同章多视频的状态始终未知时返回明确原因，不用目录数字猜测',async t=>{
  const {page,frame}=await fixture(t,[1,2].map(i=>
    `<div class="ans-attach-ct" jobid="m${i}"><video muted src="${clip}"></video></div>`).join(''));
  const result=await study(page,{signal:AbortSignal.timeout(8000),stallMs:700});
  assert.equal(result.reason,'media_state_unknown');
  assert.deepEqual(await frame.evaluate(()=>Array.from(document.querySelectorAll('video'),v=>v.played.length)),[0,0]);
});

test('目录测验标题不阻塞视频，同页真测验在视频结束后返回',async t=>{
  const {page,frame}=await fixture(t,`<video muted src="${clip}"></video><div class="TiMu">题目</div>`);
  await page.evaluate(()=>document.body.prepend('2.5 视频 2.6 章节测验'));
  const outcome=await study(page,{signal:AbortSignal.timeout(12000),stallMs:8000,report:()=>{}});
  assert.equal(await frame.evaluate(()=>document.querySelector('video').ended),true);
  assert.equal(outcome.quiz,true);
});
test('iframe 内两个视频依次以正常速度自然结束', async t => {
  const { page, frame } = await fixture(t, `<video muted src="${clip}"></video>`.repeat(2));
  await page.evaluate(()=>document.body.insertAdjacentHTML('afterbegin','<audio id="auditionAudio" hidden src=""></audio>'));
  await page.evaluate(()=>document.body.prepend('2.5 视频 2.6 章节测验'));
  await frame.evaluate(() => {
    window.events = [];
    document.querySelectorAll('video').forEach((v, i) => {
      v.playbackRate = 2;
      for (const type of ['playing', 'seeking', 'ended'])
        v.addEventListener(type, () => events.push([i, type, v.playbackRate]));
    });
  });
  const reports = [], samples = [];
  assert.deepEqual(await study(page, { stallMs: 1200, report: text => reports.push(text),
    progress:(type,media)=>samples.push([type,media]) }), {});
  assert.ok(samples.some(([type,m])=>type==='video' && m?.playing && m.currentTime>0));
  assert.deepEqual(samples.at(-1),['video',null]);
  assert.equal(reports.length, 2);
  assert.deepEqual(await frame.evaluate(() => events), [
    [0, 'playing', 1], [0, 'ended', 1], [1, 'playing', 1], [1, 'ended', 1],
  ]);
});

test('先插入空 src 再填充地址的播放器可正常播放', async t => {
  const {page,frame}=await fixture(t,'<video muted src=""></video>');
  await frame.evaluate(url=>{setTimeout(()=>{document.querySelector('video').src=url;},350);},clip);
  assert.deepEqual(await study(page,{stallMs:3000}),{});
  assert.equal(await frame.evaluate(()=>document.querySelector('video').ended),true);
});

async function wav(frame,samples=8000) {
  return frame.evaluate(samples=>{
    const buf=new ArrayBuffer(samples+44);
    const bytes=new DataView(buf);
    for(const [offset,text] of [[0,'RIFF'],[8,'WAVEfmt '],[36,'data']])
      [...text].forEach((ch,i)=>bytes.setUint8(offset+i,ch.charCodeAt(0)));
    for(const [offset,value] of [[4,samples+36],[16,16],[24,8000],[28,8000],[40,samples]]) bytes.setUint32(offset,value,true);
    for(const [offset,value] of [[20,1],[22,1],[32,1],[34,8]]) bytes.setUint16(offset,value,true);
    new Uint8Array(buf,44).fill(128);
    return 'data:audio/wav;base64,' + btoa(String.fromCharCode(...new Uint8Array(buf)));
  },samples);
}

async function loadAudio(frame,source) {
  await frame.evaluate(async src=>{
    window.events=[];
    await Promise.all([...document.querySelectorAll('audio')].map((v,i)=>new Promise((resolve,reject)=>{
      v.onplaying=()=>events.push([i,'playing']);
      v.onended=()=>events.push([i,'ended']);
      v.oncanplay=()=>resolve();
      v.onerror=()=>reject(new Error('测试音频加载失败'));
      v.src=src;
    })));
  },source);
}

test('受控卡片仅含普通听力素材时，清单和执行均排除素材，传入空任务列表也不启动',async t=>{
  const property={_jobid:'original',objectid:'asset'};
  const setting={control:true,defaults:{clazzId:12},attachments:[{type:'audio',property,isPassed:false}]};
  const {page,frame}=await fixture(t,`<script>window.AttachmentSetting=${JSON.stringify(setting)}</script>
    <iframe class="insertaudio" data='${JSON.stringify(property)}' srcdoc="<audio muted controls></audio>"></iframe>`,
    'cards','https://mooc1.chaoxing.com');
  const child=frame.childFrames()[0];
  await child.evaluate(src=>{document.querySelector('audio').src=src;},await wav(child));
  const {points,items}=await inspectChapter(page,undefined,0);
  assert.equal(points[0].resource,true);
  assert.deepEqual(items,[]);
  assert.deepEqual(await inspectMedia(page,points),[]);
  assert.deepEqual(await inspectMedia(page,[]),[]);
  assert.deepEqual(await inspectMedia(page),[]);
  const seen=[];
  const result=await study(page,{points:[],stallMs:1200,onStart:()=>assert.fail('普通素材被启动'),
    onMedia:(items,points)=>seen.push(...items,...points)});
  assert.deepEqual(result,{});
  assert.deepEqual(seen,[]);
  assert.equal(await child.evaluate(()=>document.querySelector('audio').played.length),0);
});

test('听力测验的题干、内嵌播放器与试听不进入播放清单，保留测验提示',async t=>{
  const {page,frame}=await fixture(t,`<div class="questionLi">Listen and choose
    <div class="ans-attach-ct" jobid="inside" data-done="false"><audio controls></audio></div>
    <iframe jobid="question" srcdoc="<audio controls></audio>"></iframe></div>
    <audio id="auditionAudio"></audio><audio id="audio1_html5_white"></audio>
    <audio controls></audio>`, 'work');
  assert.deepEqual(await inspectPoints(page),[]);
  assert.deepEqual(await inspectMedia(page),[]);
  const outcome=await study(page,{stallMs:600,onStart:()=>assert.fail('意外启动题干音频')});
  assert.equal(outcome.reason,'quiz');
  for (const f of [frame,...frame.childFrames()]) assert.equal(await f.evaluate(()=>[...document.querySelectorAll('audio')].every(a=>!a.played.length)),true);
});

test('同一任务容器内的测验前置听力保留测验归属，不继承待做标记启动',async t=>{
  const {page}=await fixture(t,`<div class="ans-attach-ct" title="听力音频" jobid="quiz" data-done="false">
    <audio controls></audio><div class="questionLi">Listen and choose</div></div>`, 'cards');
  const points=await inspectPoints(page);
  assert.deepEqual(points.map(p=>[p.type,p.assigned,p.done,p.mediaSlots.length]),[['quiz',true,false,0]]);
  assert.deepEqual(await inspectMedia(page,points),[]);
  assert.equal((await study(page,{points,stallMs:1000})).reason,'quiz');
});

test('听力同页按任务归属自然顺播，跳过题干、试听、普通音频和已完成任务',async t=>{
  const {page,frame}=await fixture(t,`<div class="TiMu">题干<audio controls muted></audio>
      <iframe srcdoc="<audio controls></audio>"></iframe></div>
    <audio controls muted></audio>
    <div class="ans-attach-ct" jobid="group" data-done="false"><audio muted></audio>
      <audio muted data-preview="true"></audio><audio muted></audio></div>
    <div class="ans-attach-ct" jobid="completed" data-done="true"><audio muted></audio></div>
    <div class="ans-attach-ct" jobid="next" data-done="false"><audio muted></audio></div>`, 'audio');
  await loadAudio(frame,await wav(frame,1600));
  const points=await inspectPoints(page);
  assert.deepEqual(points.map(p=>p.mediaSlots.map(s=>s.index)),[[2,4],[5],[6]]);
  const media=await inspectMedia(page,points);
  assert.deepEqual(media.map(m=>m.point.id),[points[0].id,points[0].id,points[1].id,points[2].id]);
  assert.equal(new Set(media.map(m=>m.mediaId)).size,4);
  const result=await study(page,{points,signal:AbortSignal.timeout(30000),stallMs:4000});
  assert.equal(result.reason,'quiz');
  assert.deepEqual(await frame.evaluate(()=>events),[2,4,6].flatMap(i=>[[i,'playing'],[i,'ended']]));
});

test('同一宿主的前段已自然结束时只续播后一段，独立未完成任务仍以平台为准',async t=>{
  const {page,frame}=await fixture(t,`<iframe jobid="group" class="insertaudio" data-done="false"
    srcdoc="<audio muted></audio><audio muted></audio>"></iframe>
    <div class="ans-attach-ct" jobid="individual" data-done="false"><audio muted controls></audio></div>`, 'audio');
  const child=frame.childFrames()[0];
  const source=await wav(frame,1600);
  for (const f of [frame,child]) await loadAudio(f,source);
  const media=await inspectMedia(page);
  assert.deepEqual(media.map(m=>m.point.frame===child),[true,true,false]);
  const group=media.filter(m=>m.point.frame===child);
  assert.equal(group.length,2);
  const checkpoints=[group[0],media.find(m=>m.point.frame===frame)].map(m=>({...m,currentTime:m.duration,ended:true}));
  assert.deepEqual(await study(page,{checkpoints,signal:AbortSignal.timeout(30000),stallMs:4000}),{});
  assert.deepEqual(await child.evaluate(()=>[...document.querySelectorAll('audio')].map(v=>v.ended)),[false,true]);
  assert.equal(await frame.evaluate(()=>document.querySelector('audio').ended),true);
});

test('补漏仅启动名单内明确待做的任务，跳过已播完断点、未知、未指派及已完成项',async t=>{
  const hosts=['jobid="target" data-done="false"','jobid="ended" data-done="false"',
    'jobid="unknown"','data-done="false"','jobid="done" data-done="true"','jobid="outside" data-done="false"'];
  const {page,frame}=await fixture(t,hosts.map(attrs=>`<div class="ans-attach-ct" ${attrs}><audio muted controls></audio></div>`).join(''),'audio');
  await loadAudio(frame,await wav(frame,1600));
  const points=await inspectPoints(page);
  const [,ended]=await inspectMedia(page,points);
  const checkpoints=[{...ended,currentTime:ended.duration,ended:true}];
  const repairPointIds=points.slice(0,-1).map(p=>p.id);
  const opts={points,checkpoints,repair:true,repairPointIds,signal:AbortSignal.timeout(20000)};
  assert.deepEqual(await study(page,{...opts,repairPointIds:[]}),{});
  assert.deepEqual(await frame.evaluate(()=>events),[]);
  assert.deepEqual(await study(page,opts),{});
  assert.deepEqual(await frame.evaluate(()=>events),[[0,'playing'],[0,'ended']]);
  assert.deepEqual(await study(page,{...opts,repairPointIds:undefined}),{});
  assert.deepEqual(await frame.evaluate(()=>events),[[0,'playing'],[0,'ended'],[5,'playing'],[5,'ended']]);
});

test('补漏遇到无标记播放器、未知任务及未装载模块时立即返回，不等待任务状态刷新',async t=>{
  const {page,frame}=await fixture(t,'<audio muted></audio>','audio');
  const options={repair:true,stallMs:30000,signal:AbortSignal.timeout(6000),onStart:()=>assert.fail('补漏误启动')};
  assert.deepEqual(await study(page,options),{});
  await frame.evaluate(()=>{document.body.innerHTML='<div class="ans-attach-ct" jobid="unknown"><audio controls></audio></div>';});
  let inspections=0;
  assert.deepEqual(await study(page,{...options,onMedia:()=>{inspections++;}}),{});
  assert.equal(inspections,1);
  await frame.evaluate(()=>document.body.replaceChildren());
  assert.deepEqual(await study(page,options),{});
});

test('音频模块正常播放到结束', async t => {
  const {page,frame}=await fixture(t,'<audio muted></audio><audio id="audio1_html5_white"></audio>','audio');
  await frame.evaluate(src=>{document.querySelector('audio').src=src;},await wav(frame));
  const reports=[], samples=[];
  await study(page,{stallMs:3000,report:text=>reports.push(text),progress:(type,m)=>samples.push([type,m])});
  assert.ok(samples.some(([type,m])=>type==='audio' && m?.playing && m.duration===1 && m.currentTime>0 && m.currentTime<1));
  assert.deepEqual(samples.at(-1),['audio',null]);
  assert.equal(reports.length,1);
  assert.match(reports[0],/音频/);
  assert.equal(await frame.evaluate(()=>document.querySelector('audio').ended),true);
});

for (const tag of ['video','audio']) test(`${tag} 实播断点只恢复对应媒体，保留平台位置并尊重不可定位`, async t=>{
  const {page,frame}=await fixture(t,'',tag);
  const src=await wav(frame);
  async function load(mode) {
    await frame.evaluate(async ({tag,src,mode})=>{
      const v=document.createElement(tag);
      document.body.replaceChildren(v);
      v.muted=true;
      v.src=src;
      await new Promise(resolve=>v.oncanplay=resolve);
      if (mode==='platform') {
        v.currentTime=0.15;
        await new Promise(resolve=>v.onseeked=resolve);
      }
      if (mode==='blocked') Object.defineProperty(v,'seekable',{value:{length:0}});
      if (mode==='different') v.id='other';
      window.events=[];
      v.onseeking=()=>events.push('seek');
      v.onplaying=()=>events.push(v.playbackRate);
    },{tag,src,mode});
  }
  await load();
  const controller=new AbortController();
  let point;
  await assert.rejects(study(page,{signal:controller.signal,stallMs:1000,checkpoint(p){
    if (p.currentTime>0.3) { point=p; controller.abort(); }
  }}),{name:'AbortError'});
  assert.equal(point.type,tag);
  assert.ok(point.currentTime<1 && !point.ended);
  assert.match(point.mediaId,/^[a-f0-9]{64}$/);
  for (const mode of ['resume','platform','blocked','different']) {
    await load(mode);
    const samples=[],resumes=[];
    await study(page,{stallMs:1000,checkpoints:[point],checkpoint:p=>samples.push(p),onResume:r=>resumes.push(r.state)});
    assert.deepEqual(resumes,mode==='resume'?['resumed']:mode==='blocked'?['fallback']:[]);
    assert.deepEqual(await frame.evaluate(()=>events),mode==='resume'?['seek',1]:[1],mode);
    assert.equal(samples.at(-1)?.ended,true);
    if (mode==='resume') {
      assert.ok(samples[0].currentTime>point.currentTime);
      await load();
      await study(page,{checkpoints:[samples.at(-1)]});
      assert.deepEqual(await frame.evaluate(()=>events),[1]);
    }
  }
});

test('多媒体恢复加载 preload=none 的后项，跳过自然结束的前项且不回播',async t=>{
  const {page,frame}=await fixture(t,'','audio');
  const src=await wav(frame);
  const load=()=>frame.evaluate(src=>{
    window.events=[];
    document.body.innerHTML='<audio muted preload="none"></audio>'.repeat(2);
    document.querySelectorAll('audio').forEach((v,i)=>{
      v.src=src;
      v.onplaying=()=>events.push(i);
      v.onseeking=()=>events.push('seek');
    });
  },src);
  await load();
  const points=new Map(), controller=new AbortController();
  await assert.rejects(study(page,{signal:controller.signal,stallMs:1200,checkpoint(p){
    points.set(p.mediaId,p);
    if (points.size===2 && !p.ended) controller.abort();
  }}),{name:'AbortError'});
  assert.deepEqual([...points.values()].map(p=>p.ended),[true,false]);
  await load();
  await study(page,{stallMs:1800,checkpoints:[...points.values()]});
  assert.deepEqual(await frame.evaluate(()=>events),['seek',1]);
});

test('播放期间取消会暂停视频并原样抛出 reason', async t => {
  const { page, frame } = await fixture(t, `<video muted src="${clip}"></video>`);
  const controller = new AbortController();
  const reason = new Error('用户停止');
  await page.exposeFunction('stopPlayback', () => controller.abort(reason));
  await frame.evaluate(() => document.querySelector('video').addEventListener('playing', () => window.stopPlayback()));
  const result = assert.rejects(study(page, { signal: controller.signal }), e => e === reason);
  await result;
  assert.equal(await frame.evaluate(() => {
    const v = document.querySelector('video');
    return v.paused && !v.ended;
  }), true);
});

test('已加载视频被暂停后按卡顿处理，不反复强制播放', async t => {
  const { page } = await fixture(t, `<video muted src="${clip}" onplaying="this.pause()"></video>`);
  await assert.rejects(study(page, { stallMs: 250 }), { retryable: true, message: /卡顿/ });
});

test('视频模块未创建播放器时加载超时可重试', async t => {
  const { page } = await fixture(t, '加载中');
  await assert.rejects(study(page, { stallMs: 150 }), { retryable: true, message: /加载超时/ });
});

test('iframe 登录失效返回 AUTH', async t => {
  const { page } = await fixture(t, '请重新登录');
  await assert.rejects(study(page), { code: 'AUTH' });
});

test('视频播放时外层页面弹出验证，暂停并交还用户', async t => {
  const { page, frame } = await fixture(t, `<video muted src="${clip}" onplaying="parent.postMessage('verify','*')"></video>`);
  await page.evaluate(() => window.addEventListener('message', event => {
    if (event.data === 'verify') document.body.prepend('请完成人脸验证');
  }));
  const samples=[];
  const result = await study(page, { stallMs: 800, progress:(...args)=>samples.push(args) });
  assert.deepEqual(samples.at(-1),['verification',null]);
  assert.match(result.manual, /验证/);
  assert.equal(result.verification, true);
  assert.equal(await frame.evaluate(() => document.querySelector('video').paused), true);
});

for (const [module, text, reason] of [
  ['pdf', '下一页', /阅读文档/], ['work', '提交', /作业/], ['video', '请输入验证码', /验证码/], ['insertbbs','讨论区',/讨论任务/], ['other', '讨论', /未知/],
]) {
  test(`${module} 交由人工操作，保留原页面`, async t => {
    const { page, frame } = await fixture(t, `<button onclick="this.remove()">${text}</button>`, module);
    const samples=[];
    const result = await study(page, { stallMs: 150, progress:(...args)=>samples.push(args) });
    const type={pdf:'document',work:'quiz',video:'verification',insertbbs:'discussion',other:'unknown'}[module];
    assert.deepEqual(samples.at(-1),[type,null]);
    assert.match(result.manual, reason);
    if (module === 'pdf') assert.ok(await page.evaluate(() => scrollY > 0));
    assert.equal(await frame.locator('button').count(), 1);
  });
}
