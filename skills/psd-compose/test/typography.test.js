import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { createCanvas, GlobalFonts } from '@napi-rs/canvas';
import { textLayer } from '../lib/typography.js';

function draw(layer, size = 64) {
  const warnings = new Set();
  const canvas = createCanvas(size, size);
  const data = textLayer({ name: '标题', fontSize: 32, ...layer }, canvas, warnings);
  return { data, canvas, warnings: [...warnings] };
}

// Compare to a full render on a larger canvas with a 64px central crop.
function ink(layer, offset = 320) {
  const size = 2 * offset + 64;
  const { canvas } = draw({ ...layer, left: offset + (layer.left ?? 0), top: offset + (layer.top ?? 0) }, size);
  const { data } = canvas.getContext('2d').getImageData(0, 0, size, size);
  let minX = size, minY = size, maxX = 0, maxY = 0;
  for (let i = 3; i < data.length; i += 4) {
    if (!data[i]) continue;
    const x = (i >> 2) % size - offset, y = Math.floor((i >> 2) / size) - offset;
    minX = Math.min(minX, x);
    minY = Math.min(minY, y);
    maxX = Math.max(maxX, x + 1);
    maxY = Math.max(maxY, y + 1);
  }
  return { left: -minX, right: maxX - 64, top: -minY, bottom: maxY - 64 };
}

for (const [label, layer] of [
  ['right bleed', { text: 'ABCDEFGHIJK', left: 45 }],
  ['right alignment', { text: 'ABCD', left: 48, align: 'right' }],
  ['centered multiline', { text: 'ABCDE\r\n\rXYZ', left: 32, top: -16, align: 'center', lineHeight: 33 }],
  ['rotation', { text: 'ABCDE\nFg', left: 32, top: 0, align: 'center', rotate: -39 }],
  ['quarter turn', { text: 'ABCDEF\nG', left: 16, rotate: 90 }],
]) {
  test(`text clipping matches rendered ink: ${label}`, () => {
    const edges = Object.entries(ink(layer)).filter(([, n]) => n > 0);
    assert.ok(edges.length);
    assert.deepEqual(draw(layer).warnings, [
      `标题: text clipped: ${edges.map(([edge, n]) => `${edge} ${n}px`).join(', ')}`,
    ]);
  });
}

test('no clipping for whitespace or empty corners of a rotated glyph touching the edge', () => {
  assert.deepEqual(draw({ text: 'A          \n\n   ', left: 6 }).warnings, []);
  const layer = { text: 'O', rotate: 45, left: 0, top: 0 };
  const { left } = ink(layer);
  assert.deepEqual(draw({ ...layer, left }).warnings, []);
  assert.deepEqual(draw({ ...layer, left: left - 1 }).warnings, ['标题: text clipped: left 1px']);
});

test('large rotated type matches ink across tile boundaries', () => {
  const layer = { text: 'OOOOOOOOOO', fontSize: 300, rotate: 45, align: 'center', left: 32, top: -268 };
  const { left, right, top, bottom } = ink(layer, 1300);
  assert.deepEqual(draw(layer).warnings, [
    `标题: text clipped: left ${left}px, right ${right}px, top ${top}px, bottom ${bottom}px`,
  ]);
});

test('PSD text, baseline, leading and validation remain compatible', () => {
  const { data } = draw({ text: 'A\r\nB\rC', left: 32, top: 3, align: 'center' });
  assert.equal(data.text, 'A\nB\nC');
  assert.deepEqual(data.transform, [1, 0, -0, 1, 32, 35]);
  assert.equal(data.style.leading, 38.4);
  assert.equal(data.paragraphStyle.justification, 'center');
  assert.throws(() => draw({ text: ' ' }), /empty text/);
  assert.throws(() => draw({ text: 'x', lineHeight: 0 }), /invalid typography/);
  assert.throws(() => draw({ text: 'x', fill: { r: 0, g: 0, b: 0, a: 1 } }), /RGB/);
});

test('missing family reports unique affected characters without claiming missing glyphs', () => {
  const font = 'psq-font-does-not-exist';
  const { data, warnings } = draw({ font, text: 'A中中\r\n🚀\uFE0F' }, 256);
  assert.deepEqual(warnings, [`标题: missing local font ${font}, preview may use fallback (A中🚀)`]);
  assert.equal(data.style.font.name, font);
});

test('a local Latin family reports only uncovered characters', (t) => {
  const family = ['Arial', 'Liberation Sans', 'DejaVu Sans'].find((name) =>
    GlobalFonts.has(name) && spawnSync('fc-match', ['-f', '%{family}', name], { encoding: 'utf8' })
      .stdout?.split(',').includes(name));
  if (!family) return t.skip('No reference Latin font');
  const font = family.toLowerCase();
  const { warnings } = draw({ font, text: 'A中中\n文B' }, 256);
  assert.deepEqual(warnings, [`标题: missing glyphs in ${font}: 中文, preview may use fallback`]);
  assert.deepEqual(draw({ font, text: 'Cafe\u0301\u200d' }, 256).warnings, []);
});

test('missing fontconfig leaves coverage unverified without claiming substitution', (t) => {
  const font = GlobalFonts.families.find(({ family }) =>
    !['Arial', 'Liberation Sans', 'DejaVu Sans'].includes(family) && !family.startsWith('.'))?.family;
  if (!font) return t.skip('No local family');
  const path = process.env.PATH;
  try {
    process.env.PATH = '';
    assert.deepEqual(draw({ font, text: 'A中' }, 256).warnings, [
      `标题: glyph coverage unverified for ${font} (A中)`,
    ]);
  } finally {
    if (path === undefined) delete process.env.PATH;
    else process.env.PATH = path;
  }
});
