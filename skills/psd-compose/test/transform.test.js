import test from 'node:test';
import assert from 'node:assert/strict';
import { createCanvas } from '@napi-rs/canvas';
import { initializeCanvas, readPsd, writePsdBuffer } from 'ag-psd';
import { transformLayer } from '../lib/transform.js';
import { localShape } from '../lib/shape.js';
import { localText } from '../lib/typography.js';

const scratch = createCanvas(1, 1).getContext('2d');
initializeCanvas(createCanvas, (w, h) => scratch.createImageData(w, h));
const noop = () => {};
const apply = (layer, spec, reserve = noop, warnings = new Set()) => transformLayer(layer, spec, 128, 128, warnings, reserve);
const pixel = (layer, x, y) => [...layer.canvas.getContext('2d').getImageData(x, y, 1, 1).data];
function image() {
  const canvas = createCanvas(8, 4), ctx = canvas.getContext('2d');
  ctx.fillStyle = '#f00';
  ctx.fillRect(0, 0, 4, 4);
  ctx.fillStyle = '#00f';
  ctx.fillRect(4, 0, 4, 4);
  return { name: 'stripe', canvas, left: 20, top: 12 };
}
function shape(spec = {}, warnings = new Set()) {
  const source = { name: 'box', shape: 'rect', left: 16, top: 16, width: 24, height: 16, ...spec };
  return { name: source.name, ...localShape(source, 128, 128, warnings, noop) };
}

test('integer offsets preserve off-canvas pixels and reuse memory', () => {
  const layer = image(), { canvas } = layer, warnings = new Set();
  apply(layer, { x: -24, y: 3 }, assert.fail, warnings);
  assert.equal(layer.canvas, canvas);
  assert.deepEqual([layer.left, layer.top], [-4, 15]);
  assert.match([...warnings][0], /outside document/);
});

test('center reflection then clockwise rotation maps smart corners and bitmap together', () => {
  const layer = image(), bytes = [];
  layer.placedLayer = { id: 'abc', width: 8, height: 4, transform: [20, 12, 28, 12, 28, 16, 20, 16] };
  apply(layer, { scaleX: -2, rotate: 90, x: 3, y: 5 }, size => bytes.push(size));
  assert.deepEqual(bytes, [4 * 16 * 24]);
  assert.deepEqual([layer.left, layer.top, layer.canvas.width, layer.canvas.height], [25, 11, 4, 16]);
  assert.deepEqual(layer.placedLayer.transform, [29, 27, 29, 11, 25, 11, 25, 27]);
  assert.equal(layer.placedLayer.width, 8);
  assert.deepEqual(pixel(layer, 2, 3), [0, 0, 255, 255]);
  assert.deepEqual(pixel(layer, 2, 12), [255, 0, 0, 255]);
});

test('top-left shear pre-multiplies existing text axes and baseline', () => {
  const layer = image();
  layer.text = { transform: [0, 1, -1, 0, 22, 15] };
  apply(layer, { origin: 'top-left', scaleY: 2, skewX: 45, skewY: -45, x: 0.5 });
  assert.deepEqual(layer.text.transform, [2, 2, -1, 1, 28.5, 16]);
  assert.deepEqual([layer.left, layer.top, layer.canvas.width, layer.canvas.height], [20, 4, 17, 16]);
});

test('PSD roundtrip retains transformed text and all three points per curve knot', () => {
  const source = { name: 'type', text: 'Ab', fontSize: 16, left: 30, top: 32 };
  const text = { name: source.name, ...localText(source, 128, 128, new Set(), noop) };
  apply(text, { x: 6, y: 7, scaleX: -1 });
  const curve = { name: 'curve', ...localShape({ name: 'curve', shape: 'path', path: 'M16 16 C20 24 36 24 40 16 L40 40 L16 40 Z' }, 128, 128, new Set(), noop) };
  apply(curve, { origin: 'top-left', skewX: 45 });
  const [type, path] = readPsd(writePsdBuffer({ width: 128, height: 128, children: [text, curve] })).children;
  assert.equal(type.text.transform[0], -1);
  assert.equal(type.text.transform[5], 55);
  assert.equal(type.text.text, 'Ab');
  const knots = path.vectorMask.paths[0].knots;
  assert.deepEqual(knots[0].points, [16, 16, 16, 16, 28, 24]);
  assert.deepEqual(knots[1].points, [44, 24, 40, 16, 40, 16]);
  assert.ok(pixel(path, 19, 12)[3] > 200);
});

test('uniform scaling keeps native stroke and dashes proportional, unreliable fills and strokes fail', () => {
  const box = shape({ stroke: { color: '#ff0000', width: 2, dash: [4, 2] } });
  apply(box, { scaleX: 2, scaleY: -2 });
  assert.equal(box.vectorStroke.lineWidth.value, 4);
  assert.deepEqual(box.vectorStroke.lineDashSet.map(n => n.value), [8, 4]);
  assert.throws(() => apply(box, { scaleX: 2 }), /stroke width/);
  const gradient = shape({ fill: { type: 'linear', stops: [{ at: 0, color: '#000000' }, { at: 1, color: '#ffffff' }] } });
  apply(gradient, { x: 3 });
  assert.throws(() => apply(gradient, { rotate: 15 }), /gradient/);
  const warnings = new Set(), clipped = shape({ left: -10 }, warnings);
  assert.throws(() => apply(clipped, { x: 16 }, assert.fail, warnings), /already clipped/);
});

test('a gradient stroke on a solid shape permits only translation', () => {
  const fill = { type: 'linear', stops: [{ at: 0, color: '#000000' }, { at: 1, color: '#ffffff' }] };
  const box = shape({ fill: '#ff0000', stroke: { width: 2, fill } });
  assert.equal(box.vectorFill.type, 'color');
  assert.equal(box.vectorStroke.content.style, 'linear');
  const left = box.left;
  apply(box, { x: 3 });
  assert.equal(box.left, left + 3);
  for (const spec of [{ rotate: 90 }, { scaleX: 2, scaleY: 2 }, { scaleX: -1 }])
    assert.throws(() => apply(box, spec, assert.fail), /gradient shapes support translation only/);
});

test('invalid specs, singularities and oversized bounds fail before allocation', () => {
  for (const spec of [null, [], false, { foo: 1 }, { origin: null }, { x: '1' }, { y: NaN }, { scaleX: 0 },
    { skewX: 90 }, { skewX: 45, skewY: 45 }, { rotate: Infinity }, { scaleY: 8000 }, { x: 2 ** 31 }])
    assert.throws(() => apply(image(), spec, assert.fail), /stripe\.transform:/);
  assert.throws(() => apply(shape(), { x: 17000 }), /path coordinate/);
  const layer = shape(), before = { ...layer };
  assert.throws(() => apply(layer, { rotate: 30 }, () => { throw Error('memory budget'); }), /memory budget/);
  assert.deepEqual(layer, before);
});
