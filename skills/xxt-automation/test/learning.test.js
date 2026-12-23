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

test('独立任务点完成、状态冲突和同章目录更新不互相覆盖',t=>{
  const {index,open}=setup(t);
  index.catalog(c,[chapter]);
  const pdf={id:'doc',type:'pdf',done:false,evidence:'done'};
  const quiz={id:'q',type:'quiz',done:null,evidence:'unknown'};
  index.observe(cid,id,[pdf,quiz]);
  const [doc,questions]=index.discover(cid,id,[{type:'pdf',key:pdf.id,point:pdf},{type:'quiz',point:quiz}]);
  index.reading(doc,{mode:'scroll',progress:1,atEnd:true});
  assert.equal(index.task(doc).state,'unconfirmed');
  index.observe(cid,id,[{...pdf,done:true},quiz]);
  index.catalog(c,[{...chapter,points:1}]);
  assert.equal(index.task(doc).state,'done');
  assert.equal(index.task(questions).state,'pending');
  assert.deepEqual({...index.pointCounts()},{total:2,completed:1,pending:0,unknown:1});
  const other=open();
  assert.equal(other.task(doc).reading.atEnd,true);
  other.observe(cid,id,[{...pdf,done:null,evidence:'conflict'},quiz]);
  assert.equal(index.task(doc).state,'review');
  assert.equal(index.task(doc).pointDone,null);
  assert.equal(index.task(doc).pointEvidence,'conflict');
  assert.equal(index.task(questions).state,'pending');
});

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

test('同章换组和只剩测验时保留实播断点，清理未播放项，整章确认后停止续播',t=>{
  const {index,open}=setup(t);
  index.begin(course);
  index.catalog(c,[chapter]);
  const [quiz]=index.discover(cid,id,[{type:'quiz',title:'测验'}]);
  index.draft(quiz,{answers:['A']});
  const video={type:'video',index:1,duration:60,mediaId:'a'};
  const [a,unused]=index.media(cid,id,[video,{...video,mediaId:'unused',index:2}]);
  index.point(cid,id,{...video,currentTime:15});
  const next={...video,mediaId:'b'};
  const [b]=index.media(cid,id,[next]);
  assert.equal(index.task(a).state,'paused');
  assert.equal(index.task(b).currentTime,null);
  assert.throws(()=>index.task(unused),{code:'ARGS'});
  index.point(cid,id,{...next,currentTime:60,ended:true});
  index.point(cid,id,{...video,currentTime:20});
  index.reconcile(cid,id,[quiz]);
  const other=open();
  assert.deepEqual(other.tasks({queue:'playback'}).map(r=>[r.id,r.state,r.currentTime]),
    [[a,'paused',20],[b,'unconfirmed',60]]);
  assert.deepEqual(other.checkpoints(course.run).map(p=>p.mediaId).sort(),['a','b']);
  assert.equal(other.task(quiz).state,'drafted');
  assert.deepEqual(other.task(quiz).draft,{answers:['A']});
  index.catalog(c,[{...chapter,done:true}]);
  assert.deepEqual(other.checkpoints(course.run),[]);
  assert.deepEqual(other.tasks({queue:'playback'}).map(r=>r.state),['done','done']);
  index.reconcile(cid,id,[quiz]);
  assert.deepEqual(other.tasks({queue:'playback'}),[]);
});

test('同页切换只暂停同章上一片段，回退采样保留较远断点，离章后无运行项',t=>{
  const {index}=setup(t);
  index.begin(course);
  index.catalog(c,[chapter,{...chapter,id:'6'}]);
  const [a,b]=['a','b'].map((mediaId,i)=>({type:'video',index:i+1,duration:60,mediaId}));
  const ids=index.media(cid,id,[a,b]);
  const states=()=>ids.map(key=>index.task(key).state);
  index.point(cid,'6',{...a,currentTime:1});
  index.point(cid,id,{...a,currentTime:30});
  index.point(cid,id,{...b,currentTime:10});
  assert.deepEqual(states(),['paused','running']);
  index.point(cid,id,{...a,currentTime:5});
  assert.deepEqual(states(),['running','paused']);
  assert.equal(index.task(ids[0]).currentTime,30);
  index.activity(cid,id,'paused');
  assert.deepEqual(states(),['paused','paused']);
  assert.equal(index.tasks().find(r=>r.chapterId==='6').state,'running');
});

