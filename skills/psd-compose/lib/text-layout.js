const graphemes = new Intl.Segmenter('und', { granularity: 'grapheme' });
const words = new Intl.Segmenter('und', { granularity: 'word' });
const runKeys = ['start', 'length', 'font', 'fontSize', 'fill', 'tracking', 'baselineShift'];

function fields(value, allowed, path) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw Error(`${path}: expected object`);
  for (const key of Object.keys(value)) {
    if (!allowed.includes(key)) throw Error(`${path}.${key}: unknown field`);
  }
}

export function styleFor({ font, fontSize, fill, tracking, baselineShift }, path) {
  const style = {};
  if (font !== undefined) {
    if (typeof font !== 'string' || !font.trim()) throw Error(`${path}.font: expected font name`);
    style.font = { name: font };
  }
  if (fontSize !== undefined) {
    if (!Number.isFinite(fontSize) || fontSize <= 0) throw Error(`${path}.fontSize: expected positive size`);
    style.fontSize = fontSize;
  }
  if (fill !== undefined) {
    if (!fill || ![fill.r, fill.g, fill.b].every(v => Number.isInteger(v) && v >= 0 && v <= 255) || fill.a !== undefined)
      throw Error(`${path}.fill: use RGB and set layer opacity separately`);
    fields(fill, ['r', 'g', 'b'], `${path}.fill`);
    style.fillColor = fill;
  }
  if (tracking !== undefined) {
    if (!Number.isFinite(tracking)) throw Error(`${path}.tracking: expected finite number`);
    style.tracking = tracking;
  }
  if (baselineShift !== undefined) {
    if (!Number.isFinite(baselineShift)) throw Error(`${path}.baselineShift: expected finite number`);
    style.baselineShift = baselineShift;
  }
  return style;
}

export function nativeRuns(text, runs, name) {
  if (!Array.isArray(runs) || !runs.length) throw Error(`${name}.runs: expected nonempty array`);
  const boundaries = new Set([text.length]);
  for (const { index } of graphemes.segment(text)) boundaries.add(index);
  const result = [];
  let cursor = 0;
  for (const [i, run] of runs.entries()) {
    const path = `${name}.runs[${i}]`;
    fields(run, runKeys, path);
    const { start, length } = run;
    if (!Number.isInteger(start) || !Number.isInteger(length) || length <= 0 || start < 0 || start + length > text.length)
      throw Error(`${path}: invalid start or length`);
    if (start < cursor) throw Error(`${path}: overlapping or unsorted runs`);
    if (!boundaries.has(start) || !boundaries.has(start + length)) throw Error(`${path}: splits a grapheme`);
    if (start > cursor) result.push({ length: start - cursor, style: {} });
    result.push({ length, style: styleFor(run, path) });
    cursor = start + length;
  }
  if (cursor < text.length) result.push({ length: text.length - cursor, style: {} });
  return result;
}

export function boxBounds(box, name) {
  fields(box, ['width', 'height'], `${name}.box`);
  if (![box.width, box.height].every(v => Number.isFinite(v) && v > 0))
    throw Error(`${name}.box: expected positive width and height`);
  return [0, 0, box.width, box.height];
}

export function canvasFont({ fontSize, font }) {
  return `${fontSize}px ${font ? JSON.stringify(font.name) + ', ' : ''}sans-serif`;
}

// Keep soft line breaks out of the editable string and its UTF-16 run offsets.
export function layout(ctx, spans, text, name) {
  const [, , width, height] = text.boxBounds ?? [0, 0, Infinity, Infinity];
  const align = text.paragraphStyle.justification;
  const anchor = text.boxBounds ? width : 0;
  const placed = [];
  let line = [], advance = 0, baseline = text.boxBounds ? text.style.fontSize : 0, first = true;

  function flush() {
    if (text.boxBounds && first) {
      for (const part of line) baseline = Math.max(baseline, part.ascent + (part.style.baselineShift ?? 0));
    }
    first = false;
    const extent = line.at(-1)?.end ?? 0;
    const offset = (anchor - extent) * (align === 'center' ? 0.5 : align === 'right' ? 1 : 0);
    if (baseline > height) throw Error(`${name}: text box overflow (height ${height}px)`);
    for (const part of line) {
      if (!part.line.trim()) continue;
      part.x += offset;
      part.y = baseline - (part.style.baselineShift ?? 0);
      if (text.boxBounds && (part.y - part.ascent < 0 || part.y + part.descent > height))
        throw Error(`${name}: text box overflow (height ${height}px)`);
      placed.push(part);
    }
    baseline += text.style.leading;
    line = [];
    advance = 0;
  }

  for (const span of spans) {
    const { style } = span;
    ctx.font = canvasFont(style);
    const spacing = (style.tracking ?? 0) * style.fontSize / 1000;
    function append(value, m = ctx.measureText(value)) {
      if (m.width > width) throw Error(`${name}: text box overflow (width ${width}px)`);
      if (advance + m.width > width) {
        if (line.length) flush();
        else advance = 0;
      }
      if (text.boxBounds && advance < 0) throw Error(`${name}: text box overflow (negative tracking)`);
      line.push({ line: value, style, x: advance, end: advance + m.width,
        ascent: m.actualBoundingBoxAscent, descent: m.actualBoundingBoxDescent });
      advance += m.width + spacing;
    }
    for (const [i, paragraph] of span.value.split('\n').entries()) {
      if (i) flush();
      if (!paragraph) continue;
      if (!text.boxBounds) {
        if (!spacing) append(paragraph);
        else for (const { segment } of graphemes.segment(paragraph)) append(segment);
        continue;
      }
      for (const { segment } of words.segment(paragraph)) {
        // Spaces contribute to the next word's position but never force a blank line.
        if (!segment.trim()) {
          advance += ctx.measureText(segment).width + spacing * segment.length;
          continue;
        }
        const metrics = ctx.measureText(segment);
        if (!spacing && metrics.width <= width) {
          append(segment, metrics);
          continue;
        }
        const glyphs = Array.from(graphemes.segment(segment), g => [g.segment, ctx.measureText(g.segment)]);
        const extent = glyphs.reduce((sum, [, m]) => sum + m.width + spacing, -spacing);
        if (line.length && extent <= width && advance + extent > width) flush();
        for (const [value, m] of glyphs) append(value, m);
      }
    }
  }
  flush();
  return placed;
}
