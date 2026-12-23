import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {spawnSync} from 'node:child_process';
import {DatabaseSync} from 'node:sqlite';
import {identity} from '../src/browser.js';
import {storage} from '../src/store.js';
import {learning} from '../src/learning.js';
import {quizStore} from '../src/quiz-store.js';
import {capabilities,tracked} from '../src/actions.js';
import {inCard,scopedKey} from '../src/card-context.js';
import {assessmentAction} from '../src/assessment-actions.js';

const c={cid:'1',clz:'2',name:'课程'}, cid='1:2', chapter='101';
function fixture(t) {
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-actions-'));
  const db=storage(home);
  const state={cookies:[{name:'_uid',domain:'.chaoxing.com',value:'123',path:'/'}],origins:[]};
  const owner=identity(state);
  db.write('session',{state,account:owner});
  const index=learning(db,owner);
  t.after(()=>{index.close();fs.rmSync(home,{recursive:true,force:true});});
  index.catalog(c,[{id:chapter,name:'第一章',points:4}]);
  const [doc,quiz]=index.discover(cid,chapter,[{type:'article',content:{text:'图文正文'}},{type:'quiz'}]);
  const clip={type:'audio',mediaId:'clip',index:1,duration:60};
  const [media,other]=index.media(cid,chapter,[clip,{...clip,mediaId:'second',index:2}]);
  index.works(c,[{id:'1',pending:true,status:'未交',title:'实验报告0'}]);
  const work=index.tasks({type:'homework'})[0].id;
  function run(args,expected=0,input) {
    const r=spawnSync(process.execPath,['--import','./fixtures/offline.js','bin/xxt.js',...args.split(' '),'--json'],
      {env:{...process.env,XXT_HOME:home},encoding:'utf8',timeout:120000,input:JSON.stringify(input)});
    assert.ifError(r.error);
    assert.equal(r.status,expected,args+' '+r.stdout+r.stderr);
    assert.equal(r.stdout.trim().split('\n').length,1);
    assert.doesNotMatch(r.stdout,/_uid|SECRET|cookies|storageState/);
    const out=JSON.parse(r.stdout);
    assert.equal(out.code,expected);
    assert.equal(out.ok,expected===0);
    assert.ok(Array.isArray(out.actions) && typeof out.constraints==='object' && typeof out.data==='object' && 'error' in out);
    return out;
  }
  return {db,index,owner,run,doc,quiz,media,other,clip,work};
}

test('已缓存作业逐题判断能否填写，附件入口与题干附件独立',t=>{
  const {db,index,work}=fixture(t);
  const cache=questions=>{
    index.works(c,[{id:'1',pending:true,status:'未交',title:'实验报告0',editable:true,fingerprint:'v1',questions}]);
    return capabilities(db,work);
  };
  const text={type:'short-answer',writable:true,canAttach:false,attachments:['材料.pdf']};
  const unsupported={type:'unsupported',writable:false,canAttach:false};
  for (const data of [capabilities(db,work),cache([text,unsupported])]) {
    assert.equal(data.constraints.complete,false);
    assert.ok(!data.actions.includes('work draft') && !data.actions.includes('work upload'));
  }
  const upload=cache([text,{...unsupported,canAttach:true}]);
  assert.deepEqual(upload.constraints.uploadQuestions,[2]);
  assert.ok(upload.actions.includes('work upload') && !upload.actions.includes('work draft'));
  const cases=cache([text,text,text]);
  assert.ok(cases.actions.includes('work draft') && !cases.actions.includes('work upload'));
});

test('保留测验独占章节的旧音频断点，完整证据变化后恢复核查',t=>{
  const {run,db,index,media,clip}=fixture(t);
  const row={id:chapter,name:'第一章',points:1};
  index.catalog(c,[row]);
  const p={...clip,chapterId:chapter,courseKey:cid,currentTime:3};
  index.point(cid,chapter,p,'legacy');
  const quiz={id:'q',type:'quiz',assigned:true,done:false};
  index.observe(cid,chapter,[quiz]);
  assert.equal(index.task(media).unbound,true);
  assert.ok(!index.task(media).archived);
  index.inventory(cid,chapter,{cards:[{id:'default'}],skipped:[],complete:true},[]);
  assert.equal(index.retired(p),true);
  assert.equal(index.task(media).currentTime,3);
  assert.ok(!index.tasks({pending:true}).some(t=>t.id===media));
  assert.ok(!capabilities(db,media).actions.includes('media play'));
  const result=run('media inspect '+media);
  assert.equal(result.data.reason,'quiz_audio');
  assert.equal(result.data.playable,false);
  index.observe(cid,chapter,[quiz,{type:'audio',id:'a',assigned:true,done:null}]);
  assert.equal(index.retired(p),false);
  assert.equal(index.task(media).currentTime,3);
  assert.ok(!capabilities(db,media).actions.includes('media play'));
});

