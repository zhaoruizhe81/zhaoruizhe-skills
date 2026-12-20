const fs = require('node:fs');
const path = require('node:path');
const { parseArgs } = require('node:util');
const { localFile } = require('./browser.cjs');

function parse(argv, convert) {
  const str = { type: 'string' };
  const flag = { type: 'boolean' };
  const { values: v, positionals } = parseArgs({ args: argv, allowPositionals: true, options: {
    out: { ...str, short: 'o' }, root: str, chrome: str, port: str, help: { ...flag, short: 'h' },
    ...(convert ? {} : { mode: str, page: str }),
    width: str, height: str, w: str, h: str, scale: str, 'root-sel': str,
    'wait-for': str, 'wait-ms': str, timeout: str, 'allow-remote': flag,
  } });
  const usage = convert ? 'node scripts/convert.cjs FILE_OR_DIR -o OUT.sketch' :
    'node scripts/extract.cjs text|shot --root DIR --page FILE --out FILE';
  if (v.help) {
    console.log(`${usage}\n  --width 1440 --height 900 --scale 1 --root DIR --root-sel CSS\n  --wait-for CSS --wait-ms MS --timeout 30000 --chrome PATH --allow-remote`);
    return;
  }
  const mode = convert ? 'both' : v.mode ?? positionals[0] ?? 'text';
  if (!v.out || positionals.length > 1 || (convert ? !positionals.length :
    (!v.page || (v.mode && positionals.length) || !['text', 'shot'].includes(mode)))) throw new Error(`Usage: ${usage}`);
  function number(value, name, min, max, integer = true) {
    const n = Number(value);
    if (!Number.isFinite(n) || (integer && !Number.isInteger(n)) || n < min || n > max) {
      throw new Error(`Invalid --${name}: ${value}`);
    }
    return n;
  }
  const w = number(v.width ?? v.w ?? 1440, 'width', 1, 16384);
  const h = number(v.height ?? v.h ?? 900, 'height', 1, 16384);
  const scale = number(v.scale ?? 1, 'scale', 0.1, 8, false);
  if (w * h * scale ** 2 > 64 * 1024 * 1024 || Math.min(w, h) * scale < 1) throw new Error('Invalid screenshot pixel count');
  const timeout = number(v.timeout ?? 30000, 'timeout', 1, 600000);
  const waitMs = number(v['wait-ms'] ?? 0, 'wait-ms', 0, timeout);
  const port = number(v.port ?? 4173, 'port', 1, 65535);
  const input = convert ? positionals[0] : v.page;
  if (/^[a-z]+:\/\//i.test(input)) throw new Error('Only local HTML files are supported');
  const target = convert ? path.resolve(input) : path.resolve(v.root || '.', input);
  const directory = convert && fs.statSync(target).isDirectory();
  const root = fs.realpathSync(v.root || (convert ? (directory ? target : path.dirname(target)) : '.'));
  const names = directory ? fs.readdirSync(target, { withFileTypes: true })
    .filter(entry => entry.isFile() && /\.html?$/i.test(entry.name))
    .map(entry => path.join(target, entry.name)).sort() : [target];
  if (!names.length) throw new Error(`No HTML files in ${target}`);
  const files = names.map(name => {
    if (!/\.html?$/i.test(name)) throw new Error(`Expected a local HTML file: ${name}`);
    return localFile(root, name);
  });
  return { mode, root, files, w, h, scale, timeout, waitMs, port, out: v.out, chrome: v.chrome,
    rootSel: v['root-sel'], waitFor: v['wait-for'], allowRemote: v['allow-remote'] };
}

module.exports = { parse };
