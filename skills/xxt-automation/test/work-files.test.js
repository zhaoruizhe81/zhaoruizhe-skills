import { before, after, test } from 'node:test';
import assert from 'node:assert/strict';
import { chromium } from 'playwright';
import { submitSavedWork, uploadWork } from '../src/work-files.js';

let browser;
before(async () => { browser = await chromium.launch({ channel: 'chromium', headless: true }); });
after(() => browser?.close());

const files = ['README.md', 'package.json'];
const input = `<input type=file multiple hidden onchange="record(this)"><ul></ul>`;
async function fixture(t, html, status = '上传成功', workUrl) {
  const page = await browser.newPage({ offline: true });
  t.after(() => page.close());
  if (workUrl) {
    await page.route('**/*', route => {
      const url = new URL(route.request().url());
      const body = url.pathname === '/dialogs/attachment_new/attachment.html' ? `
        <button onclick='parent.actions.push(1)'>云盘</button>
        <div id=pickfiles2 hidden><input type=file multiple onchange='parent.actions.push(2)'></div>
        <div id=pickfiles><input type=file multiple hidden></div><div id=popUpload_scroll></div>` : '<body></body>';
      return route.fulfill({ contentType: 'text/html; charset=utf-8', body });
    });
    await page.goto(workUrl);
  }
  await page.setContent(`<script>
    window.actions = [];
    document.addEventListener('click', e => actions.push(e.target.id), true);
    function record(input) {
      for (const file of input.files) {
        actions.push(file.name);
        const row = document.createElement('li');
        row.innerHTML = '<span></span><b>上传中</b>';
        row.firstChild.textContent = file.name;
        input.nextElementSibling.append(row);
        setTimeout(() => row.lastChild.textContent = '${status}', 30);
      }
    }
  </script>${html}<button id=wrong>确定</button><button id=other>提交评论</button>`);
  return page;
}
const actions = page => page.evaluate(() => window.actions);

test('纯答案优先点击唯一可见的 completeBtn，确认一次，和附件共享并发及重试保护', async t => {
  const page = await fixture(t, `<button id=decoy>提交</button><a class=completeBtn style="opacity:0">提交</a>
    <div class=questionLi><button>提交</button><p>提交成功</p></div>
    <a class=completeBtn id=send onclick="if(confirm('确认提交？')) result.hidden=false">提交</a>
    <p id=result hidden>作业提交成功！</p>`);
  const pending = submitSavedWork(page);
  await assert.rejects(uploadWork(page, { files }), { code: 'MANUAL', message: /重复/ });
  await assert.rejects(submitSavedWork(page), { code: 'MANUAL', message: /重复/ });
  assert.deepEqual(await pending, { submitted: true, receipt: true });
  await assert.rejects(uploadWork(page, { files }), { code: 'MANUAL', message: /重复/ });
  await assert.rejects(submitSavedWork(page), { code: 'MANUAL', message: /重复/ });
  assert.deepEqual(await actions(page), ['send']);
});

test('纯答案只点击学习通弹窗内的唯一确认，识别新回执', async t => {
  const page = await fixture(t, `<button id=send onclick="box.hidden=false">提交作业</button>
    <div id=box class=popDiv hidden><h3>提示</h3><p>确认提交？</p><a>取消</a>
      <a id=yes onclick="box.hidden=true; result.hidden=false">确定</a></div>
    <div class=layui-layer id=result hidden>提交成功</div>`);
  assert.deepEqual(await submitSavedWork(page), { submitted: true, receipt: true });
  assert.deepEqual(await actions(page), ['send', 'yes']);
});

for (const extra of ['<p>已提交</p>', '<div class=popDiv>确认提交？<button>确定</button></div>',
  '<a class=completeBtn>提交</a>', '<button class=completeBtn>提交评论</button>']) {
  test(`纯答案在旧回执、旧弹窗或提交按钮歧义时停止 ${extra}`, async t => {
    const page = await fixture(t, `<button id=send class=completeBtn>提交</button>${extra}`);
    await assert.rejects(submitSavedWork(page), { code: 'MANUAL' });
    assert.deepEqual(await actions(page), []);
  });
}

test('提交按钮悬停时的原生确认要取消，即使文案准确', async t => {
  const page = await fixture(t, `<button id=send onmouseenter="if(confirm('确认提交？')) actions.push('early')"
    onclick="if(confirm('确认提交？')) actions.push('accepted')">提交</button>`);
  await assert.rejects(submitSavedWork(page), { code: 'MANUAL' });
  assert.deepEqual(await actions(page), ['send']);
});

