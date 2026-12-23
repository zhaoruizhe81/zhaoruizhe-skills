import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {storage} from '../src/store.js';
import {learning} from '../src/learning.js';
import {inCard,scopedKey} from '../src/card-context.js';
import {diagnose,retryPlan} from '../src/diagnose.js';
import {run} from '../src/runner.js';

const queue=['听力','写作'].map((name,i)=>({name,cid:String(i+1),clz:'2'}));
const cid='1:2',chapter={id:'1',name:'综合',points:1,done:false};
const cards=['甲','乙'].map((label,i)=>({id:`card-${i}`,index:i+1,label}));
function setup(t) {
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-cards-'));
  const db=storage(home),index=learning(db,'a'.repeat(64));
  t.after(()=>{index.close();fs.rmSync(home,{recursive:true,force:true});});
  db.write('config',{settleMs:0});
  index.catalog(queue[0],[chapter]);
  return {db,index};
}

test('同章相同元素编号按标签隔离，章节、明确必修与可执行项各自计数',t=>{
  const {index}=setup(t);
  for (const [i,card] of cards.entries()) inCard(card,()=>{
    const p={id:scopedKey('identical'),type:'pdf',assigned:true,done:!i};
    const quiz={id:scopedKey('exam-1'),type:'quiz',assigned:true,done:false};
    index.observe(cid,'1',[p,quiz]);
    const ids=index.discover(cid,'1',[{type:p.type,key:p.id,point:p},{type:'quiz',point:quiz}]);
    const quizIds=index.quizzes(cid,'1',[{quizId:scopedKey('quiz'),fingerprint:'abc',complete:true}]);
    assert.equal(quizIds[0],ids[1]);
    index.reconcile(cid,'1',ids);
  });
  assert.equal(index.tasks().length,4);
  assert.equal(index.points(cid,'1').length,4);
  assert.deepEqual(index.tasks({type:'quiz'}).map(r=>r.cardLabel),['甲','乙']);
  const {coverage}=diagnose({queue},index);
  assert.deepEqual([coverage.chapters.rate,coverage.required.rate,coverage.executable.rate],[0,0.25,0.5]);
  assert.equal(coverage.chapters.unknownCourses,1);
});

test('只有完整且数量相符的任务清单能归档旧素材断点，旧 JSON 不会把它加回重试',t=>{
  const {index}=setup(t);
  const old={type:'video',courseKey:cid,chapterId:'1',duration:70,currentTime:14,mediaId:'movie'};
  const task={run:'old',queue,checkpoints:[old],results:{[cid]:{items:{1:{name:'综合',state:'pending',points:1}}}}};
  index.point(cid,'1',old,'old');
  const p={id:'document',type:'pdf',assigned:true,done:false};
  inCard(cards[1],()=>{index.observe(cid,'1',[p]);index.discover(cid,'1',[{type:'pdf',point:p}]);});
  const tour={cards,skipped:[],complete:true};
  assert.deepEqual(index.inventory(cid,'1',{...tour,complete:false},['video']),[]);
  assert.equal(retryPlan(task,diagnose(task,index),{media:true}).count,0);
  index.catalog(queue[0],[{...chapter,points:2}]);
  assert.deepEqual(index.inventory(cid,'1',tour,['video']),[]);
  assert.equal(index.checkpoints('old').length,1);
  index.catalog(queue[0],[chapter]);
  assert.deepEqual(index.inventory(cid,'1',tour,['video']),['video']);
  assert.equal(index.retired(old),true);
  assert.equal(index.checkpoints('old').length,0);
  assert.equal(diagnose(task,index).tasks.some(r=>r.type==='video'),false);
});

