const { createHash, randomUUID } = require('node:crypto');
const { isDeepStrictEqual } = require('node:util');
const JSZip = require('jszip');
const { PNG } = require('pngjs');
const { Sketch, Page, Artboard, Bitmap, Rect, Style } = require('sketch-constructor');
const { writeOutput } = require('./io.cjs');
const { color, textLayers } = require('./typography.cjs');

// The old vertical extractor emitted one record per UTF-16 code unit.
function legacyPair(first, second) {
  if (!first?.vertical || !second?.vertical || !/^[\ud800-\udbff]$/.test(first.t) ||
      !/^[\udc00-\udfff]$/.test(second.t) || !['x', 'y', 'w', 'h'].every(key => Number.isFinite(first[key]))) return;
  const { t: high, ...a } = first;
  const { t: low, ...b } = second;
  if (isDeepStrictEqual(a, b)) return { ...a, t: high + low };
}

function validateText(item, location) {
  if (typeof item?.t !== 'string' || !item.t.isWellFormed()) throw new Error(`Invalid text in ${location}`);
  // Older manifests may omit measurements or encode them as decimal strings.
  for (const key of ['x', 'y', 'w', 'h', 'fs', 'lines', 'lh', 'ls', 'firstLineHeadIndent']) {
    const value = item[key];
    if (value === undefined) continue;
    const css = key === 'ls' || key === 'lh';
    if (css && value === 'normal') continue;
    const raw = typeof value === 'string' && css ? value.replace(/px$/, '') : value;
    const n = typeof raw === 'number' || (typeof raw === 'string' && raw.trim()) ? Number(raw) : NaN;
    if (!Number.isFinite(n) || (key === 'fs' && n <= 0) || (['w', 'h', 'lh'].includes(key) && n < 0) ||
        (key === 'lines' && (!Number.isInteger(n) || n < 1))) {
      throw new Error(`Invalid ${key} in ${location}: ${value}`);
    }
  }
}

function bitmap(png, w, h, images) {
  // Bitmap({filePath}) writes into a shared directory. Populate its JSON model instead.
  const ref = `images/${createHash('sha256').update(png).digest('hex')}.png`;
  if (!images.has(ref)) {
    const decoded = PNG.sync.read(png, { checkCRC: true });
    if (Math.abs(decoded.width / w - decoded.height / h) > 1 / Math.min(w, h)) {
      throw new Error(`Background ${decoded.width}x${decoded.height} does not match canvas ${w}x${h}`);
    }
    images.set(ref, png);
  }
  const model = Bitmap.Model;
  model.image._ref = ref;
  return new Bitmap(null, { ...model, name: 'screen', do_objectID: randomUUID().toUpperCase(),
    frame: new Rect({ x: 0, y: 0, width: w, height: h }), style: new Style() });
}

async function verify(bytes, count) {
  const zip = await JSZip.loadAsync(bytes, { checkCRC32: true });
  const decoder = new TextDecoder('utf-8', { fatal: true });
  async function json(name) {
    const entry = zip.file(name + '.json');
    if (!entry) throw new Error(`Missing archive entry: ${name}.json`);
    return JSON.parse(decoder.decode(await entry.async('nodebuffer')));
  }
  const document = await json('document');
  const meta = await json('meta');
  await json('user');
  if (!Array.isArray(document.pages) || document.pages.length !== 1) {
    throw new Error('Archive must contain exactly one page');
  }
  const page = await json(document.pages[0]._ref);
  const boards = meta.pagesAndArtboards[page.do_objectID].artboards;
  const artboards = count ?? page.layers.length;
  if (page.layers.length !== artboards || Object.keys(boards).length !== artboards) throw new Error('Artboard count mismatch');
  for (const board of page.layers) {
    if (!boards[board.do_objectID]) throw new Error(`Missing artboard metadata: ${board.name}`);
    for (const layer of board.layers) {
      if (layer._class === 'bitmap' && !zip.file(layer.image._ref)) throw new Error(`Missing image: ${layer.image._ref}`);
      const { x, y, width, height } = layer.frame;
      if (![x, y, width, height].every(Number.isFinite) || width <= 0 || height <= 0) {
        throw new Error(`Invalid frame: ${layer.name}`);
      }
    }
  }
  return page;
}

function builder(cfg) {
  const { w = 1440, h = 900, bg = '#ffffff' } = cfg.canvas || {};
  const gap = cfg.gap ?? 160;
  if (![w, h].every(v => Number.isInteger(v) && v > 0) || !Number.isFinite(gap)) {
    throw new Error('Invalid canvas size or gap');
  }
  const page = new Page({ name: cfg.pageName || 'Page 1' });
  const images = new Map();
  let layers = 0;

  function add(spec, data, png) {
    const index = page.layers.length;
    const name = spec.name || `Page ${index + 1}`;
    const x = spec.x ?? index * (w + gap);
    const y = spec.y ?? 0;
    if (![x, y].every(Number.isFinite) || !Array.isArray(data?.texts)) throw new Error(`Invalid artboard: ${name}`);
    if (data.canvas && (data.canvas.w !== w || data.canvas.h !== h)) throw new Error(`Canvas mismatch: ${name}`);
    const board = new Artboard({ name, frame: { x, y, width: w, height: h }, backgroundColor: color(spec.bgColor || bg) });
    if (png) board.layers.push(bitmap(png, w, h, images));
    for (let i = 0; i < data.texts.length; i++) {
      const pair = legacyPair(data.texts[i], data.texts[i + 1]);
      const item = pair || data.texts[i];
      validateText(item, `${name} texts[${i}]`);
      if (pair) i++;
      if (!item.t.trim()) continue;
      board.layers.push(...textLayers(item, cfg));
    }
    layers += board.layers.length;
    page.addArtboard(board);
  }

  async function save(out, inputs) {
    if (!page.layers.length) throw new Error('No artboards to export');
    const sketch = new Sketch();
    // addPage snapshots existing artboards into meta.pagesAndArtboards.
    sketch.addPage(page);
    const zip = new JSZip();
    for (const key of ['document', 'meta', 'user']) zip.file(`${key}.json`, JSON.stringify(sketch[key]));
    zip.file(`pages/${page.do_objectID}.json`, JSON.stringify(page));
    for (const [name, png] of images) zip.file(name, png, { compression: 'STORE' });
    const bytes = await zip.generateAsync({ type: 'nodebuffer', compression: 'DEFLATE', compressionOptions: { level: 6 } });
    await verify(bytes, page.layers.length);
    await writeOutput(out, bytes, inputs);
    return { out, bytes: bytes.length, pages: page.layers.length, layers };
  }
  return { add, save };
}

module.exports = { builder, verify };
