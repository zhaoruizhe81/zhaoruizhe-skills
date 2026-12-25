import fs from 'node:fs';
import path from 'node:path';
import { createHash, randomUUID } from 'node:crypto';
import { DatabaseSync } from 'node:sqlite';
import { workspace } from './workspace.js';
import { clean } from './store.js';
import { currentCard, scopedKey } from './card-context.js';
import {matchesAnswers} from './quiz-fields.js';
import {cachedSheet} from './quiz-store.js';

export const queues = {
  video:'playback', audio:'playback', pdf:'agent', ppt:'agent', article:'agent',
  quiz:'agent', homework:'agent', experiment:'agent', discussion:'agent',
  external:'manual', interaction:'manual', exam:'manual', verification:'manual', unknown:'manual',
};
const now = () => new Date().toISOString();
const digest = parts => createHash('sha256').update(JSON.stringify(parts)).digest('hex').slice(0,32);
const courseKey = c => `${c.cid}:${c.clz}`;
// A pre-plan batch may already have visited chapters whose zero badges disappeared.
export function includeVisited(plan,completed=[]) {
  const byCourse=new Map();
  for (const token of completed) {
    const match=/^(\d+:\d+)\/(\d+)$/.exec(token);
    if (!match) continue;
    const [,cid,id]=match;
    if (!byCourse.has(cid)) byCourse.set(cid,new Set(plan[cid]??[]));
    byCourse.get(cid).add(id);
  }
  for (const [cid,ids] of byCourse) plan[cid]=[...ids];
  return plan;
}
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
    updatedAt TEXT);
  CREATE TABLE IF NOT EXISTS chapter_points(courseId TEXT,chapterId TEXT,id TEXT,type TEXT,title TEXT,
    done INTEGER,evidence TEXT,observedAt TEXT,present INTEGER,PRIMARY KEY(courseId,chapterId,id));
  CREATE TABLE IF NOT EXISTS readings(taskId TEXT PRIMARY KEY,pointId TEXT,snapshot TEXT,updatedAt TEXT);
  CREATE TABLE IF NOT EXISTS chapter_cards(courseId TEXT,chapterId TEXT,id TEXT,label TEXT,position INTEGER,
    status TEXT,observedAt TEXT,PRIMARY KEY(courseId,chapterId,id));
  CREATE TABLE IF NOT EXISTS card_points(courseId TEXT,chapterId TEXT,pointId TEXT,cardId TEXT,required INTEGER,
    PRIMARY KEY(courseId,chapterId,pointId));
  CREATE TABLE IF NOT EXISTS card_tasks(taskId TEXT PRIMARY KEY,cardId TEXT);
  CREATE TABLE IF NOT EXISTS action_events(eventId INTEGER PRIMARY KEY,action TEXT,phase TEXT,code INTEGER);
  CREATE TABLE IF NOT EXISTS chapter_scans(courseId TEXT,chapterId TEXT,revision TEXT,state TEXT,
    details TEXT,observedAt TEXT,PRIMARY KEY(courseId,chapterId));
  CREATE TABLE IF NOT EXISTS inventories(courseId TEXT,chapterId TEXT,complete INTEGER,observedAt TEXT,
    PRIMARY KEY(courseId,chapterId));`;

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
  // Media IDs and bound point IDs are already scoped by the live card.
  const taskId=(cid,chapterId,workId,type,key)=>digest([owner,cid,chapterId,workId,type,
    chapterId && !['quiz','video','audio'].includes(type) && key!=='catalog'?scopedKey(key):key]);
  function belongs(id,local=false) {
    const card=currentCard();
    if (!card && !local) return true;
    return (get('SELECT cardId FROM card_tasks WHERE taskId=?',id)?.cardId??'default')===(card?.id??'default');
  }
  function course(c) {
    write(`INSERT INTO courses VALUES(?,?,NULL) ON CONFLICT(id) DO UPDATE SET name=excluded.name
      WHERE name<>excluded.name`,courseKey(c),clean(c.name));
  }
  function change(id,state) {
    // Visiting an optional quiz can complete its chapter before the student answers it.
    if (state==='done' && get(`SELECT 1 FROM tasks WHERE id=? AND type='quiz' AND json_extract(content,'$.pendingAnswer')=1`,id)) return;
    const {changes}=write('UPDATE tasks SET state=?,updatedAt=? WHERE id=? AND state<>?',state,now(),id,state);
    if (changes) {
      write('INSERT INTO events VALUES(?,?,?,?)',id,runId,state,now());
      if (state==='done' || state==='review') write('UPDATE assessments SET stage=?,updatedAt=? WHERE taskId=?',state,now(),id);
      if (!['pending','retry','paused'].includes(state)) write('UPDATE leases SET expiresAt=0 WHERE taskId=?',id);
    }
  }
  // Append to the existing sequence so old players and single actions share one cursor.
  function emit(id,action,code=0,phase='result') {
    if (!/^[a-z][a-z.-]{0,63}$/.test(action) || !Number.isInteger(code) || code<0 || code>8 ||
        !['start','result'].includes(phase)) invalid('动作事件无效');
    return transaction(()=>{
      const row=get('SELECT state FROM tasks WHERE id=?',id);
      if (!row) invalid('未找到事件对应的任务');
      const event=write('INSERT INTO events VALUES(?,?,?,?)',id,runId,row.state,now());
      write('INSERT INTO action_events VALUES(?,?,?,?)',event.lastInsertRowid,action,phase,code);
      return event.lastInsertRowid;
    });
  }
  function events({since=0,limit=100,id}={}) {
    if (![since,limit].every(Number.isSafeInteger) || since<0 || limit<1 || limit>500) invalid('请核对游标和条数 1 至 500');
    const rows=all(`SELECT e.rowid cursor,e.taskId,e.runId,e.state,e.at,a.action,coalesce(a.phase,'state') phase,a.code
      FROM events e LEFT JOIN action_events a ON a.eventId=e.rowid WHERE e.rowid>? ${id?'AND e.taskId=?':''}
      ORDER BY e.rowid LIMIT ?`,since,...(id?[id]:[]),limit+1);
    const more=rows.length>limit;
    if (more) rows.pop();
    return {events:rows,cursor:rows.at(-1)?.cursor??since,more};
  }
  function memory(id) {
    const last=get(`SELECT a.action,a.phase,a.code,e.at FROM events e JOIN action_events a ON a.eventId=e.rowid
      WHERE e.taskId=? ORDER BY e.rowid DESC LIMIT 1`,id);
    const attempts=get(`SELECT count(*) n FROM events e JOIN action_events a ON a.eventId=e.rowid
      WHERE e.taskId=? AND a.phase='start'`,id).n;
    const lastError=get(`SELECT a.action,a.code,e.at FROM events e JOIN action_events a ON a.eventId=e.rowid
      WHERE e.taskId=? AND a.code>0 ORDER BY e.rowid DESC LIMIT 1`,id);
    return {lastAction:last?.action??null,lastResult:last??null,attempts,lastError:lastError??null};
  }
  function put(courseId,chapterId,item,workId=null) {
    const {type,key=type}=item;
    if (!Object.hasOwn(queues,type)) invalid('任务类型无效');
    const id=taskId(courseId,chapterId,workId,type,key);
    const old=get('SELECT state,content,title FROM tasks WHERE id=?',id);
    const title=item.headerOnly && old?old.title:clean(item.title||type);
    const preservePending=type==='quiz' && old?.content && JSON.parse(old.content)?.pendingAnswer;
    const content=item.content ? JSON.stringify(preservePending?{...item.content,pendingAnswer:1}:item.content) : old?.content??null;
    write(`INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,1) ON CONFLICT(id) DO UPDATE SET
      present=1,title=excluded.title,content=excluded.content,updatedAt=excluded.updatedAt
      WHERE present=0 OR title<>excluded.title OR content IS NOT excluded.content`,
      id,courseId,chapterId,workId,type,queues[type],title,'',content,now());
    let state=old?.state;
    if (!state) state=queues[type]==='manual'?'manual':'pending';
    else if (state==='done' && !item.state && !item.headerOnly) state='review';
    if (state==='drafted' && (title!==old.title || (old.content && old.content!==content))) state='review';
    if (state==='blocked' && type==='homework' && workId && !item.state) state='pending';
    change(id,item.point?.done===true?'done':item.state??state);
    if (currentCard() && chapterId && key!=='catalog') write('INSERT OR REPLACE INTO card_tasks VALUES(?,?)',id,currentCard().id);
    if (item.point) write(`INSERT INTO readings(taskId,pointId) VALUES(?,?) ON CONFLICT(taskId) DO UPDATE SET
      pointId=excluded.pointId,snapshot=NULL,updatedAt=NULL WHERE pointId IS NOT excluded.pointId`,id,item.point.id);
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
      // Opening a zero-count chapter may immediately replace the count with a tick. Keep its observation.
      if (prev?.present && !prev.done && done && prev.name===name && prev.points===0 && (points===0 || points===null)) {
        write('UPDATE chapter_scans SET revision=? WHERE courseId=? AND chapterId=? AND revision=?',time,cid,id,prev.observedAt);
      } else if (prev) write('UPDATE chapter_scans SET revision=NULL WHERE courseId=? AND chapterId=?',cid,id);
      const children=all(`SELECT t.id,t.type,t.state,j.done pointDone FROM tasks t LEFT JOIN readings r ON r.taskId=t.id
        LEFT JOIN chapter_points j ON j.courseId=t.courseId AND j.chapterId=t.chapterId AND j.id=r.pointId AND j.present=1
        WHERE t.courseId=? AND t.chapterId=? AND t.present=1`,cid,id);
      for (const child of children) {
        if (done) {
          if (child.pointDone!==0) change(child.id,'done');
        } else if (child.state==='done' && (prev?.done || child.pointDone!==1)) change(child.id,'review');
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
      AND t.courseId=? AND t.chapterId=? AND a.quizId<>'quiz'`,cid,chapterId).filter(r=>belongs(r.id,true));
    // A later, coarse scan must not replace individually identified quizzes with one placeholder.
    if (separate.length && items.some(i=>i.type==='quiz' && (i.key??'quiz')==='quiz')) {
      const others=items.filter(i=>i.type!=='quiz');
      return [...separate.map(r=>r.id),...others.map(item=>put(cid,chapterId,item))];
    }
    const ids=items.map(item=>put(cid,chapterId,item.type==='quiz'?{...item,key:scopedKey(item.key??'quiz')}:item));
    for (const old of all('SELECT id,type,content FROM tasks WHERE courseId=? AND chapterId=? AND present=1',cid,chapterId)) {
      if (ids.includes(old.id)) continue;
      if ((replace || old.type==='verification') && belongs(old.id) || JSON.parse(old.content)?.source==='catalog')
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
      if (ids.includes(row.id) || !belongs(row.id)) continue;
      if (row.queue==='playback') {
        if (row.state==='running') change(row.id,'paused');
        if (incomplete || (row.taskId && row.state!=='done')) continue;
      } else if (players) continue;
      write('UPDATE tasks SET present=0 WHERE id=?',row.id);
    }
  }
  function media(cid,chapterId,items) {
    const entries=items.map(({type,mediaId,index,duration,point})=>({type,key:mediaId||point?.id||scopedKey(`slot-${index}`),point,
      title:`${type==='video'?'视频':'音频'} ${index}`,content:{mediaId,index,duration}}));
    const ids=discover(cid,chapterId,entries);
    for (const [i,item] of items.entries()) {
      // 已完成的邻片可能一直不加载。当前片获得独立媒体 ID 后，只撤下它自己的空占位。
      if (item.point?.id && item.mediaId) {
        const placeholder=taskId(cid,chapterId,null,item.type,item.point.id);
        if (!ids.includes(placeholder)) write(`UPDATE tasks SET present=0 WHERE id=? AND present=1
          AND json_extract(content,'$.mediaId') IS NULL AND NOT EXISTS
          (SELECT 1 FROM checkpoints WHERE taskId=tasks.id)`,placeholder);
      }
      if (item.legacyId && item.mediaId && item.duration && item.legacyId!==item.mediaId) {
        const old=taskId(cid,chapterId,null,item.type,item.legacyId);
        const previous=get(`SELECT p.*,t.state FROM checkpoints p JOIN tasks t ON t.id=p.taskId
          WHERE t.id=? AND t.present=1 AND t.state<>'done'`,old);
        if (previous && !ids.includes(old)) {
          if (previous.state==='running') change(old,'paused');
          if (!item.point?.done && item.duration===previous.duration && write(`INSERT OR IGNORE INTO checkpoints VALUES(?,?,?,?,?,?,?)`,
            ids[i],item.mediaId,previous.duration,previous.currentTime,previous.ended,previous.runId,previous.updatedAt).changes)
            change(ids[i],previous.ended?'unconfirmed':'paused');
          write('UPDATE tasks SET present=0 WHERE id=?',old);
        }
      }
      if (item.duration && write('DELETE FROM checkpoints WHERE taskId=? AND duration<>?',ids[i],item.duration).changes && !item.point?.done)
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
      const id=put(cid,null,{type:'homework',title:work.title,state:confirmed?'done':work.pending&&!work.restricted?undefined:'blocked',
        content:{status:clean(work.status),lab:!!work.lab}},work.id);
      if (work.questions && !work.fingerprint) dir.remove(`work-${id}`);
      if (work.fingerprint && work.questions?.length) {
        const draft=get('SELECT body FROM drafts WHERE taskId=?',id);
        if (!confirmed && work.pending && draft && JSON.parse(draft.body).fingerprint!==work.fingerprint) change(id,'review');
        dir.write(`work-${id}`,{courseId:cid,workId:work.id,work,observedAt:now()});
      }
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
    t.title,t.state,t.updatedAt,h.points,p.currentTime,coalesce(p.duration,json_extract(t.content,'$.duration')) duration,p.ended,a.quizId,a.stage,a.fingerprint,
    CASE WHEN t.content IS NOT NULL THEN json_extract(t.content,'$.source') END AS source,
    json_extract(t.content,'$.pendingAnswer') AS pendingAnswer,json_extract(t.content,'$.sheetStatus') AS sheetStatus,
    j.id pointId,j.done pointDone,j.evidence pointEvidence,j.observedAt pointObservedAt,
    ct.cardId,cc.label AS cardLabel,cc.status AS cardStatus,cp.required,
    (t.queue='playback' AND (coalesce(cc.status,'visited')<>'visited' OR (r.pointId IS NOT NULL AND j.id IS NULL)
      OR (coalesce(ct.cardId,'default')='default' AND EXISTS(SELECT 1 FROM chapter_cards other
        WHERE other.courseId=t.courseId AND other.chapterId=t.chapterId AND other.id<>'default' AND other.status<>'removed')))) AS unbound,
    l.claimedBy,l.expiresAt FROM tasks t
    JOIN courses c ON c.id=t.courseId LEFT JOIN chapters h ON h.courseId=t.courseId AND h.id=t.chapterId
    LEFT JOIN assessments a ON a.taskId=t.id LEFT JOIN leases l ON l.taskId=t.id AND l.expiresAt>unixepoch('subsec')*1000
    LEFT JOIN readings r ON r.taskId=t.id LEFT JOIN chapter_points j ON j.courseId=t.courseId AND j.chapterId=t.chapterId AND j.id=r.pointId AND j.present=1
    LEFT JOIN card_tasks ct ON ct.taskId=t.id LEFT JOIN chapter_cards cc ON cc.courseId=t.courseId AND cc.chapterId=t.chapterId AND cc.id=ct.cardId
    LEFT JOIN card_points cp ON cp.courseId=t.courseId AND cp.chapterId=t.chapterId AND cp.pointId=j.id
    LEFT JOIN checkpoints p ON p.taskId=t.id`;
  // Derive legacy exclusions on read so a later inventory can restore a task without losing its history.
  function legacyDisposition(row) {
    if (row.cardId || row.claimedBy || row.state==='done') return;
    const {courseId:cid,chapterId:chapter}=row;
    if (row.type==='quiz' && row.quizId && row.pointId && row.fingerprint && row.stage==='ready' && row.state==='pending') {
      const candidates=all(`SELECT t.id,ct.cardId,a.quizId,r.pointId FROM tasks t JOIN assessments a ON a.taskId=t.id
        JOIN card_tasks ct ON ct.taskId=t.id JOIN readings r ON r.taskId=t.id
        JOIN chapter_cards cc ON cc.courseId=t.courseId AND cc.chapterId=t.chapterId AND cc.id=ct.cardId
        JOIN chapter_points j ON j.courseId=t.courseId AND j.chapterId=t.chapterId AND j.id=r.pointId
        WHERE t.courseId=? AND t.chapterId=? AND t.type='quiz' AND t.present=1 AND ct.cardId<>'default'
        AND j.present=1 AND j.type='quiz' AND cc.status='visited' AND a.fingerprint=?
        AND NOT EXISTS(SELECT 1 FROM drafts WHERE taskId=?)`,cid,chapter,row.fingerprint,row.id)
        .filter(r=>scopedKey(row.quizId,{id:r.cardId})===r.quizId && scopedKey(row.pointId,{id:r.cardId})===r.pointId);
      if (candidates.length===1) return {archived:true,archiveReason:'quiz_relinked',replacementId:candidates[0].id};
    }
    if (row.queue!=='playback' || row.pointId || row.state==='running') return;
    const pts=all(`SELECT j.type,j.done,cp.required FROM chapter_points j LEFT JOIN card_points cp
      ON cp.courseId=j.courseId AND cp.chapterId=j.chapterId AND cp.pointId=j.id
      WHERE j.courseId=? AND j.chapterId=? AND j.present=1`,cid,chapter);
    if (!pts.length) return;
    if (row.type==='audio' && row.points>0 && pts.every(p=>p.type==='quiz' && p.required && p.done!=null) &&
        pts.filter(p=>!p.done).length===row.points && get('SELECT complete FROM inventories WHERE courseId=? AND chapterId=?',cid,chapter)?.complete)
      return {unbound:true,archived:true,archiveReason:'quiz_audio'};
    return {unbound:true};
  }
  const publicRow=row=>({...row,pendingAnswer:!!row.pendingAnswer,unbound:!!row.unbound,required:row.required==null?null:!!row.required,pointDone:row.pointDone==null?null:!!row.pointDone,...legacyDisposition(row)});
  function tasks({type,queue,pending,course,onlyNext}={}) {
    if (type!==undefined && !Object.hasOwn(queues,type)) invalid('请核对任务类型');
    if (queue!==undefined && !Object.values(queues).includes(queue)) invalid('队列应为 playback、agent 或 manual');
    const filter=['t.present=1',`NOT (t.type='external' AND json_array_length(t.content,'$.links') IS 1
      AND json_extract(t.content,'$.links[0]') GLOB 'https://*.chaoxing.com/mooc2-ans/mycourse/stu')`], args=[];
    for (const [key,value] of [['type',type],['queue',queue],['courseId',course]]) if (value!==undefined) {
      filter.push(`t.${key}=?`); args.push(value);
    }
    if (pending) filter.push("t.state<>'done'");
    if (onlyNext) filter.push("t.state IN ('pending','retry','paused','manual') AND l.taskId IS NULL AND coalesce(a.stage,'') NOT IN ('collecting','filling','filled','saved','blocked')",
      "coalesce(cc.status,'visited')='visited' AND NOT unbound");
    const query=`${columns} WHERE ${filter.join(' AND ')} ORDER BY t.rowid`;
    const result=[];
    for (const raw of stmt(query).iterate(...args)) {
      const row=publicRow(raw);
      if ((pending || onlyNext) && row.archived || onlyNext && row.unbound) continue;
      if ((pending || onlyNext) && row.type==='quiz') {
        const sheet=cachedSheet(dir.home,row);
        if (['closed','expired','submitted','completed','awaiting_review'].includes(row.sheetStatus) || row.stage==='submitted' || sheet?.timing.expired || sheet?.data.submitted) continue;
      }
      result.push(row);
      if (onlyNext) break;
    }
    return result;
  }
  function task(id) {
    const row=get(`${columns} WHERE t.id=? AND t.present=1`,id);
    if (!row) invalid('当前账号未找到该任务，请重新查询 tasks');
    const draft=get('SELECT * FROM drafts WHERE taskId=?',id);
    const content=JSON.parse(get('SELECT content FROM tasks WHERE id=?',id).content);
    const platformState=row.pendingAnswer?'pending':row.state==='done'||row.pointDone===1?'done':row.pointDone===0?'pending':row.workId?content?.status??'unknown':'unknown';
    const visible=publicRow(row);
    return {...visible,platformState,localState:visible.archived?'archived':row.stage??row.state,...memory(id),
      reading:JSON.parse(get('SELECT snapshot FROM readings WHERE taskId=?',id)?.snapshot??null),content,
      draft:draft?JSON.parse(draft.body):null,events:all(`SELECT runId,state,at FROM events WHERE taskId=? AND
        NOT EXISTS(SELECT 1 FROM action_events WHERE eventId=events.rowid) ORDER BY rowid DESC LIMIT 20`,id)};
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
      if (row.archived || row.queue!=='agent' || ['done','unconfirmed','blocked'].includes(row.state)) invalid('该任务当前不接受草稿');
      if (!body || typeof body!=='object' || Array.isArray(body) || !Object.keys(body).length) invalid('草稿应为非空 JSON 对象');
      validate?.(row,body);
      write('INSERT OR REPLACE INTO drafts VALUES(?,?,?)',id,JSON.stringify(body),now());
      const state=(row.type==='quiz'||row.workId) && (body.needsReview || body.analysis?.some?.(q=>q?.needsReview || q?.confidence==='low'))?'review':'drafted';
      change(id,state);
      if (row.type==='quiz') stage(id,row.quizId??'quiz',state,body.fingerprint);
      if (row.workId) stage(id,null,state,body.fingerprint);
      return {id,state,submitted:false};
    });
  }
  function summary() {
    const courses=all(`SELECT c.id,c.name,c.observedAt,count(h.id) total,coalesce(sum(h.done),0) completed,
      sum(CASE WHEN h.done=0 AND h.points=0 THEN 1 ELSE 0 END) zero FROM courses c LEFT JOIN chapters h
      ON c.id=h.courseId AND h.present=1 GROUP BY c.id ORDER BY c.rowid`);
    return {courses,counts:all(`SELECT queue,type,state,count(*) count FROM tasks WHERE present=1 GROUP BY queue,type,state`),
      byCourse:all(`SELECT courseId,queue,state,count(*) count FROM tasks WHERE present=1 GROUP BY courseId,queue,state`),
      differences:all(`${columns} WHERE t.present=1 AND t.state IN ('unconfirmed','review','failed','blocked')`).map(publicRow),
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
  // A header is enough to flag outstanding work, never to overwrite questions or drafts.
  function observeSheets(cid,chapterId,sheets) {
    transaction(()=>{
      for (const row of all(`${columns} WHERE t.courseId=? AND t.chapterId=? AND t.type='quiz' AND t.present=1`,cid,chapterId)) {
        if (!belongs(row.id,true)) continue;
        const prior=cachedSheet(dir.home,row)?.data;
        const matched=sheets.filter(s=>s.key && (prior?.sheetKey?prior.sheetKey===s.key:row.quizId===scopedKey(s.key)));
        const generic=!prior && (!row.quizId || row.quizId===scopedKey('quiz'));
        const set=matched.length===1?matched:generic || !prior?.sheetKey && row.quizId===scopedKey('quiz') && sheets.length===1 && sheets[0].status==='pending'?sheets:[];
        if (!set.length) continue;
        const status=set.some(s=>s.status==='pending')?'pending':set.every(s=>s.status===set[0].status)?set[0].status:
          set.every(s=>['submitted','completed','awaiting_review','expired'].includes(s.status))?'closed':'unknown';
        if (status==='unknown' || status==='conflict') continue;
        write(`UPDATE tasks SET content=json_set(coalesce(content,'{}'),'$.sheetStatus',?,'$.pendingAnswer',?) WHERE id=?`,
          status,Number(status==='pending'),row.id);
        if (status==='pending') {
          if (row.state==='done') change(row.id,'review');
        } else if (['expired','closed'].includes(status)) change(row.id,'blocked');
        else change(row.id,'done');
      }
    });
  }
  function quizzes(cid,chapterId,records) {
    return transaction(()=>{
      if (!records.length || new Set(records.map(d=>d.quizId??'quiz')).size!==records.length) invalid('测验标识缺失或重复');
      const ids=records.map((data,i)=>{
        const key=data.quizId??'quiz';
        const id=taskId(cid,chapterId,null,'quiz',key);
        const existing=get('SELECT title,state FROM tasks WHERE id=?',id);
        put(cid,chapterId,{type:'quiz',key,title:data.title || existing?.title || `测验 ${i+1}`});
        write(`UPDATE tasks SET content=json_remove(content,'$.sheetStatus') WHERE id=? AND json_extract(content,'$.sheetStatus') IS NOT NULL`,id);
        if (data.pendingAnswer && !data.submitted) {
          write(`UPDATE tasks SET content=json_set(coalesce(content,'{}'),'$.pendingAnswer',1) WHERE id=?`,id);
        } else if (data.submitted) {
          write(`UPDATE tasks SET content=json_remove(content,'$.pendingAnswer') WHERE id=?`,id);
        }
        const prev=get('SELECT * FROM assessments WHERE taskId=?',id);
        const draft=get('SELECT body FROM drafts WHERE taskId=?',id);
        const changed=draft && JSON.parse(draft.body).fingerprint!==data.fingerprint;
        const uncertain=['unconfirmed','submitted'].includes(prev?.stage) || existing?.state==='unconfirmed';
        let phase=data.complete===false?'partial':'ready';
        if (draft) phase=changed || existing.state==='review' || existing.state==='done'?'review':'drafted';
        if (draft && ['filled','saved'].includes(prev?.stage) && prev.fingerprint===data.fingerprint && !changed) {
          const picks=draft && JSON.parse(draft.body).answers;
          phase=picks && Array.isArray(data.questions) && matchesAnswers(data.questions,picks)?'saved':'review';
        }
        if (data.complete===false) phase='partial';
        if (uncertain) phase='unconfirmed';
        if (!uncertain && prev?.stage==='filling') phase='review';
        if (data.submitted) phase='submitted';
        stage(id,key,phase,data.fingerprint);
        if (data.submitted && get('SELECT done FROM chapters WHERE courseId=? AND id=?',cid,chapterId)?.done) change(id,'done');
        else if (uncertain || data.submitted) change(id,'unconfirmed');
        else if (phase==='review' || (draft && phase==='partial')) change(id,'review');
        return id;
      });
      for (const row of all("SELECT id FROM tasks WHERE courseId=? AND chapterId=? AND type='quiz' AND present=1",cid,chapterId)) {
        if (!ids.includes(row.id) && belongs(row.id,true)) write('UPDATE tasks SET present=0 WHERE id=?',row.id);
      }
      write(`UPDATE tasks SET present=0 WHERE courseId=? AND chapterId=? AND type='unknown'
        AND json_extract(content,'$.source')='catalog'`,cid,chapterId);
      return ids;
    });
  }
  function cards(cid,chapterId) {
    return all(`SELECT id,label,position AS "index",status,observedAt FROM chapter_cards
      WHERE courseId=? AND chapterId=? AND status<>'removed' ORDER BY position`,cid,chapterId).map(card=>
        card.status.startsWith('skipped:')?{...card,status:'skipped',reason:card.status.slice(8)}:card);
  }
  function cardRecord(cid,chapterId,card,status) {
    write('INSERT OR REPLACE INTO chapter_cards VALUES(?,?,?,?,?,?,?)',cid,chapterId,card.id,clean(card.label||''),card.index,status,now());
  }
  function inventory(cid,chapterId,{cards:seen,skipped,complete},ordinaryTypes) {
    for (const card of skipped) cardRecord(cid,chapterId,card,card.reason?`skipped:${card.reason}`:'skipped');
    write('INSERT OR REPLACE INTO inventories VALUES(?,?,?,?)',cid,chapterId,Number(complete),now());
    if (!complete) return [];
    const visible=new Set(seen.map(c=>c.id));
    for (const c of cards(cid,chapterId)) if (!visible.has(c.id)) cardRecord(cid,chapterId,c,'removed');
    write(`UPDATE chapter_points SET present=0 WHERE courseId=? AND chapterId=? AND NOT EXISTS
      (SELECT 1 FROM card_points cp JOIN chapter_cards cc ON cc.id=cp.cardId AND cc.courseId=cp.courseId AND cc.chapterId=cp.chapterId
       WHERE cp.pointId=chapter_points.id AND cp.courseId=chapter_points.courseId AND cp.chapterId=chapter_points.chapterId AND cc.status='visited')`,cid,chapterId);
    const points=all(`SELECT j.type,j.done,cp.required FROM chapter_points j JOIN card_points cp ON cp.courseId=j.courseId
      AND cp.chapterId=j.chapterId AND cp.pointId=j.id WHERE j.present=1 AND j.courseId=? AND j.chapterId=?`,cid,chapterId);
    const count=get('SELECT points FROM chapters WHERE courseId=? AND id=?',cid,chapterId)?.points;
    // Archive obsolete pre-card playback rows only when the catalog is fully explained by other tasks.
    if (!count || !points.every(p=>p.required && p.done!=null) || points.filter(p=>!p.done).length!==count) return [];
    const retired=[];
    for (const type of new Set(ordinaryTypes)) {
      if (!['video','audio'].includes(type) || points.some(p=>p.type===type)) continue;
      write(`UPDATE tasks SET present=0 WHERE courseId=? AND chapterId=? AND type=? AND present=1
        AND NOT EXISTS(SELECT 1 FROM drafts d WHERE d.taskId=tasks.id)`,cid,chapterId,type);
      retired.push(type);
    }
    return retired;
  }
  function requiredCounts(ids) {
    return get(`SELECT count(*) total, count(*) FILTER(WHERE j.done=1) completed,
      count(*) FILTER(WHERE j.done IS NULL) unknown FROM chapter_points j
      JOIN card_points p ON p.courseId=j.courseId AND p.chapterId=j.chapterId AND p.pointId=j.id
      JOIN chapters h ON h.courseId=j.courseId AND h.id=j.chapterId WHERE j.present=1 AND h.present=1 AND p.required=1
      AND (? IS NULL OR j.courseId IN (SELECT value FROM json_each(?)))`,...Array(2).fill(ids?JSON.stringify(ids):null));
  }
  // Only a full internal observation can certify absence. Legacy inventory rows lack that evidence.
  function scanRows(cid,id) {
    return all(`SELECT h.id,h.name,h.done,h.points,h.observedAt revision,s.state,s.details,s.observedAt,s.revision scannedRevision
      FROM chapters h LEFT JOIN chapter_scans s ON s.courseId=h.courseId AND s.chapterId=h.id
      WHERE h.courseId=? AND h.present=1 ${id==null?'':'AND h.id=?'} ORDER BY h.rowid`,cid,...(id==null?[]:[id])).map(row=>{
        const state=!row.state?'unscanned':row.revision!==row.scannedRevision?'stale':row.state;
        const details=JSON.parse(row.details??'{}');
        return {id:row.id,name:row.name,done:!!row.done,points:row.points,observedAt:row.observedAt,
          types:[],requiredPending:0,...details,state,complete:['tasks','resources','empty'].includes(state),
          conflict:!!(details.conflict || row.done && (details.requiredPending || details.pendingSheets))};
      });
  }
  function recordScan(cid,id,state,details={}) {
    if (!['tasks','resources','empty','unknown','partial','restricted','failed'].includes(state)) invalid('扫描状态无效');
    write(`INSERT OR REPLACE INTO chapter_scans SELECT courseId,id,observedAt,?,?,? FROM chapters
      WHERE courseId=? AND id=? AND present=1`,state,JSON.stringify(details),now(),cid,id);
  }
  function lastScan() {
    const file=path.join(dir.home,'scan.json');
    if (!fs.lstatSync(file,{throwIfNoEntry:false})?.isFile()) return null;
    const {plan={},finished,completed}=JSON.parse(fs.readFileSync(file,'utf8'));
    includeVisited(plan,completed);
    return Object.keys(plan).length?{plan,finished}:null;
  }
  return {close:()=>sql.close(),dir,migrate,tasks,task,draft,summary,claim,release,quizzes,cards,requiredCounts,emit,events,
    scanRows,scanState:(cid,id)=>scanRows(cid,id)[0],recordScan,observeSheets,lastScan,
    singleMedia(id,state,p) {
      transaction(()=>{
        const row=task(id);
        if (row.queue!=='playback' || !['running','paused','failed','unconfirmed','stopped','interrupted','done'].includes(state)) invalid('单项播放状态无效');
        if (row.state==='done' || row.pointDone===true) return;
        if (p) {
          if (p.type!==row.type || !p.mediaId || p.mediaId!==row.content?.mediaId || !Number.isFinite(p.duration) ||
            !Number.isFinite(p.currentTime) || p.currentTime<0 || p.duration<=0 || p.currentTime>p.duration ||
            !!p.ended!==(p.currentTime===p.duration) || (row.duration && Math.abs(row.duration-p.duration)>1)) invalid('单项播放断点不匹配');
          write(`INSERT INTO checkpoints VALUES(?,?,?,?,?,?,?) ON CONFLICT(taskId) DO UPDATE SET
            currentTime=excluded.currentTime,ended=excluded.ended,runId=excluded.runId,updatedAt=excluded.updatedAt
            WHERE runId LIKE 'single:%' AND mediaId=excluded.mediaId AND duration=excluded.duration AND currentTime<=excluded.currentTime`,
            id,p.mediaId,p.duration,p.currentTime,Number(!!p.ended),`single:${p.runId??''}`,now());
        }
        change(id,['stopped','interrupted'].includes(state)?'paused':state);
      });
    },
    beginSubmission(id,expected) {
      transaction(()=>{
        const row=task(id);
        checkLease(id);
        if (!row.workId || row.state!=='drafted' || row.stage!=='saved' || !expected?.fingerprint ||
            row.fingerprint!==expected.fingerprint || JSON.stringify(row.draft)!==JSON.stringify(expected)) invalid('提交前请核对已暂存的作业版本');
        change(id,'unconfirmed');
        stage(id,null,'unconfirmed',expected.fingerprint);
      });
    },
    chapterRows:cid=>all('SELECT id,name,done,points FROM chapters WHERE courseId=? AND present=1 ORDER BY rowid',cid),
    finishWorkFill(id,expected,saved) {
      transaction(()=>{
        const row=task(id);
        if (!row.workId || row.state!=='review' || JSON.stringify(row.draft)!==JSON.stringify(expected)) invalid('作业草稿已更新，请重新核对');
        if (saved) change(id,'drafted');
        stage(id,null,saved?'saved':'review',expected.fingerprint);
      });
    },
    startWorkFill(id,expected) {
      transaction(()=>{
        const row=task(id);
        checkLease(id);
        if (!row.workId || row.state!=='drafted' || JSON.stringify(row.draft)!==JSON.stringify(expected)) invalid('作业草稿已变更，请核对');
        // A crash after touching a control must not put the same answer back in the automatic queue.
        change(id,'review');
      });
    },
    skippedCards:()=>all(`SELECT cc.courseId,cc.chapterId,cc.id cardId,cc.label cardLabel,cc.status,c.name course,h.name chapter,h.points
      FROM chapter_cards cc JOIN chapters h ON h.courseId=cc.courseId AND h.id=cc.chapterId JOIN courses c ON c.id=cc.courseId
      WHERE cc.status LIKE 'skipped%' AND h.present=1 AND h.done=0 ORDER BY cc.courseId,cc.chapterId,cc.position`),
    owns:identity=>identity===owner,
    startInventory:(cid,id)=>{
      write('INSERT OR REPLACE INTO inventories VALUES(?,?,0,?)',cid,id,now());
      recordScan(cid,id,'partial',{reason:'interrupted'});
    },
    retired(p) {
      const id=taskId(p.courseKey,p.chapterId,null,p.type,p.mediaId);
      const row=get(`${columns} WHERE t.id=? AND p.taskId IS NOT NULL`,id);
      return !!row && (!!legacyDisposition(row)?.archived || !get('SELECT 1 FROM tasks WHERE id=? AND present=1',id));
    },
    inventory:(...args)=>transaction(()=>inventory(...args)),
    inventoryComplete:(cid,id)=>!!get('SELECT complete FROM inventories WHERE courseId=? AND chapterId=?',cid,id)?.complete,
    pointCounts:ids=>get(`SELECT count(*) total,count(*) FILTER(WHERE j.done=1) completed,
      count(*) FILTER(WHERE j.done=0) pending,count(*) FILTER(WHERE j.done IS NULL) unknown
      FROM chapter_points j JOIN chapters h ON h.courseId=j.courseId AND h.id=j.chapterId WHERE h.present=1 AND j.present=1
      AND (? IS NULL OR j.courseId IN (SELECT value FROM json_each(?)))`,...Array(2).fill(ids?JSON.stringify(ids):null)),
    confirmSheet(id,fingerprint) {
      transaction(()=>{
        const row=task(id);
        if (row.type!=='quiz' || !fingerprint || row.fingerprint!==fingerprint) invalid('测验已变化，请重新核对');
        write(`UPDATE tasks SET content=json_remove(content,'$.pendingAnswer') WHERE id=?`,id);
        change(id,'done');
      });
    },
    confirmChapter(cid,chapterId) {
      transaction(()=>{
        if (!get('SELECT 1 FROM chapters WHERE courseId=? AND id=? AND done=1 AND present=1',cid,chapterId)) return;
        for (const row of all(`${columns} WHERE t.courseId=? AND t.chapterId=? AND t.present=1`,cid,chapterId)) {
          if (row.pointDone!==0) change(row.id,'done');
        }
      });
    },
    observe(cid,chapterId,points) {
      transaction(()=>{
        const card=currentCard()??{id:'default',index:1,label:''};
        cardRecord(cid,chapterId,card,'visited');
        write(`UPDATE chapter_points SET present=0 WHERE courseId=? AND chapterId=? AND coalesce((SELECT cardId FROM card_points cp
          WHERE cp.courseId=chapter_points.courseId AND cp.chapterId=chapter_points.chapterId AND cp.pointId=chapter_points.id),'default')=?`,cid,chapterId,card.id);
        const time=now();
        for (const p of points) if (!p.resource) {
          write('INSERT OR REPLACE INTO chapter_points VALUES(?,?,?,?,?,?,?,?,1)',
            cid,chapterId,p.id,p.type,clean(p.title||p.type),p.done==null?null:Number(p.done),clean(p.evidence??''),time);
          write('INSERT OR REPLACE INTO card_points VALUES(?,?,?,?,?)',cid,chapterId,p.id,card.id,Number(!!p.assigned));
        }
        for (const row of all(`SELECT t.id,t.state,j.done FROM tasks t JOIN readings r ON t.id=r.taskId
          LEFT JOIN chapter_points j ON j.id=r.pointId AND j.courseId=t.courseId AND j.chapterId=t.chapterId AND j.present=1
          WHERE t.courseId=? AND t.chapterId=? AND t.present=1 AND r.pointId IS NOT NULL`,cid,chapterId)) {
          if (!belongs(row.id)) continue;
          if (row.done===1) change(row.id,'done');
          else if (row.state==='done') change(row.id,'review');
        }
      });
    },
    points:(cid,chapterId)=>all(`SELECT j.id,j.type,j.title,j.done,j.evidence,j.observedAt,cp.cardId,cp.required,
      (SELECT t.id FROM readings r JOIN tasks t ON t.id=r.taskId WHERE r.pointId=j.id AND t.present=1
        AND t.courseId=j.courseId AND t.chapterId=j.chapterId LIMIT 1) taskId FROM chapter_points j
      LEFT JOIN card_points cp ON cp.courseId=j.courseId AND cp.chapterId=j.chapterId AND cp.pointId=j.id
      LEFT JOIN chapter_cards cc ON cc.id=cp.cardId AND cc.courseId=j.courseId AND cc.chapterId=j.chapterId
      WHERE j.courseId=? AND j.chapterId=? AND j.present=1 ORDER BY cc.position,j.rowid`,cid,chapterId)
      .map(p=>({...p,required:!!p.required,done:p.done==null?null:!!p.done})),
    reading(id,snapshot) {
      transaction(()=>{
        const time=now();
        write(`INSERT INTO readings(taskId,snapshot,updatedAt) VALUES(?,?,?) ON CONFLICT(taskId)
          DO UPDATE SET snapshot=excluded.snapshot,updatedAt=excluded.updatedAt`,id,JSON.stringify({...snapshot,updatedAt:time}),time);
        if (snapshot.atEnd && ['pending','retry','paused'].includes(get('SELECT state FROM tasks WHERE id=?',id)?.state)) change(id,'unconfirmed');
      });
    },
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
    registerCourse:c=>transaction(()=>course(c)),
    registerCourses:rows=>transaction(()=>rows.forEach(course)),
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
    checkpoints:previous=>all(`SELECT t.courseId courseKey,t.chapterId,t.type,p.mediaId,p.duration,p.currentTime,p.ended,
      (SELECT cardId FROM card_tasks WHERE taskId=t.id) cardId
      FROM checkpoints p JOIN tasks t ON t.id=p.taskId WHERE p.runId=? AND t.present=1 AND t.state<>'done'
      ORDER BY p.updatedAt`,previous).map(p=>({...p,ended:!!p.ended})),
  };
}
