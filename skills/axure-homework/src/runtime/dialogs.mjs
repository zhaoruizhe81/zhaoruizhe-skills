import { basename } from 'node:path';

// 只识别 AX 暴露的语义。未知模态、恢复、另存和升级均留给操作者处理。
export function classifyDialog(window) {
  const { title, controls = [] } = window;
  const labels = controls.filter(c => c.role === 'AXStaticText').map(c => c.value || c.title);
  const buttons = controls.filter(c => c.role === 'AXButton');
  const text = [title, ...labels, ...buttons.map(c => c.title)].join('\n');
  if (/report (?:an )?error|exception|corrupt|cannot be accessed|error occurred|报告错误|错误报告|损坏|发生错误|异常/i.test(text)) return 'error';
  if (/recover|restore|backup|back up|did not (?:close|shut down)|恢复|备份|未正常关闭/i.test(text)) return 'recovery';
  if (/upgrad|newer version|earlier version|升级|更高版本|旧版本/i.test(text)) return 'upgrade';
  if (/save as|save changes|overwrite|replace existing|保存|另存|覆盖|替换/i.test(text)) return 'save';
  if (/axure\s*(cloud|云)|publish to (?:the )?cloud|发布到云|云端|上传/i.test(text)) return 'cloud';
  if (/^(?:发布项目|Publish Project|Generate HTML Files|生成HTML文件)$/i.test(title)) return 'publish';
  return 'unknown';
}

const localButton = /^(?:Publish Locally|发布到本地)$/i;

function localAction(dialog, { file, output }) {
  const { controls } = dialog;
  const names = [basename(file), basename(file).slice(0, -3)];
  const labels = controls.filter(c => c.role === 'AXStaticText').map(c => c.value || c.title);
  const projects = labels.filter(s => /^Publishing /i.test(s));
  if (projects.length !== 1 || !names.some(n => projects[0] === `Publishing "${n}" locally to:`)) {
    return { stop: 'unverified-project' };
  }
  const fields = controls.filter(c => c.role === 'AXTextField' || c.role === 'AXComboBox');
  if (fields.length !== 1 || fields[0].value !== output) return { stop: 'unverified-directory' };
  const buttons = controls.filter(c => c.role === 'AXButton' && localButton.test(c.title));
  if (buttons.length !== 1 || !buttons[0].enabled) return { stop: 'unverified-button' };
  return { press: 'local', title: buttons[0].title };
}

const generators = {
  9: ['生成HTML文件...(H)', 'Generate HTML Files...', 'Generate HTML Files…'],
  11: ['生成原型文件(G)...', 'Generate Prototype Files...', 'Generate Prototype Files…', 'Generate HTML Files...'],
};

// 纯状态转移。只有菜单和已核验的本地按钮两种动作，动作均只发一次。
export function decide(snapshot, request, stage = 'ready', pid) {
  const { version, file } = request;
  if (snapshot.version !== version || !snapshot.pid || (pid && pid !== snapshot.pid)) return { stop: 'host-changed' };
  const dialogs = snapshot.windows.filter(w => w.kind === 'dialog');
  for (const dialog of dialogs) {
    const reason = classifyDialog(dialog);
    if (reason !== 'publish') return { stop: reason };
  }
  const docs = snapshot.windows.filter(w => w.kind === 'document');
  if (docs.length !== 1 || dialogs.length > 1 || docs.length + dialogs.length !== snapshot.windows.length) {
    return { stop: 'ambiguous-windows' };
  }
  if (docs[0].path !== file || docs[0].edited) return { stop: 'wrong-document' };
  // 发布后浏览器可能接管前台。此时仅采样，不再发送任何 GUI 动作。
  if (stage === 'output') return dialogs.length ? { wait: true } : { check: true };
  if (!snapshot.active || !(dialogs[0] ?? docs[0]).focused) return { stop: 'focus-lost' };
  if (dialogs.length) return localAction(dialogs[0], request);
  if (stage === 'dialog') return { wait: true };
  if (stage !== 'ready' || !docs[0].main) return { stop: 'not-main' };
  const items = snapshot.menu.filter(m => generators[version].includes(m.title));
  if (items.length !== 1 || !items[0].enabled) return { stop: 'unverified-menu' };
  return { press: 'menu', title: items[0].title };
}
