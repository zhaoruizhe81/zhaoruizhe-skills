import { createCanvas } from '@napi-rs/canvas';

export function quadGeometry(spec) {
  const { name, quad } = spec;
  for (const key of ['left', 'top', 'fit', 'rotate', 'transform']) {
    if (spec[key] !== undefined) throw Error(`${name}.quad conflicts with ${key}`);
  }
  if (!Array.isArray(quad) || quad.length !== 8 || ![...quad].every(Number.isFinite))
    throw Error(`${name}.quad: expected eight finite coordinates`);
  if (quad.some(v => v < -2147483648 || v > 2147483647)) throw Error(`${name}.quad: invalid PSD layer coordinates`);
  const xs = quad.filter((_, i) => !(i % 2)), ys = quad.filter((_, i) => i % 2);
  const left = Math.floor(Math.min(...xs)), top = Math.floor(Math.min(...ys));
  const cw = Math.ceil(Math.max(...xs)) - left, ch = Math.ceil(Math.max(...ys)) - top;
  if (cw > 30000 || ch > 30000) throw Error(`${name}.quad: invalid PSD layer dimensions ${cw}x${ch}`);
  const turns = xs.map((x, i) => {
    const j = (i + 1) % 4, k = (i + 2) % 4;
    return (xs[j] - x) * (ys[k] - ys[i]) - (ys[j] - ys[i]) * (xs[k] - x);
  });
  if (!turns.every(t => Math.sign(t) === Math.sign(turns[0]) && Math.abs(t) > 1e-12 * cw * ch))
    throw Error(`${name}.quad: expected a strictly convex quadrilateral in perimeter order`);
  return { left, top, cw, ch, transform: [...quad] };
}

// Bilinear interpolation in premultiplied alpha prevents transparent texels darkening edges.
function sample(src, w, h, x, y, dst, i) {
  x = Math.max(0, Math.min(w - 1, x));
  y = Math.max(0, Math.min(h - 1, y));
  const x0 = Math.floor(x), y0 = Math.floor(y), dx = x - x0, dy = y - y0;
  const a = (y0 * w + x0) * 4, b = x0 + 1 < w ? a + 4 : a;
  const row = y0 + 1 < h ? w * 4 : 0, c = a + row, d = b + row;
  const wa = (1 - dx) * (1 - dy) * src[a + 3], wb = dx * (1 - dy) * src[b + 3];
  const wc = (1 - dx) * dy * src[c + 3], wd = dx * dy * src[d + 3];
  const alpha = wa + wb + wc + wd;
  if (!alpha) return;
  for (let k = 0; k < 3; k++)
    dst[i + k] = (wa * src[a + k] + wb * src[b + k] + wc * src[c + k] + wd * src[d + k]) / alpha;
  dst[i + 3] = alpha;
}

export function drawQuad(ctx, image, { left, top, cw, ch, transform }) {
  const { width: w, height: h } = image;
  const source = createCanvas(w, h).getContext('2d');
  source.drawImage(image, 0, 0);
  const src = source.getImageData(0, 0, w, h).data, dst = ctx.createImageData(cw, ch);
  // In the basis of edges 01 and 03, corner 2 is (a,b). The inverse
  // homography fixes (0,0), (1,0), (0,1) and sends (a,b) to (1,1).
  const [x0, y0, x1, y1, x2, y2, x3, y3] = transform;
  const ux = x1 - x0, uy = y1 - y0, vx = x3 - x0, vy = y3 - y0;
  const det = ux * vy - uy * vx;
  const a = ((x2 - x0) * vy - (y2 - y0) * vx) / det;
  const b = ((y2 - y0) * ux - (x2 - x0) * uy) / det;
  const s = (a + b - 1) / a, t = (a + b - 1) / b;
  for (let y = 0; y < ch; y++) {
    const dy = top - y0 + y + 0.5;
    for (let x = 0; x < cw; x++) {
      const dx = left - x0 + x + 0.5;
      const p = (dx * vy - dy * vx) / det, q = (dy * ux - dx * uy) / det;
      const z = 1 + (s - 1) * p + (t - 1) * q;
      if (z <= 0 || p < 0 || q < 0 || s * p > z || t * q > z) continue;
      sample(src, w, h, w * s * p / z - 0.5, h * t * q / z - 0.5, dst.data, (y * cw + x) * 4);
    }
  }
  ctx.putImageData(dst, 0, 0);
}
