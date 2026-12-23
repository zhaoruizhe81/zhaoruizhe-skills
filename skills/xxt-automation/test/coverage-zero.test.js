import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {diagnose,retryPlan} from '../src/diagnose.js';
import {learning} from '../src/learning.js';
import {storage} from '../src/store.js';

const course={cid:'1',clz:'2',name:'听力'},cid='1:2';
const chapter=(id,state,extra={})=>({id,name:id,points:0,done:false,state,types:[],requiredPending:0,
  observedAt:state==='unscanned'?null:'2026-02',complete:['tasks','resources','empty'].includes(state),...extra});
const queued=(items,updatedAt='2026-01')=>({queue:[course],updatedAt,results:{[cid]:{items,
  total:Object.keys(items).length,done:Object.values(items).filter(r=>r.state==='done').length}}});
function mock(scans,tasks=[]) {
  const courses=Object.entries(scans).map(([id,rows])=>({id,name:id,observedAt:'2026-02',total:rows.length,
    completed:rows.filter(r=>r.done).length,zero:rows.filter(r=>!r.done && r.points===0).length}));
  return {summary:()=>({courses}),scanRows:id=>scans[id]??[],tasks:()=>tasks};
}

test('参考图文从零标记变为绿勾且数字消失，前后都不计入可执行分母',t=>{
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-zero-'));
  const index=learning(storage(home,()=>{}),'a'.repeat(64));
  t.after(()=>{index.close();fs.rmSync(home,{recursive:true,force:true});});
  const row={id:'4',name:'图文'};
  index.catalog(course,[{...row,points:0}]);
  index.discover(cid,row.id,[{type:'article'}]);
  index.recordScan(cid,row.id,'resources',{types:['article']});
  const before=diagnose(null,index);
  index.catalog(course,[{...row,done:true}]);
  const after=diagnose(null,index);
  assert.deepEqual([before.coverage.chapters.completed,after.coverage.chapters.completed],[0,1]);
  assert.deepEqual([before.tasks[0].points,index.tasks()[0].points],[0,null]);
  assert.deepEqual([before.coverage.inventory.inspected,after.coverage.inventory.inspected],[1,1]);
  assert.deepEqual([before.coverage.executable,after.coverage.executable],Array(2).fill({completed:0,total:0,rate:null}));
  assert.deepEqual([before.tasks[0].reason,before.tasks[0].action],['zero_resources','optional']);
  assert.equal(after.count,0);
});

test('完整扫描仅资料或空页时，无指派的图文、课件和媒体只作参考，缺少目录数字也不重试',()=>{
  const types=['article','pdf','ppt','audio','video'];
  const rows=types.map(type=>({id:type,type,courseId:cid,chapterId:type,queue:['audio','video'].includes(type)?'playback':'agent',
    state:'pending',duration:30,required:false}));
  for (const state of ['resources','empty']) {
    const scans=types.map(type=>chapter(type,state,{points:null,types:state==='empty'?[]:[type]}));
    const task={queue:[course]};
    const report=diagnose(task,mock({[cid]:scans},rows));
    assert.deepEqual(report.byAction,{optional:5});
    assert.ok(report.tasks.every(r=>r.evidence.scanState===state && r.evidence.complete));
    assert.equal(report.coverage.executable.total,0);
    assert.equal(retryPlan(task,report).count,0);
  }
});

test('完整扫描的资料结论不覆盖任务点冲突、待核实状态和显式必读文档',()=>{
  const scans=[chapter('conflict','resources',{conflict:true}),chapter('pending','empty',{requiredPending:1}),
    chapter('partial','resources',{complete:false}),chapter('stale','stale'),chapter('point','resources'),
    chapter('review','resources'),chapter('pdf','tasks'),chapter('ppt','resources')];
  const rows=scans.map(({id})=>({id,courseId:cid,chapterId:id,type:'article',queue:'agent',state:'pending'}));
  Object.assign(rows[4],{pointId:'p',pointEvidence:'conflict',pointDone:null});
  rows[5].state='unconfirmed';
  Object.assign(rows[6],{type:'pdf',pointId:'pdf',required:true,pointDone:false});
  Object.assign(rows[7],{type:'ppt',pointId:'ppt',required:true,pointDone:false});
  const report=diagnose(null,mock({[cid]:scans},rows));
  assert.equal(report.count,rows.length);
  assert.ok(report.tasks.every(r=>r.action!=='optional'));
  const actions=Object.fromEntries(report.tasks.map(r=>[r.id,r.action]));
  for (const id of ['conflict','pending','point','review']) assert.equal(actions[id],'verify');
  for (const id of ['pdf','ppt']) assert.equal(actions[id],'agent');
  assert.deepEqual(report.coverage.executable,{completed:0,total:2,rate:0});
});

