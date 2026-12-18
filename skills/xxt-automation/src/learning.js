import fs from 'node:fs';
import path from 'node:path';
import { createHash, randomUUID } from 'node:crypto';
import { DatabaseSync } from 'node:sqlite';
import { workspace } from './workspace.js';
import { clean } from './store.js';

export const queues = {
  video:'playback', audio:'playback', pdf:'agent', ppt:'agent', article:'agent',
  quiz:'agent', homework:'agent', experiment:'agent', discussion:'agent',
  external:'manual', exam:'manual', verification:'manual', unknown:'manual',
};
const now = () => new Date().toISOString();
const digest = parts => createHash('sha256').update(JSON.stringify(parts)).digest('hex').slice(0,32);
const courseKey = c => `${c.cid}:${c.clz}`;
const invalid = text => { throw Object.assign(new Error(text),{code:'ARGS'}); };
const schema = `
  CREATE TABLE IF NOT EXISTS courses(id TEXT PRIMARY KEY, name TEXT NOT NULL, observedAt TEXT);
  CREATE TABLE IF NOT EXISTS chapters(courseId TEXT, id TEXT, name TEXT, done INTEGER, points INTEGER,
    observedAt TEXT, present INTEGER DEFAULT 1, PRIMARY KEY(courseId,id));
  CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, courseId TEXT, chapterId TEXT, workId TEXT,
    type TEXT, queue TEXT, title TEXT, state TEXT, content TEXT, updatedAt TEXT, present INTEGER DEFAULT 1);
  CREATE INDEX IF NOT EXISTS chapter_tasks ON tasks(courseId,chapterId,present);
  CREATE TABLE IF NOT EXISTS checkpoints(taskId TEXT PRIMARY KEY, mediaId TEXT, duration REAL,
    currentTime REAL, ended INTEGER, runId TEXT, updatedAt TEXT);
  CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, state TEXT, startedAt TEXT, updatedAt TEXT, selection TEXT);
  CREATE TABLE IF NOT EXISTS drafts(taskId TEXT PRIMARY KEY, body TEXT, updatedAt TEXT);
  CREATE TABLE IF NOT EXISTS events(taskId TEXT, runId TEXT, state TEXT, at TEXT);
  CREATE INDEX IF NOT EXISTS task_events ON events(taskId);
  CREATE TABLE IF NOT EXISTS errors(runId TEXT, courseId TEXT, chapterId TEXT, code INTEGER, attempt INTEGER, at TEXT);
  PRAGMA user_version=1;`;

// Additive tables leave the v1 task layout usable by an already running player.
const extensions=`CREATE TABLE IF NOT EXISTS leases(taskId TEXT PRIMARY KEY, token TEXT, claimedBy TEXT,
  claimedAt INTEGER, expiresAt INTEGER, attempts INTEGER);
  CREATE TABLE IF NOT EXISTS assessments(taskId TEXT PRIMARY KEY, quizId TEXT, stage TEXT, fingerprint TEXT,
    updatedAt TEXT);`;

