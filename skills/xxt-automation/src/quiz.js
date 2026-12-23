import { createHash } from 'node:crypto';
import { setTimeout as sleep } from 'node:timers/promises';
import { inspect } from './catalog.js';
import { describeQuestion, equalPicks, freeText, matchesAnswers, normalize, selected, validatePicks } from './quiz-fields.js';

export { matchesAnswers, validatePicks };

const fail = (message, code = 'MANUAL') => { throw Object.assign(new Error(message), { code }); };

// 同一解析器负责快照与定位。点击前重新比较快照，避免按旧序号操作替换后的题目。
export function scan(action) {
  const visible = globalThis.__xxtVisible;
  const all = (root, selector) => [...root.querySelectorAll(selector)].filter(visible);
  const clean = s => (s || '').replace(/\s+/g, ' ').trim();
  const parent = '.TiMu,.questionLi';
  const readingItem = '.readCompreHensionItem';
  const clozeItem = '.Cy_ulTop [class*="clozeTextItem"]';
  const compositeItem = `${readingItem},${clozeItem}`;
  const selector = parent + ',:is(.TiMu,.questionLi) :is(.subQuestion,.sub-question,.sub_question,.subQuestionLi,.reading-question,' +
    `.smallQuestion,.small-question,[data-sub-question],.stem_answer,${compositeItem})`;
  const nodes = [...document.querySelectorAll(selector)];
  const shown = el => !el.closest('[hidden],template,[aria-hidden=true],nav,aside,.chapter_item,.catalog_name') &&
    el.checkVisibility({opacityProperty:true,visibilityProperty:true});
  const candidates = nodes.filter(el => {
    if (el.matches(clozeItem) && ![...el.classList].some(c => /^clozeTextItem\d+$/.test(c))) return false;
    if (!shown(el) || !visible(el) && ![...el.querySelectorAll('img')].some(shown)) return false;
    if (!el.matches('.stem_answer')) return true;
    const owner = el.parentElement?.closest(parent);
    return owner && (/阅读理解|完形填空|材料题/.test(owner.innerText) || all(owner,'.stem_answer').length > 1);
  });
  const leaves = candidates.filter(el => !candidates.some(child => child !== el && el.contains(child)));
  const container = 'form,.quiz,.exam,.quiz-container,.quizContainer,.quiz-block,.quizBlock,.quiz-item,.quizItem,' +
    '[data-quiz-id],[data-quizid],[data-work-id],[data-workid],[data-job-id],[data-jobid],[data-task-type=quiz],[data-type=quiz],[data-task-type=exam]';
  // 阅读、听力的子题可能各自带表单。试卷边界只从最外层大题往上找。
  const outside = el => !el.closest(`${parent},button,a,[role=button],script,style,textarea,select,[contenteditable]`) && shown(el) && visible(el);
  const headers = [...document.querySelectorAll('.testTit_status')].filter(outside);
  const sections = new Set(headers.map(el => el.closest('section,article')).filter(Boolean));
  const boundary = el => {
    const section = el.closest('section,article');
    return el.closest(container) || (sections.has(section) ? section : document.body);
  };
  const sheetOf = el => {
    let top = el;
    for (let p = top.parentElement?.closest(parent); p; p = p.parentElement?.closest(parent)) top = p;
    return boundary(top.parentElement);
  };
  const editable = '[contenteditable=""],[contenteditable=true],[contenteditable=plaintext-only]';
  const parents = candidates.filter(el => el.matches(parent) && !el.parentElement?.closest(parent));
  const answerType = el => [...el.querySelectorAll('input[type=hidden]')].find(input =>
    /^answertype\d*$/i.test(input.name) || /^answertype\d*$/i.test(input.id))?.value;
  const prefaces = new Map();
  // 只有相邻、同卷的听力题组能接收无控件材料。至少两道子题才有足够的截图位置。
  for (const [i,el] of parents.entries()) {
    const next = parents[i+1];
    if (!next || !leaves.includes(el) || !el.matches('.TiMu.newTiMu') || sheetOf(el) !== sheetOf(next) ||
        answerType(el) !== '19' || answerType(next) !== '19' || !el.querySelector('.Zy_TItle .newZy_TItle') ||
        el.querySelector('input:not([type=hidden]),textarea,select,button,[contenteditable],iframe:not(.ans-insertaudio-module),' +
          '.Zy_ulTop,.Zy_ulTk,.readComprehensionQues,.option,.answerOption,.answerList,[role=radio],[role=checkbox]') ||
        leaves.filter(child => next.contains(child) && child.matches(readingItem)).length < 2) continue;
    const heading = el.querySelector('.Zy_TItle');
    if (visible(heading) && !prose(el,[heading])) prefaces.set(next,el);
  }
  const material = new Set(prefaces.values());
  const roots = leaves.filter(el => !material.has(el));
  // 卷头、成绩常在表单旁边。仅当最近的共同祖先下恰有一卷时，才归入该卷。
  const scopes = [], owners = new Map();
  function addSheet(sheet) {
    if (scopes.includes(sheet)) return;
    scopes.push(sheet);
    for (let node = sheet; node; node = node.parentElement) owners.set(node, owners.has(node) ? null : sheet);
  }
  for (const root of roots) addSheet(sheetOf(root));
  const scope = el => {
    for (let node = el; node; node = node.parentElement) {
      if (owners.has(node)) return owners.get(node);
      if (node.matches(container)) return null;
    }
    return null;
  };
  for (const header of headers) {
    const sheet = boundary(header);
    if (!owners.has(sheet)) addSheet(sheet);
  }
  const lines = [], local = new Map(scopes.map(el => [el, []]));
  const evidence = new Map();
  // 截图索引以整帧的原始匹配顺序为准，隐藏节点也占位置。
  const regions = new Map(scopes.map(el => [el, []]));
  for (const [kind,selector] of Object.entries({header:'.newTestTitle',title:'.ceyan_name',
    score:'.dividerCon .achievement',status:'.testTit_status'})) {
    document.querySelectorAll(selector).forEach((node,index) => {
      const list = regions.get(scope(node));
      if (!list || !outside(node) || node.querySelector(parent)) return;
      if (kind === 'status' && list.some(region => region.kind === 'header')) return;
      list.push({kind,index});
    });
  }
  const walker = document.createTreeWalker(document.body || document, NodeFilter.SHOW_TEXT);
  for (let node; (node = walker.nextNode());) {
    const el = node.parentElement;
    if (!node.data.trim() || !el || !outside(el)) continue;
    const result = el.closest('.testTit_status,.ceyan_name .Finalresult,.dividerCon .achievement');
    if (result) evidence.set(result, (evidence.get(result) || '') + node.data);
    else (local.get(scope(el)) || lines).push(...node.data.split('\n').map(clean));
  }
  for (const [node,text] of evidence) {
    if (node.matches('.testTit_status')) (local.get(scope(node)) || lines).push(clean(text));
  }
  const timed = s => /倒计时|剩余时间|剩余答题|(?<!不)限时|答题时长|考试时间|正在考试/.test(s) ||
    (roots.length ? /考试/.test(s) : /^(?:期末|期中|在线|课程)?考试$/.test(s));
  const timers = all(document, '#timer,.countdown,#countDown,.timer,[data-countdown]');
  const restricted = /\/exam|\/testpaper/i.test(location.pathname) || [document.title, ...lines].some(timed) ||
    timers.some(el => !local.has(scope(el)));
  // 只读题外可见平台文字。平台日期按北京时间解释，不依赖浏览器或主机时区。
  const readExpiry = text => {
    const source = (text || '').normalize('NFKC');
    const ended = /已截止|已过期/.test(source);
    const now = Date.now();
    const current = new Date(now + 8 * 3600000).getUTCFullYear();
    const times = [];
    for (const marker of source.matchAll(/截止(?:时间|日期)?\s*(?:为|是)?\s*[:：]?\s*/g)) {
      const tail = source.slice(marker.index + marker[0].length);
      const match = tail.match(/^(?:(\d{4})[-/.年])?(\d{1,2})[-/.月](\d{1,2})日?(?:\s*(\d{1,2})[:时](\d{2})(?:[:分](\d{2}))?秒?)?/);
      if (!match) continue;
      const [, year, month, day, hour, minute, second] = match;
      const m = +month, d = +day;
      if (!(m >= 1 && m <= 12 && d >= 1 && d <= 31)) continue;
      const h = hour === undefined ? 23 : +hour, min = minute === undefined ? 59 : +minute;
      const sec = second !== undefined ? +second : hour === undefined ? 59 : 0;
      if (!(h <= 23 && min <= 59 && sec <= 59)) continue;
      const years = year ? [+year] : [current - 1, current, current + 1];
      let best = null;
      for (const y of years) {
        const utc = Date.UTC(y, m - 1, d, h, min, sec);
        const probe = new Date(utc);
        if (probe.getUTCFullYear() !== y || probe.getUTCMonth() !== m - 1 || probe.getUTCDate() !== d) continue;
        const ms = utc - 8 * 3600000;
        if (best === null || !year && Math.abs(ms - now) < Math.abs(best - now)) best = ms;
      }
      if (best !== null) times.push(best);
    }
    const deadline = times.length ? Math.max(...times) : null;
    return {deadline: deadline === null ? null : new Date(deadline).toISOString(),
      expired: ended ? true : deadline === null ? null : deadline <= now};
  };
  const receipt = s => /^(?:章节测验|测验|作业|答案|试卷)?(?:已提交|提交成功|已交卷?)[！!。]?$/.test(s);
  const graded = s => /^(?:章节测验|测验|作业|答案|试卷)?(?:已批阅|已完成批阅)[！!。]?$/.test(s);
  const failure = s => /提交失败|提交出错|提交异常|提交超时/.test(s);
  const groups = scopes.map(el => {
    const messages = local.get(el);
    const ids = [];
    for (const key of ['quiz','work','job','workanswer']) {
      const source = el.closest(`[data-${key}-id],[data-${key}id],[${key}id]`);
      const value = source?.getAttribute(`data-${key}-id`) || source?.getAttribute(`data-${key}id`) || source?.getAttribute(`${key}id`) ||
        [...el.querySelectorAll(`input[type=hidden][name="${key}id" i],input[type=hidden][id="${key}id" i]`)]
          .find(node => !node.closest(parent) && scope(node) === el)?.value;
      if (value) ids.push([key,value]);
    }
    if (!ids.length && el.id && el !== document.body) ids.push(['element',el.id]);
    const expected = el.dataset.questionCount || el.dataset.totalQuestions ||
      messages.join(' ').match(/(?:题量|总题数|题目数量)\s*[:：]?\s*(\d+)|共\s*(\d+)\s*(?:道|小)?题/)?.slice(1).find(Boolean);
    const heading = all(el,'h1,h2,h3,.quiz-title,.quizTitle,.work-title').find(node => !node.closest(parent) && scope(node) === el);
    const hasComposite = roots.some(node => sheetOf(node) === el && node.matches(compositeItem));
    const parentCount = hasComposite && !/共\s*\d+\s*小题/.test(messages.join(' '))
      ? parents.filter(node => sheetOf(node) === el).length : null;
    const visibleText = messages.join('\n');
    const { deadline, expired } = readExpiry(visibleText);
    const attempts = new Set(), finals = new Set(), statuses = [];
    for (const [node,text] of evidence) {
      if (scope(node) !== el) continue;
      if (node.matches('.testTit_status')) { statuses.push(clean(text)); continue; }
      const final = node.matches('.Finalresult');
      const value = text.normalize('NFKC').replace(/\s+/g,'').match(final
        ? /^(?:最终)?成绩:?(\d+(?:\.\d+)?)分?$/ : /^(?:本次成绩:?)?(\d+(?:\.\d+)?)分?$/)?.[1];
      if (Number.isFinite(Number(value))) (final ? finals : attempts).add(Number(value));
    }
    const hasScore = attempts.size > 0 || finals.size > 0;
    const completion = statuses.includes('已完成') || messages.includes('已完成') &&
      (hasScore || messages.some(s => /^(成绩|得分|分数)\s*[:：]?\s*\d/.test(s)));
    const done = completion ? '已完成' : messages.find(graded);
    const review = messages.find(s => s === '待批阅');
    const sent = messages.find(receipt);
    const pending = messages.find(s => s === '待完成');
    const ended = messages.find(s => s === '已截止' || s === '已过期');
    const failed = messages.some(failure);
    const conflict = attempts.size > 1 || finals.size > 1 ||
      !!(pending && (done || review || sent || expired || hasScore) || done && review ||
        (failed || ended && statuses.includes(ended)) && (done || review || sent));
    const status = conflict ? 'conflict' : done ? 'completed' : review ? 'awaiting_review' : sent ? 'submitted' :
      expired ? 'expired' : pending ? 'pending' : 'unknown';
    const expiryNotice = status === 'expired' && visibleText.match(/已截止\s*[，,]\s*不能作答/)?.[0].replace(/\s+/g,'');
    const statusText = conflict ? null : done || review || sent || expiryNotice || ended || pending || null;
    const submitted = ['completed','awaiting_review','submitted'].includes(status);
    const attemptScore = conflict ? null : [...attempts][0] ?? null;
    const finalScore = conflict ? null : [...finals][0] ?? null;
    const score = finalScore ?? attemptScore;
    return { ids, title:clean(heading?.innerText), expected:Number(expected) || null, parentCount, deadline, expired,
      blocked:!!el.closest('.exam,[data-task-type=exam]') || messages.some(timed) || timers.some(timer => scope(timer) === el),
      status, statusText, attemptScore, finalScore, regions:regions.get(el),
      pendingAnswer:status === 'pending', submitted, ...(score !== null ? {score} : {}), failed,
      ambiguous:conflict || lines.some(s => receipt(s) || graded(s)) };
  });
  const blocked = restricted || groups.some(g => g.blocked) || all(document,'iframe').some(el =>
    el.closest('.exam,[data-task-type=exam]') || /考试|(?<!不)限时|倒计时/.test(el.title));
  const submitted = groups.length ? groups.length === 1 && groups[0].submitted : lines.some(s => receipt(s) || graded(s));
  const failed = lines.some(failure) || groups.some(g => g.failed);
  const buttons = all(document, 'button,a,input[type=button],input[type=submit],[role=button],.submitBtn,#submitWork')
    .filter(el => !el.closest(selector) && /^(?:确认)?提交(?:作业|答案|测验)?$/.test(clean(el.innerText || el.value)));
  const disabled = el => !!el.closest(':disabled,[disabled],[aria-disabled=true],.disabled,[inert]');
  let uncertain = groups.length > 1 || buttons.length > 1 || groups.some(g => g.ambiguous ||
    !g.submitted && g.score != null || g.expected && g.expected !== (g.parentCount ?? roots.length));
  const targets = [], details = [], editorBodies = [];
  const unsafe = el => !visible(el) || disabled(el) || !!el.closest(
    'a,button:not([type=button]),[type=submit],[readonly],[aria-readonly=true],[aria-hidden=true],.edui-toolbar,.edui-dialog');
  function control(el) {
    const input = el.matches('input:not([type]),input[type=text],textarea');
    const embedded = el.matches('iframe');
    const editor = embedded ? el.contentDocument?.body : el;
    if (embedded) editorBodies.push(editor);
    const writable = input || (editor?.isContentEditable && !unsafe(editor) &&
      !editor.parentElement?.isContentEditable && !editor.querySelector('iframe,img,video,audio,canvas,svg,object,embed,input,[contenteditable]'));
    const label = el.closest('label[for]');
    if (!writable || unsafe(el) || (label && label.control !== el) || (input && el.form !== el.closest('form'))) uncertain = true;
    const value = input ? el.value : writable ? editor.innerText : '';
    if (!input && !value.trim() && editor?.textContent.trim()) uncertain = true;
    return {tag:el.localName, name:el.name, id:el.id, max:input ? el.maxLength : -1,
      value:!input && value === '\n' && !editor.textContent ? '' : value};
  }
  // 阅读材料、填空及简答的正文可能在题型标题之外。忽略编辑器中的作答内容。
  function prose(root,exclude) {
    const parts = [];
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let node; (node = walker.nextNode());) {
      const el = node.parentElement;
      if (visible(el) && !el.closest(`textarea,select,${editable},.edui-toolbar,.edui-dialog,.Zy_ulTk .blankItemDiv`) &&
          !exclude.some(other => other.contains(el))) parts.push(node.data);
    }
    return clean(parts.join(' '));
  }
  const passages = new Map();
  const questions = roots.map((root, i) => {
    const title = all(root, '.Zy_TItle,.Zy_TItle_p,.mark_name,.questionTitle,.question-title,.title,.stem_title,.stem_name,h3,h4,legend')[0];
    const outer = root.parentElement?.closest(parent);
    const passage = outer || root;
    const index = nodes.indexOf(root);
    const passageIndex = nodes.indexOf(passage);
    // 首张保留公共材料，后续只截子题。材料分组与截图下标分别记录。
    const preface = prefaces.get(outer);
    if (outer && !passages.has(outer)) {
      const children = roots.filter(node => outer.contains(node));
      const text = [preface && prose(preface,[]),prose(outer,children)].filter(Boolean).join('\n');
      passages.set(outer,{text, captures:preface ? [nodes.indexOf(preface),passageIndex] : [passageIndex]});
    }
    const capture = passages.get(outer)?.captures.shift() ?? index;
    const group = scopes.indexOf(sheetOf(root));
    const native = 'input[type=radio],input[type=checkbox]';
    const custom = '[role=radio],[role=checkbox],.Zy_ulTop li,.Zy_ulBottom li,.answerList li,.mark_letter,.option,.answerOption,li[data-key]';
    const source = nodes[capture];
    const graphics = [...source.querySelectorAll('img,canvas,svg,math,mjx-container,.MathJax,.katex,.formula,.mathquill-rendered-math,[data-latex],[data-formula]')].filter(shown);
    const pending = graphics.some(el => el.matches('img') && (!el.complete || !el.naturalWidth));
    const visual = !!preface || !!source.closest('.font-cxsecret') || [...source.querySelectorAll('.font-cxsecret')].some(shown) ||
      /cxsecret/i.test(getComputedStyle(root).fontFamily) || graphics.length > 0;
    const composite = root.matches(compositeItem);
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
    const text = composite ? prose(root,rows) : clean(title?.innerText || root.innerText.split('\n').filter(line =>
      !rows.some(row => clean(line) === clean(row.innerText))).join(' '));
    const fieldSelector = `textarea,select,input:not([type=hidden],[type=radio],[type=checkbox]),${editable},iframe[id^=ueditor_]`;
    const fields = all(root, fieldSelector);
    const hint = composite ? text : fields.length || outer ? prose(title || root,rows) : title ? text : clean(root.innerText);
    const word = /选词填空/.test(hint) || all(root,'.fillBlanksChoose,.blanksBox').length > 0;
    const short = /简答题?|问答题|论述题/.test(hint);
    const blankRows = [...root.querySelectorAll('.Zy_ulTk .blankItemDiv')].filter(shown);
    const fill = /填空/.test(hint) || fields.some(el => el.matches('input,select')) || blankRows.length > 0 && answerType(root) === '2';
    const childType = root.querySelector('input[name="readCompreHension-childType"]')?.value;
    const other = /连线题|匹配题|排序题|配对题|阅读理解|完形填空|材料题|计算题|名词解释|翻译题|编程题|作文题/.test(hint) ||
      (composite && childType != null && childType !== '0');
    const kind = word ? 'word-fill' : other ? 'unsupported' : short ? 'short-answer' : fill ? 'fill' :
      fields.length ? 'short-answer' : !choices.length && !/多选|单选|判断|单项选择|多项选择/.test(hint) ? 'unsupported' : null;
    const multiple = /多选|多项选择/.test(hint) || choices[0]?.matches('input[type=checkbox],[role=checkbox]');
    const type = /判断题/.test(hint) ? 'judgment' : multiple ? 'multiple' : 'single';
    if (pending || graphics.some(el => el.matches('canvas')) || outer || kind === 'unsupported') uncertain = true;
    let mismatch = (items.length > 0 && items.length !== choices.length) || !!multiple && /单选题|判断题/.test(hint);
    if (!kind && (!text || choices.length < 2 || choices.length > 26 || mismatch ||
        fields.length || (type === 'judgment' && choices.length !== 2))) uncertain = true;
    const selected = [];
    targets.push([]);
    const options = choices.map((el, j) => {
      const row = rows[j];
      const label = [...(el.labels || [])].find(visible);
      const target = visible(el) ? el : label;
      const marker = clean(row.querySelector('.num_option')?.innerText).replace(/[.．、:：)）]$/, '');
      const content = row.querySelector('a.after,.fl.after');
      const raw = content || composite ? clean(content?.innerText) :
        clean(row.innerText || label?.innerText || el.getAttribute('aria-label') || el.nextSibling?.textContent);
      const value = inputs.length && /^[A-Z]$/.test(el.value) ? el.value : '';
      // 已有独立选项值时，英文开头的 A 或 I 加空格是正文，只有标点能确认前缀。
      const keyPattern = value ? /^([A-Z])[.．、:：)）]\s*/ : /^([A-Z])(?:[.．、:：)）]\s*|\s+|$)/;
      const prefix = content || composite ? null : raw.match(keyPattern);
      const key = el.dataset.key || row.dataset.key || marker || prefix?.[1] || value || (composite ? '' : String.fromCharCode(65 + j));
      const option = clean(raw.slice(prefix?.[0].length || 0)) || raw;
      const role = el.getAttribute('role');
      const aria = el.getAttribute('aria-checked');
      if ([row.dataset.key, marker, prefix?.[1], value].some(k => k && k !== key) ||
          (composite && (!marker || !content || (!option && !graphics.some(el=>content.contains(el)))))) mismatch = true;
      if (!target || disabled(el) || disabled(target) || !option || !/^[A-Z]$/.test(key) ||
          mismatch || (inputs.length && el.type !== (multiple ? 'checkbox' : 'radio')) ||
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
    const body = composite ? text : kind && kind !== 'word-fill' || outer ? prose(root,rows) : '';
    const missingStem = composite && !text && !all(root,'iframe.ans-insertaudio-module').length &&
      !graphics.some(el => root.contains(el) && !rows.some(row => row.contains(el)));
    let controls = [], slots = [], bank = [], blankMismatch = false;
    if (kind === 'fill' || kind === 'short-answer') {
      if (kind === 'fill' && blankRows.length) {
        blankMismatch = blankRows.some((row,j) => {
          const labels = all(row,'.tiankong');
          const label = clean(labels[0]?.innerText).match(/^(?:第\s*(\d+)\s*空|(\d+))\s*[:：]$/);
          const slots = all(row, '.blankItemInp');
          const slot = slots[0];
          const placeholders = slot ? all(slot, '.InpDIV') : [];
          const rowFields = slot ? all(slot, fieldSelector) : [];
          // 展开的 UEditor 会隐藏占位；每空只能是可见占位或唯一可写控件，不能同时出现或重复。
          const control = placeholders.length === 1 && !rowFields.length ||
            !placeholders.length && rowFields.length === 1 && rowFields[0] === fields[j];
          return labels.length !== 1 || !label || Number(label[1] || label[2]) !== j+1 ||
            slots.length !== 1 || !control;
        });
        if (blankRows.length !== fields.length || blankMismatch) uncertain = true;
      }
      if (!body || !fields.length || choices.length || (kind === 'short-answer' && fields.length !== 1) ||
          !/填空|简答|问答题|论述题/.test(hint) || /单选题|多选题|判断题/.test(hint)) uncertain = true;
      controls = fields.map(control);
      targets[i] = fields;
    } else if (kind === 'word-fill') {
      const blanks = all(root,'.textTarget');
      const words = all(root,'.blanksBox [data-choose-name]');
      targets[i] = [...blanks,...words];
      if (!blanks.length || !words.length || fields.length || choices.length || targets[i].some(el =>
          unsafe(el) || el.closest('label') || el.querySelector('button,a,input,select,textarea,.textTarget,[data-choose-name]')) ||
          blanks.some(el => el.closest('.blanksBox') || !el.closest('.fillBlanksChoose,.textContent'))) uncertain = true;
      slots = blanks.map(el => ({label:el.dataset.chooseName?.trim(), text:el.innerText.trim(), filled:el.classList.contains('hasFill')}));
      bank = words.map(el => ({label:el.dataset.chooseName.trim(), text:el.innerText.trim()}));
    }
    details.push({group, index, capture, passageIndex, kind, fields:fields.length, controls, slots, bank,
      passage:passages.get(outer)?.text || '', title:clean(title?.innerText), body,
      mismatch, missingStem, blankRows:blankRows.length, blankMismatch,
      graphics:graphics.map(el => el.matches('img') ? el.currentSrc || el.dataset.src || el.dataset.original || el.src :
        el.matches('svg,math') ? el.outerHTML :
        el.dataset?.latex || el.dataset?.formula || el.getAttribute('aria-label') || el.textContent || el.tagName), pending});
    return { number: i + 1, text, type, options, selected, visual };
  });
  const canSubmit = questions.length > 0 && !uncertain && !submitted && !failed && !blocked && groups[0]?.expired !== true &&
    buttons.length === 1 && !disabled(buttons[0]) && scope(buttons[0]) === scopes[0];
  const data = { questions, blocked, submitted, failed, uncertain, canSubmit, url: location.href, groups, details, restricted, selector };
  if (!action) return data;
  if (JSON.stringify(data) !== action.expected) return null;
  // 在浏览器里保留真实节点引用。即使题干、字段名相同，也不按旧下标写入替换后的控件。
  const nodesToBind = [...roots,...targets.flat(),...editorBodies,...buttons];
  if (action.bind) return nodesToBind;
  if (!action.bound || nodesToBind.length !== action.bound.length || nodesToBind.some((el,i) => el !== action.bound[i])) return null;
  if (action.verify) return true;
  return action.submit ? buttons[0] : targets[action.i][action.j];
}