test('目录完成与完整扫描分开计算，零标记只统计未绿章节，保留各类缺口和待办',()=>{
  const states=['unscanned','stale','failed','partial','unknown','restricted','empty','resources','tasks'];
  const rows=states.map(s=>chapter(s,s));
  Object.assign(rows.at(-1),{requiredPending:1,types:['video']});
  rows.push(chapter('green','unscanned',{done:true}),chapter('positive','tasks',{points:2}),chapter('none','unknown',{points:null}));
  const index=mock({[cid]:rows});
  const {coverage,tasks}=diagnose(null,index);
  assert.deepEqual(coverage.inventory,{total:12,inspected:4,rate:4/12,byState:{unscanned:2,stale:1,failed:1,
    partial:1,unknown:2,restricted:1,empty:1,resources:1,tasks:2}});
  assert.deepEqual(coverage.zeroInventory,{total:9,inspected:3,rate:1/3,byState:Object.fromEntries(states.map(s=>[s,1]))});
  assert.equal(coverage.chapters.rate,1/12);
  assert.equal(coverage.chapters.zero,9);
  assert.equal(coverage.executable.rate,null);
  assert.deepEqual(tasks.map(r=>r.evidence.scanState),states);
  assert.deepEqual(tasks.filter(r=>r.action==='optional').map(r=>r.chapterId),['empty','resources']);
  assert.deepEqual(tasks.filter(r=>r.action==='verify').map(r=>r.chapterId),['unscanned','stale','failed','partial','unknown','tasks']);
  assert.equal(tasks.find(r=>r.chapterId==='restricted').requiresHuman,true);
  assert.equal(tasks.at(-1).reason,'zero_pending');
  assert.equal(tasks.at(-1).retryable,false);
  assert.equal(diagnose(null,index,{failed:true}).tasks[0].chapterId,'failed');
});

test('队列限定扫描覆盖范围，显式课程优先，未选课时覆盖整个索引',()=>{
  const index=mock({[cid]:[chapter('a','resources')],'9:8':[chapter('a','partial'),chapter('b','empty',{done:true})]});
  const scopes=[];
  index.pointCounts=index.requiredCounts=ids=>{scopes.push(ids);return {total:0,completed:0,unknown:0};};
  const task={queue:[course]};
  assert.deepEqual(diagnose(task,index).coverage.inventory,{total:1,inspected:1,rate:1,byState:{resources:1}});
  const other=diagnose(task,index,{course:'9:8'}).coverage;
  assert.deepEqual(other.inventory,{total:2,inspected:1,rate:0.5,byState:{partial:1,empty:1}});
  assert.deepEqual(other.zeroInventory,{total:1,inspected:0,rate:0,byState:{partial:1}});
  assert.equal(diagnose(null,index).coverage.inventory.total,3);
  assert.deepEqual(scopes,[[cid],[cid],['9:8'],['9:8'],undefined,undefined]);
  assert.deepEqual(diagnose(null,null).coverage.inventory,{total:0,inspected:0,rate:null,byState:{}});
});

test('无索引或只有旧目录时保留未扫描分母，旧断点和类型列表都不足以播放',()=>{
  const task=queued({a:{name:'自学',points:0,state:'pending'},b:{name:'练习',points:0,state:'manual',types:['audio']},
    c:{name:'已绿',points:0,state:'done'}});
  task.results[cid].total=4;
  task.checkpoints=[{courseKey:cid,chapterId:'b',type:'audio',currentTime:4,duration:10}];
  const report=diagnose(task,null);
  assert.deepEqual(report.coverage.inventory,{total:4,inspected:0,rate:0,byState:{unscanned:4}});
  assert.deepEqual(report.coverage.zeroInventory,{total:2,inspected:0,rate:0,byState:{unscanned:2}});
  assert.equal(report.byReason.zero,1);
  assert.equal(report.byAction.verify,2);
  assert.equal(retryPlan(task,report).count,0);
  const old={summary:()=>({courses:[{id:cid,observedAt:'2026',total:2,completed:0,zero:1}]}),tasks:()=>[],
    chapterRows:()=>[{id:'a',points:0,done:0},{id:'b',points:1,done:0}],inventoryComplete:()=>true};
  const fallback=diagnose(null,old);
  assert.deepEqual(fallback.coverage.inventory.byState,{unscanned:2});
  assert.equal(fallback.tasks[0].action,'verify');
});

test('零标记媒体只统计明确必修且有单项状态的可访问任务，只重试明确未完成的片段',()=>{
  const media=(id,extra)=>({id,courseId:cid,chapterId:id,type:'video',queue:'playback',state:'pending',points:0,
    pointId:`p-${id}`,required:true,pointDone:false,duration:30,...extra});
  const tasks=[media('a',{state:'failed'}),media('b',{type:'audio',state:'done',pointDone:true}),media('c',{required:false}),
    media('d',{pointDone:null}),media('e',{pointId:null}),media('f',{unbound:true}),media('g',{cardStatus:'skipped:empty'}),
    media('h',{pointEvidence:'conflict'}),media('i',{type:'audio',currentTime:5}),media('j',{state:'unconfirmed',ended:true})];
  const scans=tasks.map(t=>chapter(t.chapterId,'tasks'));
  const task=queued(Object.fromEntries(scans.map(r=>[r.id,{name:r.name,points:0,state:'pending'}])));
  const report=diagnose(task,mock({[cid]:scans},tasks));
  assert.deepEqual(report.coverage.executable,{total:4,completed:1,rate:0.25});
  assert.deepEqual(retryPlan(task,report,{media:true}).targets,{[cid]:['a','i']});
  assert.deepEqual(retryPlan(task,report,{failed:true}).targets,{[cid]:['a']});
  assert.ok(report.tasks.filter(r=>['c','d','e','f','g','h'].includes(r.id)).every(r=>r.action==='verify'));
});

