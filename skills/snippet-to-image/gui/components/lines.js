"use strict";

// All positions are physical pixels. Rows carry absolute column ranges so a
// caller can render a slice without measuring the rest of the document again.
window.buildLines = async (host, block) => {
  const {width, height, padding, fontSize, cellWidth, lineHeight, ascent, gutter,
    rows, styles, thickness} = block;
  if (![width, height].every(n => Number.isSafeInteger(n) && n > 0) ||
      !(width * height <= block.maxPixels)) {
    throw new Error("image too large. Reduce --scale or paginate");
  }
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  canvas.style.display = "block";
  const ctx = canvas.getContext("2d", {alpha: false, willReadFrequently: true});
  ctx.direction = "ltr";
  ctx.textAlign = "left";
  ctx.fontKerning = "none";
  // Optional programming ligatures must not depend on token boundaries.
  ctx.textRendering = "optimizeSpeed";
  ctx.fillStyle = block.background;
  ctx.fillRect(0, 0, width, height);

  const families = `${JSON.stringify(block.font)}, Menlo, "DejaVu Sans Mono", Consolas, ` +
    '"Sarasa Mono SC", "Noto Sans Mono CJK SC", "Source Han Mono SC", "PingFang SC", monospace';
  const emoji = '"Apple Color Emoji", "Segoe UI Emoji", "Noto Color Emoji", ' + families;
  const faces = new Map();
  function face(font) {
    if (!faces.has(font)) {
      ctx.font = font;
      const mono = ["0", "i", "W"].every(c => Math.abs(ctx.measureText(c).width - cellWidth) < 1e-5);
      faces.set(font, {font, mono, glyphs: new Map()});
    }
    return faces.get(font);
  }
  const normal = face(`${fontSize}px ${families}`);
  const color = face(`${fontSize}px ${emoji}`);
  const fonts = styles.map(style => face(`${style.italic ? "italic " : ""}` +
    `${style.bold ? "bold " : ""}${fontSize}px ${families}`));
  let active;
  function select(font) {
    if (font !== active) {
      ctx.font = font.font;
      active = font;
    }
  }

  function glyph(font, text, x, baseline, span) {
    if (text === " ") return;
    let m = font.glyphs.get(text);
    if (!m) {
      m = ctx.measureText(text);
      if (font.glyphs.size >= 4096) font.glyphs.clear();
      font.glyphs.set(text, m);
    }
    if (font === color) {
      // Bitmap emoji often extend beyond the reported advance on both sides.
      const inkWidth = m.actualBoundingBoxLeft + m.actualBoundingBoxRight;
      const inkHeight = m.actualBoundingBoxAscent + m.actualBoundingBoxDescent;
      const ratio = Math.min(1, Math.max(1, span - 1) / inkWidth, fontSize / inkHeight);
      ctx.save();
      ctx.translate(x + span / 2, baseline - fontSize * .35);
      ctx.scale(ratio, ratio);
      ctx.fillText(text, (m.actualBoundingBoxLeft - m.actualBoundingBoxRight) / 2,
        (m.actualBoundingBoxAscent - m.actualBoundingBoxDescent) / 2);
      ctx.restore();
    } else {
      ctx.fillText(text, x + Math.max(0, (span - m.width) / 2), baseline, span);
    }
  }

  function ink(text, font, x, baseline, columns) {
    const ascii = !/[^\x20-\x7e]/.test(text);
    // Only runs of single UTF-16 wide letters have two columns per code unit.
    const wide = !ascii && text.length > 1 && columns === 2 * text.length;
    if (!ascii && !wide) {
      // The producer already joined combining marks and ZWJ sequences, even
      // those spanning ANSI style changes. Never split these into code units.
      if (!text.includes("\ufe0e") && /[\p{Emoji_Presentation}\ufe0f\u20e3]/u.test(text)) font = color;
      select(font);
      glyph(font, text, x, baseline, columns * cellWidth);
      return;
    }
    select(font);
    if (wide ? Math.abs(ctx.measureText(text).width - columns * cellWidth) < .01 : font.mono) {
      ctx.fillText(text, x, baseline);
    } else {
      // Pin every column when an installed face has proportional advances or
      // subpixel rounding would accumulate across a long run.
      const step = wide ? 2 * cellWidth : cellWidth;
      for (let i = 0; i < text.length; i++) {
        glyph(font, text[i], x + i * step, baseline, step);
      }
    }
  }

  const origin = padding + gutter;
  const edge = col => origin + Math.round(col * cellWidth);
  if (styles.some(style => style.bg)) {
    // All fills precede the ink so the next background cannot erase overhangs.
    rows.forEach(({runs}, i) => {
      for (const [start, end, id] of runs) {
        if (!styles[id].bg) continue;
        ctx.fillStyle = styles[id].bg;
        ctx.fillRect(edge(start), padding + i * lineHeight, edge(end) - edge(start), lineHeight);
      }
    });
  }
  rows.forEach(({number, runs}, i) => {
    const baseline = padding + i * lineHeight + ascent;
    if (number) {
      ctx.fillStyle = block.lineColor;
      ink(number, normal, padding, baseline, number.length);
    }
    for (const [start, end, id, text] of runs) {
      const style = styles[id];
      ctx.fillStyle = style.fg;
      ink(text, fonts[id], origin + start * cellWidth, baseline, end - start);
      if (style.underline) {
        ctx.fillRect(edge(start), baseline + thickness, edge(end) - edge(start), thickness);
      }
      if (style.strike) {
        ctx.fillRect(edge(start), baseline - Math.round(fontSize * .3), edge(end) - edge(start), thickness);
      }
    }
  });
  host.replaceChildren(canvas);
};
