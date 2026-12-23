import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { createCanvas, loadImage } from '@napi-rs/canvas';
import { writePsdBuffer } from 'ag-psd';
import { compose } from '../lib/assemble.js';
import { structure, differences, describeLayer } from '../scripts/photopea-structure.mjs';
import { exitCode, pending, inspectStructure, inspectRender } from '../scripts/acceptance.mjs';
import { planEdit, inspectEdit } from '../scripts/photopea-edit.mjs';
import { verify } from '../scripts/verify-photoshop.mjs';

function folder(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'psq-review-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  return name => path.join(dir, name);
}
function solid(color, width = 12, height = 12) {
  const c = createCanvas(width, height), ctx = c.getContext('2d');
  ctx.fillStyle = color;
  ctx.fillRect(0, 0, width, height);
  return c;
}

test('independent comparison detects in-canvas moves, replaced pixels, mask changes and hidden duplicates', () => {
  const doc = (left, color, gray) => structure(writePsdBuffer({ width: 100, height: 20, children: [
    { name: 'group', hidden: true, children: [ { name: 'item', canvas: solid('red') },
      { name: 'item', left, canvas: solid(color), mask: { canvas: solid(gray, 100, 20), defaultColor: 0 } } ] },
  ] }));
  const a = doc(5, 'red', 'white');
  for (const [b, key] of [[doc(65, 'red', 'white'), 'bounds'], [doc(5, 'blue', 'white'), 'pixels'],
    [doc(5, 'red', 'black'), 'mask.pixels']]) {
    const errors = differences(a, b);
    assert.ok(errors.some(error => error.includes(`children[1].${key}`)), errors.join());
  }
});

test('invalid mask dimensions are caught before native decode', async t => {
  const file = folder(t), png = solid('white').toBuffer('image/png');
  png.writeUInt32BE(100000, 16);
  fs.writeFileSync(file('mask.png'), png);
  fs.writeFileSync(file('a.json'), JSON.stringify({ width: 12, height: 12, layers: [
    { name: 'masked', type: 'fill', fill: '#222222', mask: { src: 'mask.png' } },
  ] }));
  await assert.rejects(compose(file('a.json'), file('a.psd')), /mask must match document size/);
});

test('unchanged structure with transparent render fails, keeps old good PNG and emits a heatmap', async t => {
  const file = folder(t), input = file('a.psd'), out = file('a.native.png');
  const psd = writePsdBuffer({ width: 12, height: 12, children: [{ name: 'one', canvas: solid('red') }] });
  fs.writeFileSync(input, psd);
  fs.writeFileSync(file('a.preview.png'), solid('red').toBuffer('image/png'));
  fs.writeFileSync(out, 'previous');
  const simulate = color => dir => {
    fs.writeFileSync(path.join(dir, 'roundtrip.psd'), psd);
    fs.writeFileSync(path.join(dir, 'render.png'), solid(color).toBuffer('image/png'));
  };
  const result = await verify(input, { out }, simulate('transparent'));
  assert.equal(result.pass, false);
  assert.equal(result.structurePass, true);
  assert.equal(result.visualStatus, 'fail');
  assert.equal(result.editabilityStatus, 'untested');
  assert.equal(result.pixelDiff.changed, 144);
  assert.ok(fs.existsSync(result.pixelDiff.heatmap));
  assert.equal(fs.readFileSync(out, 'utf8'), 'previous');
  const reference = file('a.preview.png');
  assert.equal((await verify(input, { out, reference }, simulate('blue'))).visualStatus, 'fail');
  fs.unlinkSync(reference);
  assert.equal((await verify(input, { out }, simulate('red'))).visualStatus, 'review');
});

