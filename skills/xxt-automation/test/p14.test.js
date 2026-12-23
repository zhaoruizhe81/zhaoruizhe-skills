import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {spawnSync} from 'node:child_process';
import {packet} from '../src/answer.js';
import {storage} from '../src/store.js';
import {schedule,delta} from '../src/schedule.js';

function setup(t) {
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-p14-'));
  t.after(()=>fs.rmSync(home,{recursive:true,force:true}));
  function run(args,expected=0,input) {
    const r=spawnSync(process.execPath,['--import','./fixtures/offline.js','bin/xxt.js',...args.split(' '),'--json'],
      {env:{...process.env,XXT_HOME:home},encoding:'utf8',timeout:90000,input:JSON.stringify(input)});
    assert.ifError(r.error);
    assert.equal(r.status,expected,r.stdout+r.stderr);
    assert.doesNotMatch(r.stdout,/_uid|SECRET|cookies|storageState/);
    const data=JSON.parse(r.stdout);
    assert.equal(data.code,expected);
    return data;
  }
  run('login');
  return {run,home,mark:name=>fs.writeFileSync(path.join(home,name),'')};
}
const analysis=[{explanation:'根据题中给出的数值逐项核实',source:'题干第一行',confidence:'high',needsReview:false}];

test('答题 CLI 从缓存取题，校验逐题来源和版本，低置信度待复核，回读未保存不重放',t=>{
  const {run,mark,home}=setup(t);
  mark('chapter-quiz');
  run('scan 1 --chapters-only --interval 2');
  const cmd='answer '+run('answer').task.id;
  const {template,questions,next}=run(cmd+' --collect');
  assert.equal(next,'answer');
  assert.equal(questions[0].type,'single');
  const stdin=cmd+' --stdin';
  const good={...template,answers:[['A']],analysis};
  for (const value of [null,{}, {...good,submit:true},{...good,fingerprint:'changed'},{...good,answers:[['C']]},{...good,analysis:[]}]) run(stdin,8,value);
  for (const q of [{confidence:'low'},{source:''},{needsReview:true}]) {
    assert.deepEqual(run(stdin,0,{...good,analysis:[{...analysis[0],...q}]}).review,[1]);
    assert.equal(run(cmd+' --review').needsReview,true);
    run(cmd+' --apply',8);
  }
  assert.equal(run(stdin,0,good).state,'drafted');
  assert.equal(run(cmd+' --review').next,'ready');
  assert.equal(run(cmd+' --apply',2).saved,false);
  run(cmd+' --apply',8);
  mark('saved');
  run(stdin,0,good);
  assert.equal(run(cmd+' --apply').stage,'saved');
  run(cmd+' --apply',8);
  assert.equal(fs.existsSync(path.join(home,'attempts')),false);
});

test('普通作业 CLI 按题采集、逐空暂存，新页核实，禁止重复写入和下载',t=>{
  const {run,mark,home}=setup(t);
  for (const name of ['works','answer-work','word-fill']) mark(name);
  run('works 1');
  const row=run('tasks --pending --type homework').tasks.find(t=>t.workId==='1');
  const cmd='answer '+row.id;
  const resultPacket=run(cmd+' --collect');
  const {template,questions}=resultPacket;
  assert.equal(resultPacket.next,'answer');
  assert.ok(!('routes' in resultPacket));
  assert.equal(questions[0].type,'fill');
  assert.deepEqual(run(cmd).questions,questions);
  run(cmd+' --stdin',8,{...template,answers:[['一']],analysis});
  run(cmd+' --stdin',0,{...template,answers:[['一','二']],analysis});
  assert.equal(run(cmd+' --review').next,'ready');
  const result=run(cmd+' --apply');
  assert.deepEqual([result.saved,result.submitted],[true,false]);
  assert.equal(run(cmd).next,'saved');
  run(cmd+' --apply',8);
  assert.equal(fs.existsSync(path.join(home,'attempts')),false);
  assert.deepEqual(fs.globSync('**/materials',{cwd:home}),[]);
});

test('题干与附件原样返回，限时作业仍须本人核对',t=>{
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-packet-'));
  t.after(()=>fs.rmSync(home,{recursive:true,force:true}));
  const row={id:'a'.repeat(32),type:'homework',courseId:'1:2',workId:'1',title:'实验报告',state:'pending'};
  const questions=[{type:'short-answer',writable:true,text:'请简述 Excel 和 Word 的区别',attachments:['练习.xlsx']}];
  const index={dir:storage(home),task:()=>row,tasks:()=>[row]};
  index.dir.write(`work-${row.id}`,{courseId:row.courseId,workId:row.workId,
    work:{id:row.workId,title:row.title,editable:true,fingerprint:'test',questions}});
  const result=packet(index,row.id);
  assert.deepEqual(result.questions,questions);
  assert.equal(result.next,'answer');
  assert.ok(!('routes' in result));
  row.title='限时作答';
  assert.throws(()=>packet(index,row.id),{code:'MANUAL'});
});

test('调度到期扫描，忙时跳过，差异基线去重，按班级审计并保留未知',async t=>{
  const {run,mark,home}=setup(t);
  mark('works');
  assert.equal(run('schedule tick').skipped,'disabled');
  run('schedule enable --hours 0',8);
  run('schedule enable --hours 2');
  const db=storage(home);
  await db.exclusive(async()=>assert.equal((await schedule(db,'tick')).skipped,'busy'));
  const report=run('schedule tick --interval 2');
  assert.equal(report.baseline,true);
  assert.equal(report.newWorks.length,2);
  assert.equal(run('schedule tick').skipped,'not_due');
  assert.equal(run('schedule run --interval 2').added.length,0);
  assert.equal(run('schedule status').hours,2);
  assert.equal(run('audit').courses[0].grade.meetsPassScore,null);
  const entry={courseId:'1:2',score:68,passScore:60,requirements:['期末须及格']};
  assert.equal(run('audit --stdin',0,entry).courses[0].grade.meetsPassScore,true);
  run('audit --stdin',8,{...entry,courseId:'1:3'});
  run('schedule disable');
  assert.equal(run('schedule tick').skipped,'disabled');
  const d=delta({courses:['1:2'],pending:[{id:'a',state:'pending'}]},
    {courses:['1:2','3:4'],pending:[{id:'a',state:'review'},{id:'b',workId:'7'}]});
  assert.deepEqual(d.newCourses,['3:4']);
  assert.equal(d.changed.length,1);
  assert.equal(d.newWorks.length,1);
  const previous={courses:['1:2'],pending:[{id:'a',state:'pending'}]};
  assert.equal(delta(previous,{courses:['1:2'],pending:[]}).noLongerPending.length,1);
  assert.deepEqual(delta(previous,{courses:['1:2'],pending:[],issues:[{}]}).noLongerPending,[]);
  run('logout');
  assert.equal(run('schedule tick').skipped,'no_session');
});
