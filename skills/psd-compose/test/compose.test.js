import test, { after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createCanvas, loadImage } from '@napi-rs/canvas';
import { readPsd } from 'ag-psd';
import { compose } from '../lib/assemble.js';
import { verifyLayers } from '../lib/gate.js';

const dir = mkdtempSync(join(tmpdir(), 'psq-test-'));
after(() => rmSync(dir, { recursive: true, force: true }));
const src = join(dir, 'm.json'),
  out = join(dir, 'result.psd'),
  preview = join(dir, 'result.preview.png');
const save = (doc) => writeFileSync(src, JSON.stringify(doc));
const cli = (output = out) =>
  spawnSync(process.execPath, [process.env.PSQ_CLI || 'psq.js', 'compose', src, '-o', output], {
    encoding: 'utf8',
  });
const raster = (name, color) => {
  const c = createCanvas(8, 8),
    ctx = c.getContext('2d');
  ctx.fillStyle = color;
  ctx.fillRect(0, 0, 8, 8);
  writeFileSync(join(dir, name), c.toBuffer('image/png'));
  return { name, src: name };
};
const bottom = raster('bottom.png', '#808080'),
  top = raster('top.png', '#808080');
const pixels = (c) => c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
async function render(layers, extra = {}) {
  const doc = { width: 8, height: 8, layers, ...extra };
  save(doc);
  const result = await compose(src, out);
  const psd = readPsd(readFileSync(out));
  const png = createCanvas(doc.width, doc.height);
  png.getContext('2d').drawImage(await loadImage(preview), 0, 0);
  assert.deepEqual(pixels(png), pixels(psd.canvas));
  return { psd, data: pixels(png), result };
}

test('PPI preserves pixels and both resolution axes, invalid inputs preserve output', async () => {
  const { structure, differences } = await import('../scripts/photopea-structure.mjs');
  const original = await render([bottom]);
  assert.equal(original.psd.imageResources?.resolutionInfo, undefined);
  assert.deepEqual(differences({}, { resolution: { horizontal: 72 } }), []);
  assert.ok(differences({ resolution: { horizontal: 300 } }, {}).length);
  for (const ppi of [1, 150, 300, 32767]) {
    const { data } = await render([bottom], { ppi });
    assert.deepEqual(data, original.data);
    const expected = structure(readFileSync(out));
    assert.deepEqual(expected.resolution, { horizontal: ppi, vertical: ppi, horizontalUnit: 'PPI', verticalUnit: 'PPI' });
    const actual = structuredClone(expected);
    actual.resolution.vertical++;
    assert.match(differences(expected, actual).join(), /resolution.vertical/);
  }
  const prior = readFileSync(out);
  for (const ppi of [0, null, '300', -1, 1.5, 32768]) {
    await assert.rejects(render([bottom], { ppi }), /manifest.ppi/);
    assert.deepEqual(readFileSync(out), prior);
  }
});

test('CLI: Chinese type cache, style values and visibility', async () => {
  const doc = JSON.parse(readFileSync(new URL('../fixtures-verify.json', import.meta.url)));
  doc.layers[0].src = 'bottom.png';
  doc.layers[0].fit = 'stretch';
  save(doc);
  const run = cli();
  assert.equal(run.status, 0, run.stderr);
  const back = readPsd(readFileSync(out));
  const title = back.children[1];
  assert.equal(title.text.text, '验证文字层');
  assert.equal(title.text.style.fontSize, 64);
  assert.equal(title.effects.dropShadow[0].angle, 120);
  assert.equal(title.effects.dropShadow[0].choke.value, 0);
  assert.equal(title.effects.dropShadow[0].noise, 0);
  assert.equal(title.effects.stroke[0].opacity, 1);
  assert.ok(pixels(title.canvas).some((v) => v));
  const visible = readFileSync(preview);
  doc.layers[1].hidden = true;
  save(doc);
  assert.equal(cli().status, 0);
  const hidden = readFileSync(preview);
  assert.ok(!visible.equals(hidden));
  doc.layers.pop();
  save(doc);
  assert.equal(cli().status, 0);
  assert.ok(hidden.equals(readFileSync(preview)));
  const want = { name: 'x', blendMode: 'normal', opacity: 1, hidden: false, text: { text: 'a' } };
  assert.throws(() => verifyLayers([want], [{ ...want, text: { text: 'b' } }]), /text.text/);
});

test('preview and merged pixels match blend math', async () => {
  for (const [blend, expected] of [
    ['normal', 128],
    ['multiply', 64],
    ['screen', 192],
  ]) {
    const { data } = await render([bottom, { ...top, blend }]);
    assert.ok(Math.abs(data[0] - expected) <= 1, `${blend} ${data[0]}`);
  }
  const red = raster('red.png', '#ff0000');
  assert.equal((await render([bottom, { ...red, hidden: true }])).data[0], 128);
  assert.ok(Math.abs((await render([bottom, { ...red, opacity: 0.5 }])).data[0] - 192) <= 1);
});

