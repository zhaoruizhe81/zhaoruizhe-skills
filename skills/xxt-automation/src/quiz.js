import { createHash } from 'node:crypto';
import { setTimeout as sleep } from 'node:timers/promises';
import { inspect } from './catalog.js';

const fail = (message, code = 'MANUAL') => { throw Object.assign(new Error(message), { code }); };

// 同一解析器负责快照与定位。点击前重新比较快照，避免按旧序号操作替换后的题目。
export function scan(action) {
  const visible = globalThis.__xxtVisible;
  const all = (root, selector) => [...root.querySelectorAll(selector)].filter(visible);
  const clean = s => (s || '').replace(/\s+/g, ' ').trim();
  const parent = '.TiMu,.questionLi';
  const selector = parent + ',:is(.TiMu,.questionLi) :is(.subQuestion,.sub-question,.sub_question,.subQuestionLi,.reading-question,.smallQuestion,.small-question,[data-sub-question],.stem_answer)';
  const nodes = [...document.querySelectorAll(selector)];
  const shown = el => !el.closest('[hidden],template,[aria-hidden=true],nav,aside,.chapter_item,.catalog_name') &&
    el.checkVisibility({opacityProperty:true,visibilityProperty:true});
  const candidates = nodes.filter(el => {
    if (!shown(el) || !visible(el) && ![...el.querySelectorAll('img')].some(shown)) return false;
    if (!el.matches('.stem_answer')) return true;
    const owner = el.parentElement?.closest(parent);
    return owner && (/阅读理解|完形填空|材料题/.test(owner.innerText) || all(owner,'.stem_answer').length > 1);
  });
  const roots = candidates.filter(el => !candidates.some(child => child !== el && el.contains(child)));
  const container = 'form,.quiz,.exam,.quiz-container,.quizContainer,.quiz-block,.quizBlock,.quiz-item,.quizItem,' +
    '[data-quiz-id],[data-quizid],[data-work-id],[data-workid],[data-job-id],[data-jobid],[data-task-type=quiz],[data-type=quiz],[data-task-type=exam]';
  const scope = el => el.closest(container) || document.body;
  const scopes = [...new Set(roots.map(scope))];
  const lines = [], local = new Map(scopes.map(el => [el, []]));
  const walker = document.createTreeWalker(document.body || document, NodeFilter.SHOW_TEXT);
  for (let node; (node = walker.nextNode());) {
    const el = node.parentElement;
    if (!node.data.trim() || !el || el.closest(selector + ',button,a,[role=button],script,style,.chapter_item,.catalog_name,nav') || !visible(el)) continue;
    (local.get(scope(el)) || lines).push(...node.data.split('\n').map(clean));
  }
  const timed = s => /倒计时|剩余时间|剩余答题|(?<!不)限时|答题时长|考试时间|正在考试/.test(s) ||
    (roots.length ? /考试/.test(s) : /^(?:期末|期中|在线|课程)?考试$/.test(s));
  const timers = all(document, '#timer,.countdown,#countDown,.timer,[data-countdown]');
  const restricted = /\/exam|\/testpaper/i.test(location.pathname) || [document.title, ...lines].some(timed) ||
    timers.some(el => !local.has(scope(el)));
  const receipt = s => /^(?:章节测验|测验|作业|答案|试卷)?(?:已提交|提交成功|已交卷?|已批阅|已完成批阅)[！!。]?$/.test(s);
  const failure = s => /提交失败|提交出错|提交异常|提交超时/.test(s);
  const groups = scopes.map(el => {
    const own = local.get(el);
    const messages = scopes.length === 1 ? [...lines, ...own] : own;
    const ids = [];
    for (const key of ['quiz','work','job','workanswer']) {
      const source = el.closest(`[data-${key}-id],[data-${key}id],[${key}id]`);
      const value = source?.getAttribute(`data-${key}-id`) || source?.getAttribute(`data-${key}id`) || source?.getAttribute(`${key}id`) ||
        el.querySelector(`input[type=hidden][name="${key}id" i],input[type=hidden][id="${key}id" i]`)?.value;
      if (value) ids.push([key,value]);
    }
    if (!ids.length && el.id && el !== document.body) ids.push(['element',el.id]);
    const expected = el.dataset.questionCount || el.dataset.totalQuestions ||
      messages.join(' ').match(/(?:题量|总题数|题目数量)\s*[:：]?\s*(\d+)|共\s*(\d+)\s*(?:道|小)?题/)?.slice(1).find(Boolean);
    const heading = all(el,'h1,h2,h3,.quiz-title,.quizTitle,.work-title').find(node => !node.closest(parent));
    return { ids, title:clean(heading?.innerText), expected:Number(expected) || null,
      blocked:!!el.closest('.exam,[data-task-type=exam]') || own.some(timed) || timers.some(timer => scope(timer) === el),
      submitted:messages.some(receipt), failed:messages.some(failure), ambiguous:scopes.length > 1 && lines.some(receipt) };
  });
  const blocked = restricted || groups.some(g => g.blocked) || all(document,'iframe').some(el =>
    el.closest('.exam,[data-task-type=exam]') || /考试|(?<!不)限时|倒计时/.test(el.title));
  const submitted = lines.some(receipt) || groups.some(g => g.submitted);
  const failed = lines.some(failure) || groups.some(g => g.failed);
  const buttons = all(document, 'button,a,input[type=button],input[type=submit],[role=button],.submitBtn,#submitWork')
    .filter(el => !el.closest(selector) && /^(?:确认)?提交(?:作业|答案|测验)?$/.test(clean(el.innerText || el.value)));
  const disabled = el => !!el.closest(':disabled,[disabled],[aria-disabled=true],.disabled,[inert]');
  const canSubmit = buttons.length === 1 && !disabled(buttons[0]);
  let uncertain = groups.length > 1 || buttons.length > 1 || groups.some(g => g.expected && g.expected !== roots.length);
  const targets = [], details = [];
  // 阅读材料、填空及简答的正文可能在题型标题之外。忽略编辑器中的作答内容。
  function prose(root,exclude) {
    const parts = [];
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let node; (node = walker.nextNode());) {
      const el = node.parentElement;
      if (visible(el) && !el.closest('textarea,select,[contenteditable=true],.edui-toolbar,.edui-dialog') &&
          !exclude.some(other => other.contains(el))) parts.push(node.data);
    }
    return clean(parts.join(' '));
  }
  const questions = roots.map((root, i) => {
    const title = all(root, '.Zy_TItle,.Zy_TItle_p,.mark_name,.questionTitle,.question-title,.title,.stem_title,.stem_name,h3,h4,legend')[0];
    const outer = root.parentElement?.closest(parent);
    const passage = outer || root;
    const group = scopes.indexOf(scope(root));
    const native = 'input[type=radio],input[type=checkbox]';
    const custom = '[role=radio],[role=checkbox],.Zy_ulTop li,.Zy_ulBottom li,.answerList li,.mark_letter,.option,.answerOption,li[data-key]';
    const graphics = [...passage.querySelectorAll('img,canvas,svg,math,mjx-container,.MathJax,.katex,.formula,.mathquill-rendered-math,[data-latex],[data-formula]')].filter(shown);
    const pending = graphics.some(el => el.matches('img') && (!el.complete || !el.naturalWidth));
    const visual = !!passage.closest('.font-cxsecret') || [...passage.querySelectorAll('.font-cxsecret')].some(shown) ||
      /cxsecret/i.test(getComputedStyle(root).fontFamily) || graphics.length > 0;
    const items = all(root, 'ul.Zy_ulTop > li');
    const inputs = [...root.querySelectorAll(native)].filter(el => visible(el) || [...el.labels].some(visible));
    let choices = inputs.length ? inputs : items.length ? items : all(root, custom).filter(el => !all(el, custom).length);
    if (!choices.length) {
      choices = all(root,'.answerBg .answer_p,.stem_answer .answer_p,.mark_letter li');
      if (choices.length) uncertain = true;
    }
    const rows = choices.map(el => {
      const row = el.closest('li,.option,.answerOption');
      return row && row !== root && root.contains(row) ? row : el.labels?.[0] || el;
    });
    const text = clean(title?.innerText || root.innerText.split('\n').filter(line =>
      !rows.some(row => clean(line) === clean(row.innerText))).join(' '));
    const hint = title ? text : clean(root.innerText);
    const fields = all(root, 'textarea,select,input:not([type=hidden],[type=radio],[type=checkbox]),[contenteditable=true],iframe[id^=ueditor_]');
    const word = /选词填空/.test(hint) || all(root,'.fillBlanksChoose,.blanksBox').length > 0;
    const short = /简答题?|问答题|论述题/.test(hint);
    const fill = /填空/.test(hint) || fields.some(el => el.matches('input,select'));
    const other = /连线题|匹配题|排序题|配对题|阅读理解|完形填空|材料题|计算题|名词解释|翻译题|编程题|作文题/.test(hint);
    const kind = word ? 'word-fill' : other ? 'unsupported' : short ? 'short-answer' : fill ? 'fill' :
      fields.length ? 'short-answer' : !choices.length && !/多选|单选|判断|单项选择|多项选择/.test(hint) ? 'unsupported' : null;
    const multiple = /多选|多项选择/.test(hint) || choices[0]?.matches('input[type=checkbox],[role=checkbox]');
    const type = /判断题/.test(hint) ? 'judgment' : multiple ? 'multiple' : 'single';
    if (!text || choices.length < 2 || choices.length > 26 || (items.length && items.length !== choices.length) ||
        fields.length || pending || graphics.some(el => el.matches('canvas')) || kind || outer ||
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
    // 只读采集保留原始 DOM 下标，截图和选词解析直接定位到这一份的题目。
    const body = kind && kind !== 'word-fill' || outer ? prose(root,rows) : '';
    details.push({group, index:nodes.indexOf(root), capture:nodes.indexOf(passage), kind, fields:fields.length,
      passage:outer ? prose(outer,roots.filter(node => outer.contains(node))) : '', title:clean(title?.innerText), body,
      mismatch:!!items.length && items.length !== choices.length || multiple && /单选题|判断题/.test(hint),
      graphics:graphics.map(el => el.matches('img') ? el.currentSrc || el.dataset.src || el.dataset.original || el.src :
        el.matches('svg,math') ? el.outerHTML :
        el.dataset?.latex || el.dataset?.formula || el.getAttribute('aria-label') || el.textContent || el.tagName), pending});
    return { number: i + 1, text, type, options, selected, visual };
  });
  const data = { questions, blocked, submitted, failed, uncertain, canSubmit, url: location.href, groups, details, restricted, selector };
  if (!action) return data;
  if (JSON.stringify(data) !== action.expected) return null;
  return action.submit ? buttons[0] : targets[action.i][action.j];
}

