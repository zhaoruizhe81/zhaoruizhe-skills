import test from 'node:test';
import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';

test('默认账号和 a 的后台任务、停止与注销相互隔离', {timeout:90000}, async t => {
  const home = fs.mkdtempSync(path.join(os.tmpdir(),'xxt-accounts-'));
  const exec = promisify(execFile);
  const call = async (expected,...args) => {
    const {stdout,stderr,code=0} = await exec(process.execPath,
      ['--import','./fixtures/offline.js','bin/xxt.js',...args,'--json'],
      {env:{...process.env,XXT_HOME:home},timeout:25000}).catch(e=>e);
    assert.equal(code,expected,stdout || stderr);
    const result = JSON.parse(stdout);
    assert.equal(result.code,expected);
    assert.equal(result.ok,expected===0);
    return result;
  };
  const names = ['a','default'];
  const cli = (account,...args) => call(0,...args,...(account==='default' ? [] : ['--account',account]));
  const pending = new Set();
  const stop = async account => {
    await cli(account,'stop');
    for (let i=0;i<15;i++) {
      const status = await cli(account,'status');
      if (!status.active) {
        pending.delete(account);
        return status;
      }
      await sleep(100);
    }
    assert.fail(`${account} 后台任务未退出`);
  };
  t.after(async()=>{
    const cleanup = await Promise.allSettled([...pending].map(stop));
    fs.rmSync(home,{recursive:true,force:true});
    for (const result of cleanup) if (result.status==='rejected') throw result.reason;
  });

  await call(0,'account','add','a');
  const listed = await call(0,'account','list');
  assert.deepEqual(listed.accounts.map(row=>row.account).sort(),names);

  // 显式本人验证让两个后台任务停在人工等待，普通文档不再承担阻塞测试。
  for (const account of names) {
    fs.writeFileSync(path.join(account==='default' ? home : path.join(home,'accounts',account),'verify-chapter'),'');
  }

  // 等两个启动命令都结束，避免一方失败时清理跑在另一方启动之前。
  const starts = await Promise.allSettled(names.map(async account => {
    await cli(account,'login');
    assert.equal((await cli(account,'list')).courses[0].name,'测试课程');
    pending.add(account);
    return cli(account,'start','1','--background');
  }));
  for (const result of starts) if (result.status==='rejected') throw result.reason;
  const [a,main] = starts.map(result=>result.value);
  assert.ok(a.runId && main.runId);
  assert.notEqual(a.runId,main.runId);
  assert.equal((await call(0,'limits','--max-running','1')).running,2);

  const deadline = Date.now()+20000;
  let rows;
  do {
    rows = (await call(0,'status','--all-accounts')).accounts;
    assert.deepEqual(rows.map(row=>row.account).sort(),names);
    if (rows.every(row=>row.state==='manual')) break;
    await sleep(200);
  } while (Date.now()<deadline);
  for (const row of rows) {
    assert.equal(row.runId,row.account==='a' ? a.runId : main.runId);
    assert.equal(row.state,'manual',row.account);
  }

  const checkDefault = async () => {
    const status = await call(0,'status');
    assert.equal(status.active,true);
    assert.equal(status.state,'manual');
    assert.equal(status.runId,main.runId);
  };
  const stopped = await stop('a');
  assert.equal(stopped.state,'stopped');
  assert.equal(stopped.runId,a.runId);
  await call(5,'resume','--account','a','--background');
  assert.equal((await cli('a','status')).runId,a.runId);
  await checkDefault();
  await cli('a','logout');
  assert.equal((await cli('a','status')).state,'idle');
  await call(3,'list','--account','a');
  await checkDefault();
  assert.equal((await stop('default')).state,'stopped');
  assert.equal((await call(0,'list')).courses[0].name,'测试课程');
});
