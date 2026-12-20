#!/usr/bin/env node
// node scripts/verify-photopea.mjs file.psd [--out rendered.png] [--timeout 180000]
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import http from 'node:http';
import { crc32 } from 'node:zlib';
import { randomUUID } from 'node:crypto';
import { execFile } from 'node:child_process';
import { promisify, parseArgs } from 'node:util';
import { differences, fontWarnings, structure } from './photopea-structure.mjs';
import { loadImage } from '@napi-rs/canvas';
import { comparison } from './pixel-diff.mjs';

// Run in the loopback parent, keeping the editor intact until the panel screenshot.
async function bridge() {
  const frame = document.querySelector('iframe');
  const origin = 'https://www.photopea.com';
  const post = async (url, body) => {
    const res = await fetch(url, { method: 'POST', body });
    if (!res.ok) throw Error(`${url} HTTP ${res.status}`);
  };
  let phase, last = null, binary;
  const status = () => JSON.stringify({ phase, last });
  function fail(error) {
    clearTimeout(timer);
    window.removeEventListener('message', receive);
    post('error', JSON.stringify({ phase, last, error: String(error) })).catch(console.error);
  }
  function send(next, command) {
    phase = next;
    binary = null;
    if (command) frame.contentWindow.postMessage(command, origin, command instanceof ArrayBuffer ? [command] : []);
  }
  async function receive(event) {
    if (event.source !== frame.contentWindow || event.origin !== origin) return;
    const data = event.data;
    last = data instanceof ArrayBuffer ? `${data.byteLength} bytes` : String(data).slice(0, 180);
    try {
      if (data !== 'done') {
        if (data instanceof ArrayBuffer) binary = data;
        await post('status', status());
        return;
      }
      const step = phase;
      phase = null;
      if (!step) return;
      await post('done', JSON.stringify({ phase: step, last }));
      if (step === 'handshake') {
        const res = await fetch('input');
        if (!res.ok) throw Error(`input HTTP ${res.status}`);
        send('open', await res.arrayBuffer());
      } else if (step === 'open' && document.body.dataset.edit === 'true') {
        const res = await fetch('edit');
        if (!res.ok) throw Error(`edit HTTP ${res.status}`);
        send('edit', await res.text());
      } else if (step === 'open' || step === 'edit') {
        send('structure', 'app.activeDocument.saveToOE("psd")');
      } else {
        if (!binary?.byteLength) throw Error(`${step}: missing ArrayBuffer`);
        await post(step, binary);
        if (step === 'structure') send('export', 'app.activeDocument.saveToOE("png")');
        else clearTimeout(timer);
      }
    } catch (error) { fail(error); }
  }
  const timer = setTimeout(() => fail('timeout'), Number(document.body.dataset.timeout));
  window.addEventListener('message', receive);
  send('handshake');
  frame.src = origin + '/#%7B%7D';
}

async function verifyPng(bytes, { width, height }) {
  if (bytes.subarray(0, 8).toString('hex') !== '89504e470d0a1a0a' ||
      bytes.subarray(-12).toString('hex') !== '0000000049454e44ae426082') throw Error('invalid PNG');
  for (let i = 8; i < bytes.length;) {
    const end = i + 8 + bytes.readUInt32BE(i);
    if (end + 4 > bytes.length || crc32(bytes.subarray(i + 4, end)) !== bytes.readUInt32BE(end)) throw Error('invalid PNG chunk');
    i = end + 4;
  }
  const image = await loadImage(bytes);
  if (image.width !== width || image.height !== height) throw Error(`PNG size ${image.width}x${image.height}, expected ${width}x${height}`);
}

