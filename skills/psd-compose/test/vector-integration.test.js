import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createCanvas } from '@napi-rs/canvas';
import { readPsd } from 'ag-psd';
import { compose } from '../lib/assemble.js';
import { describeLayer } from '../scripts/photopea-structure.mjs';

test('Photopea raster proxy does not hide the actual user mask', () => {
  const layer = {vectorMask:{paths:[]},mask:{fromVectorData:true}};
  assert.equal(describeLayer(layer).mask, null);
  assert.deepEqual(describeLayer({...layer,realMask:{disabled:true}}).mask, {disabled:true,density:1,feather:0});
  const realMask = {userMaskDensity:0.75,userMaskFeather:14};
  assert.deepEqual(describeLayer({...layer,realMask}).mask, {disabled:false,density:0.75,feather:14});
});

test('vector guide composes independent native shapes with a real hole', async t => {
  const guide = readFileSync(new URL('../references/manifest.md', import.meta.url),'utf8');
  const dir = mkdtempSync(join(tmpdir(),'psq-guide-vector-'));
  t.after(() => rmSync(dir,{recursive:true,force:true}));
  const file = join(dir,'manifest.json');
  const section = guide.split(/^## /m).find(s => s.startsWith('原生形状与矢量蒙版\n'));
  const example = section?.match(/```json\n([\s\S]*?)\n```/)?.[1];
  assert.ok(example, 'missing vector manifest in the shape section');
  writeFileSync(file, example);
  const {out} = await compose(file,join(dir,'guide.psd'));
  const doc = readPsd(readFileSync(out));
  assert.equal(doc.children[2].vectorStroke.lineCapType, 'round');
  assert.deepEqual(sample(doc.canvas,80,80),[255,245,220,255]);
});

const rect = { shape: 'rect', left: 8, top: 8, width: 32, height: 32 };
const shape = { name: '方块', type: 'shape', fill: '#ff0000' };
const sample = (canvas, x, y = 16) => [...canvas.getContext('2d').getImageData(x, y, 1, 1).data];
function fixture(t) {
  const dir = mkdtempSync(join(tmpdir(), 'psq-vectors-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const png = createCanvas(48, 48), ctx = png.getContext('2d');
  ctx.fillStyle = 'blue';
  ctx.fillRect(0, 0, 48, 48);
  writeFileSync(join(dir, 'blue.png'), png.toBuffer('image/png'));
  ctx.fillStyle = '#fff';
  ctx.fillRect(0, 0, 48, 48);
  ctx.fillStyle = '#000';
  ctx.fillRect(0, 24, 48, 24);
  writeFileSync(join(dir, 'mask.png'), png.toBuffer('image/png'));
  return async layers => {
    const src = join(dir, 'm.json');
    writeFileSync(src, JSON.stringify({ width: 48, height: 48, background: '#fff', layers }));
    const { out } = await compose(src, join(dir, 'a.psd'));
    return readPsd(readFileSync(out));
  };
}

test('PSD boolean components and composite agree at left, overlap and right', async t => {
  const run = fixture(t);
  for (const [operation, want] of Object.entries({combine:'111', subtract:'100', intersect:'010', exclude:'101'})) {
    const doc = await run([{ ...shape, paths: [{ ...rect, width: 20 }, { ...rect, left: 20, width: 20, operation }] }]);
    const layer = doc.children[1];
    assert.equal(layer.vectorMask.paths[1].operation, operation);
    assert.equal(layer.vectorFill.type, 'color');
    assert.equal([12,24,36].map(x => Number(sample(doc.canvas,x)[1] === 0)).join(''), want, operation);
  }
});

test('independent vector mask clips offset image without touching source pixels and combines with raster mask', async t => {
  const run = fixture(t);
  for (const disabled of [false, true]) {
    const doc = await run([{ name:'image', src:'blue.png', left:4, top:3, mask:{src:'mask.png'}, vectorMask:{...rect, disabled} }]);
    const image = doc.children[1];
    assert.equal(image.vectorMask.disable, disabled);
    assert.deepEqual(sample(image.canvas,1), [0,0,255,255]);
    assert.equal(sample(doc.canvas,5)[0], disabled ? 0 : 255);
    assert.equal(sample(doc.canvas,20)[0], 0);
    assert.equal(sample(doc.canvas,20,30)[0], 255);
  }
});

test('group mask, clipped fill and sibling reuse retain editable shape', async t => {
  const run = fixture(t);
  const doc = await run([{type:'group',name:'g',vectorMask:{...rect,width:16},layers:[
    {...shape,...rect,shape:'ellipse'}, {name:'paint',src:'blue.png',clipping:true},
  ]}, {type:'group',name:'empty',hidden:true,layers:[{...shape,...rect}]}]);
  assert.equal(doc.children[1].children[0].vectorMask.paths[0].knots.length, 4);
  assert.deepEqual(sample(doc.canvas,18), [0,0,255,255]);
  assert.deepEqual(sample(doc.canvas,30), [255,255,255,255]);
});

test('mask conflicts, malformed options and open masks fail explicitly', async t => {
  const run = fixture(t);
  await assert.rejects(run([{...shape,...rect,vectorMask:rect}]), /already uses/);
  for (const vectorMask of [null, {...rect,disabled:1}, {...rect,typo:0}, {shape:'path',path:'M1 1L5 10L20 1'}])
    await assert.rejects(run([{name:'i',src:'blue.png',vectorMask}]), /vectorMask/);
});

test('single compound SVG honors even-odd and rejects collapsed gradient stops', async t => {
  const run = fixture(t);
  const layer = { ...shape, shape:'path', path:'M2 2H46V46H2Z M10 10H30V30H10Z', fillRule:'even-odd' };
  const doc = await run([layer]);
  assert.deepEqual(sample(doc.canvas,15),[255,255,255,255]);
  assert.equal(doc.children[1].vectorMask.paths[1].operation, undefined);
  await assert.rejects(run([{...layer,fill:{type:'linear',stops:[0,0.00001,1].map(at=>({at,color:'#112233'}))}}]),/PSD precision/);
});
