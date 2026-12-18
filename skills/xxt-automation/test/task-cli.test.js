import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';

function setup(t) {
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-task-cli-'));
  t.after(()=>fs.rmSync(home,{recursive:true,force:true}));
  const mark=name=>fs.writeFileSync(path.join(home,name),'');
  function run(args,expected=0,input='') {
    const r=spawnSync(process.execPath,['--import','./fixtures/offline.js','bin/xxt.js',...args.split(' '),'--json'],
      {env:{...process.env,XXT_HOME:home},encoding:'utf8',timeout:45000,input});
    assert.equal(r.status,expected,r.stdout+r.stderr);
    assert.doesNotMatch(r.stdout,/_uid|SECRET|cookies|storageState/);
    const data=JSON.parse(r.stdout);
    assert.equal(data.code,expected);
    return data;
  }
  run('login');
  return {run,mark,home};
}

test('CLI 断网续扫、离线草稿、课件采集、目录复核及差异报告',t=>{
  const {run,mark}=setup(t);
  const cmd='scan 1 --chapters-only --interval 2';
  mark('disconnect-once');
  assert.equal(run(cmd,6).finished,false);
  run(`${cmd} --resume --catalog-only`,8);
  assert.equal(run(`${cmd} --resume`).finished,true);
  const rows=run('tasks --pending --type pdf --course 1:2');
  assert.equal(rows.count,1);
  const item=run('next --queue agent').task;
  assert.equal(run('materials --pending --course 1:2').materials[0].id,item.id);
  assert.equal(run('diagnose --type pdf').tasks[0].queue,'agent');
  const {lease}=run('next --claim --queue agent --by alice');
  assert.equal(run('next --claim').task,null);
  run(`draft ${item.id} --stdin`,5,'{"text":"冲突"}');
  assert.equal(run(`release ${item.id} --token ${lease.token}`).released,true);
  assert.equal(item.id,rows.tasks[0].id);
  const fetched=run(`fetch ${item.id}`);
  assert.match(fetched.content.text,/阅读文档/);
  assert.equal(fetched.id,item.id,JSON.stringify(fetched));
  assert.equal(fetched.changed,false);
  assert.equal(fetched.confirmed,false);
  assert.equal(run(`extract ${item.id}`,2).missing,true);
  assert.equal(run(`draft ${item.id} --stdin`,0,'{"text":"笔记"}').submitted,false);
  assert.equal(run(`task ${item.id}`).task.draft.text,'笔记');
  assert.equal(run('next --queue agent').task,null);
  mark('complete');
  assert.equal(run(`verify ${item.id}`).confirmed,true);
  assert.equal(run('tasks --pending').count,0);
  assert.equal(run('report --diff').learning.courses[0].completed,1);
  run(`draft ${item.id} --stdin`,8,'{"text":"不能覆盖"}');
  run('tasks --type invalid',8);
});

test('测验批量采集、缓存、复核、填答重开与未确认防重，目录回查才完成',t=>{
  const {run,mark,home}=setup(t);
  mark('chapter-quiz');
  run('scan 1 --chapters-only --interval 2');
  const missing=run('quizzes check --missing');
  assert.equal(missing.count,1);
  assert.equal(run('quizzes collect --missing --interval 2').refresh.results[0].complete,true);
  const {quiz,task}=run('quizzes next');
  assert.equal(quiz.questions.length,1);
  assert.equal(run('quizzes collect --missing').refresh.results.length,0);
  const body={courseId:'1:2',chapterId:'101',fingerprint:quiz.fingerprint,answers:[['A']]};
  const fill='quiz 1:2 101 --answers-stdin';
  const draft=`draft ${task.id} --stdin`;
  assert.equal(run(draft,0,JSON.stringify({...body,needsReview:true})).state,'review');
  assert.equal(run('quizzes --review').count,1);
  run(fill,8,JSON.stringify(body));
  const input=JSON.stringify(body);
  run(draft,0,input);
  assert.equal(run(fill,2,input).saved,false);
  mark('saved'); run(draft,0,input);
  assert.equal(run(fill,0,input).stage,'saved');
  assert.equal(run('report --summary --quiz').quizzes[0].stage,'saved');
  mark('no-update');
  assert.equal(run(fill+' --submit 101',4,input).stage,'unconfirmed');
  run(fill+' --submit 101',8,input);
  assert.equal(fs.readFileSync(path.join(home,'attempts'),'utf8'),'1');
  mark('complete');
  assert.equal(run('verify --pending --interval 2').confirmed,1);
  assert.equal(run('quizzes --pending').count,0);
  assert.equal(run('report --coverage').coverage.chapters.completed,1);
});

test('CLI 作业扫描验证中断后保留已完成课程，按作业 ID 下载和回查',t=>{
  const {run,mark,home}=setup(t);
  mark('works'); mark('verify-scan');
  const cmd='scan --all --catalog-only --interval 2';
  run(cmd,4);
  const first=run('tasks --pending --type homework');
  assert.equal(first.count,2);
  fs.unlinkSync(path.join(home,'visited-first'));
  mark('verified');
  assert.equal(run(`${cmd} --resume`).finished,true);
  assert.equal(fs.existsSync(path.join(home,'visited-first')),false);
  assert.equal(run('tasks --type homework --pending').count,4);
  const item=first.tasks.find(t=>t.workId==='1');
  const fetched=run(`fetch ${item.id}`);
  assert.equal(fetched.materials.length,2);
  assert.equal(fetched.work.questions.length,2);
  mark('submitted');
  const receipt=run(`verify ${item.id}`);
  assert.equal(receipt.scope,'work');
  assert.equal(receipt.confirmed,true);
});
