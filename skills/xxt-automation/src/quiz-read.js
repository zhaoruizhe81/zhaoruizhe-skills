import { createHash } from 'node:crypto';
import { inspect } from './catalog.js';
import { scan, identity, quizFingerprint } from './quiz.js';
import { readQuestion } from './work-questions.js';

const digest = value => createHash('sha256').update(JSON.stringify(value)).digest('hex');

// 有的章节把任务 ID 放在父级 iframe，实际题页只有 about:srcdoc 或通用作答地址。
async function hostInfo(frame) {
  const ids = [];
  for (let current = frame; current.parentFrame(); current = current.parentFrame()) {
    const element = await current.frameElement();
    try {
      const host = await element.evaluate(el => {
        const ids = [];
        for (const key of ['quiz','work','job','workanswer']) {
          const attr = [`data-${key}-id`,`data-${key}id`,`${key}id`];
          const node = el.closest(attr.map(name => `[${name}]`).join(','));
          const value = attr.map(name => node?.getAttribute(name)).find(Boolean);
          if (value) ids.push([key,value]);
        }
        if (!ids.length && (el.id || el.name)) ids.push(['iframe',el.id || el.name]);
        return { ids, blocked:!!el.closest('.exam,[data-task-type=exam]') || /考试|(?<!不)限时|倒计时/.test(el.title) };
      });
      if (host.blocked) return host;
      const [,path,params] = identity(current.url());
      const keys = params.filter(([key]) => /^(?:work|workanswer|job|quiz)id$/.test(key));
      if (keys.length) ids.push(keys);
      else if (host.ids.length) ids.push(host.ids);
      else if (/\/(?:quiz|work)\/\d+(?:\/|$)/i.test(path)) ids.push(path);
    } finally { await element.dispose(); }
  }
  return { ids };
}

export async function checkQuizzes(page) {
  const frames = await inspect(page, scan);
  const restricted = new Set(frames.filter(f => f.data.restricted).map(f => f.frame));
  const result = [];
  let blocked = frames.some(f => f.data.blocked);
  for (const {frame,data} of frames) {
    if (!data.groups.length) continue;
    let parent = frame;
    while (parent && !restricted.has(parent)) parent = parent.parentFrame();
    if (parent) continue;
    const host = await hostInfo(frame);
    if (host.blocked) { blocked = true; continue; }
    for (const [index, group] of data.groups.entries()) {
      if (group.blocked) continue;
      const rows = data.details.flatMap((info,i) => info.group === index ? [{info,question:data.questions[i]}] : []);
      const ids = [...host.ids, ...group.ids];
      result.push({frame, data, group, rows, key:ids.length ? digest(ids) : null});
    }
  }
  return {result, blocked};
}

async function extract({frame, data, rows, group}) {
  const questions = [], issues = [], subNumbers = new Map();
  if (group.expected && group.expected !== rows.length) issues.push(`页面标注 ${group.expected} 题，实际读取 ${rows.length} 题`);
  if (group.ambiguous || group.failed) issues.push('提交状态待核对');
  for (const {info,question} of rows) {
    const q = {...question, number:questions.length + 1};
    questions.push(q);
    const issue = message => issues.push(`第 ${q.number} 题${message}`);
    if (info.capture !== info.index) {
      q.passage = info.passage;
      q.subNumber = (subNumbers.get(info.capture) || 0) + 1;
      subNumbers.set(info.capture,q.subNumber);
      if (!q.passage && !q.visual) issue('缺少阅读材料');
    }
    if (info.kind) q.type = info.kind;
    if (info.body || ['fill','short-answer'].includes(q.type)) q.text = info.body;
    if (q.type === 'word-fill') {
      const detail = await frame.locator(data.selector).nth(info.index).evaluate(readQuestion, q.number - 1);
      q.stem = detail.stem || '';
      q.wordBank = detail.wordBank || [];
      q.blanks = detail.blanks || [];
      q.options = q.wordBank.map(({label,text}) => ({key:label,text}));
      q.text = [info.title, q.stem].filter(Boolean).join('\n');
      if (detail.missing || !q.wordBank.length) issue('选词填空题干、词库或空位缺失');
    } else if (q.type === 'fill') {
      const slots = q.text.match(/_{2,}|【空\d+】|[（(]\s*[)）]/g)?.length || 0;
      q.blanks = Array.from({length:info.fields || slots}, (_,i) => ({number:i+1}));
      if (!q.blanks.length || (slots && info.fields && slots !== info.fields)) issue('填空数量待核对');
    } else if (q.type === 'unsupported') issue('题型暂未识别');
    else if (q.type !== 'short-answer') {
      const keys = q.options.map(o => o.key);
      if (info.mismatch || keys.length < 2 || keys.length > 26 || new Set(keys).size !== keys.length ||
          (q.type === 'judgment' && keys.length !== 2) || (q.type !== 'multiple' && q.selected.length > 1) ||
          q.options.some(o => !/^[A-Z]$/.test(o.key) || !o.text && !q.visual)) issue('选项缺失或标识冲突');
    }
    if (!q.text && !q.visual) issue('缺少题干');
    if (info.pending) issue('图片尚未加载');
  }
  return {questions, issues, submitted:group.submitted, verified:false};
}

export async function readQuizzes(page, {result}) {
  const counts = new Map(), occurrences = new Map();
  for (const {key} of result) counts.set(key, (counts.get(key) || 0) + 1);
  for (const item of result) {
    const {data,rows,key} = item;
    const quiz = await extract(item);
    const details = rows.map(({info}) => info);
    const fingerprint = quizId => quizFingerprint(page.url(),data.url,quiz.questions,details,quizId);
    quiz.quizId = 'quiz';
    if (result.length > 1) {
      if (key && counts.get(key) === 1) quiz.quizId = key;
      else {
        // 同文同标识时只用序号隔离缓存，绝不把序号当作可复用的草稿标识。
        const fallback = digest([key,fingerprint()]);
        const n = (occurrences.get(fallback) || 0) + 1;
        occurrences.set(fallback,n);
        quiz.quizId = digest([fallback,n]);
        quiz.issues.push('多份测验缺少唯一稳定标识，请人工核对');
      }
    }
    quiz.fingerprint = fingerprint(quiz.quizId);
    quiz.complete = !quiz.issues.length;
    if (item.group.title) quiz.title = item.group.title;
    item.quiz = quiz;
  }
  return result;
}
