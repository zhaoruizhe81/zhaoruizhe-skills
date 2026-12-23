import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';
import { storage } from '../src/store.js';
import { run, select, control } from '../src/runner.js';
import { learning } from '../src/learning.js';
import { snapshot } from '../src/jobs.js';

const courses = ['英语','英语二','数学'].map((name,i)=>({name,cid:String(i),clz:'1'}));
const api = {
  withPage: (_,signal,fn)=>fn({}),
  chapters: async ()=>[{id:'1',name:'第一章',done:false}],
  openChapter: async page=>page,
  study: async ()=>({})
};
const point={type:'audio',mediaId:'a'.repeat(64),duration:60,currentTime:12.5,ended:false};

test('离开混合章节时保留未播完断点，下一章期间不再显示上一章播放中',async t=>{
  const db=setup(t);
  db.write('config',{settleMs:0});
  const index=learning(db,'b'.repeat(64));
  t.after(()=>index.close());
  let during;
  const task=await run(db,[courses[0]],{...api,index,mediaOnly:true,
    chapters:async()=>['1','2'].map(id=>({id,name:id,done:false})),
    openChapter:async(page,c,row)=>Object.assign(page,{id:row.id}),
    study:async(row,{onMedia,checkpoint})=>{
      if (row.id==='1') {
        onMedia([{...point,index:1}]);
        checkpoint(point);
        return {manual:'阅读课件'};
      }
      during=index.tasks({queue:'playback'}).map(r=>[r.state,r.currentTime]);
      return {};
    }});
  assert.deepEqual(during,[['paused',12.5]]);
  assert.equal(task.checkpoint.chapterId,'1');
  assert.equal(task.state,'incomplete');
});

test('混合章节播完音频仍保留讲义和测验，限时考试不打开，复核目录后才完成',async t=>{
  const db=setup(t);
  db.write('config',{settleMs:0});
  const index=learning(db,'b'.repeat(64));
  t.after(()=>index.close());
  const rows=[{id:'1',name:'课程',points:3,done:false},{id:'2',name:'限时考试',points:1,done:false}];
  const opened=[];
  const task=await run(db,[courses[0]],{...api,index,mediaOnly:true,chapters:async()=>rows,
    openChapter:async(page,c,row)=>{opened.push(row.id);return page;},
    content:async()=>[{type:'pdf',title:'讲义'},{type:'quiz',title:'练习'}],
    study:async(page,{onMedia,checkpoint})=>{
      onMedia([{...point,index:1}]);
      checkpoint({...point,currentTime:60,ended:true});
      return {};
    }});
  assert.deepEqual(opened,['1']);
  assert.equal(task.state,'incomplete');
  assert.equal(task.results['0:1'].items['1'].state,'quiz');
  assert.deepEqual(Object.fromEntries(index.tasks().map(r=>[r.type,r.state])),
    {audio:'unconfirmed',pdf:'pending',quiz:'pending',exam:'manual'});
  index.catalog(courses[0],[{...rows[0],done:true},rows[1]]);
  assert.deepEqual(index.tasks({pending:true}).map(r=>r.type),['exam']);
});

test('仅显式恢复读取旧任务，精确匹配班级、课程和章节，平台确认后清除',async t=>{
  const db=setup(t);
  const first=await run(db,[courses[0]],{...api,study:async(_,{checkpoint})=>{
    checkpoint(point);
    process.emit('SIGINT');
    return {};
  }});
  const saved={...point,courseKey:'0:1',chapterId:'1'};
  assert.deepEqual(db.read('tasks').checkpoint,saved);
  const seen=[];
  const resumed=await run(db,[courses[1],{...courses[0],clz:'2'},courses[0]],{...api,resume:true,
    chapters:async()=>['2','1'].map(id=>({id,name:'同名章节',done:false})),
    study:async(_,{checkpoints,checkpoint})=>{seen.push(checkpoints);if(checkpoints.length)checkpoint({...point,currentTime:0.5});return {};}
  });
  assert.notEqual(resumed.run,first.run);
  assert.equal(resumed.checkpoint.currentTime,point.currentTime);
  assert.deepEqual(seen,[[],[],[],[],[],[saved]]);
  const done=await run(db,[courses[0]],{...api,resume:true,chapters:async()=>[{id:'1',done:true}]});
  assert.equal(done.checkpoint,null);
  db.write('tasks',first);
  const fresh=await run(db,[courses[0]],{...api,study:async(_,{checkpoints})=>{assert.deepEqual(checkpoints,[]);return {};}});
  assert.deepEqual(fresh.checkpoints,[]);
  assert.equal(fresh.errorCode,null);
});

