import {inspect} from './catalog.js';
import {diagnose} from './diagnose.js';
import {key} from './runner.js';

const metrics=['chapters','taskPoints','progress','score','passScore'];
const validId=id=>typeof id==='string' && /^\d+:\d+$/.test(id);
const rate=(done,total)=>total && done!=null?done/total:null;
function fail(message,code='ARGS') { throw Object.assign(new Error(message),{code}); }

function fields(value,allowed) {
  if (!value || typeof value!=='object' || Array.isArray(value) || Object.keys(value).some(k=>!allowed.includes(k)))
    fail(`审计证据应为 JSON 对象，允许字段 ${allowed.join('、')}`);
}

function counts(value) {
  if (value==null) return null;
  fields(value,['completed','total']);
  const {completed=null,total=null}=value;
  if (!Object.keys(value).length || [completed,total].some(n=>n!==null && (!Number.isSafeInteger(n) || n<0)) ||
      total!==null && completed>total) fail('核对审计证据中的完成数和总数');
  return completed===null && total===null?null:{completed,total};
}

function evidenceRow(row) {
  fields(row,['courseId',...metrics,'requirements','conflicts']);
  const {courseId,progress=null,score=null,passScore=null,requirements=null,conflicts=[]}=row;
  if (!validId(courseId)) fail('审计证据需指定课程和班级 ID');
  for (const [field,n] of Object.entries({progress,score,passScore})) {
    const max=field==='progress'?1:100;
    if (n!==null && (!Number.isFinite(n) || n<0 || n>max)) fail(`${field} 应为 0 至 ${max} 的数值`);
  }
  if (requirements!==null && (!Array.isArray(requirements) || requirements.some(s=>typeof s!=='string' || !s.trim() || s.length>500)))
    fail('成绩要求应为非空文字组成的数组，每项最多 500 字');
  if (!Array.isArray(conflicts) || conflicts.some(k=>!metrics.includes(k) || row[k]!=null) || new Set(conflicts).size!==conflicts.length)
    fail('冲突字段应唯一且对应的统计值应为空');
  return {courseId,chapters:counts(row.chapters),taskPoints:counts(row.taskPoints),progress,score,passScore,requirements,conflicts};
}

function evidenceMap(input,courses) {
  const map=new Map();
  if (input===undefined) return map;
  let rows=[input];
  if (input && Object.hasOwn(input,'courses')) {
    fields(input,['courses']);
    if (!Array.isArray(input.courses)) fail('审计证据的 courses 应为数组');
    rows=input.courses;
  }
  const ids=new Set(courses.map(c=>c.courseId));
  for (const raw of rows) {
    const row=evidenceRow(raw);
    if (!ids.has(row.courseId) || map.has(row.courseId)) fail('审计证据的课程与班级不在本次范围内或重复');
    map.set(row.courseId,row);
  }
  return map;
}

function pointCounts(points) {
  const total=points.length,completed=points.filter(p=>p.done===true).length,pending=points.filter(p=>p.done===false).length;
  return {scope:'observed',total,completed,pending,unknown:total-completed-pending,rate:rate(completed,total)};
}

