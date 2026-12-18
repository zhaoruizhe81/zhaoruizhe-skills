import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { storage } from '../src/store.js';
import { workspace } from '../src/workspace.js';
import { identity } from '../src/browser.js';

function setup(t) {
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-workspace-'));
  t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
  const db=storage(dir);
  const state={cookies:[{name:'_uid',value:'123',domain:'.chaoxing.com',path:'/'}],origins:[]};
  db.write('session',{state,account:identity(state)});
  fs.writeFileSync(path.join(dir,'works'),'');
  return db;
}

test('同名课程与不同登录身份分开存放，不跟随目录链接',t=>{
  const db=setup(t);
  const owner='a'.repeat(64);
  const course={id:'1:2',name:'../'};
  const a=workspace(db,owner,course,'3');
  assert.notEqual(a.home,workspace(db,'b'.repeat(64),course,'3').home);
  assert.notEqual(a.home,workspace(db,owner,{id:'1:3'},'3').home);
  assert.throws(()=>workspace(db,owner,course,'../3'));
  fs.symlinkSync(a.home,path.join(path.dirname(a.home),'4'));
  assert.throws(()=>workspace(db,owner,course,'4'));
});

test('扫描与下载生成可解析清单，默认不打开详情',async t=>{
  const db=setup(t);
  const run=async (...args)=>{
    const {stdout}=await promisify(execFile)(process.execPath,['--import','./fixtures/offline.js','bin/xxt.js',...args,'--json'],{env:{...process.env,XXT_HOME:db.home}});
    assert.doesNotMatch(stdout,/SECRET|https?:|_uid/);
    return JSON.parse(stdout);
  };
  const all=await run('todo');
  assert.equal(all.tasks.length,3);
  assert.equal(storage(all.directory).read('progress').scanned,all.scanned);
  assert.equal(all.tasks[0].requirements,undefined);
  const selected=await run('todo','1','--details');
  assert.deepEqual(selected.tasks[0].requirements[0].formats,['pdf']);
  assert.equal(storage(all.directory).read('todo').updatedAt,all.updatedAt);
  const data=await run('work','1','1','--download');
  assert.equal(data.directory,selected.tasks[0].directory);
  assert.equal(data.materials.length,2);
  assert.equal(path.dirname(data.materials[0].path),path.join(data.directory,'materials'));
  assert.equal(fs.readFileSync(data.materials[0].path).subarray(0,3).toString(),'GIF');
  assert.deepEqual(storage(data.directory).read('manifest').materials,data.materials);
});

test('新页面核对暂存与提交，回执和平台不一致时不重试', async t=>{
  const db=setup(t);
  const env={...process.env,XXT_HOME:db.home};
  await promisify(execFile)(process.execPath,['--import','./fixtures/offline.js','--input-type=module','-e',`
    import assert from 'node:assert/strict';
    import {writeFileSync} from 'node:fs';
    import {storage} from './src/store.js';
    import {withPage} from './src/browser.js';
    import {confirmWork} from './src/works.js';
    const db=storage();
    await withPage(db,new AbortController().signal,async page=>{
      const check=(submitted,name='报告.pdf')=>confirmWork(page,{cid:'1',clz:'2',url:'https://mooc1.chaoxing.com/course'},
        {id:'1',title:'实验报告0'},1,{submitted,files:[name]},db.read('session').account);
      assert.equal((await check(false)).verified,true);
      await assert.rejects(check(false,'错误.pdf'),{code:'MANUAL'});
      await assert.rejects(check(true),{code:'MANUAL'});
      writeFileSync(db.home+'/submitted','');
      assert.equal((await check(true)).status,'已提交');
      assert.equal(page.context().pages().length,1);
    });`],{env});
});
