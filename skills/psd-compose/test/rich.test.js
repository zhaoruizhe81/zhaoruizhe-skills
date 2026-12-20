import test from 'node:test';
import assert from 'node:assert/strict';
import { createCanvas } from '@napi-rs/canvas';
import { initializeCanvas, readPsd, writePsdBuffer } from 'ag-psd';
import { localText } from '../lib/typography.js';

initializeCanvas(createCanvas);
const red = { r: 255, g: 0, b: 0 };
function draw(options, warnings = new Set()) {
  return localText({ name: 'sample', text: 'HH', fontSize: 24, left: 40, top: 40, ...options },
    400, 300, warnings, () => {});
}

function reopen(layer) {
  const buffer = writePsdBuffer({ width: 400, height: 300, children: [layer] });
  return readPsd(buffer, { skipLayerImageData: true, skipCompositeImageData: true }).children[0].text;
}

function ink({ canvas, left, top }, redOnly = false) {
  const { width, height } = canvas;
  const { data } = canvas.getContext('2d').getImageData(0, 0, width, height);
  let x = Infinity, y = Infinity, bottom = -Infinity;
  for (let i = 0; i < width * height; i++) {
    if (!data[i * 4 + 3] || (redOnly && !data[i * 4])) continue;
    x = Math.min(x, left + i % width);
    y = Math.min(y, top + Math.floor(i / width));
    bottom = Math.max(bottom, top + Math.floor(i / width));
  }
  assert.ok(Number.isFinite(x));
  return { x, y, bottom };
}

test('PSD round trip preserves paragraph box, normalized UTF-16 gaps and effective styles', () => {
  const layer = draw({ text: 'A\r\n🚀B', font: 'Arial', tracking: 30, box: { width: 180, height: 130 },
    runs: [{ start: 2, length: 2, font: 'Times', fontSize: 30, fill: red, tracking: -20, baselineShift: 3 }] });
  const text = reopen(layer);
  assert.equal(text.text, 'A\n🚀B');
  assert.equal(text.shapeType, 'box');
  assert.deepEqual(text.boxBounds, [0, 0, 180, 130]);
  assert.deepEqual(text.transform.slice(4), [40, 40]);
  assert.deepEqual(text.styleRuns.map(run => run.length), [2, 2, 1]);
  const styles = text.styleRuns.map(run => ({ ...text.style, ...run.style }));
  assert.deepEqual(styles.map(s => s.font.name), ['Arial', 'Times', 'Arial']);
  assert.deepEqual(styles.map(s => s.tracking), [30, -20, 30]);
  assert.deepEqual(styles.map(s => s.fontSize), [24, 30, 24]);
  assert.equal(styles[1].baselineShift, 3);
  assert.deepEqual(styles[1].fillColor, red);
});

test('tracking uses thousandths of an em and a positive shift raises only the styled glyph', () => {
  const render = (tracking, baselineShift) => ink(draw({ tracking,
    runs: [{ start: 1, length: 1, fill: red, baselineShift }] }), true);
  const a = render(0, 0), b = render(500, 6);
  assert.equal(b.x - a.x, 12);
  assert.equal(b.y - a.y, -6);
  assert.equal(b.bottom - a.bottom, -6);
});

test('soft breaks affect the cache only, with overflow reported before publishing', () => {
  const options = { text: 'HHHH', tracking: 1000, lineHeight: 36, box: { width: 36, height: 160 } };
  const wrapped = draw(options);
  assert.equal(reopen(wrapped).text, 'HHHH');
  assert.equal(ink(wrapped).bottom - ink(draw({ text: 'H' })).bottom, 108);
  assert.throws(() => draw({ ...options, box: { width: 36, height: 100 } }), /text box overflow.*height/);
  assert.throws(() => draw({ ...options, box: { width: 1, height: 160 } }), /text box overflow.*width/);
});

test('run fonts report only characters using that family', () => {
  const warnings = new Set();
  draw({ text: 'ABC', font: 'psq-missing-one', runs: [{ start: 1, length: 1, font: 'psq-missing-two' }] }, warnings);
  assert.match([...warnings].join('\n'), /missing-one.*\(AC\)\n.*missing-two.*\(B\)/);
});

test('whole words wrap consistently with explicit breaks and a larger first run fits', () => {
  const ctx = createCanvas(1, 1).getContext('2d');
  ctx.font = '24px sans-serif';
  const width = Math.ceil(ctx.measureText('HH H').width);
  const options = { align: 'right', box: { width, height: 150 }, lineHeight: 40 };
  const soft = draw({ ...options, text: 'HH HH' });
  const hard = draw({ ...options, text: 'HH\nHH' });
  assert.deepEqual(ink(soft), ink(hard));
  assert.deepEqual(soft.canvas.toBuffer('image/png'), hard.canvas.toBuffer('image/png'));
  const large = draw({ text: 'HH', box: { width: 200, height: 120 },
    runs: [{ start: 0, length: 1, fontSize: 60, fill: red }] });
  assert.ok(ink(large, true).y >= 40);
});

test('invalid nested values and run boundaries fail with the layer path', () => {
  for (const options of [
    { tracking: '15' }, { box: { width: 0, height: 20 } }, { box: { width: 20, height: 20, extra: 1 } },
    { runs: [] }, { runs: [{ start: 0, length: 2 }, { start: 1, length: 1 }] },
    { text: '🚀', runs: [{ start: 0, length: 1 }] }, { text: 'e\u0301', runs: [{ start: 1, length: 1 }] },
    ...[{ start: -1 }, { length: 3 }, { length: 0 }, { fontSize: 0 }, { fill: { ...red, a: 1 } },
      { baselineShift: NaN }, { tracking: null }, { font: '' }, { typo: 12 }]
      .map(run => ({ runs: [{ start: 0, length: 1, ...run }] })),
  ]) assert.throws(() => draw(options), /sample\.(runs|tracking|box)/);
});
