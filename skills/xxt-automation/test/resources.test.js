import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {spawnSync} from 'node:child_process';

function setup(t) {
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-resources-'));
  t.after(()=>fs.rmSync(home,{recursive:true,force:true}));
  const mark=name=>fs.writeFileSync(path.join(home,name),'');
  const run=(code,...args)=>{
    const r=spawnSync(process.execPath,['--import','./fixtures/offline.js','bin/xxt.js',...args,'--json'],
      {env:{...process.env,XXT_HOME:home},encoding:'utf8',timeout:40000});
    assert.ifError(r.error);
    assert.equal(r.status,code,r.stdout+r.stderr);
    assert.doesNotMatch(r.stdout+r.stderr,/SECRET|https?:\/\/|_uid/);
    return JSON.parse(r.stdout).data;
  };
  mark('resources');
  run(0,'login');
  return {run,mark,requests:path.join(home,'resource-requests')};
}

test('课程资料列表跨页、子文件夹、带登录态点击原生下载按钮，不请求受限直链',t=>{
  const {run,requests}=setup(t);
  fs.unlinkSync(path.join(path.dirname(requests),'courses.json'));
  const list=run(0,'resources','测试课程');
  assert.deepEqual(run(0,'courses').courses.map(c=>c.name),['测试课程']);
  assert.deepEqual(list.files.map(f=>[f.name,f.kind,f.page]),[['实验','folder',1],['手册 v2.pdf','file',1],['只读.pdf','file',1],['课件.zip','file',2]]);
  assert.deepEqual(run(0,'resources','1:2','--folder','实验').files.map(f=>f.name),['课件.zip']);
  assert.ok(!fs.existsSync(requests));
  const {file}=run(0,'resources','1','--download','手册 v2.pdf');
  assert.equal(file.name,'手册 v2.pdf');
  assert.equal(fs.readFileSync(file.path,'utf8'),'%PDF-1.5 manual');
  assert.equal(fs.statSync(file.path).mode&0o777,0o600);
  assert.equal(fs.readFileSync(requests,'utf8'),'/native');
});

test('跨页重名、文件名不完整、只读和伪装为附件的登录页都不会落盘',t=>{
  const {run,mark,requests}=setup(t);
  run(8,'resources','1','--download','手册');
  run(7,'resources','1','--download','只读.pdf');
  assert.ok(!fs.existsSync(requests));
  mark('login-html');
  run(7,'resources','1','--download','手册 v2.pdf');
  mark('duplicate');
  run(8,'resources','1','--download','手册 v2.pdf');
  assert.equal(fs.readFileSync(requests,'utf8'),'/native');
  assert.deepEqual(fs.readdirSync(path.dirname(requests),{recursive:true}).filter(f=>f.endsWith('.pdf')),[]);
});
