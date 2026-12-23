import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {storage} from '../src/store.js';
import {learning} from '../src/learning.js';
import {inCard} from '../src/card-context.js';
import {run,deferredChapters} from '../src/runner.js';

const course={cid:'1',clz:'2',name:'测试课'},cid='1:2';
const point=(id,type,extra={})=>({id,type,assigned:true,done:false,...extra});
const player=p=>({type:p.type,point:p,index:1,duration:30,mediaId:`m-${p.id}`});
const card=(id,points=[],items=[])=>({id,points,items});

function setup(t,chapters) {
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-zero-'));
  const db=storage(home),index=learning(db,'a'.repeat(64));
  t.after(()=>{index.close();fs.rmSync(home,{recursive:true,force:true});});
  db.write('config',{settleMs:0,retries:0});
  const rows=Object.keys(chapters).map(id=>({id,name:`内容 ${id}`,points:0,done:false}));
  index.catalog(course,rows);
  const log=[];
  const api={index,withPage:(_,signal,fn)=>fn({isClosed:()=>false}),chapters:async()=>rows,
    openChapter:async(page,course,row)=>{log.push(`open ${row.id}`);return page;},
    traverse:async(page,signal,cid,id,visit,{preferred}={})=>{
      const cards=chapters[id].map(({id},i)=>({id,index:i+1,label:id}));
      if (!preferred) index.startInventory(cid,id);
      for (const [i,c] of cards.entries()) await inCard(c,async()=>{
        page.card=chapters[id][i];
        const {points}=page.card;
        if (preferred && !points.some(p=>preferred.includes(p.id))) return;
        log.push(`${preferred?'revisit':'scan'} ${c.id}`);
        index.observe(cid,id,points);
        await visit(c,points);
      });
      const skipped=chapters[id].skipped??[];
      const tour={cards,skipped,complete:!preferred && !skipped.length};
      if (!preferred) index.inventory(cid,id,tour,[]);
      return tour;
    },
    content:async({card})=>Object.assign([...card.items],{view:card}),
    inspectMedia:async(_,points)=>points.filter(p=>['audio','video'].includes(p.type)).map(player),
    readChapter:async(_,cid,id,view)=>{log.push(['read',...view.items.map(i=>i.point?.id)]);return [];},
    study:async(_,{repair,repairPointIds})=>{log.push(['play',repair,...repairPointIds]);return {};},
    collectQuiz:async({card})=>{log.push(`quiz ${card.id}`);return [{pendingAnswer:true,complete:true}];}
  };
  return {db,index,log,rows,start:opts=>run(db,[course],{...api,...opts})};
}

test('完整只读巡卡先于执行，同卡仅处理明确指派且待做的媒体和阅读',async t=>{
  const points=[point('a','audio'),point('b','video',{assigned:false}),point('c','video',{done:true}),
    point('d','audio',{done:null}),point('e','pdf'),point('f','article',{assigned:false}),point('g','ppt',{done:null})];
  const docs=points.slice(4).map(p=>({type:p.type,point:p,key:p.id}));
  const {start,log,index}=setup(t,{1:[card('甲',points,docs),card('乙',[],[{type:'quiz'}]),card('丙',[],[{type:'discussion'}])]});
  const task=await start({repairRounds:0});
  assert.deepEqual(log,['open 1','scan 甲','scan 乙','quiz 乙','scan 丙','revisit 甲',['read','e'],['play',true,'a']]);
  assert.deepEqual(index.tasks({queue:'playback'}).map(t=>t.pointId),['a','c','d']);
  assert.deepEqual(deferredChapters(task)[0].reasons,['quiz','discussion']);
  assert.equal(task.results[cid].items[1].cards.length,3);
  assert.equal(task.state,'incomplete');
});

