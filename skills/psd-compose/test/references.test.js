import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createCanvas, loadImage } from '@napi-rs/canvas';
import { readPsd } from 'ag-psd';
import { compose } from '../lib/assemble.js';

const read = file => readFileSync(new URL('../' + file, import.meta.url), 'utf8');

test('workflow links resolve inside the installed skill', () => {
  const main = read('SKILL.md');
  for (const name of ['design-analysis', 'typography', 'compositing', 'visual-review', 'delivery', 'manifest']) {
    const file = `references/${name}.md`;
    assert.ok(main.includes(`(${file})`), file);
    assert.ok(read(file).startsWith('# '));
  }
});

test('compose the manifest guide verbatim with temporary assets', async t => {
  const dir = mkdtempSync(join(tmpdir(), 'psq-guide-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const json = read('references/manifest.md').match(/```json\n([\s\S]*?)\n```/)[1];
  const file = join(dir, 'manifest.json');
  writeFileSync(file, json);
  for (const [name, w, h, color] of [['photo', 240, 120, '#b6cace'], ['mask', 800, 600, '#fff']]) {
    const c = createCanvas(w, h), ctx = c.getContext('2d');
    ctx.fillStyle = color;
    ctx.fillRect(0, 0, w, h);
    writeFileSync(join(dir, `${name}.png`), c.toBuffer('image/png'));
  }
  const result = await compose(file, join(dir, 'out.psd'));
  const psd = readPsd(readFileSync(result.out));
  assert.deepEqual(psd.children.map(l => l.name), ['Background', '照片', '文案']);
  assert.equal(psd.children[1].mask.canvas.width, 800);
  const title = psd.children[2].children[0];
  assert.equal(title.text.text, '春日来信');
  assert.deepEqual(title.text.transform.slice(4), [400, 144]);
  assert.equal(title.effects.stroke[0].size.value, 6);
  assert.equal(title.effects.dropShadow[0].distance.value, 10);
  const png = await loadImage(result.preview);
  assert.deepEqual([png.width, png.height], [800, 600]);
});
