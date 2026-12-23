import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {spawnSync} from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {identity} from '../src/browser.js';
import {storage} from '../src/store.js';
import {learning} from '../src/learning.js';
import {capabilities} from '../src/actions.js';

function site(t,...markers) {
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-evidence-'));
  t.after(()=>fs.rmSync(home,{recursive:true,force:true}));
  const db=storage(home), state={cookies:[{name:'_uid',domain:'.chaoxing.com',value:'123',path:'/'}],origins:[]};
  const owner=identity(state);
  db.write('session',{account:owner,state});
  for (const marker of ['evidence','chapter-quiz',...markers]) fs.writeFileSync(path.join(home,marker),'');
  function run(args,code=0) {
    const proc=spawnSync(process.execPath,['--import','./fixtures/offline.js','bin/xxt.js',...args.split(' '),'--json'],
      {env:{...process.env,XXT_HOME:home},encoding:'utf8',timeout:60000});
    assert.ifError(proc.error);
    assert.equal(proc.status,code,proc.stdout+proc.stderr);
    assert.doesNotMatch(proc.stdout,/SECRET|_uid|chaoxing\.com|隐藏卷头/);
    assert.ok(!fs.existsSync(path.join(home,'attempts')));
    const result=JSON.parse(proc.stdout);
    assert.equal(result.code,code);
    return result.data;
  }
  return {home,owner,db,run};
}

test('首次已绿章按班级和章节核实，待完成与已完成两份卷独立，截图逐卷归属',t=>{
  const {run,home}=site(t,'complete');
  const {catalog,page,visual,conflicts,gaps}=run('evidence 1:2 101');
  assert.deepEqual([catalog.name,catalog.greenCheck,catalog.points],['8.8 章节测验',true,null]);
  assert.deepEqual(page.sheets.map(s=>[s.status,s.attemptScore,s.finalScore]),[['pending',null,null],['completed',94,97.5]]);
  assert.deepEqual(conflicts,[{reason:'green-with-pending',sheet:1}]);
  assert.deepEqual(gaps,[]);
  assert.equal(visual.mode,'browser');
  assert.deepEqual(visual.screenshots.map(s=>[s.kind,s.sheet]),[['catalog',undefined],['header',1],['header',2],['title',2],['score',2]]);
  for (const {path:file} of visual.screenshots) {
    assert.ok(file.startsWith(path.join(home,'workspace')+path.sep));
    assert.equal(fs.statSync(file).mode&0o777,0o600);
    assert.equal(fs.readFileSync(file).subarray(1,4).toString(),'PNG');
  }
  assert.equal(fs.readdirSync(home,{recursive:true}).some(f=>/learning\.db|quiz\.json/.test(f)),false);
});

test('按任务 ID 核对同卷，0 个标记不丢失，保留原任务状态',t=>{
  const {db,owner,run}=site(t);
  const index=learning(db,owner);
  t.after(()=>index.close());
  index.catalog({cid:'1',clz:'2',name:'测试课程'},[{id:'101',name:'历史目录',points:1}]);
  const quizId=createHash('sha256').update(JSON.stringify([['quiz','second']])).digest('hex');
  const [id]=index.quizzes('1:2','101',[{quizId,fingerprint:'old',complete:true,questions:[]}]);
  const before=index.task(id);
  assert.ok(capabilities(db,id).actions.includes('page evidence'));
  const result=run(`page evidence ${id}`);
  assert.equal(result.catalog.points,0);
  assert.equal(result.page.targetSheet,2);
  assert.equal(result.page.sheets[1].status,'completed');
  assert.deepEqual(index.task(id),before);
});

test('暂无内容保留原图，不推断已交。验证页和非法标识不写图',t=>{
  const {run,home}=site(t,'empty');
  const data=run('evidence 1:2 101');
  assert.deepEqual(data.page.sheets,[]);
  assert.ok(data.gaps.some(g=>g.reason==='empty-page'));
  assert.deepEqual(data.visual.screenshots.map(s=>s.kind),['catalog','empty']);
  const files=()=>fs.readdirSync(home,{recursive:true}).filter(f=>f.endsWith('.png'));
  const before=files();
  fs.writeFileSync(path.join(home,'challenge'),'');
  run('evidence 1:2 101',4);
  run('evidence 1:2 ../101',8);
  assert.deepEqual(files(),before);
});

test('首次加载超过五秒时仍等待卷头，矛盾的状态保留卷头截图供复核',t=>{
  const {run}=site(t,'slow-evidence');
  const {page,visual,conflicts,gaps}=run('evidence 1:2 101');
  assert.deepEqual(page.sheets.map(s=>s.status),['conflict']);
  assert.deepEqual(conflicts,[{reason:'sheet-status-conflict',sheet:1}]);
  assert.deepEqual(gaps,[]);
  assert.deepEqual(visual.screenshots.map(s=>[s.kind,s.sheet]),[['catalog',undefined],['header',1]]);
});

test('已截止提示仅在标题下时，保留截止时间和真实标题原图',t=>{
  const {run}=site(t,'expired-evidence');
  const {page,visual,gaps}=run('evidence 1:2 101');
  assert.deepEqual(page.sheets.map(s=>[s.status,s.deadline]),[['expired','2025-12-31T14:00:00.000Z']]);
  assert.equal(page.sheets[0].statusText,'已截止，不能作答');
  assert.deepEqual(gaps,[]);
  assert.deepEqual(visual.screenshots.map(s=>[s.kind,s.sheet]),[['catalog',undefined],['title',1]]);
});
