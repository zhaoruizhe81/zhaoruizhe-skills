import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { chromium } from 'playwright';
import { identity } from '../src/browser.js';
import { inCard } from '../src/card-context.js';
import { limits,withCapacity } from '../src/capacity.js';
import { learning } from '../src/learning.js';
import { study,inspectMedia } from '../src/lesson.js';
import { mediaAction } from '../src/single-media.js';
import { storage } from '../src/store.js';

function login(db,value) {
  const state={cookies:[{name:'_uid',value,domain:'.chaoxing.com',path:'/'}],origins:[]};
  const account=identity(state);
  db.write('session',{state,account});
  return account;
}

function setup(t) {
  const root=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-single-'));
  const db=storage(path.join(root,'account'),()=>{});
  const owner=login(db,'123');
  const index=learning(db,owner);
  t.after(async()=>{
    const job=db.read('media-job');
    try {
      if (job?.pid && job.pid!==process.pid) await mediaAction(db,'stop',job.taskId,{runId:job.runId});
    } finally {
      index.close();
      fs.rmSync(root,{recursive:true,force:true});
    }
  });
  index.catalog({cid:'1',clz:'2',name:'课堂'},[{id:'101',name:'音频'}]);
  db.write('config',{retries:1,settleMs:0});
  const mark=name=>fs.writeFileSync(path.join(db.home,name),'');
  // 只在子进程安装公共离线拦截器。后台 worker 必须同样继承该拦截器。
  function offline(source) {
    const result=spawnSync(process.execPath,['--import','./fixtures/offline.js','-'],{
      input:`import { storage } from './src/store.js';
        import { mediaAction } from './src/single-media.js';
        import { onlineReading } from './src/reading.js';
        const db=storage(undefined,()=>{});
        db.browserMode={headless:true,muted:false};
        const root=${JSON.stringify(root)};
        console.log(JSON.stringify(await (${source})));`,
      env:{...process.env,XXT_HOME:db.home},encoding:'utf8',timeout:120000,
    });
    assert.ifError(result.error && new Error(`${result.error.message} ${JSON.stringify(db.read('media-job'))}`));
    assert.equal(result.status,0,result.stderr);
    assert.doesNotMatch(result.stdout,/_uid|cookies|storageState/);
    return JSON.parse(result.stdout);
  }
  return {db,root,owner,index,mark,offline};
}

test('只读查询与身份、任务、批次守卫不启动浏览器，播放共用账号锁和全局容量',async t=>{
  const {db,root,index,owner}=setup(t);
  const [a,b]=index.media('1:2','101',['a','b'].map((mediaId,i)=>({mediaId,index:i+1,type:'audio',duration:30})));
  const [pdf]=index.discover('1:2','101',[{type:'pdf'}]);
  db.write('media-job',{owner,taskId:a,runId:'one',pid:process.pid,state:'running'});
  await db.exclusive(async()=>{
    assert.equal((await mediaAction(db,'inspect',a)).task.id,a);
    assert.equal((await mediaAction(db,'status',a)).active,true);
    assert.equal((await mediaAction(db,'status',b)).state,'idle');
    await assert.rejects(mediaAction(db,'stop',b),{code:'ARGS'});
    await assert.rejects(mediaAction(db,'pause',a,{runId:'old'}),{code:'ARGS'});
    await assert.rejects(mediaAction(db,'play',pdf),{code:'ARGS'});
    await assert.rejects(mediaAction(db,'play',b),{code:'ELOCKED'});
  });
  assert.equal(db.read('media-control'),undefined);
  db.remove('media-job');
  await limits(root,1);
  await withCapacity(root,async()=>{
    for (const background of [false,true]) await assert.rejects(mediaAction(db,'play',b,{root,background}),{code:'ELOCKED'});
  });
  assert.equal(db.read('media-job'),undefined);
  db.write('media-job',{owner,taskId:a,runId:'private',pid:process.pid,state:'running'});
  const other=learning(db,login(db,'456'));
  try {
    other.catalog({cid:'1',clz:'2',name:'课堂'},[{id:'101',name:'音频'}]);
    const [c]=other.media('1:2','101',[{mediaId:'a',type:'audio',index:1,duration:30}]);
    await assert.rejects(mediaAction(db,'status',a),{code:'ARGS'});
    assert.equal((await mediaAction(db,'status',c)).runId,null);
  } finally { other.close(); }
});

