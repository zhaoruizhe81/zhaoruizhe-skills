import assert from 'node:assert/strict';
import test from 'node:test';
import { createCanvas } from '@napi-rs/canvas';
import { initializeCanvas, readPsd, writePsdBuffer } from 'ag-psd';
import { localShape } from '../lib/shape.js';
import { verifyVectors } from '../lib/vectors-check.js';

initializeCanvas(createCanvas);
const rect = { name: 'Box', type: 'shape', shape: 'rect', left: 16, top: 12, width: 32, height: 24 };
const stroke = { color: '#c04470', width: 4 };
function render(options = {}) {
  const warnings = new Set(), budget = [];
  const layer = localShape({ ...rect, ...options }, 64, 64, warnings, bytes => budget.push(bytes));
  assert.deepEqual(budget, [layer.canvas.width * layer.canvas.height * 24]);
  return { layer, warnings };
}

function pixel({ canvas, left, top }, x, y) {
  return [...canvas.getContext('2d').getImageData(x - left, y - top, 1, 1).data];
}

function roundTrip(layer) {
  const buffer = writePsdBuffer({ width: 64, height: 64, canvas: createCanvas(64, 64), children: [layer] });
  const saved = readPsd(buffer, { skipCompositeImageData: true, skipLayerImageData: true }).children[0];
  verifyVectors(layer, saved, 'Box', { width: 64, height: 64 });
  return saved;
}

const start = { at: 0, color: '#000000' }, end = { at: 1, color: '#ffffff' };
const linear = { type: 'linear', stops: [start, end] };

test('linear fill uses the unclipped shape bounds and retains intermediate PSD stops', () => {
  const fill = { type: 'linear', stops: [start, { at: 0.3, color: '#ff0000' }, end] };
  const { layer } = render({ fill, left: -10, width: 35, stroke });
  assert.deepEqual(pixel(layer, 0, 20), [255, 0, 0, 255]);
  assert.deepEqual(pixel(layer, 24, 20), [192, 68, 112, 255]);
  const saved = roundTrip(layer).vectorFill;
  assert.equal(saved.style, 'linear');
  assert.equal(saved.angle ?? 0, 0);
  assert.deepEqual(saved.colorStops.map(s => s.location), [0, 1229 / 4096, 1]);
  assert.deepEqual(saved.colorStops[1].color, { r: 255, g: 0, b: 0 });
});

test('Photoshop angles run right at 0 degrees and up at 90 degrees', () => {
  for (const [angle, dark, light] of [
    [0, [16, 24], [47, 24]], [90, [32, 35], [32, 12]], [-90, [32, 12], [32, 35]],
    [45, [16, 35], [47, 12]],
  ]) {
    const { layer } = render({ fill: { ...linear, angle } });
    assert.ok(pixel(layer, ...dark)[0] < 8);
    assert.ok(pixel(layer, ...light)[0] > 247);
    assert.equal(roundTrip(layer).vectorFill.angle ?? 0, angle);
  }
});

test('invalid gradients fail before reserving the bitmap', () => {
  for (const fill of [
    { ...linear, type: 'unknown' }, { ...linear, angle: Infinity }, { ...linear, angle: '90' },
    { ...linear, reverse: true }, { type: 'linear' },
    ...[[], [start], [{ ...start, at: 0.1 }, end], [start, { ...end, at: 0.9 }],
      [start, start, end], [start, { ...start, at: 0.7 }, { ...end, at: 0.3 }, end],
      [start, null, end], [start, { ...end, color: '#fff' }], [start, { ...end, opacity: -1 }],
    ].map(stops => ({ ...linear, stops })),
  ]) assert.throws(() => localShape({ ...rect, fill }, 64, 64, new Set(), assert.fail), /fill/);
});

test('default black fill uses a local bitmap and absolute PSD coordinates', () => {
  const { layer, warnings } = render();
  assert.equal(warnings.size, 0);
  assert.deepEqual([layer.left, layer.top, layer.canvas.width, layer.canvas.height], [16, 12, 32, 24]);
  assert.deepEqual(pixel(layer, 16, 12), [0, 0, 0, 255]);
  const saved = roundTrip(layer);
  assert.deepEqual(saved.vectorFill.color, { r: 0, g: 0, b: 0 });
  assert.equal(saved.vectorStroke, undefined);
  assert.ok(saved.vectorMask.paths[0].knots.some(({ points }) => points[2] === 48 && points[3] === 36));
});