test('测验旧编号仅在指纹、任务点和标签内编号均唯一对应时指向新缓存',async t=>{
  const {index,db,owner,quiz}=fixture(t);
  const raw={id:'old-point',type:'quiz',done:false};
  index.observe(cid,chapter,[raw]);
  index.discover(cid,chapter,[{type:'quiz',point:raw}]);
  index.quizzes(cid,chapter,[{quizId:'quiz',fingerprint:'f'}]);
  const attach=(card,fp)=>inCard({id:card,index:2},()=>{
    const p={...raw,id:scopedKey(raw.id),assigned:true};
    index.observe(cid,chapter,[p]);
    index.discover(cid,chapter,[{type:'quiz',point:p}]);
    const quizId=scopedKey('quiz');
    const data={courseId:cid,chapterId:chapter,quizId,fingerprint:fp,questions:[{type:'single',text:'Q'}]};
    quizStore(db,owner,cid,chapter,quizId).write('quiz',data);
    return index.quizzes(cid,chapter,[data])[0];
  });
  attach('card-a','another');
  assert.equal(index.task(quiz).replacementId,undefined);
  const id=attach('card-a','f');
  assert.equal(index.task(quiz).replacementId,id);
  assert.deepEqual(index.tasks({pending:true,type:'quiz'}).map(t=>t.id),[id]);
  assert.equal((await assessmentAction(db,'quiz','show',quiz)).taskId,id);
  await assert.rejects(assessmentAction(db,'quiz','draft',quiz,{},{}),{code:'ARGS'});
  attach('card-b','f');
  assert.equal(index.task(quiz).replacementId,undefined);
});

test('标签加载不稳时可重新查章内任务点，恢复后才可取题，受限或忙碌时不建议重扫',t=>{
  const {db,index}=fixture(t);
  const card={id:'unit',index:2,label:'练习'};
  const id=inCard(card,()=>{
    index.observe(cid,chapter,[]);
    return index.discover(cid,chapter,[{type:'quiz'}])[0];
  });
  const skip=reason=>index.inventory(cid,chapter,{cards:[],skipped:[{...card,reason}],complete:false},[]);
  skip('unstable');
  const stale=capabilities(db,id);
  assert.equal(stale.constraints.cardStatus,'skipped:unstable');
  assert.ok(stale.actions.includes('points') && !stale.actions.includes('quiz collect'));
  assert.ok(!capabilities(db,id,{hasSession:true,browserBusy:true}).actions.includes('points'));
  skip('restricted');
  assert.ok(!capabilities(db,id).actions.includes('points'));
  inCard(card,()=>index.observe(cid,chapter,[{id:'point',type:'quiz',done:false,assigned:true}]));
  const restored=capabilities(db,id);
  assert.equal(restored.constraints.cardStatus,'visited');
  assert.ok(restored.actions.includes('quiz collect') && !restored.actions.includes('points'));
});

test('新旧命令协议一致，按任务而非固定链条公开动作',t=>{
  const {run,db,doc,media,quiz,work}=fixture(t);
  const caps=run('capabilities');
  assert.ok(caps.data.operations.some(o=>o.name==='media play'&&o.online));
  assert.ok(caps.data.commands.includes('answer'));
  assert.equal(run('status').data.active,false);
  assert.equal(run('courses').data.courses[0].id,cid);
  assert.equal(run('chapters '+cid).data.chapters[0].id,chapter);
  assert.equal(run('cards '+cid+' '+chapter).data.complete,false);
  assert.equal(run('quiz list --pending --course 1:2').data.tasks[0].taskId,quiz);
  assert.equal(run('work list --pending').data.tasks[0].taskId,work);
  assert.equal(run('work show '+work).data.task.workId,'1');
  assert.equal(run('media status '+media).data.state,'idle');
  assert.equal(run('media inspect '+media).data.playable,true);
  const actions=run('task '+media).actions;
  assert.ok(actions.includes('media play') && actions.includes('page inspect') && !actions.includes('quiz fill'));
  assert.equal(run('document page '+doc+' 1').data.page.text,'图文正文');
  assert.ok(run('capabilities '+doc).actions.includes('document read'));
  assert.ok(!run('capabilities '+quiz).actions.includes('quiz submit'));
  run('work submit '+work+' --confirm '+quiz,8);
  run('work upload '+work+' --question 0 --file local',8);
  run('quiz show '+work,8);
  run('quiz list --submit 101',8);
  run('document page '+doc+' -1',8);
  run('invalid-command',8);
  db.remove('session');
  assert.ok(run('capabilities').actions.includes('login'));
  run('events',3);
});