for (const notice of ['作业提交成功', '还有 1 道题未作答']) {
  test(`聚焦后才出现的提示也会阻止提交 ${notice}`, async t => {
    const page = await fixture(t, `<p id=notice hidden>${notice}</p>
      <button id=send onfocus="notice.hidden=false" onclick="actions.push('bad')">提交</button>`);
    await assert.rejects(submitSavedWork(page), { code: 'MANUAL' });
    assert.ok(!(await actions(page)).includes('bad'));
    await assert.rejects(submitSavedWork(page), { code: 'MANUAL', message: /重复/ });
  });
}

test('没有未答题时识别确认后的原生成功提示', async t => {
  const page = await fixture(t, `<p>还有 0 道题未作答</p><button id=send
    onclick="if(confirm('确定提交？')) alert('提交成功！')">提交</button>`);
  assert.deepEqual(await submitSavedWork(page), { submitted: true, receipt: true });
  assert.deepEqual(await actions(page), ['send']);
});

for (const content of ['<p>还有 2 道题未作答</p><p>确认提交？</p>', '<p>删除答案？</p><p>确认提交？</p>',
  '<p>确认提交？</p><button>确认提交</button>', '<p>提交其他作业？</p>']) {
  test(`纯答案拒绝警告或歧义弹窗 ${content}`, async t => {
    const page = await fixture(t, `<button id=send onclick="box.showModal()">提交</button>
      <dialog id=box>${content}<button id=yes>确定</button></dialog>`);
    await assert.rejects(submitSavedWork(page), { code: 'MANUAL' });
    await assert.rejects(submitSavedWork(page), { code: 'MANUAL', message: /重复/ });
    assert.deepEqual(await actions(page), ['send']);
  });
}

for (const handler of ["if(confirm('还有题目未答，确认提交？')) actions.push('bad')",
  "if(confirm('确认提交？') && confirm('确认提交？')) actions.push('bad')",
  "if(confirm('确认提交？')) box.showModal()", "if(confirm('确认提交？')) result.textContent='作业提交失败'"]) {
  test(`纯答案拒绝原生警告、二次确认和失败提示 ${handler}`, async t => {
    const page = await fixture(t, `<button id=send onclick="${handler}">提交</button><p id=result></p>
      <dialog id=box><p>确认提交？</p><button id=yes>确认</button></dialog>`);
    await assert.rejects(submitSavedWork(page), { code: 'MANUAL', message: /对话框|弹窗|提交失败/ });
    await assert.rejects(submitSavedWork(page), { code: 'MANUAL', message: /重复/ });
    assert.deepEqual(await actions(page), ['send']);
  });
}

test('仅纯答案明确确认后可无回执返回，跳转和原页均只提交一次', async t => {
  const page = await fixture(t, `<button id=send onclick="box.showModal()">提交</button>
    <dialog id=box><p>确认提交？</p><button id=yes onclick="box.close()">确认提交</button></dialog>`);
  const redirect = await fixture(t, `<button id=send onclick="if(confirm('确认提交？')) location.href='/list'">提交</button>`,
    '上传成功', 'https://work.invalid/edit');
  const silent = await fixture(t, '<button id=send onclick="this.remove()">提交</button>');
  const attachment = await fixture(t, input + `<button id=send onclick="confirm('确认提交作业？')">提交</button>`);
  const [same, moved] = await Promise.all([submitSavedWork(page), submitSavedWork(redirect),
    assert.rejects(submitSavedWork(silent), { code: 'MANUAL', message: /未见明确成功/ }),
    assert.rejects(uploadWork(attachment, { files, submit: true }), { code: 'MANUAL', message: /未见明确成功/ })]);
  assert.deepEqual(same, { submitted: true, receipt: false });
  assert.deepEqual(moved, same);
  assert.equal(redirect.url(), 'https://work.invalid/list');
  assert.deepEqual(await actions(page), ['send', 'yes']);
  assert.deepEqual(await actions(silent), ['send']);
  assert.deepEqual(await actions(attachment), [...files, 'send']);
  for (const target of [page, redirect, silent, attachment]) {
    await assert.rejects(submitSavedWork(target), { code: 'MANUAL', message: /重复/ });
  }
});

