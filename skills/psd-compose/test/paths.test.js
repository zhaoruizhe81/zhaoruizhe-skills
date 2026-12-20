import test from 'node:test';
import assert from 'node:assert/strict';
import { createCanvas, Path2D } from '@napi-rs/canvas';
import { readPsd, writePsd } from 'ag-psd';
import { paths, outline } from '../lib/paths.js';

const rect = { shape: 'rect', left: 2, top: 4, width: 20, height: 20 };
const svg = path => ({ shape: 'path', path });
const ring = svg('M2 2h30v30h-30z M10 10h14v14h-14z');

function pixels(spec, mode = 'fill') {
  const ctx = createCanvas(48, 48).getContext('2d');
  const path = outline(paths(spec));
  assert.ok(path instanceof Path2D);
  ctx.lineWidth = 2;
  ctx[mode](path);
  return (x, y) => ctx.getImageData(x, y, 1, 1).data[3];
}

test('primitive coordinates and curved closing handles are in canvas pixels', () => {
  const [box] = paths(rect);
  assert.equal(box.open, false);
  assert.equal(box.operation, 'combine');
  assert.deepEqual(box.knots.map(k => k.points.slice(2, 4)), [[2, 4], [22, 4], [22, 24], [2, 24]]);
  const rounded = { ...rect, radius: 8 };
  assert.equal(paths(rounded)[0].knots.length, 8);
  assert.equal(pixels(rounded)(2, 4), 0);
  const ellipse = { ...rect, shape: 'ellipse', width: 30 };
  const [oval] = paths(ellipse);
  assert.equal(oval.knots.length, 4);
  assert.ok(oval.knots[0].points[0] < 17);
  assert.deepEqual(outline([oval]).computeTightBounds(), [2, 4, 32, 24]);
  assert.equal(pixels(ellipse)(17, 14), 255);
  assert.equal(pixels(ellipse)(2, 4), 0);
});

test('relative, smooth, quadratic, arc and explicit closing curves', () => {
  const [curve] = paths(svg('m3 6q3 6 9 0t9 0c1 1 2 2 3 3s2 2 3 3'));
  assert.equal(curve.open, true);
  assert.deepEqual(curve.knots[1].points, [8, 10, 12, 6, 16, 2]);
  assert.deepEqual(curve.knots[3].points, [23, 8, 24, 9, 25, 10]);
  const [arc] = paths(svg('M5 15a10 10 0 0 1 20 0'));
  assert.equal(arc.knots.length, 3);
  assert.ok(Math.abs(arc.knots[1].points[3] - 5) < 1e-6);
  const [loop, tail] = paths(svg('M1 2L8 9C9 10 3 4 1 2Zl4 5'));
  assert.equal(loop.knots.length, 2);
  assert.deepEqual(loop.knots[0].points, [3, 4, 1, 2, 1, 2]);
  assert.deepEqual(tail.knots[1].points.slice(2, 4), [5, 7]);
});

test('compound path grouping and handles survive PSD round trip', () => {
  const contours = paths({ paths: [{ ...ring, fillRule: 'even-odd' }, svg('M1 2C3 4 5 6 7 8')] });
  const data = writePsd({ width: 64, height: 64, children: [{ vectorMask: { paths: contours } }] });
  const psd = readPsd(data, { skipLayerImageData: true, skipCompositeImageData: true });
  const actual = psd.children[0].vectorMask.paths;
  assert.deepEqual(actual.map(p => p.operation), ['combine', undefined, 'combine']);
  assert.deepEqual(actual, contours);
});

test('compound fill rule applies before subtraction', () => {
  const even = { ...ring, fillRule: 'even-odd' };
  assert.equal(pixels(ring)(15, 15), 255);
  assert.equal(pixels(even)(15, 15), 0);
  const alpha = pixels({ paths: [{ shape: 'rect', width: 40, height: 40 }, { ...even, operation: 'subtract' }] });
  assert.deepEqual([alpha(5, 5), alpha(15, 15), alpha(35, 35)], [0, 255, 255]);
});

test('boolean operations resolve the fill and remove interior stroke edges', () => {
  for (const [operation, expected] of Object.entries({
    combine: [255, 255, 255], subtract: [255, 0, 0], intersect: [0, 255, 0], exclude: [255, 0, 255],
  })) {
    const alpha = pixels({ paths: [rect, { ...rect, left: 12, operation }] });
    assert.deepEqual([alpha(6, 10), alpha(16, 10), alpha(26, 10)], expected, operation);
  }
  const stroke = pixels({ paths: [rect, { ...rect, left: 12 }] }, 'stroke');
  assert.deepEqual([stroke(2, 10), stroke(12, 10), stroke(22, 10)], [255, 0, 0]);
});

test('open lines and polylines retain strokes without closing chords', () => {
  const line = { shape: 'line', left: 2, top: 40, x2: 30, y2: 40 };
  const stroke = pixels({ paths: [line, svg('M2 30H20V12 M25 30h8'), rect] }, 'stroke');
  assert.deepEqual([stroke(12, 40), stroke(11, 30), stroke(11, 21), stroke(28, 30)], [255, 255, 0, 255]);
});

test('reject malformed data, mismatched fields and unsupported operations', () => {
  const open = svg('M0 0L1 2');
  assert.throws(() => paths({ paths: [rect, { ...open, operation: 'subtract' }] }), /Open paths/);
  assert.throws(() => paths({ paths: [open, { ...rect, operation: 'intersect' }] }), /Open paths/);
  for (const spec of [null, {}, { paths: [] }, { paths: [null] }, { ...rect, paths: [rect] },
    { ...rect, left: null }, { ...rect, width: '3' }, { ...rect, height: 0 }, { ...rect, radius: 11 },
    { ...rect, radius: -1 }, { ...rect, x2: 1 }, { ...rect, shape: 'ellipse', radius: 1 },
    { shape: 'line', x2: 1 }, { shape: 'line', x2: 0, y2: 0 }, { shape: 'toString' },
    { paths: [{ ...rect, operation: 'subtract' }] }, { paths: [rect, { ...rect, operation: 'xor' }] },
    { ...rect, fillRule: 'evenodd' }, svg(''), svg('M1 1'), svg('L2 3'), svg('M1 1L2 3Q4'),
    svg('M1 1L1e999 2'), svg('M0 0R1 2 3 4'), svg('M0 0A-1 2 0 0 0 1 1'),
  ]) assert.throws(() => paths(spec), JSON.stringify(spec));
});
