import { createHash } from 'node:crypto';
import { setTimeout as sleep } from 'node:timers/promises';
import { inspect } from './catalog.js';

const fail = (message, code = 'MANUAL') => { throw Object.assign(new Error(message), { code }); };

// 同一解析器负责快照与定位。点击前重新比较快照，避免按旧序号操作替换后的题目。
function scan(action) {
  const visible = globalThis.__xxtVisible;
  const all = (root, selector) => [...root.querySelectorAll(selector)].filter(visible);
  const clean = s => (s || '').replace(/\s+/g, ' ').trim();
  const selector = '.TiMu,.questionLi';
  const roots = all(document, selector).filter(el => !all(el, selector).length);
  const lines = [];
  const walker = document.createTreeWalker(document.body || document, NodeFilter.SHOW_TEXT);
  for (let node; (node = walker.nextNode());) {
    const el = node.parentElement;
    if (!node.data.trim() || !el || el.closest(selector + ',button,a,[role=button],script,style,.chapter_item,.catalog_name,nav') || !visible(el)) continue;
    lines.push(...node.data.split('\n').map(clean));
  }
  const blocked = /\/exam|\/testpaper/i.test(location.pathname) ||
    [document.title, ...lines].some(s => /倒计时|剩余时间|剩余答题|(?<!不)限时|答题时长|考试时间|正在考试/.test(s) ||
      (roots.length ? /考试/.test(s) : /^(?:期末|期中|在线|课程)考试$/.test(s))) ||
    !!all(document, '#timer,.countdown,#countDown,.timer,[data-countdown]').length;
  const submitted = lines.some(s => /^(?:章节测验|测验|作业|答案|试卷)?(?:已提交|提交成功|已交卷?|已批阅|已完成批阅)[！!。]?$/.test(s));
  const failed = lines.some(s => /提交失败|提交出错|提交异常|提交超时/.test(s));
  const buttons = all(document, 'button,a,input[type=button],input[type=submit],[role=button],.submitBtn,#submitWork')
    .filter(el => !el.closest(selector) && /^(?:确认)?提交(?:作业|答案|测验)?$/.test(clean(el.innerText || el.value)));
  const disabled = el => !!el.closest(':disabled,[disabled],[aria-disabled=true],.disabled,[inert]');
  const canSubmit = buttons.length === 1 && !disabled(buttons[0]);
  let uncertain = false;
  const targets = [];
  const questions = roots.map((root, i) => {
    const title = all(root, '.Zy_TItle,.Zy_TItle_p,.mark_name,.questionTitle,.question-title,.title,h3,h4,legend')[0];
    const native = 'input[type=radio],input[type=checkbox]';
    const custom = '[role=radio],[role=checkbox],.Zy_ulTop li,.Zy_ulBottom li,.answerList li,.mark_letter,.option,.answerOption,li[data-key]';
    const visual = root.matches('.font-cxsecret') || !!root.querySelector('.font-cxsecret');
    const items = all(root, 'ul.Zy_ulTop > li');
    const inputs = [...root.querySelectorAll(native)].filter(el => visible(el) || [...el.labels].some(visible));
    const choices = inputs.length ? inputs : items.length ? items : all(root, custom).filter(el => !all(el, custom).length);
    const rows = choices.map(el => {
      const row = el.closest('li,.option,.answerOption');
      return row && row !== root && root.contains(row) ? row : el.labels?.[0] || el;
    });
    const text = clean(title?.innerText || root.innerText.split('\n').filter(line =>
      !rows.some(row => clean(line) === clean(row.innerText))).join(' '));
    const hint = title ? text : clean(root.innerText);
    const multiple = /多选|多项选择/.test(hint) || choices[0]?.matches('input[type=checkbox],[role=checkbox]');
    const type = /判断题/.test(hint) ? 'judgment' : multiple ? 'multiple' : 'single';
    if (!text || choices.length < 2 || choices.length > 26 || (items.length && items.length !== choices.length) ||
        all(root, 'textarea,select,input:not([type=hidden],[type=radio],[type=checkbox]),img,canvas').length ||
        (multiple && /单选题|判断题/.test(hint)) || (type === 'judgment' && choices.length !== 2)) uncertain = true;
    const selected = [];
    targets.push([]);
    const options = choices.map((el, j) => {
      const row = rows[j];
      const label = [...(el.labels || [])].find(visible);
      const target = visible(el) ? el : label;
      const marker = clean(row.querySelector('.num_option')?.innerText).replace(/[.．、:：)）]$/, '');
      const content = clean(row.querySelector('a.after')?.innerText);
      const raw = content || clean(row.innerText || label?.innerText || el.getAttribute('aria-label') || el.nextSibling?.textContent);
      const prefix = content ? null : raw.match(/^([A-Z])(?:[.．、:：)）]\s*|\s+|$)/);
      const key = el.dataset.key || row.dataset.key || marker || prefix?.[1] || (/^[A-Z]$/.test(el.value) ? el.value : String.fromCharCode(65 + j));
      const option = clean(raw.slice(prefix?.[0].length || 0)) || raw;
      const role = el.getAttribute('role');
      const aria = el.getAttribute('aria-checked');
      if (!target || disabled(el) || disabled(target) || !option || !/^[A-Z]$/.test(key) ||
          (marker && key !== marker) || (prefix && key !== prefix[1]) || (inputs.length && el.type !== (multiple ? 'checkbox' : 'radio')) ||
          (role && role !== (multiple ? 'checkbox' : 'radio')) || (aria !== null && !['true','false'].includes(aria)) ||
          (!inputs.length && !role && !/多选|单选|判断|单项选择|多项选择/.test(hint)) ||
          el.closest('a,button:not([type=button]),[type=submit]')) uncertain = true;
      const active = '.selected,.checked,.active,.on,.cur,.current';
      if (inputs.length ? el.checked : aria !== null ? aria === 'true' :
          row.matches(active) || all(row, active).length || row.querySelector('span.check_answer,span.check_answer_dx')) selected.push(key);
      targets[i].push(target);
      return { key, text: option };
    });
    if (new Set(options.map(o => o.key)).size !== options.length || (!multiple && selected.length > 1)) uncertain = true;
    return { number: i + 1, text, type, options, selected, visual };
  });
  const data = { questions, blocked, submitted, failed, uncertain, canSubmit, url: location.href };
  if (!action) return data;
  if (JSON.stringify(data) !== action.expected) return null;
  return action.submit ? buttons[0] : targets[action.i][action.j];
}

