import test from 'node:test';
import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';
import { storage, exitCode } from '../src/store.js';

test('错误分类区分网络、页面、人工和未知故障',()=>{
  assert.equal(exitCode(new Error('net::ERR_CONNECTION_RESET')),6);
  assert.equal(exitCode({code:'STRUCTURE'}),7);
  assert.equal(exitCode({code:'MANUAL'}),4);
  assert.equal(exitCode(new Error('other')),1);
});

test('Agent 单条 JSON、后台握手、独占、停止恢复与报告', {timeout:180000}, async t => {
  const home = fs.mkdtempSync(path.join(os.tmpdir(),'xxt-agent-'));
  const db = storage(home);
  db.write('config',{settleMs:0});
  const trace=path.join(home,'launch-mode');
  fs.writeFileSync(trace,'');
  const launched=()=>JSON.parse(fs.readFileSync(trace,'utf8'));
  const call = async (expected,...args) => {
    const {stdout,code=0} = await promisify(execFile)(process.execPath,
      ['--import','./fixtures/offline.js','bin/xxt.js',...args,'--json'],
      {env:{...process.env,XXT_HOME:home},timeout:25000}).catch(e=>e);
    assert.equal(code,expected,stdout);
    assert.equal(stdout.trim().split('\n').length,1);
    assert.doesNotMatch(stdout,/https?:|_uid|storageState|cookies/);
    const result = JSON.parse(stdout);
    assert.equal(result.code,expected);
    assert.equal(result.ok,expected===0);
    return result;
  };
  const wait = async state => {
    // A deferred document still goes through a separate catalog review before lock release.
    const deadline=Date.now()+(state==='incomplete'?30000:10000);
    const locked=()=>fs.existsSync(path.join(home,'active.lock'));
    while (Date.now()<deadline) {
      const task=db.read('tasks');
      if (task?.state===state && (state==='manual'||!locked())) return;
      if (task && !task.pid && !locked() && task.state!==state) break;
      await sleep(100);
    }
    const task=db.read('tasks');
    assert.fail(`未进入 ${state}，实际状态 ${task?.state}，阶段 ${task?.phase}，锁 ${locked()}`);
  };
  t.after(async()=>{
    if (db.read('tasks')?.pid) {
      await call(0,'stop');
      for (let i=0;i<100 && fs.existsSync(path.join(home,'active.lock'));i++) await sleep(100);
    }
    fs.rmSync(home,{recursive:true,force:true});
  });
  await call(0,'init');
  const doctor=await call(0,'doctor');
  assert.equal(doctor.hasSession,false);
  assert.equal(doctor.headless,true);
  assert.equal(doctor.muted,true);
  assert.equal((await call(0,'status')).state,'idle');
  await call(8,'bad-command');
  await call(8,'logs','--tail','0');
  await call(8,'inspect');
  await call(3,'start','1','--background');
  await call(0,'login');
  assert.deepEqual(launched(),{headless:false,muted:true});
  assert.equal((await call(0,'list')).courses[0].completed,0);
  assert.deepEqual(launched(),{headless:true,muted:true});
  assert.equal((await call(0,'inspect','1')).course.chapters[0].name,'阅读');
  assert.equal((await call(0,'tasks','--pending')).tasks[0].type,'unknown');
  await call(8,'start','2','--background');
  // 普通文档不再阻塞队列，结束后仍保留待人工文档和 deferred 记录。
  const docStarted = await call(0,'start','1','--background');
  assert.ok(docStarted.active && docStarted.runId && docStarted.pid);
  await wait('incomplete');
  const docStatus = await call(0,'status');
  assert.equal(docStatus.state,'incomplete');
  assert.equal(docStatus.active,false);
  assert.equal(docStatus.waitingForHuman,false);
  assert.equal(docStatus.requiresHuman,true);
  const docReport = await call(0,'report');
  assert.equal(docReport.state,'incomplete');
  assert.equal(docReport.courses[0].state,'manual');
  assert.deepEqual(docReport.courses[0].manual.map(item=>[item.id,item.state,item.reason]),[['101','manual','document']]);
  assert.deepEqual(docReport.deferred.map(({courseId,chapterId,reason})=>({courseId,chapterId,reason})),
    [{courseId:'1:2',chapterId:'101',reason:'document'}]);
  assert.equal((await call(0,'next','--queue','agent')).task.type,'pdf');
  // 仅隔离 fixture 的显式本人验证会让队列等待，验证消失后继续回查。
  fs.writeFileSync(path.join(home,'verify-chapter'),'');
  const started = await call(0,'start','1','--background');
  assert.ok(started.active && started.runId && started.pid);
  await call(5,'start','1','--background');
  await wait('manual');
  const manual = await call(0,'status');
  assert.equal(manual.headless,true);
  assert.equal(manual.muted,true);
  assert.match(manual.detail,/resume --headed/);
  await call(8,'resume','--headed');
  assert.equal(manual.runId,started.runId);
  assert.equal(manual.requiresHuman,true);
  assert.equal(manual.chapter.type,'verification');
  assert.equal((await call(0,'logs','--tail','1')).lines.length,1);
  await call(0,'stop');
  await wait('stopped');
  await call(0,'stop');
  fs.unlinkSync(path.join(home,'verify-chapter'));
  fs.writeFileSync(path.join(home,'complete'),'');
  const resumed = await call(0,'resume','--background','--headed','--sound');
  assert.equal(resumed.headless,false);
  assert.equal(resumed.muted,false);
  assert.notEqual(resumed.runId,started.runId);
  await wait('done');
  assert.deepEqual(launched(),{headless:false,muted:false});
  const report = await call(0,'report');
  assert.equal(report.courses[0].chapters[0].state,'done');
  assert.deepEqual(report.deferred,[]);
  assert.equal((await call(0,'resume','--background')).runId,resumed.runId);
  await call(0,'start','1');
  fs.unlinkSync(path.join(home,'complete'));
  fs.writeFileSync(path.join(home,'audio'),'');
  const audio = await call(0,'start','1','--background');
  assert.equal(audio.headless,true);
  assert.equal(audio.muted,true);
  for (let i=0;i<150 && !(db.read('tasks').checkpoint?.currentTime>=2);i++) await sleep(100);
  await call(0,'stop');
  await wait('stopped');
  const point = (await call(0,'status')).checkpoint;
  assert.ok(point?.currentTime>=2 && point.type==='audio');
  assert.ok(!fs.existsSync(path.join(home,'seek')));
  for (const fault of ['disconnect-once','close-once']) fs.writeFileSync(path.join(home,fault),'');
  const restart = await call(0,'resume','--all','--background');
  assert.notEqual(restart.runId,audio.runId);
  for (let i=0;i<300 && !(db.read('tasks').media?.currentTime>point.currentTime);i++) {
    if (!db.read('tasks').pid) break;
    await sleep(100);
  }
  const logs = (await call(0,'logs')).lines;
  assert.equal(logs.filter(line=>line.includes('秒后重连')).length,2,logs.join('\n'));
  const position = Number(fs.readFileSync(path.join(home,'seek'),'utf8'));
  assert.deepEqual(launched(),{headless:true,muted:true});
  assert.ok(Math.abs(position-point.currentTime)<0.5,`${position} vs ${point.currentTime}`);
  assert.ok((await call(0,'status')).media.currentTime>point.currentTime);
  t.diagnostic(`断点 ${point.currentTime}s，新进程 seeked ${position}s`);
  await call(0,'stop');
  await wait('stopped');
  await call(0,'logout');
});

