import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {chromium} from 'playwright';
import '../fixtures/offline.js';
import {assessmentAction} from '../src/assessment-actions.js';
import {identity} from '../src/browser.js';
import {quizStore} from '../src/quiz-store.js';
import {storage} from '../src/store.js';
import {indexed} from '../src/task-service.js';

const course={cid:'1',clz:'2',name:'测试课程'};
const analysis={explanation:'逐项比对题面',source:'题干',confidence:'high',needsReview:false};
const args={code:'ARGS'};
async function setup(t,...markers) {
  const previous=process.env.XXT_HOME;
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-assessment-'));
  process.env.XXT_HOME=home;
  t.after(()=>{
    if (previous===undefined) delete process.env.XXT_HOME;
    else process.env.XXT_HOME=previous;
    fs.rmSync(home,{recursive:true,force:true});
  });
  const mark=name=>fs.writeFileSync(path.join(home,name),'');
  const unmark=name=>fs.unlinkSync(path.join(home,name));
  markers.forEach(mark);
  const attempts=()=>fs.statSync(path.join(home,'attempts'),{throwIfNoEntry:false})?.size??0;
  const db=storage(home);
  const state={cookies:[{name:'_uid',value:'123',domain:'.chaoxing.com',path:'/'}],origins:[]};
  db.write('session',{account:identity(state),state});
  const [quizId,workId]=await indexed(db,index=>{
    index.catalog(course,[{id:'101',name:'阅读',done:false}]);
    const [id]=index.discover('1:2','101',[{type:'quiz',title:'测验'}]);
    index.works(course,[{id:'1',title:'实验报告0',lab:true,pending:true,status:'未交'}]);
    return [id,index.tasks({type:'homework'})[0].id];
  });
  const run=(kind,id)=>(action,opts,body)=>assessmentAction(db,kind,action,id,opts,body);
  return {db,quizId,workId,quiz:run('quiz',quizId),work:run('work',workId),mark,unmark,attempts};
}

test('按 SQLite ID 区分任务，截图只读本题目录，附件和提交指令互斥',async t=>{
  const {db,quizId,workId,quiz,work}=await setup(t);
  assert.equal((await quiz('list',{course:'1:2',pending:true})).tasks[0].taskId,quizId);
  assert.equal((await work('list',{course:'2:1'})).count,0);
  assert.equal((await work('show')).task.workId,'1');
  assert.equal((await quiz('inspect')).next,'collect');
  await assert.rejects(assessmentAction(db,'work','show',quizId),args);
  await assert.rejects(assessmentAction(db,'quiz','show',workId),args);
  await assert.rejects(work('upload',{file:['a']}),args);
  await assert.rejects(work('upload',{question:1,file:'a'}),args);
  await assert.rejects(work('upload',{question:1,file:['a'],submit:true}),args);
  await assert.rejects(work('submit',{confirm:workId,question:1,file:['a']}),args);
  await assert.rejects(work('submit',{confirm:workId,answers:[]}),args);
  await assert.rejects(work('draft',{}, {taskId:quizId}),args);
  await assert.rejects(work('draft',{}, {confirm:workId}),args);
  await assert.rejects(work('fill'),args);
  await assert.rejects(work('draft'),args);
  await assert.rejects(quiz('image',{number:0}),args);
  const store=quizStore(db,identity(db.read('session').state),'1:2','101');
  const image=path.join(store.home,'1.png');
  fs.writeFileSync(image,'png');
  store.write('quiz',{courseId:'1:2',chapterId:'101',fingerprint:'v1',questions:[{number:1,visual:true,image}]});
  assert.equal((await quiz('image',{number:'1'})).image,image);
  fs.unlinkSync(image);
  fs.symlinkSync(path.join(db.home,'session.json'),image);
  await assert.rejects(quiz('image',{number:1}),args);
});