test('播放器被替换后重新核对原章，携带未结束片段的断点，确认后再进入下一章',async t=>{
  const db=setup(t);
  db.write('config',{retries:1,settleMs:0});
  const index=learning(db,'f'.repeat(64));
  t.after(()=>index.close());
  const seen=[];
  let done=false;
  const result=await run(db,[courses[0]],{...api,index,mediaOnly:true,
    chapters:async()=>[{id:'1',name:'混合',done},{id:'2',name:'下一章',done:false}],
    openChapter:async(page,c,row)=>Object.assign(page,{id:row.id}),
    study:async(row,{onMedia,checkpoint,checkpoints})=>{
      seen.push([row.id,checkpoints.map(p=>p.currentTime)]);
      if (row.id==='2') return {manual:'附件'};
      onMedia([{...point,index:1}]);
      if (!checkpoints.length) {
        checkpoint(point);
        throw Object.assign(new Error('播放器被替换'),{retryable:true});
      }
      checkpoint({...point,currentTime:point.duration,ended:true});
      done=true;
      return {};
    }});
  assert.deepEqual(seen,[['1',[]],['1',[12.5]],['2',[]]]);
  assert.equal(result.checkpoint,null);
  assert.equal(result.results['0:1'].done,1);
  assert.equal(index.tasks({queue:'playback'})[0].state,'done');
});

test('断网和浏览器崩溃后按 1、2 秒退避重建页面并恢复，耗尽后退出',async t=>{
  const db=setup(t), times=[],seen=[];
  db.write('config',{retries:2,settleMs:0});
  const result=await run(db,[courses[0]],{...api,
    withPage:(_,signal,fn)=>{ times.push(Date.now());return fn({}); },
    study:async(_,{checkpoint,checkpoints})=>{
      seen.push(checkpoints.map(p=>p.currentTime));
      if (times.length===1) {checkpoint(point);throw new Error('net::ERR_INTERNET_DISCONNECTED');}
      throw new Error('Page crashed');
    }
  });
  assert.deepEqual(seen,[[],[12.5],[12.5]]);
  assert.ok(times[1]-times[0]>=950 && times[2]-times[1]>=1950);
  assert.equal(result.errorCode,6);
  assert.equal(result.checkpoint.currentTime,12.5);
});

test('章节回查时掉线，本轮重连不重播，显式恢复重新尝试未确认章节',async t=>{
  const db=setup(t);
  let scans=0,plays=0;
  const options={...api,chapters:async()=>{
    if (++scans===2) throw Object.assign(new Error('掉线'),{code:'ECONNRESET'});
    return [{id:'1',name:'第一章',done:false}];
  },study:async()=>{plays++;return {};}};
  const task=await run(db,[courses[0]],options);
  assert.equal(task.state,'incomplete');
  assert.equal(scans,3);
  assert.equal(plays,1);
  await run(db,task.queue,{...options,resume:true});
  assert.equal(plays,2);
});

test('验证窗口关闭时保留人工错误，不自动重新打开',async t=>{
  const db=setup(t);
  let calls=0;
  await assert.rejects(run(db,[courses[0]],{...api,openChapter:async()=>({isClosed:()=>true}),
    study:async()=>{calls++;return {manual:'验证',verification:true};}
  }),{code:'MANUAL'});
  assert.equal(calls,1);
  assert.equal(db.read('tasks').errorCode,4);
});

