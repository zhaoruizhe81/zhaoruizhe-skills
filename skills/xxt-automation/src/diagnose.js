import { learning,queues } from './learning.js';
import { clean } from './store.js';
import { active,key } from './runner.js';

const reasons={
  verification:['页面要求本人验证','本人在可见浏览器完成验证'],
  exam:['考试或限时任务','本人打开平台核对'],external:['外部任务','本人查看外部页面'],
  quiz:['存在章节测验','检查测验缓存或采集缺题'],homework:['独立作业或章节作业','核对题目和截止时间'],
  discussion:['存在讨论','准备讨论草稿，核对后由本人发布'],experiment:['实验或实训','核对实验说明和交付文件'],
  interaction:['存在互动活动','由本人查看活动要求'],
  pdf:['PDF 课件','在线阅读并核实任务点'],ppt:['演示课件','在线翻页并核实任务点'],article:['图文阅读','在线阅读并核实任务点'],
  frame_error:['内嵌页面在读取时切换','空闲时重读原章'],read_error:['页面读取失败','重新核对页面结构'],
  media_error:['媒体或网络异常','检查网络后重试原章'],unfinished_media:['媒体仍有未播部分','从原章核对播放器和断点'],
  playing:['当前正在播放','等待播放结束'],media:['存在音视频','按目录播放'],
  media_state_unknown:['播放器任务标记不明确','重新查看同一章节的独立任务点'],
  restricted_card:['标签需要本人处理','由本人核对该标签的要求'],card_unstable:['标签切换未确认','空闲时用 points 重读，不按旧页面判断'],
  card_empty:['标签未显示内容','空闲时用 points 复查是否为空白页'],
  unbound_checkpoint:['旧断点尚未关联当前任务点','空闲时核对标签和任务点后再决定是否续播'],
  unconfirmed:['平台尚未确认','回查平台，避免重复提交'],zero:['零标记章节尚无扫描记录','空闲时用 points 核对章节内容'],
  zero_unscanned:['零标记章节尚未扫描','空闲时用 points 核对章节内容'],
  zero_stale:['零标记章节的扫描记录已过期','重新扫描当前章节'],
  zero_failed:['零标记章节扫描失败','检查失败原因后重新扫描'],
  zero_partial:['零标记章节扫描不完整','检查遗漏的标签并重新扫描'],
  zero_unknown:['零标记章节的任务性质未知','复核章节内容和任务点标记'],
  zero_empty:['已完整扫描，未发现任务','保留目录未完成状态'],
  zero_resources:['已完整扫描，仅发现参考资料','资料可按需查看'],
  zero_tasks:['已发现任务，目录仍未确认完成','核对各任务点的完成标记'],
  zero_pending:['零标记章节存在待办','核对具体任务及其必修标记'],
  scan_conflict:['扫描结果与任务标记不一致','复核章节内容和单项任务标记'],
  chapter_conflict:['目录已完成，单项仍显示待办','重新核对该任务点的独立标记'],
  unknown:['尚未识别具体任务','空闲时重新读取章节'],review:['内容或答案待复核','核对指纹和草稿'],
  blocked:['当前条件不允许继续','本人核对限制或截止时间'],drafted:['已保存本地草稿','复核草稿及来源'],
};
const group=(cid,id)=>`${cid}/${id}`;
const tally=(rows,field)=>Object.fromEntries(Object.entries(Object.groupBy(rows,r=>r[field])).map(([k,v])=>[k,v.length]));
export function offline(db,fn) {
  const owner=db.read('session')?.account;
  let index;
  if (owner) {
    try { index=learning(db,owner,{readOnly:true}); }
    catch(e) { if (e.message!=='本地尚未建立任务库') throw e; }
  }
  try { return fn(index,owner); } finally { index?.close(); }
}

