import test, { after } from 'node:test';
import assert from 'node:assert/strict';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { createCanvas, loadImage } from '@napi-rs/canvas';
import { readPsd } from 'ag-psd';
import { compose } from '../lib/assemble.js';
import { verifyEmbedded, verifyLayers } from '../lib/gate.js';
import { structure, differences } from '../scripts/photopea-structure.mjs';

const dir = mkdtempSync(join(tmpdir(), 'psq-native-'));
after(() => rmSync(dir, { recursive: true, force: true }));
const src = join(dir, 'manifest.json'), out = join(dir, 'sample.psd');
const preview = join(dir, 'sample.preview.png');
function asset(name, color, width = 16) {
  const c = createCanvas(width, 16), ctx = c.getContext('2d');
  ctx.fillStyle = color;
  ctx.fillRect(0, 0, width, 16);
  writeFileSync(join(dir, name), c.toBuffer('image/png'));
  return { name, src: name };
}
const base = { ...asset('底层.png', '#f00'), left: -8, preserveOutside: true };
const clip = { ...asset('blue.png', '#00f'), clipping: true, smartObject: true };
const green = { ...asset('green.png', '#0f0', 4), clipping: true };
const mask = asset('mask.png', '#fff');
async function run(layers) {
  writeFileSync(src, JSON.stringify({ width: 16, height: 16, layers, background: '#fff' }));
  await compose(src, out);
  return readPsd(readFileSync(out));
}
const rgba = (c, x) => [...c.getContext('2d').getImageData(x, 5, 1, 1).data];

test('document fills have no synthetic paths, explicit masks remain independent', async () => {
  const fill = { name: 'solid', type: 'fill', fill: '#00ff00' };
  const gradient = { type: 'radial', stops: [{ at: 0, color: '#ffffff' }, { at: 1, color: '#112233', opacity: 0.425 }] };
  const doc = await run([fill, { ...fill, name: 'fade', fill: gradient,
    vectorMask: { shape: 'ellipse', width: 10, height: 10 } }]);
  const [, solid, fade] = doc.children;
  assert.equal(solid.vectorMask, undefined);
  assert.equal(solid.vectorFill.color.g, 255);
  assert.equal(fade.vectorMask.paths.length, 1);
  assert.equal(fade.vectorFill.style, 'radial');
  assert.equal(fade.vectorFill.opacityStops[1].opacity, 0.425);
  await assert.rejects(run([{ ...fill, fill: null }]), /requires paint/);
});

test('transform restores an initially off-canvas asset before smart corner mapping', async () => {
  const doc = await run([{ ...green, clipping: false, left: -30, transform: { x: 32 } },
    { ...clip, clipping: false, transform: { scaleX: -1 } }]);
  assert.equal(doc.children[1].left, 2);
  assert.deepEqual(doc.children[2].placedLayer.transform, [16, 0, 0, 0, 0, 16, 16, 16]);
  await assert.rejects(run([{ ...base, rotate: 3, transform: {} }]), /conflicts/);
});

test('manifest rich text rejects a changed local tracking value on readback', async () => {
  const doc = await run([{ name: 'caption', type: 'text', text: 'Hi', fontSize: 8,
    box: { width: 16, height: 16 }, tracking: 10, runs: [{ start: 1, length: 1, tracking: 40 }] }]);
  const layer = doc.children[1];
  const text = layer.text;
  assert.deepEqual(text.boxBounds, [0, 0, 16, 16]);
  assert.equal(text.styleRuns[1].style.tracking, 40);
  const changed = structuredClone(text);
  changed.styleRuns[1].style.tracking = 10;
  assert.throws(() => verifyLayers([layer], [{ ...layer, text: changed }]), /tracking/);
});

test('nested smart clipping chain preserves off-canvas base, embedded original and masked preview', async () => {
  const doc = await run([{ type: 'group', name: 'group', layers: [
    { ...base, mask: { src: mask.src } }, { ...clip, rotate: 90 }, green,
  ] }]);
  const [bottom, smart, top] = doc.children[1].children;
  assert.deepEqual([bottom.left, bottom.right, bottom.canvas.width], [-8, 8, 16]);
  assert.deepEqual(rgba(bottom.canvas, 0), [255, 0, 0, 255]);
  assert.ok(smart.clipping && top.clipping);
  assert.equal(doc.linkedFiles[0].id, smart.placedLayer.id);
  assert.ok(readFileSync(join(dir, clip.src)).equals(doc.linkedFiles[0].data));
  const png = createCanvas(16, 16);
  png.getContext('2d').drawImage(await loadImage(preview), 0, 0);
  for (const c of [doc.canvas, png]) {
    assert.deepEqual(rgba(c, 1), [0, 255, 0, 255]);
    assert.deepEqual(rgba(c, 6), [0, 0, 255, 255]);
    assert.deepEqual(rgba(c, 12), [255, 255, 255, 255]);
  }
  const expected = structure(readFileSync(out));
  const actual = structuredClone(expected);
  const group = actual.layers[1].children;
  group[0].outsideBounds[0]++;
  group[1].smartObject.transform[0]++;
  group[2].clipping = false;
  assert.equal(differences(expected, actual).length, 3);
  assert.throws(() => verifyEmbedded(doc.linkedFiles, [{ ...doc.linkedFiles[0], data: Buffer.of(0) }]), /embedded bytes/);
  assert.throws(() => verifyLayers([top], [{ ...top, clipping: false }]), /clipping/);
  assert.throws(() => verifyLayers([bottom], [{ ...bottom, left: 0 }]), /bounds/);
  const changed = { ...smart.placedLayer, transform: Array(8).fill(0) };
  assert.throws(() => verifyLayers([smart], [{ ...smart, placedLayer: changed }]), /transform/);
});

test('duplicate embedded sources stay independent and invalid chains never replace last output', async () => {
  const smart = { ...clip, clipping: false };
  const doc = await run([smart, smart]);
  assert.equal(new Set(doc.children.slice(1).map(l => l.placedLayer.id)).size, 2);
  const original = [out, preview].map(p => readFileSync(p));
  for (const layers of [[clip], [base, { name: 'nested', type: 'group', layers: [clip] }],
    [{ ...base, rotate: 10 }], [{ ...smart, preserveOutside: false }], [{ ...base, left: -16 }],
    ...['preserveOutside', 'smartObject', 'clipping'].map(key => [{ ...base, [key]: 'true' }])]) {
    await assert.rejects(run(layers), /clip|rotate|preserveOutside|transparent|boolean/i);
    assert.deepEqual([out, preview].map(p => readFileSync(p)), original);
  }
});
