const arrays = ['stroke', 'dropShadow', 'innerShadow', 'solidFill', 'gradientOverlay'];
const singles = ['outerGlow', 'innerGlow', 'satin', 'bevel', 'patternOverlay'];

function check(value, path) {
  if (typeof value === 'number' && !Number.isFinite(value)) throw Error(`${path}: non-finite number`);
  if (value && typeof value === 'object') {
    for (const [key, item] of Object.entries(value)) {
      if (key === 'angle' && !Number.isFinite(item)) throw Error(`${path}.angle: expected numeric degrees`);
      if (key === 'opacity' && !(Number.isFinite(item) && item >= 0 && item <= 1))
        throw Error(`${path}.opacity: expected 0..1`);
      check(item, `${path}.${key}`);
    }
  }
}

export function validateEffects(fx, name) {
  if (fx === undefined) return;
  if (!fx || typeof fx !== 'object' || Array.isArray(fx)) throw Error(`${name}.effects: expected object`);
  for (const [key, item] of Object.entries(fx)) {
    const path = `${name}.effects.${key}`;
    if (arrays.includes(key)) {
      if (!Array.isArray(item) || !item.length) throw Error(`${path}: expected nonempty array`);
    } else if (
      (key === 'disabled' && typeof item === 'boolean') ||
      (key === 'scale' && Number.isFinite(item))
    )
      continue;
    else if (!singles.includes(key)) throw Error(`${path}: unknown effect or invalid value`);
    for (const entry of arrays.includes(key) ? item : [item]) {
      if (!entry || typeof entry !== 'object' || Array.isArray(entry) || !Object.keys(entry).length)
        throw Error(`${path}: invalid effect`);
    }
  }
  check(fx, `${name}.effects`);
}

// PSD adds defaults. Compare only declared properties, with quantization tolerance.
function compare(expected, actual, path) {
  if (expected === actual) return;
  if (typeof expected === 'number' && Number.isFinite(actual)) {
    // EngineData rounds normalized type colors to five decimals before scaling by 255.
    const tolerance = path.endsWith('.opacity') ? 1 / 255 + 1e-6 : /\.fillColor\.[rgb]$/.test(path) ? 0.003 : 0.0001;
    if (Math.abs(actual - expected) <= tolerance) return;
  }
  if (
    expected &&
    typeof expected === 'object' &&
    actual &&
    typeof actual === 'object' &&
    Array.isArray(expected) === Array.isArray(actual)
  ) {
    if (Array.isArray(expected)) compare(expected.length, actual.length, `${path}.length`);
    for (const [key, item] of Object.entries(expected)) compare(item, actual[key], `${path}.${key}`);
    return;
  }
  throw Error(`gate FAILED: ${path}: got ${actual}, expected ${expected}`);
}

export function verifyEmbedded(expected, actual = []) {
  compare(expected.length, actual.length, 'linkedFiles.length');
  const files = new Map(actual.map(file => [file.id, file]));
  compare(expected.length, files.size, 'linkedFiles.uniqueIds');
  for (const file of expected) {
    const back = files.get(file.id);
    if (!back?.data?.length || !Buffer.from(file.data.buffer, file.data.byteOffset, file.data.byteLength).equals(back.data))
      throw Error(`gate FAILED: embedded bytes differ for ${file.name}`);
  }
}

function verifyPlacement(layer, got, path) {
  const { left = 0, top = 0, canvas, placedLayer } = layer;
  compare({ left, top, right: left + canvas.width, bottom: top + canvas.height }, got, `${path}.bounds`);
  if (placedLayer) compare(placedLayer, got.placedLayer, `${path}.placedLayer`);
  if (!got.canvas || canvas.width !== got.canvas.width || canvas.height !== got.canvas.height)
    throw Error(`gate FAILED: ${path} local bitmap dimensions differ`);
  const rows = Math.max(1, Math.floor(262144 / canvas.width));
  const strip = (c, y) => {
    const data = c.getContext('2d').getImageData(0, y, c.width, Math.min(rows, c.height - y)).data;
    return Buffer.from(data.buffer, data.byteOffset, data.byteLength);
  };
  for (let y = 0; y < canvas.height; y += rows) {
    if (!strip(canvas, y).equals(strip(got.canvas, y)))
      throw Error(`gate FAILED: ${path} local bitmap pixels differ near row ${y}`);
  }
}

export function verifyLayers(expected, actual = [], parent = 'layers', report = []) {
  compare(expected.length, actual.length, `${parent}.length`);
  expected.forEach((layer, i) => {
    const got = actual[i];
    const path = `${parent}[${i}] ${layer.name}`;
    const { name, blendMode, opacity, hidden, effects, text, mask, children } = layer;
    compare({ name, blendMode, opacity, hidden }, { ...got, hidden: !!got.hidden }, path);
    compare(!!layer.clipping, !!got.clipping, `${path}.clipping`);
    compare(!!layer.placedLayer, !!got.placedLayer, `${path}.smartObject`);
    const local = layer.canvas && (layer.placedLayer || layer.left !== undefined || layer.top !== undefined);
    if (local) verifyPlacement(layer, got, path);
    if (effects) {
      check(got.effects, `${path}.effects`);
      compare(effects, got.effects, `${path}.effects`);
    }
    if (text) {
      compare(text, got.text, `${path}.text`);
      const cache = got.canvas;
      if (
        !cache?.width ||
        !cache?.height ||
        !cache
          .getContext('2d')
          .getImageData(0, 0, cache.width, cache.height)
          .data.some((v, i) => i % 4 === 3 && v > 0)
      )
        throw Error(`${path}: empty text bitmap, check position and font`);
    }
    if (mask) {
      compare(!!mask.disabled, !!got.mask?.disabled, `${path}.mask.disabled`);
      const pixels = (c) => c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
      if (
        got.mask?.canvas?.width !== mask.canvas.width ||
        got.mask.canvas.height !== mask.canvas.height ||
        !Buffer.from(pixels(mask.canvas)).equals(Buffer.from(pixels(got.mask.canvas)))
      )
        throw Error(`${path}: mask pixels differ`);
    }
    report.push({
      name,
      blend: got.blendMode,
      opacity: got.opacity,
      effects: effects ? 'OK' : '-',
      text: text ? 'OK' : '-',
      clipping: !!got.clipping,
      smartObject: !!got.placedLayer,
      bounds: local ? [got.left, got.top, got.right, got.bottom] : undefined,
      ok: true,
    });
    if (children) verifyLayers(children, got.children, path, report);
  });
  return report;
}
