import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {spawnSync} from 'node:child_process';
import {learning} from '../src/learning.js';
import {storage} from '../src/store.js';
import {scanFacts,noteContent,observeCard} from '../src/scan-facts.js';
import {inCard} from '../src/card-context.js';
import {diagnose} from '../src/diagnose.js';

function fixture(t) {
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-deep-'));
  t.after(()=>fs.rmSync(home,{recursive:true,force:true}));
  const file=name=>path.join(home,name);
  const mark=name=>fs.writeFileSync(file(name),'');
  function run(args,expected=0) {
    const r=spawnSync(process.execPath,['--import','./fixtures/offline.js','bin/xxt.js',...args.split(' '),'--json'],
      {env:{...process.env,XXT_HOME:home},encoding:'utf8',timeout:120000});
    assert.ifError(r.error);
    assert.equal(r.status,expected,r.stdout+r.stderr);
    assert.doesNotMatch(r.stdout,/SECRET|_uid|cookies/);
    const result=JSON.parse(r.stdout);
    assert.equal(result.code,expected);
    return result.data;
  }
  return {home,file,mark,run};
}

test('零标记全卡证据不把未识别媒体、空白页、受限或不稳定卡片计成无任务',()=>{
  const state=(card,skipped=[])=>scanFacts({skipped,complete:!skipped.length},card?[card]:[],[]).state;
  assert.equal(state({types:['video'],uncertain:true}),'unknown');
  assert.equal(state({types:[]}), 'unknown');
  assert.equal(state({types:[],empty:true}), 'empty');
  assert.equal(state({types:['ppt']}),'resources');
  assert.equal(state({types:['video'],assigned:true}),'tasks');
  assert.equal(state({types:['interaction']}),'tasks');
  assert.equal(state(null,[{reason:'restricted'}]),'restricted');
  assert.equal(state({types:['quiz']},[{reason:'unstable'}]),'partial');
  const restricted=scanFacts({complete:false,skipped:['互 动','单元测试','投票','讨论','期末考试'].map(label=>({reason:'restricted',label}))},[{types:['article']}],[]);
  assert.deepEqual(restricted.skipped.map(r=>r.hint),['interaction','quiz','interaction','discussion','exam']);
  assert.deepEqual(restricted.types,['article']);
  assert.equal(restricted.state,'partial');
  assert.equal(restricted.requiredPending,0);
});

test('同一卡片按延后加载的任务点核实，局部暂无内容不能覆盖其他帧',async()=>{
  const card={id:'default'};
  const frame=state=>({isDetached:()=>false,parentFrame:()=>null,evaluate:async()=>state});
  const page={frames:()=>[frame('empty'),frame('other')]};
  assert.equal((await observeCard(page,card,[])).empty,false);
  await inCard(card,async()=>{
    noteContent(['pdf'],[{type:'pdf',assigned:true}]);
    assert.equal((await observeCard(page,card,[])).assigned,true);
  });
});

test('旧批次无名单时从已完成步骤恢复访问后转绿的章节，过滤目录步骤并保留不同课程的同号章',t=>{
  const {home}=fixture(t),i=learning(storage(home),'a'.repeat(64));
  t.after(()=>i.close());
  const completed=['1:2/102','1:2/catalog','1:2/works','1:2/directory','1:2/102','2:3/102'];
  i.dir.write('scan',{completed,finished:false});
  assert.deepEqual(i.lastScan().plan,{'1:2':['102'],'2:3':['102']});
  i.dir.write('scan',{completed,plan:{'1:2':['100','102'],'2:3':['101']},finished:true});
  assert.deepEqual(i.lastScan().plan,{'1:2':['100','102'],'2:3':['101','102']});
  assert.deepEqual(i.dir.read('scan').plan['2:3'],['101']);
});

