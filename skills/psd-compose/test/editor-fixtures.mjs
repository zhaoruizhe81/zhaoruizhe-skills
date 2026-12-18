// Generate synthetic inputs for the optional editor check, outside npm test.
import { createCanvas } from '@napi-rs/canvas';
import { mkdirSync, writeFileSync } from 'node:fs';
import { compose } from '../lib/assemble.js';

const dir = process.argv[2];
if (!dir) throw Error('expected fixture directory');
mkdirSync(dir, { recursive: true });
const width = 480,
  height = 280;
const canvas = createCanvas(width, height);
const ctx = canvas.getContext('2d');
ctx.fillStyle = '#25334a';
ctx.fillRect(0, 0, width, height);
writeFileSync(`${dir}/blue.png`, canvas.toBuffer('image/png'));
for (const [i, color] of ['#000', '#808080', '#fff'].entries()) {
  ctx.fillStyle = color;
  ctx.fillRect(i * 160, 0, 160, height);
}
writeFileSync(`${dir}/mask.png`, canvas.toBuffer('image/png'));
const image = { name: 'Blue', src: 'blue.png', mask: { src: 'mask.png' } };
const outer = {
  name: 'Layout',
  type: 'group',
  layers: [
    { name: 'Stripes', type: 'group', layers: [image] },
    {
      name: 'Title',
      type: 'text',
      text: 'LAYER\nCHECK',
      fontSize: 36,
      align: 'center',
      left: 240,
      top: 74,
      rotate: -10,
      fill: { r: 226, g: 82, b: 38 },
    },
  ],
};
for (const name of ['masked', 'unmasked', 'hidden']) {
  image.mask.disabled = name === 'unmasked';
  outer.hidden = name === 'hidden';
  const file = `${dir}/${name}`;
  writeFileSync(
    `${file}.json`,
    JSON.stringify({ width, height, background: '#ffffff', layers: [outer] }, null, 2),
  );
  await compose(`${file}.json`, `${file}.psd`);
}
