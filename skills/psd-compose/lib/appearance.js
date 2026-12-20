import { createCanvas } from '@napi-rs/canvas';
import { validateEffects } from './gate.js';

const px = value => ({ units: 'Pixels', value });
const black = { r: 0, g: 0, b: 0 }, white = { r: 255, g: 255, b: 255 };
const linear = { name: 'Linear', curve: [{ x: 0, y: 0 }, { x: 255, y: 255 }] };
const general = { blendMode: 'normal', opacity: 1 };
const shading = { color: black, blendMode: 'multiply', opacity: 0.75, angle: 120, size: px(5),
  distance: px(5), antialiased: false, contour: linear };
// Photopea needs an explicit spread even when zero.
const shadow = { ...shading, useGlobalLight: false, choke: px(0), noise: 0 };
const glow = { blendMode: 'screen', opacity: 0.75, technique: 'softer', size: px(5), choke: px(0),
  contour: linear, antialiased: false, noise: 0, range: 0.5, jitter: 0 };
const defaults = {
  dropShadow: { ...shadow, layerConceals: true }, innerShadow: shadow,
  outerGlow: glow, innerGlow: { ...glow, source: 'edge' },
  satin: { ...shading, angle: 19, invert: true, opacity: 0.5 },
  bevel: { style: 'inner bevel', technique: 'smooth', direction: 'up', strength: 1, size: px(5),
    soften: px(0), angle: 120, altitude: 30, useGlobalLight: false, contour: linear, antialiasGloss: false,
    highlightBlendMode: 'screen', highlightColor: white, highlightOpacity: 0.75,
    shadowBlendMode: 'multiply', shadowColor: black, shadowOpacity: 0.75, useShape: false, useTexture: false },
  solidFill: { ...general, color: black },
  stroke: { ...general, position: 'outside', size: px(3) },
  gradientOverlay: { ...general, type: 'linear', angle: 90, scale: 1, align: true, dither: false,
    reverse: false, offset: { x: 0, y: 0 } },
  patternOverlay: { ...general, scale: 1, angle: 0, align: true, phase: { x: 0, y: 0 } },
};
const extra = {
  stroke: ['color', 'gradient', 'pattern', 'fillType', 'overprint'],
  innerGlow: ['color', 'gradient', 'interpolationMethod'],
  outerGlow: ['color', 'gradient', 'interpolationMethod', 'source'],
  bevel: ['shapeContour', 'range', 'antialiased'],
  gradientOverlay: ['gradient', 'interpolationMethod'], patternOverlay: ['pattern'],
};
const choices = {
  style: ['inner bevel', 'outer bevel', 'emboss', 'pillow emboss', 'stroke emboss'],
  direction: ['up', 'down'], source: ['edge', 'center'],
  type: ['linear', 'radial', 'angle', 'reflected', 'diamond'],
  position: ['inside', 'outside', 'center'], fillType: ['color', 'gradient', 'pattern'],
  interpolationMethod: ['classic', 'linear', 'perceptual', 'smooth'],
};

function validateColor(color, path) {
  const channels = [['r', 'g', 'b'], ['fr', 'fg', 'fb'], ['h', 's', 'b'], ['c', 'm', 'y', 'k'],
    ['l', 'a', 'b'], ['k']].find(([key]) => color?.[key] !== undefined);
  if (!channels || channels.some(key => !Number.isFinite(color[key]))) throw Error(`${path}: invalid color`);
  if (channels[0] === 'r' && channels.some(key => color[key] < 0 || color[key] > 255))
    throw Error(`${path}: expected RGB channels in 0..255`);
}

function fraction(value, path) {
  if (!Number.isFinite(value) || value < 0 || value > 1) throw Error(`${path}: expected 0..1`);
}