function courseAudit(c,task,index,tasks,platform) {
  const {courseId,course,completed,total,source}=c;
  const gaps=[],conflicts=[],unknown=[];
  const chapters={source,completed,total,zero:total==null?null:c.zero,rate:rate(completed,total)};
  if (total==null || completed==null) unknown.push({code:'catalog'});

  const items=task?.results?.[courseId]?.items??{};
  const rows=source==='queue'?Object.entries(items).map(([id,r])=>({id,done:r.state==='done',points:r.points})):
    index?.chapterRows?.(courseId)??[...new Set(tasks.map(t=>t.chapterId).filter(Boolean))].map(id=>({id,done:false}));
  if (completed!=null && completed<total) gaps.push({code:'chapters_pending',count:total-completed,
    chapterIds:rows.filter(r=>!r.done).map(r=>r.id)});
  if (total!=null && rows.length!==total) unknown.push({code:'chapter_details',observed:rows.length,total});
  const observed=[],required=[];
  for (const row of rows) {
    const chapterId=row.id,points=index?.points?.(courseId,chapterId)??[];
    const scan=index?.scanState?.(courseId,chapterId);
    if (!scan?.complete) unknown.push({code:!row.done && row.points===0?'zero_marker':'inventory',chapterId,
      state:scan?.state??'unscanned'});
    if (row.done && scan?.pendingSheets && scan.state!=='stale') conflicts.push({code:'chapter_quiz',chapterId,count:scan.pendingSheets});
    for (const p of points) {
      const location={chapterId,cardId:p.cardId??null,pointId:p.id};
      observed.push(p);
      if (p.evidence==='conflict') conflicts.push({code:'point_markers',...location});
      if (!p.required) continue;
      required.push(p);
      if (row.done && p.done===false) conflicts.push({code:'chapter_point',...location});
      if (!row.done && p.done===false) gaps.push({code:'point_pending',...location});
      if (p.done==null) unknown.push({code:'point_state',...location});
    }
  }
  for (const t of tasks) {
    if (t.workId) gaps.push({code:'work_pending',workId:t.workId,id:t.id,state:t.state});
    if (t.cardId && ['restricted_card','card_empty','card_unstable'].includes(t.reason))
      unknown.push({code:t.reason,chapterId:t.chapterId,cardId:t.cardId});
  }
  const local=pointCounts(required);
  const {chapters:remote,taskPoints,score,passScore,requirements}=platform;
  for (const field of platform.conflicts) conflicts.push({code:'platform_values',field});
  for (const field of metrics) if (platform[field]==null || ['chapters','taskPoints'].includes(field) &&
      (platform[field].total==null || platform[field].completed==null)) unknown.push({code:'platform_missing',field});
  for (const field of ['completed','total']) {
    if (remote?.[field]!=null && chapters[field]!=null && remote[field]!==chapters[field])
      conflicts.push({code:'chapter_count',field,local:chapters[field],platform:remote[field]});
  }
  for (const [field,value] of [['chapters',remote],['taskPoints',taskPoints]]) {
    if (value?.total!=null && value.completed!=null && value.completed<value.total)
      gaps.push({code:'platform_pending',field,count:value.total-value.completed});
  }
  // 已观察必修点只给出下界。目录数字和媒体片段数都不能补齐平台分母。
  if (taskPoints?.total!=null && taskPoints.total>local.total)
    gaps.push({code:'points_unobserved',count:taskPoints.total-local.total});
  if (taskPoints && (taskPoints.total!=null && local.total>taskPoints.total ||
      taskPoints.completed!=null && local.completed>taskPoints.completed ||
      taskPoints.total!=null && taskPoints.completed!=null && local.pending>taskPoints.total-taskPoints.completed))
    conflicts.push({code:'point_count',local,platform:taskPoints});
  if (platform.progress!=null && platform.progress<1) gaps.push({code:'progress_incomplete',progress:platform.progress});
  const meetsPassScore=score==null || passScore==null?null:score>=passScore;
  const grade={score,passScore,meetsPassScore,requirements};
  if (meetsPassScore===false) gaps.push({code:'below_pass_score',shortfall:Number((passScore-score).toFixed(10))});
  if (requirements==null) unknown.push({code:'grade_requirements'});
  else if (requirements.length) unknown.push({code:'requirements_review'});
  return {courseId,course,chapters,observedPoints:pointCounts(observed),required:local,platform,
    taskPointRate:rate(taskPoints?.completed,taskPoints?.total),grade,gaps,conflicts,unknown};
}

export function audit(task,index,opts={}) {
  const report=diagnose(task,index);
  const selected=report.courses.filter(c=>opts.course===undefined || c.courseId===opts.course);
  if (opts.course!==undefined && (!validId(opts.course) || !selected.length)) fail('未找到匹配的课程与班级');
  const evidence=evidenceMap(opts.evidence,selected);
  const tasks=Map.groupBy(report.tasks,t=>t.courseId);
  const courses=selected.map(c=>courseAudit(c,task,index,tasks.get(c.courseId)??[],
    evidence.get(c.courseId)??evidenceRow({courseId:c.courseId})));
  const summary={gaps:0,conflicts:0,unknown:0};
  for (const c of courses) for (const k of Object.keys(summary)) summary[k]+=c[k].length;
  return {runId:report.runId,active:report.active,indexed:report.indexed,count:courses.length,courses,summary};
}

// 在目录页内读可见行。限制在个人统计标签和明确的课程级规则，排除章节标题、作答和编辑区。
function statsLines() {
  const visible=globalThis.__xxtVisible;
  const rows=new Set(),walker=document.createTreeWalker(document.body??document,NodeFilter.SHOW_TEXT);
  const skip='.chapter_item,.catalog_name,.questionLi,.mark_name,.course-name,.courseName,article,textarea,pre,code,[contenteditable],template,script,style,[aria-hidden=true],[data-userid],[data-studentid],[data-uid]';
  const keys=['courseid','clazzid','classid','cpi'];
  const attrs=keys.flatMap(k=>[k,'data-'+k,'data-'+k.replace(/id$/,'-id')]);
  const nested=attrs.map(attr=>`[${attr}]`).join(',');
  for (let node; (node=walker.nextNode());) {
    const el=node.parentElement;
    if (!el || !/我|本人|个人|及格|合格|成绩|考核/.test(node.data) || el.closest(skip) || !visible(el)) continue;
    const row=el.closest('p,li,tr,div,section,header,main,body');
    if (row && visible(row)) rows.add(row);
  }
  const lines=[];
  for (const row of rows) {
    if (row.childElementCount>20 || row.querySelector(skip) || row.innerText.length>500) continue;
    // innerText 仍会包含 opacity:0 的数字，也可能把相邻不同课程的文本拼到一起。
    if ([...row.querySelectorAll('*')].some(el=>el.textContent.trim() && !visible(el))) continue;
    const ids=[];
    const scope=[...row.querySelectorAll(nested)];
    for (let p=row;p;p=p.parentElement) scope.push(p);
    for (const p of scope) for (const attr of attrs) {
      if (p.hasAttribute(attr)) ids.push([attr.replace(/^data-/,'').replace('-',''),p.getAttribute(attr)]);
    }
    for (const text of row.innerText.split('\n')) lines.push({text:text.trim(),ids});
  }
  return lines;
}

