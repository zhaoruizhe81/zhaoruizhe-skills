import test, { after } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createCanvas, loadImage } from '@napi-rs/canvas';
import { readPsd, writePsdBuffer } from 'ag-psd';
import { compose } from '../lib/assemble.js';
import { placeImage } from '../lib/placement.js';

const dir = mkdtempSync(join(tmpdir(), 'psq-smart-'));
after(() => rmSync(dir, { recursive: true, force: true }));
const file = join(dir, 'tile.png'), manifest = join(dir, 'doc.json'), out = join(dir, 'doc.psd');
const tile = createCanvas(16, 16), ctx = tile.getContext('2d');
ctx.fillStyle = 'red';
ctx.fillRect(0, 0, 16, 8);
ctx.fillStyle = 'blue';
ctx.fillRect(0, 8, 16, 8);
writeFileSync(file, tile.toBuffer('image/png'));
const base = { name: 'tile', src: 'tile.png', smartObject: true };
const quad = [8, 0, 16, 0, 24, 24, 0, 24];
const pixel = (canvas, x, y) => [...canvas.getContext('2d').getImageData(x, y, 1, 1).data];
async function run(layers) {
  writeFileSync(manifest, JSON.stringify({ width: 48, height: 24, layers }));
  await compose(manifest, out);
  return readPsd(readFileSync(out));
}

test('projective midpoint follows the diagonal intersection in cache, composite and PNG', async () => {
  const doc = await run([{ ...base, quad }]);
  const layer = doc.children[0];
  assert.deepEqual(layer.placedLayer.transform, quad);
  const preview = createCanvas(48, 24);
  preview.getContext('2d').drawImage(await loadImage(join(dir, 'doc.preview.png')), 0, 0);
  for (const canvas of [layer.canvas, doc.canvas, preview]) {
    assert.deepEqual(pixel(canvas, 12, 3), [255, 0, 0, 255]);
    assert.deepEqual(pixel(canvas, 12, 8), [0, 0, 255, 255]);
    assert.equal(pixel(canvas, 2, 3)[3], 0);
  }
});

test('shared layered PSD retains original layers, one link, independent placements and merged pixels', async () => {
  const data = writePsdBuffer({ width: 16, height: 16, canvas: tile,
    children: [{ name: 'base', canvas: tile }, { name: 'copy', hidden: true, canvas: tile }] });
  writeFileSync(join(dir, 'nested.psd'), data);
  const nested = { ...base, src: 'nested.psd', instance: '共享' };
  const doc = await run([{ ...nested, quad }, { ...nested, name: 'second', left: 30 }]);
  assert.equal(doc.linkedFiles.length, 1);
  const [link] = doc.linkedFiles;
  assert.equal(link.type, '8BPS');
  assert.ok(data.equals(link.data));
  assert.deepEqual(readPsd(link.data).children.map(l => l.name), ['base', 'copy']);
  const [a, b] = doc.children.map(l => l.placedLayer);
  assert.equal(a.id, link.id);
  assert.equal(b.id, link.id);
  assert.notEqual(a.placed, b.placed);
  assert.deepEqual(a.transform, quad);
  assert.deepEqual(b.transform, [30, 0, 46, 0, 46, 16, 30, 16]);
  assert.deepEqual(pixel(doc.canvas, 32, 3), [255, 0, 0, 255]);
  assert.deepEqual(pixel(doc.canvas, 12, 8), [0, 0, 255, 255]);
});

test('rejects ambiguous geometry, malformed quadrilaterals and conflicting instance sources', async () => {
  for (const key of ['fit', 'left', 'top', 'rotate', 'transform'])
    await assert.rejects(run([{ ...base, quad, [key]: 0 }]), /conflicts/);
  for (const invalid of [null, [1], [0, 0, 8, 8, 8, 0, 0, 8], [0, 0, 8, 0, 2, 2, 0, 8],
    [0, 0, 1, 0, 2, 0, 0, 8], [0, 0, 30001, 0, 30001, 5, 0, 5]])
    await assert.rejects(run([{ ...base, quad: invalid }]), /quad/);
  for (const instance of [null, ' ', 3]) await assert.rejects(run([{ ...base, instance }]), /instance/);
  const first = { ...base, instance: 'A' };
  writeFileSync(join(dir, 'other.png'), readFileSync(file));
  await assert.rejects(run([first, { ...first, name: 'other', src: 'other.png' }]), /same src/);
});

test('PSD placeholder composites are rejected even when decodable', async () => {
  const versionInfo = { hasRealMergedData: false, writerName: 'test', readerName: 'test', fileVersion: 1 };
  writeFileSync(join(dir, 'placeholder.psd'), writePsdBuffer({ width: 16, height: 16, canvas: tile,
    imageResources: { versionInfo }, children: [{ name: 'base', canvas: tile }] }));
  await assert.rejects(run([{ ...base, src: 'placeholder.psd' }]), /missing merged image/);
});

test('PSD header and perspective scratch memory are budgeted before rendering', async () => {
  const layer = {}, linkedFiles = [];
  const args = { file, spec: { ...base, quad }, layer, linkedFiles, document: { width: 24, height: 24 } };
  let remaining = readFileSync(file).length * 5 + 16 * 16 * 4 + 24 * 24 * 24;
  const reserve = n => { if ((remaining -= n) < 0) throw Error('over budget'); };
  await assert.rejects(placeImage({ ...args, reserve }), /over budget/);
  const header = Buffer.alloc(26), src = join(dir, 'bad.psd');
  header.write('8BPS');
  for (const [offset, n] of [[4, 1], [12, 3], [16, 20000], [20, 20000], [22, 8], [24, 3]]) header.writeUInt16BE(n, offset);
  writeFileSync(src, header);
  remaining = 1024 * 1024;
  await assert.rejects(placeImage({ ...args, file: src, reserve }), /over budget/);
  header.writeUInt16BE(16, 22);
  writeFileSync(src, header);
  await assert.rejects(placeImage({ ...args, file: src, reserve() {} }), /RGB 8-bit/);
  assert.deepEqual(layer, {});
  assert.deepEqual(linkedFiles, []);
});