test('本地查询不迁移队列、不创建数据库或改写文件',async t=>{
  const {db,quiz,work}=await setup(t);
  db.write('tasks',{run:'unimported',state:'done',queue:[{...course,cid:'9'}]});
  const files=()=>fs.readdirSync(db.home,{recursive:true}).sort().map(name=>[name,fs.statSync(path.join(db.home,name)).mtimeMs]);
  const before=files();
  for (const action of ['list','show','inspect']) {
    await quiz(action);
    await work(action);
  }
  await assert.rejects(quiz('image',{number:1}),args);
  assert.deepEqual(files(),before);
  const empty=storage(path.join(db.home,'empty'));
  empty.write('session',db.read('session'));
  assert.equal((await assessmentAction(empty,'quiz','list')).count,0);
  assert.deepEqual(fs.readdirSync(empty.home),['session.json']);
});

test('受限章节下的普通标题测验只允许读取缓存信息',async t=>{
  const {db,quiz}=await setup(t);
  await indexed(db,index=>index.catalog(course,[{id:'101',name:'限时测验',done:false}]));
  assert.equal((await quiz('show')).task.chapter,'限时测验');
  await assert.rejects(quiz('collect'),{code:'MANUAL'});
});

test('作业 fill 当页填写后关闭，save 从空白页独立填答并新页核实',async t=>{
  const {db,work,attempts}=await setup(t,'works','answer-work','word-fill');
  const {template}=await work('collect');
  const body={...template,answers:[['一','二']],analysis:[analysis]};
  await work('draft',{}, {...body,analysis:[{...analysis,confidence:'low'}]});
  await assert.rejects(work('fill'),args);
  await work('draft',{},body);
  const filled=await work('fill');
  assert.deepEqual([filled.transient,filled.verified,filled.saved,filled.submitted],[true,true,null,false]);
  assert.match(filled.message,/自动保存未知/);
  const records=()=>db.read('session').state.origins.flatMap(o=>o.localStorage).filter(v=>v.name==='record');
  assert.deepEqual(records(),[]);
  assert.equal((await work('show')).task.stage,'drafted');
  const saved=await work('save');
  assert.deepEqual([saved.saved,saved.verified,saved.submitted],[true,true,false]);
  assert.deepEqual(JSON.parse(records()[0].value),body.answers[0]);
  assert.equal(attempts(),0);
});

test('测验草稿须复核，fill 新页读回，save 只核对，提交一次后按目录确认',async t=>{
  const {quiz,quizId,mark,attempts}=await setup(t,'chapter-quiz');
  const {template}=await quiz('collect');
  const body={...template,answers:[['A']],analysis:[analysis]};
  const confirm={confirm:quizId};
  await assert.rejects(quiz('draft',{}, {...body,fingerprint:'changed'}),args);
  await assert.rejects(quiz('draft',{}, {...body,submit:true}),args);
  const review=await quiz('draft',{}, {...body,analysis:[{...analysis,source:''}]});
  assert.equal(review.needsReview,true);
  await assert.rejects(quiz('fill'),args);
  await assert.rejects(quiz('submit',confirm),args);
  await quiz('draft',{},body);
  await assert.rejects(quiz('submit',confirm),args);
  assert.equal((await quiz('fill')).saved,false);
  await assert.rejects(quiz('fill'),args);
  mark('saved');
  await quiz('draft',{},body);
  assert.equal((await quiz('fill')).saved,true);
  assert.equal((await quiz('save')).checkOnly,true);
  await assert.rejects(quiz('submit',{confirm:'101'}),args);
  assert.equal(attempts(),0);
  const result=await quiz('submit',confirm);
  assert.deepEqual([result.id,result.submitted,result.verified,result.confirmed],[quizId,true,true,true]);
  await assert.rejects(quiz('submit',confirm));
  assert.equal((await quiz('list',{pending:true})).count,0);
  assert.equal(attempts(),1);
});

test('测验暂存答案变化时停止，提交回执与目录冲突时不重放',async t=>{
  const {quiz,quizId,mark,unmark,attempts}=await setup(t,'chapter-quiz','saved','no-update');
  const {template}=await quiz('collect');
  const body={...template,answers:[['A']],analysis:[analysis]};
  const submit=()=>quiz('submit',{confirm:quizId});
  await quiz('draft',{},body);
  assert.equal((await quiz('save')).saved,true);
  unmark('saved');
  await assert.rejects(submit());
  assert.equal(attempts(),0);
  mark('saved');
  await quiz('draft',{},body);
  await quiz('save');
  const result=await submit();
  assert.deepEqual([result.stage,result.verified,result.confirmed],['unconfirmed',false,false]);
  await assert.rejects(submit());
  assert.equal((await quiz('verify')).confirmed,false);
  await assert.rejects(submit());
  assert.equal(attempts(),1);
});