function identity(url) {
  const { origin, pathname, searchParams } = new URL(url);
  const ids = [...searchParams].map(([key, value]) => [key.toLowerCase(), value])
    .filter(([key]) => /^(?:courseid|clazzid|classid|chapterid|knowledgeid|workid|workanswerid|jobid|quizid)$/.test(key)).sort();
  return [origin, pathname, ids];
}

async function snapshot(page) {
  const frames = await inspect(page, scan);
  if (frames.some(f => f.data.blocked)) fail('考试或限时任务请手动处理');
  const quizzes = frames.filter(f => f.data.questions.length);
  if (quizzes.length !== 1) fail('未找到唯一可见的章节测验');
  const { frame, data } = quizzes[0];
  if (data.uncertain) fail('题目或选项控件不明确，请人工核对');
  const content = data.questions.map(({ selected, ...q }) => q);
  const fingerprint = createHash('sha256').update(JSON.stringify([identity(page.url()), identity(data.url), content])).digest('hex');
  return { frame, data, fingerprint };
}

async function click({ frame, data }, action) {
  const handle = await frame.evaluateHandle(scan, { ...action, expected: JSON.stringify(data) });
  try {
    const element = handle.asElement();
    if (!element) fail('测验内容已变化，请人工核对');
    await element.click({ timeout: 3000 });
  } finally { await handle.dispose(); }
}

export async function quiz(page, { answers, submit = false } = {}) {
  if (typeof submit !== 'boolean' || (submit && !answers)) fail('提交需要完整答案和明确提交标志', 'ARGS');
  let state = await snapshot(page);
  const { fingerprint, frame, data: { questions, submitted } } = state;
  if (answers === undefined) return { fingerprint, questions, submitted, verified: false };
  const check = () => {
    if (state.frame !== frame || state.fingerprint !== fingerprint || state.data.submitted || state.data.failed)
      fail('测验已提交、状态异常或内容变化，请人工核对');
    if (submit && !state.data.canSubmit) fail('未找到唯一可用的提交按钮');
  };
  check();
  if (answers?.fingerprint !== fingerprint || !Array.isArray(answers.answers) || answers.answers.length !== questions.length)
    fail('答案指纹或题数不匹配', 'ARGS');
  const wanted = questions.map(({ number, type, options }, i) => {
    const keys = answers.answers[i];
    if (!Array.isArray(keys) || !keys.length || (type !== 'multiple' && keys.length !== 1) ||
        options.filter(o => keys.includes(o.key)).length !== keys.length) fail(`第 ${number} 题答案不匹配`, 'ARGS');
    return options.map(o => keys.includes(o.key));
  });
  const expected = questions.map(q => q.options.map(o => q.selected.includes(o.key)));
  try {
    for (const [i, q] of questions.entries()) {
      for (const [j, value] of wanted[i].entries()) {
        if (expected[i][j] === value || (!value && q.type !== 'multiple')) continue;
        await click(state, { i, j });
        if (q.type !== 'multiple') expected[i].fill(false);
        expected[i][j] = value;
        state = await snapshot(page);
        check();
        if (state.data.questions.some((item, n) => item.options.some((o, k) => item.selected.includes(o.key) !== expected[n][k])))
          fail('选项回读不一致，请人工核对');
      }
    }
    if (submit) {
      await click(state, { submit: true });
      const end = Date.now() + 5000;
      while (true) {
        const frames = await inspect(page, scan);
        const current = frames.find(f => f.frame === frame)?.data;
        if (current?.failed || Date.now() >= end) fail('提交回执未确认，请人工核对，勿重复提交');
        if (current?.submitted) break;
        await sleep(100);
      }
    }
    return { fingerprint, questions: state.data.questions, submitted: submit, verified: true };
  } catch (e) {
    if (e.code === 'MANUAL' || e.code === 'AUTH' && !submit) throw e;
    fail('测验操作结果未确认，请人工核对，勿重复操作');
  }
}