function gradient(g, path) {
  if (!g || typeof g !== 'object' || Array.isArray(g)) throw Error(`${path}: expected gradient`);
  if (g.name === undefined) g.name = 'Custom';
  if (typeof g.name !== 'string') throw Error(`${path}.name: expected string`);
  if (g.type === undefined) g.type = 'solid';
  for (const key of ['smoothness', 'roughness']) if (g[key] !== undefined) fraction(g[key], `${path}.${key}`);
  if (g.type === 'noise') {
    for (const key of ['min', 'max']) {
      if (!Array.isArray(g[key]) || g[key].length !== 4) throw Error(`${path}.${key}: expected four values`);
      g[key].forEach(v => fraction(v, `${path}.${key}`));
    }
    return;
  }
  if (g.type !== 'solid') throw Error(`${path}.type: expected solid or noise`);
  if (g.opacityStops === undefined) g.opacityStops = [0, 1].map(location => ({ location, opacity: 1 }));
  for (const key of ['colorStops', 'opacityStops']) {
    const stops = g[key];
    if (!Array.isArray(stops) || stops.length < 2) throw Error(`${path}.${key}: expected at least two stops`);
    stops.forEach((stop, i) => {
      const p = `${path}.${key}.${i}`;
      fraction(stop?.location, `${p}.location`);
      if (i && stop.location < stops[i - 1].location) throw Error(`${p}.location: stops out of order`);
      if (stop.midpoint === undefined) stop.midpoint = 0.5;
      fraction(stop.midpoint, `${p}.midpoint`);
      if (key === 'opacityStops') fraction(stop.opacity, `${p}.opacity`);
      else {
        validateColor(stop.color, `${p}.color`);
        if (stop.type === 'user') delete stop.type; // omitted on read
      }
    });
  }
}

function normalizeEntry(key, input, path) {
  const base = { enabled: true, present: true, ...defaults[key] };
  for (const field of Object.keys(input)) {
    if (!Object.hasOwn(base, field) && field !== 'showInDialog' && !extra[key]?.includes(field))
      throw Error(`${path}.${field}: unknown effect field`);
  }
  const e = structuredClone({ ...base, ...input });
  if (key === 'stroke') {
    if (e.fillType === undefined) e.fillType = e.gradient ? 'gradient' : e.pattern ? 'pattern' : 'color';
    if (e.fillType === 'color' && e.color === undefined) e.color = { ...black };
  }
  if (key.endsWith('Glow') && !e.gradient && e.color === undefined) e.color = { ...white };
  if (key === 'bevel' && e.useShape) e.shapeContour ??= structuredClone(linear);
  if (key === 'gradientOverlay' || e.fillType === 'gradient' || e.gradient !== undefined)
    gradient(e.gradient, `${path}.gradient`);
  if (key === 'patternOverlay' || e.fillType === 'pattern' || e.pattern !== undefined) {
    for (const field of ['name', 'id']) {
      if (typeof e.pattern?.[field] !== 'string' || !e.pattern[field].trim())
        throw Error(`${path}.pattern.${field}: expected nonempty string`);
    }
  }
  for (const [field, value] of Object.entries(e)) {
    const p = `${path}.${field}`;
    const options = field !== 'technique' ? choices[field]
      : key === 'bevel' ? ['smooth', 'chisel hard', 'chisel soft'] : ['softer', 'precise'];
    if (options && !options.includes(value)) throw Error(`${p}: expected ${options.join(', ')}`);
    if (['color', 'highlightColor', 'shadowColor'].includes(field)) validateColor(value, p);
    if (['scale', 'strength'].includes(field) && value <= 0) throw Error(`${p}: expected positive number`);
    if (field === 'altitude' && (value < 0 || value > 90)) throw Error(`${p}: expected 0..90`);
    if (['opacity', 'noise', 'range', 'jitter', 'highlightOpacity', 'shadowOpacity'].includes(field)) fraction(value, p);
    if (['size', 'distance', 'choke', 'soften'].includes(field) &&
        (value?.units !== 'Pixels' || !Number.isFinite(value.value) || value.value < 0))
      throw Error(`${p}: expected nonnegative Pixels value`);
    if (['contour', 'shapeContour'].includes(field) && (!Array.isArray(value?.curve) || value.curve.length < 2 ||
        value.curve.some(pt => !Number.isFinite(pt?.x) || !Number.isFinite(pt?.y)))) throw Error(`${p}: invalid contour`);
    if (['phase', 'offset'].includes(field) && (!Number.isFinite(value?.x) || !Number.isFinite(value?.y)))
      throw Error(`${p}: expected numeric x and y`);
    if ((typeof base[field] === 'boolean' || ['overprint', 'showInDialog', 'antialiased'].includes(field)) &&
        typeof value !== 'boolean') throw Error(`${p}: expected boolean`);
    if (typeof base[field] === 'number' && !Number.isFinite(value)) throw Error(`${p}: expected number`);
  }
  return e;
}

