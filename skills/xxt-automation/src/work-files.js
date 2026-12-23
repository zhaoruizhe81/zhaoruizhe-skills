import { basename } from 'node:path';
import { randomUUID } from 'node:crypto';
import { stat } from 'node:fs/promises';
import { setTimeout as delay } from 'node:timers/promises';
import { install, visibleFrame, visibleQuestions } from './detection.js';

const busy = new WeakSet();
const attempted = new WeakSet();
const dialogRoots = 'dialog,[role=dialog],[role=alertdialog],.modal,.layui-layer,.dialog,.edui-dialog';
const dialogs = `:is(${dialogRoots}):visible`;
const submitDialogs = `${dialogRoots},.popDiv,.popWin,.popWindow,.popBox,.popbox,.popAlert,.alertDiv,.confirmBox,.layui-layer-dialog`;
const fileInput = 'input[type=file]:enabled:not([webkitdirectory])';
const confirmWork = /^(?:您)?(?:是否确认|是否|确定|确认)(?:要)?提交(?:(?:本次|该|此)?作业)?[?？!！。]?$/;
const submitReceipt = /^(?:作业)?(?:已提交|提交成功|已交|已批阅)[！!。]?$/;

class ManualError extends Error { code = 'MANUAL'; }
function fail(message) { throw new ManualError(message); }

async function prepare(frame) {
  await install(frame);
  await frame.evaluate(() => {
    // innerText 仍包含透明子树。按可见文本节点读取，保留附件卡片的行界。
    globalThis.__xxtWorkText = (root, ignore) => {
      function read(el) {
        if (!globalThis.__xxtVisible(el) || (ignore && el.matches(ignore))) return '';
        return [...el.childNodes].map(node => {
          if (node.nodeType === 3) return node.data;
          if (!(node instanceof HTMLElement)) return '';
          if (node.tagName === 'BR') return getComputedStyle(node).display === 'none' ? '' : '\n';
          const value = read(node);
          return value && /^(block|flex|grid|list-item|table-row)$/.test(getComputedStyle(node).display) ? `\n${value}\n` : value;
        }).join('');
      }
      return read(root).trim();
    };
    // 文件框本身常由上传组件隐藏，仍须排除隐藏容器中的模板。
    globalThis.__xxtWorkInput = el => {
      for (let p = el.parentElement; p; p = p.parentElement) {
        const css = getComputedStyle(p);
        if (p.matches('[hidden],[inert],[aria-hidden=true]') || css.display === 'none' ||
            css.visibility !== 'visible' || css.opacity === '0' || css.contentVisibility === 'hidden') return false;
      }
      return el.isConnected;
    };
  });
}

async function visible(locator, input = false) {
  const indices = await locator.evaluateAll((nodes, input) => nodes.flatMap((el, i) =>
    (input ? globalThis.__xxtWorkInput(el) : globalThis.__xxtVisible(el)) ? [i] : []), input);
  return indices.map(i => locator.nth(i));
}

async function childFrame(locator) {
  const handle = await locator.elementHandle({ timeout: 3000 });
  try {
    const frame = await handle.contentFrame();
    if (!frame || !await visibleFrame(frame)) fail('附件或编辑器窗口不可见');
    await prepare(frame);
    return frame;
  } finally { await handle.dispose(); }
}

async function inspectPage(page, scope, names, { snapshot = false, submitting = false } = {}) {
  await prepare(page);
  return scope.evaluate(inspect, { names, snapshot, receipt: submitReceipt.source, dialogs: submitting && submitDialogs }, { timeout: 3000 });
}

function buttons(scope, name) {
  return scope.getByRole('button', { name }).or(scope.getByRole('link', { name }))
    .or(scope.locator('a:not([href]):visible').filter({ hasText: name }));
}

function workAction(page, name) {
  return buttons(page, name).and(page.locator(':not(.questionLi *, .edui-dialog *)'));
}

async function click(controls, label) {
  const candidates = await visible(controls);
  if (candidates.length !== 1) fail(`找不到唯一的${label}按钮`);
  const [control] = candidates;
  if (await control.evaluate(el => !!el.form && el.type === 'submit')) {
    fail(`${label}按钮可能直接提交表单`);
  }
  await control.click({ timeout: 3500 });
}

