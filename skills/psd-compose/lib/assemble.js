import { createCanvas } from '@napi-rs/canvas';
import { preflight } from './preflight.js';
import { checkImage } from './visibility.js';
import { localText } from './typography.js';
import { localShape } from './shape.js';
import { transformLayer } from './transform.js';
import { paths, outline } from './paths.js';
import { initializeCanvas, writePsdBuffer, readPsd } from 'ag-psd';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { verifyLayers, verifyEmbedded, verifyFilterMasks, verifyLayout } from './gate.js';
import { guides, organize, clipBoard } from './organization.js';
import { normalizeEffects, applyAppearance } from './appearance.js';
import { applyAdjustment } from './adjustment.js';
import { applyFilters } from './filters.js';
import { compositor } from './clipping.js';
import { loadMask, placeImage } from './placement.js';
import { publish } from './publish.js';

const scratch = createCanvas(1, 1).getContext('2d');
initializeCanvas(createCanvas, (w, h) => scratch.createImageData(w, h));
const modes = new Set(
  'normal darken multiply color-burn lighten screen color-dodge overlay soft-light hard-light difference exclusion hue saturation color luminosity'.split(
    ' ',
  ),
);
const fields = {
  adjustment: ['adjustment'],
  fill: ['fill'],
  shape: ['shape', 'paths', 'path', 'left', 'top', 'width', 'height', 'radius', 'x2', 'y2', 'fillRule', 'fill', 'stroke'],
  image: ['src', 'fit', 'left', 'top', 'preserveOutside', 'smartObject', 'rotate', 'quad', 'instance', 'filters'],
  group: ['layers'],
  artboard: ['left', 'top', 'width', 'height', 'layers'],
  text: ['text', 'fontSize', 'font', 'fill', 'rotate', 'lineHeight', 'align', 'left', 'top', 'box', 'tracking', 'runs'],
};

function applyVectorMask(spec, layer, pixels, x, y, reserve) {
  if (!spec || typeof spec !== 'object' || Array.isArray(spec)) throw Error('expected vectorMask object');
  const { disabled = false, ...geometry } = spec;
  if (typeof disabled !== 'boolean') throw Error('vectorMask.disabled must be boolean');
  const curves = paths(geometry);
  if (curves.some(p => p.open)) throw Error('vectorMask requires closed contours');
  layer.vectorMask = { paths: curves, disable: disabled };
  if (disabled) return pixels;
  // PSD keeps the original pixels. Apply the document-space path only to the composite.
  reserve(pixels.width * pixels.height * 4);
  const ctx = createCanvas(pixels.width, pixels.height).getContext('2d');
  ctx.translate(-x, -y);
  const clip = outline(curves);
  ctx.clip(clip, clip.getFillTypeString());
  ctx.drawImage(pixels, x, y);
  return ctx.canvas;
}

function masked(source, mask, x, y) {
  const { width: w, height: h } = source;
  const ctx = createCanvas(w, h).getContext('2d');
  const pixels = source.getContext('2d').getImageData(0, 0, w, h);
  const gray = mask.getContext('2d').getImageData(x, y, w, h).data;
  for (let i = 0; i < gray.length; i += 4) pixels.data[i + 3] *= gray[i] / 255;
  ctx.putImageData(pixels, 0, 0);
  return ctx.canvas;
}

