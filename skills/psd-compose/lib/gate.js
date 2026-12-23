import { verifyVectors } from './vectors-check.js';
import { typeSpans } from './type-spans.js';
import { describeAdjustment } from './adjustment.js';
import { describeFilters } from './filters.js';
import { organization, documentLayout } from './organization.js';

const arrays = ['stroke', 'dropShadow', 'innerShadow', 'solidFill', 'gradientOverlay'];
const singles = ['outerGlow', 'innerGlow', 'satin', 'bevel', 'patternOverlay'];

function check(value, path) {
  if (typeof value === 'number' && !Number.isFinite(value)) throw Error(`${path}: non-finite number`);
  if (value && typeof value === 'object') {
    for (const [key, item] of Object.entries(value)) {
      if (key === 'angle' && !Number.isFinite(item)) throw Error(`${path}.angle: expected numeric degrees`);
      if (key === 'opacity' && !(Number.isFinite(item) && item >= 0 && item <= 1))
        throw Error(`${path}.opacity: expected 0..1`);
      check(item, `${path}.${key}`);
    }
  }
}

export function validateEffects(fx, name) {
  if (fx === undefined) return;
  if (!fx || typeof fx !== 'object' || Array.isArray(fx)) throw Error(`${name}.effects: expected object`);
  for (const [key, item] of Object.entries(fx)) {
    const path = `${name}.effects.${key}`;
    if (arrays.includes(key)) {
      if (!Array.isArray(item) || !item.length) throw Error(`${path}: expected nonempty array`);
    } else if (
      (key === 'disabled' && typeof item === 'boolean') ||
      (key === 'scale' && Number.isFinite(item))
    )
      continue;
    else if (!singles.includes(key)) throw Error(`${path}: unknown effect or invalid value`);
    for (const entry of arrays.includes(key) ? item : [item]) {
      if (!entry || typeof entry !== 'object' || Array.isArray(entry) || !Object.keys(entry).length)
        throw Error(`${path}: invalid effect`);
    }
  }
  check(fx, `${name}.effects`);
}

// PSD adds defaults. Compare only declared properties, with quantization tolerance.
function compare(expected, actual, path) {
  if (expected === actual) return;
  if (typeof expected === 'number' && Number.isFinite(actual)) {
    // EngineData rounds normalized type colors to five decimals before scaling by 255.
    const tolerance = path.endsWith('.opacity') && !path.includes('.effects.') ? 1 / 255 + 1e-6 : /\.fillColor\.[rgb]$/.test(path) ? 0.003 : 0.0001;
    if (Math.abs(actual - expected) <= tolerance) return;
  }
  if (
    expected &&
    typeof expected === 'object' &&
    actual &&
    typeof actual === 'object' &&
    Array.isArray(expected) === Array.isArray(actual)
  ) {
    if (Array.isArray(expected)) compare(expected.length, actual.length, `${path}.length`);
    for (const [key, item] of Object.entries(expected)) compare(item, actual[key], `${path}.${key}`);
    return;
  }
  throw Error(`gate FAILED: ${path}: got ${actual}, expected ${expected}`);
}

// Effect percentages are whole percent units, except root scale, offsets and gradient stop opacity.
function verifyEffects(expected, actual, path) {
  check(actual, path);
  const rounded = structuredClone(expected);
  const quantize = (obj, key, steps) => {
    if (typeof obj[key] === 'number') obj[key] = Math.round(obj[key] * steps) / steps;
  };
  for (const key of [...arrays, ...singles]) {
    if (!!rounded[key] !== !!actual?.[key]) throw Error(`gate FAILED: ${path}.${key}: effect presence differs`);
    if (!rounded[key]) continue;
    for (const effect of arrays.includes(key) ? rounded[key] : [rounded[key]]) {
      for (const field of ['opacity', 'highlightOpacity', 'shadowOpacity', 'strength', 'noise', 'range', 'jitter', 'scale'])
        quantize(effect, field, 100);
      const g = effect.gradient;
      if (!g) continue;
      for (const field of ['smoothness', 'roughness']) quantize(g, field, 4096);
      for (const stop of [...(g.colorStops ?? []), ...(g.opacityStops ?? [])]) {
        quantize(stop, 'location', 4096);
        quantize(stop, 'midpoint', 100);
      }
      for (const values of [g.min, g.max]) values?.forEach((_, i) => quantize(values, i, 100));
    }
  }
  compare({ disabled: false, scale: 1, ...rounded }, { disabled: false, ...actual }, path);
}

function verifyByte(expected, actual, path) {
  if (expected !== undefined) compare(Math.round(expected * 255) / 255, actual, path);
}

export function verifyEmbedded(expected, actual = []) {
  compare(expected.length, actual.length, 'linkedFiles.length');
  const files = new Map(actual.map(file => [file.id, file]));
  compare(expected.length, files.size, 'linkedFiles.uniqueIds');
  for (const file of expected) {
    const back = files.get(file.id);
    if (!back?.data?.length || !Buffer.from(file.data.buffer, file.data.byteOffset, file.data.byteLength).equals(back.data))
      throw Error(`gate FAILED: embedded bytes differ for ${file.name}`);
  }
}

