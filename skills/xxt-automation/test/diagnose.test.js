import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {DatabaseSync} from 'node:sqlite';
import {storage} from '../src/store.js';
import {learning} from '../src/learning.js';
import {diagnose,offline,retryPlan} from '../src/diagnose.js';
import {run} from '../src/runner.js';
import {saveDraft} from '../src/task-service.js';
import {quizStore} from '../src/quiz-store.js';
import {quizList} from '../src/study-review.js';

const owner='1'.repeat(64),course={cid:'1',clz:'2',name:'测试课程'},cid='1:2';
const chapter={id:'3',name:'练习',points:2,done:false};
function setup(t) {
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-diagnose-'));
  const db=storage(home,()=>{});
  db.write('session',{account:owner});
  const index=learning(db,owner);
  t.after(()=>{index.close();fs.rmSync(home,{recursive:true,force:true});});
  index.catalog(course,[chapter]);
  return {db,index};
}

test('两个 Agent 共用任务库，租约互斥、超时可认领、旧凭证失效、草稿自动释放',t=>{
  const {db,index}=setup(t);
  const [id]=index.discover(cid,'3',[{type:'pdf'}]);
  const other=learning(db,owner);
  t.after(()=>other.close());
  const first=index.claim({},'a',30).lease;
  assert.equal(other.claim({},'b').task,null);
  assert.equal(JSON.stringify(other.task(id)).includes(first.token),false);
  assert.throws(()=>other.draft(id,{text:'a'}),{code:'ELOCKED'});
  assert.throws(()=>other.release(id,'invalid'),{code:'ARGS'});
  const sql=new DatabaseSync(path.join(index.dir.home,'learning.db'));
  sql.exec('UPDATE leases SET expiresAt=1'); sql.close();
  const second=other.claim({},'b').lease;
  assert.equal(second.attempts,2);
  assert.throws(()=>index.draft(id,{text:'a'},null,first.token),{code:'ARGS'});
  other.draft(id,{text:'b'},null,second.token);
  assert.equal(index.task(id).claimedBy,null);
  assert.deepEqual(index.task(id).draft,{text:'b'});
});

test('多份测验独立保留，填空校验、截图缺失、低置信度、题目变化与提交保护',t=>{
  const {db,index}=setup(t);
  const base={courseId:cid,chapterId:'3',quizId:'q1',fingerprint:'a',complete:true};
  const first={...base,questions:[{type:'fill',blanks:[{},{}]}]};
  const second={...base,quizId:'q2',fingerprint:'b',questions:[{type:'single',visual:true,number:1,options:[{key:'A'}]}]};
  for (const q of [first,second]) quizStore(db,owner,cid,'3',q.quizId).write('quiz',q);
  const [a,b]=index.quizzes(cid,'3',[first,second]);
  index.discover(cid,'3',[{type:'quiz'}]);
  assert.deepEqual(index.tasks().map(x=>x.id),[a,b]);
  assert.equal(quizList(index,{missing:true})[0].id,b);
  assert.throws(()=>saveDraft(db,owner,index,b,{...base,quizId:'q2',fingerprint:'b',answers:[['A']]}),{code:'ARGS'});
  assert.equal(index.task(b).draft,null);
  assert.throws(()=>saveDraft(db,owner,index,a,{...base,answers:[['x']]}),{code:'ARGS'});
  const body={...base,answers:[['x','y']],analysis:[{explanation:'解释',source:'课件第 1 页',confidence:'low',needsReview:false}]};
  assert.equal(saveDraft(db,owner,index,a,body).state,'review');
  assert.throws(()=>index.quizPhase(a,'filling','a'),{code:'ARGS'});
  body.analysis[0].confidence='high';
  saveDraft(db,owner,index,a,body);
  index.quizzes(cid,'3',[{...first,fingerprint:'new'},second]);
  assert.equal(index.task(a).state,'review');
  assert.throws(()=>index.quizPhase(a,'filling','a'),{code:'ARGS'});
  index.quizPhase(b,'filling','b');
  assert.throws(()=>index.draft(b,{answers:[]}),{code:'ELOCKED'});
  index.quizPhase(b,'unconfirmed','b');
  index.quizPhase(b,'submitted','b');
  index.quizPhase(b,'unconfirmed','b');
  index.quizzes(cid,'3',[first,second]);
  assert.throws(()=>index.quizPhase(b,'filling','b'),{code:'ARGS'});
  assert.equal(index.task(b).state,'unconfirmed');
  index.catalog(course,[{...chapter,done:true}]);
  assert.ok(index.tasks().every(r=>r.stage==='done'));
});