async function workPage(t, mode = 'save') {
  const question = i => `<section class=questionLi>
    <button id=wrongSave>暂时保存</button><button id=wrongSubmit>提交</button>
    <div class=edui-for-attachment_new><button id=q${i} class=edui-button-body onclick="box.hidden=false">附件</button></div>
    <iframe id=ueditor_${i} srcdoc="<body></body>"></iframe></section>`;
  const page = await fixture(t, `<a id=save>暂时保存</a><a id=send>提交</a><p id=result></p>
    ${question(1)}${question(2)}<input type=file id=decoy onchange="actions.push('wrong')">
    <div class=edui-dialog hidden id=box><iframe id=picker src="/dialogs/attachment_new/attachment.html"></iframe></div>`,
  '上传成功', `${mode === 'http' ? 'http' : 'https'}://work.invalid/mooc-ans/mooc2/work/dowork`);
  await page.evaluate(({ mode, files }) => {
    const add = (i, name) => {
      const doc = document.getElementById('ueditor_' + i).contentDocument;
      const card = doc.createElement('iframe');
      card.className = 'attach-iframe';
      card.srcdoc = `<div class=attach>${name}<br>1.25 KB</div>`;
      doc.body.append(card);
    };
    add(1, files[0]);
    add(2, mode === 'existing' ? files[0] : '旧附件.pdf');
    const doc = picker.contentDocument;
    const progress = doc.getElementById('popUpload_scroll');
    doc.querySelector('#pickfiles input').onchange = event => {
      const names = Array.from(event.target.files, file => file.name);
      actions.push(...names);
      progress.textContent = '正在上传 50%';
      setTimeout(() => {
        if (mode === 'error') {
          progress.textContent = '上传失败 /private/secret/path';
          return;
        }
        progress.textContent = '100%';
        add(2, names[0]);
        setTimeout(() => {
          add(mode === 'otherQuestion' ? 1 : 2, mode === 'wrong' ? names[1] + '.bak' : names[1]);
          box.hidden = true;
        }, 250);
      }, 50);
    };
    if (mode === 'stale') result.textContent = '保存成功';
    save.onclick = () => {
      if (ueditor_2.contentDocument.querySelectorAll('.attach-iframe').length !== 3) actions.push('early');
      if (mode === 'save') setTimeout(() => result.textContent = '暂时保存成功！', 100);
      if (mode === 'saveError') result.textContent = '保存失败 /secret/path';
    };
    send.onclick = () => { if (confirm('确认提交作业？')) result.textContent = '作业提交成功'; };
  }, { mode, files });
  return page;
}

test('已暂存附件按完整集合核对，顺序无关且无需本地文件', async t => {
  const page = await workPage(t);
  await uploadWork(page, { files, question: 2 });
  const existing = [files[1], '旧附件.pdf', files[0]];
  const options = { question: 2, submit: true, existing };
  for (const expected of [files, [...existing, '多余.pdf'], [...files, '旧附件.PDF'], [files[0], files[0], files[1]]]) {
    await assert.rejects(uploadWork(page, { ...options, existing: expected }), { code: 'MANUAL', message: /不一致|重复/ });
  }
  await assert.rejects(uploadWork(page, { ...options, question: 1 }), { code: 'MANUAL', message: /不一致/ });
  assert.deepEqual(await uploadWork(page, options), { files: existing, submitted: true });
  await assert.rejects(uploadWork(page, options), { code: 'MANUAL', message: /重复/ });
  assert.deepEqual(await actions(page), ['q2', ...files, 'save', 'send']);
});

test('已暂存题内有重复附件时即使总数相同也停止', async t => {
  const page = await workPage(t);
  await page.evaluate(() => {
    const body = ueditor_2.contentDocument.body;
    body.append(body.querySelector('iframe').cloneNode(true));
  });
  await assert.rejects(uploadWork(page, { existing: ['旧附件.pdf', '另一份.pdf'], question: 2, submit: true }),
    { code: 'MANUAL', message: /不一致/ });
  assert.deepEqual(await actions(page), []);
});

test('已暂存提交拒绝混合参数、路径、空列表、隐式提交及普通输入框', async t => {
  const page = await fixture(t, input + '<button id=send>提交</button>');
  const options = { existing: ['旧附件.pdf'], submit: true };
  for (const change of [{ files }, { existing: ['dir/a.pdf'] }, { existing: [] }, { submit: 'true' }, {}]) {
    await assert.rejects(uploadWork(page, { ...options, ...change }), { code: 'MANUAL' });
  }
  assert.deepEqual(await actions(page), []);
});

