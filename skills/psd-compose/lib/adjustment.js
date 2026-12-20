import { createCanvas } from '@napi-rs/canvas';

const rgb = ['red', 'green', 'blue'];
const hues = ['reds', 'yellows', 'greens', 'cyans', 'blues', 'magentas'];
const weights = [40, 60, 40, 60, 20, 80];
const levelKeys = ['input', 'gamma', 'output'];
const identity = [{ input: 0, output: 0 }, { input: 255, output: 255 }];
const clamp = x => Math.min(1, Math.max(0, x));

function fields(obj, keys) {
  if (!obj || typeof obj !== 'object' || Array.isArray(obj)) throw Error('expected object');
  for (const key of Object.keys(obj)) if (!keys.includes(key)) throw Error(`unknown field ${key}`);
}

function integer(n, field, min = 0, max = 255) {
  if (!Number.isInteger(n) || n < min || n > max) throw Error(`${field} must be an integer in ${min}..${max}`);
  return n;
}

function pair(value, field) {
  if (!Array.isArray(value) || value.length !== 2) throw Error(`${field} must be a pair`);
  return Array.from(value, n => integer(n, field));
}

function levels({ input = [0, 255], output = [0, 255], gamma = 1 }) {
  const [shadowInput, highlightInput] = pair(input, 'input');
  const [shadowOutput, highlightOutput] = pair(output, 'output');
  if (shadowInput >= highlightInput) throw Error('input must increase');
  if (!Number.isFinite(gamma) || gamma < 0.1 || gamma > 9.99 || Math.round(gamma * 100) / 100 !== gamma)
    throw Error('gamma must be 0.10..9.99 with at most two decimals');
  return { shadowInput, highlightInput, shadowOutput, highlightOutput, midtoneInput: gamma };
}

function curve(points) {
  if (!Array.isArray(points) || points.length < 2 || points.length > 16) throw Error('expected 2..16 curve points');
  return Array.from(points, (p, i) => {
    const [input, output] = pair(p, 'curve point');
    if (i && input <= points[i - 1][0]) throw Error('curve inputs must increase');
    return { input, output };
  });
}