test('多课先扫，未知挂起后继续，补漏只选未结束必修片段，最多两轮',async t=>{
  const {db,index}=setup(t),log=[],attempts=[];
  const rows=[chapter,{...chapter,id:'2',points:2},{...chapter,id:'3',points:0}];
  const points=[1,2].map(i=>({id:`p${i}`,type:'audio',assigned:true,done:false}));
  const task=await run(db,queue,{index,repairRounds:2,withPage:(_,s,f)=>f({}),
    chapters:async(_,c)=>{log.push(`list${c.cid}`);return c===queue[0]?rows:[{...chapter,done:true}];},
    openChapter:async(page,c,row)=>{log.push(`open${row.id}`);page.chapter=row.id;return page;},
    traverse:async(page,s,courseId,id,visit)=>inCard(cards[0],async()=>{
      const found=id==='1'?[]:points;
      index.observe(courseId,id,found);
      await visit(cards[0],found);
      return {cards:[cards[0]],skipped:[],complete:true};
    }),
    study:async(page,opts)=>{
      if (page.chapter==='1') return {manual:'未知',reason:'unknown'};
      attempts.push(opts.repairPointIds);
      const items=points.map((point,i)=>({point,type:'audio',index:i+1,mediaId:`audio${i}`,duration:60}));
      opts.onMedia(items,points);
      if (!opts.repair) opts.checkpoint({...items[0],currentTime:60,ended:true});
      return {};
    }});
  assert.deepEqual(log.slice(0,2),['list1','list2']);
  assert.deepEqual(log.filter(s=>s.startsWith('open')),['open1','open2','open2','open2']);
  assert.deepEqual(attempts,[undefined,['p2'],['p2']]);
  assert.equal(task.results[cid].items['1'].state,'manual');
  assert.deepEqual([task.state,task.round,task.phase],['incomplete',3,'finished']);
  assert.deepEqual(task.targets,{[cid]:['2']});
});

test('补漏中断后只恢复原名单和原轮次，已结束的其他课程不再打开',async t=>{
  const {db,index}=setup(t);
  const point={id:'listen',type:'audio',assigned:true,done:false};
  const items=[{point,type:'audio',index:1,mediaId:'part',duration:21}];
  inCard(cards[0],()=>{index.observe(cid,'1',[point]);index.media(cid,'1',items);});
  db.write('tasks',{run:'prior',queue,targets:{[cid]:['1']},state:'stopped',round:2,repairRounds:1,
    results:{'2:2':{state:'done',total:1,done:1},[cid]:{state:'pending',items:{'2':{state:'manual'}}}}});
  const played=[];
  const task=await run(db,queue,{resume:true,index,withPage:(_,s,f)=>f({}),
    chapters:async(_,c)=>{assert.equal(c.cid,'1');return [chapter,{...chapter,id:'2'}];},
    openChapter:async(page,c,row)=>{assert.equal(row.id,'1');return page;},
    traverse:async(page,s,courseId,id,visit)=>inCard(cards[0],async()=>{
      await visit(cards[0],[point]);return {skipped:[]};
    }),study:async(_,options)=>{played.push([options.repair,options.repairPointIds]);return {};}});
  assert.deepEqual(played,[[true,['listen']]]);
  assert.equal(task.round,2);
  assert.equal(task.results[cid].items['2'].state,'manual');
});

test('单独扫描的受限和空白标签保留诊断，队列记录不重复，完整回查后撤下',t=>{
  const {index}=setup(t);
  const skipped=[{...cards[0],reason:'restricted'},{...cards[1],reason:'empty'}];
  index.inventory(cid,'1',{cards:[],skipped,complete:false},[]);
  assert.deepEqual(index.cards(cid,'1').map(c=>[c.status,c.reason]),[['skipped','restricted'],['skipped','empty']]);
  const report=diagnose(null,index);
  assert.equal(report.byReason.restricted_card,1);
  assert.equal(report.byReason.card_empty,1);
  const task={queue,results:{[cid]:{items:{1:{state:'manual',cards:[{...cards[0],state:'suspended',reason:'restricted_card'}]}}}}};
  assert.equal(diagnose(task,index).byReason.restricted_card,1);
  inCard(cards[0],()=>index.observe(cid,'1',[{id:'listen',type:'audio',assigned:true,done:false}]));
  index.inventory(cid,'1',{cards:[cards[0]],skipped:[],complete:true},[]);
  assert.equal(index.skippedCards().length,0);
});