test('暂停和人工等待时五秒心跳持续写入，退出后停止',async t=>{
  await Promise.all(['paused','manual'].map(async state=>{
    const db=setup(t);
    const running=run(db,[courses[0]],{...api,openChapter:async()=>({isClosed:()=>false}),
      study:async(_,{signal})=>{
        if (state==='manual') return {manual:'验证',verification:true};
        await sleep(15000,null,{signal});
        return {};
      }
    });
    try {
      const initial=db.read('tasks').heartbeatAt;
      assert.equal(new Date(initial).toISOString(),initial);
      if (state==='paused') await control(db,'pause');
      await sleep(5200);
      const task=db.read('tasks');
      assert.equal(task.state,state);
      assert.ok(Date.parse(task.heartbeatAt)-Date.parse(initial)>=4900);
    } finally {await control(db,'stop');await running;}
    const stopped=db.read('tasks');
    await sleep(5000);
    assert.deepEqual(db.read('tasks'),stopped);
  }));
});
function setup(t) {
  const home = fs.mkdtempSync(path.join(os.tmpdir(),'xxt-'));
  t.after(()=>fs.rmSync(home,{recursive:true,force:true}));
  const db = storage(home);
  db.write('config',{settleMs:0,retries:1});
  return db;
}
test('连续测验采集后继续播放，目录未确认时保持未完成',async t=>{
  const db=setup(t), seen=[],collected=[];
  const task=await run(db,[courses[0]],{...api,
    chapters:async()=>['1','2','3'].map(id=>({id,name:id,done:false})),
    openChapter:async(page,c,r)=>Object.assign(page,r),
    collectQuiz:async r=>{collected.push(r.id);if(r.id==='2')throw new Error('无选项');},
    study:async r=>{seen.push(r.id);return r.id==='3'?{}:{quiz:true,manual:'测验'};}});
  assert.deepEqual(seen,['1','2','3']);
  assert.deepEqual(collected,['1','2']);
  assert.equal(task.state,'incomplete');
  assert.equal(task.results['0:1'].items['2'].state,'quiz');
});
test('wait 下仅跳过当前测验',async t=>{
  const db=setup(t);
  const result=run(db,[courses[0]],{...api,quizMode:'wait',openChapter:async page=>Object.assign(page,{isClosed:()=>false}),
    study:async()=>({quiz:true,manual:'测验'})});
  await sleep(50);
  await control(db,'skip');
  assert.equal((await result).results['0:1'].items['1'].state,'quiz');
});
test('默认模式单页文档、讨论、外链、未知和普通人工异常继续后续章，目录已完成的从汇总撤下', {timeout:5000}, async t=>{
  const db=setup(t), seen=[];
  db.write('config',{settleMs:0});
  const reasons=['document','discussion','external','unknown','manual','document','next'];
  const rows=reasons.map((name,i)=>({id:String(i),name,done:false}));
  const task=await run(db,[courses[0]],{...api,chapters:async()=>rows,
    openChapter:async(page,c,r)=>Object.assign(page,{r}),
    study:async({r})=>{
      seen.push(r.id);
      assert.equal(db.read('tasks').state,'running');
      if (r.name==='manual') throw Object.assign(new Error('需要人工查看附件'),{code:'MANUAL'});
      if (+r.id>=5) r.done=true;
      return r.name==='next'?{}:{manual:'待处理',reason:r.name};
    }});
  assert.deepEqual(seen,rows.map(r=>r.id));
  const report=snapshot(task,true);
  assert.equal(report.state,'incomplete');
  assert.equal(report.waitingForHuman,false);
  assert.equal(report.deferredCount,5);
  assert.deepEqual(report.deferred.map(i=>i.reason),reasons.slice(0,5));
  assert.equal(report.courses[0].completed,2);
  assert.equal(report.courses[0].manual.length,5);
});

test('终态按班级、章节汇总，多标签原因去重，历史挂起不阻塞运行',()=>{
  const task={state:'running',phase:'study',queue:[{cid:'1',clz:'2'},{cid:'1',clz:'3'}],results:{
    '1:2':{items:{a:{name:'混合',state:'quiz',reason:'quiz',cards:[
      {state:'manual',reason:'document'},{state:'manual',reason:'document'},
      {state:'suspended',reason:'restricted_card'},{state:'quiz',reason:'quiz'}]},
      b:{name:'已核实',state:'done',reason:'document'}}},
    '1:3':{items:{a:{name:'另一班',state:'failed',reason:'read_error'}}}
  }};
  assert.equal(snapshot(task).waitingForHuman,false);
  assert.equal(snapshot(task).deferredCount,2);
  assert.equal(snapshot(task).deferred,undefined);
  const final=snapshot({...task,state:'incomplete',phase:'finished'});
  assert.deepEqual(final.deferred,snapshot(task,true).deferred);
  assert.deepEqual(final.deferred.map(i=>[i.courseId,i.chapterId,i.reasons]),[
    ['1:2','a',['quiz','document','restricted_card']],['1:3','a',['read_error']]
  ]);
});