test('nested groups, independent grayscale mask, hidden group', async () => {
  const red = raster('red.png', '#ff0000');
  const layer = { ...red, mask: { src: 'top.png' } };
  const group = { name: 'outer', type: 'group', layers: [{ name: 'inner', type: 'group', layers: [layer] }] };
  const { data, psd } = await render([group], { background: '#000' });
  const l = psd.children[1].children[0].children[0];
  assert.equal(pixels(l.canvas)[0], 255);
  assert.equal(pixels(l.mask.canvas)[0], 128);
  assert.equal(data[0], 128);
  layer.mask.disabled = true;
  assert.equal((await render([group], { background: '#000' })).data[0], 255);
  group.hidden = true;
  assert.equal((await render([group], { background: '#000' })).data[0], 0);
});

test('rotated multiline text, fallback font warning', async () => {
  const t = {
    type: 'text',
    name: 't',
    text: 'one\ntwo',
    rotate: 12,
    align: 'center',
    left: 100,
    font: 'Missing-PSQ-font',
    fontSize: 24,
    fill: { r: 226, g: 82, b: 38 },
  };
  const { psd, result, data } = await render([t], { width: 200, height: 120, background: '#fff' });
  assert.ok(result.warnings.some((w) => w.includes(t.font)));
  assert.equal(psd.children[1].text.text, t.text);
  assert.ok(data.some((v) => v < 128));
});

test('CLI: reject invisible image and typo, flag clipped title, preserve last good pair', () => {
  const doc = { width: 64, height: 64, layers: [bottom] };
  save({ ...doc, background: '#fff' });
  const good = cli();
  assert.equal(good.status, 0, good.stderr);
  assert.equal(readPsd(readFileSync(out)).children[0].name, 'Background');
  const psd = readFileSync(out), png = readFileSync(preview);
  save({ ...doc, backgrounD: '#fff' });
  const typo = cli();
  save({ ...doc, layers: [{ ...bottom, left: 900 }] });
  const empty = cli();
  const unchanged = psd.equals(readFileSync(out)) && png.equals(readFileSync(preview));
  save({ ...doc, layers: [{ name: 'headline', type: 'text', text: 'ABCDEFGHIJK', fontSize: 32, left: 45 }] });
  const clipped = cli();
  assert.deepEqual([typo.status, empty.status, clipped.status, Boolean(clipped.stderr)], [1, 1, 0, true]);
  assert.match(typo.stderr, /backgrounD.*background/);
  assert.match(empty.stderr, /bottom\.png/);
  assert.match(clipped.stderr, /headline/);
  assert.ok(unchanged);
});

test('CLI budget stops before opening assets or publishing files', () => {
  save({ width: 64, height: 64, layers: [{ name: 'missing', src: 'missing.png' }] });
  const run = spawnSync(process.execPath, [process.env.PSQ_CLI || 'psq.js', 'compose', src, '-o', out], {
    encoding: 'utf8', env: { ...process.env, PSQ_MEMORY_MB: '1' },
  });
  assert.equal(run.status, 1);
  assert.match(run.stderr, /exceeds memory budget 1 MiB/);
});

test('preview warnings identify affected groups, layers and both local outputs', async () => {
  const { result } = await render([{ name: 'outer', type: 'group', layers: [
    { ...bottom, blend: 'linear-dodge' }, { ...top, effects: { dropShadow: [{ angle: 120 }] } },
  ] }]);
  assert.ok(result.warnings.some(w => /outer \/ bottom.png.*linear-dodge.*preview.*embedded/.test(w)));
  assert.ok(result.warnings.some(w => /outer \/ top.png.*effects.*preview.*embedded/.test(w)));
});

test('CLI rejects bad values, dropped fields and collisions without replacing good output', () => {
  const doc = { width: 8, height: 8, layers: [bottom] };
  save(doc);
  assert.equal(cli().status, 0);
  const psd = readFileSync(out),
    png = readFileSync(preview);
  for (const [bad, re] of [
    [{ effects: { dropShadow: [{ angle: { value: 120 } }] } }, /bottom.png.effects.dropShadow.0.angle/],
    [{ effects: { strokes: [{}] } }, /strokes/],
    [{ effects: { stroke: [{ enabled: true, unknownParameter: 42 }] } }, /unknownParameter/],
    [{ type: 'text', text: ' ' }, /empty text/],
    [{ type: 'text', text: 'Outside', left: 900 }, /empty text bitmap/],
    [{ opacity: 2 }, /opacity/],
    [{ blend: 'oops' }, /blend/],
  ]) {
    save({ ...doc, layers: [{ ...(bad.type ? { name: bottom.name } : bottom), ...bad }] });
    const run = cli();
    assert.equal(run.status, 1);
    assert.match(run.stderr, re);
  }
  save(doc);
  assert.equal(cli(src).status, 1);
  save({ ...doc, layers: [{ name: 'collision', src: preview }] });
  assert.equal(cli().status, 1);
  assert.ok(psd.equals(readFileSync(out)));
  assert.ok(png.equals(readFileSync(preview)));
});
