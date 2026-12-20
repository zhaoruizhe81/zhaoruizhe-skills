const fs = require('node:fs');
const path = require('node:path');
const mime = require('mime-types');
const { chromium } = require('playwright-core');

function launch({ chrome, timeout = 30000 } = {}) {
  const executablePath = chrome || process.env.CHROME_PATH || [
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
    '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser', '/snap/bin/chromium',
  ].find(file => fs.existsSync(file));
  if (!executablePath) throw new Error('Chrome not found. Pass --chrome or set CHROME_PATH.');
  return chromium.launch({ executablePath, headless: true, chromiumSandbox: true, timeout });
}

function localFile(root, name) {
  const file = fs.realpathSync(path.resolve(root, name));
  const relative = path.relative(root, file);
  if (relative === '..' || relative.startsWith('..' + path.sep) || path.isAbsolute(relative)) {
    throw new Error(`Outside --root: ${name}`);
  }
  if (!fs.statSync(file).isFile()) throw new Error(`Expected a file: ${name}`);
  return file;
}

// A virtual origin keeps root-relative URLs working without a listening server.
async function serve(context, origin, root, inputs, allowRemote) {
  await context.route('**/*', async route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin !== origin) {
      if (allowRemote && /^https?:$/.test(url.protocol) && !request.isNavigationRequest()) {
        return route.continue();
      }
      return route.abort('blockedbyclient');
    }
    if (!['GET', 'HEAD'].includes(request.method())) return route.fulfill({ status: 405 });
    let file;
    try {
      file = localFile(root, decodeURIComponent(url.pathname.slice(1)));
    } catch {
      return route.fulfill({ status: 404, body: 'Not found' });
    }
    inputs.add(file);
    return route.fulfill({ path: file, contentType: mime.contentType(path.extname(file)) || 'application/octet-stream' });
  });
  if (!allowRemote) await context.routeWebSocket('**/*', socket => socket.close());
}

async function settle(page, options) {
  if (options.waitFor) await page.locator(options.waitFor).first().waitFor({ state: 'visible' });
  if (options.waitMs) await page.waitForTimeout(options.waitMs);
  await page.evaluate(async timeout => {
    const ready = async () => {
      for (const img of document.images) img.loading = 'eager';
      await Promise.all(Array.from(document.images, image => image.decode().catch(() => {})));
      await document.fonts.ready;
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    };
    let timer;
    try {
      await Promise.race([ready(), new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Error('Timed out waiting for fonts and images')), timeout);
      })]);
    } finally {
      clearTimeout(timer);
    }
  }, options.timeout);
}

async function screenshot(session, viewport, timeout) {
  // Pausing virtual time also stalls Chrome's compositor. Stop page scripts only.
  await session.send('Emulation.setScriptExecutionDisabled', { value: true });
  let timer;
  try {
    const { data } = await Promise.race([
      session.send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false, clip: { ...viewport, scale: 1 } }),
      new Promise((_, reject) => { timer = setTimeout(() => reject(new Error('Screenshot timed out')), timeout); }),
    ]);
    return Buffer.from(data, 'base64');
  } finally {
    clearTimeout(timer);
  }
}

async function capture(browser, file, options, inputs) {
  const { root, w, h, scale, timeout, rootSel, mode } = options;
  const origin = new URL(`http://127.0.0.1:${options.port || 4173}`).origin;
  const href = origin + '/' + path.relative(root, file).split(path.sep).map(encodeURIComponent).join('/');
  const context = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: scale,
    serviceWorkers: 'block', reducedMotion: 'reduce', acceptDownloads: false });
  try {
    context.setDefaultTimeout(timeout);
    await serve(context, origin, root, inputs, options.allowRemote);
    const page = await context.newPage();
    const session = await context.newCDPSession(page);
    await session.send('Emulation.setDeviceMetricsOverride', {
      mobile: false, width: w, height: h, deviceScaleFactor: scale, screenWidth: w, screenHeight: h,
    });
    const failed = new Set();
    let invalidDocument;
    page.on('requestfailed', req => failed.add(req.url()));
    page.on('response', res => {
      if (res.status() < 400) return;
      failed.add(res.url());
      if (res.request().isNavigationRequest() && res.frame() === page.mainFrame()) invalidDocument = res.url();
    });
    const response = await page.goto(href, { waitUntil: 'load' });
    if (!response?.ok()) throw new Error(`Failed to load ${file}`);
    await settle(page, options);
    if (invalidDocument) throw new Error(`Failed to load document: ${invalidDocument}`);
    if (new URL(page.url()).origin !== origin) throw new Error('Unexpected page navigation');
    if (failed.size) console.warn(`[h2s] ${file}: ${failed.size} resource(s) failed or blocked`);
    await page.evaluate(() => {
      document.getAnimations().forEach(animation => animation.pause());
      document.querySelectorAll('video').forEach(video => video.pause());
    });
    const hide = mode !== 'text';
    const data = await page.evaluate(require('./measure.cjs'), { rootSel, hide });
    if (data.warnings?.length) {
      console.warn(`[h2s] ${file}: 以下内容仅保留在背景中（${data.warnings.join('、')}）`);
    }
    if (data.texts.some(item => item.firstLineHeadIndent || item.indentUnresolved)) {
      console.warn(`[h2s] ${file}: 可编辑段落保留内容宽度，首行缩进需在导入后复核`);
    }
    const png = hide ? await screenshot(session, { x: data.scrollX, y: data.scrollY, width: w, height: h }, timeout) : null;
    if (png && (Math.abs(png.readUInt32BE(16) - w * scale) > 1 || Math.abs(png.readUInt32BE(20) - h * scale) > 1)) {
      throw new Error(`Unexpected screenshot size for ${file}`);
    }
    return { data: { ...data, canvas: { w, h } }, png };
  } finally {
    await context.close();
  }
}

module.exports = { launch, localFile, capture };
