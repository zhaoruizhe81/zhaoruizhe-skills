#!/usr/bin/env node
const fs = require('node:fs');
const path = require('node:path');
const { randomUUID, createHash } = require('node:crypto');
const { execFileSync } = require('node:child_process');
const { parseArgs } = require('node:util');
const { PNG } = require('pngjs');
const { run, writeOutput } = require('./io.cjs');
const { expectedBoards, compareBoards, chooseText } = require('./photopea-check.cjs');
const photopea = require('./photopea-browser.cjs');

const usage = 'node scripts/verify-photopea.cjs <file.sketch> [--out directory] [--allow-no-text]';

async function inBrowser(bytes, dir, target) {
  const cwd = fs.mkdtempSync(path.join(dir, '.session-'));
  const session = `h2s-${randomUUID().slice(0, 8)}`;
  function cli(...args) {
    let output;
    try {
      output = execFileSync('playwright-cli', [`-s=${session}`, '--json', ...args], {
        cwd, encoding: 'utf8', timeout: 120000, maxBuffer: 32 * 1024 * 1024, stdio: ['ignore', 'pipe', 'pipe'],
      });
    } catch (error) {
      if (error.code === 'ENOENT') throw Error('Missing playwright-cli. Install @playwright/cli or add it to PATH.');
      if (!error.stdout) throw error;
      const failure = JSON.parse(error.stdout);
      throw Error(failure.result?.error || failure.error || error.message);
    }
    const response = JSON.parse(output);
    if (response.error || response.result?.isError) throw Error(response.error || response.result.error);
    return response.result;
  }
  let opened = false;
  try {
    await writeOutput(path.join(cwd, 'input.sketch'), bytes, []);
    fs.writeFileSync(path.join(cwd, 'verify.js'), `async page => {
      try { return await (${photopea})(page, ${JSON.stringify(target)}); }
      catch (error) { await page.screenshot({ path: 'error.png', timeout: 3000 }).catch(() => {}); throw error; }
    }`);
    cli('open', '--browser=chrome', '--idle-timeout=180000');
    opened = true;
    const result = cli('run-code', '--filename=verify.js');
    return typeof result === 'string' ? JSON.parse(result) : result;
  } finally {
    try {
      if (opened) cli('close');
    } finally {
      for (const name of ['import.png', 'edit.png', 'restored.png', 'error.png']) {
        const file = path.join(cwd, name);
        if (fs.existsSync(file)) fs.renameSync(file, path.join(dir, name));
      }
      fs.rmSync(cwd, { recursive: true, force: true });
    }
  }
}

// Exclude history, tab titles and layer labels. Only a change inside the artwork counts.
function canvasChanges(dir, { left, top, right, bottom }) {
  const images = ['import', 'edit', 'restored'].map(name => PNG.sync.read(fs.readFileSync(path.join(dir, name + '.png'))));
  const [a, b, c] = images;
  if (images.some(im => im.width !== a.width || im.height !== a.height) ||
      ![left, top, right, bottom].every(Number.isInteger) || left < 0 || top < 0 ||
      left >= right || top >= bottom || right > a.width || bottom > a.height) throw Error('Invalid canvas bounds');
  let edited = 0, restored = 0;
  for (let y = top; y < bottom; y++) {
    for (let x = left; x < right; x++) {
      const pos = (y * a.width + x) * 4;
      const pixel = a.data.readUInt32LE(pos);
      if (b.data.readUInt32LE(pos) !== pixel) edited++;
      if (c.data.readUInt32LE(pos) !== pixel) restored++;
    }
  }
  return { edited, restored };
}

async function main(args) {
  const { positionals, values } = parseArgs({ args, allowPositionals: true, options: {
    out: { type: 'string' }, 'allow-no-text': { type: 'boolean' }, help: { type: 'boolean' },
  } });
  if (values.help) return console.log(usage);
  if (positionals.length !== 1 || !/\.sketch$/i.test(positionals[0])) throw Error(usage);
  const file = path.resolve(positionals[0]);
  const bytes = fs.readFileSync(file);
  const base = path.resolve(values.out || path.dirname(file));
  fs.mkdirSync(base, { recursive: true });
  const dir = fs.mkdtempSync(path.join(base, 'photopea-'));
  const output = path.join(dir, 'report.json');
  const report = { file, sha256: createHash('sha256').update(bytes).digest('hex'), editor: 'Photopea',
    status: 'failed', stage: 'archive', visualReview: 'pending' };
  try {
    const expected = await expectedBoards(bytes);
    const selected = chooseText(expected);
    const text = selected && expected[selected.board].layers[selected.layer].text;
    const replacement = text && (/\p{Script=Han}/u.test(text) ? '改字验证' : 'Edit test');
    const target = selected && { ...selected, replacement: replacement === text ? replacement + '2' : replacement };
    report.artboards = expected.map(b => ({ name: b.name, texts: b.layers.filter(l => l.text !== null).length,
      backgrounds: b.layers.filter(l => l.text === null).length }));
    report.stage = 'browser';
    const result = await inBrowser(bytes, dir, target);
    report.stage = 'import';
    report.fontWarnings = result.fontWarnings;
    report.failedResources = result.failedResources;
    report.counts = compareBoards(expected, result.before);
    if (result.failedResources.length) throw Error('Photopea rendering resources failed to load');
    report.stage = 'edit';
    if (target) {
      const changed = structuredClone(expected);
      changed[target.board].layers[target.layer].text = target.replacement;
      report.edit = { ...target, original: text, labelRestoredSeparately: !!result.labelRestored };
      compareBoards(changed, result.after);
      report.stage = 'undo';
      compareBoards(expected, result.restored);
      report.stage = 'canvas';
      report.pixels = canvasChanges(dir, result.canvas);
      if (!report.pixels.edited || report.pixels.restored) throw Error('Canvas edit or restoration did not match');
    } else {
      if (!values['allow-no-text']) throw Error('No editable text. Use --allow-no-text only for intentional image-only output.');
      report.edit = 'not applicable';
    }
    report.stage = 'complete';
    report.status = 'passed';
  } catch (error) {
    report.error = error.message.slice(0, 2000);
    throw Error(`${report.stage}: ${report.error} (${output})`);
  } finally {
    report.screenshots = fs.readdirSync(dir).filter(name => name.endsWith('.png')).map(name => path.join(dir, name));
    await writeOutput(output, JSON.stringify(report, null, 2) + '\n', [file]);
  }
  return { report: output, ...report };
}

if (require.main === module) run(main);
module.exports = { canvasChanges };
