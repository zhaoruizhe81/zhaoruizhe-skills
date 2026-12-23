import { readQuestion } from './work-questions.js';

const choices = ['single','multiple','judgment'];
export const freeText = type => type === 'fill' || type === 'short-answer';
export const normalize = text => text.replace(/\r\n?/g, '\n');

export function validatePicks(q, picks) {
  if (!q || !Array.isArray(picks) || !picks.length ||
      !Array.from(picks).every(s => typeof s === 'string' && s.trim() && !s.includes('\0'))) return false;
  if (choices.includes(q.type)) {
    if (!Array.isArray(q.options) || (q.type !== 'multiple' && picks.length !== 1)) return false;
    const keys = new Set(q.options.map(o => o?.key));
    return keys.size === q.options.length && new Set(picks).size === picks.length && picks.every(k => keys.has(k));
  }
  if (q.type === 'short-answer') return picks.length === 1;
  if (!Array.isArray(q.blanks) || picks.length !== q.blanks.length) return false;
  if (q.type === 'fill') return true;
  if (q.type !== 'word-fill' || !Array.isArray(q.wordBank)) return false;
  const labels = new Set(q.wordBank.map(w => w?.label));
  return labels.size === q.wordBank.length && picks.every(k => labels.has(k));
}

export function selected(q) {
  return q.type === 'word-fill' ? q.blanks.map(b => b?.selected) : q.selected;
}

export function equalPicks(q, expected) {
  const actual = selected(q);
  if (!Array.isArray(actual) || actual.length !== expected.length) return false;
  return choices.includes(q.type) ? expected.every(key => actual.includes(key)) :
    expected.every((s, i) => actual[i] === (freeText(q.type) ? normalize(s) : s));
}

export function matchesAnswers(questions, answers) {
  return Array.isArray(questions) && questions.length > 0 && Array.isArray(answers) &&
    questions.length === answers.length && Array.from(questions).every((q, i) =>
      validatePicks(q, answers[i]) && equalPicks(q, answers[i]));
}

// 采集和在线填写共享题目结构与属性顺序，保持历史指纹。自由文本只在本次回查中可读。
export async function describeQuestion(frame, data, info, q, issue) {
  if (info.kind) q.type = info.kind;
  if (info.body || freeText(q.type)) q.text = info.body;
  if (freeText(q.type)) {
    Object.defineProperty(q, 'selected', {value:info.controls.map(c => c.value), enumerable:false});
  }
  if (q.type === 'fill') {
    const slots = q.text.match(/_{2,}|【空\d+】|[（(]\s*[)）]/g)?.length || 0;
    const count = info.blankRows || info.fields || slots;
    q.blanks = Array.from({length:count}, (_,i) => ({number:i+1}));
    if (!count || info.blankMismatch || (slots && slots !== count) || (info.fields && info.fields !== count)) issue('填空数量待核对');
  } else if (q.type === 'word-fill') {
    const detail = await frame.locator(data.selector).nth(info.index).evaluate(readQuestion, q.number - 1);
    q.stem = detail.stem || '';
    q.wordBank = detail.wordBank || [];
    q.blanks = detail.blanks || [];
    q.options = q.wordBank.map(({label,text}) => ({key:label,text}));
    q.text = [info.title, q.stem].filter(Boolean).join('\n');
    if (detail.missing || !q.wordBank.length) issue('选词填空题干、词库或空位缺失');
  }
}
