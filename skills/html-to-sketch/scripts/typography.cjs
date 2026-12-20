const { converter } = require("culori");
const { AttributedString, Text } = require("sketch-constructor");

const rgb = converter("rgb");
const segmenter = new Intl.Segmenter(undefined, { granularity: "grapheme" });
const cjk = /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Hangul}]/u;

function color(cssString, opacity = 1) {
  if (!Number.isFinite(opacity) || opacity < 0 || opacity > 1) {
    throw new RangeError(`Invalid opacity: ${opacity} (expected 0..1)`);
  }
  const css = typeof cssString === "string" ? cssString.trim().toLowerCase() : "";
  // Culori also accepts bare hex (e.g. "bad") and unterminated functions.
  const invalid = cause => new TypeError(`Invalid CSS color: ${cssString}`, { cause });
  if (/^[a-f\d]+$/.test(css) || (css.includes("(") && !css.endsWith(")"))) throw invalid();
  let value;
  try {
    value = rgb(css);
  } catch (cause) {
    throw invalid(cause);
  }
  if (!value) throw invalid();
  const alpha = (value.alpha ?? 1) * opacity;
  const components = [value.r ?? 0, value.g ?? 0, value.b ?? 0];
  if (![...components, alpha].every(Number.isFinite)) throw invalid();
  const channels = components
    .map(v => Math.round(Math.min(1, Math.max(0, v)) * 255))
    .join(", ");
  // formatRgb rounds alpha to two decimals. Preserve small composite opacities.
  return alpha === 1 ? `rgb(${channels})` : `rgba(${channels}, ${alpha.toFixed(10)})`;
}

// Common faces without a style suffix are ambiguous with legacy family prefixes.
function fixedFace(name) {
  return name.includes("-") || /^(?:SimSun|STSong|KaiTi|STKaiti|Monaco|Helvetica|HelveticaNeue|Georgia|.*MT)$/.test(name);
}

function cjkFont(prefix, weight) {
  if (/^PingFang ?(SC|TC|HK)$/.test(prefix)) {
    const faces = ["Ultralight", "Thin", "Light", "Regular", "Medium", "Semibold"];
    const index = Math.max(0, Math.min(5, Math.round(weight / 100) - 1));
    return `${prefix.replace(" ", "")}-${faces[index]}`;
  }
  if (/^(?:Songti ?SC|STSongti-SC)$/.test(prefix)) {
    const face = weight >= 800 ? "Black" : weight >= 600 ? "Bold" : weight < 400 ? "Light" : "Regular";
    return `STSongti-SC-${face}`;
  }
  // A supplied face is fixed. Legacy family prefixes still select by weight.
  if (fixedFace(prefix)) return prefix;
  const face = weight >= 800 ? "Heavy" : weight >= 600 ? "Semibold" : weight >= 500 ? "Medium" : "Regular";
  return `${prefix}-${face}`;
}

function latinFont(family, weight, italic) {
  const bold = weight >= 600;
  const variant = (bold ? "Bold" : "") + (italic ? "Italic" : "");
  switch (family) {
    case "arial":
    case "times new roman":
    case "times":
    case "serif":
    case "courier new": {
      const base = family === "arial" ? "Arial" :
        family === "courier new" ? "CourierNewPS" : "TimesNewRomanPS";
      return base + (variant ? `-${variant}` : "") + "MT";
    }
    case "georgia":
      return variant ? `Georgia-${variant}` : "Georgia";
    case "helvetica neue": {
      const face = bold ? "Bold" : weight >= 500 ? "Medium" : weight <= 300 ? "Light" : "";
      const style = face + (italic ? "Italic" : "");
      return style ? `HelveticaNeue-${style}` : "HelveticaNeue";
    }
    default: {
      const style = (bold ? "Bold" : "") + (italic ? "Oblique" : "");
      return style ? `Helvetica-${style}` : "Helvetica";
    }
  }
}

