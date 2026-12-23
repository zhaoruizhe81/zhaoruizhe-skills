import { totalmem } from 'node:os';
import { boardRect, guides } from './organization.js';

const MiB = 1024 ** 2;
const keys = ['width', 'height', 'layers', 'background', 'ppi', 'guides'];

export function memoryBudget(limit = process.env.PSQ_MEMORY_MB) {
  const physical = Math.min(totalmem(), process.constrainedMemory?.() || Infinity);
  const budget = limit === undefined ? Math.floor(physical / (4 * MiB)) : Number(limit);
  if (!Number.isSafeInteger(budget) || budget <= 0) throw Error('PSQ_MEMORY_MB: expected positive integer');
  return budget;
}

export function preflight(doc, limit = process.env.PSQ_MEMORY_MB) {
  if (!doc || typeof doc !== 'object' || Array.isArray(doc)) throw Error('manifest: expected object');
  for (const key of Object.keys(doc)) {
    if (!keys.includes(key)) {
      const hint = keys.find((k) => k === key.toLowerCase());
      throw Error(`manifest.${key}: unknown field, ${hint ? `use ${hint}` : `allowed: ${keys.join(', ')}`}`);
    }
  }
  const { width, height, layers, background } = doc;
  if (doc.ppi !== undefined && (!Number.isInteger(doc.ppi) || doc.ppi < 1 || doc.ppi > 32767))
    throw Error('manifest.ppi: expected integer 1..32767 (PSD signed 16.16 resolution)');
  if (![width, height].every((v) => Number.isInteger(v) && v > 0 && v <= 30000))
    throw Error('manifest.width/height: invalid PSD dimensions');
  if (!Array.isArray(layers) || !layers.length) throw Error('manifest.layers: expected nonempty array');
  guides(doc);
  if (background !== undefined && (typeof background !== 'string' || !/^#(?:[a-f\d]{3}|[a-f\d]{6})$/i.test(background)))
    throw Error('manifest.background requires #RGB or #RRGGBB');

  let rasters = Number(background !== undefined), groups = 0, masks = 0, clippingSurfaces = 0;
  let maxDepth = 0, extraSurfaces = 0;
  const pending = [[layers, 0]];
  while (pending.length) {
    const [siblings, depth] = pending.pop();
    maxDepth = Math.max(maxDepth, depth);
    if (siblings.some(layer => layer?.clipping)) clippingSurfaces++;
    for (const layer of siblings) {
      if (layer?.mask) masks++;
      if (layer?.mask && !layer.mask.disabled && (layer.mask.feather || layer.mask.density !== undefined)) extraSurfaces += 2;
      if (layer?.type === 'adjustment') extraSurfaces += 2;
      if (layer?.type === 'group' || layer?.type === 'artboard') {
        if (layer.type === 'artboard') boardRect(layer, doc, depth);
        groups++;
        if (Array.isArray(layer.layers)) pending.push([layer.layers, depth + 1]);
      } else rasters++;
    }
  }
  // RGBA equivalents: composite and codec scratch, per-layer canvas + PSD buffers
  // and readback, isolated group surfaces, grayscale masks and comparison copies.
  // Leaf bitmaps are charged at their actual bounds before allocation in compose.
  const surfaces = 16 + 6 * Number(background !== undefined) + maxDepth + 10 * masks + clippingSurfaces + extraSurfaces;
  // The 512/800/1024 samples showed ~288 MiB beyond the initial RSS and
  // surfaces (native runtime, fonts and codec overhead). Reserve 320 MiB.
  const estimatedMiB = 320 + Math.ceil((process.memoryUsage().rss + width * height * 4 * surfaces) / MiB);
  const budgetMiB = memoryBudget(limit);
  if (estimatedMiB > budgetMiB)
    throw Error(`manifest: estimated ${estimatedMiB} MiB exceeds memory budget ${budgetMiB} MiB ` +
      `(${width}x${height}, ${rasters} rasters, ${groups} groups, ${masks} masks). Reduce size/layers or review PSQ_MEMORY_MB`);
  return { estimatedMiB, budgetMiB };
}
