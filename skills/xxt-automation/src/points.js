import { createHash } from 'node:crypto';
import { scopedKey } from './card-context.js';
import { readFrames } from './detection.js';

export const mediaSelector = 'video,audio:not(#auditionAudio):not(#audio1_html5_white)';
const questionMedia = '.TiMu,.questionLi,.mark_name,.mark_title,.Zy_TItle,.question-title,.questionTitle,' +
  '.audition,[data-audition=true],[data-preview=true]';
export const audioExcluded = `${questionMedia},` +
  '.quiz,.quiz-container,.quizContainer,.homework,.exam,[data-type=quiz],[data-task-type=quiz],' +
  '[hidden],[aria-hidden=true],[inert],nav,aside,.catalog,.catalog_list';

export function taskPoints(points) {
  return points.filter(p => !p.resource);
}

// 在一个文档内按宿主元素关联子框架。相同 URL、跨域和 srcdoc 都无需写入页面标记。
function snapshot({ hosts, mediaSelector, audioExcluded, questionMedia }) {
  const excluded = 'nav,aside,footer,[role=navigation],[role=complementary],.sidebar,.sideBar,#sidebar,.menu,' +
    '.catalog,.catalog_list,.catalog_name,.catalog_state,.chapter_item,.courseName,.course-name,' +
    '[hidden],[aria-hidden=true],[inert],template,noscript,pre,code,[contenteditable=true],.mark_name,.mark_title';
  const visible = el => {
    if (el.closest(excluded) || !el.checkVisibility({ opacityProperty:true, visibilityProperty:true })) return false;
    const { width, height } = el.getBoundingClientRect();
    // 无原生 controls 的音频由外部按钮控制，宿主可能没有内容高度。
    return width > 0 && (height > 0 || el.matches('.ans-attach-ct') && !!el.querySelector('audio:not([controls])'));
  };
  const all = (root, selector) => [...root.querySelectorAll(selector)].filter(visible);
  const badge = '.ans-job-icon,.ans-job-finished,.ans-job-unfinished,.ans-job-not-finished';
  const container = '.ans-attach-ct';
  const roots = `${container},${badge}`;
  // 与 lesson.js 一致，先对整个文档编号，再按可见性和最近的任务容器筛选。
  const media = [...document.querySelectorAll(mediaSelector)];
  const available = el => el.localName === 'audio' ? !el.closest(audioExcluded) &&
    !el.closest(excluded) && (!el.controls || visible(el)) : visible(el);
  const classify = hint => {
    if (/\bpptx?\b|powerpoint|幻灯片/i.test(hint)) return 'ppt';
    if (/\b(?:pdf|docx?|document|insertdoc)\b/i.test(hint)) return 'pdf';
    if (/\b(?:insertvideo|video|mp4)\b|视频/i.test(hint)) return 'video';
    if (/\b(?:insertaudio|audio|mp3)\b|音频/i.test(hint)) return 'audio';
    if (/\b(?:exam|testpaper)\b|考试/i.test(hint)) return 'exam';
    if (/\b(?:work|quiz|doHomeWorkNew)\b|测验/i.test(hint)) return 'quiz';
    if (/\b(?:insertbbs|discussion)\b|讨论/i.test(hint)) return 'discussion';
    if (/\b(?:interactive|interaction|vote|survey|questionnaire)\b/i.test(hint)) return 'interaction';
    if (/\b(?:insertlink|external)\b|外链/i.test(hint)) return 'external';
    if (/\b(?:article|read|text)\b|图文/i.test(hint)) return 'article';
    if (/\bhomework\b/i.test(hint)) return 'homework';
    if (/\bexperiment\b/i.test(hint)) return 'experiment';
  };
  const clean = value => typeof value === 'string' ? value
    .replace(/(?:https?:)?\/\/\S+|\S*[?#]\S*|(?:data|blob|javascript):\S+/gi, '')
    .replace(/(?:_?jobid|objectid|access_token|token|sign(?:ature)?|sig|enc|auth(?:orization)?|cookie|sessionid|password|cpi|签名)\s*[:：=].*/gi, '')
    .replace(/\s+/g, ' ').trim().slice(0, 180) : '';
  function parse(value) {
    if (typeof value !== 'string') return value;
    const raw = value.trim();
    try { return JSON.parse(raw.startsWith('%') ? decodeURIComponent(raw) : raw); }
    catch { return null; }
  }
  function bool(value) {
    if (!['boolean','number','string'].includes(typeof value)) return null;
    const text = String(value).trim();
    return /^(true|1)$/i.test(text) ? true : /^(false|0)$/i.test(text) ? false : null;
  }
  // 同一任务的 jobid 和 property._jobid 可能不同，只在各自的字段内比较。
  const keys = ['jobs','originals','objects'];
  function identifiers(parts) {
    const ids = { nonTask:parts.some(p => p.nonTask), task:parts.some(p => p.task) };
    for (const key of keys) ids[key] = [...new Set(parts.flatMap(p => p[key]))];
    return ids;
  }
  function fieldsOf() {
    const fields = new Map(), ids = identifiers([]);
    function set(key, value) {
      if (!['string','number','boolean'].includes(typeof value) || !String(value).trim()) return;
      const name = key.toLowerCase().replace(/^data-/, '').replace(/-/g, '');
      const text = String(value).trim();
      if (name === 'job' || name === 'isjob') {
        if (bool(text) === false) ids.nonTask = true;
        if (bool(text) === true) ids.task = true;
      }
      if (name === 'jobid' || name === '_jobid' || name === 'objectid') {
        if (typeof value === 'boolean' || typeof value === 'number' && !Number.isSafeInteger(value)) {
          ids.nonTask = true;
          return;
        }
        ids[name === 'jobid' ? 'jobs' : name === '_jobid' ? 'originals' : 'objects'].push(text);
      }
      fields.set(name.replace(/_/g, ''), text);
    }
    return { fields, ids, set };
  }
  function metadata(el) {
    const { fields, ids, set } = fieldsOf();
    const src = el.getAttribute('src') || el.dataset.src;
    const url = src ? URL.parse(src, document.baseURI) || URL.parse(src, 'https://lesson.invalid/') : null;
    for (const name of ['data','property','data-property']) {
      const data = parse(el.getAttribute(name));
      if (!data || typeof data !== 'object') continue;
      for (const source of [parse(data.property),data]) {
        for (const [key, value] of Object.entries(source || {})) set(key, value);
      }
    }
    for (const attr of el.attributes) if (attr.name !== 'data') set(attr.name, attr.value);
    const hostJob = ids.jobs[0];
    for (const [key, value] of url?.searchParams || []) if (/^_?(job|object)id$/i.test(key)) set(key, value);
    const title = clean(fields.get('title') || fields.get('filename') || fields.get('name') || fields.get('arialabel'));
    const type = classify([fields.get('tasktype'), fields.get('type'), fields.get('module'), fields.get('filetype')].join(' ')) ||
      classify(url?.pathname || '') || classify(el.getAttribute('class') || '') || classify(title);
    const states = [];
    if (el.matches('.ans-job-finished')) states.push([true, 'ans-job-finished']);
    if (el.matches('.ans-job-unfinished,.ans-job-not-finished')) states.push([false, 'ans-job-unfinished']);
    for (const key of ['ispassed','passed','isfinished','finished','done','completed','jobfinished','jobstatus','status']) {
      const value = fields.get(key);
      if (!value || key.endsWith('status') && /^\d+$/.test(value)) continue;
      if (/^(true|1|finished|done|completed|passed|已完成)$/i.test(value)) states.push([true, key]);
      if (/^(false|0|unfinished|incomplete|pending|未完成)$/i.test(value)) states.push([false, key]);
    }
    if (el.matches(badge)) {
      for (const label of [el.title, el.getAttribute('aria-label')]) {
        const value = label?.replace(/[\s:：]/g, '');
        if (/^(任务点)?(已完成|未完成)$/.test(value)) states.push([value.endsWith('已完成'), 'ans-job-icon']);
      }
    }
    const statusLabel = el.matches(badge) && /^(任务点)?(已完成|未完成)?$/.test(title.replace(/[\s:：]/g, ''));
    return { ...ids, hostJob, task:ids.task || el.matches(badge), title:statusLabel ? '' : title, type, states };
  }

  // 初始化数据只在当前卡片内匹配，不跨文档搜索，也不展开链接、签名或调用访问器。
  const own = (obj, key) => obj == null ? undefined : Object.getOwnPropertyDescriptor(obj, key)?.value;
  function attachment(item, source) {
    const { ids, set } = fieldsOf();
    const states = [];
    const pending = own(item, 'job');
    for (const part of [item, parse(own(item, 'property'))]) {
      if (!part || typeof part !== 'object') continue;
      for (const key of ['isJob','jobid','jobId','_jobid','_jobId','objectid','objectId']) set(key, own(part, key));
      if (part !== item || source === 'mArg') set('job', own(part, 'job'));
      for (const key of ['isPassed','isFinished','isCompleted','jobFinished']) {
        const done = bool(own(part, key));
        if (done !== null) states.push([done, `${source}.${key}`]);
      }
    }
    const job = own(item,'jobid') ?? own(item,'jobId');
    const type = own(item,'type');
    return { ...identifiers([ids]), states, pending, job:typeof job === 'string' || typeof job === 'number' ? String(job).trim() : '',
      type:typeof type === 'string' ? classify(type) : undefined };
  }
  function matchAttachments(rows, source, setting) {
    const list = own(setting, 'attachments');
    if (!Array.isArray(list)) return;
    const items = list.map(item => attachment(item, source));
    const eligible = item => !item.nonTask && keys.every(key => item[key].length <= 1);
    for (const row of rows) {
      if (!eligible(row)) continue;
      const key = keys.find(key => row[key].length);
      const matches = item => item[key].includes(row[key][0]);
      if (rows.filter(matches).length !== 1) continue;
      const candidates = items.filter(matches);
      if (candidates.length !== 1 || !eligible(candidates[0])) continue;
      const item = candidates[0];
      if (keys.some(k => row[k].length && item[k].length && row[k][0] !== item[k][0])) continue;
      // 弱标识匹配不能复用已有强标识归属的附件。
      const stronger = keys.slice(0, keys.indexOf(key));
      if (stronger.some(k => item[k].length && (rows.some(r => r[k].includes(item[k][0])) ||
          items.some(other => other !== item && other[k].includes(item[k][0]))))) continue;
      const docs = ['pdf','ppt'];
      if (item.type && row.type && item.type !== row.type && !(docs.includes(row.type) && docs.includes(item.type))) continue;
      // 普通素材也可能有 _jobid 和 isPassed=false。受控卡片中须区分素材编号与任务编号。
      if (source==='mArg' && (item.task || item.jobs.length)) row.initialTask=true;
      if (source==='AttachmentSetting' && !row.initialTask && !row.jobs.length && !row.task && !item.jobs.length && !item.task &&
          item.pending==null && row.originals.length && row.objects.length && item.originals.length && item.objects.length) {
        row.resource=true;
        row.states=row.states.filter(([,name])=>!name.startsWith('mArg.'));
        continue;
      }
      row.states.push(...item.states);
      // 受控卡片上的 job 表示是否仍待做，限宿主自己的 jobid，不用 URL、_jobid 或 objectid 推断。
      if (source !== 'AttachmentSetting' || !item.job || item.job !== row.hostJob || typeof item.pending !== 'boolean') continue;
      const type = row.type || item.type;
      if (docs.includes(type) || ['video','audio'].includes(type) && (item.pending || row.task || item.task)) {
        row.states.push([!item.pending, 'AttachmentSetting.job']);
      }
    }
  }
  function cardStates(rows) {
    if (!rows.length || location.protocol !== 'https:' || !/^mooc\d*(?:-\d+)?\.chaoxing\.com$/i.test(location.host)) return;
    matchAttachments(rows, 'mArg', own(window, 'mArg'));
    const setting = own(window, 'AttachmentSetting');
    const defaults = own(setting, 'defaults');
    const clazz = own(defaults, 'clazzId');
    if (bool(own(setting, 'control')) !== true || !['string','number'].includes(typeof clazz) || !/^[1-9]\d*$/.test(clazz)) return;
    if ([setting,defaults].some(part => bool(own(part,'isTeacher')) || bool(own(part,'isPreview')) ||
        bool(own(part,'isStudent')) === false || own(part,'role') === 'teacher')) return;
    matchAttachments(rows, 'AttachmentSetting', setting);
  }

  const rows = [];
  for (const root of all(document, `${roots},iframe`)) {
    if (root.closest(questionMedia)) continue;
    if (!root.matches(container) && root.parentElement?.closest(roots)) continue;
    const owned = selector => all(root, selector).filter(el => (el.closest(container) || root) === root);
    const frames = root.matches('iframe') ? [root] : owned('iframe').filter(el => !el.closest(questionMedia));
    const icons = owned(badge);
    const questions = owned('.questionLi,.TiMu').length > 0;
    const slots = media.flatMap((el, index) => el.closest(container) === root && available(el) &&
      !(questions && el.localName === 'audio') ? [index] : []);
    const heading = owned('h1,h2,h3,h4,.ans-attach-title,.title')[0];
    const inlineType = media[slots[0]]?.localName || (questions ? 'quiz' :
      owned('article').length ? 'article' : undefined);
    // 多个宿主共用容器时，容器的完成状态无法指向其中某一项。
    for (const host of frames.length ? frames : [null]) {
      const parts = [...new Set([host, ...(frames.length <= 1 ? [root, ...icons] : [])].filter(Boolean))].map(metadata);
      const first = key => parts.find(part => part[key])?.[key];
      const ids = identifiers(parts);
      const job = ids.jobs[0] || ids.originals[0], object = ids.objects[0];
      const child = host ? hosts.indexOf(host) : -1;
      if (host && child < 0) throw new Error('页面文档已切换');
      const marked = root.matches(roots) || !!job || !!object;
      const label = first('title') || clean(heading?.innerText);
      const title = keys.some(key => ids[key].includes(label)) ? '' : label;
      const element = host?.id || root.id || media[slots[0]]?.id;
      const type=first('type') || inlineType || classify(title);
      rows.push({ child, marked, job, object, ...ids, hostJob:parts[0].hostJob, element, title, slots:frames.length <= 1 ? slots : [],
        type:questions && type==='audio' ? 'quiz' : type,
        states:parts.flatMap(part => part.states) });
    }
  }
  cardStates(rows.filter(row => row.job || row.object));
  const type = classify(location.pathname) || (all(document, '.questionLi,.TiMu').length ? 'quiz' :
    media.find(available)?.localName || (all(document, 'article').length ? 'article' :
      all(document, 'embed[type="application/pdf"]').length ? 'pdf' : undefined));
  return { rows, type, title:clean(document.title) };
}

async function readFrame(frame) {
  const children = frame.childFrames();
  const hosts = [];
  try {
    for (const child of children) hosts.push(await child.frameElement());
    return { frame, children, ...await frame.evaluate(snapshot, { hosts, mediaSelector, audioExcluded, questionMedia }) };
  } finally {
    await Promise.all(hosts.map(host => host.dispose()));
  }
}

export async function inspectPoints(page, signal) {
  const snapshots = await readFrames(page, readFrame, signal);
  const byFrame = new Map(snapshots.map(row => [row.frame, row]));
  const points = [];
  function visit(frame, owner) {
    const data = byFrame.get(frame);
    if (!data) return;
    if (owner) {
      owner.frames.add(frame);
      owner.type ||= data.type;
      owner.title ||= data.title;
    }
    const single = data.rows.filter(row => row.marked).length === 1;
    for (const row of data.rows) {
      const child = data.children[row.child];
      let point = owner;
      if (row.marked) {
        const same = owner && (row.job && owner.job ? row.job === owner.job :
          row.object && owner.object ? row.object === owner.object : single);
        if (!same) {
          point = { frames:new Set([child || frame]), inline:!child, states:[], mediaSlots:[] };
          points.push(point);
        }
        point.job ||= row.job;
        point.assigned ||= row.task || !!row.hostJob;
        point.resource ||= row.resource;
        point.object ||= row.object;
        point.element ||= row.element;
        point.title ||= row.title;
        point.type ||= row.type;
        point.mediaSlots.push(...row.slots.map(index => ({ frame, index })));
        point.states.push(...row.states);
      }
      if (child) visit(child, point);
    }
  }
  visit(page.mainFrame());
  const counts = new Map();
  const hasTasks=points.some(p=>p.assigned);
  // 混合卡片的素材不进入任务清单，但下游仍需区分它的预览框与未识别的文档。
  const resources=new WeakSet();
  const tasks=points.filter(p=>{
    if (!hasTasks || p.assigned || !p.resource) return true;
    if (!p.inline) for (const frame of p.frames) resources.add(frame);
    return false;
  });
  for (const p of tasks) for (const frame of p.frames) resources.delete(frame);
  const result=tasks.map(point => {
    const { job, object, element, type = 'unknown', title, states, mediaSlots } = point;
    const identity = JSON.stringify(job ? ['job',job] : object ? ['object',object] : element ? ['element',element] : [type,title]);
    const index = counts.get(identity) || 0;
    counts.set(identity, index + 1);
    const id = scopedKey(createHash('sha256').update(JSON.stringify([identity,index])).digest('hex'));
    // 只有当前完成图标可覆盖旧初始化表中的一致未完成，其他相反证据仍然冲突。
    const finished = states.some(([, key]) => key === 'ans-job-finished');
    const explicit = states.some(([,key]) => /^(?:(?:mArg|AttachmentSetting)\.)?isPassed$/i.test(key));
    const preferred = explicit ? states.filter(([,key]) => key !== 'AttachmentSetting.job') : states;
    const initial = key => key.startsWith('mArg.') || key.startsWith('AttachmentSetting.');
    const stale = finished && !preferred.some(([value,key]) => value && initial(key));
    const current = stale ? preferred.filter(([,key]) => !initial(key)) : preferred;
    const conflict = current.some(([value]) => value !== current[0][0]);
    const done = conflict ? null : current[0]?.[0] ?? null;
    const evidence = conflict ? 'conflict' : finished ? 'ans-job-finished' : current[0]?.[1] || 'unknown';
    const frames = [...point.frames];
    // Frame 仅供当前页按对象身份匹配，持久化和日志均不应展开浏览器对象。
    return Object.defineProperties({ id, type, title:title || type, done, evidence }, {
      assigned:{ value:!!point.assigned },
      ...(point.resource && !point.assigned && { resource:{ value:true } }),
      frame:{ value:frames[0] }, frames:{ value:frames }, inline:{ value:point.inline }, mediaSlots:{ value:mediaSlots },
    });
  });
  return Object.defineProperty(result,'resourceFrames',{value:resources});
}
