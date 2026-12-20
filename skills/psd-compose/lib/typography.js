import { createCanvas, GlobalFonts } from '@napi-rs/canvas';
import { execFileSync } from 'node:child_process';
import { boxBounds, canvasFont, layout, nativeRuns, styleFor } from './text-layout.js';

const coverage = new Map();

function fontCoverage(font) {
  if (coverage.has(font)) return coverage.get(font);
  // Fontconfig silently substitutes other families. Only trust an exact match.
  let result;
  try {
    const [families, charset] = execFileSync('fc-match', ['-f', '%{family}\n%{charset}', '--', font], {
      encoding: 'utf8', timeout: 3000, stdio: ['ignore', 'pipe', 'ignore'],
    }).split('\n');
    if (families.split(',').includes(font) && charset?.trim()) {
      const ranges = charset.trim().split(/\s+/).map((range) => range.split('-').map((n) => parseInt(n, 16)));
      result = (code) => ranges.some(([start, end = start]) => code >= start && code <= end);
    }
  } catch {
    // A GUI process may not have fontconfig on PATH.
  }
  coverage.set(font, result);
  return result;
}

function checkFont(name, font, text, warnings) {
  if (!font) return;
  const chars = [...new Set(text.normalize('NFC'))].filter(
    (ch) => !/[\s\p{Cc}\p{Default_Ignorable_Code_Point}]/u.test(ch),
  );
  const family = GlobalFonts.families.find((f) => f.family.toLowerCase() === font.toLowerCase());
  if (!family) {
    warnings.add(`${name}: missing local font ${font}, preview may use fallback (${chars.join('')})`);
    return;
  }
  const has = fontCoverage(family.family);
  if (!has) {
    warnings.add(`${name}: glyph coverage unverified for ${font} (${chars.join('')})`);
    return;
  }
  const missing = chars.filter((ch) => !has(ch.codePointAt(0)));
  if (missing.length)
    warnings.add(`${name}: missing glyphs in ${font}: ${missing.join('')}, preview may use fallback`);
}

function lineBounds(ctx, line, x, y, transform, fontSize) {
  const m = ctx.measureText(line);
  const [c, s, , , tx, ty] = transform;
  const x0 = x - m.actualBoundingBoxLeft, x1 = x + m.actualBoundingBoxRight;
  const y0 = y - m.actualBoundingBoxAscent, y1 = y + m.actualBoundingBoxDescent;
  const pad = Math.max(3, Math.ceil(fontSize * 0.05));
  const left = Math.floor(tx + Math.min(c * x0, c * x1) - Math.max(s * y0, s * y1)) - pad;
  const right = Math.ceil(tx + Math.max(c * x0, c * x1) - Math.min(s * y0, s * y1)) + pad;
  const top = Math.floor(ty + Math.min(s * x0, s * x1) + Math.min(c * y0, c * y1)) - pad;
  const bottom = Math.ceil(ty + Math.max(s * x0, s * x1) + Math.max(c * y0, c * y1)) + pad;
  return { left, right, top, bottom, pad };
}

function checkLine(ctx, line, origin, y, transform, bounds, width, height, overflow) {
  const { left, right, top, bottom, pad } = bounds;
  const [c, s, , , tx, ty] = transform;
  if (left >= 0 && top >= 0 && right <= width && bottom <= height) return;

  // A rotated bounding box has empty corners. Repaint at an integer offset to
  // preserve subpixel alignment and count only actual ink beyond the canvas.
  const w = right - left, h = bottom - top;
  if (w * h > 64_000_000 || w > 30000 || h > 30000) {
    overflow.estimated = true;
    overflow.left = Math.max(overflow.left, -left - pad);
    overflow.right = Math.max(overflow.right, right - width - pad);
    overflow.top = Math.max(overflow.top, -top - pad);
    overflow.bottom = Math.max(overflow.bottom, bottom - height - pad);
    return;
  }
  const tw = Math.min(w, 1024), th = Math.min(h, 1024);
  const probe = createCanvas(tw, th).getContext('2d');
  probe.font = ctx.font;
  probe.textAlign = ctx.textAlign;
  probe.textBaseline = ctx.textBaseline;
  for (let x = left; x < right; x += tw) {
    for (let row = top; row < bottom; row += th) {
      if (x >= 0 && row >= 0 && x + tw <= width && row + th <= height) continue;
      probe.setTransform(1, 0, 0, 1, 0, 0);
      probe.clearRect(0, 0, tw, th);
      probe.setTransform(c, s, -s, c, tx - x, ty - row);
      probe.fillText(line, origin, y);
      const { data } = probe.getImageData(0, 0, tw, th);
      for (let i = 0; i < tw * th; i++) {
        if (!data[i * 4 + 3]) continue;
        const px = x + i % tw, py = row + Math.floor(i / tw);
        overflow.left = Math.max(overflow.left, -px);
        overflow.right = Math.max(overflow.right, px + 1 - width);
        overflow.top = Math.max(overflow.top, -py);
        overflow.bottom = Math.max(overflow.bottom, py + 1 - height);
      }
    }
  }
}

