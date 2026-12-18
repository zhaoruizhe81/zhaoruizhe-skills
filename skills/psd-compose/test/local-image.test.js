import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createCanvas } from '@napi-rs/canvas';
import { readPsd } from 'ag-psd';
import { compose } from '../lib/assemble.js';

test('offset mask and clipping chain keep document coordinates across reused group buffers', async t => {
  const dir = mkdtempSync(join(tmpdir(), 'psq-offset-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  function asset(name, color, size = 5) {
    const c = createCanvas(size, size), ctx = c.getContext('2d');
    ctx.fillStyle = color;
    ctx.fillRect(0, 0, size, size);
    if (name === 'mask') {
      ctx.fillStyle = '#fff';
      ctx.fillRect(11, 8, 3, 5);
    }
    writeFileSync(join(dir, name+'.png'), c.toBuffer('image/png'));
    return { name, src: name+'.png' };
  }
  const red = asset('red', 'red'), blue = asset('blue', 'blue');
  const mask = { src: asset('mask', 'black', 32).src };
  const group = (name, ...layers) => ({ type: 'group', name, layers });
  const layers = [group('one', { ...red, left: 10, top: 8, mask },
    { ...blue, clipping: true, left: 12, top: 9 }),
    group('two', { ...blue, left: -2, top: 29 })];
  const manifest = join(dir, 'doc.json'), output = join(dir, 'out.psd');
  writeFileSync(manifest, JSON.stringify({ width: 32, height: 32, layers }));
  const result = await compose(manifest, output);
  assert.deepEqual(result.layers.filter(l => l.bounds).map(l => l.bounds),
    [[10,8,15,13], [12,9,17,14], [0,29,3,32]]);
  const ctx = readPsd(readFileSync(output)).canvas.getContext('2d');
  const pixel = (x,y) => [...ctx.getImageData(x,y,1,1).data];
  assert.deepEqual(pixel(10,9), [0,0,0,0]);
  assert.deepEqual(pixel(11,9), [255,0,0,255]);
  assert.deepEqual(pixel(12,9), [0,0,255,255]);
  assert.deepEqual(pixel(14,9), [0,0,0,0]);
  assert.deepEqual(pixel(1,30), [0,0,255,255]);
});
