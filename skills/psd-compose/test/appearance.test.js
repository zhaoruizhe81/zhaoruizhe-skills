import test, { after } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createCanvas, loadImage } from '@napi-rs/canvas';
import { readPsd } from 'ag-psd';
import { compose } from '../lib/assemble.js';
import { normalizeEffects, applyAppearance } from '../lib/appearance.js';
import { verifyLayers } from '../lib/gate.js';

const dir = mkdtempSync(join(tmpdir(), 'psq-appearance-'));
after(() => rmSync(dir, { recursive: true, force: true }));
const width = 24, height = 8;
const mask = createCanvas(width, height).getContext('2d');
mask.fillRect(0, 0, width / 2, height);
mask.fillStyle = 'white';
mask.fillRect(width / 2, 0, width / 2, height);
writeFileSync(join(dir, 'mask.png'), mask.canvas.toBuffer('image/png'));
mask.fillRect(0, 0, width, height);
writeFileSync(join(dir, 'source.png'), mask.canvas.toBuffer('image/png'));
const pixel = (c, x, channel = 0) => c.getContext('2d').getImageData(x, 4, 1, 1).data[channel];
async function render(spec) {
  const src = join(dir, 'manifest.json'), out = join(dir, 'out.psd');
  const layers = [{ name: 'styled', src: 'source.png', ...spec }];
  writeFileSync(src, JSON.stringify({ width, height, layers }));
  const { warnings } = await compose(src, out);
  const psd = readPsd(readFileSync(out));
  const png = createCanvas(width, height).getContext('2d');
  png.drawImage(await loadImage(join(dir, 'out.preview.png')), 0, 0);
  const pixels = png.getImageData(0, 0, width, height).data;
  const merged = psd.canvas.getContext('2d').getImageData(0, 0, width, height).data;
  // PSD matte removal can round straight RGB at translucent edges. Compare visible contributions.
  for (let i = 0; i < pixels.length; i += 4) {
    assert.equal(pixels[i + 3], merged[i + 3]);
    for (let j = i; j < i + 3; j++) assert.ok(Math.abs(pixels[j] - merged[j]) * pixels[i + 3] <= 255);
  }
  return { layer: psd.children[0], preview: png.canvas, warnings };
}

const px = value => ({ units: 'Pixels', value });
const color = { r: 34, g: 125, b: 240 };
const gradient = { colorStops: [{ location: 0, color, type: 'user' },
  { location: 0.33337, midpoint: 0.456, color: { r: 30, g: 44, b: 60 } }, { location: 1, color }] };

test('ten native effects preserve multiple ordered descriptors, defaults and PSD precision', async () => {
  const effects = {
    disabled: false, scale: 1.125,
    dropShadow: [{ angle: 90, distance: px(7) }, { angle: -22, opacity: 0.375, enabled: false }],
    innerShadow: [{ noise: 0.123, color }, { distance: px(0) }],
    outerGlow: { technique: 'precise', range: 0.625, color }, innerGlow: { source: 'center', gradient },
    bevel: { useShape: true, strength: 1.45, highlightOpacity: 0.555, technique: 'chisel soft' },
    satin: { angle: 75, invert: false }, solidFill: [{ color }, { opacity: 0 }],
    stroke: [{ color, size: px(6) }, { position: 'inside', gradient: { ...gradient, style: 'radial' } }],
    gradientOverlay: [{ gradient, angle: 25 }, { gradient, reverse: true, type: 'diamond' }],
    patternOverlay: { pattern: { name: 'Grid', id: 'grid-1' }, phase: { x: 3, y: -2 } },
  };
  const original = structuredClone(effects);
  const normalized = normalizeEffects(effects, 'styled');
  assert.deepEqual(effects, original);
  const { layer } = await render({ effects });
  const fx = layer.effects;
  assert.deepEqual(fx.dropShadow.map(e => [e.angle, e.enabled, e.opacity]), [[90, true, 0.75], [-22, false, 0.38]]);
  assert.equal(fx.innerShadow[0].noise, 0.12);
  assert.equal(fx.innerShadow[1].choke.value, 0);
  assert.equal(fx.outerGlow.range, 0.63);
  assert.equal(fx.innerGlow.gradient.colorStops[1].midpoint, 0.46);
  assert.equal(fx.bevel.shapeContour.curve[1].x, 255);
  assert.equal(fx.bevel.highlightOpacity, 0.56);
  assert.equal(fx.satin.invert, false);
  assert.equal(fx.solidFill[1].opacity, 0);
  assert.equal(fx.stroke[1].gradient.style, 'radial');
  assert.equal(fx.gradientOverlay[1].type, 'diamond');
  assert.deepEqual(fx.patternOverlay.pattern, effects.patternOverlay.pattern);
  fx.dropShadow.reverse();
  assert.throws(() => verifyLayers([{ ...layer, effects: normalized }], [layer]), /effects.dropShadow.0/);
});