test('隔离 CLI 登录、列表、独占、人工处理、重读进度和退出', {timeout:60000}, async t => {
  const home = fs.mkdtempSync(path.join(os.tmpdir(),'xxt-test-'));
  const db = storage(home);
  db.write('config',{settleMs:0});
  const cli = (...args) => promisify(execFile)(process.execPath,['--import','./fixtures/offline.js','bin/xxt.js',...args],{
    env:{...process.env,XXT_HOME:home},timeout:35000
  });
  t.after(()=>fs.rmSync(home,{recursive:true,force:true}));
  await cli('login');
  assert.match((await cli('list')).stdout,/测试课程  章节 0\/1/);
  fs.writeFileSync(path.join(home,'verify-chapter'),'');
  const running = cli('start','1');
  t.after(()=>running.child.kill());
  running.catch(()=>{});
  for (let i=0;i<150 && db.read('tasks')?.state!=='manual';i++) await sleep(100);
  assert.match((await cli('status')).stdout,/待人工处理/);
  await assert.rejects(cli('start','1'), /占用会话/);
  fs.unlinkSync(path.join(home,'verify-chapter'));
  fs.writeFileSync(path.join(home,'complete'),'');
  await cli('resume');
  assert.match((await running).stdout,/平台已确认全部完成/);
  assert.equal(db.read('tasks').state,'done');
  await cli('logout');
  assert.equal(db.read('session'),undefined);
});

test('普通文档不阻塞队列，报告 deferred 并继续后续课程后回查未完成', {timeout:90000}, async t => {
  const home = fs.mkdtempSync(path.join(os.tmpdir(),'xxt-doc-'));
  const db = storage(home);
  db.write('config',{settleMs:0});
  const cli = (...args) => promisify(execFile)(process.execPath,['--import','./fixtures/offline.js','bin/xxt.js',...args,'--json'],{
    env:{...process.env,XXT_HOME:home},timeout:45000
  });
  t.after(()=>fs.rmSync(home,{recursive:true,force:true}));
  await cli('login');
  fs.writeFileSync(path.join(home,'second-course'),'');
  const started = JSON.parse((await cli('start','--all','--background')).stdout);
  assert.ok(started.active && started.runId && started.pid);
  for (let i=0;i<300 && !(db.read('tasks')?.state==='incomplete' && !fs.existsSync(path.join(home,'active.lock')));i++) await sleep(100);
  assert.equal(db.read('tasks')?.state,'incomplete');
  const status = JSON.parse((await cli('status')).stdout);
  assert.equal(status.state,'incomplete');
  assert.equal(status.active,false);
  assert.equal(status.waitingForHuman,false);
  assert.equal(status.requiresHuman,true);
  assert.equal(status.deferredCount,1);
  const report = JSON.parse((await cli('report')).stdout);
  assert.equal(report.state,'incomplete');
  assert.deepEqual(report.deferred.map(({courseId,chapterId,reason})=>({courseId,chapterId,reason})),
    [{courseId:'1:2',chapterId:'101',reason:'document'}]);
  assert.deepEqual(report.courses.map(c=>[c.id,c.state,c.completed,c.total]),
    [['1:2','manual',0,1],['3:4','done',1,1]]);
  assert.deepEqual(report.courses[0].manual.map(item=>[item.id,item.name,item.state,item.reason]),
    [['101','阅读','manual','document']]);
  assert.equal(report.courses[1].chapters[0].state,'done');
  assert.equal(JSON.parse((await cli('next','--queue','agent')).stdout).task.type,'pdf');
  const recheck = JSON.parse((await cli('report')).stdout);
  assert.equal(recheck.state,'incomplete');
  assert.equal(recheck.deferredCount,1);
  await cli('logout');
});
