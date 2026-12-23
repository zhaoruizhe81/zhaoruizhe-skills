import { createCanvas, loadImage } from '@napi-rs/canvas';
import { existsSync, readFileSync, writeFileSync, renameSync, rmSync, mkdirSync } from 'node:fs';
import { resolve, dirname } from 'node:path';
import { randomUUID } from 'node:crypto';

export async function pixelDiff(reference, rendered, tolerance = 0, heatmap) {
  if (!Number.isInteger(tolerance) || tolerance < 0 || tolerance > 255) throw Error('pixel tolerance must be 0..255');
  const [a, b] = await Promise.all([loadImage(reference), loadImage(rendered)]);
  const { width, height } = a;
  if (b.width !== width || b.height !== height) throw Error('pixel comparison size mismatch');
  const rows = Math.max(1, Math.min(height, Math.floor(262144 / width)));
  const ctx = createCanvas(width, rows).getContext('2d');
  const heat = heatmap ? createCanvas(width, height).getContext('2d') : null;
  let referenceVisible = 0, renderedVisible = 0;
  let changed = 0, peak = 0, sum = 0, left = width, top = height, right = 0, bottom = 0;
  for (let y = 0; y < height; y += rows) {
    const h = Math.min(rows, height - y);
    const strip = heat?.createImageData(width, h);
    const [src, dst] = [a, b].map(image => {
      ctx.clearRect(0, 0, width, h);
      ctx.drawImage(image, 0, y, width, h, 0, 0, width, h);
      return ctx.getImageData(0, 0, width, h).data;
    });
    for (let i = 0; i < src.length; i += 4) {
      // Compare premultiplied RGB and alpha. Hidden RGB is not a visible difference.
      const sa = src[i + 3], da = dst[i + 3];
      if (sa) referenceVisible++;
      if (da) renderedVisible++;
      let delta = Math.abs(sa - da);
      for (let k = i; k < i + 3; k++) delta = Math.max(delta, Math.abs(Math.round(src[k] * sa / 255) - Math.round(dst[k] * da / 255)));
      peak = Math.max(peak, delta);
      sum += delta;
      if (delta <= tolerance) continue;
      if (strip) {
        strip.data[i] = 255;
        strip.data[i + 1] = 255 - delta;
        strip.data[i + 3] = 255;
      }
      changed++;
      const x = (i / 4) % width, row = y + Math.floor(i / 4 / width);
      left = Math.min(left, x); top = Math.min(top, row);
      right = Math.max(right, x + 1); bottom = Math.max(bottom, row + 1);
    }
    if (heat) heat.putImageData(strip, 0, y);
  }
  if (heat && changed) {
    mkdirSync(dirname(heatmap), { recursive: true });
    const tmp = `${heatmap}.${randomUUID()}`;
    try {
      writeFileSync(tmp, heat.canvas.toBuffer('image/png'), { flag: 'wx' });
      renameSync(tmp, heatmap);
    } finally { rmSync(tmp, { force: true }); }
  }
  return { width, height, tolerance, changed, fraction: changed / (width * height), peak, referenceVisible, renderedVisible,
    ...(heat && changed ? { heatmap } : {}),
    meanMaxChannel: sum / (width * height), bounds: changed ? [left, top, right, bottom] : null };
}

export async function comparison(input, png, options, edited = false) {
  const reference = resolve(options.reference ?? input.replace(/\.psd$/i, '.preview.png'));
  const tolerance = Number(options.tolerance ?? 0);
  if (!Number.isInteger(tolerance) || tolerance < 0 || tolerance > 255) throw Error('pixel tolerance must be 0..255');
  if (!options.reference && (edited || !existsSync(reference))) {
    const image = await loadImage(png);
    const rows = Math.max(1, Math.min(image.height, Math.floor(262144 / image.width)));
    const ctx = createCanvas(image.width, rows).getContext('2d');
    let renderedVisible = 0;
    for (let y = 0; y < image.height; y += rows) {
      const h = Math.min(rows, image.height - y);
      ctx.clearRect(0, 0, image.width, h);
      ctx.drawImage(image, 0, -y);
      const data = ctx.getImageData(0, 0, image.width, h).data;
      for (let i = 3; i < data.length; i += 4) if (data[i]) renderedVisible++;
    }
    return { skipped: edited ? 'edited content' : 'preview missing', renderedVisible };
  }
  const heatmap = options.out && resolve(options.out).replace(/\.png$/i, '.diff.png');
  if (heatmap === reference || heatmap === resolve(input.replace(/\.psd$/i, '.preview.png'))) throw Error('heatmap collides with reference');
  return { reference, ...await pixelDiff(readFileSync(reference), png, tolerance, heatmap) };
}
