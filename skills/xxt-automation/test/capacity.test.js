import test from 'node:test';
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { once } from 'node:events';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { limits, withCapacity } from '../src/capacity.js';
import { snapshot } from '../src/jobs.js';

function setup(t) {
  const dir = mkdtempSync(join(tmpdir(),'xxt-cap-'));
  t.after(()=>rmSync(dir,{recursive:true,force:true}));
  return dir;
}

test('多个进程争抢最后一个名额，异常退出后自动回收', {timeout:20000},async t=>{
  const root = setup(t);
  assert.equal(limits(root).maxRunning,3);
  await limits(root,1);
  const source = `import {withCapacity} from './src/capacity.js';
    await withCapacity(process.env.XXT_HOME,async()=>{
      process.send('ready');
      await new Promise(resolve=>process.once('message',resolve));
    }).catch(e=>process.send(e.code));`;
  const children = [0,1].map(()=>spawn(process.execPath,['--input-type=module','-e',source],{
    env:{...process.env,XXT_HOME:root},stdio:['ignore','ignore','inherit','ipc']
  }));
  t.after(()=>children.forEach(c=>c.kill()));
  const results = await Promise.all(children.map(c=>once(c,'message').then(([msg])=>msg)));
  assert.deepEqual([...results].sort(),['ELOCKED','ready']);
  assert.equal(limits(root).available,0);
  const winner = children[results.indexOf('ready')];
  const exited = once(winner,'exit');
  winner.kill('SIGKILL');
  await exited;
  assert.equal(limits(root).available,1);
  await assert.rejects(withCapacity(root,async()=>{throw Error('故障')}),/故障/);
  assert.equal(limits(root).running,0);
});

test('CLI 并发限制持久化，缩容保留已有任务',async t=>{
  const root = setup(t);
  function cli(code,...args){
    const p=spawnSync(process.execPath,['bin/xxt.js','limits',...args,'--json'],{encoding:'utf8',env:{...process.env,XXT_HOME:root}});
    assert.equal(p.status,code,p.stderr+p.stdout);
    return JSON.parse(p.stdout);
  }
  await withCapacity(root,()=>withCapacity(root,async()=>{
    const limit = cli(0,'--max-running','1');
    assert.equal(limit.running,2);
    assert.equal(limit.available,0);
    await assert.rejects(withCapacity(root,async()=>{}),{code:'ELOCKED'});
  }));
  cli(8,'--max-running','33');
  cli(8,'--account','a');
  assert.equal(cli(0).maxRunning,1);
});

test('过期心跳不报告正在播放，旧快照兼容，断点不暴露媒体标识',()=>{
  const task = {pid:process.pid,state:'running',media:{playing:true},checkpoint:{mediaId:'private',currentTime:42}};
  assert.equal(snapshot(task).stale,false);
  task.heartbeatAt = new Date(Date.now()-25000).toISOString();
  const data = snapshot(task);
  assert.ok(data.stale && data.active && !data.media.playing);
  assert.equal(data.checkpoint.currentTime,42);
  assert.ok(!JSON.stringify(data).includes('private'));
  assert.ok(!('checkpoints' in data));
  assert.equal(snapshot(task,true).checkpoints[0].currentTime,42);
  task.checkpoints=[task.checkpoint,{mediaId:'private',duration:50,currentTime:50,ended:true}];
  task.queue=[{name:'课程',cid:'1',clz:'2'}];
  task.results={'1:2':{items:{a:{name:'外链',state:'manual'}}}};
  const report=snapshot(task,true);
  assert.deepEqual(report.checkpoints.map(p=>[p.currentTime,p.ended]),[[42,false],[50,true]]);
  assert.ok(!JSON.stringify(report).includes('private'));
  assert.ok(report.requiresHuman && !report.waitingForHuman);
  assert.equal(snapshot({...task,state:'manual'}).waitingForHuman,true);
  task.heartbeatAt = new Date().toISOString();
  assert.equal(snapshot(task).stale,false);
});
