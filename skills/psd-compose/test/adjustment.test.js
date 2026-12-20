import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createCanvas } from '@napi-rs/canvas';
import { initializeCanvas, readPsd, writePsdBuffer } from 'ag-psd';
import { applyAdjustment, describeAdjustment } from '../lib/adjustment.js';

initializeCanvas(createCanvas);
const source = createCanvas(5, 1), ctx = source.getContext('2d');
['#ff0000', '#000000', '#ffffff', '#80808080'].forEach((color, i) => {
  ctx.fillStyle = color;
  ctx.fillRect(i, 0, 1, 1);
});
const pixels = c => [...c.getContext('2d').getImageData(0, 0, 5, 1).data];
const stops = [{ at: 0, color: '#123456' }, { at: 0.3, color: '#ffee11' }, { at: 1, color: '#890abc' }];

function roundTrip(spec) {
  const before = pixels(source), layer = { name: spec.type }, warnings = new Set();
  let reserved = 0;
  const canvas = applyAdjustment(layer, spec, source, warnings, n => reserved += n);
  assert.equal(reserved, 40);
  assert.match([...warnings].join(), /approximated/);
  assert.notEqual(canvas, source);
  assert.deepEqual(pixels(source), before);
  const data = pixels(canvas);
  assert.deepEqual(data.filter((_, i) => i % 4 === 3), [255, 255, 255, 128, 0]);
  const bytes = writePsdBuffer({ width: 5, height: 1, canvas, children: [{ name: 'base', canvas: source }, layer] });
  const back = readPsd(bytes, { throwForMissingFeatures: true }).children[1];
  assert.equal(back.canvas, undefined);
  assert.ok(back.adjustment);
  assert.deepEqual(describeAdjustment(back), describeAdjustment(layer));
  return { a: back.adjustment, data };
}

test('brightness and contrast remain editable and comparison ignores only incidental auto changes', () => {
  const { a, data } = roundTrip({ type: 'brightnessContrast', brightness: 70, contrast: 10 });
  assert.equal(a.type, 'brightness/contrast');
  assert.equal(a.brightness, 70);
  assert.equal(a.contrast, 10);
  assert.equal(a.auto, false);
  assert.ok(data[4] > 0);
  const describe = changes => describeAdjustment({ adjustment: { ...a, ...changes } });
  assert.deepEqual(describe({}), describe({ auto: true }));
  assert.notDeepEqual(describe({}), describe({ contrast: 0 }));
  assert.equal(describeAdjustment({}), undefined);
});

test('master hue rotates red to green and preserves signed slider values', () => {
  const { a, data } = roundTrip({ type: 'hueSaturation', hue: 120, saturation: -20, lightness: 10 });
  assert.equal(a.type, 'hue/saturation');
  assert.deepEqual(a.master, { hue: 120, saturation: -20, lightness: 10 });
  assert.ok(data[1] > 200 && data[0] === data[2] && data[0] < 60);
});

test('levels distinguish master and red and tolerate omitted neutral trailing channels', () => {
  const { a, data } = roundTrip({ type: 'levels', input: [12, 230], output: [5, 245], gamma: 1.15, red: { output: [255, 0] } });
  assert.equal(a.type, 'levels');
  assert.equal(a.channels.length, 2);
  assert.deepEqual(a.channels[0], { shadowInput: 12, highlightInput: 230, shadowOutput: 5, highlightOutput: 245, midtoneInput: 1.15 });
  assert.equal(a.channels[1].shadowOutput, 255);
  assert.deepEqual(data.slice(4, 7), [245, 5, 5]);
});

test('curves retain sparse blue control points and master coordinates', () => {
  const { a, data } = roundTrip({ type: 'curves', points: [[0, 2], [90, 130], [255, 240]], blue: [[0, 255], [255, 0]] });
  assert.equal(a.type, 'curves');
  assert.deepEqual(a.channels[0][1], { input: 90, output: 130 });
  assert.deepEqual(a.channels[3][0], { input: 0, output: 255 });
  assert.deepEqual(data.slice(4, 7), [2, 2, 240]);
});

test('black and white keeps all six sliders including zero and negative values', () => {
  const { a, data } = roundTrip({ type: 'blackWhite', reds: 60, yellows: 0, blues: -35 });
  assert.equal(a.type, 'black & white');
  assert.deepEqual([a.reds, a.yellows, a.greens, a.cyans, a.blues, a.magentas], [60, 0, 40, 60, -35, 80]);
  assert.deepEqual(data.slice(0, 3), [153, 153, 153]);
});

test('gradient map encodes RGB stops at PSD precision and reverses preview endpoints', () => {
  const { a, data } = roundTrip({ type: 'gradientMap', stops, dither: true, reverse: true });
  assert.equal(a.type, 'gradient map');
  assert.equal(a.method, 'classic');
  const { method, ...withoutMethod } = a;
  assert.notDeepEqual(describeAdjustment({ adjustment: a }), describeAdjustment({ adjustment: withoutMethod }));
  assert.equal(a.dither && a.reverse, true);
  assert.deepEqual(a.colorStops[1], { color: { r: 255, g: 238, b: 17 }, location: 1229 / 4096, midpoint: 0.5 });
  assert.deepEqual(data.slice(4, 11), [137, 10, 188, 255, 18, 52, 86]);
});

test('reject invalid and lossy settings before allocation', () => {
  for (const spec of [null, {}, { type: 'brightnessContrast', auto: true }, { type: 'brightnessContrast', contrast: -51 },
    { type: 'hueSaturation', hue: 181 }, { type: 'levels', gamma: 1.234 }, { type: 'levels', red: { input: [2, 2] } },
    { type: 'levels', blue: null }, { type: 'curves' }, { type: 'curves', points: [[1, 1], [1, 5]] },
    { type: 'blackWhite', reds: 0.1 }, { type: 'gradientMap', stops, dither: 1 },
    { type: 'gradientMap', stops: [stops[0], { at: 0.00001, color: '#ffffff' }, stops[2]] }]) {
    assert.throws(() => applyAdjustment({ name: 'invalid' }, spec, source, new Set(), assert.fail), /invalid: adjustment:/);
  }
  const layer = {};
  assert.throws(() => applyAdjustment(layer, { type: 'levels' }, source, new Set(), () => { throw Error('budget'); }), /budget/);
  assert.equal(layer.adjustment, undefined);
});
