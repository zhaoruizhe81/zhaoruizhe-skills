import test, { after } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createCanvas } from '@napi-rs/canvas';
import { readPsd } from 'ag-psd';
import { compose } from '../lib/assemble.js';
import { checkImage } from '../lib/visibility.js';

const dir = mkdtempSync(join(tmpdir(), 'psq-visibility-'));
after(() => rmSync(dir, { recursive: true, force: true }));
const manifest = join(dir, 'layers.json');
const out = join(dir, 'result.psd');
const preview = join(dir, 'result.preview.png');
const canvas = createCanvas(64, 64);
writeFileSync(join(dir, 'empty.png'), canvas.toBuffer('image/png'));
canvas.getContext('2d').fillRect(0, 0, 64, 64);
writeFileSync(join(dir, 'black.png'), canvas.toBuffer('image/png'));
const image = { name: 'photo', src: 'black.png' };

async function render(...layers) {
  writeFileSync(manifest, JSON.stringify({ width: 64, height: 64, layers }));
  await compose(manifest, out);
  return readPsd(readFileSync(out));
}

test('checkImage reads bounded strips and accepts alpha 1 in the last pixel', () => {
  const width = 1024, height = 513;
  let nextRow = 0;
  const ctx = {
    getImageData(x, y, w, h) {
      assert.equal(x, 0);
      assert.equal(y, nextRow);
      assert.equal(w, width);
      assert.ok(h > 0 && y + h <= height && w * h * 4 <= 1024 * 1024);
      nextRow += h;
      const data = new Uint8ClampedArray(w * h * 4);
      data[0] = 255;
      if (nextRow === height) data[data.length - 1] = 1;
      return { data };
    },
  };
  checkImage({ width, height, getContext: () => ctx }, 'faint', new Set());
  assert.equal(nextRow, height);
});

test('checkImage rejects a fully transparent canvas', () => {
  assert.throws(() => checkImage(createCanvas(64, 64), 'empty', new Set()), /empty: .*transparent/i);
});

test('transparent source fails even above an opaque layer', async () => {
  await assert.rejects(render(image, { name: 'blank', src: 'empty.png' }), /blank: .*transparent/i);
});

test('fully displaced image fails and preserves both previous outputs', async () => {
  await render(image);
  const previous = [out, preview].map((file) => readFileSync(file));
  await assert.rejects(render({ ...image, left: 900 }), /photo: .*transparent/i);
  assert.deepEqual([out, preview].map((file) => readFileSync(file)), previous);
});

test('partial crop with one remaining pixel passes', async () => {
  const psd = await render({ ...image, left: 63, top: 63 });
  assert.equal(psd.canvas.getContext('2d').getImageData(63, 63, 1, 1).data[3], 255);
});

test('hidden and zero-opacity layers and ancestors allow empty backups', async () => {
  const backup = { name: 'backup', src: 'empty.png' };
  const inner = { type: 'group', name: 'inner', layers: [backup] };
  for (const state of [{ hidden: true }, { opacity: 0 }]) {
    await render(image, { ...backup, ...state }, { type: 'group', name: 'outer', layers: [inner], ...state });
  }
});

test('active black mask can hide a layer while preserving its original pixels', async () => {
  const psd = await render({ ...image, mask: { src: 'black.png' } });
  const alpha = (c) => c.getContext('2d').getImageData(0, 0, 1, 1).data[3];
  assert.equal(alpha(psd.children[0].canvas), 255);
  assert.equal(alpha(psd.canvas), 0);
});
