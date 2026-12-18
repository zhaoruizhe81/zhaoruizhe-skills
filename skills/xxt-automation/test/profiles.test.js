import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { spawnSync } from 'node:child_process';
import { accounts } from '../src/accounts.js';
import { storage } from '../src/store.js';

function setup(t) {
  const home = fs.mkdtempSync(path.join(os.tmpdir(),'xxt-profiles-'));
  t.after(()=>fs.rmSync(home,{recursive:true,force:true}));
  const root = storage(home,()=>{});
  const cli = (code,...args) => {
    const p = spawnSync(process.execPath,['bin/xxt.js',...args,'--json'],{env:{...process.env,XXT_HOME:home},encoding:'utf8'});
    assert.equal(p.status,code,p.stdout+p.stderr);
    return JSON.parse(p.stdout);
  };
  return {home,root,cli,registry:accounts(root,()=>{})};
}

test('重复创建保留配置，别名校验拒绝目录穿越和链接',t=>{
  const {registry,home,root} = setup(t);
  assert.equal(registry.open('default'),root);
  assert.equal(registry.add('student-1'),true);
  const db = registry.open('student-1');
  db.write('config',{retries:0});
  assert.equal(registry.add('student-1'),false);
  assert.equal(registry.open('student-1').config().retries,0);
  assert.notEqual(root.config().retries,0);
  fs.symlinkSync(home,path.join(home,'accounts','linked'));
  for (const name of ['linked','../default','..','A','a/b','','a'.repeat(65)]) {
    assert.throws(()=>registry.add(name),{code:'ARGS'});
    assert.throws(()=>registry.open(name),{code:'ARGS'});
  }
  assert.deepEqual(registry.names(),['default','student-1']);
});

test('错误目标不会退回默认账号，跨账号日志和汇总故障隔离',t=>{
  const {registry,root,cli} = setup(t);
  root.write('tasks',{state:'stopped',queue:[]});
  for (const name of ['a','b']) {
    registry.add(name);
    registry.open(name).log(`only-${name}`);
  }
  cli(8,'logout','--account','missing');
  cli(8,'logout','--account','a','--account','b');
  cli(8,'status','--all-accounts','--account','a');
  assert.equal(cli(0,'status').state,'stopped');
  assert.equal(cli(0,'--account','b','logs').lines[0].endsWith('only-b'),true);
  assert.equal(cli(0,'logs','--account','a').lines.length,1);
  fs.writeFileSync(path.join(registry.open('a').home,'tasks.json'),'{');
  const rows = cli(1,'status','--all-accounts').accounts;
  assert.deepEqual(rows.map(r=>r.state),['stopped','error','idle']);
});