for (const uncertain of [false,true]) test(`作业提交核对整份答案，状态${uncertain?'未更新':'已确认'}时均防重`,async t=>{
  const {work,workId,mark,unmark,attempts}=await setup(t,'works','word-fill');
  const {template,questions}=await work('collect');
  const body={...template,answers:questions.map(q=>q.blanks.map(()=> 'A')),analysis:questions.map(()=>analysis)};
  const submit=()=>work('submit',{confirm:workId});
  await work('draft',{},body);
  await assert.rejects(submit(),args);
  assert.equal((await work('save')).saved,true);
  await assert.rejects(work('save'),args);
  await assert.rejects(work('submit',{confirm:'1'}),args);
  mark('empty-blank');
  await assert.rejects(submit(),{code:'MANUAL'});
  unmark('empty-blank');
  assert.equal(attempts(),0);
  if (uncertain) {
    mark('no-update');
    await assert.rejects(submit(),{code:'MANUAL'});
    assert.equal((await work('show')).task.stage,'unconfirmed');
  } else {
    const result=await submit();
    assert.deepEqual([result.id,result.workId,result.submitted,result.verified],[workId,'1',true,true]);
  }
  assert.equal((await work('verify')).confirmed,!uncertain);
  await assert.rejects(submit());
  assert.equal(attempts(),1);
});

test('作业素材下载到隔离目录，无提交',async t=>{
  const {work,attempts}=await setup(t,'works');
  const {materials,directory}=await work('download');
  assert.equal(materials.length,2);
  assert.ok(materials.every(m=>m.path.startsWith(directory+path.sep) && fs.existsSync(m.path)));
  assert.equal(attempts(),0);
});

test('指定题目的附件只暂存，新页读到同名附件后才返回成功',async t=>{
  const {work,db,attempts}=await setup(t,'works','word-fill');
  const file=path.join(db.home,'report.txt');
  fs.writeFileSync(file,'attachment');
  const launch=chromium.launch;
  t.after(()=>{chromium.launch=launch;});
  chromium.launch=async options=>{
    const browser=await launch(options);
    const create=browser.newContext.bind(browser);
    browser.newContext=async config=>{
      const ctx=await create(config);
      const html=body=>({contentType:'text/html; charset=utf-8',body});
      await ctx.route('**/dialogs/attachment_new/attachment.html',r=>r.fulfill(html(`
        <div id=pickfiles><input type=file multiple onchange="parent.insert(this.files[0].name)"></div>
        <div id=popUpload_scroll></div>`)));
      await ctx.route('**/work/dowork?*',r=>r.fulfill(html(`
        <div class=detailsHead><h2 class=mark_title>实验报告0</h2>题量: 1</div>
        <div class=questionLi><h3 class=mark_name>简答题 上传文件</h3>
          <div class=edui-for-attachment_new><button class=edui-button-body onclick="box.hidden=false">附件</button></div>
          <iframe id=ueditor_1 srcdoc="<body contenteditable=true></body>"></iframe></div>
        <div class=edui-dialog hidden id=box><iframe src="/dialogs/attachment_new/attachment.html"></iframe></div>
        <button type=button onclick="localStorage.file=attachment;receipt.innerText='暂存成功'">暂时保存</button>
        <button class=completeBtn onclick="recordSubmission()">提交作业</button><p id=receipt></p>
        <script>let attachment;
        function insert(name){
          attachment=name;
          const doc=ueditor_1.contentDocument, card=doc.createElement('iframe');
          card.className='attach-iframe';card.srcdoc='<div class=attach>'+name+'<br>1 KB</div>';
          doc.body.append(card);box.hidden=true;
        }
        window.onload=()=>{if(localStorage.file)insert(localStorage.file)};</script>`)));
      return ctx;
    };
    return browser;
  };
  const data=await work('upload',{question:'1',file:[file]});
  assert.deepEqual([data.question,data.files,data.saved,data.verified,data.submitted],[1,['report.txt'],true,true,false]);
  assert.equal(attempts(),0);
});
