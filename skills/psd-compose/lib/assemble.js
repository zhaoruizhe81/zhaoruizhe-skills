import { createCanvas, loadImage } from '@napi-rs/canvas';
import { preflight } from './preflight.js';
import { checkImage } from './visibility.js';
import { localText } from './typography.js';
import { initializeCanvas, writePsdBuffer, readPsd } from 'ag-psd';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { validateEffects, verifyLayers, verifyEmbedded } from './gate.js';
import { compositor } from './clipping.js';
import { placeImage } from './placement.js';
import { publish } from './publish.js';

const scratch = createCanvas(1, 1).getContext('2d');
initializeCanvas(createCanvas, (w, h) => scratch.createImageData(w, h));
const modes = new Set(
  'normal darken multiply color-burn lighten screen color-dodge overlay soft-light hard-light difference exclusion hue saturation color luminosity'.split(
    ' ',
  ),
);
const fields = {
  image: ['src', 'fit', 'left', 'top', 'preserveOutside', 'smartObject', 'rotate'],
  group: ['layers'],
  text: ['text', 'fontSize', 'font', 'fill', 'rotate', 'lineHeight', 'align', 'left', 'top'],
};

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
      const { name, opacity = 1, hidden = false, effects, type = 'image' } = l;
      if (typeof name !== 'string' || !name.trim()) throw Error('missing layer name');
      if (!Object.hasOwn(fields, type)) throw Error(`${name}: unknown layer type ${type}`);
      const allowed = new Set([
        'type',
        'name',
        'opacity',
        'hidden',
        'effects',
        'blend',
        'mask',
        'clipping',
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
      for (const key of ['clipping', 'preserveOutside', 'smartObject']) {
        if (l[key] !== undefined && typeof l[key] !== 'boolean') throw Error(`${label}.${key}: expected boolean`);
      }
      if (type === 'image' && l.rotate !== undefined && (!l.smartObject || !Number.isFinite(l.rotate)))
        throw Error(`${label}.rotate: expected numeric degrees on a smartObject`);
      if (l.smartObject && l.preserveOutside === false)
        throw Error(`${label}: smartObject requires preserveOutside`);
      const visible = parentVisible && !hidden && opacity > 0;
      if (!modes.has(blend)) warnings.add(`${label}: ${blend} approximated by normal in local preview and embedded composite`);
      validateEffects(effects, name);
      // Photopea dereferences the spread descriptor even when spread is zero.
      if (effects?.dropShadow)
        effects.dropShadow = effects.dropShadow.map((shadow) => ({
          enabled: true,
          present: true,
          opacity: 0.75,
          blendMode: 'multiply',
          angle: 120,
          size: { units: 'Pixels', value: 5 },
          distance: { units: 'Pixels', value: 5 },
          color: { r: 0, g: 0, b: 0 },
          choke: { units: 'Pixels', value: 0 },
          noise: 0,
          useGlobalLight: false,
          antialiased: false,
          layerConceals: true,
          contour: {
            name: 'Linear',
            curve: [
              { x: 0, y: 0 },
              { x: 255, y: 255 },
            ],
          },
          ...shadow,
        }));
      if (effects?.stroke)
        effects.stroke = effects.stroke.map((stroke) => ({
          enabled: true,
          present: true,
          opacity: 1,
          blendMode: 'normal',
          position: 'outside',
          fillType: 'color',
          ...stroke,
        }));
      if (effects) warnings.add(`${label}: effects omitted from local preview and embedded composite. Verify rendered PSD separately.`);
      const layer = { name, opacity, hidden, effects, clipping: l.clipping ?? false, blendMode: blend.replaceAll('-', ' ') };
      let pixels, x = 0, y = 0;
      if (type === 'group') {
        if (!Array.isArray(l.layers) || !l.layers.length) throw Error(`${name}: group needs layers`);
        // Groups cannot be clipping bases. Flush before reusing a sibling's surface.
        composite.finish();
        pixels = groupBuffers[depth] ??= blank();
        pixels.getContext('2d').clearRect(0, 0, width, height);
        layer.children = await build(l.layers, pixels, visible, `${label} / `, depth + 1);
      } else {
        if (type === 'text') Object.assign(layer, localText({ ...l, name: label }, width, height, warnings, reserve));
        else {
          const file = sourcePath(l.src);
          await placeImage({ file, spec: l, document: doc, layer, linkedFiles, reserve });
        }
        ({ canvas: pixels, left: x, top: y } = layer);
        if (x < 0 || y < 0 || x + pixels.width > width || y + pixels.height > height) {
          // Only the preview is clipped. Keep the movable bitmap intact in the PSD.
          reserve(width * height * 4);
          pixels = blank();
          pixels.getContext('2d').drawImage(layer.canvas, x, y);
          x = y = 0;
        }
        if (visible && type === 'image') checkImage(pixels, label, warnings);
      }
      if (l.mask) {
        if (
          typeof (l.mask.disabled ?? false) !== 'boolean' ||
          Object.keys(l.mask).some((k) => !['src', 'disabled'].includes(k))
        )
          throw Error(`${name}: invalid mask`);
        const img = await loadImage(sourcePath(l.mask.src));
        if (img.width !== width || img.height !== height)
          throw Error(`${name}: mask must match document size`);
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
        if (!layer.mask.disabled) pixels = masked(pixels, canvas, x, y);
      }
      children.push(layer);
      composite.add(layer, pixels, label, x, y);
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
  const buffer = writePsdBuffer({ width, height, children, canvas, imageResources: { resolutionInfo },
    linkedFiles: linkedFiles.length ? linkedFiles : undefined }, { generateThumbnail: true });
  const result = publish(outPath, inputs, buffer, canvas.toBuffer('image/png'), (bytes) => {
    const back = readPsd(bytes);
    if (back.width !== width || back.height !== height) throw Error('gate FAILED: size mismatch');
    if (resolutionInfo && Object.entries(resolutionInfo).some(([key, value]) => back.imageResources?.resolutionInfo?.[key] !== value))
      throw Error('gate FAILED: resolution mismatch');
    verifyEmbedded(linkedFiles, back.linkedFiles);
    return verifyLayers(children, back.children);
  });
  return { out: outPath, width, height, memory, ...result, warnings: [...warnings], failures: [] };
}
