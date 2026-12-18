import { createCanvas } from '@napi-rs/canvas';

const fallback = new Set(['normal', 'linear-dodge', 'linear-burn', 'pass-through']);

export function compositor(master, warnings) {
  const ctx = master.getContext('2d');
  const { width, height } = master;
  let base, scratch;

  function finish() {
    if (!base) return;
    const { layer, pixels } = base;
    base = undefined;
    if (layer.hidden || layer.opacity === 0) return;
    const mode = (layer.blendMode ?? 'normal').replaceAll(' ', '-');
    ctx.save();
    ctx.globalAlpha = layer.opacity ?? 1;
    ctx.globalCompositeOperation = fallback.has(mode) ? 'source-over' : mode;
    ctx.drawImage(pixels, baseX, baseY);
    ctx.restore();
  }

  let baseX, baseY;
  function add(layer, pixels, label, x = 0, y = 0) {
    if (!layer.clipping) {
      finish();
      base = { layer, pixels };
      baseX = x;
      baseY = y;
      return;
    }
    if (layer.children) throw Error(`${label}: a group cannot be a clipping layer`);
    if (!base) throw Error(`${label}: clipping requires a preceding base layer in the same group`);
    if (base.layer.children) throw Error(`${label}: a group cannot be a clipping base`);
    if (base.layer.hidden || base.layer.opacity === 0 || layer.hidden || layer.opacity === 0) return;

    const mode = (layer.blendMode ?? 'normal').replaceAll(' ', '-');
    if (!fallback.has(mode))
      warnings.add(`${label}: clipping blend ${mode} approximated by normal in local preview and embedded composite`);

    // Preserve the masked base alpha across the chain. Apply its opacity only at finish().
    scratch ??= createCanvas(width, height).getContext('2d');
    if (base.pixels !== scratch.canvas) {
      scratch.clearRect(0, 0, width, height);
      scratch.globalAlpha = 1;
      scratch.globalCompositeOperation = 'source-over';
      scratch.drawImage(base.pixels, baseX, baseY);
      baseX = baseY = 0;
      base.pixels = scratch.canvas;
    }
    scratch.globalAlpha = layer.opacity ?? 1;
    scratch.globalCompositeOperation = 'source-atop';
    scratch.drawImage(pixels, x, y);
  }

  return { add, finish };
}
