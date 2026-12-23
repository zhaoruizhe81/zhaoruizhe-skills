const colors = new Set(['none', 'red', 'orange', 'yellow', 'green', 'blue', 'violet', 'gray', 'seafoam', 'indigo', 'magenta', 'fuchsia']);
const locks = ['all', 'position', 'transparency', 'pixels', 'artboards'];

export function guides(doc) {
  if (doc.guides === undefined) return [];
  if (!Array.isArray(doc.guides)) throw Error('manifest.guides: expected array');
  return doc.guides.map((g, i) => {
    const { direction, location } = g ?? {};
    if (!['horizontal', 'vertical'].includes(direction) || Object.keys(g).some(k => !['direction', 'location'].includes(k)) ||
        !Number.isInteger(location * 32) || !Number.isFinite(location) || location < 0 ||
        location > (direction === 'vertical' ? doc.width : doc.height))
      throw Error(`manifest.guides[${i}]: expected direction and in-canvas location in 1/32 px steps`);
    return { direction, location };
  });
}

export function boardRect(spec, doc, depth) {
  const { left = 0, top = 0, width, height } = spec;
  if (depth || ![left, top, width, height].every(Number.isInteger) || left < 0 || top < 0 || width <= 0 || height <= 0 ||
      left + width > doc.width || top + height > doc.height)
    throw Error(`${spec.name}: artboard requires a top-level integer rectangle within the document`);
  return { left, top, right: left + width, bottom: top + height };
}

export function organize(layer, spec, doc, depth) {
  if (spec.label !== undefined) {
    if (!colors.has(spec.label)) throw Error(`${layer.name}.label: invalid color label`);
    layer.layerColor = spec.label;
  }
  if (spec.lock !== undefined) {
    const lock = spec.lock;
    if (!lock || typeof lock !== 'object' || Array.isArray(lock) || !Object.keys(lock).length ||
        Object.entries(lock).some(([k, v]) => !locks.includes(k) || typeof v !== 'boolean'))
      throw Error(`${layer.name}.lock: expected boolean lock fields`);
    layer.protected = {};
    for (const key of locks) if (lock[key]) layer.protected[key === 'pixels' ? 'composite' : key] = true;
    if (lock.transparency) layer.transparencyProtected = true;
  }
  if (spec.type === 'artboard') layer.artboard = { rect: boardRect(spec, doc, depth), backgroundType: 3 };
}

export function organization(layer) {
  const p = layer.protected ?? {};
  const lock = locks.filter(key => key === 'transparency' ? p.transparency || layer.transparencyProtected :
    p[key === 'pixels' ? 'composite' : key]);
  return { label: layer.layerColor ?? 'none', lock,
    artboard: layer.artboard ? { rect: layer.artboard.rect, backgroundType: layer.artboard.backgroundType ?? 1 } : null };
}

export function documentLayout(psd) {
  const list = psd.imageResources?.gridAndGuidesInformation?.guides ?? [];
  return { guides: list.map(({ direction, location }) => ({ direction, location }))
    .sort((a,b) => a.direction.localeCompare(b.direction) || a.location - b.location),
    artboardCount: psd.artboards?.count ?? 0 };
}

// The PSD retains each child's original extent. Only clip the group's preview surface.
export function clipBoard(canvas, { left, top, right, bottom }) {
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, canvas.width, top);
  ctx.clearRect(0, bottom, canvas.width, canvas.height - bottom);
  ctx.clearRect(0, top, left, bottom - top);
  ctx.clearRect(right, top, canvas.width - right, bottom - top);
}
