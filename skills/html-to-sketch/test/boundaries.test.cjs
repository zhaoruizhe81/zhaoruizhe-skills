const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const { PNG } = require('pngjs');
const { Sketch } = require('sketch-constructor');
const { promisify } = require('node:util');
const execFile = promisify(require('node:child_process').execFile);
const { parse } = require('../scripts/options.cjs');
const { launch, capture } = require('../scripts/browser.cjs');
const { writeOutput } = require('../scripts/io.cjs');
const { builder, verify } = require('../scripts/archive.cjs');

function site(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'h2s-site-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const root = path.join(dir, 'site');
  fs.mkdirSync(root);
  return root;
}

test('rejects invalid viewport, sibling directories, symlink escapes and URL inputs', t => {
  const root = site(t);
  const sibling = root + '-copy';
  fs.mkdirSync(sibling);
  fs.writeFileSync(path.join(sibling, 'x.html'), 'outside');
  fs.symlinkSync(sibling, path.join(root, 'alias'));
  function options(page, ...args) {
    return parse(['shot', '--root', root, '--page', page, '--out', 'image.png', ...args], false);
  }
  assert.throws(() => options('https://example.org'), /local HTML/);
  assert.throws(() => options('../site-copy/x.html'), /Outside/);
  assert.throws(() => options('alias/x.html'), /Outside/);
  assert.throws(() => options('x.html', '--scale', '0'), /scale/);
  assert.throws(() => options('x.html', '--w', 'oops'), /width/);
  assert.throws(() => options('x.html', '--h', '-1'), /height|negative|ambiguous/);
});

test('atomic output protects originals and aliases', async t => {
  const root = site(t);
  const input = path.join(root, 'input');
  fs.writeFileSync(input, 'source');
  fs.linkSync(input, input + '.hard');
  fs.symlinkSync(input, input + '.sym');
  for (const name of [input, input + '.hard', input + '.sym']) {
    await assert.rejects(writeOutput(name, 'changed', [input]), /overwrite input|regular file/);
    assert.equal(fs.readFileSync(name, 'utf8'), 'source');
  }
  const out = path.join(root, 'out');
  fs.writeFileSync(out, 'old');
  await assert.rejects(writeOutput(out, null, [input]));
  assert.equal(fs.readFileSync(out, 'utf8'), 'old');
  assert.ok(!fs.readdirSync(root).some(name => name.endsWith('.tmp')));
  await writeOutput(out, 'new', [input]);
  assert.equal(fs.readFileSync(out, 'utf8'), 'new');
});

test('rejects damaged archive, PNG, invalid text and mismatched canvas', async () => {
  const doc = builder({ canvas: { w: 20, h: 10 } });
  assert.throws(() => doc.add({}, { texts: [] }, Buffer.from('bad png')));
  assert.throws(() => doc.add({}, { texts: [{ t: '\ud800' }] }), /Invalid text/);
  for (const [key, value] of Object.entries({ x: 'bad', y: null, fs: -1, w: -50, h: [], lines: 0, lh: 'Infinity', ls: 'px' })) {
    assert.throws(() => doc.add({ name: '首页' }, { texts: [{ t: '测试', [key]: value }] }),
      new RegExp(`Invalid ${key} in 首页 texts\\[0\\]`));
  }
  assert.throws(() => doc.add({}, { texts: [], canvas: { w: 30, h: 10 } }), /Canvas mismatch/);
  await assert.rejects(verify(Buffer.from('not an archive'), 1));
});