test('centered stroke covers both sides and leaves an unfilled interior', () => {
  const { layer } = render({ fill: null, stroke });
  assert.deepEqual([layer.left, layer.top, layer.canvas.width, layer.canvas.height], [14, 10, 36, 28]);
  for (const x of [14, 17, 46, 49]) assert.deepEqual(pixel(layer, x, 20), [192, 68, 112, 255]);
  assert.equal(pixel(layer, 18, 20)[3], 0);
  const saved = roundTrip(layer).vectorStroke;
  assert.equal(saved.strokeEnabled, true);
  assert.equal(saved.fillEnabled, false);
  assert.equal(saved.lineAlignment, 'center');
  assert.deepEqual(saved.lineWidth, { units: 'Pixels', value: 4 });
  assert.deepEqual(saved.content.color, { r: 192, g: 68, b: 112 });
});

test('dashed stroke retains its style and solid fill through PSD serialization', () => {
  const { layer } = render({ fill: '#0099ff', stroke: { ...stroke, cap: 'round', join: 'bevel', dash: [6, 10] } });
  assert.deepEqual(pixel(layer, 32, 24), [0, 153, 255, 255]);
  const alpha = Array.from({ length: 30 }, (_, i) => pixel(layer, 17 + i, 11)[3]);
  assert.ok(alpha.includes(0) && alpha.includes(255));
  const saved = roundTrip(layer);
  assert.deepEqual(saved.vectorFill.color, { r: 0, g: 153, b: 255 });
  assert.equal(saved.vectorStroke.fillEnabled, true);
  assert.equal(saved.vectorStroke.lineCapType, 'round');
  assert.equal(saved.vectorStroke.lineJoinType, 'bevel');
  assert.deepEqual(saved.vectorStroke.lineDashSet, [6, 10].map(value => ({ units: 'Pixels', value })));
});

test('open lines include square caps and compound paths preserve cutouts', () => {
  const line = localShape({ shape: 'line', left: 10, top: 20, x2: 50, y2: 20,
    fill: null, stroke: { ...stroke, cap: 'square' } }, 64, 64, new Set(), () => {});
  assert.deepEqual([line.left, line.top, line.canvas.width, line.canvas.height], [8, 18, 44, 4]);
  assert.deepEqual(pixel(line, 8, 20), [192, 68, 112, 255]);
  assert.equal(roundTrip(line).vectorMask.paths[0].open, true);
  const ring = localShape({ paths: [
    { shape: 'rect', left: 4, top: 4, width: 56, height: 56 },
    { shape: 'ellipse', left: 16, top: 16, width: 32, height: 32, operation: 'subtract' },
  ] }, 64, 64, new Set(), () => {});
  assert.equal(pixel(ring, 32, 32)[3], 0);
  assert.equal(pixel(ring, 10, 32)[3], 255);
  assert.equal(roundTrip(ring).vectorMask.paths[1].operation, 'subtract');
});

test('clipping and disabled paint keep allocation bounded', () => {
  const { layer, warnings } = render({ left: -8, top: 60 });
  assert.equal(warnings.size, 1);
  assert.deepEqual([layer.left, layer.top, layer.canvas.width, layer.canvas.height], [0, 60, 24, 4]);
  assert.deepEqual(pixel(layer, 0, 63), [0, 0, 0, 255]);
  for (const options of [{ left: 100 }, { fill: null, stroke: null }]) {
    const { layer } = render(options);
    assert.equal(layer.canvas.width * layer.canvas.height, 1);
    assert.equal(pixel(layer, 0, 0)[3], 0);
  }
  const saved = roundTrip(render({ fill: null }).layer).vectorStroke;
  assert.equal(saved.strokeEnabled, false);
  assert.equal(saved.fillEnabled, false);
});

test('reserve can veto allocation and invalid paint fails before reservation', () => {
  assert.throws(() => localShape(rect, 64, 64, new Set(), () => { throw new Error('budget'); }), /budget/);
  for (const options of [{ fill: '#fff' }, ...[
    { width: 0 }, { width: Infinity }, { color: 'red' }, { cap: 'flat' }, { join: 'square' },
    { dash: [0, 0] }, { dash: [-1, 3] }, { dash: '2' }, { offset: 1 },
  ].map(overrides => ({ stroke: { ...stroke, ...overrides } }))]) {
    assert.throws(() => localShape({ ...rect, ...options }, 64, 64, new Set(), assert.fail), /fill|stroke/);
  }
});