export async function compose(manifestPath, outPath) {
  const doc = JSON.parse(readFileSync(manifestPath, 'utf8'));
  const memory = preflight(doc);
  const { width, height, layers, background } = doc;
  const inputs = [manifestPath];
  const linkedFiles = [];
  const filterEffectsMasks = [];
  const initialMiB = memory.estimatedMiB;
  let extraBytes = 0;
  function reserve(bytes) {
    extraBytes += bytes;
    memory.estimatedMiB = initialMiB + Math.ceil(extraBytes / 1048576);
    if (!Number.isSafeInteger(extraBytes) || bytes < 0 || memory.estimatedMiB > memory.budgetMiB)
      throw Error(`layer allocation exceeds memory budget ${memory.budgetMiB} MiB (estimated ${memory.estimatedMiB} MiB)`);
  }
  const warnings = new Set();
  const blank = () => createCanvas(width, height);
  const groupBuffers = [];
  function sourcePath(src) {
    if (!src || typeof src !== 'string') throw Error('missing src');
    const file = path.resolve(path.dirname(manifestPath), src);
    inputs.push(file);
    return file;
  }
  async function build(list, master, parentVisible = true, parentPath = '', depth = 0) {
    const composite = compositor(master, warnings);
    const children = [];
    for (const l of list) {
      const { name, opacity = 1, hidden = false, type = 'image' } = l;
      if (typeof name !== 'string' || !name.trim()) throw Error('missing layer name');
      if (!Object.hasOwn(fields, type)) throw Error(`${name}: unknown layer type ${type}`);
      const allowed = new Set([
        'type',
        'name',
        'label',
        'lock',
        'opacity',
        'fillOpacity',
        'hidden',
        'effects',
        'blend',
        'mask',
        'vectorMask',
        'clipping',
        ...(['image', 'shape', 'text'].includes(type) ? ['transform'] : []),
        ...fields[type],
      ]);
      for (const key of Object.keys(l)) if (!allowed.has(key)) throw Error(`${name}: unknown field ${key}`);
      if (
        ![opacity, l.left ?? 0, l.top ?? 0].every(Number.isFinite) ||
        opacity < 0 ||
        opacity > 1 ||
        typeof hidden !== 'boolean'
      )
        throw Error(`${name}: invalid opacity, position or visibility`);
      const blend = (l.blend ?? 'normal').replaceAll(' ', '-');
      if (!modes.has(blend) && !['linear-dodge', 'linear-burn', 'pass-through'].includes(blend))
        throw Error(`${name}: invalid blend ${blend}`);
      const label = parentPath + name;
      if (l.transform !== undefined && (l.rotate !== undefined || l.preserveOutside === false))
        throw Error(`${label}: transform conflicts with rotate or preserveOutside:false`);
      if (type === 'shape' && l.vectorMask !== undefined)
        throw Error(`${label}: shape already uses vectorMask; use paths or a masked group`);
      for (const key of ['clipping', 'preserveOutside', 'smartObject']) {
        if (l[key] !== undefined && typeof l[key] !== 'boolean') throw Error(`${label}.${key}: expected boolean`);
      }
      if (type === 'image' && l.rotate !== undefined && (!l.smartObject || !Number.isFinite(l.rotate)))
        throw Error(`${label}.rotate: expected numeric degrees on a smartObject`);
      if (l.smartObject && l.preserveOutside === false)
        throw Error(`${label}: smartObject requires preserveOutside`);
      const visible = parentVisible && !hidden && opacity > 0;
      if (!modes.has(blend)) warnings.add(`${label}: ${blend} approximated by normal in local preview and embedded composite`);
      if (!l.smartObject && (l.filters !== undefined || l.instance !== undefined || l.quad !== undefined))
        throw Error(`${label}: filters, instance and quad require smartObject:true`);
      const effects = normalizeEffects(l.effects, label);
      if (effects) warnings.add(`${label}: effects omitted from local preview and embedded composite. Verify rendered PSD separately.`);
      const layer = { name, opacity, hidden, effects, clipping: l.clipping ?? false, blendMode: blend.replaceAll('-', ' ') };
      organize(layer, l, doc, depth);
      let pixels, x = 0, y = 0;
      if (type === 'adjustment') {
        if (l.clipping || blend !== 'normal' || effects) throw Error(`${label}: adjustment requires normal blend without clipping or effects`);
        composite.finish();
        pixels = applyAdjustment(layer, l.adjustment, master, warnings, reserve);
      } else if (type === 'group' || type === 'artboard') {
        if (!Array.isArray(l.layers) || !l.layers.length) throw Error(`${name}: group needs layers`);
        // Groups cannot be clipping bases. Flush before reusing a sibling's surface.
        composite.finish();
        pixels = groupBuffers[depth] ??= blank();
        pixels.getContext('2d').clearRect(0, 0, width, height);
        layer.children = await build(l.layers, pixels, visible, `${label} / `, depth + 1);
        if (layer.artboard) clipBoard(pixels, layer.artboard.rect);
      } else {
        const localWarnings = new Set();
        if (type === 'text') Object.assign(layer, localText({ ...l, name: label }, width, height, localWarnings, reserve));
        else if (type === 'fill') {
          if (l.fill == null) throw Error(`${label}: fill layer requires paint`);
          const surface = localShape({ name: label, shape: 'rect', width, height, fill: l.fill }, width, height, warnings, reserve);
          // A document fill has no rectangular vector mask, even after a canvas resize.
          const { canvas, left, top, vectorFill } = surface;
          Object.assign(layer, { canvas, left, top, vectorFill });
        }
        else if (type === 'shape') {
          Object.assign(layer, localShape({ ...l, name: label }, width, height, localWarnings, reserve));
          if (layer.vectorStroke) layer.vectorStroke.resolution = doc.ppi ?? 72;
        }
        else {
          const file = sourcePath(l.src);
          const spec = l.transform === undefined ? l : { ...l, preserveOutside: true };
          await placeImage({ file, spec, document: doc, layer, linkedFiles, reserve });
        }
        if (l.transform !== undefined) {
          layer.name = label;
          transformLayer(layer, l.transform, width, height, localWarnings, reserve);
          layer.name = name;
        }
        if (l.filters !== undefined) applyFilters(layer, l.filters, localWarnings, reserve, filterEffectsMasks);
        for (const message of localWarnings) warnings.add(message);
        ({ canvas: pixels, left: x, top: y } = layer);
        if (x < 0 || y < 0 || x + pixels.width > width || y + pixels.height > height) {
          // Only the preview is clipped. Keep the movable bitmap intact in the PSD.
          reserve(width * height * 4);
          pixels = blank();
          pixels.getContext('2d').drawImage(layer.canvas, x, y);
          x = y = 0;
        }
        if (visible && (type !== 'text' || l.transform !== undefined)) checkImage(pixels, label, warnings);
      }
      if (l.mask !== undefined) {
        if (
          !l.mask || typeof l.mask !== 'object' || Array.isArray(l.mask) ||
          (l.mask.disabled !== undefined && typeof l.mask.disabled !== 'boolean') ||
          Object.keys(l.mask).some((k) => !['src', 'disabled', 'density', 'feather'].includes(k))
        )
          throw Error(`${name}: invalid mask`);
        const img = await loadMask(sourcePath(l.mask.src), doc, reserve, label);
        const canvas = blank();
        const m = canvas.getContext('2d');
        m.drawImage(img, 0, 0);
        const data = m.getImageData(0, 0, width, height).data;
        for (let i = 0; i < data.length; i += 4) {
          if (data[i] !== data[i + 1] || data[i] !== data[i + 2] || data[i + 3] !== 255)
            throw Error(`${name}: expected opaque grayscale mask`);
        }
        layer.mask = {
          canvas,
          disabled: l.mask.disabled ?? false,
          left: 0,
          top: 0,
          right: width,
          bottom: height,
          defaultColor: 0,
        };
      }
      const previewMask = applyAppearance(layer, l, warnings);
      if (layer.mask && !layer.mask.disabled) pixels = masked(pixels, previewMask, x, y);
      if (l.vectorMask !== undefined) {
        try { pixels = applyVectorMask(l.vectorMask, layer, pixels, x, y, reserve); }
        catch (error) { throw Error(`${label}.vectorMask: ${error.message}`, { cause: error }); }
      }
      children.push(layer);
      const alpha = opacity * (l.fillOpacity ?? 1);
      if (type === 'adjustment') {
        if (visible && alpha) {
          // Adjust RGB in place without accumulating another copy of the backdrop alpha.
          const ctx = master.getContext('2d');
          const dst = ctx.getImageData(0, 0, width, height);
          const src = pixels.getContext('2d').getImageData(0, 0, width, height).data;
          for (let i = 0; i < src.length; i += 4) {
            if (!dst.data[i + 3]) continue;
            const weight = alpha * src[i + 3] / dst.data[i + 3];
            for (let j = i; j < i + 3; j++) dst.data[j] += weight * (src[j] - dst.data[j]);
          }
          ctx.putImageData(dst, 0, 0);
        }
      } else composite.add({ ...layer, opacity: alpha }, pixels, label, x, y);
    }
    composite.finish();
    return children;
  }
  const canvas = blank();
  let base;
  if (background !== undefined) {
    const bg = blank();
    for (const surface of [canvas, bg]) {
      const ctx = surface.getContext('2d');
      ctx.fillStyle = background;
      ctx.fillRect(0, 0, width, height);
    }
    base = { name: 'Background', canvas: bg, blendMode: 'normal', hidden: false, opacity: 1 };
  }
  const children = await build(layers, canvas);
  if (base) children.unshift(base);
  const resolutionInfo = doc.ppi === undefined ? undefined : {
    horizontalResolution: doc.ppi, verticalResolution: doc.ppi,
    horizontalResolutionUnit: 'PPI', verticalResolutionUnit: 'PPI', widthUnit: 'Inches', heightUnit: 'Inches',
  };
  const lines = guides(doc), count = children.filter(l => l.artboard).length;
  const layout = { imageResources: { resolutionInfo, gridAndGuidesInformation: lines.length ? { guides: lines } : undefined },
    artboards: count ? { count, shrinkwrapOnSaveEnabled: false, docDefaultNewArtboardBackgroundType: 3 } : undefined };
  const buffer = writePsdBuffer({ width, height, children, canvas, ...layout,
    filterEffectsMasks: filterEffectsMasks.length ? filterEffectsMasks : undefined,
    linkedFiles: linkedFiles.length ? linkedFiles : undefined }, { generateThumbnail: true });
  const result = publish(outPath, inputs, buffer, canvas.toBuffer('image/png'), (bytes) => {
    const back = readPsd(bytes);
    if (back.width !== width || back.height !== height) throw Error('gate FAILED: size mismatch');
    verifyLayout(layout, back);
    if (resolutionInfo && Object.entries(resolutionInfo).some(([key, value]) => back.imageResources?.resolutionInfo?.[key] !== value))
      throw Error('gate FAILED: resolution mismatch');
    verifyEmbedded(linkedFiles, back.linkedFiles);
    verifyFilterMasks(filterEffectsMasks, back.filterEffectsMasks);
    return verifyLayers(children, back.children, 'layers', [], { width, height });
  });
  return { out: outPath, width, height, memory, ...result, warnings: [...warnings], failures: [] };
}