export function identity(url) {
  const { origin, pathname, searchParams } = new URL(url);
  const ids = [...searchParams].map(([key, value]) => [key.toLowerCase(), value])
    .filter(([key]) => /^(?:courseid|clazzid|classid|chapterid|knowledgeid|workid|workanswerid|jobid|quizid)$/.test(key)).sort();
  return [origin, pathname, ids];
}

// 快照与旧缓存兼容：未给截止时间时不猜测，显式截止状态仍保留。
export function quizTiming(data, now = Date.now()) {
  const raw = typeof data?.deadline === 'string' ? Date.parse(data.deadline) : Number.NaN;
  const deadline = Number.isFinite(raw) ? new Date(raw).toISOString() : null;
  const expired = data?.expired === true ? true : deadline ? raw <= now : data?.expired === false ? false : null;
  return { deadline, expired };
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
  const quizzes = frames.filter(f => f.data.groups.length);
  if (quizzes.length !== 1 || !quizzes[0].data.questions.length) fail('未找到唯一可见的章节测验');
  const { frame, data } = quizzes[0];
  if (data.uncertain) fail('题目或作答控件不明确，请人工核对');
  const questions = data.questions.map(q => ({...q}));
  for (const [i,q] of questions.entries()) {
    const info = data.details[i];
    await describeQuestion(frame, data, info, q, message => fail(`第 ${q.number} 题${message}`));
    if (q.type === 'word-fill' && (JSON.stringify(info.bank) !== JSON.stringify(q.wordBank) ||
        info.slots.length !== q.blanks.length || info.slots.some(({label,text,filled},j) => {
          const key = q.blanks[j].selected;
          if (key === null) return label || text || filled;
          const word = q.wordBank.find(w => w.label === key);
          return !word || (label ? label !== key : !filled) || (text !== key && text !== word.text);
        }))) fail(`第 ${q.number} 题词库或空位状态不明确`);
  }
  const fingerprint = quizFingerprint(page.url(), data.url, questions, data.details);
  const identity = JSON.stringify([data.groups[0].ids, data.details.map(info => info.controls.map(({value,...field}) => field))]);
  return { frame, data, questions, fingerprint, identity };
}

