import test from 'node:test';
import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { existsSync, mkdtempSync, readFileSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

function setup(t) {
  const home=mkdtempSync(join(tmpdir(),'xxt-works-'));
  t.after(()=>rmSync(home,{recursive:true,force:true}));
  writeFileSync(join(home,'works'),'');
  async function run(expected,...args) {
    const {stdout,stderr,code=0}=await promisify(execFile)(process.execPath,
      ['--import','./fixtures/offline.js','bin/xxt.js',...args,'--json'],
      {env:{...process.env,XXT_HOME:home},timeout:45000}).catch(e=>e);
    assert.equal(code,expected,stdout||stderr);
    assert.doesNotMatch(stdout,/SECRET|https?:|_uid/);
    const data=JSON.parse(stdout);
    assert.equal(data.code,expected);
    return data;
  }
  return {home,run};
}

test('作业 CLI 忽略同名同 ID 互评、核对题目、班级及提交意图', {timeout:180000}, async t=>{
  const {home,run}=setup(t);
  await run(8,'work','1','1','--file','a.zip','--submit','2');
  await run(8,'work','1','1','--submit','2');
  await run(8,'work','1','1','--question','1','--submit','1');
  await run(8,'work','1','1','--download','--submit','1');
  await run(8,'work','1','1','--existing','a.zip');
  await run(3,'works','1');
  await run(0,'login');
  const {courses:[course]}=await run(0,'works','--all','--pending','--interval','2');
  assert.deepEqual(course.works.map(w=>w.id),['1','3']);
  assert.equal(course.works[0].lab,true);
  assert.equal(course.labs[0].name,'上机实验一');
  const {work}=await run(0,'work','1','1');
  assert.ok(!('routes' in work));
  assert.ok(work.taskId);
  assert.equal(work.questions.length,2);
  assert.equal(work.questions[1].canAttach,true);
  assert.equal(work.questions[0].images,1);
  assert.equal(work.period,'周五');
  await run(8,'work','1','1','--file','a.zip');
  await run(4,'work','1','3','--question','1','--file','a.zip');
  writeFileSync(join(home,'mismatch'),'');
  await run(7,'work','1','1');
  const partial=await run(7,'works','1','--interval','2');
  assert.equal(partial.courses[0].works,null);
  assert.equal(partial.courses[0].labs.length,1);
});

test('作业正文保留过程文件，CLI 提交要求只含目标格式及依据', async t=>{
  const {home,run}=setup(t);
  writeFileSync(join(home,'notebook-work'),'');
  await run(0,'login');
  const {work}=await run(0,'work','1','1');
  assert.match(work.questions[0].text,/demo\.py.*scores\.xlsx.*figure\.png/);
  assert.deepEqual(work.requirements[0].formats,['ipynb','mp4']);
  assert.deepEqual(work.requirements[0].evidence,['提交附件格式：.ipynb 和 .mp4']);
});

test('纯答案 CLI 读取五题 42 空、阻止缺项、只确认一次并回查平台', {timeout:180000}, async t=>{
  const {home,run}=setup(t);
  const mark=name=>writeFileSync(join(home,name),'');
  const attempts=join(home,'attempts');
  const submit=code=>run(code,'work','1','1','--submit','1');
  mark('word-fill');
  await run(0,'login');
  const {work}=await run(0,'work','1','1');
  assert.equal(work.questions.length,5);
  assert.equal(work.blankCount,42);
  assert.equal(work.filledCount,42);
  assert.deepEqual(work.questions.map(q=>q.blanks.length),[8,9,8,9,8]);
  const first=work.questions[0];
  assert.match(first.text,/function test\(\) \{\n  【空1】 x0=0;\n  【空2】 x1=0;/);
  assert.deepEqual(first.wordBank,[{label:'A',text:'const'},{label:'B',text:'let'}]);
  assert.deepEqual(first.blanks[7],{number:8,selected:'A'});
  assert.deepEqual(first.options,['A. const','B. let']);
  mark('missing-bank');
  assert.match((await run(7,'work','1','1')).error,/候选词/);
  rmSync(join(home,'missing-bank'));
  mark('empty-blank');
  const incomplete=(await run(0,'work','1','1')).work;
  assert.equal(incomplete.filledCount,41);
  assert.equal(incomplete.questions.at(-1).blanks.at(-1).selected,null);
  assert.match((await submit(4)).error,/第 5 题/);
  rmSync(join(home,'empty-blank'));
  await run(4,'work','1','2','--submit','2');
  assert.equal(existsSync(attempts),false);
  const {work:done}=await submit(0);
  assert.equal(done.verified,true);
  assert.equal(done.submitted,true);
  assert.equal(done.status,'已提交');
  await submit(4);
  assert.equal(readFileSync(attempts,'utf8'),'1');
});

test('纯答案 CLI 即使有提交成功文字也要求新页面核对同一作业', {timeout:45000}, async t=>{
  const {home,run}=setup(t);
  for (const name of ['word-fill','no-update']) writeFileSync(join(home,name),'');
  await run(0,'login');
  const result=await run(4,'work','1','1','--submit','1');
  assert.match(result.error,/重新查询未确认/);
  assert.equal(readFileSync(join(home,'attempts'),'utf8'),'1');
});
