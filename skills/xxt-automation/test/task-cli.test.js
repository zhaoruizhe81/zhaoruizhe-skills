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
    const timeout=/^(start|resume|read|verify --pending)\b/.test(args)?120000:45000;
    const r=spawnSync(process.execPath,['--import','./fixtures/offline.js','bin/xxt.js',...args.split(' '),'--json'],
      {env:{...process.env,XXT_HOME:home},encoding:'utf8',timeout,input});
    // A worker handles SIGTERM gracefully, so a spawn timeout can also have status 0.
    assert.ifError(r.error);
    assert.equal(r.status,expected,r.stdout+r.stderr);
    assert.doesNotMatch(r.stdout,/_uid|SECRET|cookies|storageState/);
    const data=JSON.parse(r.stdout);
    assert.equal(data.code,expected);
    return data;
  }
  run('login');
  return {run,mark,home};
}

test('多标签 CLI 同名同任务号分开建档、按标签回查、受限入口不点击',t=>{
  const {run,mark,home}=setup(t);
  mark('multi-card');
  const {cards,points,complete}=run('points 1:2 101');
  assert.equal(complete,false);
  assert.deepEqual(cards.map(c=>c.status),['visited','visited','skipped']);
  assert.deepEqual(points.map(p=>p.done).sort(),[false,true]);
  assert.equal(new Set(points.map(p=>p.taskId)).size,2);
  assert.equal(new Set(points.map(p=>p.cardId)).size,2);
  const target=points.find(p=>!p.done);
  assert.equal(run(`verify ${target.taskId}`).point.id,target.id);
  assert.deepEqual(run('points 1:2 101 --cached').points.map(p=>p.id).sort(),points.map(p=>p.id).sort());
  assert.equal(fs.existsSync(path.join(home,'restricted-visited')),false);
});

test('多标签队列按页完成遍历，挂起受限入口并保留报告，禁止额外补漏',t=>{
  const {run,mark,home}=setup(t);
  mark('multi-card');
  run('start 1 --repair-rounds 3',8);
  const result=run('start 1 --media-only --repair-rounds 0',2);
  assert.deepEqual([result.phase,result.round,result.repairRounds],['finished',1,0]);
  const [chapter]=run('report').courses[0].chapters;
  assert.equal(chapter.cards.length,3);
  assert.equal(chapter.cards[2].reason,'restricted_card');
  const report=run('report --summary --blockers');
  assert.equal(result.waitingForHuman,false);
  assert.equal(result.deferredCount,1);
  assert.deepEqual(report.deferred,result.deferred);
  assert.ok(report.deferred[0].reasons.includes('restricted_card'));
  assert.equal(new Set(report.deferred[0].reasons).size,report.deferred[0].reasons.length);
  assert.equal(report.byReason.restricted_card,1);
  assert.equal(report.blockers.filter(b=>b.reason==='restricted_card').length,1);
  assert.equal(report.coverage.chapters.completed,0);
  assert.equal(report.coverage.required.total,2);
  assert.equal(report.coverage.required.completed,1);
  assert.equal(fs.existsSync(path.join(home,'restricted-visited')),false);
  assert.equal(fs.existsSync(path.join(home,'turns')),false);
});

