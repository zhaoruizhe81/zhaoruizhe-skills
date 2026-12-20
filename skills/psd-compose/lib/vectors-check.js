// Paths are signed 8.24 fractions of the document, not of the layer bitmap.
export function pointTolerance(index, { width = 30000, height = 30000 } = {}) {
  return (index % 2 ? height : width) / 2 ** 24 + 1e-12;
}

function paint(value) {
  if (value?.type !== 'solid') return value;
  return {
    name: '', style: 'linear', smoothness: 1, angle: 0, scale: 1, align: true,
    dither: false, reverse: false, offset: { x: 0, y: 0 }, ...value,
    colorStops: value.colorStops?.map(stop => ({ midpoint: 0.5, type: 'user', ...stop })),
    opacityStops: value.opacityStops?.map(stop => ({ midpoint: 0.5, ...stop })),
  };
}

export function describeVectors({ vectorFill, vectorMask, vectorStroke }) {
  const result = {};
  if (vectorFill) result.vectorFill = paint(vectorFill);
  if (vectorMask) result.vectorMask = {
    invert: false, disable: false, notLink: false, fillStartsWithAllPixels: false, ...vectorMask,
    paths: vectorMask.paths.map(path => ({
      open: false, fillRule: 'even-odd', ...path,
      // An omitted operation continues the previous component.
      operation: path.operation ?? null,
      knots: path.knots.map(knot => ({ linked: false, ...knot })),
    })),
  };
  if (vectorStroke) result.vectorStroke = {
    strokeEnabled: false, fillEnabled: false, lineWidth: { units: 'Points', value: 3 },
    lineDashOffset: { units: 'Points', value: 0 }, lineDashSet: [], miterLimit: 100,
    lineCapType: 'butt', lineJoinType: 'miter', lineAlignment: 'inside', scaleLock: false,
    strokeAdjust: false, blendMode: 'normal', opacity: 1, resolution: 72, ...vectorStroke,
    content: paint(vectorStroke.content ?? { type: 'color', color: { r: 0, g: 0, b: 0 } }),
  };
  return result;
}

export function verifyVectors(layer, got, path, size) {
  function compare(a, b, key) {
    if (typeof a === 'number' && Number.isFinite(a) && Number.isFinite(b)) {
      if (a === b) return;
      const point = /\.points\[(\d)\]$/.exec(key);
      if (point && Math.abs(a - b) <= pointTolerance(Number(point[1]), size)) return;
      // The writer rounds gradient locations and smoothness to 4096 steps,
      // midpoints and stroke opacity to integer percentages.
      if (/\.(location|smoothness)$/.test(key)) a = Math.round(a * 4096) / 4096;
      if (key.endsWith('.midpoint') || key === 'vectorStroke.opacity') a = Math.round(a * 100) / 100;
      if (Math.abs(a - b) <= 1e-9) return;
    } else if (a && b && typeof a === 'object' && typeof b === 'object' && Array.isArray(a) === Array.isArray(b)) {
      if (Array.isArray(a)) compare(a.length, b.length, `${key}.length`);
      for (const field of new Set([...Object.keys(a), ...Object.keys(b)])) {
        compare(a[field], b[field], Array.isArray(a) ? `${key}[${field}]` : `${key}.${field}`);
      }
      return;
    } else if (typeof a !== 'number' && a === b) return;
    throw Error(`gate FAILED: ${path}.${key}: got ${b}, expected ${a}`);
  }
  const expected = describeVectors(layer), actual = describeVectors(got);
  for (const key of ['vectorFill', 'vectorMask', 'vectorStroke']) compare(expected[key], actual[key], key);
}