// 只关联同一附件行中的文件名和状态，忽略隐藏模板、文件选择框和其他行的成功提示。
function inspect(root, { names, snapshot, receipt, dialogs }) {
  const visible = globalThis.__xxtVisible;
  const elements = [...root.querySelectorAll('*')].filter(el => el instanceof HTMLElement && visible(el));
  const text = globalThis.__xxtWorkText;
  const receipts = elements.filter(el => !el.closest('button,a,[role=button],select,.questionLi,.file-item,.attachment,.upload-item') &&
    [...el.childNodes].some(node => node.nodeType === 3 && node.data.trim()));
  const lines = receipts.map(el => text(el));
  const success = new RegExp(receipt);
  const submitted = lines.some(s => success.test(s));
  const error = lines.map(s => s.match(/^(?:作业)?(?:提交失败|提交出错|上传失败|文件过大|格式不支持|暂存失败|(?:暂时)?保存失败)/)?.[0]).find(Boolean);
  if (dialogs) {
    const open = elements.filter(el => el.matches(dialogs));
    const modalReceipt = open.length === 1 && !open[0].closest('.questionLi,.edui-dialog') && success.test(text(open[0]));
    const failure = lines.map(s => s.match(/提交(?:失败|出错|异常|超时)/)?.[0]).find(Boolean);
    const zero = /(?<!\d)0\s*道?题目?\s*未(?:作?答|做|完成)|未(?:作?答|做)题目?\s*[:：]?\s*0(?!\d)/g;
    const warning = /(?:尚有|还有|存在|剩余|题|\d+).{0,16}(?:未(?:作?答|做|完成)|没(?:有)?(?:作?答|做))|^未(?:作?答|做)(?:题目?|完)/;
    const unanswered = lines.some(s => warning.test(s.replace(zero, '')));
    // 点击时重读同一文档，挡住检查后才出现的旧回执、失败提示或未答警告。
    globalThis.__xxtSubmitStatus = () => inspect(root, { receipt, dialogs });
    return { submitted, error: error || failure, unanswered, open: open.length, modalReceipt };
  }
  if (snapshot) globalThis.__xxtOldSaves = new WeakMap();
  const saved = lines.some((s, i) => {
    if (!/^(?:作业)?(?:暂存成功|(?:暂时)?保存成功|已保存)[！!。]?$/.test(s)) return false;
    if (snapshot) globalThis.__xxtOldSaves.set(receipts[i], s);
    return globalThis.__xxtOldSaves?.get(receipts[i]) !== s;
  });
  const files = names.map(name => {
    const hasName = value => value === name || (value.startsWith(name) &&
      /^\s+(?:上传成功|上传完成|已上传|上传中|上传失败|等待上传|排队中)/.test(value.slice(name.length)));
    const matches = elements.filter(el => el.title === name || el.dataset.filename === name ||
      [...el.childNodes].some(n => n.nodeType === 3 && hasName(n.textContent.trim())));
    const rows = new Set(matches.map(el => el.closest('li,tr,.file-item,.attachment,.upload-item') ||
      (text(el) === name && !el.dataset.status ? el.parentElement : el)));
    if (!rows.size) return 'missing';
    if (rows.size > 1) return 'duplicate';
    const [row] = rows;
    const content = text(row).replace(name, '');
    if (/失败|出错/.test(content) || /^(error|failed)$/.test(row.dataset.status)) return 'failed';
    if (/上传中|等待上传|排队中/.test(content)) return 'pending';
    if (row !== root && !names.some(other => other !== name && content.includes(other)) &&
        (/(?:^|\s)(上传成功|已上传|上传完成)(?:$|\s|[！!。])/.test(content.trim()) ||
          /^(success|done|uploaded)$/.test(row.dataset.status))) return 'ok';
    return 'pending';
  });
  return { submitted, saved, error, files };
}

async function verify(page, scope, names) {
  const until = Date.now() + 30000;
  while (true) {
    const state = await inspectPage(page, scope, names);
    if (state.error) fail(`附件上传异常：${state.error}`);
    for (const [i, status] of state.files.entries()) {
      if (status === 'failed') fail(`${names[i]} 上传失败`);
      if (status === 'duplicate') fail(`${names[i]} 存在多条同名记录`);
    }
    const pending = names.filter((_, i) => state.files[i] !== 'ok');
    if (!pending.length) return;
    if (Date.now() >= until) fail(`未核实文件名和上传成功状态：${pending.join('、')}`);
    await delay(200);
  }
}

