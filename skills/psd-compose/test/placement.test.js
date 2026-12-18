import test, { after } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createCanvas, ImageData } from '@napi-rs/canvas';
import { initializeCanvas, readPsd, writePsdBuffer } from 'ag-psd';
import { placeImage } from '../lib/placement.js';

initializeCanvas(createCanvas, (w, h) => new ImageData(w, h));
const dir = mkdtempSync(join(tmpdir(), 'psq-placement-'));
after(() => rmSync(dir, { recursive: true, force: true }));
const tile = createCanvas(8, 4), ctx = tile.getContext('2d');
ctx.fillStyle = 'red';
ctx.fillRect(0, 0, 4, 4);
ctx.fillStyle = 'blue';
ctx.fillRect(4, 0, 4, 4);
const file = join(dir, 'tile.png'), jpeg = join(dir, 'tile.jpg');
const pngBytes = tile.toBuffer('image/png'), jpegBytes = tile.toBuffer('image/jpeg');
writeFileSync(file, pngBytes);
writeFileSync(jpeg, jpegBytes);

function input(spec, options) {
  return { file, spec: { name: 'tile', ...spec }, pixels: createCanvas(8, 8), layer: { name: 'tile' },
    linkedFiles: [], reserve() {}, ...options };
}
const rgba = (c, x, y) => [...c.getContext('2d').getImageData(x, y, 1, 1).data];

for (const [fit, box] of [
  ['exact', [-2, 1, 8, 4]], ['contain', [-2, 3, 8, 4]],
  ['stretch', [-2, 1, 8, 8]], ['cover', [-6, 1, 16, 8]],
]) test(`${fit} keeps the complete local raster and clips only the preview`, async () => {
  const args = input({ preserveOutside: true, left: -2, top: 1, fit });
  await placeImage(args);
  const { layer: { left, top, canvas, placedLayer }, pixels, linkedFiles } = args;
  assert.deepEqual([left, top, canvas.width, canvas.height], box);
  assert.equal(placedLayer, undefined);
  assert.deepEqual(linkedFiles, []);
  assert.deepEqual(rgba(canvas, 0, 0), [255, 0, 0, 255]);
  assert.deepEqual(rgba(pixels, 0, 0), [0, 0, 0, 0]);
  assert.deepEqual(rgba(pixels, 4, top + 1), [0, 0, 255, 255]);
});

test('clockwise smart objects preserve original bytes and unique links through PSD roundtrip', async () => {
  const linkedFiles = [], children = [];
  for (const src of [file, jpeg, file]) {
    const args = input({ smartObject: true, rotate: 90, left: -3 }, { file: src, linkedFiles });
    await placeImage(args);
    children.push(args.layer);
    if (src === file) {
      assert.deepEqual(rgba(args.pixels, 1, 0), [255, 0, 0, 255]);
      assert.deepEqual(rgba(args.pixels, 1, 5), [0, 0, 255, 255]);
    }
  }
  const back = readPsd(writePsdBuffer({ width: 8, height: 8, children, linkedFiles }));
  assert.equal(new Set(back.linkedFiles.map((f) => f.id)).size, 3);
  for (const [i, layer] of back.children.entries()) {
    const { left, top, right, bottom, placedLayer: obj } = layer;
    assert.deepEqual([left, top, right, bottom], [-1, -2, 3, 6]);
    assert.deepEqual([obj.type, obj.width, obj.height], ['raster', 8, 4]);
    assert.deepEqual(obj.transform, [3, -2, 3, 6, -1, 6, -1, -2]);
    const link = back.linkedFiles.find((f) => f.id === obj.id);
    assert.equal(link.name, i === 1 ? 'tile.jpg' : 'tile.png');
    assert.deepEqual(Buffer.from(link.data), i === 1 ? jpegBytes : pngBytes);
  }
});

test('fractional offsets and oblique rotation enclose all four transformed corners', async () => {
  const args = input({ smartObject: true, fit: 'contain', left: 0.5, top: -0.5, rotate: -45 });
  await placeImage(args);
  const { left, top, canvas, placedLayer } = args.layer;
  assert.deepEqual([left, top, canvas.width, canvas.height], [0, -1, 9, 9]);
  assert.ok(Math.abs(placedLayer.transform[0] - (4.5 - 3 * Math.SQRT2)) < 1e-10);
  assert.ok(Math.abs(placedLayer.transform[1] - (3.5 + Math.SQRT2)) < 1e-10);
});

test('budget failure before creating the expanded cache leaves output untouched', async () => {
  const args = input({ smartObject: true, fit: 'cover' }, { pixels: createCanvas(64, 64), reserve(bytes) {
    if (bytes >= 128 * 64 * 4) throw Error('over budget');
  } });
  await assert.rejects(placeImage(args), /over budget/);
  assert.deepEqual(args.layer, { name: 'tile' });
  assert.deepEqual(args.linkedFiles, []);
  assert.equal(rgba(args.pixels, 3, 3)[3], 0);
});

test('rejects non-raster embeds, invalid geometry and oversized cover before canvas allocation', async () => {
  const fake = join(dir, 'fake.png');
  writeFileSync(fake, '<svg width="1" height="1"/>');
  await assert.rejects(placeImage(input({ smartObject: true }, { file: fake })), /PNG or JPEG/);
  for (const spec of [{ top: Infinity }, { left: 1e20 }, { rotate: NaN }, { fit: 'typo' }])
    await assert.rejects(placeImage(input({ smartObject: true, ...spec })), /invalid/);
  const args = input({ preserveOutside: true, fit: 'cover' }, { pixels: createCanvas(1, 16000) });
  await assert.rejects(placeImage(args), /dimensions/);
});
