import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {chromium} from 'playwright';
import {storage} from '../src/store.js';
import {learning} from '../src/learning.js';
import {offline} from '../src/diagnose.js';
import {audit,inspectStats} from '../src/audit.js';

const courseId='12:34',course={cid:'12',clz:'34',name:'样课',url:'https://fixture.chaoxing.com/course?courseId=12&clazzId=34&cpi=abc'};
const other={...course,clz:'35'},queue={queue:[course,other]};
const codes=rows=>rows.map(r=>r.code);

test('按班级审计真实只读索引，目录确认、单项冲突、未识别点、作业和及格线各自保留',t=>{
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-audit-'));
  t.after(()=>fs.rmSync(home,{recursive:true,force:true}));
  const db=storage(home,()=>{}),account='1'.repeat(64);
  db.write('session',{account});
  const index=learning(db,account);
  try {
    index.catalog(course,[{id:'1',done:true},{id:'2',done:false,points:99},{id:'3',done:false,points:0}]);
    // 第一章没有任务行，仍应核对尚有旧观察记录的任务点。
    index.observe(courseId,'1',[{id:'a',type:'video',assigned:true,done:false}]);
    index.observe(courseId,'2',[
      {id:'a',type:'video',assigned:true,done:false},{id:'b',type:'quiz',assigned:true,done:null,evidence:'conflict'},
      {id:'c',type:'article',assigned:false,done:true},{id:'d',type:'audio',resource:true,done:false}
    ]);
    index.works(course,[{id:'7',title:'报告',status:'未交',pending:true},{id:'8',title:'练习',status:'待批阅'}]);
    index.catalog(other,[{id:'1',done:true}]);
    index.observe('12:35','1',[{id:'a',type:'video',assigned:true,done:true}]);
  } finally { index.close(); }
  const evidence={courses:[{courseId,taskPoints:{completed:5,total:8},chapters:{completed:2,total:3},
    progress:0.625,score:59.9,passScore:60,requirements:['期末须及格']},{courseId:'12:35',score:60,passScore:60}]};
  const task={...queue,updatedAt:'2000',results:{[courseId]:{done:1,total:1,items:{1:{state:'done'}}}}};
  const result=offline(db,i=>audit(task,i,{evidence}));
  const [a,b]=result.courses;
  assert.deepEqual(a.chapters,{source:'index',completed:1,total:3,rate:1/3,zero:1});
  assert.deepEqual(a.observedPoints,{scope:'observed',completed:1,pending:2,unknown:1,total:4,rate:0.25});
  assert.deepEqual(a.required,{scope:'observed',completed:0,pending:2,unknown:1,total:3,rate:0});
  assert.deepEqual(a.gaps.find(r=>r.code==='chapters_pending').chapterIds,['2','3']);
  assert.deepEqual(a.gaps.filter(r=>r.workId).map(r=>r.workId),['7']);
  assert.equal(a.gaps.find(r=>r.code==='points_unobserved').count,5);
  assert.equal(a.gaps.find(r=>r.code==='below_pass_score').shortfall,0.1);
  assert.equal(a.grade.meetsPassScore,false);
  assert.deepEqual(codes(a.conflicts).sort(),['chapter_count','chapter_point','point_markers']);
  assert.deepEqual(codes(a.unknown).sort(),['inventory','inventory','point_state','requirements_review','zero_marker']);
  assert.equal(a.taskPointRate,5/8);
  assert.equal(b.grade.meetsPassScore,true);
  assert.equal(b.required.completed,1);
  assert.equal(b.taskPointRate,null);
  assert.equal(result.summary.conflicts,3);
  const [only]=offline(db,i=>audit(null,i,{course:courseId,evidence:{courseId,taskPoints:{completed:2,total:2}}})).courses;
  assert.ok(codes(only.conflicts).includes('point_count'));
});

test('空索引、未知目录、零分母、部分平台证据或本地草稿均不推出平台完成和及格',()=>{
  const task={...queue,results:{[courseId]:{done:0,total:1,items:{2:{name:'测验',state:'drafted',points:9}}}}};
  const [a,b]=audit(task,null,{evidence:{courseId,score:0,taskPoints:{completed:2}}}).courses;
  assert.equal(a.chapters.rate,0);
  assert.equal(a.required.rate,null);
  assert.equal(a.platform.progress,null);
  assert.equal(a.taskPointRate,null);
  assert.equal(a.grade.meetsPassScore,null);
  assert.equal(b.chapters.total,null);
  assert.equal(b.chapters.rate,null);
  assert.ok(codes(b.unknown).includes('catalog'));
  const [zero]=audit({queue:[course],results:{[courseId]:{done:0,total:0,items:{}}}},null,
    {evidence:{courseId,taskPoints:{completed:0,total:0},score:0,passScore:0}}).courses;
  assert.equal(zero.taskPointRate,null);
  assert.equal(zero.chapters.rate,null);
  assert.equal(zero.grade.meetsPassScore,true);
  assert.equal(audit(null,null).count,0);
});

