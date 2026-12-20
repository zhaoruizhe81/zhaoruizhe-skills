// Playwright serializes this function into the page. Keep all helpers in scope.
module.exports = function measure({ rootSel = '', hide = false } = {}) {
  const root = rootSel ? document.querySelector(rootSel) : document.body;
  if (!root) throw new Error(`Text root not found: ${rootSel || 'body'}`);

  const texts = [];
  const warnings = new Set();
  const segmenter = new Intl.Segmenter(undefined, { granularity: 'grapheme' });
  const cjk = /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Hangul}]/u;
  const contexts = new WeakMap();
  const viewport = { left: 0, top: 0, right: innerWidth, bottom: innerHeight, opacity: 1, reasons: [] };
  const ranges = [];
  const masks = [];

  // Computed colors have either legacy rgba() or modern slash alpha syntax.
  function visibleColor(color) {
    if (!color || color === 'transparent') return false;
    const alpha = color.match(/(?:\/|^rgba\([^,]+,[^,]+,[^,]+,)\s*([^)]*)\)$/);
    return !alpha || parseFloat(alpha[1]) > 0;
  }

  function clippedColor(cs) {
    if (!cs.backgroundClip.includes('text')) return null;
    const stops = cs.backgroundImage.match(/\b(?:rgba?|hsla?|hwb|(?:ok)?l(?:ab|ch)|color)\([^)]*\)/g);
    return stops?.find(visibleColor) || (visibleColor(cs.backgroundColor) ? cs.backgroundColor : null);
  }

  function transformed(cs) {
    if (cs.rotate !== 'none' && parseFloat(cs.rotate.split(' ').at(-1)) % 360 !== 0) return true;
    if (cs.scale !== 'none' && cs.scale.split(' ').some(value => Number(value) !== 1)) return true;
    if (cs.transform === 'none') return false;
    const matrix = new DOMMatrix(cs.transform);
    matrix.m41 = matrix.m42 = matrix.m43 = 0;
    return !matrix.isIdentity;
  }

  function applyEffects(box, cs) {
    if (cs.clipPath !== 'none') box.reasons.push('clip-path');
    if (cs.clip !== 'auto') box.reasons.push('clip');
    if (transformed(cs)) box.reasons.push('transform (rotate, scale or non-translation)');
    if (cs.mixBlendMode !== 'normal') box.reasons.push('mix-blend-mode');
    if (cs.filter === 'none') return;
    // Chromium normally serializes percentages as unitless fractions.
    const rest = cs.filter.replace(/opacity\(([\d.e+-]+)(%?)\)/gi, (_, value, percent) => {
      box.opacity *= Number(value) / (percent ? 100 : 1);
      return '';
    });
    if (rest.trim()) box.reasons.push('filter other than opacity');
  }

  // The selection boundary is unrelated to the viewport or inherited paint.
  function context(el) {
    if (!el) return viewport;
    if (contexts.has(el)) return contexts.get(el);
    const parent = context(el.parentElement);
    const cs = getComputedStyle(el);
    if (cs.display === 'contents') {
      contexts.set(el, parent);
      return parent;
    }
    const box = {
      ...parent,
      opacity: parent.opacity * Number(cs.opacity),
      clipped: clippedColor(cs) || parent.clipped,
      reasons: [...parent.reasons],
    };
    applyEffects(box, cs);
    if (cs.display === 'none' || cs.contentVisibility === 'hidden' ||
        (cs.contentVisibility === 'auto' && !el.checkVisibility({ contentVisibilityAuto: true }))) {
      box.opacity = 0;
    }
    const paint = /\b(paint|strict|content)\b/.test(cs.contain);
    if (cs.display !== 'inline' && (paint || cs.overflowX !== 'visible' || cs.overflowY !== 'visible')) {
      const rect = el.getBoundingClientRect();
      if (paint || cs.overflowX !== 'visible') {
        box.left = Math.max(box.left, rect.left + parseFloat(cs.borderLeftWidth));
        box.right = Math.min(box.right, rect.right - parseFloat(cs.borderRightWidth));
      }
      if (paint || cs.overflowY !== 'visible') {
        box.top = Math.max(box.top, rect.top + parseFloat(cs.borderTopWidth));
        box.bottom = Math.min(box.bottom, rect.bottom - parseFloat(cs.borderBottomWidth));
      }
    }
    contexts.set(el, box);
    return box;
  }

  function visible(rect, box) {
    return Math.max(rect.left, box.left) < Math.min(rect.right, box.right) &&
      Math.max(rect.top, box.top) < Math.min(rect.bottom, box.bottom);
  }

  function frame({ x, y, width, height }) {
    return { x, y, w: width, h: height };
  }

  function blockFrame(el, cs) {
    const rect = el.getBoundingClientRect();
    const left = parseFloat(cs.borderLeftWidth) + parseFloat(cs.paddingLeft);
    const right = parseFloat(cs.borderRightWidth) + parseFloat(cs.paddingRight);
    const w = rect.width - left - right;
    if (w <= 0) return;
    const block = { x: rect.left + left, w, blockFrame: true };
    // Give CSS math functions a definite percentage basis before conversion.
    const indent = cs.textIndent.replace(/(-?[\d.]+(?:e[+-]?\d+)?)%/gi, (_, n) => `${n * w / 100}px`);
    try {
      const px = CSSNumericValue.parse(indent).to('px').value;
      if (Number.isFinite(px)) block.firstLineHeadIndent = px;
      else block.indentUnresolved = true;
    } catch {
      block.indentUnresolved = true;
    }
    return block;
  }

  function rendered(node, cs, start, end, select) {
    const el = node.parentElement;
    // innerText lets Chrome apply language-specific casing, preserved breaks,
    // and whitespace collapse without turning soft wraps into hard breaks.
    if (!start && end === node.length && el.childNodes.length === 1) return el.innerText;
    let t = node.data.slice(start, end);
    if (cs.whiteSpaceCollapse === 'collapse' || cs.whiteSpaceCollapse === 'preserve-breaks') {
      const spaces = cs.whiteSpaceCollapse === 'collapse' ? /[\t\n\r ]+/g : /[\t ]+/g;
      t = t.replace(spaces, (space, i) => {
        // At inline boundaries Chrome may have already painted the space
        // with a sibling's font or discarded it at a line break.
        if (!i || i + space.length === end - start) {
          if (!select(start + i, start + i + space.length).width) return '';
        }
        return ' ';
      });
      if (cs.whiteSpaceCollapse === 'preserve-breaks') t = t.replace(/ *\n */g, '\n');
    }
    if (cs.textTransform.includes('uppercase')) return t.toUpperCase();
    if (cs.textTransform.includes('lowercase')) return t.toLowerCase();
    if (cs.textTransform.includes('capitalize')) {
      return t.replace(/(^|[^\p{L}\p{N}])\p{L}/gu, (part, i) => {
        if (!i && start && /[\p{L}\p{N}]$/u.test(node.data.slice(0, start))) return part;
        return part.toUpperCase();
      });
    }
    return t;
  }

  function measureNode(node) {
    const el = node.parentElement;
    if (!node.data.trim() || !(el instanceof HTMLElement) ||
        el.closest('script,style,noscript,template,svg,math,canvas,select,textarea,datalist')) return;
    const box = context(el);
    const cs = getComputedStyle(el);
    if (!box.opacity || cs.visibility !== 'visible' || !parseFloat(cs.fontSize)) return;
    const fill = cs.webkitTextFillColor || cs.color;
    const color = visibleColor(fill) ? fill : box.clipped;
    if (!color) return;

    const range = document.createRange();
    range.selectNodeContents(node);
    const rects = Array.from(range.getClientRects());
    if (!rects.some(rect => visible(rect, box))) return;
    const reasons = [...box.reasons];
    if (/Material\s*(Icons|Symbols)|Font\s*Awesome/i.test(cs.fontFamily)) {
      reasons.push('icon font (Material Icons/Symbols or Font Awesome)');
    }
    if (/^[\p{Co}\s]+$/u.test(node.data)) reasons.push('private-use characters (PUA)');
    if (reasons.length) {
      for (const reason of reasons) warnings.add(reason);
      return;
    }
    const vertical = /^(vertical|sideways)/.test(cs.writingMode);
    // Unlike text-decoration-line, this includes decorations propagated from
    // ancestors and stops them at atomic inline boxes, as Chrome paints them.
    const decorations = cs.webkitTextDecorationsInEffect || cs.textDecorationLine;
    const style = {
      fs: parseFloat(cs.fontSize), fw: cs.fontWeight, ff: cs.fontFamily,
      color, opacity: box.opacity, italic: /^(italic|oblique)/.test(cs.fontStyle),
      underline: decorations.includes('underline'), strikethrough: decorations.includes('line-through'),
      ls: cs.letterSpacing, lh: cs.lineHeight, ta: cs.textAlign, direction: cs.direction,
      writing: cs.writingMode, cls: el.className || el.localName, vertical,
    };

    function select(start, end) {
      range.setStart(node, start);
      range.setEnd(node, end);
      return range.getBoundingClientRect();
    }

    function horizontal(start, end) {
      const t = rendered(node, cs, start, end, select);
      if (!t.trim()) return;
      const bounds = select(start, end);
      // Bidirectional runs and preserved spaces can yield several boxes per line.
      const lines = new Set(Array.from(range.getClientRects(), rect => rect.top)).size;
      const item = { ...style, t, ...frame(bounds), lines: Math.max(lines, t.split('\n').length) };
      if (item.lines > 1 && start === 0 && end === node.length && el.childNodes.length === 1 &&
          ['block', 'flow-root', 'inline-block'].includes(cs.display) && cs.columnCount === 'auto' && cs.columnWidth === 'auto') {
        Object.assign(item, blockFrame(el, cs));
      }
      if (item.lines === 1 && cjk.test(t) && t.length <= 64) {
        const glyphs = [];
        for (const { index, segment } of segmenter.segment(node.data.slice(start, end))) {
          if (!segment.trim()) continue;
          if (!cjk.test(segment)) break;
          const rect = select(start + index, start + index + segment.length);
          glyphs.push({ t: segment, ...frame(rect) });
        }
        if (glyphs.length > 1 && glyphs.map(g => g.t).join('') === t) item.glyphs = glyphs;
      }
      texts.push(item);
    }

    const before = texts.length;
    const partial = rects.some(r => r.width && r.height &&
      (r.left < box.left || r.top < box.top || r.right > box.right || r.bottom > box.bottom));
    if (!vertical && !partial) {
      horizontal(0, node.length);
    } else {
      // Only split a paragraph when clipping hides part of its actual content.
      let start = null;
      let end = 0;
      for (const { index, segment } of segmenter.segment(node.data)) {
        if (!segment.trim()) continue;
        const next = index + segment.length;
        const rect = select(index, next);
        if (!visible(rect, box)) {
          if (start !== null) horizontal(start, end);
          start = null;
        } else if (vertical) {
          texts.push({ ...style, t: rendered(node, cs, index, next, select), ...frame(rect), lines: 1 });
        } else {
          start ??= index;
          end = next;
        }
      }
      if (start !== null) horizontal(start, end);
    }
    if (!hide || texts.length === before) return;
    if (box.clipped || cs.textShadow !== 'none' || cs.textEmphasisStyle !== 'none') {
      masks.push(node);
    } else {
      range.selectNodeContents(node);
      ranges.push(range);
    }
  }

  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) measureNode(node);

  // Paint only after collecting geometry. Highlights leave currentColor,
  // inherited styles, generated content and child element selectors untouched.
  if (ranges.length) {
    let id = 0;
    while (CSS.highlights.has(`h2s${id}`)) id++;
    const name = `h2s${id}`;
    const highlight = new Highlight();
    for (const range of ranges) highlight.add(range);
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(`::highlight(${name}) { color: transparent !important;
      -webkit-text-fill-color: transparent !important; -webkit-text-stroke-color: transparent !important;
      text-decoration-color: transparent !important; }`);
    document.adoptedStyleSheets.push(sheet);
    CSS.highlights.set(name, highlight);
  }
  // Chrome paints the original shadow and background-clip mask underneath
  // highlights. Hide just that text node without creating a layout box.
  for (const node of masks) {
    const mask = document.createElement('h2s-mask');
    mask.style.cssText = 'all: unset !important; display: contents !important; visibility: hidden !important';
    node.replaceWith(mask);
    mask.append(node);
  }
  return { texts, scrollX, scrollY, warnings: [...warnings] };
};