test('仅播放模式保留文档，验证仍等待且禁止 skip',async t=>{
  const db=setup(t);
  const task=await run(db,[courses[0]],{...api,mediaOnly:true,study:async()=>({manual:'文档'})});
  assert.equal(task.results['0:1'].items['1'].state,'manual');
  const result=run(db,task.queue,{...api,resume:true,openChapter:async page=>Object.assign(page,{isClosed:()=>false}),
    study:async()=>({manual:'验证码',verification:true})});
  await sleep(50);
  assert.equal(db.read('tasks').state,'manual');
  await assert.rejects(control(db,'skip'),{code:'ARGS'});
  await control(db,'stop');
  assert.equal((await result).mediaOnly,true);
});
test('选择、去重与歧义处理',()=>{
  assert.deepEqual(select(courses,'数学,1,3'),[courses[2],courses[0]]);
  for (const input of ['英语','0',null,'1,',true]) assert.throws(()=>select(courses,input),{code:'ARGS'});
  assert.throws(()=>select(courses,'1',true),{code:'ARGS'});
  assert.deepEqual(select(courses,null,true),courses);
});
test('关闭后重建、已完成跳过、播放结束不代表平台完成',async t=>{
  const db = setup(t);
  let attempts=0, plays=0;
  const task = await run(db,courses,{...api,
    chapters: async (_,c)=>{
      if (!attempts++) throw new Error('浏览器已关闭');
      return [{id:'1',name:'章节',done:c.cid!=='2'}];
    },study:async()=>{ plays++; return {}; }
  });
  assert.equal(plays,1);
  assert.equal(task.state,'incomplete');
  assert.equal(task.results['2:1'].state,'pending');
});
test('暂停、继续、停止后恢复队列并重新同步',async t=>{
  const db = setup(t);
  let plays=0,opens=0;
  const running=run(db,courses,{...api,openChapter:async page=>{opens++;return page;},study:async (_, {signal})=>{plays++;await sleep(5000,null,{signal});return {};}});
  await Promise.all([control(db,'pause'),control(db,'pause')]);
  assert.equal(db.read('tasks').state,'paused');
  const paused = db.read('tasks');
  await control(db,'pause');
  assert.deepEqual(db.read('tasks'),paused);
  await Promise.all([control(db,'resume'),control(db,'resume')]);
  await sleep(300);
  await Promise.all([control(db,'stop'),control(db,'stop')]);
  assert.equal((await running).state,'stopped');
  await control(db,'stop');
  assert.equal(plays,2);
  assert.equal(opens,1);
  const task=await run(db,db.read('tasks').queue,{...api,chapters:async()=>[{id:'1',name:'章节',done:true}]});
  assert.equal(task.state,'done');
});
test('旧接口没有逐卡检查能力时跳过普通零标记章，保持未完成',async t=>{
  const db=setup(t);
  const opened=[];
  const task=await run(db,[courses[0]],{...api,
    chapters:async()=>[{id:'1',name:'说明',points:0,done:false},{id:'2',name:'视频',points:1,done:false}],
    openChapter:async(p,c,r)=>{opened.push(r.id);return p;}
  });
  assert.deepEqual(opened,['2']);
  assert.equal(task.results['0:1'].items['1'].state,'pending');
  assert.equal(task.state,'incomplete');
});
test('普通首轮逐卡检查未绿零标记章，按内容采题，跳过已完成和限时考试',async t=>{
  const db=setup(t);
  const index=learning(db,'c'.repeat(64));
  t.after(()=>index.close());
  const rows=[
    {id:'1',name:'8.8 生成式人工智能-章节测验',points:0,done:false},
    {id:'2',name:'7.12 综合训练',points:0,done:false},
    {id:'3',name:'章节测验',points:0,done:false},
    {id:'4',name:'章节测验（限时考试）',points:0,done:false},
    {id:'5',name:'已完成章节测验',points:0,done:true},
    {id:'6',name:'普通视频',points:1,done:false}
  ];
  const opened=[],collected=[],studied=[],read=[],traversed=[];
  const task=await run(db,[courses[0]],{...api,index,
    chapters:async()=>rows,
    openChapter:async(page,c,row)=>{opened.push(row.id);return page;},
    content:async(page,cid,chapterId)=>{
      if (chapterId==='1' || chapterId==='2') {
        const title=rows.find(r=>r.id===chapterId).name;
        const items=[{type:'quiz',title,point:{id:`q${chapterId}`,type:'quiz',done:false}}];
        return Object.assign(items,{view:{items,points:[]}});
      }
      return [];
    },
    readChapter:async()=>{read.push('x');return [];},
    traverse:async(page,signal,cid,chapterId,visit)=>{
      traversed.push(chapterId);
      await visit({id:`card-${chapterId}`},[]);
      return {cards:[{id:`card-${chapterId}`}],skipped:[]};
    },
    study:async()=>{studied.push('x');return {};},
    collectQuiz:async(page,course,chapter)=>{
      collected.push(chapter.id);
      if (chapter.id==='2') throw new Error('无选项');
      return [{quizId:'quiz',complete:true,pendingAnswer:true,expired:false,submitted:false}];
    }
  });
  assert.deepEqual(opened,['1','2','3','6']);
  assert.deepEqual(collected,['1','2']);
  assert.deepEqual(traversed,['1','2','3','6']);
  assert.deepEqual(studied,['x']);
  assert.deepEqual(read,[]);
  assert.equal(task.results['0:1'].items['1'].state,'quiz');
  assert.equal(task.results['0:1'].items['1'].collection,'ready');
  assert.equal(task.results['0:1'].items['2'].state,'quiz');
  assert.equal(task.results['0:1'].items['2'].collection,'failed');
  assert.equal(task.results['0:1'].items['3'].state,'pending');
  assert.equal(task.results['0:1'].items['4'].state,'pending');
  assert.equal(task.results['0:1'].items['5'].state,'done');
  assert.equal(task.state,'incomplete');
});