async function attach(page, files, names) {
  const body = page.locator('body');
  const initial = await inspectPage(page, body, names);
  const existing = names.filter((_, i) => initial.files[i] !== 'missing');
  if (existing.length) fail(`已有同名附件，避免重复上传：${existing.join('、')}`);
  let scope = body;
  const add = buttons(page, /^添加附件$/);
  if ((await visible(add)).length) {
    await click(add, '添加附件');
    const until = Date.now() + 4000;
    while (Date.now() < until) {
      await prepare(page);
      const modals = await visible(page.locator(dialogs));
      if (modals.length) {
        if (modals.length !== 1 || !/添加附件|上传附件|本地上传/.test(await modals[0].evaluate(el => globalThis.__xxtWorkText(el)))) fail('附件弹窗不明确');
        scope = modals[0];
        break;
      }
      if ((await visible(body.locator(fileInput), true)).length) break;
      await delay(100);
    }
  }
  const inputs = await visible(scope.locator(fileInput), true);
  if (inputs.length !== 1) fail('未找到唯一可用的附件文件输入框');
  const [input] = inputs;
  if (scope !== body && (await inspectPage(page, scope, names)).files.some(s => s !== 'missing')) fail('附件弹窗已有同名记录');
  const multiple = await input.evaluate(el => el.multiple);
  for (let i = 0; i < files.length; i += multiple ? files.length : 1) {
    const element = await input.elementHandle({ timeout: 3000 });
    try {
      if (!await element.evaluate(el => globalThis.__xxtWorkInput(el))) fail('附件输入框所在容器已隐藏');
      await element.setInputFiles(multiple ? files : files[i], { timeout: 5000 });
    } finally { await element.dispose(); }
    await verify(page, scope, multiple ? names : names.slice(0, i + 1));
  }
  if (scope !== body) {
    await click(buttons(scope, /^(确定|完成|添加附件|插入附件)$/), '附件确认');
    const until = Date.now() + 4000;
    while ((await visible(page.locator(dialogs))).length) {
      if (Date.now() >= until) fail('附件弹窗仍未关闭');
      await delay(100);
    }
    await verify(page, body, names);
  }
}

export async function editorNames(editor) {
  if (editor.owner) editor = await childFrame(editor.owner());
  if (!await visibleFrame(editor)) fail('指定题目的编辑器不可见');
  await install(editor);
  const frames = await visible(editor.locator('iframe.attach-iframe'));
  return Promise.all(frames.map(async locator => {
    const frame = await childFrame(locator);
    const cards = frame.locator('.attach:visible');
    await cards.first().waitFor({ state: 'attached', timeout: 3000 });
    await prepare(frame);
    const matches = await visible(cards);
    if (matches.length !== 1) fail('题内附件缺少唯一可见的文件卡片');
    const text = await matches[0].evaluate(el => globalThis.__xxtWorkText(el));
    const [name, size] = text.trim().split(/\r?\n/).map(s => s.trim()).filter(Boolean);
    if (!name || !/^\d+(?:\.\d+)?\s*(?:[kmgt]i?b?|b|字节)$/i.test(size || '')) {
      fail('题内附件缺少明确的文件名或大小');
    }
    return name;
  }));
}

async function questionEditor(target) {
  const frames = await visible(target.locator('iframe[id^="ueditor_"]'));
  if (frames.length !== 1) fail('指定题目没有唯一的作答编辑器');
  const editor = await childFrame(frames[0]);
  await editor.locator('body').waitFor({ state: 'attached', timeout: 4000 });
  return editor;
}

async function verifyExisting(target, names) {
  const actual = await editorNames(await questionEditor(target));
  const found = new Set(actual);
  if (actual.length !== names.length || names.some(name => !found.has(name))) {
    fail(`指定题目的已暂存附件与预期文件名集合不一致（预期 ${names.length} 个，实际 ${actual.length} 个）`);
  }
}

