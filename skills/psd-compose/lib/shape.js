import { createCanvas, Path2D, PathOp, StrokeCap, StrokeJoin } from '@napi-rs/canvas';
import { paint } from './paint.js';
import { paths, outline } from './paths.js';

const geometry = ['shape', 'left', 'top', 'width', 'height', 'radius', 'x2', 'y2', 'path', 'paths', 'fillRule'];
const caps = { butt: StrokeCap.Butt, round: StrokeCap.Round, square: StrokeCap.Square };
const joins = { miter: StrokeJoin.Miter, round: StrokeJoin.Round, bevel: StrokeJoin.Bevel };
const pixels = value => ({ units: 'Pixels', value });

function solid(hex, field) {
  if (typeof hex !== 'string' || !/^#[0-9a-f]{6}$/i.test(hex)) throw new Error(`${field} must be #RRGGBB`);
  const rgb = parseInt(hex.slice(1), 16);
  return { type: 'color', color: { r: rgb >> 16, g: (rgb >> 8) & 255, b: rgb & 255 } };
}

function gradient(fill, field) {
  if (!['linear', 'radial', 'angle', 'reflected', 'diamond'].includes(fill?.type) ||
      Object.keys(fill).some(k => !['type', 'angle', 'stops'].includes(k)))
    throw new Error(`${field}: invalid gradient`);
  const { angle = 0, stops } = fill;
  if (!Number.isFinite(angle)) throw new Error(`${field}.angle must be finite`);
  if (!Array.isArray(stops) || stops.length < 2 || stops[0]?.at !== 0 || stops.at(-1)?.at !== 1)
    throw new Error(`${field}.stops must start at 0 and end at 1`);
  const prefix = `${field}.stops`;
  const colorStops = Array.from(stops, (stop, i) => {
    const field = `${prefix}[${i}]`;
    if (!Number.isFinite(stop?.at) || (i && stop.at <= stops[i - 1].at))
      throw new Error(`${field}.at must be finite and strictly increasing`);
    if (i && Math.round(stop.at * 4096) === Math.round(stops[i - 1].at * 4096))
      throw new Error(`${field}: adjacent stops coincide at PSD precision`);
    if (Object.keys(stop).some(k => !['at', 'color', 'opacity'].includes(k))) throw new Error(`${field}: unknown field`);
    if (stop.opacity !== undefined && (!Number.isFinite(stop.opacity) || stop.opacity < 0 || stop.opacity > 1))
      throw new Error(`${field}.opacity must be between 0 and 1`);
    return { location: stop.at, color: solid(stop.color, `${field}.color`).color, midpoint: 0.5 };
  });
  return {
    type: 'solid', name: '', style: fill.type, angle, scale: 1, align: true, smoothness: 1, colorStops,
    opacityStops: stops.map(({ at, opacity = 1 }) => ({ location: at, opacity, midpoint: 0.5 })),
  };
}

function strokeStyle(stroke, fillEnabled, name) {
  if (stroke == null) return fillEnabled ? undefined : { strokeEnabled: false, fillEnabled };
  if (typeof stroke !== 'object' || Array.isArray(stroke)) throw new Error(`${name}: invalid stroke`);
  for (const key of Object.keys(stroke)) {
    if (!['color', 'fill', 'align', 'width', 'cap', 'join', 'dash'].includes(key)) throw new Error(`${name}: unknown stroke.${key}`);
  }
  const { color, width, cap = 'butt', join = 'miter', dash = [], align = 'center' } = stroke;
  if (!['center', 'inside', 'outside'].includes(align)) throw new Error(`${name}: invalid stroke.align`);
  if (Object.hasOwn(stroke, 'fill') === Object.hasOwn(stroke, 'color'))
    throw new Error(`${name}: specify exactly one of stroke.color and stroke.fill`);
  if (!Number.isFinite(width) || width <= 0) throw new Error(`${name}: stroke.width must be positive`);
  if (typeof cap !== 'string' || !Object.hasOwn(caps, cap)) throw new Error(`${name}: invalid stroke.cap`);
  if (typeof join !== 'string' || !Object.hasOwn(joins, join)) throw new Error(`${name}: invalid stroke.join`);
  if (!Array.isArray(dash) || dash.some(v => !Number.isFinite(v) || v < 0) || (dash.length && !dash.some(v => v > 0)))
    throw new Error(`${name}: invalid stroke.dash`);
  return {
    strokeEnabled: true, fillEnabled, content: Object.hasOwn(stroke, 'fill')
      ? gradient(stroke.fill, `${name}: stroke.fill`) : solid(color, `${name}: stroke.color`),
    lineWidth: pixels(width), lineAlignment: align, lineCapType: cap, lineJoinType: join,
    miterLimit: 10, lineDashSet: dash.map(pixels),
  };
}

function bounds(path, stroke, width) {
  if (!stroke?.strokeEnabled || stroke.lineAlignment === 'inside') return path.computeTightBounds();
  const { lineCapType: cap, lineJoinType: join, miterLimit } = stroke;
  // Measure the continuous outline to include acute miter tips. Dashes can add square caps mid-curve.
  const edge = new Path2D(path).stroke({ width, cap: caps[cap], join: joins[join], miterLimit });
  const [l, t, r, b] = edge.computeTightBounds();
  const [x, y, x2, y2] = path.computeTightBounds();
  const pad = stroke.lineDashSet.length && cap === 'square' ? width / Math.SQRT2 : 0;
  return [Math.min(l, x - pad), Math.min(t, y - pad), Math.max(r, x2 + pad), Math.max(b, y2 + pad)];
}

export function localShape(layer, width, height, warnings, reserve) {
  const { name, fill = '#000000', stroke } = layer;
  const vectorFill = fill === null || typeof fill === 'string'
    ? solid(fill ?? '#000000', `${name}: fill`) : gradient(fill, `${name}: fill`);
  const vectorStroke = strokeStyle(stroke, fill !== null, name);
  const spec = Object.fromEntries(geometry.filter(k => Object.hasOwn(layer, k)).map(k => [k, layer[k]]));
  const vectorMask = { paths: paths(spec) };
  const align = vectorStroke?.lineAlignment ?? 'center';
  if (align !== 'center' && vectorMask.paths.some(p => p.open))
    throw new Error(`${name}: open paths require stroke.align center`);
  const path = outline(vectorMask.paths);
  // Clip one half of a double-width stroke for one-sided alignment.
  const strokeWidth = stroke ? stroke.width * (align === 'center' ? 1 : 2) : 0;
  const [l, t, r, b] = bounds(path, vectorStroke, strokeWidth);
  if (![l, t, r, b].every(Number.isFinite)) throw new Error(`${name}: invalid shape bounds`);
  if (l < 0 || t < 0 || r > width || b > height) warnings.add(`${name}: shape clipped`);
  let left = Math.max(0, Math.floor(l)), top = Math.max(0, Math.floor(t));
  let w = Math.min(width, Math.ceil(r)) - left, h = Math.min(height, Math.ceil(b)) - top;
  const empty = w <= 0 || h <= 0 || (fill === null && !stroke);
  if (empty) {
    left = top = 0;
    w = h = 1;
  }
  const paints = [vectorFill, vectorStroke?.content];
  if (paints.some(p => p?.style && p.style !== 'linear') || vectorStroke?.content?.style)
    warnings.add(`${name}: gradient geometry approximated in preview and embedded composite`);
  reserve(w * h * (paints.some(p => ['angle', 'diamond'].includes(p?.style)) ? 32 : 24));
  const canvas = createCanvas(w, h);
  const ctx = canvas.getContext('2d');
  const area = { left, top, w, h };
  if (!empty && fill !== null) {
    paint(ctx, path, area, vectorFill, target => target.fill(path));
  }
  if (!empty && stroke) {
    paint(ctx, path, area, vectorStroke.content, target => {
      if (align === 'inside') target.clip(path);
      if (align === 'outside') {
        const box = new Path2D();
        box.rect(left, top, w, h);
        target.clip(box.op(path, PathOp.Difference).asWinding());
      }
      target.lineWidth = strokeWidth;
      target.lineCap = vectorStroke.lineCapType;
      target.lineJoin = vectorStroke.lineJoinType;
      target.miterLimit = vectorStroke.miterLimit;
      target.setLineDash(stroke.dash ?? []);
      target.stroke(path);
    });
  }
  return { canvas, left, top, vectorMask, vectorFill, vectorStroke };
}