test('增量游标分页无重叠，保留状态与错误，不记录原始草稿和报错',async t=>{
  const {db,index,run,doc}=fixture(t);
  const start=run('events').data.cursor;
  await assert.rejects(tracked(db,'document read',doc,async()=>{throw Object.assign(new Error('SECRET'),{code:'MANUAL'});}),{code:'MANUAL'});
  run(`draft ${doc} --stdin`,0,{note:'机密草稿'});
  const memory=run('task '+doc).data.task;
  assert.equal(memory.attempts,2);
  assert.equal(memory.lastAction,'draft');
  assert.equal(memory.lastError.code,4);
  assert.equal(memory.localState,'drafted');
  assert.equal(memory.platformState,'unknown');
  const rows=[];
  let cursor=start;
  for(let i=0;i<10;i++) {
    const batch=run(`events --task ${doc} --since ${cursor} --limit 2`).data;
    rows.push(...batch.events);
    assert.ok(batch.cursor>cursor);
    cursor=batch.cursor;
    if (!batch.more) break;
  }
  assert.deepEqual(rows.map(r=>r.phase),['start','result','start','state','result']);
  assert.doesNotMatch(JSON.stringify(rows),/SECRET|机密草稿/);
  assert.deepEqual(index.events({since:cursor}),{cursor,more:false,events:[]});
  assert.deepEqual(index.task(doc).events.map(e=>e.state),['drafted','pending']);
  for (const bad of ['--since -1','--since 1.1','--limit 501','--limit 0','--since 9007199254740992']) run('events '+bad,8);
});

test('复合题允许离线草稿，未核实填写控件不提供填答和提交动作',t=>{
  const {db,index,owner,quiz,run}=fixture(t);
  const q={number:1,subNumber:1,type:'single',options:[{key:'A'},{key:'B'}]};
  const data={courseId:cid,chapterId:chapter,questions:[q],complete:true,fingerprint:'v1'};
  const store=quizStore(db,owner,cid,chapter);
  store.write('quiz',data);
  index.quizzes(cid,chapter,[data]);
  const {constraints,actions}=capabilities(db,quiz);
  assert.ok(constraints.complete && !constraints.writable && actions.includes('quiz draft'));
  const draft={...run('quiz inspect '+quiz).data.template,answers:[['A']],analysis:[{explanation:'已核对',source:'材料',confidence:'high',needsReview:false}]};
  const result=run('quiz draft '+quiz+' --stdin',0,draft);
  assert.equal(result.data.state,'drafted');
  assert.ok(!result.actions.includes('quiz fill'));
  store.write('quiz',{...data,writable:false});
  run('quiz fill '+quiz,4);
  index.quizPhase(quiz,'saved','v1');
  assert.ok(!capabilities(db,quiz).actions.includes('quiz submit'));
});

test('浏览器锁定时离线取题和草稿可用，活动媒体仅可控制同一项',async t=>{
  const {db,index,owner,run,media,other,quiz}=fixture(t);
  const q={number:1,type:'single',options:[{key:'A'}]};
  const cache={courseId:cid,chapterId:chapter,questions:[q],complete:true,writable:true,fingerprint:'v1'};
  quizStore(db,owner,cid,chapter).write('quiz',cache);
  index.quizzes(cid,chapter,[cache]);
  await db.exclusive(async()=>{
    db.write('media-job',{owner,taskId:media,runId:'run',pid:process.pid,state:'running'});
    const packet=run('quiz inspect '+quiz);
    assert.equal(packet.constraints.browserBusy,true);
    assert.ok(packet.actions.includes('quiz draft') && !packet.actions.includes('quiz collect'));
    const draft={...packet.data.template,answers:[['A']],analysis:[{explanation:'比对',source:'题干',confidence:'high',needsReview:false}]};
    assert.equal(run('quiz draft '+quiz+' --stdin',0,draft).data.state,'drafted');
    assert.ok(!run('quiz show '+quiz).actions.includes('quiz fill'));
    assert.ok(run('capabilities '+media).actions.includes('media pause'));
    assert.ok(!run('capabilities '+other).actions.includes('media stop'));
    run('quiz collect '+quiz,5);
    db.remove('media-job');
  });
  assert.ok(run('capabilities '+quiz).actions.includes('quiz fill'));
  assert.ok(!capabilities(db,quiz).actions.includes('quiz submit'));
  index.quizPhase(quiz,'saved','v1');
  assert.ok(run('capabilities '+quiz).actions.includes('quiz submit'));
  index.quizPhase(quiz,'unconfirmed','v1');
  assert.ok(!run('capabilities '+quiz).actions.includes('quiz submit'));
});

test('锁心跳已过期但播放进程存活时不可抢占，进程退出后可正常接管',async t=>{
  const {db}=fixture(t);
  const lock=path.join(db.home,'active.lock');
  fs.mkdirSync(lock);
  fs.utimesSync(lock,new Date(0),new Date(0));
  for (const name of ['media-job','tasks']) {
    db.write(name,{pid:process.pid,state:'running'});
    await assert.rejects(db.exclusive(()=>assert.fail('浏览器还在使用中')),{code:'ELOCKED'});
    db.write(name,{pid:null,state:'stopped'});
  }
  assert.equal(await db.exclusive(()=>true),true);
});

