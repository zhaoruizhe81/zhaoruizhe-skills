import test, { after } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createCanvas } from '@napi-rs/canvas';
import { initializeCanvas, readPsd, writePsdBuffer } from 'ag-psd';
import { placeImage } from '../lib/placement.js';
import { applyFilters, describeFilters } from '../lib/filters.js';

const scratch = createCanvas(1, 1).getContext('2d');
initializeCanvas(createCanvas, (w, h) => scratch.createImageData(w, h));
const dir = mkdtempSync(join(tmpdir(), 'psq-filters-'));
after(() => rmSync(dir, { recursive: true, force: true }));
const file = join(dir, 'dot.png');
const source = createCanvas(17, 17), ctx = source.getContext('2d');
ctx.fillStyle = '#404040';
ctx.fillRect(0, 0, 17, 17);
ctx.fillStyle = '#808080';
ctx.fillRect(8, 8, 1, 1);
const png = source.toBuffer('image/png');
writeFileSync(file, png);
const gaussian = { type: 'gaussianBlur', radius: 1.5 };
const motion = { type: 'motionBlur', angle: 0, distance: 6 };
const sharp = { type: 'sharpen' };
const red = (canvas, x, y) => canvas.getContext('2d').getImageData(x, y, 1, 1).data[0];

async function roundTrip(filters) {
  const layer = { name: 'dot' }, linkedFiles = [], warnings = new Set();
  const document = { width: 24, height: 24 };
  await placeImage({ file, layer, linkedFiles, document, spec: { smartObject: true, left: 2, top: 3 }, reserve() {} });
  const before = layer.canvas, transform = [...layer.placedLayer.transform];
  let bytes = 0;
  const filterEffectsMasks = [];
  applyFilters(layer, filters, warnings, n => { bytes += n; }, filterEffectsMasks);
  const active = filters.some(f => f.enabled !== false);
  assert.ok(bytes >= 17 * 17 * 5);
  assert.equal([...warnings].some(message => message.includes('approximated')), active);
  if (!active) assert.equal(layer.canvas, before);
  const canvas = createCanvas(24, 24);
  canvas.getContext('2d').drawImage(layer.canvas, layer.left, layer.top);
  const psd = readPsd(writePsdBuffer({ ...document, canvas, children: [layer], linkedFiles, filterEffectsMasks }));
  const actual = psd.children[0];
  const [cache] = psd.filterEffectsMasks;
  assert.equal(cache.id, actual.placedLayer.placed);
  assert.deepEqual([cache.left, cache.top, cache.right, cache.bottom], [2, 3, 19, 20]);
  for (const c of [0, 1, 2, 25]) {
    assert.equal(cache.channels[c].compressionMode, 0);
    assert.equal(cache.channels[c].data.length, 17 * 17);
    assert.equal(cache.channels[c].data[8 * 17 + 8], c === 25 ? 255 : 128);
  }
  assert.deepEqual(cache.extra.data, cache.channels[25].data);
  assert.deepEqual(actual.placedLayer.transform, transform);
  assert.equal(actual.placedLayer.id, psd.linkedFiles[0].id);
  assert.deepEqual(Buffer.from(psd.linkedFiles[0].data), png);
  assert.deepEqual(actual.placedLayer.filter, layer.placedLayer.filter);
  assert.deepEqual(describeFilters(actual), describeFilters(layer));
  assert.equal(red(actual.canvas, 8, 8), red(psd.canvas, 10, 11));
  return actual;
}

test('Gaussian blur preserves fractional pixel radius and diffuses the impulse', async () => {
  const layer = await roundTrip([gaussian]);
  const [item] = layer.placedLayer.filter.list;
  assert.equal(item.type, 'gaussian blur');
  assert.deepEqual(item.filter.radius, { units: 'Pixels', value: 1.5 });
  assert.ok(red(layer.canvas, 8, 8) < 128);
  assert.ok(red(layer.canvas, 8, 7) > 64);
});

