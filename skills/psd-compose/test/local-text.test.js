import test from 'node:test';
import assert from 'node:assert/strict';
import { createCanvas } from '@napi-rs/canvas';
import { localText, textLayer } from '../lib/typography.js';

for (const [label, options] of [
  ['fractional baseline', { text: 'Agj', left: 230.25, top: 120.75 }],
  ['centered rotation', { text: 'ABC\r\n\rXYZ', align: 'center', rotate: -39, lineHeight: 33.5 }],
  ['right alignment', { text: '   AB   ', align: 'right', rotate: 90 }],
  ['fallback font', { text: '标题 A🚀', font: 'psq-missing-family', align: 'center' }],
  ['partial clipping', { text: 'ABCDE\nFg', left: -10, top: -15, rotate: 23 }],
  ['fully clipped', { text: 'Away', left: 600 }],
]) {
  test(`local text matches document render: ${label}`, () => {
    const spec = { name: label, fontSize: 32, left: 230, top: 120, fill: { r: 31, g: 85, b: 193 }, ...options };
    const width = 480, height = 360;
    const full = createCanvas(width, height);
    const expected = new Set(), warnings = new Set(), charges = [];
    const data = textLayer(spec, full, expected);
    const { text, canvas, left, top } = localText(spec, width, height, warnings, bytes => charges.push(bytes));
    assert.deepEqual(text, data);
    assert.deepEqual(warnings, expected);
    assert.deepEqual(charges, [canvas.width * canvas.height * 24]);
    assert.ok(canvas.width * canvas.height < width * height / 2);
    assert.ok(Number.isInteger(left) && left >= 0 && left + canvas.width <= width);
    assert.ok(Number.isInteger(top) && top >= 0 && top + canvas.height <= height);
    const restored = createCanvas(width, height).getContext('2d');
    restored.drawImage(canvas, left, top);
    const a = full.getContext('2d').getImageData(0, 0, width, height).data;
    const b = restored.getImageData(0, 0, width, height).data;
    assert.equal(a.findIndex((value, i) => value !== b[i]), -1);
  });
}

test('distant lines reserve their union before allocating a large cache', () => {
  const spec = { name: 'wide', text: 'A\nB', left: 100, top: 100, rotate: -45, lineHeight: 40000 };
  const stop = Error('budget exceeded');
  assert.throws(() => localText(spec, 30000, 30000, new Set(), bytes => {
    assert.ok(bytes > 28000 ** 2 * 24);
    throw stop;
  }), stop);
});