test('上传入口 src 保持同源但实际文档已跨站时不交付文件', async t => {
  const page = await workPage(t);
  const picker = page.frames().find(frame => frame.url().endsWith('/dialogs/attachment_new/attachment.html'));
  await picker.goto('https://other.invalid/dialogs/attachment_new/attachment.html');
  assert.equal(await page.locator('#picker').getAttribute('src'), '/dialogs/attachment_new/attachment.html');
  await assert.rejects(uploadWork(page, { files, question: 2 }), { code: 'MANUAL', message: /不同源/ });
  assert.equal(await picker.locator('#pickfiles input').evaluate(el => el.files.length), 0);
  assert.deepEqual(await actions(page), ['q2']);
});

test('同源 HTTP 上传入口仍须停止', async t => {
  const page = await workPage(t, 'http');
  await assert.rejects(uploadWork(page, { files, question: 2 }), { code: 'MANUAL', message: /HTTPS/ });
  assert.deepEqual(await actions(page), []);
});

test('多题仅使用指定题本地上传，等全部卡片插入后暂存并核实回执', async t => {
  const page = await workPage(t);
  for (const question of [undefined, 0, 1.5, 3, '2']) {
    await assert.rejects(uploadWork(page, { files, question }), { code: 'MANUAL', message: /题号/ });
  }
  assert.deepEqual(await uploadWork(page, { files, question: 2 }), { files, submitted: false });
  await assert.rejects(uploadWork(page, { files, question: 2 }), { code: 'MANUAL', message: /同名/ });
  assert.deepEqual(await actions(page), ['q2', ...files, 'save']);
});

test('多题明确提交跳过暂存，沿用作业确认与成功核验', async t => {
  const page = await workPage(t);
  assert.deepEqual(await uploadWork(page, { files, question: 2, submit: true }), { files, submitted: true });
  assert.deepEqual(await actions(page), ['q2', ...files, 'send']);
});

for (const [mode, message, expected] of [
  ['existing', /同名/, []], ['error', /上传失败/, ['q2', ...files]],
  ['wrong', /不匹配/, ['q2', ...files]], ['stale', /未见新的保存成功/, ['q2', ...files, 'save']],
  ['saveError', /保存失败/, ['q2', ...files, 'save']],
  ['otherQuestion', /仅核实 1\/2/, ['q2', ...files]],
]) {
  test(`多题异常停止且不泄露路径 ${mode}`, async t => {
    const page = await workPage(t, mode);
    await assert.rejects(uploadWork(page, { files, question: 2 }), error => {
      assert.equal(error.code, 'MANUAL');
      assert.match(error.message, message);
      assert.doesNotMatch(error.message, /secret|private|path/);
      return true;
    });
    assert.deepEqual(await actions(page), expected);
  });
}

test('文件读取错误不暴露本地路径和系统错误', async t => {
  const page = await fixture(t, input);
  await assert.rejects(uploadWork(page, { files: ['secret/missing.txt'] }), error => {
    assert.equal(error.code, 'MANUAL');
    assert.doesNotMatch(error.message, /secret|missing|ENOENT|stat/);
    return true;
  });
  assert.deepEqual(await actions(page), []);
});

test('只上传，未明确传 true 时不提交，重复调用不重传', async t => {
  const page = await fixture(t, input + '<button id=submit>提交</button>');
  assert.deepEqual(await uploadWork(page, { files }), { files, submitted: false });
  await assert.rejects(uploadWork(page, { files }), { code: 'MANUAL', message: /同名/ });
  assert.deepEqual(await actions(page), files);
});

test('添加附件弹窗只点击内部确定，单选输入框逐个上传', async t => {
  const page = await fixture(t, `<button id=add onclick="box.showModal()">添加附件</button>
    <dialog id=box>添加附件${input.replace('multiple', '')}
      <button id=ok onclick="document.body.append(box.querySelector('ul')); box.close()">确定</button>
    </dialog><button id=submit>提交作业</button>`);
  assert.deepEqual(await uploadWork(page, { files, submit: 'true' }), { files, submitted: false });
  assert.deepEqual(await actions(page), ['add', ...files, 'ok']);
});