function inventory(task,index,courses,selected) {
  const chapters=new Map(),rows=[];
  let missing=0,missingZero=0;
  for (const {courseId,course,total,zero,source} of courses) {
    const items=task?.results?.[courseId]?.items??{};
    const scans=index?.scanRows?.(courseId)??index?.chapterRows?.(courseId)??[];
    const byId=new Map(scans.map(r=>[String(r.id),r]));
    const ids=source==='index' && scans.length?[...byId.keys()]:Object.keys(items);
    const inScope=selected(courseId);
    let zeros=0;
    for (const id of ids) {
      const scan=byId.get(id),item=items[id];
      const queued=source==='queue' || !scan;
      const points=queued && item.points!==undefined?item.points:scan?.points??null;
      const done=queued?item.state==='done':!!scan.done;
      let state=scan?.state??'unscanned';
      if (queued && scan && state!=='unscanned' && (points!==scan.points || done!==!!scan.done)) state='stale';
      if (queued && state==='unscanned') {
        if (item.state==='failed') state='failed';
        else if (item.cards?.some(c=>c.state==='suspended')) state='partial';
      }
      const complete=scan?.complete===true && ['empty','resources','tasks'].includes(state);
      if (!complete && ['empty','resources'].includes(state)) state='unknown';
      const row={...scan,id,courseId,course,name:scan?.name??item?.name,points,done,state,complete,
        recorded:!!scan?.state,indexed:!!scan};
      chapters.set(group(courseId,id),row);
      if (!done && points===0) zeros++;
      if (inScope) rows.push(row);
    }
    // Old snapshots sometimes retain only the catalog totals. Missing details prove no inspection.
    if (inScope) {
      missing+=Math.max(0,(total??0)-ids.length);
      missingZero+=Math.max(0,(zero??0)-zeros);
    }
  }
  function counts(list,gap) {
    const total=list.length+gap,inspected=list.filter(r=>r.complete).length,byState=tally(list,'state');
    if (gap) byState.unscanned=(byState.unscanned??0)+gap;
    return {total,inspected,rate:total?inspected/total:null,byState};
  }
  return {chapters,inventory:counts(rows,missing),zeroInventory:counts(rows.filter(r=>!r.done && r.points===0),missingZero)};
}

const accessible=r=>!r.unbound && (!r.cardStatus || r.cardStatus==='visited');
const explicitPoint=r=>r.required===true && !!r.pointId &&
  typeof r.pointDone==='boolean' && r.pointEvidence!=='conflict';
const requiredMedia=r=>['audio','video'].includes(r.type) && explicitPoint(r);
const closedQuiz=r=>r.expired===true || r.submitted===true || ['submitted','expired'].includes(r.stage);
const executableTypes=new Set(['audio','video','pdf','ppt','article']);
const noTasks=scan=>scan?.complete && ['empty','resources'].includes(scan.state);

// A green check may replace the zero marker without invalidating the scan.
function referenceOnly(row,scan) {
  return noTasks(scan) && !scan.conflict &&
    !scan.requiredPending && !scan.pendingSheets && !row.required && row.pointEvidence!=='conflict' &&
    (!row.pointId || row.required===false && row.pointDone!=null) && !(scan.done && row.pointDone===false);
}

