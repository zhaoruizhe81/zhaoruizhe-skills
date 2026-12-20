import test from 'node:test';
import assert from 'node:assert/strict';
import { createCanvas } from '@napi-rs/canvas';
import { pixelDiff, comparison } from '../scripts/pixel-diff.mjs';

test('diff tracks alpha and bounds across strip boundaries without counting invisible pixels', async () => {
  const c = createCanvas(1024, 258), ctx = c.getContext('2d');
  const a = c.toBuffer('image/png');
  ctx.fillStyle = 'rgba(0,0,0,0.5)';
  ctx.fillRect(100, 255, 3, 3);
  const b = c.toBuffer('image/png');
  const diff = await pixelDiff(a, b);
  assert.equal(diff.changed, 9);
  assert.deepEqual(diff.bounds, [100,255,103,258]);
  assert.equal((await pixelDiff(a, b, 128)).bounds, null);
  await assert.rejects(pixelDiff(a, b, -1), /tolerance/);
  await assert.rejects(pixelDiff(a, createCanvas(2, 2).toBuffer('image/png')), /size mismatch/);
  assert.equal((await comparison('x.psd', b, {}, true)).skipped, 'edited content');
});