test('阅读器 CLI 分离阅读进度、任务回查和整章完成，不重读已完成的文档',t=>{
  const {run,mark,home}=setup(t);
  mark('chapter-read');
  const check='points 1:2 101';
  const {points,readers}=run(check);
  assert.deepEqual(points.map(p=>[p.type,p.done]),[['audio',true],['ppt',false],['quiz',false]]);
  const id=points[1].taskId;
  assert.ok(id);
  assert.equal(readers.length,1);
  assert.equal(readers[0].reader.total,2);
  assert.equal(run('tasks --pending --type audio').count,0);
  mark('no-update');
  mark('block-reopen-once');
  const retry=run(`read ${id}`,2);
  assert.equal(fs.existsSync(path.join(home,'block-reopen-once')),false);
  assert.equal(fs.readFileSync(path.join(home,'turns'),'utf8'),'1');
  assert.equal(retry.atEnd,true);
  assert.equal(retry.confirmed,false);
  assert.deepEqual([retry.before,retry.after,retry.verified],[false,false,false]);
  const task=run(`task ${id}`).task;
  assert.equal(task.state,'unconfirmed');
  assert.equal(task.reading.page,2);
  mark('block-reopen-once');
  mark('complete');
  const batch=run('verify --pending --interval 2');
  assert.equal(fs.existsSync(path.join(home,'block-reopen-once')),false);
  assert.equal(batch.results[0].confirmed,false);
  assert.equal(batch.results[0].points.find(p=>p.taskId===id).done,false);
  assert.equal(run(`verify ${id}`).confirmed,false);
  assert.equal(fs.readFileSync(path.join(home,'turns'),'utf8'),'1');
  fs.unlinkSync(path.join(home,'complete'));
  fs.unlinkSync(path.join(home,'no-update'));
  mark('drop-readback-once');
  const result=run(`read ${id}`);
  assert.equal(result.chapterDone,false);
  assert.equal(result.confirmed,true);
  assert.equal(result.scope,'point');
  assert.equal(result.verified,true);
  assert.equal(run(`task ${id}`).task.reading.verifiedEvidence,result.verifiedEvidence);
  assert.equal(run(`verify ${id}`).confirmed,true);
  assert.equal(run(`${check} --cached`).points[1].done,true);
  assert.equal(run(`read ${id}`).attempted,false);
  assert.equal(run('tasks --pending --type quiz').count,1);
  assert.equal(fs.readFileSync(path.join(home,'turns'),'utf8'),'11');
  assert.equal(fs.existsSync(path.join(home,'attempts')),false);
  assert.equal(fs.globSync('**/materials',{cwd:home}).length,0);
});

test('阅读后目录持续断网保留末页，退出码 6，不重复翻页或声称整章完成',t=>{
  const {run,mark,home}=setup(t);
  mark('chapter-read');
  mark('drop-readback');
  const [doc]=run('points 1:2 101').readers;
  const result=run(`read ${doc.taskId}`,6);
  assert.equal(result.atEnd,true);
  assert.equal(result.chapterDone,null);
  assert.equal(result.verified,null);
  assert.equal(result.confirmed,false);
  assert.equal(result.page,2);
  assert.equal(fs.readFileSync(path.join(home,'turns'),'utf8'),'1');
});

test('普通队列在线阅读后重开混合章节核实任务点，保留待答测验',t=>{
  const {run,mark,home}=setup(t);
  mark('chapter-read');
  const result=run('start 1',2);
  assert.equal(result.state,'incomplete');
  assert.equal(result.courses[0].completed,0);
  assert.equal(result.courses[0].quizzes.length,1);
  assert.equal(result.waitingForHuman,false);
  assert.deepEqual(result.deferred.map(i=>i.reasons),[['quiz']]);
  assert.equal(fs.readFileSync(path.join(home,'turns'),'utf8'),'1');
  const {points}=run('points 1:2 101 --cached');
  assert.equal(run(`task ${points[1].taskId}`).task.reading.verified,true);
  assert.deepEqual(points.map(p=>p.done),[true,true,false]);
  assert.equal(run('tasks --pending --type ppt').count,0);
  assert.equal(run('tasks --pending --type audio').count,0);
  assert.equal(run('tasks --pending --type quiz').count,1);
  assert.equal(fs.existsSync(path.join(home,'attempts')),false);
});

test('仅播放模式记录课件和测验，不翻页也不下载，切换普通模式再读',t=>{
  const {run,mark,home}=setup(t);
  mark('chapter-read');
  assert.equal(run('start 1 --media-only',2).mediaOnly,true);
  assert.equal(fs.existsSync(path.join(home,'turns')),false);
  assert.equal(fs.globSync('**/materials',{cwd:home}).length,0);
  const [doc]=run('materials --pending').materials;
  assert.equal(doc.pointDone,false);
  assert.equal(run('tasks --pending --type quiz').count,1);
  assert.equal(run('resume --no-media-only',2).mediaOnly,false);
  assert.equal(fs.readFileSync(path.join(home,'turns'),'utf8'),'1');
  assert.equal(run(`task ${doc.id}`).task.pointDone,true);
  assert.equal(run('tasks --pending --type quiz').count,1);
});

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