test('仅播放模式和补漏轮不查看零标记测验章',async t=>{
  const db=setup(t);
  const rows=[{id:'1',name:'章节测验',points:0,done:false},{id:'2',name:'普通视频',points:1,done:false}];
  const opened=[],collected=[];
  const media=await run(db,[courses[0]],{...api,mediaOnly:true,chapters:async()=>rows,
    openChapter:async(page,c,row)=>{opened.push(row.id);return page;},
    collectQuiz:async()=>{collected.push('media');return [];}});
  assert.deepEqual(opened,['2']);
  assert.deepEqual(collected,[]);
  assert.equal(media.results['0:1'].items['1'].state,'pending');
  assert.equal(media.state,'incomplete');

  const repairDb=setup(t);
  repairDb.write('tasks',{run:'prior',queue:[courses[0]],targets:{'0:1':['1']},state:'stopped',
    round:2,repairRounds:1,results:{'0:1':{state:'pending',items:{}}}});
  const opened2=[],collected2=[],studied2=[];
  const repaired=await run(repairDb,[courses[0]],{...api,resume:true,chapters:async()=>rows,
    openChapter:async(page,c,row)=>{opened2.push(row.id);return page;},
    study:async()=>{studied2.push('x');return {};},
    collectQuiz:async()=>{collected2.push('repair');return [];}});
  assert.deepEqual(opened2,[]);
  assert.deepEqual(collected2,[]);
  assert.deepEqual(studied2,[]);
  assert.equal(repaired.round,2);
  assert.equal(repaired.results['0:1'].items['1'].state,'pending');
});

