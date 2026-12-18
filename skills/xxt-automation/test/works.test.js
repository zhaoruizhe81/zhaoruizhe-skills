import test from 'node:test';
import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { mkdtempSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

test('作业 CLI 隔离列表、核对题目、班级及提交意图', {timeout:90000}, async t=>{
  const home=mkdtempSync(join(tmpdir(),'xxt-works-'));
  t.after(()=>rmSync(home,{recursive:true,force:true}));
  writeFileSync(join(home,'works'),'');
  async function run(expected,...args) {
    const {stdout,code=0}=await promisify(execFile)(process.execPath,
      ['--import','./fixtures/offline.js','bin/xxt.js',...args,'--json'],
      {env:{...process.env,XXT_HOME:home},timeout:18000}).catch(e=>e);
    assert.equal(code,expected,stdout);
    assert.doesNotMatch(stdout,/SECRET|https?:|_uid/);
    const data=JSON.parse(stdout);
    assert.equal(data.code,expected);
    return data;
  }
  await run(8,'work','1','1','--file','a.zip','--submit','2');
  await run(8,'work','1','1','--existing','a.zip');
  await run(3,'works','1');
  await run(0,'login');
  const {courses:[course]}=await run(0,'works','--all','--pending');
  assert.deepEqual(course.works.map(w=>w.id),['1','3']);
  assert.equal(course.works[0].lab,true);
  assert.equal(course.labs[0].name,'上机实验一');
  const {work}=await run(0,'work','1','1');
  assert.equal(work.questions.length,2);
  assert.equal(work.questions[1].canAttach,true);
  assert.equal(work.questions[0].images,1);
  assert.equal(work.period,'周五');
  await run(8,'work','1','1','--file','a.zip');
  await run(4,'work','1','3','--question','1','--file','a.zip');
  writeFileSync(join(home,'mismatch'),'');
  await run(7,'work','1','1');
  const partial=await run(7,'works','1');
  assert.equal(partial.courses[0].works,null);
  assert.equal(partial.courses[0].labs.length,1);
});