test('混合视频缺少独立依据时提示回查，目录计数不推断待播放数量',t=>{
  const {index}=setup(t);
  const points=['a','b'].map(id=>({id,type:'video',done:null,evidence:'unknown'}));
  index.observe(cid,'3',points);
  index.media(cid,'3',points.map((point,i)=>({index:i+1,type:'video',point})));
  const raw={run:'old',updatedAt:'2099',queue:[course],results:{[cid]:{total:1,done:0,items:{3:{...chapter,points:1,state:'pending'}}}}};
  const report=diagnose(raw,index);
  assert.deepEqual(report.byReason,{media_state_unknown:2});
  assert.equal(retryPlan(raw,report,{media:true}).count,0);
  index.observe(cid,'3',points.map((p,i)=>({...p,done:i===0,evidence:'AttachmentSetting.job'})));
  const current=diagnose(raw,index);
  assert.deepEqual(current.byReason,{media:1});
  assert.equal(current.tasks[0].pointId,'b');
  assert.equal(retryPlan(raw,current,{media:true}).count,1);
});

test('旧库只读诊断保留多项原因、旧断点与未知课程，零标记不参与重试',t=>{
  const {db,index}=setup(t);
  index.discover(cid,'3',[{type:'pdf'},{type:'discussion'}]);
  const sql=new DatabaseSync(path.join(index.dir.home,'learning.db'));
  sql.exec('DROP TABLE leases; DROP TABLE assessments'); sql.close();
  const raw={run:'old',updatedAt:'2099',queue:[course,{...course,cid:'2'}],results:{[cid]:{total:2,done:0,items:{
    3:{...chapter,state:'manual'},4:{name:'自学',points:0,state:'pending'}
  }}},checkpoints:[{courseKey:cid,chapterId:'3',type:'video',currentTime:1,duration:5}]};
  const data=offline(db,i=>diagnose(raw,i));
  assert.deepEqual(data.byReason,{pdf:1,discussion:1,unfinished_media:1,zero:1});
  assert.equal(data.coverage.chapters.unknownCourses,1);
  assert.equal(data.coverage.taskPointRate,null);
  assert.deepEqual(retryPlan(raw,data,{media:true}).targets,{[cid]:['3']});
  const restricted={...data,tasks:[...data.tasks,{courseId:cid,chapterId:'3',type:'verification'}]};
  assert.equal(retryPlan(raw,restricted,{media:true}).count,0);
  const check=new DatabaseSync(path.join(index.dir.home,'learning.db'),{readOnly:true});
  assert.equal(check.prepare("SELECT count(*) n FROM sqlite_master WHERE name IN ('leases','assessments')").get().n,0);
  check.close();
});

test('内嵌页重试耗尽保留错误并继续下一章，定向补偿只开失败章',async t=>{
  const {db,index}=setup(t);
  db.write('config',{retries:1,settleMs:0});
  const visits=[],done=new Set();
  const api={index,mediaOnly:true,withPage:(_,signal,fn)=>fn({}),
    chapters:async()=>['3','4'].map(id=>({...chapter,id,done:done.has(id)})),
    openChapter:async(page,c,r)=>{visits.push(r.id);return Object.assign(page,{id:r.id});},
    study:async page=>{
      if (page.id==='3' && visits.length<=2) throw new Error('frame.frameElement: Unable to adopt element handle from a different document');
      done.add(page.id);return {};
    }};
  const task=await run(db,[course],api);
  assert.deepEqual(visits,['3','3','4']);
  assert.equal(task.results[cid].items['3'].reason,'frame_error');
  const report=diagnose(task,index,{failed:true});
  assert.equal(report.byReason.frame_error,1);
  const {targets}=retryPlan(task,report,{failed:true});
  assert.deepEqual(targets,{[cid]:['3']});
  done.clear();
  const retried=await run(db,[course],{...api,resume:true,targets});
  assert.deepEqual(visits,['3','3','4','3']);
  assert.equal(retried.results[cid].items['3'].state,'done');
  assert.notEqual(retried.results[cid].items['4'].state,'done');
});
