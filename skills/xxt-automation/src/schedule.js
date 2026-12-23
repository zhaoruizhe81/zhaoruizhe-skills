import {setTimeout as delay} from 'node:timers/promises';
import {randomUUID} from 'node:crypto';
import {active,key} from './runner.js';
import {session,identity,withPage} from './browser.js';
import {listCourses,chapters} from './catalog.js';
import {workList} from './works.js';
import {exitCode,message} from './store.js';
import {indexed} from './task-service.js';
import {workspace} from './workspace.js';

function invalid(message) { throw Object.assign(new Error(message),{code:'ARGS'}); }

// Scheduled scans never open a chapter or work, nor change a manual scan's resume cursor.
export async function survey(db,{course,interval=5,stats,expectedOwner}={},commit=x=>x) {
  const seconds=Number(interval);
  if (!Number.isInteger(seconds)||seconds<2||seconds>300) invalid('页面间隔应为 2 至 300 秒');
  return db.exclusive(()=>indexed(db,async(index,owner)=>{
    if (expectedOwner && owner!==expectedOwner) throw Object.assign(new Error('账号发生变化'),{code:'AUTH'});
    const result=await withPage(db,new AbortController().signal,async page=>{
      const check=async()=>{
        if (identity(await page.context().storageState())!==owner) throw Object.assign(new Error('账号发生变化'),{code:'AUTH'});
      };
      const selected=(await listCourses(page)).filter(c=>!course || key(c)===course);
      await check();
      if (course && !selected.length) invalid('未找到指定课程和班级');
      const issues=[],evidence=[],seen=[];
      let next=Date.now()+seconds*1000;
      async function part(courseId,scope,fn) {
        await delay(Math.max(0,next-Date.now()));
        next=Date.now()+seconds*1000;
        try { await fn(); }
        catch(e) {
          if (['AUTH','LOGIN','MANUAL'].includes(e.code)||e.verification) throw e;
          issues.push({courseId,scope,code:exitCode(e),error:message(e)});
        }
      }
      for (const c of selected) {
        const cid=key(c);
        seen.push(cid);
        index.registerCourse(c);
        await part(cid,'catalog',async()=>{
          const rows=await chapters(page,c);
          await check();
          index.catalog(c,rows);
          if (stats) {
            const entry=await stats(page,c);
            await check();
            evidence.push(entry);
          }
        });
        await part(cid,'works',async()=>{
          const works=await workList(page,c);
          await check();
          index.works(c,works);
        });
      }
      const selectedIds=new Set(seen);
      const pending=index.tasks({pending:true}).filter(r=>selectedIds.has(r.courseId))
        .map(({id,courseId,workId,type,state,stage,pointDone,points})=>({id,courseId,workId,type,state,stage,pointDone,points}));
      return {courses:seen,pending,issues,evidence:{courses:evidence},observedAt:new Date().toISOString()};
    });
    return commit(result,index);
  }));
}

export function delta(previous,now) {
  const old=new Map((previous?.pending??[]).map(t=>[t.id,t]));
  const added=now.pending.filter(t=>!old.has(t.id));
  const changed=now.pending.filter(t=>old.has(t.id) && JSON.stringify(old.get(t.id))!==JSON.stringify(t));
  const newCourses=now.courses.filter(id=>!previous?.courses.includes(id));
  const current=new Set(now.pending.map(t=>t.id));
  const noLongerPending=now.issues?.length?[]:[...old.values()].filter(t=>!current.has(t.id));
  return {baseline:!previous,newCourses,newWorks:added.filter(t=>t.workId),added,changed,noLongerPending,
    scanned:now.courses.length,pending:now.pending.length,observedAt:now.observedAt,issues:now.issues};
}

export async function schedule(db,action,opts={}) {
  if (!['enable','disable','tick','status','run'].includes(action) || opts.hours!==undefined && action!=='enable') invalid('请核对调度操作和 --hours');
  const tick=action==='tick';
  let owner;
  try { owner=session(db).account; }
  catch (e) {
    if (tick && e.code==='AUTH') return {skipped:'no_session'};
    throw e;
  }
  const dir=workspace(db,owner);
  const state=()=>dir.read('schedule',{enabled:false,hours:6});
  const cfg=state();
  if (action==='status') return {...cfg,last:dir.read('changes',null)};
  if (action==='enable'||action==='disable') {
    return dir.exclusive(()=>{
      const hours=Number(opts.hours??state().hours);
      if (!Number.isInteger(hours)||hours<1||hours>168) invalid('调度间隔为 1 至 168 整小时');
      const data={enabled:action==='enable',hours,nextAt:null};
      dir.write('schedule',{...data,revision:randomUUID()});
      return data;
    });
  }
  if (tick && !cfg.enabled) return {skipped:'disabled'};
  if (tick && Date.parse(cfg.nextAt)>Date.now()) return {skipped:'not_due',nextAt:cfg.nextAt};
  if (active(db.read('tasks'))) return {skipped:'busy'};
  try {
    return await survey(db,{interval:opts.interval,expectedOwner:owner},result=>dir.exclusive(()=>{
      const current=state();
      if (tick && current.revision!==cfg.revision) return {skipped:'reconfigured'};
      const report=delta(dir.read('baseline'),result);
      // Partial results never replace the last complete baseline.
      if (!result.issues.length) dir.write('baseline',result);
      dir.write('changes',report);
      if (current.enabled && current.revision===cfg.revision) dir.write('schedule',{...current,nextAt:new Date(Date.now()+current.hours*3600000).toISOString()});
      return report;
    }));
  } catch(e) {
    if (e.code==='ELOCKED') return {skipped:'busy'};
    if (tick && ['AUTH','LOGIN','MANUAL'].includes(e.code)) await dir.exclusive(()=>{
      const current=state();
      if (current.revision===cfg.revision) dir.write('schedule',{...current,enabled:false,pausedCode:exitCode(e)});
    });
    throw e;
  }
}
