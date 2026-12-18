import { test } from 'node:test';
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { createCanvas } from '@napi-rs/canvas';
import { readPsd, writePsdBuffer } from 'ag-psd';
import '../lib/assemble.js';

// Raw dependency probe. The manifest exposes embedded images but not adjustment layers.
test('ag-psd: embedded PNG bytes and brightness adjustment survive round trip', () => {
  const canvas = createCanvas(16, 16);
  canvas.getContext('2d').fillRect(2, 2, 8, 8);
  const id = randomUUID(),
    data = canvas.toBuffer('image/png');
  const placedLayer = {
    id,
    placed: randomUUID(),
    type: 'raster',
    width: 16,
    height: 16,
    transform: [0, 0, 16, 0, 16, 16, 0, 16],
    resolution: { units: 'Density', value: 72 },
  };
  const bytes = writePsdBuffer({
    width: 16,
    height: 16,
    canvas,
    linkedFiles: [{ id, name: 'source.png', data }],
    children: [
      { name: 'object', canvas, placedLayer },
      { name: 'tone', adjustment: { type: 'brightness/contrast', brightness: 10, contrast: 5 } },
    ],
  });
  const back = readPsd(bytes);
  assert.equal(back.children[0].placedLayer.id, back.linkedFiles[0].id);
  assert.ok(data.equals(back.linkedFiles[0].data));
  assert.equal(back.children[1].adjustment.brightness, 10);
  assert.equal(back.children[1].adjustment.contrast, 5);
});
