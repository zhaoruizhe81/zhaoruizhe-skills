import { createCanvas } from '@napi-rs/canvas';

const pixels = value => ({ units: 'Pixels', value });

function nativeFilter(spec, label) {
  if (!spec || typeof spec !== 'object' || Array.isArray(spec)) throw Error(`${label}: expected object`);
  const { type, enabled = true, radius, distance, angle } = spec;
  if (typeof enabled !== 'boolean') throw Error(`${label}: invalid enabled`);
  const base = {
    enabled, opacity: 1, blendMode: 'normal', hasOptions: type !== 'sharpen',
    foregroundColor: { r: 0, g: 0, b: 0 }, backgroundColor: { r: 255, g: 255, b: 255 },
  };
  const fields = type === 'gaussianBlur' ? ['radius'] : type === 'motionBlur' ? ['angle', 'distance'] : [];
  for (const key of Object.keys(spec)) {
    if (!['type', 'enabled', ...fields].includes(key)) throw Error(`${label}: unsupported field ${key}`);
  }
  switch (type) {
    case 'gaussianBlur':
      if (!Number.isFinite(radius) || radius < 0.1 || radius > 1000) throw Error(`${label}: invalid radius`);
      return { ...base, type: 'gaussian blur', name: 'Gaussian Blur', filter: { radius: pixels(radius) } };
    case 'motionBlur':
      if (!Number.isInteger(angle) || Math.abs(angle) > 90) throw Error(`${label}: invalid angle`);
      if (!Number.isInteger(distance) || distance < 1 || distance > 2000) throw Error(`${label}: invalid distance`);
      return { ...base, type: 'motion blur', name: 'Motion Blur', filter: { angle, distance: pixels(distance) } };
    case 'sharpen':
      return { ...base, type: 'sharpen', name: 'Sharpen' };
    default:
      throw Error(`${label}: unsupported filter type ${type}`);
  }
}

function motionBlur(src, dst, w, h, { angle, distance: { value: distance } }) {
  // Sample a centered line in document space. Bound the cost of long trails.
  const radians = angle * Math.PI / 180;
  const steps = Math.min(64, 2 * Math.ceil(distance / 2));
  const nearest = n => Math.sign(n) * Math.round(Math.abs(n));
  const offsets = Array.from({ length: steps + 1 }, (_, i) => {
    const t = (i / steps - 0.5) * distance;
    return [nearest(t * Math.cos(radians)), nearest(-t * Math.sin(radians))];
  });
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    let r = 0, g = 0, b = 0, a = 0;
    for (const [dx, dy] of offsets) {
      const u = x + dx, v = y + dy;
      if (u < 0 || u >= w || v < 0 || v >= h) continue;
      const p = (v * w + u) * 4, alpha = src[p + 3];
      a += alpha;
      r += src[p] * alpha;
      g += src[p + 1] * alpha;
      b += src[p + 2] * alpha;
    }
    if (!a) continue;
    const p = (y * w + x) * 4;
    dst[p] = r / a;
    dst[p + 1] = g / a;
    dst[p + 2] = b / a;
    dst[p + 3] = a / offsets.length;
  }
}

function sharpen(src, dst, w, h) {
  // Preserve alpha and ignore color differences across transparent edges.
  dst.set(src);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const p = (y * w + x) * 4;
    if (!src[p + 3]) continue;
    const neighbors = [x ? p - 4 : p, x + 1 < w ? p + 4 : p,
      y ? p - w * 4 : p, y + 1 < h ? p + w * 4 : p];
    for (let c = 0; c < 3; c++) {
      let value = src[p + c];
      for (const q of neighbors) value += (src[p + c] - src[q + c]) * src[q + 3] / 255;
      dst[p + c] = value;
    }
  }
}

function render(canvas, item, reserve) {
  const { width: w, height: h } = canvas;
  reserve(w * h * 4 * 3);
  const out = createCanvas(w, h), ctx = out.getContext('2d');
  if (item.type === 'gaussian blur') {
    ctx.filter = `blur(${item.filter.radius.value}px)`;
    ctx.drawImage(canvas, 0, 0);
    ctx.filter = 'none';
  } else {
    const src = canvas.getContext('2d').getImageData(0, 0, w, h);
    const dst = ctx.createImageData(w, h);
    if (item.type === 'motion blur') motionBlur(src.data, dst.data, w, h, item.filter);
    else sharpen(src.data, dst.data, w, h);
    ctx.putImageData(dst, 0, 0);
  }
  return out;
}

function filterCache({ canvas, placedLayer, left = 0, top = 0 }, reserve) {
  const { width, height } = canvas, size = width * height;
  // RGBA readback, four planes, and five serialized planes in writer/output/readback.
  reserve(size * (4 + 4 + 5 * 3));
  const { data } = canvas.getContext('2d').getImageData(0, 0, width, height);
  const channels = Array(26).fill(undefined);
  // FEid uses channel 25 for transparency and repeats it in the extra record.
  for (let c = 0; c < 4; c++) {
    const plane = new Uint8Array(size);
    for (let i = 0; i < size; i++) plane[i] = data[i * 4 + c];
    channels[c === 3 ? 25 : c] = { compressionMode: 0, data: plane };
  }
  const bounds = { left, top, right: left + width, bottom: top + height };
  return {
    id: placedLayer.placed ?? placedLayer.id, ...bounds, depth: 8, colorMode: 3, channels,
    extra: { ...bounds, ...channels[25] },
  };
}

export function applyFilters(layer, filters, warnings, reserve, filterEffectsMasks = []) {
  if (filters === undefined) return;
  if (!layer.placedLayer) throw Error(`${layer.name}: filters require smartObject:true`);
  if (!Array.isArray(filters) || !filters.length) throw Error(`${layer.name}: filters must be a non-empty array`);
  const list = filters.map((spec, i) => nativeFilter(spec, `${layer.name}: filters[${i}]`));
  let canvas = layer.canvas;
  for (const item of list) if (item.enabled) canvas = render(canvas, item, reserve);
  filterEffectsMasks.push(filterCache(layer, reserve));
  if (canvas !== layer.canvas) {
    warnings.add(`${layer.name}: smart filters approximated within layer bounds in local preview and embedded composite`);
    layer.canvas = canvas;
  }
  layer.placedLayer.filter = {
    enabled: true, validAtPosition: true, maskEnabled: true, maskLinked: true, maskExtendWithWhite: true, list,
  };
}

export function describeFilters(layer) {
  const stack = layer.placedLayer?.filter;
  if (!stack) return;
  return {
    enabled: stack.enabled,
    list: stack.list.map(({ type, enabled, opacity, blendMode, filter }) => ({ type, enabled, opacity, blendMode, filter })),
  };
}