test('旧签名仅迁移对应媒体，时长变化后旧断点不再参与续播或保留任务',t=>{
  const {index}=setup(t);
  const old={type:'video',mediaId:'signed',duration:60,index:1};
  index.migrate({...course,checkpoint:{...old,courseKey:cid,chapterId:id,currentTime:20}});
  const stable={...old,mediaId:'stable',legacyId:old.mediaId};
  const [audio]=index.media(cid,id,[{...stable,type:'audio'}]);
  assert.equal(index.task(audio).currentTime,null);
  assert.deepEqual(index.checkpoints(course.run).map(p=>p.mediaId),['signed']);
  const [current]=index.media(cid,id,[stable]);
  assert.deepEqual(index.tasks({queue:'playback'}).map(r=>[r.id,r.state,r.currentTime]),[[current,'paused',20]]);
  assert.deepEqual(index.checkpoints(course.run).map(p=>p.mediaId),['stable']);
  index.media(cid,id,[{...stable,duration:70}]);
  assert.equal(index.task(current).state,'pending');
  assert.equal(index.task(current).currentTime,null);
  assert.deepEqual(index.checkpoints(course.run),[]);
  index.media(cid,id,[stable]);
  assert.equal(index.task(current).currentTime,null);
  index.media(cid,id,[{...old,mediaId:'other'}]);
  assert.throws(()=>index.task(current),{code:'ARGS'});
});

test('双视频只有待做项加载时清除相应占位，保留已完成项和其他未明断点',t=>{
  const {index}=setup(t);
  index.begin(course);
  index.catalog(c,[chapter]);
  const old={type:'video',index:1,mediaId:'prior',duration:120};
  index.media(cid,id,[old]);
  index.point(cid,id,{...old,currentTime:19});
  const points=[true,false].map((done,i)=>({id:`card-${i}`,type:'video',done,evidence:'isPassed'}));
  index.observe(cid,id,points);
  const loading=points.map((point,i)=>({point,type:'video',index:i+1,mediaId:null,duration:null}));
  const [done,placeholder]=index.media(cid,id,loading);
  const [,current]=index.media(cid,id,[loading[0],{...loading[1],mediaId:'current',duration:120}]);
  index.reconcile(cid,id,[done,placeholder,current]);
  assert.equal(index.task(done).state,'done');
  assert.throws(()=>index.task(placeholder),{code:'ARGS'});
  assert.deepEqual(index.tasks({pending:true}).map(r=>[r.pointId,r.currentTime]),[[null,19],['card-1',null]]);
});

test('新播放器身份未明时暂停旧片段，旧签名时长不符时不迁移',t=>{
  const {index}=setup(t);
  index.begin(course);
  index.catalog(c,[chapter]);
  const old={type:'video',mediaId:'signed',duration:60,index:1};
  const [a]=index.media(cid,id,[old]);
  index.point(cid,id,{...old,currentTime:10});
  const loading={...old,mediaId:null,legacyId:'signed',duration:null};
  const [slot]=index.media(cid,id,[loading]);
  assert.equal(index.task(a).state,'paused');
  assert.equal(index.task(slot).currentTime,null);
  const [b]=index.media(cid,id,[{...loading,mediaId:'stable',duration:70}]);
  assert.deepEqual(index.tasks({queue:'playback'}).map(r=>[r.id,r.currentTime]),[[b,null]]);
  assert.deepEqual(index.checkpoints(course.run),[]);
});

test('新运行清理同一身份各章遗留的运行项，保留断点和其他身份的运行状态',t=>{
  const {index,open}=setup(t);
  const other=open('b'.repeat(64));
  const video={type:'video',mediaId:'v',duration:60,currentTime:12};
  for (const worker of [index,other]) {
    worker.begin({...course,state:'running'});
    worker.catalog(c,[chapter,{...chapter,id:'6'}]);
    worker.point(cid,id,video);
    worker.point(cid,'6',{...video,type:'audio',currentTime:30});
  }
  const next=open();
  next.begin({run:'new',state:'running',queue:[{...c,clz:'99'}]});
  assert.deepEqual(next.tasks({queue:'playback'}).map(r=>[r.state,r.currentTime]),[['paused',12],['paused',30]]);
  assert.deepEqual(next.checkpoints(course.run).map(p=>p.currentTime).sort(),[12,30]);
  assert.deepEqual(next.checkpoints('new'),[]);
  assert.deepEqual(other.tasks({queue:'playback'}).map(r=>r.state),['running','running']);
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
