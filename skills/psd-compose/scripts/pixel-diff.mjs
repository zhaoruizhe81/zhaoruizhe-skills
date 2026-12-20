import { createCanvas, loadImage } from '@napi-rs/canvas';
import { existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';

export async function pixelDiff(reference, rendered, tolerance = 0) {
  if (!Number.isInteger(tolerance) || tolerance < 0 || tolerance > 255) throw Error('pixel tolerance must be 0..255');
  const [a, b] = await Promise.all([loadImage(reference), loadImage(rendered)]);
  const { width, height } = a;
  if (b.width !== width || b.height !== height) throw Error('pixel comparison size mismatch');
  const rows = Math.max(1, Math.min(height, Math.floor(262144 / width)));
  const ctx = createCanvas(width, rows).getContext('2d');
  let changed = 0, peak = 0, sum = 0, left = width, top = height, right = 0, bottom = 0;
  for (let y = 0; y < height; y += rows) {
    const h = Math.min(rows, height - y);
    const [src, dst] = [a, b].map(image => {
      ctx.clearRect(0, 0, width, h);
      ctx.drawImage(image, 0, y, width, h, 0, 0, width, h);
      return ctx.getImageData(0, 0, width, h).data;
    });
    for (let i = 0; i < src.length; i += 4) {
      // Compare premultiplied RGB and alpha. Hidden RGB is not a visible difference.
      const sa = src[i + 3], da = dst[i + 3];
      let delta = Math.abs(sa - da);
      for (let k = i; k < i + 3; k++) delta = Math.max(delta, Math.abs(Math.round(src[k] * sa / 255) - Math.round(dst[k] * da / 255)));
      peak = Math.max(peak, delta);
      sum += delta;
      if (delta <= tolerance) continue;
      changed++;
      const x = (i / 4) % width, row = y + Math.floor(i / 4 / width);
      left = Math.min(left, x); top = Math.min(top, row);
      right = Math.max(right, x + 1); bottom = Math.max(bottom, row + 1);
    }
  }
  return { width, height, tolerance, changed, fraction: changed / (width * height), peak,
    meanMaxChannel: sum / (width * height), bounds: changed ? [left, top, right, bottom] : null };
}

export async function comparison(input, png, options, edited = false) {
  const reference = resolve(options.reference ?? input.replace(/\.psd$/i, '.preview.png'));
  if (!options.reference && (edited || !existsSync(reference))) return { skipped: edited ? 'edited content' : 'preview missing' };
  return { reference, ...await pixelDiff(readFileSync(reference), png, Number(options.tolerance ?? 0)) };
}