test('单项进度不影响旧队列和相邻片段，原批次仍能寻回断点',t=>{
  const {db,index,clip,media,other}=fixture(t);
  index.point(cid,chapter,{...clip,currentTime:16},'batch');
  index.singleMedia(media,'running',{...clip,currentTime:20,runId:'only'});
  assert.equal(index.checkpoints('batch')[0].currentTime,16);
  assert.equal(index.task(other).state,'pending');
  assert.throws(()=>index.singleMedia(other,'running',{...clip,currentTime:20}),{code:'ARGS'});
  index.singleMedia(media,'stopped');
  assert.equal(index.task(media).state,'paused');
  assert.ok(capabilities(db,media).actions.includes('media resume'));
  index.singleMedia(media,'done');
  assert.ok(!capabilities(db,media).actions.includes('media resume'));
  assert.equal(index.task(media).platformState,'done');
  assert.equal(index.task(other).state,'pending');
});

test('单项测验缺选项时两种取题入口都返回未完成，保留可读内容并禁止起草',t=>{
  const {db,run,quiz}=fixture(t);
  for (const flag of ['chapter-quiz','partial-quiz']) fs.writeFileSync(path.join(db.home,flag),'');
  for (const cmd of [`quiz collect ${quiz}`,`answer ${quiz} --collect`]) {
    const out=run(cmd,2);
    assert.equal(out.data.complete,false);
    assert.equal(out.data.questions.length,1);
    assert.match(out.data.reasons.join(' '),/选项/);
    assert.ok(!out.actions.includes('quiz draft') && !out.data.template);
  }
  assert.equal(run('quiz show '+quiz).data.quiz.complete,false);
  assert.equal(fs.existsSync(path.join(db.home,'attempts')),false);
});

test('单项测验从指定 ID 采集，按动作回报已暂存、提交和防重结果',t=>{
  const {db,run,quiz}=fixture(t);
  for (const flag of ['chapter-quiz','saved']) fs.writeFileSync(path.join(db.home,flag),'');
  const packet=run('quiz collect '+quiz);
  assert.ok(packet.actions.includes('quiz draft'));
  const draft={...packet.data.template,answers:[['A']],analysis:[{explanation:'逐项核对',source:'题干',confidence:'high',needsReview:false}]};
  const saved=run(`quiz draft ${quiz} --stdin`,0,draft);
  assert.ok(saved.actions.includes('quiz fill') && !saved.actions.includes('quiz submit'));
  const check=run('quiz save '+quiz);
  assert.ok(check.data.checkOnly && check.data.saved && check.actions.includes('quiz submit'));
  const done=run(`quiz submit ${quiz} --confirm ${quiz}`);
  assert.ok(done.data.confirmed && !done.actions.includes('quiz submit'));
  run(`quiz submit ${quiz} --confirm ${quiz}`,8);
  assert.equal(fs.statSync(path.join(db.home,'attempts')).size,1);
});

test('同一作业并发提交只允许一个进入，草稿变动和重复提交受阻',async t=>{
  const {db,index,work}=fixture(t);
  const body={fingerprint:'draft1',answers:[['B']]};
  index.draft(work,body);
  index.startWorkFill(work,body);
  index.finishWorkFill(work,body,true);
  assert.throws(()=>index.beginSubmission(work,{...body,answers:[['C']]}),{code:'ARGS'});
  await tracked(db,'work submit',work,async()=>{
    await assert.rejects(tracked(db,'work submit',work,async()=>assert.fail('不应重复执行')),{code:'ELOCKED'});
    index.beginSubmission(work,body);
    assert.throws(()=>index.beginSubmission(work,body),{code:'ARGS'});
    return {confirmed:false};
  });
  assert.equal(index.task(work).state,'unconfirmed');
  assert.equal(index.task(work).lastError.code,4);
});

test('旧库不新增表即可读游标和任务，首次写入时迁移',t=>{
  const {db,index,run,doc,owner}=fixture(t);
  const file=path.join(index.dir.home,'learning.db');
  const sql=new DatabaseSync(file);
  sql.exec('DROP TABLE action_events');
  const before=fs.statSync(file).mtimeMs;
  const cursor=run('events').data.cursor;
  assert.equal(run('task '+doc).task.attempts,0);
  assert.equal(fs.statSync(file).mtimeMs,before);
  const upgraded=learning(db,owner);
  upgraded.emit(doc,'document.read');
  assert.equal(upgraded.events({since:cursor}).events[0].action,'document.read');
  upgraded.close();
  sql.close();
});