async function operate({ frame, data }, bound, action) {
  const {value, ...target} = action;
  const handle = await frame.evaluateHandle(scan, { ...target, bound, expected: JSON.stringify(data) });
  try {
    const element = handle.asElement();
    if (!element) fail('测验内容已变化，请人工核对');
    if (value === undefined) await element.click({ timeout: 3000 });
    else {
      const editor = data.details[action.i].controls[action.j].tag === 'iframe'
        ? (await element.contentFrame())?.locator('body') : element;
      if (!editor) fail('简答编辑器已变化');
      // 部分编辑器直到获得焦点才恢复暂存内容。
      await editor.focus();
      if (!await frame.evaluate(scan, {verify:true, bound, expected:JSON.stringify(data)})) fail('编辑器或已有答案发生变化');
      await editor.fill(value, {timeout:3000});
      await editor.evaluate(el => el.blur());
    }
  } finally { await handle.dispose(); }
}

function validateSheet({questions, data}, answers) {
  for (const [i,q] of questions.entries()) {
    const picks = answers[i];
    if (!validatePicks(q, picks)) fail(`第 ${q.number} 题答案不匹配`, 'ARGS');
    if (!freeText(q.type) && q.type !== 'word-fill') continue;
    const current = selected(q);
    for (const [j, pick] of picks.entries()) {
      const value = normalize(pick);
      const field = data.details[i].controls[j];
      if (field && ((field.tag === 'input' && value.includes('\n')) || (field.max >= 0 && value.length > field.max)))
        fail(`第 ${q.number} 题答案超出控件限制`, 'ARGS');
      if (current[j] && current[j] !== value) fail(`第 ${q.number} 题已有不同答案，请人工核对`);
    }
  }
}