export function verifyFilterMasks(expected, actual = []) {
  compare(expected.length, actual.length, 'filterEffectsMasks.length');
  const seen = new Set();
  function channel(a, b, path) {
    compare(!!a, !!b, path);
    if (!a) return;
    const { data, ...meta } = a;
    compare(meta, b, path);
    if (!b.data || !Buffer.from(data.buffer, data.byteOffset, data.byteLength).equals(b.data))
      throw Error(`gate FAILED: ${path} filter cache bytes differ`);
  }
  expected.forEach(({ channels, extra, ...meta }, i) => {
    const path = `filterEffectsMasks[${i}]`;
    if (seen.has(meta.id)) throw Error(`gate FAILED: ${path} duplicate instance`);
    seen.add(meta.id);
    const back = actual[i];
    compare(meta, back, path);
    compare(channels.length, back.channels.length, `${path}.channels.length`);
    for (let j = 0; j < channels.length; j++) channel(channels[j], back.channels[j], `${path}.channels[${j}]`);
    channel(extra, back.extra, `${path}.extra`);
  });
}

function verifyPlacement(layer, got, path) {
  const { left = 0, top = 0, canvas, placedLayer } = layer;
  compare({ left, top, right: left + canvas.width, bottom: top + canvas.height }, got, `${path}.bounds`);
  if (placedLayer) compare(placedLayer, got.placedLayer, `${path}.placedLayer`);
  if (!got.canvas || canvas.width !== got.canvas.width || canvas.height !== got.canvas.height)
    throw Error(`gate FAILED: ${path} local bitmap dimensions differ`);
  const rows = Math.max(1, Math.floor(262144 / canvas.width));
  const strip = (c, y) => {
    const data = c.getContext('2d').getImageData(0, y, c.width, Math.min(rows, c.height - y)).data;
    return Buffer.from(data.buffer, data.byteOffset, data.byteLength);
  };
  for (let y = 0; y < canvas.height; y += rows) {
    if (!strip(canvas, y).equals(strip(got.canvas, y)))
      throw Error(`gate FAILED: ${path} local bitmap pixels differ near row ${y}`);
  }
}

export function verifyLayout(expected, actual) {
  compare(documentLayout(expected), documentLayout(actual), 'document');
}

export function verifyLayers(expected, actual = [], parent = 'layers', report = [], size) {
  compare(expected.length, actual.length, `${parent}.length`);
  expected.forEach((layer, i) => {
    const got = actual[i];
    const path = `${parent}[${i}] ${layer.name}`;
    compare(organization(layer), organization(got), path);
    const { name, blendMode, opacity, hidden, effects, text, mask, children } = layer;
    compare({ name, blendMode, opacity, hidden }, { ...got, hidden: !!got.hidden }, path);
    verifyByte(layer.fillOpacity, got.fillOpacity, `${path}.fillOpacity`);
    compare(!!layer.clipping, !!got.clipping, `${path}.clipping`);
    compare(!!layer.placedLayer, !!got.placedLayer, `${path}.smartObject`);
    compare(!!layer.adjustment, !!got.adjustment, `${path}.adjustment`);
    if (layer.adjustment) compare(describeAdjustment(layer), describeAdjustment(got), `${path}.adjustment`);
    if (layer.placedLayer?.filter) compare(describeFilters(layer), describeFilters(got), `${path}.filters`);
    verifyVectors(layer, got, path, size);
    const local = layer.canvas && (layer.placedLayer || layer.left !== undefined || layer.top !== undefined);
    if (local) verifyPlacement(layer, got, path);
    if (effects) verifyEffects(effects, got.effects, `${path}.effects`);
    if (text) {
      const { style, styleRuns, ...layout } = text;
      compare(layout, got.text, `${path}.text`);
      const expectedRuns = typeSpans(text), actualRuns = typeSpans(got.text);
      let i = 0, j = 0;
      while (i < expectedRuns.length && j < actualRuns.length) {
        const a = expectedRuns[i], b = actualRuns[j];
        compare(a.style, b.style, `${path}.text.styleRuns.${i}.style`);
        if (a.end <= b.end) i++;
        if (b.end <= a.end) j++;
      }
      const cache = got.canvas;
      if (
        !cache?.width ||
        !cache?.height ||
        !cache
          .getContext('2d')
          .getImageData(0, 0, cache.width, cache.height)
          .data.some((v, i) => i % 4 === 3 && v > 0)
      )
        throw Error(`${path}: empty text bitmap, check position and font`);
    }
    if (mask) {
      compare(!!mask.disabled, !!got.mask?.disabled, `${path}.mask.disabled`);
      verifyByte(mask.userMaskDensity, got.mask?.userMaskDensity, `${path}.mask.density`);
      if (mask.userMaskFeather !== undefined)
        compare(mask.userMaskFeather, got.mask?.userMaskFeather, `${path}.mask.feather`);
      const pixels = (c) => c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
      if (
        got.mask?.canvas?.width !== mask.canvas.width ||
        got.mask.canvas.height !== mask.canvas.height ||
        !Buffer.from(pixels(mask.canvas)).equals(Buffer.from(pixels(got.mask.canvas)))
      )
        throw Error(`${path}: mask pixels differ`);
    }
    report.push({
      name,
      ...organization(got),
      blend: got.blendMode,
      opacity: got.opacity,
      fillOpacity: got.fillOpacity,
      maskDensity: got.mask?.userMaskDensity,
      maskFeather: got.mask?.userMaskFeather,
      effects: effects ? 'OK' : '-',
      text: text ? 'OK' : '-',
      clipping: !!got.clipping,
      smartObject: !!got.placedLayer,
      adjustment: got.adjustment?.type,
      filters: describeFilters(got)?.list.length,
      vectorFill: got.vectorStroke?.fillEnabled === false ? 'off' : got.vectorFill?.style ?? got.vectorFill?.type,
      vectorMask: got.vectorMask?.paths.length,
      vectorStroke: got.vectorStroke?.strokeEnabled,
      bounds: local ? [got.left, got.top, got.right, got.bottom] : undefined,
      ok: true,
    });
    if (children) verifyLayers(children, got.children, path, report, size);
  });
  return report;
}