export function identity(url) {
  const { origin, pathname, searchParams } = new URL(url);
  const ids = [...searchParams].map(([key, value]) => [key.toLowerCase(), value])
    .filter(([key]) => /^(?:courseid|clazzid|classid|chapterid|knowledgeid|workid|workanswerid|jobid|quizid)$/.test(key)).sort();
  return [origin, pathname, ids];
}

export function quizFingerprint(pageUrl, frameUrl, questions, details = [], quizId = 'quiz') {
  const content = questions.map(({ selected, image, ...q }) => {
    if (q.blanks) q.blanks = q.blanks.map(({selected, ...blank}) => blank);
    return q;
  });
  // 保留纯文字单份的历史格式，图形按题序绑定，选中状态及本地截图路径不参与。
  const parts = [identity(pageUrl), identity(frameUrl), content];
  if (details.some(info => info.graphics.length)) {
    const graphics = details.map(info => info.graphics);
    parts.push(createHash('sha256').update(JSON.stringify(graphics)).digest('hex'));
  }
  if (quizId !== 'quiz') parts.push(quizId);
  return createHash('sha256').update(JSON.stringify(parts)).digest('hex');
}

async function snapshot(page) {
  const frames = await inspect(page, scan);
  if (frames.some(f => f.data.blocked)) fail('考试或限时任务请手动处理');
  const quizzes = frames.filter(f => f.data.questions.length);
  if (quizzes.length !== 1) fail('未找到唯一可见的章节测验');
  const { frame, data } = quizzes[0];
  if (data.uncertain) fail('题目或选项控件不明确，请人工核对');
  const fingerprint = quizFingerprint(page.url(), data.url, data.questions, data.details);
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

export async function quiz(page, { answers, submit = false, beforeSubmit } = {}) {
  if (typeof submit !== 'boolean' || (submit && !answers)) fail('提交需要完整答案和明确提交标志', 'ARGS');
  if (beforeSubmit != null && typeof beforeSubmit !== 'function') fail('提交前钩子无效', 'ARGS');
  let state = await snapshot(page);
  const { fingerprint, frame, data: { questions, submitted } } = state;
  if (answers === undefined) return { fingerprint, questions, submitted, verified: false };
  const check = () => {
    if (state.frame !== frame || state.fingerprint !== fingerprint || state.data.submitted || state.data.failed)
      fail('测验已提交、状态异常或内容变化，请人工核对');
    if (submit && !state.data.canSubmit) fail('未找到唯一可用的提交按钮');
  };
  check();
  if ((answers?.quizId !== undefined && answers.quizId !== 'quiz') || answers?.fingerprint !== fingerprint || !Array.isArray(answers.answers) || answers.answers.length !== questions.length)
    fail('答案指纹或题数不匹配', 'ARGS');
  const wanted = questions.map(({ number, type, options }, i) => {
    const keys = answers.answers[i];
    if (!Array.isArray(keys) || !keys.length || (type !== 'multiple' && keys.length !== 1) ||
        options.filter(o => keys.includes(o.key)).length !== keys.length) fail(`第 ${number} 题答案不匹配`, 'ARGS');
    return options.map(o => keys.includes(o.key));
  });
  const expected = questions.map(q => q.options.map(o => q.selected.includes(o.key)));
  let persisting = false;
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
      persisting = true;
      await beforeSubmit?.();
      persisting = false;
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
    if (persisting || e.code === 'MANUAL' || e.code === 'AUTH' && !submit) throw e;
    fail('测验操作结果未确认，请人工核对，勿重复操作');
  }
}