export async function quiz(page, { answers, submit = false, beforeSubmit } = {}) {
  if (typeof submit !== 'boolean' || (submit && !answers)) fail('提交需要完整答案和明确提交标志', 'ARGS');
  if (beforeSubmit != null && typeof beforeSubmit !== 'function') fail('提交前钩子无效', 'ARGS');
  let state = await snapshot(page);
  const { fingerprint, frame, questions, identity, data: { submitted } } = state;
  if (answers === undefined) return { fingerprint, questions, submitted, verified: false };
  const deadlinePassed = () => state.data.groups.some(group => group.expired === true ||
    typeof group.deadline === 'string' && Date.parse(group.deadline) <= Date.now());
  const check = () => {
    if (deadlinePassed()) fail('测验已截止，不能填写或提交');
    if (state.frame !== frame || state.identity !== identity || state.fingerprint !== fingerprint || state.data.submitted || state.data.failed)
      fail('测验已提交、状态异常或内容变化，请人工核对');
    if (submit && !state.data.canSubmit) fail('未找到唯一可用的提交按钮');
  };
  check();
  if ((answers?.quizId !== undefined && answers.quizId !== 'quiz') || answers?.fingerprint !== fingerprint || !Array.isArray(answers.answers) || answers.answers.length !== questions.length)
    fail('答案指纹或题数不匹配', 'ARGS');
  validateSheet(state, answers.answers);
  const expected = questions.map(q => [...selected(q)]);
  const bound = await frame.evaluateHandle(scan, {bind:true, expected:JSON.stringify(state.data)});
  async function apply(action) {
    await operate(state, bound, action);
    state = await snapshot(page);
    check();
    if (state.questions.some((q, i) => !equalPicks(q, expected[i]))) fail('作答回读不一致，请人工核对');
  }
  let persisting = false;
  try {
    for (const [i, q] of questions.entries()) {
      const picks = answers.answers[i];
      if (freeText(q.type) || q.type === 'word-fill') {
        for (const [j, pick] of picks.entries()) {
          if (expected[i][j]) continue;
          if (q.type === 'word-fill') {
            await apply({i,j});
            expected[i][j] = pick;
            await apply({i, j:q.blanks.length + q.wordBank.findIndex(w => w.label === pick)});
          } else {
            expected[i][j] = normalize(pick);
            await apply({i,j,value:expected[i][j]});
          }
        }
        continue;
      }
      for (const [j, {key}] of q.options.entries()) {
        const wanted = picks.includes(key);
        if (expected[i].includes(key) === wanted || (!wanted && q.type !== 'multiple')) continue;
        if (q.type !== 'multiple') expected[i] = [key];
        else if (wanted) expected[i].push(key);
        else expected[i] = expected[i].filter(k => k !== key);
        await apply({i,j});
      }
    }
    if (!matchesAnswers(state.questions, answers.answers) ||
        !await frame.evaluate(scan, {verify:true, bound, expected:JSON.stringify(state.data)})) fail('全卷回读不一致，请人工核对');
    if (submit) {
      state = await snapshot(page);
      check();
      persisting = true;
      await beforeSubmit?.();
      persisting = false;
      await operate(state, bound, { submit: true });
      const end = Date.now() + 5000;
      while (true) {
        const frames = await inspect(page, scan);
        const current = frames.find(f => f.frame === frame)?.data;
        if (current?.failed || Date.now() >= end) fail('提交回执未确认，请人工核对，勿重复提交');
        if (current?.submitted) break;
        await sleep(100);
      }
    }
    return { fingerprint, questions: state.questions, submitted: submit, verified: true };
  } catch (e) {
    if (persisting || e.code === 'MANUAL' || e.code === 'AUTH' && !submit) throw e;
    fail('测验操作结果未确认，请人工核对，勿重复操作');
  } finally { await bound.dispose(); }
}