test('review, reference failure and threshold pass distinguish pixel evidence; heatmap isolates affected pixels', async t => {
  const file = folder(t), input = file('a.psd'), preview = file('a.preview.png'), out = file('review.png');
  const image = solid('#333333'), ctx = image.getContext('2d');
  fs.writeFileSync(preview, image.toBuffer('image/png'));
  ctx.fillStyle = '#373333';
  ctx.fillRect(7, 4, 1, 1);
  const report = { ...pending(), structurePass: true };
  const check = async options => {
    await inspectRender(report, input, image.toBuffer('image/png'), { out, ...options });
    return exitCode(report);
  };
  assert.equal(await check({}), 3);
  assert.equal(report.pass, false);
  assert.deepEqual(report.pixelDiff.bounds, [7, 4, 8, 5]);
  const heat = createCanvas(12, 12).getContext('2d');
  heat.drawImage(await loadImage(report.pixelDiff.heatmap), 0, 0);
  assert.equal(heat.getImageData(7,4,1,1).data[3], 255);
  assert.equal(heat.getImageData(7,5,1,1).data[3], 0);
  assert.equal(await check({ reference: preview, tolerance: '3' }), 1);
  assert.equal(await check({ reference: preview, tolerance: '4' }), 0);
  assert.equal(report.pass, true);
  assert.equal(report.pixelDiff.heatmap, undefined);
  ctx.fillStyle = 'white';
  ctx.fillRect(0, 0, 12, 12);
  assert.equal(await check({}), 1);
  assert.ok(report.visualReasons.includes('widespread high-contrast difference'));
  assert.equal(exitCode({ ...report, error: 'timeout' }), 2);
});

test('matching font names cannot hide hollow glyphs, relocated ink or empty text caches', async t => {
  const file = folder(t), reference = file('same.png');
  fs.writeFileSync(reference, solid('red').toBuffer('image/png'));
  const text = { text: '市', style: { font: { name: 'SameFont' }, fontSize: 12 } };
  const doc = (canvas, left) => structure(writePsdBuffer({ width: 40, height: 20,
    children: [{ name: 'title', text, canvas, left, top: 3 }] }));
  const cache = solid('black'), before = doc(cache, 0);
  cache.getContext('2d').clearRect(2, 2, 8, 8);
  const r = pending();
  inspectStructure(r, before, doc(cache, 5));
  assert.equal(r.structurePass, true);
  assert.deepEqual(r.fontWarnings, []);
  assert.deepEqual(r.textWarnings[0].suspectBoxes, [[5, 3, 17, 15]]);
  assert.ok(r.textWarnings[0].reasons.includes('text bounds changed'));
  assert.ok(r.textWarnings[0].reasons.includes('glyph pixels changed'));
  await inspectRender(r, file('doc.psd'), fs.readFileSync(reference), { reference });
  assert.equal(exitCode(r), 3);
  inspectStructure(r, before, doc(solid('transparent'), 0));
  assert.ok(r.textWarnings[0].reasons.includes('empty text bitmap'));
});

test('empty editor path metadata is harmless, losing curve geometry or a warp is not', () => {
  const describe = fields => describeLayer({ text: { text: 'ABC', ...fields } });
  const empty = { textPath: { data: { type: 0, textRange: [-1, -1] } } };
  assert.deepEqual(differences(describe({}), describe(empty)), []);
  for (const spec of [{ textPath: { bezierCurve: { controlPoints: [0,0,1,1,2,1,3,0] } } }, { warp: { style:'arc', value:40 } }])
    assert.equal(differences(describe(spec), describe(empty)).length, 1);
});

test('editing requires a unique target and a changed field, then a visible change stable after reopening', async () => {
  const layer = { name: 'photo', mask: { disabled: false } };
  const expected = { layers: [structuredClone(layer), { name: 'other' }] };
  const options = { 'edit-layer': 'photo', 'edit-mask': 'disabled' };
  await assert.rejects(planEdit({ layers: [layer, layer] }, null, options), /unique/);
  await assert.rejects(planEdit(expected, null, { ...options, 'edit-text': 'x' }), /unique/);
  await assert.rejects(planEdit(expected, null, { ...options, 'edit-mask': 'enabled' }), /change/);
  const plan = await planEdit(expected, null, options);
  assert.deepEqual(plan.indices, [1]);
  const a = solid('red').toBuffer('image/png'), b = solid('blue').toBuffer('image/png');
  for (const [first, last, status] of [[a, a, 'fail'], [b, a, 'fail'], [b, b, 'pass']]) {
    const report = { ...pending(true), document: expected, structurePass: true };
    await inspectEdit(report, plan, { document: expected, errors: [] }, null, a, first, last);
    assert.equal(report.editabilityStatus, status);
  }
});
