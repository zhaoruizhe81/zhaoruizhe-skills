import { learning,queues } from './learning.js';
import { clean } from './store.js';
import { active,key } from './runner.js';

const reasons={
  verification:['页面要求本人验证','本人在可见浏览器完成验证'],
  exam:['考试或限时任务','本人打开平台核对'],external:['外部任务','本人查看外部页面'],
  quiz:['存在章节测验','检查测验缓存或采集缺题'],homework:['独立作业或章节作业','核对题目和截止时间'],
  discussion:['存在讨论','准备讨论草稿，核对后由本人发布'],experiment:['实验或实训','核对实验说明和交付文件'],
  pdf:['PDF 课件','下载并提取课件'],ppt:['演示课件','下载并提取课件'],article:['图文阅读','提取正文并阅读'],
  frame_error:['内嵌页面在读取时切换','空闲时重读原章'],read_error:['页面读取失败','重新核对页面结构'],
  media_error:['媒体或网络异常','检查网络后重试原章'],unfinished_media:['媒体仍有未播部分','从原章核对播放器和断点'],
  playing:['当前正在播放','等待播放结束'],media:['存在音视频','按目录播放'],
  unconfirmed:['平台尚未确认','回查平台，避免重复提交'],zero:['目录显示零标记且没有完成图标','按需核对，不自动播放'],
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

function describe(row,legacy,live) {
  const {type,queue,state,currentTime,ended}=row;
  let reason=type;
  if (state==='failed' || legacy?.state==='failed' && type==='unknown') reason=legacy?.reason??'read_error';
  else if (['unconfirmed','review','drafted','blocked'].includes(state)) reason=state;
  else if (queue==='playback') reason=live && state==='running'?'playing':ended?'unconfirmed':currentTime?'unfinished_media':'media';
  else if (type==='unknown') reason=legacy?.reason??(row.points===0?'zero':'unknown');
  if (!Object.hasOwn(reasons,reason)) reason='unknown';
  const [reasonText,nextAction]=reasons[reason];
  const retryable=['media_error','frame_error','read_error','unfinished_media','media'].includes(reason) &&
    row.points!==0 && !['exam','verification','external'].includes(type) && ![3,4].includes(row.errorCode);
  return {...row,reason,reasonText,nextAction,retryable,requiresHuman:['blocked','exam','external','verification'].includes(reason),
    evidence:{source:row.source??(row.id?'index':'queue'),points:row.points??null,errorCode:row.errorCode??null,
      ...(queue==='playback' && {currentTime:currentTime??null,duration:row.duration??null,ended:!!ended})},
    confidence:reason==='unknown'?'low':row.source==='catalog'||!row.id?'medium':'high',legacyState:legacy?.state??null};
}

// A queue item describes a chapter. The index may hold several distinct activities in it.
export function diagnose(task,index,opts={}) {
  if (opts.type && !Object.hasOwn(queues,opts.type)) throw Object.assign(new Error('未知任务类型'),{code:'ARGS'});
  const live=active(task), queue=task?.queue??[], ids=new Set(queue.map(key));
  const catalog=index?.summary().courses??[], known=new Map(catalog.map(c=>[c.id,c]));
  const all=index?.tasks()??[];
  const errors=task?.run?index?.runErrors(task.run)??[]:[];
  for (const r of all) if (r.state==='running' && !(live && task.state==='running' && task.courseKey===r.courseId &&
    task.chapterId===r.chapterId && task.media?.playing && (!task.heartbeatAt || Date.now()-Date.parse(task.heartbeatAt)<=20000))) r.state='paused';
  const grouped=Map.groupBy(all.filter(r=>r.chapterId),r=>group(r.courseId,r.chapterId));
  const seen=new Set(), rows=[], courses=[];
  const points=Map.groupBy((task?.checkpoints??[task?.checkpoint]).filter(Boolean),p=>group(p.courseKey,p.chapterId));
  for (const c of queue) {
    const courseId=key(c),course=clean(c.name),result=task.results?.[courseId],current=known.get(courseId);
    const newer=current?.observedAt && current.observedAt>task.updatedAt;
    const useCatalog=newer || result?.total==null;
    const count=useCatalog && current?.observedAt?current:null;
    const items=Object.entries(result?.items??{});
    courses.push({courseId,course,completed:count?.completed??result?.done??null,total:count?.total??result?.total??null,
      zero:count?.zero??items.filter(([,r])=>r.state!=='done' && r.points===0).length,source:count?'index':'queue'});
    const error=errors.find(e=>e.courseId===courseId && e.code===result?.errorCode);
    const legacyFailure=result?.state==='error' && !items.some(([,r])=>r.state==='failed');
    const failedChapter=legacyFailure && error?.chapterId && result.items?.[error.chapterId] && result.items[error.chapterId].state!=='done'?error.chapterId:null;
    for (const [chapterId,raw] of items) {
      const entry=failedChapter===chapterId?{...raw,state:'failed',errorCode:result.errorCode,
        reason:/frame|document|框架/i.test(result.error)?'frame_error':'read_error'}:raw;
      const k=group(courseId,chapterId), indexed=grouped.get(k)??[];
      seen.add(k);
      if (newer && !indexed.some(r=>r.state!=='done')) continue;
      if (entry.state==='done') { if (newer) seen.delete(k); continue; }
      const base={id:null,courseId,course,chapterId,chapter:clean(entry.name),points:entry.points??null,state:entry.state};
      const children=indexed.filter(r=>r.state!=='done');
      const types=new Set(newer?[]:entry.types??[]);
      if (!newer && entry.state==='quiz') types.add('quiz');
      const remaining=[...children];
      for (const p of newer?[]:points.get(k)??[]) {
        const i=remaining.findIndex(r=>r.type===p.type && r.duration===p.duration && r.currentTime===p.currentTime);
        if (i>=0) { remaining.splice(i,1); continue; }
        children.push({...base,type:p.type,queue:'playback',currentTime:p.currentTime,duration:p.duration,ended:!!p.ended,
          state:p.ended?'unconfirmed':'paused'});
      }
      for (const type of types) if (queues[type] && !children.some(r=>r.type===type)) children.push({...base,type,queue:queues[type]});
      if (entry.state==='failed' && !children.some(r=>r.state==='failed')) {
        const placeholder=children.findIndex(r=>r.type==='unknown');
        if (placeholder>=0) children[placeholder]={...children[placeholder],state:'failed'};
        else children.push({...base,type:'unknown',queue:'manual'});
      }
      if (!children.length) children.push({...base,type:'unknown',queue:'manual'});
      for (const row of children) {
        if (row.type==='unknown' && row.source==='catalog' && children.length>1 && row.state!=='failed') continue;
        rows.push(describe({...row,errorCode:entry.errorCode??null},entry,live));
      }
    }
    if (legacyFailure && !failedChapter) {
      const reason=/frame|document|框架/i.test(result.error)?'frame_error':'read_error';
      rows.push(describe({id:null,courseId,course,chapterId:null,type:'unknown',queue:'manual',state:'failed',errorCode:result.errorCode},
        {state:'failed',reason},false));
    }
  }
  for (const c of catalog) if (!ids.has(c.id)) courses.push({courseId:c.id,course:c.name,completed:c.observedAt?c.completed:null,total:c.observedAt?c.total:null,zero:c.zero,source:'index'});
  for (const row of all) if (row.state!=='done' && !seen.has(group(row.courseId,row.chapterId))) rows.push(describe(row,null,live));
  const filtered=rows.filter(r=>(!opts.course || r.courseId===opts.course) && (!opts.type || r.type===opts.type) &&
    (!opts.manual || r.legacyState==='manual' || r.requiresHuman || r.reason==='unknown' && r.source!=='catalog') &&
    (!opts.failed || r.state==='failed' || r.legacyState==='failed'));
  const knownCourses=courses.filter(r=>r.total!=null),sum=field=>knownCourses.reduce((s,c)=>s+c[field],0);
  const total=sum('total'),completed=sum('completed');
  const processed=all.filter(r=>['done','drafted','review','unconfirmed'].includes(r.state) || r.ended).length;
  const coverage={chapters:{completed,total,rate:total?completed/total:null,zero:sum('zero'),unknownCourses:courses.length-knownCourses.length},
    tasks:{processed,total:all.length,rate:all.length?processed/all.length:null},taskPointRate:null};
  return {runId:task?.run??null,active:live,indexed:!!index,courses,coverage,count:filtered.length,
    chapters:new Set(filtered.filter(r=>r.chapterId).map(r=>group(r.courseId,r.chapterId))).size,
    byReason:tally(filtered,'reason'),byQueue:tally(filtered,'queue'),tasks:filtered};
}

export function retryPlan(task,report,opts={}) {
  const selected=new Map((task?.queue??[]).map(c=>[key(c),new Set()]));
  const blocked=new Set(report.tasks.filter(r=>['exam','verification','external'].includes(r.type) || [3,4].includes(r.errorCode))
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