test('零标记测验章在显式等待下仍停靠，可跳过当前测验后继续',async t=>{
  const db=setup(t);
  const rows=[{id:'1',name:'章节测验',points:0,done:false},{id:'2',name:'普通视频',points:1,done:false}];
  const studied=[],collected=[];
  const running=run(db,[courses[0]],{...api,quizMode:'wait',chapters:async()=>rows,
    openChapter:async(page,c,row)=>Object.assign(page,{isClosed:()=>false}),
    study:async()=>{studied.push('x');return {};},
    collectQuiz:async()=>{collected.push('x');return [{quizId:'quiz',complete:true,pendingAnswer:true,expired:false,submitted:false}];}});
  await sleep(50);
  const waiting=db.read('tasks');
  assert.equal(waiting.state,'manual');
  assert.equal(waiting.chapterType,'quiz');
  assert.deepEqual(collected,['x']);
  assert.deepEqual(studied,[]);
  await control(db,'skip');
  const task=await running;
  assert.deepEqual(collected,['x']);
  assert.deepEqual(studied,['x']);
  assert.equal(task.results['0:1'].items['1'].state,'quiz');
  assert.equal(task.results['0:1'].items['1'].collection,'ready');
  assert.equal(task.round,1);
});

test('零标记测验章页面含考试时不采题并保留人工处理',async t=>{
  const db=setup(t);
  const studied=[],collected=[];
  const task=await run(db,[courses[0]],{...api,
    chapters:async()=>[{id:'1',name:'章节测验',points:0,done:false},{id:'2',name:'单元测试',points:0,done:false}],
    openChapter:async(page,c,row)=>{page.id=row.id;return page;},
    content:async(page,cid,chapterId)=>{
      const items=chapterId==='1'?[{type:'exam',title:'考试'}]:[{type:'pdf',title:'讲义'}];
      return Object.assign(items,{view:{items,points:[]}});
    },
    study:async()=>{studied.push('x');return {};},
    collectQuiz:async()=>{collected.push('x');return [];}
  });
  assert.deepEqual(studied,[]);
  assert.deepEqual(collected,[]);
  assert.equal(task.results['0:1'].items['1'].state,'manual');
  assert.equal(task.results['0:1'].items['1'].reason,'exam');
  assert.equal(task.results['0:1'].items['2'].state,'pending');
});

test('零标记测验待答记录在目录变绿后仍留在deferred，复核不抹去',async t=>{
  const db=setup(t);
  const index=learning(db,'e'.repeat(64));
  t.after(()=>index.close());
  const row={id:'1',name:'8.8 生成式人工智能-章节测验',points:0,done:false};
  const rows=[row];
  let traversed=0;
  const task=await run(db,[courses[0]],{...api,index,
    chapters:async()=>rows,
    openChapter:async page=>page,
    collectQuiz:async()=>{
      row.done=true;
      return [
        {quizId:'quiz',complete:true,submitted:false,expired:false,pendingAnswer:true},
        {quizId:'quiz2',complete:true,submitted:true,expired:false,pendingAnswer:true}
      ];
    },
    content:async()=>[{type:'quiz',title:'练习'}],
    traverse:async(page,signal,cid,id,visit)=>{
      traversed++;
      await visit({id:'default'},[]);
      return {skipped:[],complete:true};
    }
  });
  const item=task.results['0:1'].items['1'];
  assert.equal(task.results['0:1'].done,1);
  assert.equal(task.results['0:1'].total,1);
  assert.equal(task.state,'done');
  assert.equal(item.state,'done');
  assert.equal(item.pendingAnswer,true);
  assert.equal(item.collection,'ready');
  assert.equal(traversed,1);
  const report=snapshot(task,true);
  assert.equal(report.deferredCount,1);
  assert.deepEqual(report.deferred.map(({courseId,chapterId,state,reason})=>({courseId,chapterId,state,reason})),
    [{courseId:'0:1',chapterId:'1',state:'quiz',reason:'quiz'}]);
});

test('零标记测验返回记录全部已交或截止不算待答，显式等待也不停靠',{timeout:5000},async t=>{
  const db=setup(t);
  const rows=[
    {id:'1',name:'章节测验',points:0,done:false},
    {id:'2',name:'单元测试',points:0,done:false}
  ];
  const collected=[],studied=[];
  const task=await run(db,[courses[0]],{...api,quizMode:'wait',
    chapters:async()=>rows,
    openChapter:async(page,c,row)=>Object.assign(page,{id:row.id,isClosed:()=>false}),
    collectQuiz:async(page,course,chapter)=>{
      collected.push(chapter.id);
      chapter.done=true;
      return chapter.id==='1'
        ? [{quizId:'quiz',complete:true,submitted:true,expired:false,pendingAnswer:true}]
        : [{quizId:'quiz',complete:true,submitted:false,expired:true,pendingAnswer:true}];
    },
    study:async()=>{studied.push('x');return {};}
  });
  assert.deepEqual(collected,['1','2']);
  assert.deepEqual(studied,[]);
  for (const id of ['1','2']) {
    assert.equal(task.results['0:1'].items[id].state,'done');
    assert.notEqual(task.results['0:1'].items[id].pendingAnswer,true);
  }
  assert.equal(task.state,'done');
  const report=snapshot(task,true);
  assert.equal(report.deferredCount,0);
  assert.deepEqual(report.deferred,[]);
});

