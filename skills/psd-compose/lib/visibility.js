const pixelsPerRead = 256 * 1024; // 1 MiB of RGBA per strip.

export function checkImage(canvas, name, warnings) {
  const { width, height } = canvas;
  const ctx = canvas.getContext('2d');
  const rows = Math.max(1, Math.floor(pixelsPerRead / width));
  for (let y = 0; y < height; y += rows) {
    const { data } = ctx.getImageData(0, y, width, Math.min(rows, height - y));
    for (let i = 3; i < data.length; i += 4) {
      if (data[i]) return;
    }
  }
  throw Error(`${name}: image is fully transparent on canvas; check source and position`);
}
