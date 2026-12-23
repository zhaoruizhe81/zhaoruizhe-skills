import { createHash } from 'node:crypto';
import { createCanvas } from '@napi-rs/canvas';
import { initializeCanvas, getLayerImageData, getLayerMaskImageData, getLayerRealMaskImageData } from 'ag-psd';
import { memoryBudget } from '../lib/preflight.js';

const scratch = createCanvas(1, 1).getContext('2d');
initializeCanvas(createCanvas, (w, h) => scratch.createImageData(w, h));

function decode(layer, rect, read) {
  const w = rect.right - rect.left, h = rect.bottom - rect.top;
  if (![w, h].every(n => Number.isInteger(n) && n >= 0 && n <= 30000) || w * h * 8 > memoryBudget() * 1048576)
    throw Error(`${layer.name}: invalid or over-budget bitmap ${w}x${h}`);
  if (!w || !h) return null;
  const image = read(layer);
  if (!image || image.data.length !== w * h * 4) throw Error(`${layer.name}: missing ${w}x${h} pixels`);
  return image;
}

export function maskPixels(layer, mask) {
  const image = decode(layer, mask, layer.realMask === mask ? getLayerRealMaskImageData : getLayerMaskImageData);
  return { bounds: [mask.left, mask.top, mask.right, mask.bottom], defaultColor: mask.defaultColor ?? 0,
    pixels: image && createHash('sha256').update(image.data).digest('hex') };
}

// Ignore transparent padding trimmed by editors. Preserve document-space ink coordinates.
export function bitmap(layer) {
  const image = decode(layer, layer, getLayerImageData);
  if (!image) return { bounds: null, pixels: null };
  const { width, height, data } = image;
  let x0 = width, x1 = 0, y0 = height, y1 = 0;
  for (let y = 0, p = 0; y < height; y++) {
    for (let x = 0; x < width; x++, p += 4) {
      if (!data[p + 3]) { data[p] = data[p + 1] = data[p + 2] = 0; continue; }
      x0 = Math.min(x0, x); x1 = Math.max(x1, x + 1);
      y0 = Math.min(y0, y); y1 = y + 1;
    }
  }
  if (x1 === 0) return { bounds: null, pixels: null };
  const hash = createHash('sha256');
  for (let y = y0; y < y1; y++) hash.update(data.subarray((y * width + x0) * 4, (y * width + x1) * 4));
  const { left, top } = layer;
  const info = { bounds: [x0 + left, y0 + top, x1 + left, y1 + top], pixels: hash.digest('hex') };
  if (layer.text) info.suspectBoxes = boxes(image, layer);
  return info;
}

// Hollow rectangular glyphs are a review hint only. A real character can have this outline too.
function boxes({ data, width, height }, layer) {
  const suspects = [];
  const on = (x, y) => data[(y * width + x) * 4 + 3] >= 100;
  for (let y = 0; y < height - 6 && suspects.length < 12; y++) {
    for (let x = 0; x < width && suspects.length < 12;) {
      if (!on(x, y)) { x++; continue; }
      const start = x;
      while (x < width && on(x, y)) x++;
      const w = x - start, mid = start + Math.floor(w / 2);
      if (w < 6 || (y && on(mid, y - 1))) continue;
      let end = y + 1;
      while (end < height && end - y <= 2 * w && on(start, end) && on(x - 1, end)) end++;
      const h = end - y;
      if (h < 7 || h < w * 0.8 || h > 2 * w) continue;
      let hollow = true;
      for (let col = start; col < x; col++) if (!on(col, end - 1)) hollow = false;
      for (let row = y + Math.ceil(h * .22); hollow && row < end - Math.ceil(h * .22); row++)
        for (let col = start + Math.ceil(w * .22); col < x - Math.ceil(w * .22); col++)
          if (on(col, row)) { hollow = false; break; }
      if (hollow) suspects.push([layer.left + start, layer.top + y, layer.left + x, layer.top + end]);
    }
  }
  return suspects;
}

export function textReview(input, output) {
  const prev = new Map(input.map(t => [t.indices.join('.'), t]));
  const warnings = [];
  for (const item of output) {
    const original = prev.get(item.indices.join('.'));
    const reasons = [];
    if (!item.ink?.bounds) reasons.push('empty text bitmap');
    if (item.ink?.suspectBoxes?.length || /[\uFFFD\u25A1]/u.test(item.text)) reasons.push('possible missing glyph');
    if (original && original.text === item.text) {
      if (JSON.stringify(original.ink?.bounds) !== JSON.stringify(item.ink?.bounds)) reasons.push('text bounds changed');
      if (original.ink?.pixels !== item.ink?.pixels) reasons.push('glyph pixels changed');
    } else if (original) reasons.push('edited text needs glyph review');
    if (reasons.length) warnings.push({ layer: item.name, indices: item.indices, reasons,
      before: original?.ink?.bounds, after: item.ink?.bounds, suspectBoxes: item.ink?.suspectBoxes });
  }
  return warnings;
}