test('证据必须唯一匹配当前课程班级，拒绝错误结构、类型、范围和不可能的计数',()=>{
  for (const evidence of [null,'12:34',[],{}, {courses:{}},{courseId:'12:99'},{courseId:'12:35'},
    {courses:[{courseId},{courseId}]},{courseId,other:true},{courseId,progress:50},{courseId,score:'60'},
    {courseId,passScore:NaN},{courseId,score:101},{courseId,requirements:[' ']},{courseId,taskPoints:{completed:-1}},
    {courseId,chapters:{completed:2,total:1}},{courseId,chapters:{total:0.1}},{courseId,taskPoints:{completed:true}},
    {courseId,score:60,conflicts:['score']},{courseId,conflicts:['unexpected']}]) {
    assert.throws(()=>audit(queue,null,{course:courseId,evidence}),{code:'ARGS'});
  }
  assert.throws(()=>audit(queue,null,{course:'12:99'}),{code:'ARGS'});
});

test('隔离目录仅采集可见的同课个人统计，屏蔽其他班级、平均分、隐藏数字和验证页',async t=>{
  const browser=await chromium.launch({channel:'chromium',headless:true});
  t.after(()=>browser.close());
  const context=await browser.newContext({serviceWorkers:'block'}),requests=[];
  const routes=new Map([
    [course.url,`<div class="chapter_item"><div>我的课程成绩：20分</div></div>
      <p>班级平均成绩：99分</p><p>任务点完成：0/3</p><div>课程及格线：60分</div>
      <div>我的学习进度：<b>62.5％</b></div><p>我的章节完成情况：2/3</p>
      <div data-clazzid="35"><p>我的课程成绩：95分</p></div>
      <p>我的课程成绩：<b data-class-id="35">50分</b></p><p data-studentid="7">个人课程成绩：30分</p>
      <p>我的课程成绩：<span style="opacity:0">98</span>分</p><p hidden>我的任务点：1/1</p>
      <iframe src="/data?courseid=12&classid=34"></iframe><iframe src="/data?courseid=12&classid=35"></iframe>
      <iframe style="opacity:0" src="/hidden?courseid=12&classid=34"></iframe>
      <a href="/exam?courseid=12&classid=34">个人学情统计</a>`],
    ['https://fixture.chaoxing.com/data?courseid=12&classid=34','<p>本人课程成绩：68分</p><p>我的任务点：5/8</p><div>课程成绩要求：期末须及格</div>'],
    ['https://fixture.chaoxing.com/data?courseid=12&classid=35','<p>我的任务点：1/2</p><iframe src="/nested?courseid=12&classid=34"></iframe>'],
    ['https://fixture.chaoxing.com/nested?courseid=12&classid=34','<p>我的课程成绩：66分</p>'],
    ['https://fixture.chaoxing.com/hidden?courseid=12&classid=34','<p>我的任务点：0/3</p>']
  ]);
  await context.route('**/*',route=>{
    const url=route.request().url();
    requests.push(url);
    return routes.has(url)?route.fulfill({contentType:'text/html; charset=utf-8',body:routes.get(url)}):route.abort();
  });
  const page=await context.newPage();
  await page.goto(course.url);
  const before=requests.slice();
  const evidence=await inspectStats(page,course);
  assert.deepEqual(evidence,{courseId,chapters:{completed:2,total:3},taskPoints:{completed:5,total:8},progress:0.625,
    score:68,passScore:60,requirements:['期末须及格'],conflicts:[]});
  assert.deepEqual(audit(queue,null,{evidence}).courses[0].platform,evidence);
  await assert.rejects(inspectStats(page,other),{code:'STRUCTURE'});
  assert.deepEqual(requests,before);
  await page.setContent('<p>我的课程成绩：88</p><p>本人课程成绩：90</p><p>个人课程成绩：88</p><p>课程进度：99%</p>');
  const conflict=await inspectStats(page,course);
  assert.deepEqual(conflict.conflicts,['score']);
  assert.equal(conflict.score,null);
  assert.equal(conflict.progress,null);
  assert.ok(codes(audit(queue,null,{evidence:conflict}).courses[0].conflicts).includes('platform_values'));
  await page.setContent('<div>请完成人脸验证</div>');
  await assert.rejects(inspectStats(page,course),{code:'MANUAL'});
});