test('old vertical UTF-16 halves are combined only with matching geometry and style', async t => {
  const root = site(t);
  const out = path.join(root, 'legacy.sketch');
  const high = { t: '\ud83c', vertical: true, x: 1, y: 212, w: 22, h: 16, fs: 16 };
  const low = { ...high, t: '\udf38' };
  const doc = builder({});
  for (const diff of [{ x: 2 }, { fs: 17 }, { vertical: false }]) {
    assert.throws(() => doc.add({}, { texts: [high, { ...low, ...diff }] }), /Invalid text/);
  }
  doc.add({}, { texts: [high, low, { ...low, t: '秋', y: 228 }] });
  await doc.save(out, []);
  const sketch = await Sketch.fromFile(out);
  assert.deepEqual(sketch.pages[0].getArtboards()[0].layers.map(l => l.attributedString.string), ['🌸', '秋']);
});

test('CLI keeps decorated text editable and reports bitmap-only effects', async t => {
  const root = site(t);
  const file = path.join(root, 'effects.html');
  const out = path.join(root, 'effects.sketch');
  fs.writeFileSync(file, `<!doctype html><meta charset="utf-8">
    <style>body {margin:0;font:18px/24px Arial} p {width:180px;text-indent:20px}</style>
    <a href="#" style="filter:opacity(50%)"><s>链接</s></a>
    <p>First line wraps onto several lines alongside other words in this paragraph.</p>
    <div style="transform:rotate(5deg);width:80px">固定图形</div>`);
  const { stdout, stderr } = await execFile(process.execPath, [path.join(__dirname, '../scripts/convert.cjs'),
    file, '-o', out, '--width', '320', '--height', '300'], { timeout: 45000 });
  assert.equal(JSON.parse(stdout).layers, 3);
  assert.match(stderr, /仅保留在背景/);
  assert.match(stderr, /首行缩进/);
  const sketch = await Sketch.fromFile(out);
  const [background, link, paragraph] = sketch.pages[0].getArtboards()[0].layers;
  assert.equal(background._class, 'bitmap');
  assert.equal(link.attributedString.string, '链接');
  const attrs = link.attributedString.attributes[0].attributes;
  assert.equal(attrs.underlineStyle, 1);
  assert.equal(attrs.strikethroughStyle, 1);
  assert.equal(attrs.MSAttributedStringColorAttribute.alpha, 0.5);
  assert.equal(paragraph.frame.width, 180);
  assert.equal(paragraph.textBehaviour, 1);
});

test('small scrolled viewport matches CSS coordinates at 1x and 2x, including a literal # in the file name', async t => {
  const root = site(t);
  const file = path.join(root, '第 1 #页.html');
  fs.writeFileSync(file, `<!doctype html><style>body {margin:0;height:500px}
    p {margin:0;background:red;position:absolute;top:200px;width:100px;height:60px;font:16px/24px Arial}</style>
    <p>Ready</p><script>window.onload=()=>scrollTo(0, 180)</script>`);
  const browser = await launch();
  t.after(() => browser.close());
  const options = parse([file, '-o', 'test.sketch', '--width', '320', '--height', '120', '--timeout', '5000'], true);
  for (const scale of [1, 2]) {
    const { data, png } = await capture(browser, options.files[0], { ...options, scale }, new Set());
    assert.equal(data.texts[0].t, 'Ready');
    assert.ok(data.texts[0].y >= 20 && data.texts[0].y < 30);
    const image = PNG.sync.read(png);
    assert.deepEqual([image.width, image.height], [320 * scale, 120 * scale]);
    for (const [x, y, expected] of [[10, 10, 255], [10, 30, 0], [110, 30, 255], [10, 90, 255]]) {
      const offset = 4 * scale * (y * image.width + x);
      assert.deepEqual([...image.data.subarray(offset, offset + 4)], [255, expected, expected, 255]);
    }
  }
  await assert.rejects(capture(browser, options.files[0], { ...options, waitFor: '.never', timeout: 600 }, new Set()), /Timeout/);
  fs.writeFileSync(file, '<script>setTimeout(() => location.href="missing.html", 40)</script>');
  await assert.rejects(capture(browser, options.files[0], { ...options, waitMs: 450 }, new Set()), /Failed to load|navigation|Execution context/);
});