async function main() {
  const str = { type: 'string' };
  const { values, positionals } = parseArgs({ allowPositionals: true, options: {
    out: str, timeout: str, 'expect-w': str, 'expect-h': str, 'expect-layers': str, close: { type: 'boolean' },
    'edit-layer': str, 'edit-text': str, reference: str, tolerance: str,
  } });
  const [input] = positionals;
  const timeout = Number(values.timeout ?? 180000);
  if (positionals.length !== 1 || !/\.psd$/i.test(input) || !Number.isSafeInteger(timeout) || timeout <= 0 || timeout > 2e9)
    throw Error('usage: node scripts/verify-photopea.mjs file.psd [--out rendered.png] [--timeout ms] [--expect-w N] [--expect-h N] [--expect-layers N]');
  const out = path.resolve(values.out ?? input.replace(/\.psd$/i, '.photopea.png'));
  if (!/\.png$/i.test(out)) throw Error('--out requires .png');
  const panel = out.replace(/\.png$/i, '.layers.png');
  const failure = out.replace(/\.png$/i, '.failed.png');
  const reference = path.resolve(values.reference ?? input.replace(/\.psd$/i, '.preview.png'));
  if ([out, panel, failure].some(file => file === reference || file === path.resolve(input.replace(/\.psd$/i, '.preview.png'))))
    throw Error('output collides with pixel reference or local preview');
  const bytes = fs.readFileSync(input);
  const expected = structure(bytes);
  let edit;
  if (values['edit-layer'] != null || values['edit-text'] != null) {
    const matches = expected.typography.filter(t => t.name === values['edit-layer']);
    if (matches.length !== 1 || !values['edit-text']) throw Error('--edit-layer requires a unique text layer and --edit-text');
    const { indices } = matches[0];
    const target = indices.map(i => `.layers[${i}]`).join('');
    let layer = expected;
    for (const i of indices) layer = (layer.children ?? layer.layers).at(-1 - i);
    layer.text = values['edit-text'].replace(/\r\n?/g, '\n');
    edit = `app.activeDocument${target}.textItem.contents=${JSON.stringify(layer.text.replaceAll('\n', '\r'))}`;
  }
  fs.mkdirSync(path.dirname(out), { recursive: true });
  const session = `psq-${randomUUID().slice(0, 12)}`;
  const cwd = fs.mkdtempSync(path.join(os.tmpdir(), 'psq-'));
  const report = { session, pass: false, fontWarnings: [], timings: {}, last: null };
  let phase = 'startup', start = Date.now(), timer, opened = false;
  function advance(next) {
    report.timings[phase] = Date.now() - start;
    console.error(`[${session}] ${phase} ${report.timings[phase]}ms last=${report.last}`);
    phase = next;
    start = Date.now();
  }
  async function cli(args, limit = 12000) {
    const { stdout } = await promisify(execFile)('playwright-cli', [`-s=${session}`, ...args], {
      cwd, timeout: limit, killSignal: 'SIGKILL',
    });
    if (/^### Error/m.test(stdout)) throw Error(stdout.slice(0, 500));
  }
  async function screenshot(dest) {
    const file = dest === failure ? 'failure.png' : 'panel.png';
    await cli(['screenshot', `--filename=${file}`], dest === failure ? 7000 : 30000);
    publish(dest, fs.readFileSync(path.join(cwd, file)));
  }
  function publish(dest, buffer) {
    const tmp = `${dest}.${session}`;
    fs.writeFileSync(tmp, buffer, { flag: 'wx' });
    try { fs.renameSync(tmp, dest); } finally { fs.rmSync(tmp, { force: true }); }
  }
  const prefix = `/${randomUUID()}/`;
  let complete, abort, expired = false;
  const result = new Promise((resolve, reject) => { complete = resolve; abort = reject; });
  const server = http.createServer(async (req, res) => {
    if (!req.url.startsWith(prefix) || expired) return res.writeHead(404).end();
    const route = req.url.slice(prefix.length);
    try {
      if (route === '') return res.writeHead(200, { 'Content-Type': 'text/html', 'Referrer-Policy': 'origin' }).end(
        `<!doctype html><link rel="icon" href="data:,"><body style="margin:0" data-timeout="${timeout}" data-edit="${!!edit}"><iframe style="border:0;width:100vw;height:100vh;display:block"></iframe><script>window.onload=()=>(${bridge})();</script>`);
      if (route === 'input') return res.end(bytes);
      if (route === 'edit' && edit) return res.end(edit);
      const chunks = [];
      for await (const chunk of req) chunks.push(chunk);
      const body = Buffer.concat(chunks);
      if (expired) return res.writeHead(410).end();
      if (route === 'structure') {
        if (phase !== 'structure') throw Error('unexpected structure response');
        const actual = structure(body);
        report.document = actual;
        report.inputTypography = expected.typography;
        report.fontWarnings = fontWarnings(expected.typography, actual.typography);
        report.differences = differences(expected, actual);
        if (report.differences.length) throw Error(`structure mismatch: ${report.differences.join('; ')}`);
        if (edit) {
          report.edited = out.replace(/\.png$/i, '.edited.psd');
          fs.writeFileSync(report.edited, body, { flag: 'wx' });
        }
        for (const [key, value] of [['expect-w', actual.width], ['expect-h', actual.height], ['expect-layers', actual.layers.length]]) {
          if (values[key] != null && Number(values[key]) !== value) throw Error(`${key}: got ${value}, expected ${values[key]}`);
        }
        advance('screenshot');
        // Force a layout pass after import so the virtualized layer panel repaints.
        await cli(['resize', '1440', '1000'], 30000);
        if (expired) return res.writeHead(410).end();
        await screenshot(panel);
        if (expired) return res.writeHead(410).end();
        report.panel = panel;
        advance('export');
      } else if (route === 'export') {
        if (phase !== 'export' || !report.panel) throw Error('missing verified structure or screenshot');
        await verifyPng(body, expected);
        complete(body);
      } else {
        const msg = JSON.parse(body);
        report.last = msg.last ?? report.last;
        if (route === 'error') abort(Error(msg.error));
        if (route === 'done' && ['handshake', 'open', 'edit'].includes(msg.phase))
          advance(msg.phase === 'handshake' ? 'open' : msg.phase === 'open' && edit ? 'edit' : 'structure');
      }
      res.end();
    } catch (error) { abort(error); res.writeHead(500).end(); }
  });
  try {
    await new Promise((resolve, reject) => server.once('error', reject).listen(0, '127.0.0.1', resolve));
    await cli(['open'], 30000);
    opened = true;
    await cli(['resize', '1440', '960']);
    advance('handshake');
    timer = setTimeout(() => abort(Error('outer timeout')), timeout + 15000);
    const [, png] = await Promise.all([cli(['goto', `http://127.0.0.1:${server.address().port}${prefix}`]), result]);
    report.pixelDiff = await comparison(input, png, values, !!edit);
    publish(out, png);
    report.rendered = out;
    report.pass = true;
  } catch (error) {
    report.error = `${phase}: ${error.message}`;
    expired = true;
    advance('diagnostics');
    if (opened) {
      try { await screenshot(failure); report.failure = failure; }
      catch (err) { report.screenshotError = err.message; }
    }
  } finally {
    clearTimeout(timer);
    advance('cleanup');
    server.close();
    server.closeAllConnections();
    try { await cli(['close'], 8000); }
    catch (err) { report.cleanupError = err.message; report.pass = false; }
    if (!report.pass) {
      const logs = path.join(cwd, '.playwright-cli');
      for (const file of fs.existsSync(logs) ? fs.readdirSync(logs) : []) {
        if (file.endsWith('.log')) report.console = fs.readFileSync(path.join(logs, file), 'utf8').slice(-1800);
      }
    }
    fs.rmSync(cwd, { recursive: true, force: true });
  }
  console.log(JSON.stringify(report));
  if (!report.pass) process.exitCode = 1;
}
main().catch(error => { console.error(error.message); process.exitCode = 2; });