test('标签被隐藏或移除时保留原听力断点，排除补播和可执行统计，原卡恢复后重新匹配',t=>{
  const {index}=setup(t);
  const point={id:'listen',type:'audio',assigned:true,done:false};
  const item={point,type:'audio',index:1,mediaId:'part',duration:21};
  inCard(cards[0],()=>{
    index.observe(cid,'1',[point]);
    index.media(cid,'1',[item]);
    index.point(cid,'1',{...item,currentTime:12},'old');
  });
  const task={queue,run:'old'};
  for (const complete of [false,true]) {
    index.inventory(cid,'1',{cards:[],skipped:complete?[]:[{...cards[0],reason:'empty'}],complete},[]);
    const report=diagnose(task,index);
    assert.equal(report.byReason.unbound_checkpoint,1);
    assert.equal(report.coverage.executable.total,0);
    assert.deepEqual(index.tasks({queue:'playback',onlyNext:true}),[]);
    assert.equal(retryPlan(task,report,{media:true}).count,0);
    assert.equal(index.checkpoints('old')[0].currentTime,12);
  }
  inCard(cards[0],()=>index.observe(cid,'1',[point]));
  assert.equal(retryPlan(task,diagnose(task,index),{media:true}).count,1);
  assert.equal(index.tasks({queue:'playback',onlyNext:true})[0].currentTime,12);
});

test('已知课件所在标签暂不可见时保留历史观察，恢复后才计入可执行清单',t=>{
  const {index}=setup(t);
  const point={id:'slides',type:'ppt',assigned:true,done:false};
  const observe=()=>inCard(cards[0],()=>{
    index.observe(cid,'1',[point]);
    index.discover(cid,'1',[{type:'ppt',key:point.id,point}]);
  });
  observe();
  assert.equal(diagnose(null,index).coverage.executable.total,1);
  index.inventory(cid,'1',{cards:[],skipped:[{...cards[0],reason:'unstable'}],complete:false},[]);
  const {coverage}=diagnose(null,index);
  assert.equal(coverage.required.total,1);
  assert.equal(coverage.executable.total,0);
  assert.equal(index.tasks({queue:'agent',onlyNext:true}).length,0);
  observe();
  assert.equal(diagnose(null,index).coverage.executable.total,1);
});

test('同章测验不覆盖听力错误，混合任务归属未知时保留失败原因并先复核',t=>{
  const {index}=setup(t);
  const points=['a','b'].map(id=>({id,type:'audio',done:null,evidence:'unknown'}));
  index.observe(cid,'1',points);
  index.media(cid,'1',points.map((point,i)=>({point,index:i+1,mediaId:point.id,type:'audio',duration:30})));
  index.point(cid,'1',{type:'audio',mediaId:'a',currentTime:0.7,duration:30});
  index.failure(cid,'1',6,3,false);
  const task={queue,updatedAt:'2099',results:{[cid]:{total:1,done:0,items:{1:{...chapter,state:'quiz',reason:'quiz'}}}}};
  const report=diagnose(task,index);
  assert.equal(report.byReason.quiz,1);
  const failed=report.tasks.find(r=>r.state==='failed');
  assert.deepEqual([failed.reason,failed.action,failed.retryable],['media_error','verify',false]);
  assert.equal(retryPlan(task,report,{failed:true}).count,0);
  index.observe(cid,'1',points.map(p=>({...p,done:false,assigned:true})));
  assert.equal(retryPlan(task,diagnose(task,index),{failed:true}).count,1);
  index.point(cid,'1',{type:'audio',mediaId:'older',currentTime:0.7,duration:49});
  index.failure(cid,'1',6,3,false);
  const old=diagnose(task,index).tasks.find(t=>t.duration===49);
  assert.deepEqual([old.reason,old.action,old.retryable],['media_error','verify',false]);
});