test('登录失效中断，重试耗尽保留异常',async t=>{
  const db=setup(t);
  await assert.rejects(run(db,courses,{...api,study:async()=>{throw Object.assign(new Error('失效'),{code:'AUTH'});}}),{code:'AUTH'});
  assert.equal(db.read('tasks').errorCode,3);
  assert.equal(db.read('tasks').results['0:1'].errorCode,3);
  let count=0;
  const task=await run(db,[courses[0]],{...api,study:async()=>{count++; throw new Error('播放卡顿');}});
  assert.equal(count,2);
  assert.equal(task.results['0:1'].state,'error');
  assert.equal(task.results['0:1'].errorCode,6);
  assert.equal(task.errorCode,6);
});
test('验证后继续同一章节，Ctrl+C 保存队列',async t=>{
  const db=setup(t);
  let calls=0;
  const running=run(db,courses,{...api,openChapter:async()=>({isClosed:()=>false}),study:async()=>{
    if (++calls===1) return {manual:'安全验证',verification:true};
    process.emit('SIGINT');
    return {};
  }});
  await sleep(50);
  assert.equal(db.read('tasks').state,'manual');
  const manual = db.read('tasks');
  assert.equal(manual.chapterType,'verification');
  assert.equal(manual.media,null);
  await control(db,'pause');
  assert.deepEqual(db.read('tasks'),manual);
  await control(db,'resume');
  assert.equal((await running).state,'stopped');
  assert.equal(calls,2);
  assert.deepEqual(db.read('tasks').queue,courses);
});

test('同一轮并发恢复只确认当前人工提示',async t=>{
  const db=setup(t);
  let calls=0;
  const running=run(db,[courses[0]],{...api,openChapter:async()=>({isClosed:()=>false}),study:async()=>{
    calls++;
    return {manual:`验证 ${calls}`,verification:true};
  }});
  try {
    await sleep(50);
    assert.equal(db.read('tasks').state,'manual');
    await Promise.all([control(db,'resume'),control(db,'resume')]);
    await sleep(550);
    assert.equal(calls,2);
    assert.equal(db.read('tasks').state,'manual');
  } finally {
    await control(db,'stop');
    await running;
  }
});

test('首次持久化握手，进度静默刷新，暂停保留秒数，停止清空媒体',async t=>{
  const db=setup(t), logs=[];
  db.log=text=>logs.push(text);
  let ready=0;
  const running=run(db,[courses[0]],{...api,onReady(task){
    ready++;
    assert.deepEqual(db.read('tasks'),task);
    assert.equal(task.startedAt,new Date(task.startedAt).toISOString());
    assert.equal(task.media,null);
  },study:async(_,{progress,signal})=>{
    progress('video',{currentTime:1,duration:90,playing:true});
    progress('video',{currentTime:1.5,duration:90,playing:true});
    await sleep(5000,null,{signal});
    return {};
  }});
  t.after(()=>control(db,'stop'));
  await sleep(50);
  const current=db.read('tasks');
  assert.equal(ready,1);
  assert.equal(current.courseKey,'0:1');
  assert.equal(current.chapterId,'1');
  assert.equal(current.chapterType,'video');
  assert.deepEqual(current.media,{currentTime:1.5,duration:90,playing:true});
  assert.equal(logs.length,1);
  await control(db,'resume');
  assert.deepEqual(db.read('tasks'),current);
  await control(db,'pause');
  const paused=db.read('tasks');
  assert.deepEqual(paused.media,{...current.media,playing:false});
  assert.ok(Date.parse(paused.updatedAt)>Date.parse(current.updatedAt));
  await control(db,'stop');
  assert.equal((await running).media,null);
});