function describe(row,legacy,live,mixed=false,scan) {
  const {type,queue,state,currentTime,ended}=row;
  const zero=row.points===0;
  const reference=executableTypes.has(type) && referenceOnly(row,scan);
  const uncertain=queue==='playback' && !ended && !reference && (zero && (!requiredMedia(row) || !accessible(row) || row.pointDone===true) ||
    row.pointDone==null && (mixed || row.pointEvidence==='conflict' || legacy?.reason==='media_state_unknown'));
  let reason=type;
  if (scan?.done && (type==='quiz'?!row.pendingAnswer:row.pointDone===false)) reason='chapter_conflict';
  else if (state==='failed' || legacy?.state==='failed' && type==='unknown') {
    // The chapter may now be waiting for a quiz while an earlier segment still has a distinct failure.
    reason=['frame_error','media_error','read_error'].includes(legacy?.reason)?legacy.reason:
      queue==='playback'?'media_error':'read_error';
  }
  else if (['unconfirmed','review','drafted','blocked'].includes(state)) reason=state;
  else if (reference && accessible(row) && state!=='running') reason=`zero_${scan.state}`;
  else if (executableTypes.has(type) && noTasks(scan) && !reference && !row.required) reason='scan_conflict';
  else if (queue==='playback') reason=live && state==='running'?'playing':
    row.unbound?'unbound_checkpoint':
    uncertain?'media_state_unknown':
    ended?'unconfirmed':currentTime?'unfinished_media':'media';
  else if (type==='unknown') {
    reason=legacy?.reason??'unknown';
    if (zero && ['unknown','zero','pending'].includes(reason)) {
      const status=scan?.state??'unscanned';
      reason=noTasks(scan) && !referenceOnly(row,scan)?'scan_conflict':
        status==='restricted'?'restricted_card':status==='tasks' && scan.requiredPending?'zero_pending':
        status==='unscanned' && !scan?.recorded?'zero':`zero_${status}`;
    }
  }
  if (!Object.hasOwn(reasons,reason)) reason='unknown';
  const [reasonText,nextAction]=reasons[reason];
  const retryable=accessible(row) && !reference && !uncertain && !ended && ['media_error','frame_error','read_error','unfinished_media','media'].includes(reason) &&
    (!zero || requiredMedia(row) && row.pointDone===false) && !['exam','verification','external','interaction'].includes(type) && ![3,4].includes(row.errorCode);
  const requiresHuman=type==='interaction'||['blocked','exam','external','verification','restricted_card'].includes(reason);
  const action=requiresHuman?'human':reason==='playing'?'monitor':retryable?'retry':
    uncertain || row.unbound || ['media_state_unknown','unbound_checkpoint','card_unstable','card_empty','unknown','unconfirmed','chapter_conflict','scan_conflict'].includes(reason)?'verify':
    ['zero_empty','zero_resources'].includes(reason)?'optional':zero && type==='unknown'?'verify':queue==='agent'?'agent':'inspect';
  const advice=action!=='verify'?nextAction:row.unbound?reasons.unbound_checkpoint[1]:uncertain?reasons.media_state_unknown[1]:nextAction;
  return {...row,reason,reasonText,nextAction:advice,action,retryable,requiresHuman,
    evidence:{source:row.source??(row.id?'index':'queue'),points:row.points??null,errorCode:row.errorCode??null,
      ...((zero || reference || reason==='scan_conflict') && {scanState:scan?.state??'unscanned',complete:scan?.complete===true,observedAt:scan?.observedAt??null,
        types:scan?.types??[],requiredPending:scan?.requiredPending??null}),
      ...(row.pointId && {pointId:row.pointId,done:row.pointDone,basis:row.pointEvidence,required:row.required??null}),
      ...(queue==='playback' && {currentTime:currentTime??null,duration:row.duration??null,ended:!!ended})},
    confidence:['unknown','media_state_unknown','unbound_checkpoint','card_unstable','card_empty'].includes(reason) ||
      zero && type==='unknown' && !scan?.complete?'low':row.source==='catalog'||!row.id?'medium':'high',legacyState:legacy?.state??null};
}