test('同一标签同一任务点内两段音频只播放指定片段，标签或绑定变更时不启动',async t=>{
  const browser=await chromium.launch({channel:'chromium',headless:true});
  t.after(()=>browser.close());
  const page=await browser.newPage({offline:true,serviceWorkers:'block'});
  await page.setContent('<div class="ans-attach-ct" jobid="one" data-done="false"><audio muted controls></audio><audio muted controls></audio></div>');
  const wav=Buffer.alloc(8044,128);
  wav.write('RIFF'); wav.write('WAVEfmt ',8); wav.write('data',36);
  for (const [i,n] of [[4,8036],[16,16],[24,8000],[28,8000],[40,8000]]) wav.writeUInt32LE(n,i);
  for (const [i,n] of [[20,1],[22,1],[32,1],[34,8]]) wav.writeUInt16LE(n,i);
  await page.evaluate(src=>Promise.all([...document.querySelectorAll('audio')].map(el=>new Promise(resolve=>{
    el.oncanplay=()=>resolve(); el.src=src;
  }))),`data:audio/wav;base64,${wav.toString('base64')}`);
  const [,second]=await inCard({id:'target'},()=>inspectMedia(page));
  const selected={type:'audio',mediaId:second.mediaId,pointId:second.point.id,duration:second.duration,check:async()=>{}};
  const seen=[];
  const play=(card,options={})=>inCard({id:card},()=>study(page,{signal:AbortSignal.timeout(20000),
    singleMedia:{...selected,...options},checkpoint:p=>seen.push(p)}));
  assert.equal((await play('other')).reason,'media_changed');
  assert.equal((await play('target',{pointId:'other'})).reason,'media_changed');
  assert.equal((await play('target')).ended,true);
  assert.deepEqual(await page.evaluate(()=>[...document.querySelectorAll('audio')].map(el=>el.played.length)),[0,1]);
  assert.equal(seen.at(-1).ended,true);
  assert.ok(seen.every(p=>p.mediaId===second.mediaId));
});

test('离线后台接管、暂停、续播、停止及前台重试，不覆盖同任务的批量断点',async t=>{
  const {db,root,index,mark,offline}=setup(t);
  mark('audio');
  offline(`onlineReading(db,{courseId:'1:2',chapterId:'101'})`);
  const [{id}]=index.tasks({queue:'playback'});
  const row=index.task(id);
  const point={type:'audio',mediaId:row.content.mediaId,currentTime:22,duration:30,ended:false};
  index.point('1:2','101',point,'batch');
  const before=index.checkpoints('batch');
  const batch={run:'batch',queue:[{cid:'1',clz:'2'}],checkpoints:before,state:'paused'};
  db.write('tasks',batch);
  db.write('control',{run:'batch',action:'stop'});
  mark('launch-mode');
  const start=offline(`mediaAction(db,'play','${id}',{root,background:true})`);
  const opts={runId:start.runId};
  assert.equal(start.active,true);
  assert.equal(limits(root).running,1);
  const until=Date.now()+45000;
  while (Date.now()<until) {
    const job=await mediaAction(db,'status',id,opts);
    if (!job.active || job.checkpoint?.currentTime>22) break;
    await delay(150);
  }
  const playing=await mediaAction(db,'status',id,opts);
  assert.ok(playing.checkpoint.currentTime>22,JSON.stringify(playing));
  assert.equal(JSON.parse(fs.readFileSync(path.join(db.home,'launch-mode'),'utf8')).muted,false);
  assert.equal((await mediaAction(db,'pause',id,opts)).state,'paused');
  assert.equal(limits(root).running,1);
  assert.equal((await mediaAction(db,'resume',id,opts)).runId,start.runId);
  const end=await mediaAction(db,'stop',id,opts);
  assert.equal(end.state,'stopped');
  assert.equal(end.active,false);
  assert.deepEqual(index.checkpoints('batch'),before);
  assert.deepEqual(db.read('tasks'),batch);
  assert.deepEqual(db.read('control'),{run:'batch',action:'stop'});
  db.write('media-job',{taskId:'other',runId:'other',state:'stopped'});
  assert.equal((await mediaAction(db,'inspect',id)).checkpoint.currentTime,end.checkpoint.currentTime);
  mark('disconnect-once');
  const result=offline(`mediaAction(db,'play','${id}',{root})`);
  assert.equal(result.retries,1,JSON.stringify(result));
  assert.equal(result.mediaResume.target,end.checkpoint.currentTime);
  assert.deepEqual([result.code,result.ended,result.confirmed,result.state],[2,true,false,'unconfirmed']);
  assert.equal(index.task(id).state,'unconfirmed');
  assert.deepEqual(index.checkpoints('batch'),before);
  assert.equal(limits(root).running,0);
  assert.equal((await mediaAction(db,'status',id)).code,0);
});