export function normalizeEffects(fx, name) {
  validateEffects(fx, name);
  if (fx === undefined) return;
  const result = {};
  for (const [key, value] of Object.entries(fx)) {
    const path = `${name}.effects.${key}`;
    if (key === 'disabled' || key === 'scale') result[key] = value;
    else if (Array.isArray(value)) result[key] = value.map((e, i) => normalizeEntry(key, e, `${path}.${i}`));
    else result[key] = normalizeEntry(key, value, path);
  }
  return result;
}

// Three box passes approximate Gaussian feathering. Extend edge pixels so a solid mask stays solid.
function blurLines(data, count, length, step, stride, feather) {
  if (length === 1) return;
  // Interpolate adjacent box widths so three passes have the requested variance, even below 1px.
  const sigma = Math.min(length, feather);
  const radius = Math.floor(Math.sqrt(sigma * sigma + 0.25) - 0.5);
  const mix = (sigma * sigma - radius * (radius + 1)) / (2 * radius + 2);
  const line = new Float64Array(length);
  for (let row = 0; row < count; row++) {
    const start = row * stride;
    for (let i = 0; i < length; i++) line[i] = data[start + i * step];
    let sum = line[0] * (radius + 1);
    for (let i = 1; i <= radius; i++) sum += line[Math.min(i, length - 1)];
    for (let i = 0; i < length; i++) {
      const next = line[Math.min(length - 1, i + radius + 1)];
      const wider = sum + next + line[Math.max(0, i - radius - 1)];
      data[start + i * step] = (1 - mix) * sum / (2 * radius + 1) + mix * wider / (2 * radius + 3);
      sum += next - line[Math.max(0, i - radius)];
    }
  }
}

export function applyAppearance(layer, spec, warnings) {
  const { mask, name } = layer;
  if (spec.fillOpacity !== undefined) {
    fraction(spec.fillOpacity, `${name}.fillOpacity`);
    layer.fillOpacity = spec.fillOpacity;
  }
  if (!mask) return;
  const { density = 1, feather = 0 } = spec.mask;
  fraction(density, `${name}.mask.density`);
  if (!Number.isFinite(feather) || feather < 0) throw Error(`${name}.mask.feather: expected nonnegative pixels`);
  if (spec.mask.density !== undefined) mask.userMaskDensity = density;
  if (spec.mask.feather !== undefined) mask.userMaskFeather = feather;
  if (mask.disabled || (!feather && density === 1)) return mask.canvas;
  const { width, height } = mask.canvas;
  const image = mask.canvas.getContext('2d').getImageData(0, 0, width, height);
  const { data } = image;
  if (feather && density) {
    warnings.add(`${name}: mask.feather approximated in local preview and embedded composite`);
    for (let i = 0; i < 3; i++) {
      blurLines(data, height, width, 4, width * 4, feather);
      blurLines(data, width, height, width * 4, 4, feather);
    }
  }
  for (let i = 0; i < data.length; i += 4) data[i + 2] = data[i + 1] = data[i] = 255 - (255 - data[i]) * density;
  const preview = createCanvas(width, height);
  preview.getContext('2d').putImageData(image, 0, 0);
  return preview;
}