test('新目录变绿移除旧队列失败和断点，保留卷内待答与队列独有待答，不重复或复活已确认卷',()=>{
  const task=queued({a:{state:'failed',points:2,reason:'media_error',errorCode:6,types:['video'],pendingAnswer:true},
    b:{state:'done',points:0,pendingAnswer:true},c:{state:'done',points:0,pendingAnswer:true},d:{state:'done',points:0}});
  task.checkpoints=[{courseKey:cid,chapterId:'a',type:'video',currentTime:1,duration:5}];
  const scans=['a','b','c','d'].map(id=>chapter(id,'stale',{done:true}));
  const quiz=(id,pendingAnswer)=>({id,courseId:cid,chapterId:id,type:'quiz',queue:'agent',state:'done',pendingAnswer});
  const index=mock({[cid]:scans},[quiz('a',true),quiz('c',false),quiz('d',true)]);
  const report=diagnose(task,index);
  assert.equal(report.coverage.chapters.rate,1);
  assert.equal(report.coverage.zeroInventory.rate,null);
  assert.deepEqual(report.byReason,{quiz:3});
  assert.deepEqual(report.tasks.map(r=>r.id),['a',null,'d']);
  assert.ok(report.tasks.every(r=>r.pendingAnswer && r.state==='pending' && r.legacyState!=='failed'));
  assert.equal(retryPlan(task,report).count,0);
  assert.equal(diagnose(queued({b:task.results[cid].items.b}),null).byReason.quiz,1);
});

test('当前目录为零时不沿用旧正数标记放行媒体，变更后的目录不复用旧扫描结论',()=>{
  const task=queued({a:{name:'练习',points:0,state:'pending'}},'2026-03');
  const index=mock({[cid]:[chapter('a','resources',{points:1})]},[
    {id:'x',courseId:cid,chapterId:'a',type:'audio',queue:'playback',points:1,duration:20,state:'paused'}]);
  const report=diagnose(task,index);
  assert.deepEqual(report.coverage.zeroInventory,{total:1,inspected:0,rate:0,byState:{stale:1}});
  assert.equal(report.coverage.executable.total,0);
  assert.equal(retryPlan(task,report).count,0);
});

test('绿章保留单项冲突，待答只取仍有效的卷，历史队列不得恢复已交、已过期测验',()=>{
  const scans=['a','b','c','d'].map(id=>chapter(id,'tasks',{done:true,points:null}));
  const task=queued(Object.fromEntries(scans.map(r=>[r.id,{state:'quiz',reason:'quiz',types:['quiz'],pendingAnswer:true,points:0}])));
  const quiz=(id,extra)=>({id,courseId:cid,chapterId:id,type:'quiz',queue:'agent',state:'pending',pendingAnswer:true,...extra});
  const rows=[quiz('a'),quiz('b',{stage:'submitted'}),quiz('c',{pendingAnswer:false}),quiz('d'),
    {id:'v',courseId:cid,chapterId:'a',type:'video',queue:'playback',state:'pending',pointId:'v',pointDone:false,required:true}];
  const index=mock({[cid]:scans});
  index.tasks=opts=>opts?.pending?[rows[2],rows[3]]:rows;
  const report=diagnose(task,index);
  assert.deepEqual(report.tasks.map(r=>[r.id,r.action]),[['v','verify'],['c','verify'],['d','agent']]);
  assert.equal(retryPlan(task,report).count,0);
  const history=queued({q:{state:'quiz',reason:'quiz',types:['quiz'],points:0,expired:true,pendingAnswer:true}});
  assert.equal(diagnose(history,null,{type:'quiz'}).count,0);
});

test('较新扫描替代旧队列原因及断点，缺少磁盘明细时仍展示历史诊断',()=>{
  const task=queued({a:{name:'音频',state:'failed',reason:'media_error',types:['audio'],points:0,errorCode:6}});
  task.checkpoints=[{courseKey:cid,chapterId:'a',type:'audio',duration:12,currentTime:1}];
  const index=mock({[cid]:[chapter('a','resources')]});
  assert.deepEqual(diagnose(task,index).byReason,{zero_resources:1});
  delete index.scanRows;
  const report=diagnose(task,index);
  assert.equal(report.byReason.media_error,1);
  assert.equal(report.coverage.inventory.inspected,0);
  assert.equal(retryPlan(task,report).count,0);
});