function frameScope(url,course) {
  const parsed=URL.parse(url);
  if (!parsed || parsed.protocol!=='https:' || !/(^|\.)chaoxing\.com$/i.test(parsed.hostname)) return 'untrusted';
  const ids=[...parsed.searchParams].map(([k,v])=>[k.toLowerCase(),v]);
  if (ids.some(([k])=>['userid','studentid','uid','workid','examid','knowledgeid'].includes(k))) return 'untrusted';
  if (mismatch(ids,course)) return 'mismatch';
  return ids.some(([k])=>k==='courseid') && ids.some(([k])=>k==='clazzid'||k==='classid')?'match':'unknown';
}

function mismatch(ids,{cid,clz,cpi}) {
  return ids.some(([k,v])=>k==='courseid' && v!==cid || ['classid','clazzid'].includes(k) && v!==clz || k==='cpi' && cpi && v!==cpi);
}

function parseLines(courseId,lines) {
  const row={courseId,conflicts:[]},requirements=new Set();
  function record(field,value) {
    if (row.conflicts.includes(field)) return;
    if (row[field]!==undefined && JSON.stringify(row[field])!==JSON.stringify(value)) {
      row.conflicts.push(field);
      row[field]=null;
    } else row[field]=value;
  }
  for (const text of lines) {
    const s=text.replace(/\s+/g,'').replace(/：/g,':').replace(/％/g,'%');
    const self=s.replace(/^(?:我的|本人(?:的)?|个人(?:的)?)/,'');
    if (self!==s) {
      const pair=self.match(/^(?:已完成)?(章节|任务点)(?:完成情况|完成数|进度|完成)?:?(\d+)\/(\d+)(?:个|章)?$/);
      if (pair) {
        const completed=Number(pair[2]),total=Number(pair[3]);
        if (Number.isSafeInteger(total) && completed<=total) record(pair[1]==='章节'?'chapters':'taskPoints',{completed,total});
      }
      const progress=self.match(/^(?:课程学习进度|学习进度|课程进度|课程完成率):?(\d+(?:\.\d+)?)%$/);
      if (progress && Number(progress[1])<=100) record('progress',Number(progress[1])/100);
      const score=self.match(/^(?:课程总成绩|课程成绩|综合成绩|总评成绩|总成绩):?(\d+(?:\.\d+)?)(?:分|\/100)?$/);
      if (score && Number(score[1])<=100) record('score',Number(score[1]));
    }
    const threshold=s.match(/^(?:本?课程|总评)(?:总?成绩)?(?:及格线|合格线|及格分数):?(\d+(?:\.\d+)?)(?:分|\/100)?$/);
    if (threshold && Number(threshold[1])<=100) record('passScore',Number(threshold[1]));
    const rule=text.match(/^\s*(?:本?课程)?(?:成绩要求|考核要求|成绩构成|课程及格要求)\s*[:：]\s*(.+)$/);
    if (rule && rule[1].trim() && !/https?:\/\//i.test(rule[1])) requirements.add(rule[1].trim());
  }
  if (requirements.size) row.requirements=[...requirements];
  return evidenceRow(row);
}

export async function inspectStats(page,course) {
  if (!course || !validId(key(course))) fail('核对课程和班级 ID');
  const target={cid:String(course.cid),clz:String(course.clz),cpi:URL.parse(course.url)?.searchParams.get('cpi')};
  const frames=await inspect(page,statsLines);
  const root=frameScope(page.url(),target);
  if (root==='mismatch') fail('当前页面与目标课程或班级不符','STRUCTURE');
  const lines=[];
  for (const {frame,data} of frames) {
    if (frameScope(frame.url(),target)!=='match') continue;
    let parent=frame.parentFrame();
    while (parent && ['unknown','match'].includes(frameScope(parent.url(),target))) parent=parent.parentFrame();
    if (parent) continue;
    for (const {text,ids} of data) if (!mismatch(ids,target)) lines.push(text);
  }
  return parseLines(key(course),lines);
}