// The JSON file remains the process control channel. Each identity has a separate durable index.
export function learning(db,owner,{readOnly=false}={}) {
  if (!/^[a-f0-9]{64}$/.test(owner)) invalid('身份摘要无效');
  const dir=readOnly?{home:path.join(db.home,'workspace',owner)}:workspace(db,owner);
  const file=path.join(dir.home,'learning.db');
  const stat=fs.lstatSync(file,{throwIfNoEntry:false});
  if (stat && !stat.isFile()) throw new Error('任务数据库路径异常');
  if (!stat && readOnly) invalid('本地尚未建立任务库');
  if (!stat) {
    try { fs.closeSync(fs.openSync(file,'wx',0o600)); }
    catch(e) { if (e.code!=='EEXIST') throw e; }
  }
  const sql=new DatabaseSync(file,{readOnly});
  const statements=new Map();
  function stmt(query) {
    if (!statements.has(query)) statements.set(query,sql.prepare(query));
    return statements.get(query);
  }
  const get=(query,...args)=>stmt(query).get(...args);
  const all=(query,...args)=>stmt(query).all(...args);
  const write=(query,...args)=>stmt(query).run(...args);
  function transaction(fn) {
    sql.exec('BEGIN IMMEDIATE');
    try { const value=fn(); sql.exec('COMMIT'); return value; }
    catch(e) { sql.exec('ROLLBACK'); throw e; }
  }
  try {
    sql.exec('PRAGMA busy_timeout=5000; PRAGMA trusted_schema=OFF');
    const version=get('PRAGMA user_version').user_version;
    if (version>1) throw new Error('请升级 xxt 后打开此数据库');
    if (!readOnly) {
      if (!version) transaction(()=>sql.exec(schema));
      sql.exec(extensions);
    } else {
      for (const statement of extensions.split(';').filter(s=>s.trim())) {
        const name=statement.match(/EXISTS (\w+)/)[1];
        if (!get('SELECT 1 FROM sqlite_master WHERE name=?',name)) sql.exec(statement.replace('CREATE TABLE','CREATE TEMP TABLE'));
      }
    }
  } catch(e) { sql.close(); throw e; }

  let runId=null;
  const taskId=(cid,chapterId,workId,type,key)=>digest([owner,cid,chapterId,workId,type,key]);
  function course(c) {
    write(`INSERT INTO courses VALUES(?,?,NULL) ON CONFLICT(id) DO UPDATE SET name=excluded.name
      WHERE name<>excluded.name`,courseKey(c),clean(c.name));
  }
  function change(id,state) {
    const {changes}=write('UPDATE tasks SET state=?,updatedAt=? WHERE id=? AND state<>?',state,now(),id,state);
    if (changes) {
      write('INSERT INTO events VALUES(?,?,?,?)',id,runId,state,now());
      if (state==='done' || state==='review') write('UPDATE assessments SET stage=?,updatedAt=? WHERE taskId=?',state,now(),id);
      if (!['pending','retry','paused'].includes(state)) write('UPDATE leases SET expiresAt=0 WHERE taskId=?',id);
    }
  }
  function put(courseId,chapterId,item,workId=null) {
    const {type,key=type}=item;
    if (!Object.hasOwn(queues,type)) invalid('任务类型无效');
    const id=taskId(courseId,chapterId,workId,type,key);
    const title=clean(item.title||type);
    const old=get('SELECT state,content,title FROM tasks WHERE id=?',id);
    const content=item.content ? JSON.stringify(item.content) : old?.content??null;
    write(`INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,1) ON CONFLICT(id) DO UPDATE SET
      present=1,title=excluded.title,content=excluded.content,updatedAt=excluded.updatedAt
      WHERE present=0 OR title<>excluded.title OR content IS NOT excluded.content`,
      id,courseId,chapterId,workId,type,queues[type],title,'',content,now());
    let state=old?.state;
    if (!state) state=queues[type]==='manual'?'manual':'pending';
    else if (state==='done' && !item.state) state='review';
    if (state==='drafted' && (title!==old.title || (old.content && old.content!==content))) state='review';
    if (state==='blocked' && type==='homework' && workId && !item.state) state='pending';
    change(id,item.state??state);
    return id;
  }
  function catalog(c,rows) {
    course(c);
    const cid=courseKey(c), time=now();
    write('UPDATE courses SET observedAt=? WHERE id=?',time,cid);
    const existing=new Map(all('SELECT * FROM chapters WHERE courseId=?',cid).map(r=>[r.id,r]));
    for (const row of rows) {
      const id=String(row.id), prev=existing.get(id), done=Number(!!row.done), points=row.points??null;
      existing.delete(id);
      const name=clean(row.name??id);
      if (prev?.present && prev.done===done && prev.points===points && prev.name===name) continue;
      write('INSERT OR REPLACE INTO chapters VALUES(?,?,?,?,?,?,1)',cid,id,name,done,points,time);
      const children=all('SELECT id,state FROM tasks WHERE courseId=? AND chapterId=? AND present=1',cid,id);
      for (const child of children) {
        if (done) change(child.id,'done');
        else if (child.state==='done') change(child.id,'review');
      }
      if (!done && !children.length) {
        const type=/限时|考试/.test(name)?'exam':/实验|实训|上机|实操/.test(name)?'experiment':'unknown';
        put(cid,id,{type,title:name,key:'catalog',content:{source:'catalog'}});
      }
    }
    for (const row of existing.values()) if (row.present) {
      write('UPDATE chapters SET present=0 WHERE courseId=? AND id=?',cid,row.id);
      write('UPDATE tasks SET present=0 WHERE courseId=? AND chapterId=?',cid,row.id);
    }
  }
  function discover(cid,chapterId,items,{replace=false}={}) {
    if (!items.length) return [];
    const separate=all(`SELECT t.id FROM tasks t JOIN assessments a ON t.id=a.taskId WHERE t.present=1
      AND t.courseId=? AND t.chapterId=? AND a.quizId<>'quiz'`,cid,chapterId);
    // A later, coarse scan must not replace individually identified quizzes with one placeholder.
    if (separate.length && items.some(i=>i.type==='quiz' && (i.key??'quiz')==='quiz')) {
      const others=items.filter(i=>i.type!=='quiz');
      return [...separate.map(r=>r.id),...others.map(item=>put(cid,chapterId,item))];
    }
    const ids=items.map(item=>put(cid,chapterId,item));
    for (const old of all('SELECT id,type,content FROM tasks WHERE courseId=? AND chapterId=? AND present=1',cid,chapterId)) {
      if (ids.includes(old.id)) continue;
      if (replace || old.type==='verification' || JSON.parse(old.content)?.source==='catalog')
        write('UPDATE tasks SET present=0 WHERE id=?',old.id);
    }
    return ids;
  }
  // 播放器清单可能只覆盖当前一组。缺席不代表已播放的片段被移除。
  function reconcile(cid,chapterId,ids,players) {
    if (!ids.length) return;
    const incomplete=players?.some(m=>!m.mediaId || !m.duration);
    const rows=all(`SELECT t.id,t.queue,t.state,p.taskId FROM tasks t LEFT JOIN checkpoints p ON p.taskId=t.id
      WHERE t.courseId=? AND t.chapterId=? AND t.present=1`,cid,chapterId);
    for (const row of rows) {
      if (ids.includes(row.id)) continue;
      if (row.queue==='playback') {
        if (row.state==='running') change(row.id,'paused');
        if (incomplete || (row.taskId && row.state!=='done')) continue;
      } else if (players) continue;
      write('UPDATE tasks SET present=0 WHERE id=?',row.id);
    }
  }
  function media(cid,chapterId,items) {
    const entries=items.map(({type,mediaId,index,duration})=>({type,key:mediaId||`slot-${index}`,
      title:`${type==='video'?'视频':'音频'} ${index}`,content:{mediaId,index,duration}}));
    const ids=discover(cid,chapterId,entries);
    for (const [i,item] of items.entries()) {
      if (item.legacyId && item.mediaId && item.duration && item.legacyId!==item.mediaId) {
        const old=taskId(cid,chapterId,null,item.type,item.legacyId);
        const previous=get(`SELECT p.*,t.state FROM checkpoints p JOIN tasks t ON t.id=p.taskId
          WHERE t.id=? AND t.present=1 AND t.state<>'done'`,old);
        if (previous && !ids.includes(old)) {
          if (previous.state==='running') change(old,'paused');
          if (item.duration===previous.duration && write(`INSERT OR IGNORE INTO checkpoints VALUES(?,?,?,?,?,?,?)`,
            ids[i],item.mediaId,previous.duration,previous.currentTime,previous.ended,previous.runId,previous.updatedAt).changes)
            change(ids[i],previous.ended?'unconfirmed':'paused');
          write('UPDATE tasks SET present=0 WHERE id=?',old);
        }
      }
      if (item.duration && write('DELETE FROM checkpoints WHERE taskId=? AND duration<>?',ids[i],item.duration).changes)
        change(ids[i],'pending');
    }
    reconcile(cid,chapterId,ids,items);
    return ids;
  }
  function point(cid,chapterId,p,sourceRun=runId) {
    if (!['audio','video'].includes(p.type) || !p.mediaId || !Number.isFinite(p.duration) ||
      !Number.isFinite(p.currentTime) || p.currentTime<=0 || (p.ended?p.currentTime!==p.duration:p.currentTime>=p.duration)) return;
    const id=taskId(cid,chapterId,null,p.type,p.mediaId);
    if (sourceRun===runId) {
      for (const row of all(`SELECT id FROM tasks WHERE courseId=? AND chapterId=? AND queue='playback'
        AND state='running' AND id<>?`,cid,chapterId,id)) change(row.id,'paused');
    }
    if (!get('SELECT id FROM tasks WHERE id=? AND present=1',id)) discover(cid,chapterId,[{type:p.type,key:p.mediaId,
      title:p.type==='video'?'视频':'音频',content:{mediaId:p.mediaId,duration:p.duration}}]);
    const {changes}=write(`INSERT INTO checkpoints VALUES(?,?,?,?,?,?,?) ON CONFLICT(taskId) DO UPDATE SET
      duration=excluded.duration,currentTime=excluded.currentTime,ended=excluded.ended,runId=excluded.runId,updatedAt=excluded.updatedAt
      WHERE duration<>excluded.duration OR runId IS NOT excluded.runId OR currentTime<=excluded.currentTime`,
      id,p.mediaId,p.duration,p.currentTime,Number(!!p.ended),sourceRun,now());
    if (changes) change(id,p.ended?'unconfirmed':sourceRun===runId?'running':'paused');
    else if (sourceRun===runId && !get('SELECT ended FROM checkpoints WHERE taskId=?',id).ended) change(id,'running');
  }
  function works(c,rows,complete=true) {
    course(c);
    const cid=courseKey(c);
    if (complete) write('UPDATE tasks SET present=0 WHERE courseId=? AND workId IS NOT NULL',cid);
    for (const work of rows) {
      const confirmed=/^(已交|已提交|已完成|待批阅|已批阅|待批改|已批改)$/.test(work.status);
      put(cid,null,{type:'homework',title:work.title,state:confirmed?'done':work.pending?undefined:'blocked',
        content:{status:clean(work.status),lab:!!work.lab}},work.id);
    }
  }
  function record(task) {
    write(`INSERT INTO runs VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET state=excluded.state,updatedAt=excluded.updatedAt`,
      task.run,task.state,task.startedAt??null,task.updatedAt??now(),JSON.stringify(task.queue.map(courseKey)));
  }
  function migrate(task) {
    if (!task?.run || !Array.isArray(task.queue)) return;
    if (task.pid) task={...task,state:'interrupted'};
    const old=get('SELECT state FROM runs WHERE id=?',task.run);
    if (old?.state===task.state) return;
    transaction(()=>{
      const known=get('SELECT state FROM runs WHERE id=?',task.run);
      if (known?.state===task.state || (known && known.state!=='running')) return;
      record(task);
      if (known) {
        if (task.state==='interrupted') activity(task.courseKey,task.chapterId,'paused');
        return;
      }
      for (const c of task.queue) {
        course(c);
        const cid=courseKey(c), rows=Object.entries(task.results?.[cid]?.items??{});
        if (rows.length) catalog(c,rows.map(([id,r])=>({id,name:r.name,done:r.state==='done',points:r.points})));
        for (const [id,r] of rows) if (r.state==='quiz') discover(cid,id,[{type:'quiz',title:r.name}]);
        for (const p of task.checkpoints??[task.checkpoint]) {
          if (p?.courseKey!==cid || !p.chapterId || task.results?.[cid]?.items?.[p.chapterId]?.state==='done') continue;
          point(cid,p.chapterId,p,task.run);
        }
      }
    });
  }
  const columns=`SELECT t.id,t.courseId,c.name AS course,t.chapterId,h.name AS chapter,t.workId,t.type,t.queue,
    t.title,t.state,t.updatedAt,h.points,p.currentTime,p.duration,p.ended,a.quizId,a.stage,a.fingerprint,
    CASE WHEN t.content IS NOT NULL THEN json_extract(t.content,'$.source') END AS source,
    l.claimedBy,l.expiresAt FROM tasks t
    JOIN courses c ON c.id=t.courseId LEFT JOIN chapters h ON h.courseId=t.courseId AND h.id=t.chapterId
    LEFT JOIN assessments a ON a.taskId=t.id LEFT JOIN leases l ON l.taskId=t.id AND l.expiresAt>unixepoch('subsec')*1000
    LEFT JOIN checkpoints p ON p.taskId=t.id`;
  function tasks({type,queue,pending,course,onlyNext}={}) {
    if (type!==undefined && !Object.hasOwn(queues,type)) invalid('请核对任务类型');
    if (queue!==undefined && !Object.values(queues).includes(queue)) invalid('队列应为 playback、agent 或 manual');
    const filter=['t.present=1',`NOT (t.type='external' AND json_array_length(t.content,'$.links') IS 1
      AND json_extract(t.content,'$.links[0]') GLOB 'https://*.chaoxing.com/mooc2-ans/mycourse/stu')`], args=[];
    for (const [key,value] of [['type',type],['queue',queue],['courseId',course]]) if (value!==undefined) {
      filter.push(`t.${key}=?`); args.push(value);
    }
    if (pending) filter.push("t.state<>'done'");
    if (onlyNext) filter.push("t.state IN ('pending','retry','paused','manual') AND l.taskId IS NULL AND coalesce(a.stage,'') NOT IN ('collecting','filling','filled','saved','blocked')");
    return all(`${columns} WHERE ${filter.join(' AND ')} ORDER BY t.rowid ${onlyNext?'LIMIT 1':''}`, ...args);
  }
  function task(id) {
    const row=get(`${columns} WHERE t.id=? AND t.present=1`,id);
    if (!row) invalid('当前账号未找到该任务，请重新查询 tasks');
    const draft=get('SELECT * FROM drafts WHERE taskId=?',id);
    return {...row,content:JSON.parse(get('SELECT content FROM tasks WHERE id=?',id).content),
      draft:draft?JSON.parse(draft.body):null,events:all('SELECT runId,state,at FROM events WHERE taskId=? ORDER BY rowid DESC LIMIT 20',id)};
  }
  function checkLease(id,token) {
    const lease=get('SELECT * FROM leases WHERE taskId=? AND expiresAt>?',id,Date.now());
    if (token && lease?.token!==token) invalid('认领凭证无效或已过期');
    if (lease && !token) throw Object.assign(new Error('任务已被认领，需提供认领凭证'),{code:'ELOCKED'});
  }
  function claim(opts={},claimedBy='agent',seconds=900) {
    if (opts.queue && opts.queue!=='agent') invalid('只允许认领 Agent 队列');
    if (!/^[A-Za-z0-9_-]{1,64}$/.test(claimedBy) || !Number.isInteger(seconds) || seconds<30 || seconds>86400) invalid('核对认领名称和租约秒数 30 至 86400');
    return transaction(()=>{
      const row=tasks({...opts,queue:'agent',onlyNext:true})[0];
      if (!row) return {task:null};
      const time=Date.now();
      const lease=get(`INSERT INTO leases VALUES(?,?,?,?,?,1) ON CONFLICT(taskId) DO UPDATE SET
        claimedBy=excluded.claimedBy,token=excluded.token,claimedAt=excluded.claimedAt,expiresAt=excluded.expiresAt,
        attempts=attempts+1 RETURNING *`,row.id,randomUUID(),claimedBy,time,time+seconds*1000);
      return {task:{...row,claimedBy,expiresAt:lease.expiresAt},lease};
    });
  }
  function release(id,token) {
    if (!token) invalid('请提供认领凭证');
    return transaction(()=>{
      checkLease(id,token);
      write('UPDATE leases SET expiresAt=0 WHERE taskId=?',id);
      return {id,released:true};
    });
  }
  function draft(id,body,validate,token) {
    return transaction(()=>{
      const row=task(id);
      checkLease(id,token);
      if (['filling','collecting'].includes(row.stage)) throw Object.assign(new Error('该测验正在处理'),{code:'ELOCKED'});
      if (row.queue!=='agent' || ['done','unconfirmed','blocked'].includes(row.state)) invalid('该任务当前不接受草稿');
      if (!body || typeof body!=='object' || Array.isArray(body) || !Object.keys(body).length) invalid('草稿应为非空 JSON 对象');
      validate?.(row,body);
      write('INSERT OR REPLACE INTO drafts VALUES(?,?,?)',id,JSON.stringify(body),now());
      const state=row.type==='quiz' && (body.needsReview || body.analysis?.some?.(q=>q?.needsReview || q?.confidence==='low'))?'review':'drafted';
      change(id,state);
      if (row.type==='quiz') stage(id,row.quizId??'quiz',state,body.fingerprint);
      return {id,state,submitted:false};
    });
  }
  function summary() {
    const courses=all(`SELECT c.id,c.name,c.observedAt,count(h.id) total,coalesce(sum(h.done),0) completed,
      sum(CASE WHEN h.done=0 AND h.points=0 THEN 1 ELSE 0 END) zero FROM courses c LEFT JOIN chapters h
      ON c.id=h.courseId AND h.present=1 GROUP BY c.id ORDER BY c.rowid`);
    return {courses,counts:all(`SELECT queue,type,state,count(*) count FROM tasks WHERE present=1 GROUP BY queue,type,state`),
      byCourse:all(`SELECT courseId,queue,state,count(*) count FROM tasks WHERE present=1 GROUP BY courseId,queue,state`),
      differences:all(`${columns} WHERE t.present=1 AND t.state IN ('unconfirmed','review','failed','blocked')`),
      runs:all('SELECT * FROM runs ORDER BY rowid DESC LIMIT 20').map(r=>({...r,selection:JSON.parse(r.selection)})),
      errors:all('SELECT * FROM errors ORDER BY rowid DESC LIMIT 20')};
  }
  function activity(cid,chapterId,state) {
    for (const {id} of all(`SELECT id FROM tasks WHERE courseId=? AND chapterId=? AND present=1
      AND queue='playback' AND state IN ('running','retry','paused')`,cid,chapterId)) change(id,state);
  }
  function stage(id,quizId,phase,fingerprint) {
    write('INSERT OR REPLACE INTO assessments VALUES(?,?,?,?,?)',id,quizId,phase,fingerprint??null,now());
  }
  function quizzes(cid,chapterId,records) {
    return transaction(()=>{
      if (!records.length || new Set(records.map(d=>d.quizId??'quiz')).size!==records.length) invalid('测验标识缺失或重复');
      const ids=records.map((data,i)=>{
        const key=data.quizId??'quiz';
        const id=taskId(cid,chapterId,null,'quiz',key);
        const existing=get('SELECT title,state FROM tasks WHERE id=?',id);
        put(cid,chapterId,{type:'quiz',key,title:data.title || existing?.title || `测验 ${i+1}`});
        const prev=get('SELECT * FROM assessments WHERE taskId=?',id);
        const draft=get('SELECT body FROM drafts WHERE taskId=?',id);
        const changed=draft && JSON.parse(draft.body).fingerprint!==data.fingerprint;
        const uncertain=['unconfirmed','submitted'].includes(prev?.stage) || existing?.state==='unconfirmed';
        let phase=data.complete===false?'partial':'ready';
        if (draft) phase=changed || existing.state==='review' || existing.state==='done'?'review':'drafted';
        if (draft && ['filled','saved'].includes(prev?.stage) && prev.fingerprint===data.fingerprint && !changed) {
          const picks=draft && JSON.parse(draft.body).answers;
          phase=picks && data.questions?.length===picks.length && data.questions.every((q,j)=>
            q.selected?.length===picks[j].length && q.selected.every(k=>picks[j].includes(k)))?'saved':'review';
        }
        if (data.complete===false) phase='partial';
        if (uncertain) phase='unconfirmed';
        if (!uncertain && prev?.stage==='filling') phase='review';
        if (data.submitted) phase='submitted';
        stage(id,key,phase,data.fingerprint);
        if (uncertain || data.submitted) change(id,'unconfirmed');
        else if (phase==='review' || (draft && phase==='partial')) change(id,'review');
        return id;
      });
      for (const row of all("SELECT id FROM tasks WHERE courseId=? AND chapterId=? AND type='quiz' AND present=1",cid,chapterId)) {
        if (!ids.includes(row.id)) write('UPDATE tasks SET present=0 WHERE id=?',row.id);
      }
      write(`UPDATE tasks SET present=0 WHERE courseId=? AND chapterId=? AND type='unknown'
        AND json_extract(content,'$.source')='catalog'`,cid,chapterId);
      return ids;
    });
  }
  return {close:()=>sql.close(),dir,migrate,tasks,task,draft,summary,claim,release,quizzes,
    runErrors:run=>all('SELECT courseId,chapterId,code,attempt FROM errors WHERE runId=? ORDER BY rowid DESC',run),
    quizPhase(id,phase,fingerprint,token) {
      transaction(()=>{
        const row=task(id);
        if (row.type!=='quiz' || row.fingerprint && fingerprint!==row.fingerprint) invalid('请重新核对测验指纹');
        if (phase==='filling' || phase==='collecting' || (phase==='unconfirmed' && row.state!=='unconfirmed')) {
          checkLease(id,token);
          if (['unconfirmed','done','blocked'].includes(row.state) || phase!=='collecting' && row.state==='review') invalid('先核对已有提交结果');
        }
        stage(id,row.quizId??'quiz',phase,fingerprint);
        if (['unconfirmed','submitted'].includes(phase)) change(id,'unconfirmed');
        if (phase==='review') change(id,'review');
      });
    },
    quizObserved(cid,chapterId,data) {
      const id=taskId(cid,chapterId,null,'quiz','quiz');
      transaction(()=>{
        const row=get('SELECT state FROM tasks WHERE id=? AND present=1',id);
        if (!row || row.state==='done') return;
        if (data.submitted) change(id,'unconfirmed');
        else if (row.state==='drafted' && task(id).draft?.fingerprint!==data.fingerprint) change(id,'review');
      });
    },
    reconcile:(cid,chapterId,ids)=>transaction(()=>reconcile(cid,chapterId,ids)),
    submitted(id) { transaction(()=>change(id,'unconfirmed')); },
    begin(task) {
      runId=task.run;
      transaction(()=>{
        record(task);
        // 新进程已独占当前身份，旧队列中未正常离章的播放项也应暂停。
        for (const {id} of all("SELECT id FROM tasks WHERE queue='playback' AND state='running'")) change(id,'paused');
        for (const c of task.queue) course(c);
      });
    },
    finish:task=>transaction(()=>{record(task); activity(task.courseKey,task.chapterId,task.state==='error'?'failed':'paused');}),
    catalog:(c,rows)=>transaction(()=>catalog(c,rows)),
    works:(c,rows,complete)=>transaction(()=>works(c,rows,complete)),
    discover:(...args)=>transaction(()=>discover(...args)),
    media:(...args)=>transaction(()=>media(...args)),
    point:(...args)=>transaction(()=>point(...args)),
    activity:(...args)=>transaction(()=>activity(...args)),
    failure(cid,chapterId,code,attempt,retry) {
      transaction(()=>{
        write('INSERT INTO errors VALUES(?,?,?,?,?,?)',runId,cid,chapterId,code,attempt,now());
        activity(cid,chapterId,retry?'retry':'failed');
      });
    },
    checkpoints:previous=>all(`SELECT t.courseId courseKey,t.chapterId,t.type,p.mediaId,p.duration,p.currentTime,p.ended
      FROM checkpoints p JOIN tasks t ON t.id=p.taskId WHERE p.runId=? AND t.present=1 AND t.state<>'done'
      ORDER BY p.updatedAt`,previous).map(p=>({...p,ended:!!p.ended})),
  };
}
