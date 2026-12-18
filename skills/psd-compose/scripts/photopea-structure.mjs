import { readPsd } from 'ag-psd';

export function describeLayer({ name, text, effects, children, mask, hidden, opacity, blendMode, clipping, placedLayer }) {
  const styles = {};
  for (const [key, value] of Object.entries(effects ?? {})) {
    if (['scale', 'disabled'].includes(key)) continue;
    styles[key] = [value].flat().map(item => {
      const enabled = item.enabled !== false;
      if (!['stroke', 'dropShadow'].includes(key)) return { enabled };
      return { ...item, enabled };
    });
  }
  if (Object.keys(styles).length) {
    styles.disabled = Boolean(effects.disabled);
    styles.scale = effects.scale ?? 1;
  }
  return {
    name, hidden: Boolean(hidden), opacity, blendMode, text: text?.text, styles, clipping: !!clipping,
    smartObject: placedLayer ? { width: placedLayer.width, height: placedLayer.height, transform: placedLayer.transform } : null,
    mask: mask ? { disabled: Boolean(mask.disabled) } : null,
    children: children?.map(describeLayer),
  };
}

export function structure(bytes) {
  const { width, height, children, imageResources, linkedFiles } = readPsd(bytes, {
    skipLayerImageData: true, skipCompositeImageData: true, skipThumbnail: true,
  });
  if (!children?.length) throw Error('missing layers');
  const typography = [];
  const embedded = new Set(linkedFiles?.filter(f => f.data?.length).map(f => f.id));
  const layers = children.map(describeLayer);
  function checkPlacement(nodes, summaries) {
    nodes.forEach(({ name, placedLayer, children, left, top, right, bottom, text }, i) => {
      if (placedLayer && !embedded.has(placedLayer.id)) throw Error(`${name}: missing embedded smart object data`);
      if (children) checkPlacement(children, summaries[i].children);
      else if (!text && (left < 0 || top < 0 || right > width || bottom > height))
        summaries[i].outsideBounds = [left, top, right, bottom];
    });
  }
  checkPlacement(children, layers);
  function collect(layers, path) {
    layers.forEach(({ name, children, text, left, top, right, bottom }, i) => {
      const indices = [...path, layers.length - 1 - i]; // Photopea lists the top layer first.
      if (children) collect(children, indices);
      if (text) typography.push({ name, indices, text: text.text, font: text.style?.font?.name,
        runs: text.styleRuns?.map(r => ({ length: r.length, font: r.style.font?.name })),
        transform: text.transform, bounds: [left, top, right, bottom] });
    });
  }
  collect(children, []);
  const r = imageResources?.resolutionInfo;
  const resolution = r && { horizontal: r.horizontalResolution, vertical: r.verticalResolution,
    horizontalUnit: r.horizontalResolutionUnit, verticalUnit: r.verticalResolutionUnit };
  return { width, height, ...(resolution && { resolution }), layers, typography };
}

// PSD run lengths count UTF-16 units. Merge adjacent runs split only by non-font styling.
function fontSpans(layer) {
  const spans = [];
  let offset = 0;
  function append(length, font) {
    const end = Math.min(layer.text.length, offset + length);
    if (end <= offset) return;
    if (spans.length && spans.at(-1).font === font) spans.at(-1).end = end;
    else spans.push({ end, font });
    offset = end;
  }
  for (const run of layer.runs ?? []) append(run.length, run.font ?? layer.font);
  append(layer.text.length - offset, layer.font);
  return spans;
}

export function fontWarnings(input, output) {
  const originals = new Map(input.map(layer => [layer.indices.join('.'), layer]));
  const warnings = [];
  for (const layer of output) {
    const original = originals.get(layer.indices.join('.'));
    if (!original) continue;
    const before = fontSpans(original), after = fontSpans(layer);
    // Editing a run can shift every following boundary without replacing any font.
    const alignRuns = original.text !== layer.text && before.length === after.length;
    let i = 0, j = 0, offset = 0;
    const changes = new Map();
    for (const char of layer.text) {
      while (offset >= after[j].end) j++;
      while (i + 1 < before.length && offset >= before[i].end) i++;
      const from = before[alignRuns ? j : i]?.font ?? original.font ?? null;
      const to = after[j].font ?? null;
      offset += char.length;
      if (from === to || /\s/u.test(char)) continue;
      const key = JSON.stringify([from, to]);
      if (!changes.has(key)) changes.set(key, { from, to, chars: new Set() });
      changes.get(key).chars.add(char);
    }
    for (const { from, to, chars } of changes.values()) {
      warnings.push({ layer: layer.name, indices: layer.indices, characters: [...chars].join(''),
        from, to, status: '待验' });
    }
  }
  return warnings;
}

export function differences(expected, actual) {
  const errors = [];
  function compare(a, b, path) {
    if (a === b) return;
    if (typeof a === 'number' && typeof b === 'number') {
      const tolerance = path.endsWith('.opacity') ? 1 / 255 : /\.color\.[rgb]$/.test(path) ? 0.5 : 1e-6;
      if (Math.abs(a - b) <= tolerance + 1e-12) return;
    }
    if (a && b && typeof a === 'object' && typeof b === 'object' && Array.isArray(a) === Array.isArray(b)) {
      for (const key of new Set([...Object.keys(a), ...Object.keys(b)])) {
        if (path === 'document' && key === 'typography') continue;
        // Photopea adds its own default to files without a resolution resource.
        if (path === 'document' && key === 'resolution' && !a.resolution) continue;
        compare(a[key], b[key], Array.isArray(a) ? `${path}[${key}]` : `${path}.${key}`);
      }
      return;
    }
    errors.push(`${path}: expected ${JSON.stringify(a)}, got ${JSON.stringify(b)}`);
  }
  compare(expected, actual, 'document');
  return errors;
}