test('纯资料、未知、受限、考试或执行前标记改变时不启动媒体和阅读',async t=>{
  const restricted=[card('甲',[point('a','video')])];
  restricted.skipped=[{id:'skip',index:2,reason:'restricted'}];
  const changed=point('b','audio');
  const {start,log}=setup(t,{1:restricted,2:[card('乙',[point('c','video',{resource:true,assigned:false})])],
    3:[card('丙',[],[{type:'article'},{type:'video'}])],4:[card('丁',[point('e','audio')],[{type:'exam'},{type:'quiz'}])],
    5:[card('戊',[changed]),card('己')]});
  const task=await start({content:async({card})=>{
    if (card.id==='己') changed.assigned=false;
    return Object.assign([...card.items],{view:card});
  }});
  assert.deepEqual(log,['open 1','scan 甲','open 2','scan 乙','open 3','scan 丙','open 4','scan 丁','open 5','scan 戊','scan 己','revisit 戊']);
  assert.deepEqual(deferredChapters(task).map(c=>c.reason),['restricted_card','exam']);
  assert.equal(task.results[cid].done,0);
});

test('增量仅跳过完整空章与纯资料章，目录变动、失败和局部结果重新检查',async t=>{
  const states=['empty','resources','empty','failed','partial','unknown','tasks','unscanned'];
  const {rows,index,start,log}=setup(t,Object.fromEntries(states.map((_,i)=>[i,[card(String(i))]])));
  for (const [i,state] of states.entries()) if (state!=='unscanned') index.recordScan(cid,String(i),state);
  rows[2].name='新章节';
  const task=await start();
  assert.deepEqual(log.filter(s=>s.startsWith('open')),['open 2','open 3','open 4','open 5','open 6','open 7']);
  assert.equal(task.results[cid].done,0);
});

test('首章异常后仍检查后续零标记章，补漏名单排除自然结束片段',async t=>{
  const a=point('a','audio'),b=point('b','audio');
  const {start,log}=setup(t,{1:[card('甲')],2:[card('乙',[a,b])]});
  const task=await start({repairRounds:2,content:async({card})=>{
    if (card.id==='甲') throw Object.assign(new Error('未加载'),{code:'STRUCTURE'});
    return Object.assign([],{view:card});
  },study:async(_,{repairPointIds,checkpoint})=>{
    log.push(repairPointIds);
    checkpoint({...player(repairPointIds.length===2?a:b),currentTime:30,ended:true});
    return {};
  }});
  assert.deepEqual(log.filter(Array.isArray),[['a','b'],['b']]);
  assert.equal(task.results[cid].items[1].state,'failed');
  assert.equal(task.round,2);
  assert.deepEqual(task.targets,{[cid]:['2']});
});

test('仅播放模式限定已有正式媒体或指定补跑章，不采题不阅读',async t=>{
  const a=point('a','video'),doc=point('doc','pdf');
  const {start,log,index}=setup(t,{1:[card('甲',[a,doc],[{type:'quiz'},{type:'pdf',point:doc}])],2:[card('乙',[point('b','audio')])]});
  inCard({id:'甲',index:1},()=>{index.observe(cid,'1',[a]);index.media(cid,'1',[player(a)]);});
  await start({mediaOnly:true,repairRounds:0});
  assert.deepEqual(log,['open 1','scan 甲','revisit 甲',['play',true,'a']]);
  log.length=0;
  await start({mediaOnly:true,targets:{[cid]:['2']}});
  assert.deepEqual(log,['open 2','scan 乙','revisit 乙',['play',true,'b']]);
});

test('新队列也跳过历史已结束的任务，同一任务下只排除已结束片段',async t=>{
  const a=point('a','video'),b=point('b','audio');
  const {start,index,log}=setup(t,{1:[card('甲',[a,b])]});
  const players=[player(a),player(b),{...player(b),mediaId:'second',index:2}];
  inCard({id:'甲',index:1},()=>{
    index.observe(cid,'1',[a,b]);
    index.media(cid,'1',players);
    for (const m of players.slice(0,2)) index.point(cid,'1',{...m,currentTime:30,ended:true},'old');
  });
  const task=await start({repairRounds:0,inspectMedia:async()=>players,study:async(_,{repair,repairPointIds,checkpoints})=>{
    log.push([repair,repairPointIds,checkpoints.filter(p=>p.ended).map(p=>p.mediaId)]);
    return {};
  }});
  assert.equal(task.errorCode,null);
  assert.deepEqual(log.at(-1),[true,['b'],['m-a','m-b']]);
});