function describeText(l) {
  const {
    name,
    fontSize = 48,
    left = 0,
    top = 0,
    align = 'left',
    rotate = 0,
    lineHeight = fontSize * 1.2,
    font,
    fill = { r: 0, g: 0, b: 0 },
  } = l;
  if (typeof l.text !== 'string' || !l.text.trim()) throw Error(`${name}: empty text`);
  if (
    ![fontSize, lineHeight, rotate].every(Number.isFinite) ||
    fontSize <= 0 ||
    lineHeight <= 0 ||
    !['left', 'center', 'right'].includes(align)
  )
    throw Error(`${name}: invalid typography`);
  const rad = (rotate * Math.PI) / 180;
  const c = Math.cos(rad),
    s = Math.sin(rad);
  const transform = [c, s, -s, c, left, l.box === undefined ? top + fontSize : top];
  const text = l.text.replace(/\r\n?/g, '\n');
  const style = styleFor({ font, fontSize, fill, tracking: l.tracking }, name);
  const styleRuns = l.runs === undefined ? undefined : nativeRuns(text, l.runs, name);
  // Otherwise ag-psd promotes the first explicit run font to the entire layer.
  if (!font && styleRuns?.some(run => run.style.font)) style.font = { name: 'MyriadPro-Regular' };
  return {
    text,
    transform,
    ...(styleRuns && { styleRuns }),
    ...(l.box !== undefined && { shapeType: 'box', boxBounds: boxBounds(l.box, name) }),
    paragraphStyle: { justification: align },
    style: {
      ...style,
      leading: lineHeight,
      autoLeading: false,
    },
  };
}

function context(canvas, text, left = 0, top = 0) {
  const ctx = canvas.getContext('2d');
  const [a, b, c, d, x, y] = text.transform;
  ctx.setTransform(a, b, c, d, x - left, y - top);
  ctx.textAlign = text.styleRuns || text.style.tracking || text.boxBounds ? 'left' : text.paragraphStyle.justification;
  ctx.textBaseline = 'alphabetic';
  return ctx;
}

function fragments(ctx, text, spec, warnings) {
  if (!text.styleRuns && !text.style.tracking && !text.boxBounds) {
    checkFont(spec.name, spec.font, text.text, warnings);
    return text.text.split('\n').map((line, i) => ({ line, x: 0, y: i * text.style.leading, style: text.style }));
  }
  const byFont = new Map();
  let cursor = 0;
  const spans = (text.styleRuns ?? [{ length: text.text.length, style: {} }]).map(run => {
    const value = text.text.slice(cursor, cursor + run.length);
    cursor += run.length;
    const font = run.style.font?.name ?? spec.font;
    if (font) byFont.set(font, (byFont.get(font) ?? '') + value);
    return { value, style: { ...text.style, ...run.style } };
  });
  for (const [font, value] of byFont) checkFont(spec.name, font, value, warnings);
  return layout(ctx, spans, text, spec.name);
}

function render(spec, width, height, warnings, canvas, reserve) {
  const text = describeText(spec);
  let ctx = context(canvas ?? createCanvas(1, 1), text);
  let left = width, top = height, right = 0, bottom = 0;
  const lines = [];
  fragments(ctx, text, spec, warnings).forEach(({ line, x, y, style }) => {
    if (!line.trim()) return;
    ctx.font = canvasFont(style);
    const bounds = lineBounds(ctx, line, x, y, text.transform, style.fontSize);
    lines.push({ line, x, y, style, bounds });
    if (bounds.right <= 0 || bounds.bottom <= 0 || bounds.left >= width || bounds.top >= height) return;
    left = Math.min(left, Math.max(0, bounds.left));
    top = Math.min(top, Math.max(0, bounds.top));
    right = Math.max(right, Math.min(width, bounds.right));
    bottom = Math.max(bottom, Math.min(height, bounds.bottom));
  });
  if (canvas) {
    left = top = 0;
  } else {
    // Keep a transparent pixel for fully clipped text so the bitmap gate can flag it.
    if (right <= left || bottom <= top) {
      left = top = 0;
      right = bottom = 1;
    }
    reserve((right - left) * (bottom - top) * 24);
    canvas = createCanvas(right - left, bottom - top);
    ctx = context(canvas, text, left, top);
  }
  const overflow = { left: 0, right: 0, top: 0, bottom: 0 };
  for (const { line, x, y, style, bounds } of lines) {
    const fill = style.fillColor;
    ctx.font = canvasFont(style);
    ctx.fillStyle = `rgb(${fill.r},${fill.g},${fill.b})`;
    ctx.fillText(line, x, y);
    checkLine(ctx, line, x, y, text.transform, bounds, width, height, overflow);
  }
  const edges = ['left', 'right', 'top', 'bottom']
    .filter((edge) => overflow[edge] > 0)
    .map((edge) => `${edge} ${overflow[edge]}px`);
  if (edges.length)
    warnings.add(`${spec.name}: text clipped${overflow.estimated ? ' (estimated)' : ''}: ${edges.join(', ')}`);
  return { text, canvas, left, top };
}

export function textLayer(spec, canvas, warnings) {
  return render(spec, canvas.width, canvas.height, warnings, canvas).text;
}

export function localText(spec, width, height, warnings, reserve) {
  return render(spec, width, height, warnings, undefined, reserve);
}