async function attachEditor(page, target, files, names) {
  const work = new URL(page.url());
  if (work.protocol !== 'https:') fail('仅允许在 HTTPS 作业页上传本地附件');
  const editor = await questionEditor(target);
  const before = await editorNames(editor);
  if (names.some(name => before.includes(name))) fail('指定题目已有同名附件，避免重复上传');
  await click(target.locator('.edui-for-attachment_new .edui-button-body:visible'), '题内添加附件');
  const modal = page.locator('.edui-dialog:visible');
  const pickers = modal.locator('iframe[src*="/dialogs/attachment_new/attachment.html"]');
  await pickers.first().waitFor({ state: 'attached', timeout: 5000 });
  await prepare(page);
  const windows = await visible(pickers);
  if ((await visible(modal)).length !== 1 || windows.length !== 1) fail('本地附件上传入口不唯一');
  const picker = await childFrame(windows[0]);
  const inputs = picker.locator(`#pickfiles ${fileInput}[multiple]`);
  await inputs.first().waitFor({ state: 'attached', timeout: 5000 });
  await prepare(picker);
  const candidates = await visible(inputs, true);
  if (candidates.length !== 1 || !await visibleFrame(picker)) fail('本地附件上传入口不唯一');
  const [input] = candidates;
  // 固定已校验的输入节点，避免弹窗跳转后定位器重新匹配到别的文档。
  const element = await input.elementHandle({ timeout: 3000 });
  try {
    const sameOrigin = await element.evaluate((node, origin) => {
      const view = node.ownerDocument.defaultView;
      return globalThis.__xxtWorkInput(node) && view.origin === origin && view.location.origin === origin &&
        view.location.protocol === 'https:' && view.top.origin === origin;
    }, work.origin);
    if (!sameOrigin) fail('本地上传窗口与 HTTPS 作业页不同源，已停止上传');
    await element.setInputFiles(files, { timeout: 30000 });
  } finally {
    await element.dispose();
  }

  const until = Date.now() + 120000;
  let closedAt;
  const progress = picker.locator('#popUpload_scroll');
  while (Date.now() < until) {
    const open = (await visible(modal)).length;
    if (open) {
      const status = await progress.evaluateAll(nodes => nodes.map(el => globalThis.__xxtWorkText(el))).catch(async error => {
        if ((await visible(modal)).length) throw error;
        return [];
      });
      if (status.some(s => /失败|出错|错误|过大|超出|超过|不支持|已取消/.test(names.reduce((text, name) => text.replaceAll(name, ''), s)))) {
        fail('本地附件上传失败，请检查文件大小、格式及上传进度');
      }
    }
    const current = await editorNames(editor);
    const remaining = [...current];
    for (const old of before) {
      const index = remaining.indexOf(old);
      if (index < 0) fail('指定题目的原有附件发生变化');
      remaining.splice(index, 1);
    }
    if (new Set(remaining).size !== remaining.length || remaining.some(name => !names.includes(name))) {
      fail('指定题目新增附件的文件名不匹配或重复');
    }
    if (!open) {
      if (remaining.length === names.length) return;
      closedAt ??= Date.now();
      if (Date.now() - closedAt >= 4000) fail(`上传弹窗已关闭，指定题目仅核实 ${remaining.length}/${names.length} 个新增附件`);
    }
    await delay(200);
  }
  fail('未确认指定题目全部新增附件或上传弹窗仍未关闭');
}

export async function saveDraft(page) {
  const body = page.locator('body');
  const initial = await inspectPage(page, body, [], { snapshot: true });
  if (initial.submitted || initial.error || (await visible(page.locator(dialogs))).length) fail('暂存前页面状态异常');
  await click(workAction(page, /^暂时保存$/), '暂时保存');
  const until = Date.now() + 5000;
  while (Date.now() < until) {
    const state = await inspectPage(page, body, []);
    if (state.error || state.submitted) fail('暂时保存失败或作业状态异常');
    if (state.saved) return;
    await delay(100);
  }
  fail('已点击暂时保存，未见新的保存成功回执，请人工核对');
}

