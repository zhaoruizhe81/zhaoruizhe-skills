// Serialized into playwright-cli run-code. Keep this function self-contained.
module.exports = async function photopea(page, target) {
  const origin = 'https://www.photopea.com';
  const host = 'https://h2s.invalid/';
  await page.setViewportSize({ width: 1600, height: 900 });
  // A blank tab has an opaque origin and prevents the editor from using storage.
  await page.route(host, route => route.fulfill({ contentType: 'text/html', body: '<body style="margin:0">' }));
  await page.goto(host);
  await page.unroute(host);
  await page.evaluate(origin => {
    const frame = document.createElement('iframe');
    frame.style = 'display:block;width:100vw;height:100vh;border:none';
    frame.name = 'editor';
    window.responses = [];
    window.addEventListener('message', event => {
      if (event.origin === origin && event.source === frame.contentWindow && typeof event.data === 'string') {
        window.responses.push(event.data);
      }
    });
    frame.src = origin + '/#' + encodeURIComponent(JSON.stringify({ environment: { lang: 'en' } }));
    document.body.append(frame);
  }, origin);
  const ready = () => page.waitForFunction(() => window.responses.includes('done'), null, { timeout: 30000 });
  await ready();
  const frame = page.frame({ name: 'editor' });
  await frame.locator('input[type=file]').waitFor({ state: 'attached' });
  // Prime public rendering resources before exposing any document bytes to the editor.
  await frame.evaluate(async () => {
    const assets = ['/code/ext/hb.wasm', '/code/ext/fribidi.wasm',
      '/rsrc/fonts/ex/DroidSansFallback.ttf', '/rsrc/fonts/gf/Roboto-Thin.otf',
      ...['DejaVuSans', 'LiberationSans', 'LiberationSans-Bold', 'LiberationSerif', 'LiberationMono', 'CourierPrime']
        .map(name => `/rsrc/fonts/fs/${name}.otf`)];
    // Optional fonts vary by document. Fail only for resources the editor actually needs.
    await Promise.allSettled(assets.map(async path => {
      const response = await fetch(path, { signal: AbortSignal.timeout(20000) });
      await response.arrayBuffer();
    }));
    window.fontWarnings = [];
    new MutationObserver(records => {
      for (const record of records) {
        for (const node of record.addedNodes) {
          const line = node.textContent.trim();
          if (line.includes(' ➡ ') && !window.fontWarnings.includes(line)) window.fontWarnings.push(line);
        }
      }
    }).observe(document.body, { childList: true, subtree: true });
  });
  await page.context().setOffline(true);
  if (await frame.evaluate(() => navigator.onLine)) throw Error('Editor is still online');
  const failed = new Set();
  page.on('requestfailed', request => {
    const url = new URL(request.url());
    if (url.origin === origin && /^\/(code|rsrc)\//.test(url.pathname)) failed.add(url.pathname);
  });
  await frame.setInputFiles('input[type=file]', 'input.sketch');
  await frame.waitForFunction(() => document.body.innerText.includes('input.psd'), null, { timeout: 30000 });

  // Photopea Live Messaging. Encode variable strings as literals, never as script bodies.
  async function command(code) {
    await page.evaluate(({ origin, code }) => {
      window.responses = [];
      window.frames.editor.postMessage(code, origin);
    }, { origin, code });
    await ready();
    const value = await page.evaluate(() => window.responses.find(s => s.startsWith('h2s:')));
    if (!value) throw Error('No Photopea script response');
    return JSON.parse(value.slice(4));
  }
  // The Live Messaging API reports imported screen bitmaps as kind 1.
  const list = `var d=app.activeDocument, boards=[];
    for(var i=d.layers.length-1;i>=0;i--){
      var b=d.layers[i], layers=[];
      for(var j=b.layers.length-1;j>=0;j--){
        var l=b.layers[j];
        layers.push({name:l.name,text:l.kind==LayerKind.TEXT?l.textItem.contents:(l.kind==1?null:false)});
      }
      boards.push({name:b.name,layers:layers});
    }
    app.echoToOE('h2s:'+JSON.stringify(boards));`;
  async function capture(path) {
    // Font substitution toasts cover the canvas even after the document is ready.
    await frame.waitForFunction(() => {
      const header = document.body.innerText.split('FileEditImage')[0];
      return !header.includes(' ➡ ') && !header.includes('Loading');
    }, null, { timeout: 15000 }).catch(error => {
      if (failed.size) throw Error(`Missing offline assets: ${[...failed].join(', ')}`);
      throw error;
    });
    await frame.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
    await page.screenshot({ path });
  }
  const before = await command(list);
  await capture('import.png');
  const canvas = await frame.evaluate(() => {
    const boxes = Array.from(document.querySelectorAll('canvas'), el => el.getBoundingClientRect());
    const r = boxes.sort((a, b) => b.width * b.height - a.width * a.height)[0];
    if (!r?.width || !r.height) throw Error('Missing editor canvas');
    return { left: Math.ceil(r.left), top: Math.ceil(r.top), right: Math.floor(r.right), bottom: Math.floor(r.bottom) };
  });
  const result = { before, canvas, fontWarnings: await frame.evaluate(() => window.fontWarnings) };
  if (target && typeof before[target.board]?.layers[target.layer]?.text === 'string') {
    const i = before.length - 1 - target.board;
    const j = before[target.board].layers.length - 1 - target.layer;
    const history = await command(`app.echoToOE('h2s:'+JSON.stringify(app.activeDocument.historyStates.length-1))`);
    if (!Number.isInteger(history) || history < 0) throw Error('Missing import history');
    const ack = `app.echoToOE('h2s:true')`;
    await command(`app.activeDocument.layers[${i}].layers[${j}].textItem.contents=${JSON.stringify(target.replacement)};` + ack);
    await capture('edit.png');
    result.after = await command(list);
    await command(`app.activeDocument.activeHistoryState=app.activeDocument.historyStates[${history}];` + ack);
    result.restored = await command(list);
    const original = before[target.board].layers[target.layer];
    const undone = result.restored[target.board]?.layers[target.layer];
    // Some Photopea versions reset the label to the text when undoing a type edit.
    if (undone && undone.name !== original.name && undone.name === original.text && undone.text === original.text) {
      result.labelRestored = true;
      await command(`app.activeDocument.layers[${i}].layers[${j}].name=${JSON.stringify(original.name)};` + ack);
      result.restored = await command(list);
    }
    await capture('restored.png');
  }
  return { ...result, failedResources: [...failed] };
};