// A queue item describes a chapter. The index may hold several distinct activities in it.
export function diagnose(task,index,opts={}) {
  if (opts.type && !Object.hasOwn(queues,opts.type)) throw Object.assign(new Error('未知任务类型'),{code:'ARGS'});
  const live=active(task), queue=task?.queue??[], ids=new Set(queue.map(key));
  const catalog=index?.summary().courses??[], known=new Map(catalog.map(c=>[c.id,c]));
  const scope=opts.course?[opts.course]:ids.size?[...ids]:undefined;
  const selected=cid=>!scope || (opts.course?cid===opts.course:ids.has(cid));
  const newerCatalog=c=>c?.observedAt && (!task.updatedAt || c.observedAt>task.updatedAt);
  const courses=queue.map(c=>{
    const courseId=key(c),result=task.results?.[courseId],current=known.get(courseId);
    const count=current?.observedAt && (newerCatalog(current) || result?.total==null)?current:null;
    return {courseId,course:clean(c.name),completed:count?.completed??result?.done??null,total:count?.total??result?.total??null,
      zero:count?.zero??Object.values(result?.items??{}).filter(r=>r.state!=='done' && r.points===0).length,source:count?'index':'queue'};
  });
  for (const c of catalog) if (!ids.has(c.id)) courses.push({courseId:c.id,course:c.name,completed:c.observedAt?c.completed:null,total:c.observedAt?c.total:null,zero:c.zero,source:'index'});
  const {chapters,...inventories}=inventory(task,index,opts.course?courses.filter(c=>selected(c.courseId)):courses,selected);
  const indexedTasks=index?.tasks()??[];
  // The pending view checks each cached sheet for deadlines and receipts, even when the queue still says quiz.
  const pendingQuizzes=new Set(indexedTasks.some(t=>t.type==='quiz')?
    index.tasks({type:'quiz',pending:true}).map(t=>t.id):[]);
  const all=indexedTasks.filter(t=>!t.archived).map(t=>{
    const scan=chapters.get(group(t.courseId,t.chapterId));
    const pending=t.type==='quiz' && t.pendingAnswer && t.state==='done';
    return {...t,points:scan?scan.points:t.points,state:pending?'pending':t.state};
  });
  const archived=new Set(indexedTasks.filter(t=>t.archived && t.queue==='playback').map(t=>group(t.courseId,t.chapterId)+':'+t.type));
  const errors=task?.run?index?.runErrors?.(task.run)??[]:[];
  for (const r of all) if (r.state==='running' && !(live && task.state==='running' && task.courseKey===r.courseId &&
    task.chapterId===r.chapterId && task.media?.playing && (!task.heartbeatAt || Date.now()-Date.parse(task.heartbeatAt)<=20000))) r.state='paused';
  const grouped=Map.groupBy(all.filter(r=>r.chapterId),r=>group(r.courseId,r.chapterId));
  const mixed=new Set();
  for (const [k,siblings] of grouped) {
    if (new Set(siblings.map(r=>r.pointId).filter(Boolean)).size>1) mixed.add(k);
    if (siblings.some(r=>r.cardId && r.cardId!=='default')) for (const r of siblings) {
      if (r.queue==='playback' && (!r.cardId || r.cardId==='default')) r.unbound=true;
    }
  }
  const seen=new Set(), rows=[];
  function append(row,entry) {
    const k=group(row.courseId,row.chapterId);
    const scan=chapters.get(k);
    if (row.type==='quiz' && (closedQuiz(row) || row.id && !pendingQuizzes.has(row.id))) return;
    if (scan?.done && row.type!=='quiz' && row.pointDone!==false) return;
    rows.push(describe(row,entry,live,mixed.has(k),scan));
  }
  const skipped=Map.groupBy(index?.skippedCards?.()??[],r=>group(r.courseId,r.chapterId));
  function appendSkipped(k,entry) {
    const pending=skipped.get(k)??[];
    skipped.delete(k);
    for (const {status,...card} of pending) {
      if (entry?.cards?.some(r=>r.state==='suspended' && r.id===card.cardId)) continue;
      const reason=status==='skipped:restricted'?'restricted_card':status==='skipped:empty'?'card_empty':'card_unstable';
      append({...card,id:null,type:'unknown',queue:'manual',state:'manual',source:'index'},{state:'manual',reason});
    }
    return pending.length;
  }
  const points=Map.groupBy((task?.checkpoints??[task?.checkpoint]).filter(p=>p && !index?.retired?.(p)),p=>group(p.courseKey,p.chapterId));
  for (const c of queue) {
    const courseId=key(c),course=clean(c.name),result=task.results?.[courseId],current=known.get(courseId);
    const newer=newerCatalog(current);
    const items=Object.entries(result?.items??{});
    const error=errors.find(e=>e.courseId===courseId && e.code===result?.errorCode);
    const legacyFailure=result?.state==='error' && !items.some(([,r])=>r.state==='failed');
    const failedChapter=legacyFailure && error?.chapterId && result.items?.[error.chapterId] && result.items[error.chapterId].state!=='done'?error.chapterId:null;
    for (const [chapterId,raw] of items) {
      const k=group(courseId,chapterId), indexed=grouped.get(k)??[];
      const scan=chapters.get(k);
      const refreshed=scan?.indexed && (newer || scan.observedAt>task.updatedAt && scan.state!=='stale');
      const entry=refreshed?{name:scan?.name??raw.name,points:scan?.points,state:scan?.done?'done':'pending'}:
        failedChapter===chapterId?{...raw,state:'failed',errorCode:result.errorCode,
          reason:/frame|document|框架/i.test(result.error)?'frame_error':'read_error'}:raw;
      seen.add(k);
      // A catalog check confirms the chapter, never an outstanding answer on an individual sheet.
      const base={id:null,courseId,course,chapterId,chapter:clean(entry.name),points:scan?scan.points:entry.points??null,state:entry.state};
      const children=indexed.filter(r=>r.state!=='done');
      const queueQuiz=!closedQuiz(raw) && !indexed.some(r=>r.type==='quiz');
      if (raw.pendingAnswer===true && queueQuiz) {
        children.push({...base,type:'quiz',queue:'agent',state:'pending',pendingAnswer:true});
      }
      if (scan?.done || entry.state==='done') {
        for (const r of children) if (r.type==='quiz' || r.pointDone===false && scan?.done) append(r,entry);
        continue;
      }
      const skippedCount=appendSkipped(k,entry);
      if (refreshed && !children.length) continue;
      const types=new Set(entry.types??[]);
      for (const type of types) if (archived.has(k+':'+type)) types.delete(type);
      const hasCards=indexed.some(r=>r.cardId && r.cardId!=='default') || entry.cards?.some(r=>r.id!=='default');
      if (hasCards) for (const r of indexed) if (r.queue==='playback' && (!r.cardId || r.cardId==='default')) r.unbound=true;
      for (const card of entry.cards??[]) if (card.state==='suspended') {
        append({...base,cardId:card.id,cardLabel:card.label,type:'unknown',queue:'manual'},
          {...entry,state:'manual',reason:card.reason});
      }
      if (entry.state==='quiz') types.add('quiz');
      if (!queueQuiz) types.delete('quiz');
      const remaining=[...children];
      for (const p of refreshed?[]:points.get(k)??[]) {
        const matches=r=>r.type===p.type && r.duration===p.duration && r.currentTime===p.currentTime && (!p.cardId || r.cardId===p.cardId);
        if (indexed.some(r=>r.pointDone===true && matches(r))) continue;
        const i=remaining.findIndex(matches);
        if (i>=0) { remaining.splice(i,1); continue; }
        children.push({...base,type:p.type,queue:'playback',cardId:p.cardId,unbound:hasCards && !p.cardId,currentTime:p.currentTime,duration:p.duration,ended:!!p.ended,
          state:p.ended?'unconfirmed':'paused'});
      }
      for (const type of types) if (queues[type] && !children.some(r=>r.type===type) && !indexed.some(r=>r.type===type && r.pointDone===true)) {
        if (queues[type]==='playback' && hasCards) continue;
        children.push({...base,type,queue:queues[type]});
      }
      if (entry.state==='failed' && !(entry.reason==='media_error' && archived.has(k+':audio')) && !children.some(r=>r.state==='failed')) {
        const placeholder=children.findIndex(r=>r.type==='unknown');
        if (placeholder>=0) children[placeholder]={...children[placeholder],state:'failed'};
        else children.push({...base,type:'unknown',queue:'manual'});
      }
      if (!children.length && !skippedCount && !entry.cards?.some(r=>r.state==='suspended')) children.push({...base,type:'unknown',queue:'manual'});
      for (const row of children) {
        if (row.type==='unknown' && row.source==='catalog' && children.length>1 && row.state!=='failed') continue;
        const card=entry.cards?.find(c=>c.id===row.cardId);
        const reason=card?.reason??entry.reason;
        append({...row,errorCode:entry.errorCode??row.errorCode??null},{...entry,reason:!queueQuiz && reason==='quiz'?null:reason});
      }
    }
    if (!newer && legacyFailure && !failedChapter) {
      const reason=/frame|document|框架/i.test(result.error)?'frame_error':'read_error';
      rows.push(describe({id:null,courseId,course,chapterId:null,type:'unknown',queue:'manual',state:'failed',errorCode:result.errorCode},
        {state:'failed',reason},false));
    }
  }
  for (const k of skipped.keys()) appendSkipped(k);
  for (const row of all) {
    const k=group(row.courseId,row.chapterId);
    if (row.state!=='done' && !seen.has(k)) append(row,null);
  }
  const represented=new Set(rows.map(r=>group(r.courseId,r.chapterId)));
  for (const [k,scan] of chapters) {
    if (scan.done || scan.points!==0 || represented.has(k)) continue;
    append({id:null,courseId:scan.courseId,course:scan.course,chapterId:scan.id,chapter:clean(scan.name),points:0,
      type:'unknown',queue:'manual',state:'manual',source:'catalog'},null);
  }
  const filtered=rows.filter(r=>(!opts.course || r.courseId===opts.course) && (!opts.type || r.type===opts.type) &&
    (!opts.manual || r.legacyState==='manual' || r.requiresHuman || r.reason==='unknown' && r.source!=='catalog') &&
    (!opts.failed || r.state==='failed' || r.legacyState==='failed' || r.reason==='zero_failed'));
  const scoped=courses.filter(c=>selected(c.courseId));
  const knownCourses=scoped.filter(r=>r.total!=null),sum=field=>knownCourses.reduce((s,c)=>s+c[field],0);
  const total=sum('total'),completed=sum('completed');
  const tasks=all.filter(r=>selected(r.courseId));
  const processed=tasks.filter(r=>['done','drafted','review','unconfirmed'].includes(r.state) || r.ended).length;
  const required=index?.requiredCounts?.(scope)??{total:0,completed:0,unknown:0};
  const executable=tasks.filter(t=>executableTypes.has(t.type) && accessible(t) && !referenceOnly(t,chapters.get(group(t.courseId,t.chapterId))) &&
    (t.points===0?explicitPoint(t):t.pointId?t.pointDone!=null:t.type==='article'||t.duration>0));
  const done=executable.filter(r=>r.state==='done').length;
  const coverage={...inventories,chapters:{completed,total,rate:total?completed/total:null,zero:sum('zero'),unknownCourses:scoped.length-knownCourses.length},
    required:{...required,scope:'observed',rate:required.total?required.completed/required.total:null},
    executable:{completed:done,total:executable.length,rate:executable.length?done/executable.length:null},
    tasks:{processed,total:tasks.length,rate:tasks.length?processed/tasks.length:null},
    observedPoints:index?.pointCounts?.(scope)??{total:0,completed:0,pending:0,unknown:0},taskPointRate:null};
  return {runId:task?.run??null,active:live,indexed:!!index,courses,coverage,count:filtered.length,
    chapters:new Set(filtered.filter(r=>r.chapterId).map(r=>group(r.courseId,r.chapterId))).size,
    byReason:tally(filtered,'reason'),byQueue:tally(filtered,'queue'),byAction:tally(filtered,'action'),tasks:filtered};
}

export function retryPlan(task,report,opts={}) {
  const selected=new Map((task?.queue??[]).map(c=>[key(c),new Set()]));
  const blocked=new Set(report.tasks.filter(r=>['exam','verification','external','interaction'].includes(r.type) || [3,4].includes(r.errorCode))
    .map(r=>group(r.courseId,r.chapterId)));
  for (const r of report.tasks) {
    if (!r.retryable || !r.chapterId || !selected.has(r.courseId) || blocked.has(group(r.courseId,r.chapterId))) continue;
    const failed=r.state==='failed' || r.legacyState==='failed';
    if (opts.failed && !failed || opts.media && r.queue!=='playback') continue;
    selected.get(r.courseId).add(r.chapterId);
  }
  const targets=Object.fromEntries([...selected].filter(([,set])=>set.size).map(([id,set])=>[id,[...set]]));
  return {sourceRun:report.runId,active:report.active,targets,count:Object.values(targets).flat().length};
}