test('motion blur spreads along its axis and respects transparent pixels', async () => {
  const layer = await roundTrip([motion]);
  assert.ok(red(layer.canvas, 7, 8) > 64);
  assert.equal(red(layer.canvas, 8, 7), 64);
  const canvas = createCanvas(9, 9), c = canvas.getContext('2d');
  c.fillStyle = '#f00';
  c.fillRect(4, 4, 1, 1);
  const dot = { canvas, placedLayer: {} };
  applyFilters(dot, [{ ...motion, angle: 90 }], new Set(), () => {});
  assert.equal(red(dot.canvas, 4, 3), 255);
  assert.equal(red(dot.canvas, 3, 4), 0);
});

test('sharpen survives without options and increases contrast', async () => {
  const layer = await roundTrip([sharp]);
  assert.equal(layer.placedLayer.filter.list[0].hasOptions, false);
  assert.ok(red(layer.canvas, 8, 8) > 128);
  assert.ok(red(layer.canvas, 8, 7) < 64);
});

test('active filters run in manifest order, skipping disabled items', async () => {
  const first = await roundTrip([sharp, { ...gaussian, enabled: false }, motion]);
  const second = await roundTrip([motion, sharp]);
  assert.equal(red(first.canvas, 8, 8), Math.round((255 + 2 * 0 + 4 * 64) / 7));
  assert.notEqual(red(first.canvas, 8, 8), red(second.canvas, 8, 8));
});

test('disabled items retain parameters and order without changing the cache', async () => {
  const layer = await roundTrip([gaussian, { ...motion, angle: -35 }, sharp].map(f => ({ ...f, enabled: false })));
  const { enabled, list } = describeFilters(layer);
  assert.equal(enabled, true);
  assert.deepEqual(list.map(f => f.type), ['gaussian blur', 'motion blur', 'sharpen']);
  assert.ok(list.every(f => !f.enabled));
  assert.deepEqual(list[1].filter, { angle: -35, distance: { units: 'Pixels', value: 6 } });
  assert.equal(red(layer.canvas, 8, 8), 128);
});

test('shared sources retain independent pre-filter planes keyed by placement', async () => {
  const linkedFiles = [], filterEffectsMasks = [], children = [];
  const document = { width: 32, height: 24 };
  for (const left of [-3, 14]) {
    const layer = { name: `dot ${left}` };
    const spec = { smartObject: true, instance: 'shared', left };
    await placeImage({ file, layer, linkedFiles, document, spec, reserve() {} });
    applyFilters(layer, [left < 0 ? gaussian : sharp], new Set(), () => {}, filterEffectsMasks);
    children.push(layer);
  }
  const psd = readPsd(writePsdBuffer({ ...document, children, linkedFiles, filterEffectsMasks }));
  assert.equal(psd.linkedFiles.length, 1);
  assert.equal(new Set(psd.filterEffectsMasks.map(m => m.id)).size, 2);
  for (const layer of psd.children) {
    assert.equal(layer.placedLayer.id, psd.linkedFiles[0].id);
    const cache = psd.filterEffectsMasks.find(m => m.id === layer.placedLayer.placed);
    assert.equal(cache.left, layer.left);
  }
});

test('rejects malformed stacks before rendering and preserves layer on budget failure', () => {
  const layer = { name: 'test', canvas: source, placedLayer: {} }, warnings = new Set();
  assert.equal(describeFilters(layer), undefined);
  assert.throws(() => applyFilters({}, [sharp]), /smartObject/);
  for (const filters of [null, {}, [], [null], [{ type: 'other' }], [{ ...sharp, radius: 1 }],
    [{ ...gaussian, radius: 0 }], [{ ...gaussian, radius: '1' }], [{ ...motion, angle: 91 }],
    [{ ...motion, distance: 1.5 }], [sharp, { ...sharp, enabled: 1 }]]) {
    assert.throws(() => applyFilters(layer, filters, warnings, assert.fail), /test: filters/);
  }
  assert.throws(() => applyFilters(layer, [sharp], warnings, () => { throw Error('budget'); }), /budget/);
  const masks = [];
  assert.throws(() => applyFilters(layer, [{ ...sharp, enabled: false }], warnings, () => { throw Error('budget'); }, masks), /budget/);
  assert.equal(masks.length, 0);
  assert.equal(layer.canvas, source);
  assert.equal(layer.placedLayer.filter, undefined);
  assert.equal(warnings.size, 0);
});