// 在浏览器里固定实际节点，点击时再核对一次，防止悬停或聚焦时出现另一个弹窗。
function submissionControl({ dialogs, prompt, signal, token }) {
  const visible = globalThis.__xxtVisible;
  const text = globalThis.__xxtWorkText;
  const controls = 'button,a,input[type=button],input[type=submit],[role=button],[role=link]';
  const label = el => (el instanceof HTMLInputElement ? el.value : text(el)).trim();
  const all = (root, selector) => [...root.querySelectorAll(selector)].filter(visible);
  function find() {
    const state = globalThis.__xxtSubmitStatus();
    if (state.submitted || state.error || state.unanswered) return;
    const modals = all(document, dialogs);
    let matches;
    if (prompt) {
      if (modals.length !== 1 || modals[0].closest('.questionLi,.edui-dialog')) return;
      const [box] = modals;
      const message = text(box, controls).replace(/^(?:温馨提示|系统提示|提示|信息|提交作业)\s*\n/, '').trim();
      if (!new RegExp(prompt).test(message)) return;
      matches = all(box, controls).filter(el => !/^(取消|返回|关闭|×|)$/.test(label(el)));
      if (!matches.every(el => /^(确定|确认|确认提交|确定提交|提交)$/.test(label(el)))) return;
    } else {
      if (modals.length) return;
      const outside = el => !el.closest('.questionLi,.edui-dialog');
      const submit = el => /^(提交作业|提交)$/.test(label(el));
      matches = all(document, '.completeBtn').filter(outside);
      if (!matches.length) matches = all(document, controls).filter(el => outside(el) && submit(el));
      if (!matches.every(submit)) return;
    }
    if (matches.length === 1 && !matches[0].closest(':disabled,[disabled],[aria-disabled=true],.disabled,[inert]')) return matches[0];
  }
  const button = find();
  if (!button) return null;
  button.addEventListener('click', event => {
    if (!event.isTrusted || find() !== button) {
      event.preventDefault();
      event.stopImmediatePropagation();
      return;
    }
    globalThis[signal](token);
  }, { capture: true, once: true });
  return button;
}

async function submitOnce(page, allowMissingReceipt = false, beforeSubmit) {
  const body = page.locator('body');
  const status = () => inspectPage(page, body, [], { submitting: true });
  let phase = 'before', unexpected = false, receipt = false;
  // 原生 confirm 会阻塞页面，必须在可信 click 捕获阶段发信号，不能在定位按钮时放行。
  const signal = `__xxtClick_${randomUUID()}`;
  const submitToken = randomUUID(), confirmToken = randomUUID();
  async function press(confirm) {
    if (confirm) phase = 'confirming';
    const handle = await page.evaluateHandle(submissionControl, {
      dialogs: submitDialogs, prompt: confirm && confirmWork.source, signal, token: confirm ? confirmToken : submitToken,
    });
    try {
      const button = handle.asElement();
      if (!button) fail(confirm ? '弹窗缺少明确的作业提交确认信息或唯一确认按钮' : '找不到唯一的提交作业按钮');
      if (!confirm) {
        await page.exposeFunction(signal, token => {
          if (phase === 'before' && token === submitToken) phase = 'submitted';
          else if (phase === 'confirming' && token === confirmToken) phase = 'confirmed';
          else unexpected = true;
        });
      }
      if (unexpected) fail('出现非预期的提交对话框');
      if (!confirm) await beforeSubmit?.();
      attempted.add(page);
      await button.click({ timeout: 3500 });
      if (phase === 'before' || phase === 'confirming') fail('未核实提交按钮的点击，请人工核对，勿重复提交');
    } finally { await handle.dispose(); }
  }
  const onDialog = async dialog => {
    const message = dialog.message().trim();
    const expected = (phase === 'submitted' || phase === 'confirmed') && !unexpected && !receipt;
    const accept = expected && phase === 'submitted' && dialog.type() === 'confirm' && confirmWork.test(message);
    if (accept) phase = 'confirmed';
    else if (expected && dialog.type() === 'alert' && submitReceipt.test(message)) receipt = true;
    else unexpected = true;
    await (accept ? dialog.accept() : dialog.dismiss()).catch(() => { unexpected = true; });
  };
  page.on('dialog', onDialog);
  try {
    const initial = await status();
    if (initial.error || initial.submitted || initial.unanswered || initial.open) fail('提交前页面状态已变化，请人工核对');
    await press(false);
    const until = Date.now() + 10000;
    while (true) {
      let state;
      try {
        state = await status();
      } catch (error) {
        // 跳转可能跨过一次采样，只在新文档继续读取回执。
        if (Date.now() >= until || !/Execution context was destroyed|navigation|__xxtVisible is not a function/.test(error.message)) throw error;
        await delay(150);
        continue;
      }
      if (unexpected) fail('出现非预期的提交对话框');
      if (state.error) fail(`提交异常：${state.error}`);
      if (state.unanswered) fail('出现未答题警告，请人工核对');
      if (state.open && !state.modalReceipt) {
        if (phase !== 'submitted' || receipt || state.submitted) fail('提交后出现非预期弹窗，请人工核对');
        await press(true);
      } else if (state.submitted || state.modalReceipt || receipt) {
        return { submitted: true, receipt: true };
      } else if (Date.now() >= until) {
        if (allowMissingReceipt && phase === 'confirmed') return { submitted: true, receipt: false };
        fail('已尝试提交，未见明确成功提示，请人工核对，勿重复提交');
      }
      await delay(150);
    }
  } finally {
    page.off('dialog', onDialog);
  }
}

