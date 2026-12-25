import { mkdir, open, readFile, stat, unlink } from 'node:fs/promises';
import { basename, extname, join, resolve } from 'node:path';
import { detect, visibleQuestions } from './detection.js';

const limit = 64 * 1024 ** 2;
const timeout = 5000;
class MaterialError extends Error {}
function checkSize(size) {
  if (size > limit) throw new MaterialError('单文件超过 64 MiB 上限');
}

function filename(raw, fallback) {
  if (!raw || /(?:https?:|blob:|data:|[?#&=]|%[0-9a-f]{2})/i.test(raw)) return fallback;
  const name = basename(raw.replaceAll('\\', '/')).replace(/[<>:"|*\p{Cc}\p{Cf}]/gu, '_')
    .replace(/^[. ]+|[. ]+$/g, '');
  return name && Buffer.byteLength(name) <= 200 ? name : fallback;
}

async function save(dir, name, data) {
  const ext = extname(name);
  await mkdir(dir, { recursive: true, mode: 0o700 });
  for (let n = 0; ; n++) {
    const file = n ? `${basename(name, ext)} (${n})${ext}` : name;
    const path = join(dir, file);
    const handle = await open(path, 'wx', 0o600).catch(error => {
      if (error.code !== 'EEXIST') throw error;
    });
    if (!handle) continue;
    try {
      await handle.writeFile(data);
    } catch (error) {
      await unlink(path);
      throw error;
    } finally {
      await handle.close();
    }
    return { name: file, path, bytes: data.length };
  }
}

function validate(data, type = '') {
  if (!data.length) throw new MaterialError('下载内容为空');
  const head = data.subarray(0, 8192).toString().replaceAll('\0', '');
  if (/html/i.test(type) || /<(!doctype\s+html|html|head|body|form|script|meta)\b/i.test(head) || /^\s*<title\b/i.test(head)) {
    throw new MaterialError('返回了 HTML 页面，请检查登录状态');
  }
  return { data, type };
}

const domains = ['chaoxing.com', 'chaoxing.cn', '897new.com', 'chaoxing.com.cn', 'cxstar.com'];

function checkTarget(url, pageUrl, image) {
  if (image && /^data:image\/[a-z0-9.+-]+[;,]/i.test(url.href)) return;
  if (!url.username && !url.password && ['http:', 'https:'].includes(url.protocol)) {
    const host = url.hostname;
    if (['localhost', '127.0.0.1', '[::1]'].includes(host) && url.origin === new URL(pageUrl).origin) return;
    if (!url.port && domains.some(domain => host === domain || host.endsWith(`.${domain}`))) {
      if (image && url.protocol === 'http:') url.protocol = 'https:';
      if (url.protocol === 'https:') return;
    }
  }
  throw new MaterialError('下载地址不在可信范围');
}

async function direct(page, source, referer, image = false) {
  const signal = AbortSignal.timeout(60000);
  const pageUrl = page.url();
  let url = new URL(source);
  for (let i = 0; i < 6; i++) {
    checkTarget(url, pageUrl, image);
    const headers = {};
    if (url.protocol !== 'data:') {
      // 每次跳转重新按目标域和路径取 Cookie，避免把会话带到文件 CDN。
      const cookies = await page.context().cookies(url.href);
      if (cookies.length) headers.cookie = cookies.map(c => `${c.name}=${c.value}`).join('; ');
      if (/^https?:/.test(referer)) headers.referer = new URL(referer).origin + '/';
    } else if (url.href.length > 4 * Math.ceil(limit / 3) + 1024) {
      throw new MaterialError('内嵌文件地址过长');
    }
    const response = await fetch(url, { headers, signal, redirect: 'manual' });
    const type = response.headers.get('content-type') || '';
    try {
      if ([301, 302, 303, 307, 308].includes(response.status) && response.headers.has('location')) {
        url = new URL(response.headers.get('location'), url);
        continue;
      }
      if (response.status !== 200) throw new MaterialError(`下载失败（HTTP ${response.status}）`);
      checkSize(Number(response.headers.get('content-length')));
      const chunks = [];
      let size = 0;
      for await (const chunk of response.body) {
        size += chunk.length;
        checkSize(size);
        chunks.push(chunk);
      }
      return validate(Buffer.concat(chunks, size), type);
    } finally {
      await response.body?.cancel().catch(() => {});
    }
  }
  throw new MaterialError('下载重定向次数过多');
}

async function byClick(page, control, waitMs=timeout) {
  // Chromium 在 download 事件之后自行写临时文件，点击前先限制网络吞吐。
  const session = await page.context().newCDPSession(page);
  let download, timer;
  try {
    await session.send('Network.emulateNetworkConditionsByRule', {
      offline: false, matchedNetworkConditions: [{ urlPattern: '', latency: 0,
        downloadThroughput: 16 * 1024 ** 2, uploadThroughput: -1 }],
    });
    [download] = await Promise.all([
      page.waitForEvent('download', { timeout:waitMs }).catch(() => {
        throw new MaterialError('点击后未收到下载事件，请检查预览是否过期');
      }), control.click({ timeout }),
    ]);
    const path = await Promise.race([download.path(), new Promise((_, reject) => {
      timer = setTimeout(() => reject(new MaterialError('附件下载超时')), 60000);
    })]);
    checkSize((await stat(path)).size);
    return { ...validate(await readFile(path)), suggested: download.suggestedFilename() };
  } finally {
    clearTimeout(timer);
    await download?.cancel().catch(() => {});
    await download?.delete().catch(() => {});
    await session.detach().catch(() => {});
  }
}

export async function downloadCourseFile(page,control,dir,label,checkOwner) {
  try {
    const {data,suggested}=await byClick(page,control,15000);
    await checkOwner();
    return await save(dir,filename(label,filename(suggested,'课程资料.bin')),data);
  } catch (error) {
    if (['AUTH','MANUAL'].includes(error.code)) throw error;
    throw Object.assign(new Error(error instanceof MaterialError?error.message:'课程资料下载或保存失败'),{code:'STRUCTURE'});
  }
}

async function attachment(page, row, frame) {
  const first = (await row.innerText({ timeout })).trim().split(/\r?\n/)[0].trim();
  const frameName = await frame.getAttribute('filename', { timeout });
  const controls = row.locator('a[download], a[href*="/download" i], [data-download-url], .download, [title="下载"], [aria-label="下载"]')
    .or(row.getByText(/^(?:点击)?下载(?:附件|文件)?$/));
  const control = await controls.count() ? controls.first() : row;
  const { href, referer, submit, clickable } = await control.evaluate(el => {
    const a = el.closest('a') || el;
    const value = el.dataset.downloadUrl || a.getAttribute('href') || '';
    const button = el.closest('button,input');
    return {
      href: value && !/^\s*(#|javascript:)/i.test(value) ? new URL(value, el.baseURI).href : '',
      referer: location.href, submit: !!button?.form && button.type === 'submit',
      clickable: el.matches('.attach[onclick]'),
    };
  }, undefined, { timeout });
  if (submit || (!href && !clickable && control === row)) throw new MaterialError('未找到明确的下载入口');
  const result = href ? await direct(page, href, referer) : await byClick(page, control);
  const label = first && first !== '下载' ? first : frameName || result.suggested;
  return { ...result, name: filename(label, '附件.bin') };
}

async function image(page, img, question, index) {
  const src = await img.evaluate(el => el.dataset.original || el.dataset.src || el.currentSrc || el.src,
    undefined, { timeout });
  if (!src) throw new MaterialError('缺少题图地址');
  const { data, type } = await direct(page, new URL(src, page.url()), page.url(), true);
  const format = type.match(/^image\/(png|jpe?g|gif|webp|bmp|avif|svg\+xml|x-icon)/i)?.[1];
  const ext = format?.toLowerCase().replace('jpeg', 'jpg').replace('svg+xml', 'svg').replace('x-icon', 'ico') || 'img';
  return { name: `第${question}题-图${index}.${ext}`, data };
}

// Resolve the original signed link only in its live frame, never in the saved manifest.
export async function downloadDocument(page,dir,links) {
  for (const frame of page.frames()) {
    const signal=await detect(frame);
    if (!signal) continue;
    if (signal.code) throw Object.assign(new Error('请确认登录及验证状态'),{code:signal.code});
    const href=await frame.evaluate(links=>{
      const urls=[location.href,...[...document.querySelectorAll('a[href],object[data],embed[src],iframe[src]')]
        .filter(el=>globalThis.__xxtVisible?.(el)).map(el=>el.href||el.data||el.src)];
      return urls.find(raw=>{
        const u=URL.parse(raw,document.baseURI);
        return u && /\.(pdf|pptx?)$/i.test(u.pathname) && links.includes(u.origin+u.pathname);
      });
    },links);
    if (!href) continue;
    try {
      const {data}=await direct(page,href,frame.url());
      const name=basename(new URL(href).pathname);
      return [await save(dir,filename(decodeURIComponent(name),`document${extname(name)}`),data)];
    } catch(e) { return [{error:e instanceof MaterialError?e.message:'课件下载失败'}]; }
  }
  return [];
}

export async function downloadMaterials(page, dir) {
  const root = resolve(dir);
  const results = [];
  for (const [i, item] of (await visibleQuestions(page)).entries()) {
    const question = i + 1;
    async function collect(kind, load) {
      try {
        const { name, data } = await load();
        results.push({ question, kind, ...await save(root, name, data) });
      } catch (error) {
        results.push({ question, kind, error: error instanceof MaterialError ? error.message : '下载或保存失败' });
      }
    }
    for (const [j, img] of (await item.locator('.mark_name img,.fillBlanksChoose img').all()).entries()) {
      await collect('image', () => image(page, img, question, j + 1));
    }
    for (const frame of await item.locator('.mark_name iframe.attach-iframe,.fillBlanksChoose iframe.attach-iframe').all()) {
      const rows = frame.contentFrame().locator('.attach');
      try {
        await rows.first().waitFor({ state: 'attached', timeout });
        for (const row of await rows.all()) await collect('attachment', () => attachment(page, row, frame));
      } catch {
        results.push({ question, kind: 'attachment', error: '附件区域加载失败' });
      }
    }
  }
  return results;
}
