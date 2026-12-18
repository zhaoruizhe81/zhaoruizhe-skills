import test from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {storage} from '../src/store.js';
import {login,withPage,forget} from '../src/browser.js';
import '../fixtures/offline.js';

function setup(t) {
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-auth-'));
  process.env.XXT_HOME=home;
  t.after(()=>fs.rmSync(home,{recursive:true,force:true}));
  fs.writeFileSync(path.join(home,'form'),'');
  return storage(home);
}
const password=' mock-pass ';
test('CLI 密码登录、状态、验证码、参数校验和失败保留原身份',t=>{
  const db=setup(t);
  function call(code,args,input='') {
    const proc=spawnSync(process.execPath,['--import','./fixtures/offline.js','bin/xxt.js',...args,'--json'],{input,encoding:'utf8',timeout:15000});
    assert.doesNotMatch(proc.stdout+proc.stderr,/mock-pass|bad-pass|_uid/);
    assert.equal(proc.status,code,proc.stdout+proc.stderr);
    return JSON.parse(proc.stdout);
  }
  const args=['login','--username','student','--password-stdin'];
  assert.equal(call(3,['auth','status']).authenticated,false);
  call(8,args,'a\nb');
  call(8,[...args,'--qr'],password);
  call(8,['login','--remember']);
  assert.equal(call(0,args,password+'\r\n').method,'password');
  assert.equal(call(0,['auth','status']).authenticated,true);
  const saved=db.read('session');
  assert.doesNotMatch(JSON.stringify(saved),/mock-pass/);
  call(3,args,'bad-pass');
  assert.equal(call(4,['login','--password-stdin','--username','challenge'],password).verification.type,'slider');
  assert.deepEqual(db.read('session'),saved);
  fs.writeFileSync(path.join(db.home,'scan-qr'),'');
  assert.equal(call(0,['login','--qr']).method,'qr');
  fs.writeFileSync(path.join(db.home,'expired'),'');
  assert.equal(call(3,['auth','status']).authenticated,false);
});

test('自动重登仅一次、同身份恢复、拒绝身份变化、忘记凭据',async t=>{
  const db=setup(t);
  let record,reads=0,calls=0;
  const keyring={put:async(d,r,v)=>{record=v;},get:async()=>{reads++;return record;},drop:async()=>{record=null;}};
  await login(db,()=>{},{credentials:{username:'student',password},remember:true},keyring);
  const saved=db.read('session');
  assert.ok(saved.ref);
  const expire=()=>db.write('session',{...saved,state:{...saved.state,cookies:saved.state.cookies.filter(c=>c.name!=='fresh')}});
  fs.writeFileSync(path.join(db.home,'expired'),'');
  const run=()=>withPage(db,new AbortController().signal,async()=>++calls,false,{keyring});
  expire();
  await run();
  await run();
  assert.equal(reads,1);
  expire();
  record.username='other';
  await assert.rejects(run(),{code:'LOGIN'});
  assert.equal(calls,2);
  assert.equal(db.read('session').account,saved.account);
  assert.equal(db.read('session').disabled,true);
  await assert.rejects(run(),{code:'LOGIN'});
  assert.equal(reads,2);
  await forget(db,keyring);
  assert.equal(record,null);
  assert.equal(db.read('session').ref,undefined);
});
