// Run each size in a fresh process so maxRSS belongs to just one composition.
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createCanvas } from '@napi-rs/canvas';
import { compose } from '../lib/assemble.js';

const size = Number(process.argv[2] ?? 800);
if (![512, 800, 1024].includes(size)) throw Error('sample sizes: 512, 800, 1024');
const dir = mkdtempSync(join(tmpdir(), 'psq-memory-'));
try {
  const mask = createCanvas(size, size);
  const ctx = mask.getContext('2d');
  ctx.fillStyle = '#888';
  ctx.fillRect(0, 0, size, size);
  writeFileSync(join(dir, 'gray.png'), mask.toBuffer('image/png'));
  const original = { name: 'photo', src: 'gray.png' };
  const layers = [original, { type: 'group', name: 'folder', layers: [
    { ...original, name: 'masked', mask: { src: 'gray.png' } },
    { name: 'title', type: 'text', fontSize: 32, text: 'Memory test', left: 40, top: 60 },
  ] }];
  const manifest = join(dir, 'sample.json');
  writeFileSync(manifest, JSON.stringify({ width: size, height: size, background: '#fff', layers }));
  const { memory } = await compose(manifest, join(dir, 'sample.psd'));
  console.log({ size, ...memory, peakRSSMiB: Math.ceil(process.resourceUsage().maxRSS / 1024) });
} finally {
  rmSync(dir, { recursive: true, force: true });
}