function mapFont(item, fonts = {}) {
  const weight = item.fw === "bold" ? 700 : Number.parseFloat(item.fw) || 400;
  const stack = String(item.ff || "").toLowerCase();
  const family = stack.split(",")[0].trim().replace(/["']/g, "");
  if (/mono|menlo|courier|consolas|\bcode\b/.test(stack)) {
    if (!fonts.mono && family === "courier new") return latinFont(family, weight, item.italic);
    const prefix = fonts.mono || "Menlo";
    if (fixedFace(prefix)) return prefix;
    const face = (weight >= 600 ? "Bold" : "") + (item.italic ? "Italic" : "");
    return `${prefix}-${face || "Regular"}`;
  }
  const song = /songti|stsong|simsun|宋体|宋體|serif sc|思源宋/.test(family);
  if (cjk.test(item.t) || song || /pingfang|苹方|蘋方/.test(family) || (!family && !item.italic)) {
    return cjkFont(fonts.cjk || (song || family === "serif" ? "SongtiSC" : "PingFangSC"), weight);
  }
  return latinFont(family, weight, item.italic);
}

function isMultiline(item, size, lineHeight) {
  if (item.blockFrame || /[\r\n\u2028\u2029]/.test(item.t)) return true;
  if (item.lines >= 1) return item.lines > 1;
  // A Range spans the ink box of one line plus the advances between lines.
  return item.h > size * 1.2 + (lineHeight || size * 1.2) / 2;
}

function alignment(item, split) {
  if (item.vertical) return "center";
  if (split) return "left";
  if (item.ta === "end") return item.direction === "rtl" ? "left" : "right";
  if (item.ta === "start" && item.direction === "rtl") return "right";
  return ["center", "right", "justify"].includes(item.ta) ? item.ta : "left";
}

function headingGlyphs(item, cfg, size, height) {
  if (size < (cfg.splitMinSize ?? 28) || !cjk.test(item.t)) return null;
  const chars = [];
  for (const { segment } of segmenter.segment(item.t)) {
    if (chars.length >= (cfg.splitMaxChars ?? 6) || !cjk.test(segment)) return null;
    chars.push(segment);
  }
  if (chars.length < 2) return null;

  const { glyphs } = item;
  const measured = (g, i) => g?.t === chars[i] && g.w > 0 && g.h > 0 &&
    [g.x, g.y, g.w, g.h].every(Number.isFinite);
  if (Array.isArray(glyphs) && glyphs.length === chars.length && glyphs.every(measured)) return glyphs;

  const advance = Number(item.w) / chars.length || size;
  return chars.map((t, i) => ({
    t, x: (Number(item.x) || 0) + i * advance, y: Number(item.y) || 0,
    w: advance + 2, h: height,
  }));
}

function makeLayer(name, string, frame, style, multiline) {
  const attributedString = new AttributedString({ string, ...style });
  const layer = new Text({ name, frame, attributedString });
  // Text rebuilds TextStyle with defaults. Both importer paths need the same run.
  const run = attributedString.attributes[0].attributes;
  run.kerning = style.kerning;
  layer.style.textStyle.encodedAttributes = { ...run };
  layer.textBehaviour = multiline ? 1 : 0;
  return layer;
}

function textLayers(item, cfg = {}) {
  const string = String(item.t ?? "");
  if (!string.trim()) return [];
  const name = String(item.cls || "")
    .replace(/\s+/g, "_")
    .replace(/[^\w\u4e00-\u9fa5.-]/g, "")
    .slice(0, 36) || "text";
  const size = Number(item.fs) || 16;
  const lineHeight = Number.parseFloat(item.lh) || undefined;
  const multiline = !item.vertical && isMultiline(item, size, lineHeight);
  const height = item.vertical ? Number(item.h) || size : Math.max((Number(item.h) || 0) + 2, size * 1.3);
  const glyphs = !item.vertical && !multiline && headingGlyphs(item, cfg, size, height);
  const style = {
    fontName: mapFont(item, cfg.font),
    fontSize: size,
    color: color(item.color === undefined ? "#ffffff" : item.color, item.opacity),
    lineHeight,
    underline: item.underline,
    strikethrough: item.strikethrough,
    verticalAlignment: "top",
    alignment: alignment(item, glyphs),
    kerning: item.vertical || glyphs ? 0 : Number.parseFloat(item.ls) || 0,
  };
  if (glyphs) {
    return glyphs.map(({ t, x, y, w, h }, i) =>
      makeLayer(`${name}_${i}`, t, { x, y, width: w, height: h }, style, false)
    );
  }
  // Padding changes the anchor of centered/right-aligned runs and block wrapping.
  // Sketch's paragraph schema has no firstLineHeadIndent. Keep the whole block at x.
  const exactWidth = item.vertical || item.blockFrame || style.alignment === "right" || style.alignment === "center";
  const measuredWidth = Number(item.w) || 0;
  const frame = {
    x: Number(item.x) || 0, y: Number(item.y) || 0,
    width: exactWidth ? measuredWidth || size : Math.max(measuredWidth + 4, size),
    height,
  };
  return [makeLayer(name, string, frame, style, multiline)];
}

module.exports = { textLayers, color };
