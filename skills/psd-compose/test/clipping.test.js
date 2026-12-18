import test from 'node:test';
import assert from 'node:assert/strict';
import { createCanvas } from '@napi-rs/canvas';
import { compositor } from '../lib/clipping.js';

function strip(...colors) {
  const canvas = createCanvas(colors.length, 1);
  const ctx = canvas.getContext('2d');
  colors.forEach((color, x) => {
    ctx.fillStyle = color;
    ctx.fillRect(x, 0, 1, 1);
  });
  return canvas;
}

const read = (canvas) => [...canvas.getContext('2d').getImageData(0, 0, canvas.width, 1).data];
const clip = Object.freeze({ clipping: true });

test('clips share masked base alpha and apply base opacity once without editing sources', () => {
  const out = createCanvas(3, 1);
  const warnings = new Set();
  const c = compositor(out, warnings);
  const base = strip('#ff000080', 'transparent', 'red');
  const top = strip('#0000ff80', 'blue', 'transparent');
  const before = [read(base), read(top)];
  const layer = Object.freeze({ canvas: strip('red', 'red', 'red'), opacity: 0.5 });
  c.add(layer, base, 'masked base');
  c.add(clip, top, 'masked blue');
  c.add({ ...clip, hidden: true }, strip('white', 'white', 'white'), 'hidden');
  c.add({ ...clip, opacity: 0.5 }, strip('lime', 'lime', 'lime'), 'green');
  c.finish();
  const expected = [64, 128, 64, 64, 0, 0, 0, 0, 128, 128, 0, 128];
  read(out).forEach((v, i) => assert.ok(Math.abs(v - expected[i]) <= 2, `channel ${i}: ${v}`));
  assert.deepEqual([read(base), read(top)], before);
  assert.equal(warnings.size, 0);
});

test('invisible bases block clips and separate chains never share pixels', () => {
  const out = strip('white', 'white');
  const c = compositor(out, new Set());
  c.add({}, strip('black', 'transparent'), 'left');
  c.add(clip, strip('red', 'red'), 'red');
  for (const layer of [{ hidden: true }, { opacity: 0 }]) {
    c.add(layer, strip('black', 'black'), 'invisible');
    c.add(clip, strip('lime', 'lime'), 'blocked');
  }
  c.add({}, strip('transparent', 'black'), 'right');
  c.add(clip, strip('blue', 'blue'), 'blue');
  c.add({ ...clip, opacity: 0 }, strip('white', 'white'), 'zero');
  c.finish();
  assert.deepEqual(read(out), [255, 0, 0, 255, 0, 0, 255, 255]);
});

test('ordinary groups and clipped bases blend against the master in order', () => {
  const out = strip('#808080');
  const warnings = new Set();
  const c = compositor(out, warnings);
  c.add({ children: [], blendMode: 'screen' }, strip('#ff0000'), 'group');
  c.add({ blendMode: 'multiply' }, strip('white'), 'base');
  c.add({ ...clip, blendMode: 'hard light' }, strip('yellow'), 'folder / tint');
  c.add({ blendMode: 'linear dodge' }, strip('transparent'), 'fallback');
  c.finish();
  assert.deepEqual(read(out), [255, 128, 0, 255]);
  assert.equal(warnings.size, 1);
  assert.match([...warnings][0], /folder \/ tint.*hard-light.*approximated by normal/);
});

test('rejects orphan clips and groups on either side even when hidden', () => {
  const pixels = strip('red');
  const c = compositor(strip('white'), new Set());
  assert.throws(() => c.add({ ...clip, hidden: true }, pixels, 'first'), /first.*clipping.*base/);
  c.add({}, pixels, 'valid');
  assert.throws(() => c.add({ ...clip, children: [] }, pixels, 'folder'), /folder.*group.*clipping/);
  c.add({ children: [], hidden: true }, pixels, 'hidden group');
  assert.throws(() => c.add(clip, pixels, 'above'), /above.*group.*clipping base/);
});
