import { createCanvas } from '@napi-rs/canvas';

const fields = new Set(['x', 'y', 'scaleX', 'scaleY', 'rotate', 'skewX', 'skewY', 'origin']);
const coordinate = n => n >= -2147483648 && n <= 2147483647;

function shear(angle) {
  if (Math.abs(angle) >= 90) throw Error('skewX and skewY must be strictly between -90 and 90 degrees');
  return Math.abs(angle) === 45 ? Math.sign(angle) : Math.tan(angle * Math.PI / 180);
}

function affine(spec, w, h) {
  if (!spec || typeof spec !== 'object' || Array.isArray(spec)) throw Error('expected transform object');
  for (const [key, value] of Object.entries(spec)) {
    if (!fields.has(key)) throw Error(`unknown field ${key}`);
    if (key === 'origin' ? !['center', 'top-left'].includes(value) : !Number.isFinite(value))
      throw Error(`invalid ${key}`);
  }
  const { x = 0, y = 0, scaleX = 1, scaleY = 1, rotate = 0, skewX = 0, skewY = 0, origin = 'center' } = spec;
  const kx = shear(skewX), ky = shear(skewY);
  if (!scaleX || !scaleY || Math.abs(1 - kx * ky) < 1e-8)
    throw Error('singular transform: use nonzero scales and independent skew axes');
  const rad = (rotate % 360) * Math.PI / 180;
  const cos = rotate % 90 ? Math.cos(rad) : Math.round(Math.cos(rad));
  const sin = rotate % 90 ? Math.sin(rad) : Math.round(Math.sin(rad));
  // Scale, simultaneous shear, clockwise rotation, then translation in document axes.
  const a = scaleX * (cos - sin * ky), b = scaleX * (sin + cos * ky);
  const c = scaleY * (cos * kx - sin), d = scaleY * (sin * kx + cos);
  const u = origin === 'center' ? w / 2 : 0, v = origin === 'center' ? h / 2 : 0;
  const e = x + u - a * u - c * v, f = y + v - b * u - d * v;
  const [A, B, C, D] = [a, b, c, d].map(Math.fround);
  if (!Number.isFinite(A * D - B * C) || Math.abs(A * D - B * C) < 1e-12)
    throw Error('transform is degenerate at canvas precision');
  return { a, b, c, d, e, f, translation: a === 1 && !b && !c && d === 1 };
}

function nativeChanges(layer, matrix, point, width, height) {
  const { a, b, c, d, translation } = matrix;
  const changes = {};
  if (layer.text) {
    const [p, q, r, s, x, y] = layer.text.transform;
    const transform = [a * p + c * q, b * p + d * q, a * r + c * s, b * r + d * s, ...point(x, y)];
    if (!transform.every(Number.isFinite) || !transform.slice(4).every(coordinate)) throw Error('invalid text matrix');
    changes.text = { ...layer.text, transform };
  }
  function pairs(values) {
    const result = [];
    for (let i = 0; i < values.length; i += 2) result.push(...point(values[i], values[i + 1]));
    return result;
  }
  if (layer.placedLayer) {
    if (layer.placedLayer.nonAffineTransform) throw Error('perspective smart objects are unsupported');
    const transform = pairs(layer.placedLayer.transform);
    if (transform.length !== 8 || !transform.every(coordinate)) throw Error('invalid smart object corners');
    changes.placedLayer = { ...layer.placedLayer, transform };
  }
  if (layer.vectorFill) {
    const stroke = layer.vectorStroke;
    if (!translation && [layer.vectorFill, stroke?.content].some(paint => paint && paint.type !== 'color'))
      throw Error('gradient shapes support translation only: fill and stroke gradients follow axis-aligned bounds');
    if (stroke?.strokeEnabled && !translation) {
      const scale = Math.hypot(a, b);
      if (Math.abs(scale - Math.hypot(c, d)) > scale * 1e-10 || Math.abs(a * c + b * d) > scale * scale * 1e-10)
        throw Error('nonuniform scale or skew cannot preserve a single vector stroke width');
      const scaled = unit => {
        const value = unit.value * scale;
        if (!Number.isFinite(value)) throw Error('invalid scaled stroke');
        return { ...unit, value };
      };
      changes.vectorStroke = { ...stroke, lineWidth: scaled(stroke.lineWidth), lineDashSet: stroke.lineDashSet.map(scaled) };
    }
    const paths = layer.vectorMask.paths.map(path => ({ ...path, knots: path.knots.map(knot => {
      const points = pairs(knot.points);
      // PSD path coordinates are signed 8.24 fractions of the document dimensions.
      if (!points.every((n, i) => coordinate(Math.round(n / (i % 2 ? height : width) * 2 ** 24))))
        throw Error('shape point exceeds PSD path coordinate range');
      return { ...knot, points };
    }) }));
    changes.vectorMask = { ...layer.vectorMask, paths };
  }
  return changes;
}

export function transformLayer(layer, spec, width, height, warnings, reserve) {
  if (spec === undefined) return;
  const { name, canvas, left, top } = layer;
  try {
    if (layer.children || !canvas) throw Error('expected a leaf layer with a local canvas');
    const { width: w, height: h } = canvas;
    const matrix = affine(spec, w, h);
    const { a, b, c, d, e, f, translation } = matrix;
    if (translation && !e && !f) return;
    if ((layer.vectorFill && warnings.has(`${name}: shape clipped`)) ||
        (layer.text && [...warnings].some(message => message.startsWith(`${name}: text clipped`))))
      throw Error('source already clipped: position the complete shape or text inside the document before transforming');

    // Work in local coordinates to avoid losing precision on distant layers.
    const x0 = Math.floor(e + Math.min(0, a * w) + Math.min(0, c * h));
    const y0 = Math.floor(f + Math.min(0, b * w) + Math.min(0, d * h));
    const x1 = Math.ceil(e + Math.max(0, a * w) + Math.max(0, c * h));
    const y1 = Math.ceil(f + Math.max(0, b * w) + Math.max(0, d * h));
    const cw = x1 - x0, ch = y1 - y0;
    if (![left + x0, top + y0, left + x1, top + y1].every(coordinate)) throw Error('invalid PSD layer coordinates');
    if (![cw, ch].every(n => n > 0 && n <= 30000)) throw Error(`invalid PSD layer dimensions ${cw}x${ch}`);
    const point = (x, y) => [left + e + a * (x - left) + c * (y - top), top + f + b * (x - left) + d * (y - top)];
    const changes = nativeChanges(layer, matrix, point, width, height);
    if (!translation || !Number.isInteger(e) || !Number.isInteger(f)) {
      reserve(cw * ch * 24);
      changes.canvas = createCanvas(cw, ch);
      const ctx = changes.canvas.getContext('2d');
      ctx.setTransform(a, b, c, d, e - x0, f - y0);
      ctx.drawImage(canvas, 0, 0);
    }
    Object.assign(layer, changes, { left: left + x0, top: top + y0 });
    if (left + x0 < 0 || top + y0 < 0 || left + x1 > width || top + y1 > height)
      warnings.add(`${name}: transformed cache extends outside document`);
  } catch (error) {
    throw Error(`${name}.transform: ${error.message}`, { cause: error });
  }
}
