import { once } from 'node:events';
import { createReadStream } from 'node:fs';
import { realpath, rm, stat } from 'node:fs/promises';
import { createServer } from 'node:http';
import { extname, isAbsolute, join, relative, sep } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { launchChrome } from '../../scripts/zee-rp/studio/cdp.mjs';

const types = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png', '.gif': 'image/gif',
  '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.woff': 'font/woff', '.woff2': 'font/woff2',
};

async function localFile(root, name) {
  const file = await realpath(join(root, name));
  const path = relative(root, file);
  if (isAbsolute(path) || path === '..' || path.startsWith(`..${sep}`) || !(await stat(file)).isFile()) {
    throw new Error(`无效的发布文件 ${name}`);
  }
  return file;
}

function publication(root) {
  const server = createServer(async (req, res) => {
    try {
      if (req.method !== 'GET' || req.headers.host !== `127.0.0.1:${server.address()?.port}`) {
        return res.writeHead(403).end();
      }
      const name = decodeURIComponent(req.url.split('?')[0].slice(1));
      const file = await localFile(root, name);
      res.setHeader('Content-Type', types[extname(file).toLowerCase()] ?? 'application/octet-stream');
      // 发布页引用的在线字体不应拖慢或改变本地验收。
      res.setHeader('Content-Security-Policy', "default-src 'self' data: blob: 'unsafe-inline' 'unsafe-eval'");
      const stream = createReadStream(file);
      res.on('close', () => stream.destroy());
      stream.on('error', () => res.destroy()).pipe(res);
    } catch {
      res.writeHead(404).end();
    }
  });
  return server;
}

// 该函数在发布页执行。选择器和值作为 JSON 参数传入，不拼接为脚本。
function widgetOperation({ selector, property, event, value }) {
  function load(node) {
    // Axure 的 OnLoad 由发布脚本分发，重新加载整页会额外重置表单和面板。
    if (window.$axure?.internal) {
      const id = node === window ? '' : node.closest('.ax_default')?.id ?? node.id;
      if (node !== window && !id) throw new Error(`${selector} 缺少 Axure 元件 ID`);
      window.$axure.internal(ax => ax.event.raiseSyntheticEvent(id, 'onLoad', true));
    } else node.dispatchEvent(new Event('load'));
  }
  if (event === 'load' && !selector) return load(window);
  const visible = node => {
    const box = node.getBoundingClientRect();
    return box.width > 0 && box.height > 0 && node.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true });
  };
  const matches = [...document.querySelectorAll(selector)];
  const shown = matches.filter(visible);
  if (property === 'visible' && matches.length === 1 && !shown.length) return false;
  if (shown.length !== 1) throw new Error(`${selector} 匹配 ${matches.length} 个节点，可见 ${shown.length} 个，要求唯一可见`);
  const node = shown[0];
  if (property === 'visible') return true;
  if (event === 'load') return load(node);
  if (property === 'state') {
    const states = [...node.querySelectorAll(':scope > .panel_state')].filter(visible);
    const state = states.length === 1 && states[0].getAttribute('data-label');
    if (!state) throw new Error(`${selector} 缺少唯一可见的具名面板状态`);
    return state;
  }

  const form = 'input, textarea, select';
  const fields = node.matches(form) ? [node] : [...node.querySelectorAll(form)].filter(visible);
  const field = fields.length === 1 ? fields[0] : null;
  const checkable = field && ['checkbox', 'radio'].includes(field.type);
  if (property === 'text') {
    if (field && !checkable && (field === node || field.parentElement === node)) {
      return field.selectedOptions?.[0]?.text ?? field.value;
    }
    return (node.innerText ?? node.textContent).trim();
  }
  const disabled = (field ?? node).closest(':disabled, [disabled], [aria-disabled="true"], .disabled, [inert]');
  if (property === 'enabled') return !disabled;
  if (property === 'value' || event === 'input' || event === 'change') {
    if (!field) throw new Error(`${selector} 缺少唯一可见的表单控件`);
    if (property === 'value') return checkable ? field.checked : field.value;
    if (disabled || field.readOnly) throw new Error(`${selector} 已禁用或只读`);
    if (event === 'input' && value == null) throw new Error(`${selector} 需要输入值`);
    field.focus();
    if (value !== undefined) {
      if (['text', 'textarea', 'password', 'search', 'tel', 'url', 'email', 'number'].includes(field.type)) {
        field.select();
        if (document.activeElement !== field) throw new Error(`${selector} 未获得输入焦点`);
        return { text: String(value) };
      }
      if (checkable) {
        if (typeof value !== 'boolean') throw new Error(`${selector} 需要布尔值`);
        field.checked = value;
      } else {
        const before = field.value;
        field.value = String(value);
        if (field.value !== String(value)) {
          field.value = before;
          throw new Error(`${selector} 未接受指定值`);
        }
      }
    }
    field.dispatchEvent(new Event(event, { bubbles: true }));
    return;
  }
  if (event !== 'click') throw new Error(`未知操作 ${property ?? event}`);
  if (disabled) throw new Error(`${selector} 已禁用`);
  node.scrollIntoView({ block: 'center', inline: 'center', behavior: 'instant' });
  const box = node.getBoundingClientRect();
  const x = box.left + box.width / 2;
  const y = box.top + box.height / 2;
  if (!node.contains(document.elementFromPoint(x, y))) throw new Error(`${selector} 中心被遮挡或超出视口`);
  return { x, y };
}

