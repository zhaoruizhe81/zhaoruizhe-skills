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
test('课表首页精确进入课程，凭据只提交一次，列表与离线课程共用完整快照',t=>{
  const db=setup(t);
  const mark=name=>fs.writeFileSync(path.join(db.home,name),'');
  mark('timetable');
  function call(...args) {
    const r=spawnSync(process.execPath,['--import','./fixtures/offline.js','bin/xxt.js',...args,'--json'],
      {input:args[0]==='login'?password:'',encoding:'utf8',timeout:30000});
    assert.ifError(r.error);
    assert.equal(r.status,0,r.stdout+r.stderr);
    assert.doesNotMatch(r.stdout,/courseid=|_uid|mock-pass/);
    return JSON.parse(r.stdout);
  }
  call('login','--username','student','--password-stdin');
  assert.deepEqual(call('courses').courses.map(c=>[c.index,c.id,c.observedAt]),[[1,'1:2',null],[2,'3:4',null]]);
  assert.equal(call('list','1').courses.length,1);
  assert.deepEqual(call('courses').courses.map(c=>[c.id,!!c.observedAt]),[['1:2',true],['3:4',false]]);
  mark('no-classes');
  assert.equal(call('auth','status').authenticated,true);
  assert.deepEqual(call('courses').courses,[]);
  assert.equal(fs.readFileSync(path.join(db.home,'sign-ins'),'utf8'),'1');
  assert.equal(fs.readFileSync(path.join(db.home,'opened-menu'),'utf8'),'111');
});
test('CLI 密码登录、状态、验证码、参数校验和失败保留原身份',t=>{
  const db=setup(t);
  const trace=path.join(db.home,'launch-mode');
  fs.writeFileSync(trace,'');
  const launched=()=>JSON.parse(fs.readFileSync(trace,'utf8'));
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
  assert.deepEqual(launched(),{headless:true,muted:true});
  assert.equal(call(0,['auth','status']).authenticated,true);
  const saved=db.read('session');
  assert.doesNotMatch(JSON.stringify(saved),/mock-pass/);
  call(3,args,'bad-pass');
  assert.equal(call(4,['login','--password-stdin','--username','challenge'],password).verification.type,'slider');
  assert.deepEqual(db.read('session'),saved);
  fs.writeFileSync(path.join(db.home,'scan-qr'),'');
  assert.equal(call(0,['login','--qr']).method,'qr');
  assert.deepEqual(launched(),{headless:false,muted:true});
  fs.writeFileSync(path.join(db.home,'late-expiry'),'');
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
  fs.writeFileSync(path.join(db.home,'late-expiry'),'');
  const run=()=>withPage(db,new AbortController().signal,async()=>++calls,false,{keyring});
  expire();
  await assert.rejects(withPage(db,new AbortController().signal,async()=>++calls,false,{probe:true,keyring}),{code:'AUTH'});
  assert.equal(reads,0);
  assert.equal(calls,0);
  await run();
  assert.equal(reads,1);
  assert.equal(calls,1);
  await assert.rejects(withPage(db,new AbortController().signal,async()=>{
    calls++;
    throw Object.assign(new Error('业务中途过期'),{code:'AUTH'});
  },false,{keyring}),{code:'AUTH'});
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

test('新上下文登录失效或身份变化时保留原会话、凭据和队列，重登失败不进入业务',async t=>{
  const db=setup(t);
  const credentials={username:'student',password};
  let writes=0,reads=0,calls=0;
  const keyring={put:async()=>writes++,drop:async()=>writes++,get:async()=>{reads++;return credentials;}};
  await login(db,()=>{},{credentials,remember:true},keyring);
  const saved=db.read('session');
  const keys=['courses','tasks','control'];
  for (const key of keys) db.write(key,{key});
  for (const marker of ['false-landing','switch-user','fake-login','transparent-space']) {
    const file=path.join(db.home,marker);
    fs.writeFileSync(file,'');
    const code=marker==='transparent-space'?'STRUCTURE':'LOGIN';
    await assert.rejects(login(db,()=>{},{credentials:{username:'other',password},remember:true},keyring),{code});
    assert.deepEqual(db.read('session'),saved);
    assert.equal(writes,1);
    for (const key of keys) assert.deepEqual(db.read(key),{key});
    fs.unlinkSync(file);
  }
  const stale={...saved,state:{...saved.state,cookies:saved.state.cookies.filter(c=>c.name!=='fresh')}};
  db.write('session',stale);
  for (const marker of ['expired','fake-login']) fs.writeFileSync(path.join(db.home,marker),'');
  await assert.rejects(withPage(db,new AbortController().signal,async()=>++calls,false,{keyring}),{code:'LOGIN'});
  assert.equal(reads,1);
  assert.equal(calls,0);
  assert.deepEqual(db.read('session'),{...stale,disabled:true});
});