function begin(page) {
  if (busy.has(page) || attempted.has(page)) fail('该页面正在处理或已尝试提交，请勿重复操作');
  busy.add(page);
}

export async function submitSavedWork(page, beforeSubmit) {
  begin(page);
  try {
    return await submitOnce(page, true, beforeSubmit);
  } catch (error) {
    if (error instanceof ManualError || (beforeSubmit && !attempted.has(page))) throw error;
    fail('提交及回执核验失败，请人工核对，勿重复提交');
  } finally {
    busy.delete(page);
  }
}

export async function uploadWork(page, { files, existing, submit = false, question } = {}) {
  begin(page);
  let stage = '读取作业附件';
  try {
    const draft = existing !== undefined;
    if (draft) {
      if (submit !== true || files !== undefined) fail('提交已暂存附件须明确提交且不得同时选择本地文件');
      if (!Array.isArray(existing) || !existing.length || existing.some(name =>
        typeof name !== 'string' || !name.trim() || /[\\/\x00-\x1f]/.test(name) || name === '.' || name === '..')) {
        fail('请提供有效的已暂存附件文件名列表');
      }
    } else if (!Array.isArray(files) || !files.length) fail('请选择作业附件');
    const names = draft ? [...existing] : files.map(file => basename(file));
    if (new Set(names).size !== names.length) fail('附件文件名重复');
    for (const file of files ?? []) {
      const info = await stat(file);
      if (!info.isFile()) fail('附件不是普通文件');
      if (info.size > 500 * 1024 * 1024) fail('单个附件超过 500 MB');
    }
    stage = '检查作业编辑页面';
    const initial = await inspectPage(page, page.locator('body'), []);
    if (initial.submitted) fail('页面已有提交记录，请人工核对');
    if (initial.error) fail(`页面已有异常：${initial.error}`);
    if ((await visible(page.locator(dialogs))).length) fail('页面已有未处理的弹窗');
    const questions = await visibleQuestions(page);
    const count = questions.length;
    if (draft && !count) fail('仅支持在题目编辑器中提交已暂存附件');
    if (count || question !== undefined || page.url().includes('/mooc-ans/mooc2/work/dowork')) {
      if (question === undefined && count === 1) question = 1;
      if (!Number.isInteger(question) || question < 1 || question > count) fail(`请指定有效题号（从 1 起，当前共 ${count} 题）`);
      stage = `第 ${question} 题本地上传或附件核验`;
      const target = questions[question - 1];
      if (draft) await verifyExisting(target, names);
      else await attachEditor(page, target, files, names);
      if (submit !== true) {
        stage = '暂时保存及回执核验';
        await saveDraft(page);
      }
    } else {
      stage = '附件上传及核验';
      await attach(page, files, names);
    }
    if (submit === true) {
      stage = '提交及回执核验';
      await submitOnce(page);
    }
    return { files: names, submitted: submit === true };
  } catch (error) {
    if (error instanceof ManualError) throw error;
    fail(`${stage}失败，请人工核对${attempted.has(page) ? '，勿重复提交' : ''}`);
  } finally {
    busy.delete(page);
  }
}