function gradient({ stops, reverse = false, dither = false }) {
  if (typeof reverse !== 'boolean' || typeof dither !== 'boolean') throw Error('reverse and dither must be boolean');
  if (!Array.isArray(stops) || stops.length > 65535 || stops[0]?.at !== 0 || stops.at(-1)?.at !== 1)
    throw Error('expected 2..65535 stops from 0 to 1');
  let previous = -1;
  const colorStops = Array.from(stops, stop => {
    fields(stop, ['at', 'color']);
    const { at, color } = stop;
    if (!Number.isFinite(at) || at < 0 || at > 1 || Math.round(at * 4096) <= previous)
      throw Error('stop positions must increase at PSD precision');
    previous = Math.round(at * 4096);
    if (typeof color !== 'string' || !/^#[0-9a-f]{6}$/i.test(color)) throw Error('stop color must be #RRGGBB');
    const n = parseInt(color.slice(1), 16);
    return { location: previous / 4096, midpoint: 0.5, color: { r: n >> 16, g: n >> 8 & 255, b: n & 255 } };
  });
  const opacityStops = [0, 1].map(location => ({ location, midpoint: 0.5, opacity: 1 }));
  return { type: 'gradient map', gradientType: 'solid', method: 'classic', smoothness: 1, reverse, dither, colorStops, opacityStops };
}

function native(spec) {
  const check = (...keys) => fields(spec, ['type', ...keys]);
  const value = (key, min, max, fallback = 0) => integer(spec[key] === undefined ? fallback : spec[key], key, min, max);
  switch (spec?.type) {
    case 'brightnessContrast':
      check('brightness', 'contrast');
      return { type: 'brightness/contrast', brightness: value('brightness', -150, 150), contrast: value('contrast', -50, 100),
        meanValue: 127, useLegacy: false, labColorOnly: false, auto: false };
    case 'hueSaturation': {
      check('hue', 'saturation', 'lightness');
      const master = { hue: value('hue', -180, 180), saturation: value('saturation', -100, 100), lightness: value('lightness', -100, 100) };
      const adjustment = { type: 'hue/saturation', master, colorize: false };
      // Preserve editable sector ranges even when only master sliders are active.
      hues.forEach((key, i) => {
        const [a, b, c, d] = [-45, -15, 15, 45].map(x => (360 + i * 60 + x) % 360);
        adjustment[key] = { a, b, c, d, hue: 0, saturation: 0, lightness: 0 };
      });
      return adjustment;
    }
    case 'levels': {
      check(...levelKeys, ...rgb);
      const channels = [levels(spec)];
      for (const key of rgb) {
        const channel = spec[key] === undefined ? {} : spec[key];
        fields(channel, levelKeys);
        channels.push(levels(channel));
      }
      return { type: 'levels', channels };
    }
    case 'curves': {
      check('points', ...rgb);
      if (['points', ...rgb].every(key => spec[key] === undefined)) throw Error('missing curve points');
      const channels = ['points', ...rgb].map(key => spec[key] === undefined ? [] : curve(spec[key]));
      return { type: 'curves', channels };
    }
    case 'blackWhite':
      check(...hues);
      return { type: 'black & white', useTint: false,
        ...Object.fromEntries(hues.map((key, i) => [key, value(key, -200, 300, weights[i])])) };
    case 'gradientMap':
      check('stops', 'reverse', 'dither');
      return gradient(spec);
    default: throw Error(`unknown adjustment type ${spec?.type}`);
  }
}

// Compare effective settings, independent of preset metadata and editor auto flags.
export function describeAdjustment(layer) {
  const a = layer.adjustment;
  if (!a) return undefined;
  const { type } = a;
  switch (type) {
    case 'brightness/contrast': {
      const { brightness, contrast, meanValue, useLegacy, labColorOnly } = a;
      return { type, brightness, contrast, meanValue, useLegacy, labColorOnly };
    }
    case 'hue/saturation': {
      const result = { type, master: a.master, colorize: a.colorize };
      if (a.colorize) result.colorization = a.colorization;
      for (const key of hues) {
        const c = a[key];
        if (c && (c.hue || c.saturation || c.lightness)) result[key] = c;
      }
      return result;
    }
    case 'levels':
    case 'curves': {
      if (a.values) return { type, values: a.values };
      // The PSD reader trims trailing neutral levels and absent curves.
      const channels = Array.from({ length: Math.max(4, a.channels.length) }, (_, i) => {
        const c = a.channels[i];
        return type === 'levels' ? c ?? levels({}) : c?.length ? c : identity;
      });
      return { type, channels };
    }
    case 'black & white': {
      const result = { type, useTint: a.useTint };
      for (const key of hues) result[key] = a[key];
      if (a.useTint) result.tintColor = a.tintColor;
      return result;
    }
    case 'gradient map': {
      const { gradientType, reverse, dither, smoothness, colorStops, opacityStops, method } = a;
      return { type, gradientType, reverse, dither, smoothness, colorStops, opacityStops, ...(method && { method }) };
    }
    default: return a;
  }
}

function transfer(a, channel, x) {
  if (a.type === 'brightness/contrast') {
    const slope = 1 + a.contrast / (a.contrast > 0 ? 75 : 100);
    return 255 * clamp(((x - 127.5) * slope + 127.5 + a.brightness) / 255);
  }
  const c = a.channels[channel];
  if (a.type === 'levels') {
    const t = clamp((x - c.shadowInput) / (c.highlightInput - c.shadowInput));
    return c.shadowOutput + (c.highlightOutput - c.shadowOutput) * t ** (1 / c.midtoneInput);
  }
  if (!c.length) return x;
  const i = c.findIndex(p => p.input >= x);
  if (i < 0) return c.at(-1).output;
  if (!i) return c[0].output;
  const p = c[i - 1], q = c[i];
  return p.output + (q.output - p.output) * (x - p.input) / (q.input - p.input);
}

function hueComponent(h, light, amplitude) {
  const k = h % 12;
  return light - amplitude * Math.max(-1, Math.min(k - 3, 9 - k, 1));
}

function huePreview(a) {
  const mix = hues.map(key => a[key] / 100);
  const { hue, saturation, lightness } = a.master ?? {};
  return (data, i, r, g, b) => {
    const high = Math.max(r, g, b), low = Math.min(r, g, b), delta = high - low;
    if (!delta && !lightness) return;
    const h = !delta ? 0 : high === r ? ((g - b) / delta + 6) % 6
      : high === g ? (b - r) / delta + 2 : (r - g) / delta + 4;
    if (a.type === 'black & white') {
      const sector = Math.floor(h), f = h - sector;
      data[i] = data[i + 1] = data[i + 2] = low + delta * (mix[sector] * (1 - f) + mix[(sector + 1) % 6] * f);
      return;
    }
    const l = (high + low) / 2;
    const light = l + lightness / 100 * (lightness < 0 ? l : 255 - l);
    const s = delta ? delta / (2 * Math.min(l, 255 - l)) : 0;
    const sat = !delta ? 0 : s + saturation / 100 * (saturation < 0 ? s : 1 - s);
    const amplitude = Math.min(light, 255 - light) * sat, angle = h * 2 + hue / 30 + 12;
    data[i] = hueComponent(angle, light, amplitude);
    data[i + 1] = hueComponent(angle + 8, light, amplitude);
    data[i + 2] = hueComponent(angle + 4, light, amplitude);
  };
}

function preview(a) {
  if (a.type === 'hue/saturation' || a.type === 'black & white') return huePreview(a);
  if (a.type === 'gradient map') {
    const stops = a.colorStops;
    let j = 1;
    const ramp = Array.from({ length: 256 }, (_, i) => {
      const x = i / 255;
      while (x > stops[j].location) j++;
      const p = stops[j - 1], q = stops[j], f = (x - p.location) / (q.location - p.location);
      return ['r', 'g', 'b'].map(k => p.color[k] * (1 - f) + q.color[k] * f);
    });
    if (a.reverse) ramp.reverse();
    return (data, i, r, g, b) => data.set(ramp[Math.round(0.299 * r + 0.587 * g + 0.114 * b)], i);
  }
  const tables = rgb.map((_, c) => Uint8ClampedArray.from({ length: 256 }, (_, x) =>
    transfer(a, 0, a.channels ? transfer(a, c + 1, x) : x)));
  return (data, i, r, g, b) => {
    data[i] = tables[0][r];
    data[i + 1] = tables[1][g];
    data[i + 2] = tables[2][b];
  };
}

export function applyAdjustment(layer, adjustment, pixels, warnings, reserve) {
  let a;
  try { a = native(adjustment); }
  catch (error) { throw Error(`${layer.name}: adjustment: ${error.message}`); }
  const { width, height } = pixels;
  reserve(width * height * 8);
  const image = pixels.getContext('2d').getImageData(0, 0, width, height);
  const { data } = image, adjust = preview(a);
  for (let i = 0; i < data.length; i += 4) {
    if (data[i + 3]) adjust(data, i, data[i], data[i + 1], data[i + 2]);
  }
  const canvas = createCanvas(width, height);
  canvas.getContext('2d').putImageData(image, 0, 0);
  layer.adjustment = a;
  warnings.add(`${layer.name}: ${a.type} adjustment approximated in local preview and embedded composite`);
  return canvas;
}
