import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { learning } from '../src/learning.js';
import { storage } from '../src/store.js';
import { saveDraft } from '../src/task-service.js';
import { quizStore } from '../src/quiz-store.js';

const owner='a'.repeat(64), c={cid:'12',clz:'34',name:'历史',url:'https://example.test/?secret=not-for-db'};
const cid='12:34', id='5', chapter={id,name:'甲',points:0,done:false};
const course={run:'old',queue:[c],state:'stopped',results:{[cid]:{items:{5:{name:'甲',state:'manual'},6:{name:'乙',state:'quiz'}}}}};
function setup(t) {
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-index-'));
  t.after(()=>fs.rmSync(home,{recursive:true,force:true}));
  const db=storage(home);
  const open=(who=owner)=>{
    const index=learning(db,who);
    t.after(()=>index.close());
    return index;
  };
  return {db,open,index:open()};
}

test('旧队列只导入一次，身份隔离，不保存签名地址和控制信息',t=>{
  const {open,db,index}=setup(t);
  const old={...course,checkpoints:[1,2].map(n=>({courseKey:cid,chapterId:id,duration:60,currentTime:10*n,mediaId:String(n),type:'video'}))};
  db.write('tasks',old);
  index.migrate(old);
  const second=open();
  second.migrate(old);
  assert.equal(second.tasks().length,3);
  assert.equal(second.summary().runs.length,1);
  assert.deepEqual(second.checkpoints('old').map(r=>r.currentTime).sort(),[10,20]);
  assert.deepEqual(db.read('tasks'),old);
  assert.deepEqual(open('b'.repeat(64)).tasks(),[]);
  const file=path.join(index.dir.home,'learning.db');
  assert.equal(fs.statSync(file).mode&0o777,0o600);
  assert.equal(fs.readFileSync(file).includes('not-for-db'),false);
});

test('同章混合任务独立记录、去重，平台回查才完成，退回后需要复核',t=>{
  const {index,open}=setup(t);
  index.begin(course);
  index.catalog(c,[chapter]);
  assert.equal(index.summary().courses[0].zero,1);
  const items=[{type:'quiz',title:'测验'},{type:'pdf',title:'讲义'},{type:'external'}];
  const ids=index.discover(cid,id,items);
  assert.deepEqual(index.discover(cid,id,items),ids);
  assert.equal(index.tasks({queue:'manual'}).length,1);
  const other=open();
  other.draft(ids[0],{answers:['A']});
  index.discover(cid,id,items);
  assert.equal(index.tasks({queue:'agent',onlyNext:true})[0].id,ids[1]);
  assert.equal(index.task(ids[0]).state,'drafted');
  index.submitted(ids[0]);
  assert.throws(()=>index.draft(ids[0],{answers:['B']}),{code:'ARGS'});
  assert.equal(index.summary().differences.length,1);
  index.catalog(c,[{...chapter,done:true}]);
  assert.equal(index.tasks({pending:true}).length,0);
  index.catalog(c,[chapter]);
  assert.equal(index.task(ids[0]).state,'review');
  assert.equal(index.task(ids[0]).draft.answers[0],'A');
  index.catalog(c,[]);
  assert.equal(index.tasks().length,0);
  assert.throws(()=>index.task(ids[1]),{code:'ARGS'});
});

test('媒体结束、位置回退、时长变更和任务失败分别记录',t=>{
  const {index}=setup(t);
  index.begin(course);
  index.catalog(c,[chapter]);
  const points=[1,2].map(index=>({type:'video',mediaId:String(index),duration:60,index}));
  const ids=index.media(cid,id,points);
  index.point(cid,id,{...points[0],currentTime:60,ended:true});
  index.point(cid,id,{...points[1],currentTime:35});
  index.point(cid,id,{...points[1],currentTime:5});
  assert.equal(index.task(ids[0]).state,'unconfirmed');
  assert.equal(index.task(ids[1]).currentTime,35);
  index.failure(cid,id,6,1,true);
  index.failure(cid,id,6,2,false);
  assert.equal(index.task(ids[1]).state,'failed');
  assert.equal(index.summary().errors.length,2);
  index.media(cid,id,[points[0],{...points[1],duration:70}]);
  assert.equal(index.task(ids[1]).currentTime,null);
  index.catalog(c,[{...chapter,done:true}]);
  assert.deepEqual(index.checkpoints('old'),[]);
});

test('章节测验草稿需要匹配题目指纹，独立作业按作业状态回读',t=>{
  const {db,index}=setup(t);
  index.migrate(course);
  const quiz=index.tasks({type:'quiz'})[0];
  const store=quizStore(db,owner,cid,'6');
  const data={courseId:cid,chapterId:'6',fingerprint:'abcd'};
  store.write('quiz',{...data,questions:[{type:'single',options:[{key:'A'}]}]});
  assert.throws(()=>saveDraft(db,owner,index,quiz.id,{...data,answers:[['B']]}),{code:'ARGS'});
  assert.equal(index.task(quiz.id).draft,null);
  saveDraft(db,owner,index,quiz.id,{...data,answers:[['A']]});
  assert.deepEqual(index.task(quiz.id).draft,store.read('answers'));
  assert.throws(()=>saveDraft(db,owner,index,quiz.id,data),{code:'ARGS'});
  const work={id:'6',title:'实验报告',status:'未交',pending:true};
  index.works(c,[work]);
  const task=index.tasks({type:'homework'})[0];
  assert.notEqual(task.id,quiz.id);
  index.draft(task.id,{text:'草稿'});
  index.works(c,[{...work,status:'已提交',pending:false}]);
  assert.equal(index.task(task.id).state,'done');
  assert.equal(index.task(quiz.id).state,'drafted');
  index.quizObserved(cid,'6',{fingerprint:'new'});
  assert.equal(index.task(quiz.id).state,'review');
  index.quizObserved(cid,'6',{submitted:true});
  assert.equal(index.task(quiz.id).state,'unconfirmed');
});

test('失去工作进程后修正运行记录，其他账号的同名任务 ID 不可复用',t=>{
  const {index,open}=setup(t);
  const stopped={...course,state:'running',pid:999999,courseKey:cid,chapterId:id};
  index.begin(stopped);
  index.catalog(c,[chapter]);
  index.point(cid,id,{type:'audio',mediaId:'abc',duration:50,currentTime:15});
  const task=index.tasks()[0];
  assert.equal(task.state,'running');
  const recovered=open();
  recovered.migrate(stopped);
  assert.equal(recovered.summary().runs[0].state,'interrupted');
  assert.equal(recovered.task(task.id).state,'paused');
  const other=open('b'.repeat(64));
  other.catalog(c,[chapter]);
  other.point(cid,id,{type:'audio',mediaId:'abc',duration:50,currentTime:15});
  assert.throws(()=>other.task(task.id),{code:'ARGS'});
});
