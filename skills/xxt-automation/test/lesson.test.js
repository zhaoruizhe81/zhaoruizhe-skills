import { before, after, test } from 'node:test';
import assert from 'node:assert/strict';
import { chromium } from 'playwright';
import { study } from '../src/lesson.js';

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

async function fixture(t, body, module = 'video') {
  const page = await browser.newPage();
  t.after(() => page.close());
  await page.route('**/*', route => route.fulfill({ contentType: 'text/html; charset=utf-8', body }));
  await page.setContent(`<div style="height:1500px"></div><iframe src="https://fixture.invalid/ananas/modules/${module}/index.html"></iframe>`);
  return { page, frame: page.frames()[1] };
}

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

async function wav(frame) {
  return frame.evaluate(()=>{
    const buf=new ArrayBuffer(8044);
    const bytes=new DataView(buf);
    for(const [offset,text] of [[0,'RIFF'],[8,'WAVEfmt '],[36,'data']])
      [...text].forEach((ch,i)=>bytes.setUint8(offset+i,ch.charCodeAt(0)));
    for(const [offset,value] of [[4,8036],[16,16],[24,8000],[28,8000],[40,8000]]) bytes.setUint32(offset,value,true);
    for(const [offset,value] of [[20,1],[22,1],[32,1],[34,8]]) bytes.setUint16(offset,value,true);
    new Uint8Array(buf,44).fill(128);
    return 'data:audio/wav;base64,' + btoa(String.fromCharCode(...new Uint8Array(buf)));
  });
}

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
