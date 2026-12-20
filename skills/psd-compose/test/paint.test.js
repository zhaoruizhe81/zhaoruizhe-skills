import assert from 'node:assert/strict';
import test from 'node:test';
import { createCanvas } from '@napi-rs/canvas';
import { initializeCanvas, readPsd, writePsdBuffer } from 'ag-psd';
import { localShape } from '../lib/shape.js';
import { verifyVectors } from '../lib/vectors-check.js';

initializeCanvas(createCanvas);
const size = { width: 64, height: 64 };
const rect = { name: 'Paint', shape: 'rect', left: 12, top: 12, width: 40, height: 40 };
const stops = [{ at: 0, color: '#000000' }, { at: 1, color: '#ffffff' }];

function render(options) {
  const layer = localShape({ ...rect, ...options }, 64, 64, new Set(), () => {});
  const buffer = writePsdBuffer({ ...size, canvas: createCanvas(64, 64), children: [layer] });
  const saved = readPsd(buffer, { skipCompositeImageData: true, skipLayerImageData: true }).children[0];
  verifyVectors(layer, saved, 'Paint', size);
  const pixel = (x, y) => layer.canvas.getContext('2d').getImageData(x - layer.left, y - layer.top, 1, 1).data;
  return { layer, saved, pixel };
}

test('each gradient has distinct spatial coverage in the local bitmap', () => {
  for (const [type, expected] of [
    ['linear', [194, 131]], ['radial', [134, 134]], ['angle', [253, 62]],
    ['reflected', [134, 6]], ['diamond', [140, 140]],
  ]) {
    const { pixel, saved } = render({ fill: { type, stops } });
    assert.equal(saved.vectorFill.style, type);
    const actual = [pixel(42, 32)[0], pixel(32, 21)[0]];
    assert.ok(actual.every((v, i) => Math.abs(v - expected[i]) < 3), `${type} ${actual}`);
    if (type === 'diamond' || type === 'radial') {
      assert.ok(Math.abs(pixel(42, 42)[0] - (type === 'diamond' ? 255 : 189)) < 3);
    }
  }
});

test('fill and stroke preserve opacity stops, including zero', () => {
  const fade = [{ ...stops[0], opacity: 0 }, { at: 0.3, color: '#ffaa00', opacity: 0.813 }, stops[1]];
  for (const type of ['linear', 'radial', 'angle', 'reflected', 'diamond']) {
    const { saved, pixel } = render({ fill: { type, stops: fade },
      stroke: { width: 4, align: 'outside', fill: { type, angle: 90, stops: fade } } });
    assert.equal(saved.vectorStroke.content.style, type);
    for (const paint of [saved.vectorFill, saved.vectorStroke.content]) {
      assert.deepEqual(paint.opacityStops.map(s => s.opacity), [0, 0.813, 1]);
    }
    if (type === 'linear') {
      assert.ok(pixel(12, 30)[3] < 12 && pixel(51, 30)[3] > 250);
      assert.ok(pixel(9, 51)[3] < 12 && pixel(9, 12)[3] > 250);
    } else if (type !== 'angle') assert.ok(pixel(32, 32)[3] < 40);
    else assert.ok(pixel(42, 31)[3] < 12);
  }
});

test('stroke alignment controls allocation and visible width', () => {
  for (const [align, left] of [['center', 10], ['inside', 12], ['outside', 8]]) {
    const { layer, pixel, saved } = render({ fill: null, stroke: { width: 4, align, color: '#ff4400' } });
    assert.equal(saved.vectorStroke.lineAlignment, align);
    assert.equal(saved.vectorStroke.lineWidth.value, 4);
    assert.equal(layer.left, left);
    assert.equal(layer.canvas.width, 64 - 2 * left);
    for (let i = 0; i <= 4; i++) assert.equal(pixel(left + i, 30)[3], i === 4 ? 0 : 255);
  }
});

test('reject invalid stops and ambiguous stroke styles before allocation', () => {
  const fill = { type: 'linear', stops };
  for (const stroke of [
    { color: '#112233', fill }, { fill: null }, { fill: { ...fill, type: 'unknown' } },
    { align: 'inner', fill }, ...[-1, 1.1, null, NaN, '1'].map(opacity =>
      ({ fill: { ...fill, stops: [{ ...stops[0], opacity }, stops[1]] } })),
  ]) assert.throws(() => localShape({ ...rect, stroke: { width: 4, ...stroke } }, 64, 64, new Set(), assert.fail), /stroke/);
  assert.throws(() => localShape({ shape: 'line', left: 2, top: 5, x2: 45, y2: 5,
    stroke: { width: 2, align: 'inside', fill } }, 64, 64, new Set(), assert.fail), /stroke.align/);
});
