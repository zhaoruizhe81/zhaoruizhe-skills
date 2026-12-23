import { readPsd } from 'ag-psd';
import { describeVectors, pointTolerance } from '../lib/vectors-check.js';
import { typeLayout } from '../lib/type-spans.js';
import { describeAdjustment } from '../lib/adjustment.js';
import { describeFilters } from '../lib/filters.js';
import { bitmap, maskPixels } from './layer-pixels.mjs';
import { organization, documentLayout } from '../lib/organization.js';

export function describeLayer(layer) {
  const { name, text, effects, children, hidden, opacity, blendMode, clipping, placedLayer } = layer;
  // Photopea can store the combined mask in mask and the original in realMask.
  const mask = layer.vectorMask && layer.mask?.fromVectorData ? layer.realMask : layer.mask;
  const styles = {};
  for (const [key, value] of Object.entries(effects ?? {})) {
    if (['scale', 'disabled'].includes(key)) continue;
    styles[key] = [value].flat().map(item => {
      const enabled = item.enabled !== false;
      return { ...item, enabled };
    });
  }
  if (Object.keys(styles).length) {
    styles.disabled = Boolean(effects.disabled);
    styles.scale = effects.scale ?? 1;
  }
  return {
    name, hidden: Boolean(hidden), opacity, blendMode, text: text?.text, styles, clipping: !!clipping,
    fillOpacity: layer.fillOpacity ?? 1, adjustment: describeAdjustment(layer), filters: describeFilters(layer),
    ...describeVectors(layer),
    ...organization(layer),
    layout: typeLayout(text),
    ...(text?.warp?.style && text.warp.style !== 'none' && { warp: text.warp }),
    // Photopea adds an empty textRange [-1, -1] to ordinary text when re-saving.
    ...(text?.textPath?.bezierCurve?.controlPoints?.length && { textPath: text.textPath }),
    smartObject: placedLayer ? { width: placedLayer.width, height: placedLayer.height, transform: placedLayer.transform } : null,
    mask: mask ? { disabled: Boolean(mask.disabled), density: mask.userMaskDensity ?? 1, feather: mask.userMaskFeather ?? 0,
      ...(layer.rawData && maskPixels(layer, mask)) } : null,
    ...(!children && !text && !placedLayer && !layer.adjustment && !layer.vectorFill && layer.rawData && bitmap(layer)),
    children: children?.map(describeLayer),
  };
}

const metadataOnly = { skipLayerImageData: true, skipCompositeImageData: true, skipThumbnail: true };

function embeddedTree(data) {
  if (data.length < 26 || Buffer.from(data.buffer, data.byteOffset, 4).toString() !== '8BPS') return;
  const doc = readPsd(data, { ...metadataOnly, skipLinkedFilesData: true });
  const describe = l => ({ name: l.name, text: l.text?.text, children: l.children?.map(describe),
    smart: !!l.placedLayer, vector: !!l.vectorFill, adjustment: l.adjustment?.type });
  return doc.children?.map(describe);
}

export function structure(bytes) {
  const doc = readPsd(bytes, { useRawData: true,
    skipCompositeImageData: true, skipThumbnail: true });
  const { width, height, children, imageResources, linkedFiles } = doc;
  if (!children?.length) throw Error('missing layers');
  const typography = [];
  const embedded = new Map(linkedFiles?.filter(f => f.data?.length).map(f => [f.id, f.data]));
  const layers = children.map(describeLayer);
  const sources = new Map();
  function checkPlacement(nodes, summaries) {
    nodes.forEach(({ name, placedLayer, children, left, top, right, bottom, text }, i) => {
      if (placedLayer && !embedded.has(placedLayer.id)) throw Error(`${name}: missing embedded smart object data`);
      if (placedLayer) {
        if (!sources.has(placedLayer.id)) {
          sources.set(placedLayer.id, sources.size);
          summaries[i].smartObject.embeddedLayers = embeddedTree(embedded.get(placedLayer.id));
        }
        summaries[i].smartObject.source = sources.get(placedLayer.id);
      }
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
        transform: text.transform, bounds: [left, top, right, bottom], ink: bitmap(layers[i]) });
    });
  }
  collect(children, []);
  const r = imageResources?.resolutionInfo;
  const resolution = r && { horizontal: r.horizontalResolution, vertical: r.verticalResolution,
    horizontalUnit: r.horizontalResolutionUnit, verticalUnit: r.verticalResolutionUnit };
  return { width, height, ...(resolution && { resolution }), ...documentLayout(doc), layers, typography };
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
      const point = /\.vectorMask\.paths\[\d+\]\.knots\[\d+\]\.points\[(\d)\]$/.exec(path);
      const tolerance = point ? pointTolerance(Number(point[1]), expected)
        : /\.(opacity|fillOpacity|density)$/.test(path) ? 1 / 255 : /\.color\.[rgb]$/.test(path) ? 0.5 : 1e-6;
      if (Math.abs(a - b) <= tolerance + 1e-12) return;
    }
    if (a && b && typeof a === 'object' && typeof b === 'object' && Array.isArray(a) === Array.isArray(b)) {
      for (const key of new Set([...Object.keys(a), ...Object.keys(b)])) {
        if (path === 'document' && key === 'typography') continue;
        // Photopea adds its own default to files without a resolution resource.
        if (path === 'document' && key === 'resolution' && !a.resolution) continue;
        // An editor may wrap a PNG/JPEG in a new child document. Existing trees must survive.
        if (key === 'embeddedLayers' && !a.embeddedLayers) continue;
        // Photopea adds an inactive stroke to fill-only shapes on save.
        if (key === 'vectorStroke' && a.vectorFill && !a.vectorStroke &&
            b.vectorStroke?.strokeEnabled === false && b.vectorStroke.fillEnabled === true) continue;
        compare(a[key], b[key], Array.isArray(a) ? `${path}[${key}]` : `${path}.${key}`);
      }
      return;
    }
    errors.push(`${path}: expected ${JSON.stringify(a)}, got ${JSON.stringify(b)}`);
  }
  compare(expected, actual, 'document');
  return errors;
}
