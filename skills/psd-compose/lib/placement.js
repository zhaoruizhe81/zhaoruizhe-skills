import { createCanvas, loadImage } from '@napi-rs/canvas';
import { randomUUID } from 'node:crypto';
import { readFile, stat } from 'node:fs/promises';
import { basename } from 'node:path';

const png = Buffer.from('89504e470d0a1a0a', 'hex');

// Budget the decoded raster before handing compressed data to the native decoder.
function rasterHeader(data) {
  if (data.length >= 24 && data.subarray(0, 8).equals(png))
    return { type: 'png ', width: data.readUInt32BE(16), height: data.readUInt32BE(20) };
  if (data[0] !== 0xff || data[1] !== 0xd8) return;
  let i = 2;
  while (data[i] === 0xff) {
    while (data[i] === 0xff) i++;
    const marker = data[i++];
    if (marker === 0xda || marker === 0xd9 || i + 2 > data.length) break;
    const length = data.readUInt16BE(i);
    if (length < 2 || i + length > data.length) break;
    if (marker >= 0xc0 && marker <= 0xcf && ![0xc4, 0xc8, 0xcc].includes(marker) && length >= 8)
      return { type: 'JPEG', width: data.readUInt16BE(i + 5), height: data.readUInt16BE(i + 3) };
    i += length;
  }
}

function geometry({ width: w, height: h }, image, spec, crop) {
  let { left = 0, top = 0, fit = 'exact', rotate = 0, name } = spec;
  if (![left, top, rotate].every(Number.isFinite)) throw Error(`${name}: invalid position or rotate`);
  let { width, height } = image;
  if (fit === 'stretch') {
    width = w;
    height = h;
  } else if (fit === 'cover' || fit === 'contain') {
    // Multiply before division to keep integral edges exact when rounding outward.
    const byWidth = fit === 'cover' ? w * height >= h * width : w * height <= h * width;
    if (byWidth) {
      height = (height * w) / width;
      width = w;
    } else {
      width = (width * h) / height;
      height = h;
    }
    left += (w - width) / 2;
    top += (h - height) / 2;
  } else if (fit !== 'exact') throw Error(`${name}: invalid fit`);

  const angle = ((rotate % 360) * Math.PI) / 180;
  // Exact quarter turns must not grow the integer bounds by a transparent row.
  const cos = rotate % 90 === 0 ? Math.round(Math.cos(angle)) : Math.cos(angle);
  const sin = rotate % 90 === 0 ? Math.round(Math.sin(angle)) : Math.sin(angle);
  const cx = left + width / 2, cy = top + height / 2;
  const corner = (x, y) => [cx + x * cos - y * sin, cy + x * sin + y * cos];
  const x = width / 2, y = height / 2;
  const corners = [corner(-x, -y), corner(x, -y), corner(x, y), corner(-x, y)];
  const transform = corners.flat();
  if (crop) {
    const x0 = Math.max(0, Math.floor(left)), y0 = Math.max(0, Math.floor(top));
    const cw = Math.min(w, Math.ceil(left + width)) - x0;
    const ch = Math.min(h, Math.ceil(top + height)) - y0;
    if (cw <= 0 || ch <= 0) return { left: 0, top: 0, cw: 1, ch: 1, empty: true };
    return { left: x0, top: y0, cw, ch, transform: [left, top], cos, sin, width, height };
  }
  if (!transform.every((v) => v >= -2147483648 && v <= 2147483647))
    throw Error(`${name}: invalid PSD layer coordinates`);
  const xs = corners.map(([x]) => x), ys = corners.map(([, y]) => y);
  left = Math.floor(Math.min(...xs));
  top = Math.floor(Math.min(...ys));
  const cw = Math.ceil(Math.max(...xs)) - left, ch = Math.ceil(Math.max(...ys)) - top;
  if (![cw, ch].every((v) => v > 0 && v <= 30000)) throw Error(`${name}: invalid PSD layer dimensions ${cw}x${ch}`);
  return { left, top, cw, ch, transform, cos, sin, width, height };
}

export async function placeImage({ file, spec, pixels, document = pixels, layer, linkedFiles, reserve }) {
  const smart = spec.smartObject === true;
  // Include embedded bytes in the writer, final buffer and readback as well.
  reserve((await stat(file)).size * (smart ? 5 : 1));
  const data = await readFile(file);
  const header = rasterHeader(data);
  if (smart && !header) throw Error(`${spec.name}: smartObject requires PNG or JPEG`);
  if (header) {
    const bytes = header.width * header.height * 4;
    if (!Number.isSafeInteger(bytes) || !bytes) throw Error(`${spec.name}: invalid image dimensions`);
    reserve(bytes);
  }
  const image = await loadImage(data);
  const { left, top, cw, ch, transform, cos, sin, width, height, empty } =
    geometry(document, image, spec, !smart && !spec.preserveOutside);
  reserve(cw * ch * 4 * 6);
  const canvas = createCanvas(cw, ch);
  const ctx = canvas.getContext('2d');
  if (!empty) {
    ctx.setTransform(cos, sin, -sin, cos, transform[0] - left, transform[1] - top);
    ctx.drawImage(image, 0, 0, width, height);
  }
  pixels?.getContext('2d').drawImage(canvas, left, top);
  Object.assign(layer, { canvas, left, top });
  if (smart) {
    const id = randomUUID();
    layer.placedLayer = { id, type: 'raster', width: image.width, height: image.height, transform };
    linkedFiles.push({ id, name: basename(file), type: header.type, data });
  }
}