test('零标记章节的已指派文档计入可执行范围，普通资料不计',t=>{
  const {home}=fixture(t),i=learning(storage(home),'a'.repeat(64));
  t.after(()=>i.close());
  const cid='1:2',id='4',point={id:'document',type:'pdf',assigned:true,done:false};
  i.catalog({cid:'1',clz:'2',name:'样课'},[{id,name:'材料',points:0}]);
  i.observe(cid,id,[point]);
  i.discover(cid,id,[{type:'pdf',point},{type:'ppt'}]);
  assert.deepEqual(diagnose(null,i).coverage.executable,{completed:0,total:1,rate:0});
});

test('已绿目录不能覆盖待答状态和明确未完成任务点，复核只更新同卷信息',t=>{
  const {home}=fixture(t);
  const db=storage(home),i=learning(db,'1'.repeat(64));
  t.after(()=>i.close());
  const course={cid:'1',clz:'2',name:'样课'},cid='1:2',ch='10';
  const point={id:'one',type:'video',assigned:true,done:false};
  i.catalog(course,[{id:ch,name:'讲义',points:0}]);
  i.observe(cid,ch,[point]);
  const [quiz,video]=i.discover(cid,ch,[{type:'quiz'}, {type:'video',point}]);
  i.observeSheets(cid,ch,[{status:'pending'},{status:'completed'}]);
  i.recordScan(cid,ch,'tasks',{types:['video','quiz']});
  i.catalog(course,[{id:ch,name:'讲义',done:true}]);
  i.confirmChapter(cid,ch);
  assert.equal(i.scanState(cid,ch).complete,true);
  assert.equal(i.task(quiz).pendingAnswer,true);
  assert.notEqual(i.task(video).state,'done');
  i.observeSheets(cid,ch,[{status:'expired'},{status:'completed'}]);
  assert.equal(i.tasks({pending:true,type:'quiz'}).length,0);
  i.catalog(course,[{id:ch,name:'新讲义',done:true}]);
  assert.equal(i.scanState(cid,ch).state,'stale');
});

test('真实浏览器离线扫描，按首次名单续扫，失败可恢复，复核绿章并跳过考试',t=>{
  const {file,mark,run}=fixture(t);
  mark('deep-scan');run('login');
  const cmd='scan 1 --chapters-only --interval 2 --zero-only --incremental';
  assert.equal(run(cmd+' --limit 1').limited,true);
  assert.equal(run('inventory --last').total,5);
  run('scan 1 --include-done --chapters-only --resume',8);
  mark('broken-article');
  const failed=run(cmd+' --resume',6);
  assert.equal(failed.finished,false);
  assert.equal(run('inventory --last').chapters.find(r=>r.id==='102').state,'failed');
  fs.unlinkSync(file('broken-article'));
  assert.equal(run(cmd+' --resume').finished,true);
  const snapshot=run('inventory --last');
  assert.deepEqual(snapshot.chapters.map(r=>r.state),['empty','resources','tasks','restricted','tasks']);
  assert.equal(snapshot.chapters[2].requiredPending,1);
  assert.equal(snapshot.chapters[0].done,true);
  assert.equal(run('inventory --zero-only').total,4);
  assert.equal(run('inventory --last --gaps').total,1);
  assert.equal(fs.existsSync(file('seen-exam')),false);
  assert.equal(fs.existsSync(file('seen-quiz')),false);
  mark('revised');
  const full=run('scan 1 --chapters-only --include-done --incremental --interval 2');
  assert.equal(full.attempted,2);
  assert.equal(full.reused,3);
  const chapter=run('inventory').chapters.find(r=>r.id==='104');
  assert.equal(chapter.done,true);
  assert.equal(chapter.pendingSheets,1);
  assert.equal(chapter.conflict,true);
  assert.equal(chapter.image.kind,'status');
  assert.equal(fs.statSync(chapter.image.path).mode & 0o777,0o600);
  assert.equal(fs.readFileSync(chapter.image.path).subarray(1,4).toString(),'PNG');
  assert.deepEqual(chapter.sheets.map(s=>s.status),['pending','completed']);
  assert.equal(run('diagnose --type quiz').tasks[0].pendingAnswer,true);
  assert.equal(fs.readFileSync(file('seen-empty'),'utf8'),'1');
  assert.equal(fs.existsSync(file('attempts')),false);
});