test('fill, density and feather preserve raw masks and change preview pixels independently', async () => {
  const { layer, preview, warnings } = await render({ opacity: 0.8, fillOpacity: 0.5,
    mask: { src: 'mask.png', density: 0.5, feather: 1.25 } });
  assert.equal(layer.opacity, 0.8);
  assert.equal(layer.fillOpacity, 128 / 255);
  assert.equal(layer.mask.userMaskDensity, 128 / 255);
  assert.equal(layer.mask.userMaskFeather, 1.25);
  assert.equal(pixel(layer.mask.canvas, 11), 0);
  assert.equal(pixel(layer.mask.canvas, 12), 255);
  assert.equal(pixel(layer.canvas, 1, 3), 255);
  const alpha = [0, 11, 12, 23].map(x => pixel(preview, x, 3));
  assert.ok(Math.abs(alpha[0] - 51) <= 1 && Math.abs(alpha[3] - 102) <= 1);
  assert.ok(alpha[0] < alpha[1] && alpha[1] < alpha[2] && alpha[2] < alpha[3]);
  assert.ok(warnings.some(w => w.includes('mask.feather')));
  for (const [change, field] of [[{ fillOpacity: 127 / 255 }, /fillOpacity/],
    [{ mask: { ...layer.mask, userMaskDensity: undefined } }, /mask.density/],
    [{ mask: { ...layer.mask, userMaskFeather: 0 } }, /mask.feather/]])
    assert.throws(() => verifyLayers([layer], [{ ...layer, ...change }]), field);
});

test('zero values and disabled masks survive PSD round trips', async () => {
  for (const options of [{ density: 0, feather: 0 }, { disabled: true, density: 1, feather: 8 }]) {
    const { layer, preview } = await render({ mask: { src: 'mask.png', ...options } });
    assert.equal(layer.mask.userMaskDensity, options.density);
    assert.equal(layer.mask.userMaskFeather, options.feather);
    assert.equal(pixel(preview, 0, 3), 255);
  }
  const { layer, preview } = await render({ fillOpacity: 0, effects: { disabled: true, satin: { enabled: true } } });
  assert.equal(layer.effects.disabled, true);
  assert.equal(layer.fillOpacity, 0);
  assert.equal(pixel(preview, 0, 3), 0);
});

test('fractional feather softens a hard edge less than one pixel without darkening outer borders', async () => {
  const edge = async feather => {
    const { preview } = await render({ mask: { src: 'mask.png', feather } });
    assert.equal(pixel(preview, 23, 3), 255);
    return pixel(preview, 11, 3);
  };
  const half = await edge(0.5);
  assert.ok(half > 0 && half < await edge(1));
});

test('invalid appearance values identify the source field', () => {
  for (const [fx, field] of [[{ innerGlow: { noise: -1 } }, /noise/], [{ satin: { size: 5 } }, /size/],
    [{ bevel: { highlightOpacity: 2 } }, /highlightOpacity/], [{ innerShadow: [] }, /innerShadow/],
    [{ bevel: { technique: 'precise' } }, /technique/], [{ solidFill: [{ color: { r: 42 } }] }, /color/],
    [{ gradientOverlay: [{ gradient: { colorStops: [] } }] }, /colorStops/],
    [{ patternOverlay: { pattern: { name: 'Grid' } } }, /pattern.id/]])
    assert.throws(() => normalizeEffects(fx, 'styled'), field);
  for (const [spec, field] of [[{ fillOpacity: null }, /fillOpacity/], [{ fillOpacity: 1.1 }, /fillOpacity/],
    [{ mask: { density: -0.1 } }, /density/], [{ mask: { feather: NaN } }, /feather/],
    [{ mask: { feather: -1 } }, /feather/]])
    assert.throws(() => applyAppearance({ name: 'styled', mask: {} }, spec, new Set()), field);
});