test('明确提交且出现新成功证据，拒绝重入与重复提交', async t => {
  const page = await fixture(t, input + `<button id=send onclick="box.showModal()">提交作业</button>
    <dialog id=box><p>确定提交作业？</p><button id=yes onclick="box.close(); result.hidden=false">确定</button></dialog>
    <div id=result hidden>提交成功</div>`);
  const pending = uploadWork(page, { files, submit: true });
  await assert.rejects(uploadWork(page, { files, submit: true }), { code: 'MANUAL' });
  assert.deepEqual(await pending, { files, submitted: true });
  await assert.rejects(uploadWork(page, { files, submit: true }), { code: 'MANUAL' });
  assert.deepEqual(await actions(page), [...files, 'send', 'yes']);
});

test('上传失败时其他附件成功也不提交', async t => {
  const page = await fixture(t, input + '<li>other.txt 上传成功</li><button id=send>提交</button>', '上传失败');
  await assert.rejects(uploadWork(page, { files, submit: true }), { code: 'MANUAL', message: /上传失败/ });
  assert.deepEqual(await actions(page), files);
});

test('旧成功提示、歧义输入框或同名路径均在上传前停止', async t => {
  const page = await fixture(t, input + '<div id=result>作业提交成功</div>');
  await assert.rejects(uploadWork(page, { files, submit: true }), { code: 'MANUAL', message: /提交记录/ });
  await page.setContent(input + input);
  await assert.rejects(uploadWork(page, { files }), { code: 'MANUAL', message: /输入框/ });
  await assert.rejects(uploadWork(page, { files: [files[0], files[0]] }), { code: 'MANUAL', message: /重复/ });
  assert.deepEqual(await actions(page), []);
});

test('原生确认框仅接受明确的作业提交请求', async t => {
  const page = await fixture(t, input + `<button id=send onclick="if(confirm('是否提交作业？')) result.textContent='已提交'">提交</button><p id=result></p>`);
  assert.deepEqual(await uploadWork(page, { files, submit: true }), { files, submitted: true });
  assert.deepEqual(await actions(page), [...files, 'send']);
});

test('行内文件名完整匹配，按钮改名或消失不代表提交成功', async t => {
  const page = await fixture(t, `<li>README.md.bak 上传成功</li>
    <input type=file onchange="document.querySelector('p').textContent=this.files[0].name+' 上传成功'"><p></p>
    <button id=send onclick="this.textContent='已提交'">提交作业</button>`);
  await assert.rejects(uploadWork(page, { files: [files[0]], submit: true }), { code: 'MANUAL', message: /未见明确成功/ });
  assert.deepEqual(await actions(page), ['send']);
});

test('添加附件按钮隐式提交表单时不点击', async t => {
  const page = await fixture(t, '<form><button id=add>添加附件</button></form>');
  await assert.rejects(uploadWork(page, { files }), { code: 'MANUAL', message: /表单/ });
  assert.deepEqual(await actions(page), []);
});

test('隐藏题目、透明编辑器与附件模板不占题号，也不提供提交依据', async t => {
  const page = await workPage(t);
  await page.locator('#ueditor_2').contentFrame().locator('iframe.attach-iframe').contentFrame()
    .locator('.attach').waitFor({ state: 'visible', timeout: 3000 });
  await page.evaluate(() => {
    document.body.insertAdjacentHTML('afterbegin', `<section hidden class=questionLi></section>
      <div style="opacity:0"><section class=questionLi>模板</section><button>提交</button>
      <p>提交失败</p><p>已提交</p><div class=modal>提示</div></div>`);
    ueditor_2.insertAdjacentHTML('beforebegin', '<iframe id=ueditor_template style="opacity:0"></iframe>');
    const doc = ueditor_2.contentDocument;
    doc.body.insertAdjacentHTML('afterbegin', '<iframe class=attach-iframe style="opacity:0"></iframe>');
    doc.querySelector('iframe:last-child').contentDocument.body.insertAdjacentHTML('afterbegin',
      '<div style="opacity:0"><div class=attach>透明.pdf<br>1 KB</div></div>');
  });
  const options = { existing: ['透明.pdf'], question: 2, submit: true };
  await assert.rejects(uploadWork(page, options), { code: 'MANUAL', message: /不一致/ });
  await uploadWork(page, { ...options, existing: ['旧附件.pdf'] });
  assert.deepEqual(await actions(page), ['send']);
});