export async function createBrowser({ dir, pages, widgets = {}, start, timeoutMs = 10000 }) {
  if (!Number.isSafeInteger(timeoutMs) || timeoutMs < 1 || timeoutMs > 2147483647) throw new Error('timeoutMs 无效');
  const root = await realpath(dir);
  const files = new Map();
  for (const [id, name] of Object.entries(pages)) {
    if (!id || typeof name !== 'string' || !/\.html$/i.test(name) || /\\|^\/|(^|\/)\.{0,2}\//.test(name)) {
      throw new Error(`无效的发布页 ${id}`);
    }
    if (files.has(name)) throw new Error(`页面映射重复 ${name}`);
    await localFile(root, name);
    files.set(name, id);
  }
  if (!Object.hasOwn(pages, start)) throw new Error(`未知初始页 ${start}`);

  const server = publication(root);
  let chrome, session, origin, closed = false;
  async function close() {
    if (closed) return;
    closed = true;
    const stopped = new Promise(resolve => server.close(resolve));
    server.closeAllConnections();
    await Promise.all([stopped, chrome?.close()]);
    // Chrome 子进程退出时仍可能写缓存，快照启动器只尝试删除一次。
    if (chrome) await rm(chrome.userDataDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 80 });
  }

  function remaining(deadline) {
    if (closed) throw new Error('浏览器已关闭');
    const ms = deadline - Date.now();
    if (ms <= 0) throw new Error(`等待发布页超时 (${timeoutMs}ms)`);
    return ms;
  }
  function evaluate(expression, deadline) {
    return session.evaluate(expression, { timeoutMs: remaining(deadline) });
  }
  function send(method, params, deadline) {
    return session.send(method, params, remaining(deadline));
  }

  // 页内交互和跨页跳转都可能异步完成。只重试观察，禁止重放动作。
  async function currentPage(deadline, settle = false) {
    const frame = 'new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))';
    for (;;) {
      let href;
      try {
        href = await evaluate(`(async () => {
          if (document.readyState !== 'complete') return null;
          ${settle ? `await ${frame};` : ''}
          return location.href;
        })()`, deadline);
      } catch (error) {
        if (!/context was destroyed|Cannot find context|Inspected target navigated/i.test(error.message)) throw error;
      }
      if (href && href !== 'about:blank') {
        const url = new URL(href);
        const page = files.get(decodeURIComponent(url.pathname.slice(1)));
        if (url.origin !== origin || !page) throw new Error(`未映射的发布页 ${url.pathname}`);
        return page;
      }
      await delay(Math.min(20, remaining(deadline)));
    }
  }

  async function navigate(id, deadline) {
    const url = `${origin}/${pages[id].split('/').map(encodeURIComponent).join('/')}`;
    const result = await send('Page.navigate', { url }, deadline);
    if (result.errorText) throw new Error(`加载 ${id} 失败 ${result.errorText}`);
    const page = await currentPage(deadline, true);
    if (page !== id) throw new Error(`加载 ${id} 后实际页面为 ${page}`);
  }

  function operate(page, id, operation, deadline) {
    const scoped = Object.hasOwn(widgets, page) && widgets[page];
    const map = scoped && typeof scoped === 'object' && Object.hasOwn(scoped, id) ? scoped : widgets;
    const selector = Object.hasOwn(map, id) && map[id];
    if (typeof selector !== 'string' || !selector.trim()) throw new Error(`页面 ${page} 未配置元件 ${id} 的选择器`);
    return evaluate(`(${widgetOperation})(${JSON.stringify({ selector, ...operation })})`, deadline);
  }

  async function read(ref) {
    const deadline = Date.now() + timeoutMs;
    const page = await currentPage(deadline);
    if (ref.page === true) return page;
    return operate(page, ref.widget, { property: ref.property }, deadline);
  }

  async function enterText(text, commit, deadline) {
    // RP9 桌面版在 keydown 清除占位，在 keyup 读取文本。单独 insertText 会漏掉两者。
    const key = text ? { key: 'Process', windowsVirtualKeyCode: 229 }
      : { key: 'Backspace', code: 'Backspace', windowsVirtualKeyCode: 8 };
    await send('Input.dispatchKeyEvent', { type: 'rawKeyDown', ...key }, deadline);
    try {
      if (text) await send('Input.insertText', { text }, deadline);
    } finally {
      await send('Input.dispatchKeyEvent', { type: 'keyUp', ...key }, deadline);
    }
    if (commit) await evaluate('document.activeElement.blur()', deadline);
  }

  async function act({ event, target, value }) {
    const deadline = Date.now() + timeoutMs;
    const page = await currentPage(deadline);
    const pageLoad = event === 'load' && (target == null || target === 'page' || target === page);
    const action = pageLoad
      ? await evaluate(`(${widgetOperation})({event: 'load'})`, deadline)
      : await operate(page, target, { event, value }, deadline);
    if (action?.text !== undefined) {
      await enterText(action.text, event === 'change', deadline);
    } else if (event === 'click') {
      for (const type of ['mouseMoved', 'mousePressed', 'mouseReleased']) {
        const button = type === 'mouseMoved' ? {} : { button: 'left', clickCount: 1 };
        await send('Input.dispatchMouseEvent', { ...action, type, ...button }, deadline);
      }
    }
    await currentPage(deadline, true);
  }

  try {
    server.listen(0, '127.0.0.1');
    await once(server, 'listening');
    origin = `http://127.0.0.1:${server.address().port}`;
    chrome = await launchChrome({ headless: true, dpr: 1 });
    session = await chrome.openPage();
    await navigate(start, Date.now() + timeoutMs);
    return { act, read, close };
  } catch (error) {
    await close();
    throw error;
  }
}
