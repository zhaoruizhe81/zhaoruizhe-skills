import { createCanvas } from '@napi-rs/canvas';

function frame(path, angle) {
  const [l, t, r, b] = path.computeTightBounds();
  const radians = (angle % 360) * Math.PI / 180;
  const x = Math.cos(radians), y = -Math.sin(radians);
  const half = (Math.abs(x) * (r - l) + Math.abs(y) * (b - t)) / 2;
  return { cx: (l + r) / 2, cy: (t + b) / 2, x, y, half: half < 1e-9 ? 0.5 : half };
}

function canvasGradient(ctx, path, { style, angle, colorStops, opacityStops }) {
  const { cx, cy, x, y, half } = frame(path, angle);
  const gradient = style === 'radial' ? ctx.createRadialGradient(cx, cy, 0, cx, cy, half)
    : ctx.createLinearGradient(cx - x * half, cy - y * half, cx + x * half, cy + y * half);
  colorStops.forEach(({ location, color: { r, g, b } }, i) => {
    const color = `rgba(${r},${g},${b},${opacityStops[i].opacity})`;
    if (style === 'reflected') {
      if (location) gradient.addColorStop((1 - location) / 2, color);
      gradient.addColorStop((1 + location) / 2, color);
    } else gradient.addColorStop(location, color);
  });
  return gradient;
}

// Shade only the covered pixels, keeping the path's antialiasing and dash coverage.
function shade(image, path, { left, top }, { style, angle, colorStops, opacityStops }) {
  const { cx, cy, x, y, half } = frame(path, angle);
  const { data, width } = image;
  for (let i = 0; i < data.length; i += 4) {
    if (!data[i + 3]) continue;
    const dx = left + (i / 4) % width + 0.5 - cx;
    const dy = top + Math.floor(i / 4 / width) + 0.5 - cy;
    const u = dx * x + dy * y, v = dx * y - dy * x;
    const at = style === 'diamond' ? Math.min(1, (Math.abs(u) + Math.abs(v)) / half)
      : (Math.atan2(v, u) / (2 * Math.PI) + 1) % 1;
    let lo = 0, hi = colorStops.length - 1;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (at < colorStops[mid].location) hi = mid;
      else lo = mid;
    }
    const a = colorStops[lo], b = colorStops[hi];
    const f = (at - a.location) / (b.location - a.location);
    data[i] = a.color.r * (1 - f) + b.color.r * f;
    data[i + 1] = a.color.g * (1 - f) + b.color.g * f;
    data[i + 2] = a.color.b * (1 - f) + b.color.b * f;
    data[i + 3] *= opacityStops[lo].opacity * (1 - f) + opacityStops[hi].opacity * f;
  }
}

export function paint(ctx, path, area, content, draw) {
  const { left, top, w, h } = area;
  const mask = ['angle', 'diamond'].includes(content.style) ? createCanvas(w, h) : null;
  const target = mask ? mask.getContext('2d') : ctx;
  target.save();
  target.translate(-left, -top);
  if (!mask) {
    const c = content.color;
    target.fillStyle = target.strokeStyle = c ? `rgb(${c.r},${c.g},${c.b})` : canvasGradient(target, path, content);
  }
  draw(target);
  target.restore();
  if (mask) {
    const image = target.getImageData(0, 0, w, h);
    shade(image, path, area, content);
    target.putImageData(image, 0, 0);
    ctx.drawImage(mask, 0, 0);
  }
}