test('透明上传 iframe 不接收文件', async t => {
  const page = await workPage(t);
  await page.evaluate(() => { picker.style.opacity = '0'; });
  await assert.rejects(uploadWork(page, { files, question: 2 }), { code: 'MANUAL' });
  assert.deepEqual(await actions(page), ['q2']);
});

test('旧保存提示仍在时识别新增回执，忽略透明失败和暂存按钮', async t => {
  const page = await workPage(t);
  await page.evaluate(() => document.body.insertAdjacentHTML('afterbegin',
    '<p>已保存</p><div style="opacity:0"><button>暂时保存</button><p>保存失败</p></div>'));
  await uploadWork(page, { files, question: 2 });
  assert.deepEqual(await actions(page), ['q2', ...files, 'save']);
});

test('旧保存回执短暂隐藏后恢复，透明新回执也不算成功', async t => {
  const page = await workPage(t, 'stale');
  await page.evaluate(() => {
    save.onclick = () => {
      result.hidden = true;
      setTimeout(() => {
        result.hidden = false;
        document.body.insertAdjacentHTML('beforeend', '<p style="opacity:0">暂存成功</p>');
      }, 300);
    };
  });
  await assert.rejects(uploadWork(page, { files, question: 2 }), { code: 'MANUAL', message: /未见新的保存成功/ });
  assert.deepEqual(await actions(page), ['q2', ...files, 'save']);
});

test('隐藏容器的文件框与透明上传成功文字均无效', async t => {
  const page = await fixture(t, `<div hidden>${input}</div><div style="opacity:0">${input}</div>
    <input type=file hidden onchange="row.hidden=false; setTimeout(()=>row.dataset.status='failed',350)">
    <li id=row hidden>README.md <span style="opacity:0">上传成功</span></li><button id=send>提交</button>`);
  await assert.rejects(uploadWork(page, { files: [files[0]], submit: true }), { code: 'MANUAL', message: /上传失败/ });
  assert.deepEqual(await actions(page), []);
});

test('弹窗中的透明确认文案与透明成功提示均不触发确认', async t => {
  const page = await fixture(t, input + `<button id=send onclick="box.showModal()">提交</button>
    <dialog id=box><p>删除附件？</p><div style="opacity:0"><p>确认提交作业？</p><p>提交成功</p></div>
    <button id=bad>确定</button></dialog>`);
  await assert.rejects(uploadWork(page, { files, submit: true }), { code: 'MANUAL', message: /弹窗/ });
  assert.deepEqual(await actions(page), [...files, 'send']);
});

test('提交跳转后从新文档读取可见回执', async t => {
  const page = await fixture(t, input + '<button id=send onclick="location.href=\'/result\'">提交</button>',
    '上传成功', 'https://work.invalid/edit');
  await page.route('**/result', route => route.fulfill({ contentType: 'text/html; charset=utf-8',
    body: '<div style="opacity:0"><p>提交失败</p></div><p>提交成功</p>' }));
  assert.deepEqual(await uploadWork(page, { files, submit: true }), { files, submitted: true });
  assert.equal(page.url(), 'https://work.invalid/result');
});

test('打开上传弹窗才显示的旧同名记录阻止交付文件', async t => {
  const page = await fixture(t, `<button id=add onclick="box.showModal()">添加附件</button>
    <dialog id=box>添加附件${input}<li>README.md 上传成功</li></dialog>`);
  await assert.rejects(uploadWork(page, { files }), { code: 'MANUAL', message: /同名/ });
  assert.deepEqual(await actions(page), ['add']);
});

for (const handler of ["if(confirm('确定删除作业？')) actions.push('bad')", 'box.showModal()', "result.textContent='提交失败'"]) {
  test(`提交异常时停止并阻止重试 ${handler}`, async t => {
    const page = await fixture(t, input + `<button id=send onclick="${handler}">提交</button><p id=result></p>
      <dialog id=box><p>是否删除附件？</p><button id=bad>确定</button></dialog>`);
    await assert.rejects(uploadWork(page, { files, submit: true }), { code: 'MANUAL', message: /对话框|弹窗|提交失败/ });
    await assert.rejects(uploadWork(page, { files, submit: true }), { code: 'MANUAL', message: /重复/ });
    assert.deepEqual(await actions(page), [...files, 'send']);
  });
}
