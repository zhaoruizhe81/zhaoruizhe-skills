import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { readPsd } from 'ag-psd';
import { createCanvas, loadImage } from '@napi-rs/canvas';
import { compose } from '../lib/assemble.js';
import { verifyLayout, verifyLayers } from '../lib/gate.js';
import { structure, differences } from '../scripts/photopea-structure.mjs';

function build(t) {
  const dir = mkdtempSync(join(tmpdir(), 'psq-boards-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  return async (layers, guides) => {
    const json = join(dir, 'input.json');
    writeFileSync(json, JSON.stringify({ width: 30, height: 12, layers, guides, ppi: 300 }));
    const { out, preview } = await compose(json, join(dir, 'out.psd'));
    const bytes = readFileSync(out);
    return { bytes, doc: readPsd(bytes), preview };
  };
}

const red = { name: 'ink', type: 'fill', fill: '#ff0000' };
const board = { name: 'board', type: 'artboard', width: 12, height: 8, top: 2, layers: [red] };

test('transparent boards clip only the composite, retain bleed and share document-space guides and PPI', async t => {
  const guides = [{ direction: 'vertical', location: 15.03125 }, { direction: 'horizontal', location: 2 }];
  const { doc, bytes, preview } = await build(t)([
    { ...board, lock: { artboards: true }, label: 'red' },
    { ...board, name: 'two', left: 18, layers: [ { ...red, fill: '#0000ff', label: 'blue', lock: { all: true } } ] },
  ], guides);
  assert.equal(doc.artboards.count, 2);
  assert.equal(doc.imageResources.resolutionInfo.horizontalResolution, 300);
  assert.deepEqual(doc.imageResources.gridAndGuidesInformation.guides.map(({ direction, location }) => ({ direction, location })), guides);
  assert.deepEqual(doc.children[1].artboard.rect, { left: 18, top: 2, right: 30, bottom: 10 });
  assert.equal(doc.children[0].artboard.backgroundType, 3);
  assert.equal(doc.children[0].protected.artboards, true);
  const ink = doc.children[1].children[0];
  assert.equal(ink.protected.all, true);
  assert.equal(ink.layerColor, 'blue');
  assert.equal(ink.canvas.width, 30);
  const ctx = createCanvas(30, 12).getContext('2d');
  ctx.drawImage(await loadImage(preview), 0, 0);
  for (const c of [ctx, doc.canvas.getContext('2d')]) {
    const sample = (x, y) => Array.from(c.getImageData(x, y, 1, 1).data);
    assert.deepEqual(sample(11, 9), [255, 0, 0, 255]);
    assert.deepEqual(sample(18, 2), [0, 0, 255, 255]);
    for (const [x, y] of [[12, 2], [17, 8], [11, 1], [29, 10]]) assert.equal(sample(x, y)[3], 0);
  }
  const changed = readPsd(bytes);
  changed.imageResources.gridAndGuidesInformation.guides[0].location++;
  changed.children[0].artboard.rect.left++;
  assert.throws(() => verifyLayout(doc, changed), /guides/);
  assert.throws(() => verifyLayers(doc.children, changed.children), /artboard.rect.left/);
  const summary = structure(bytes), altered = structuredClone(summary);
  altered.guides.pop();
  altered.artboardCount--;
  altered.layers[0].artboard.rect.right--;
  altered.layers[1].children[0].lock = [];
  altered.layers[1].children[0].label = 'none';
  assert.equal(differences(summary, altered).length, 5);
});

test('individual locks use native PSD flags and preserve an unlocked sibling', async t => {
  const { doc } = await build(t)([{ ...red, label: 'seafoam', lock: { transparency: true, pixels: true, position: true } },
    { ...red, name: 'free', lock: { all: false } }]);
  const [locked, free] = doc.children;
  assert.deepEqual(locked.protected, { transparency: true, composite: true, position: true });
  assert.equal(locked.transparencyProtected, true);
  assert.equal(locked.layerColor, 'seafoam');
  assert.equal(Object.values(free.protected).some(Boolean), false);
});

test('malformed guides, invalid protection, and nested or off-document boards cannot be published', async t => {
  const run = build(t);
  for (const guide of [null, { direction: 'y', location: 1 }, { direction: 'horizontal', location: 13 },
    { direction: 'vertical', location: 0.01 }, { direction: 'vertical', location: 10, locked: true }])
    await assert.rejects(run([red], [guide]), /guides/);
  for (const fields of [{ label: 'purple' }, { lock: { all: 1 } }, { lock: { locked: true } }, { lock: {} }])
    await assert.rejects(run([{ ...red, ...fields }]), /label|lock/);
  for (const spec of [{ ...board, width: 0 }, { ...board, left: 19 }, { ...board, top: 0.5 },
    { name: 'g', type: 'group', layers: [board] }, { ...board, layers: [board] }])
    await assert.rejects(run([spec]), /artboard/);
});
