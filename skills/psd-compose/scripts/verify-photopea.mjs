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
import { differences, structure } from './photopea-structure.mjs';
import { planEdit, editRadius, inspectEdit } from './photopea-edit.mjs';
import { loadImage } from '@napi-rs/canvas';
import { pending, inspectStructure, inspectRender, exitCode } from './acceptance.mjs';

// Run in the loopback parent, keeping the editor intact until the panel screenshot.
async function bridge() {
  const frame = document.querySelector('iframe');
  const origin = 'https://www.photopea.com';
  const post = async (url, body) => {
    const res = await fetch(url, { method: 'POST', body });
    if (!res.ok) throw Error(`${url} HTTP ${res.status}`);
  };
  const get = async route => {
    const res = await fetch(route);
    if (!res.ok) throw Error(`${route} HTTP ${res.status}`);
    return res;
  };
  let phase, last = null;
  const deadline = Date.now() + Number(document.body.dataset.timeout);
  async function send(step, command) {
    phase = step;
    await post('step', JSON.stringify({ phase, last }));
    if (command === 'filter-dialog') return post('filter-dialog');
    return new Promise((resolve, reject) => {
      let binary, settle;
      const timeout = setTimeout(() => finish(Error('timeout')), deadline - Date.now());
      function finish(error) {
        clearTimeout(timeout);
        clearTimeout(settle);
        window.removeEventListener('message', receive);
        if (error) reject(error);
        else resolve(binary);
      }
      function receive(event) {
        if (event.source !== frame.contentWindow || event.origin !== origin) return;
        const data = event.data;
        if (data instanceof ArrayBuffer) binary = data;
        if (data !== 'done') {
          last = binary ? `${binary.byteLength} bytes` : String(data).slice(0, 180);
          post('status', JSON.stringify({ phase, last })).catch(console.error);
          return;
        }
        // Opening a smart-object child can emit two done messages in succession.
        if (step.startsWith('edit-')) {
          clearTimeout(settle);
          settle = setTimeout(finish, 150);
        } else finish();
      }
      window.addEventListener('message', receive);
      if (!command) frame.src = origin + '/#%7B%7D';
      else frame.contentWindow.postMessage(command, origin, command instanceof ArrayBuffer ? [command] : []);
    });
  }
  async function output(step, type) {
    const binary = await send(step, `app.activeDocument.saveToOE("${type}")`);
    if (!binary?.byteLength) throw Error(`${step}: missing ArrayBuffer`);
    await post(step, binary);
    return binary;
  }
  try {
    await send('handshake');
    await send('open', await (await get('input')).arrayBuffer());
    if (document.body.dataset.edit === 'true') {
      await output('original', 'png');
      const steps = await (await get('edit')).json();
      for (const [i, step] of steps.entries())
        await send(`edit-${i}`, step === 'replacement' ? await (await get(step)).arrayBuffer() : step);
      const saved = await output('saved', 'psd');
      await output('changed', 'png');
      await send('close-copy', 'app.activeDocument.close(SaveOptions.DONOTSAVECHANGES)');
      await send('reopen', saved);
    }
    await output('structure', 'psd');
    await output('export', 'png');
  } catch (error) { await post('error', JSON.stringify({ phase, last, error: String(error) })); }
}

async function verifyPng(bytes, { width, height }) {
  if (bytes.length < 32 || bytes.subarray(0, 8).toString('hex') !== '89504e470d0a1a0a' ||
      bytes.subarray(-12).toString('hex') !== '0000000049454e44ae426082') throw Error('invalid PNG');
  if (bytes.readUInt32BE(16) !== width || bytes.readUInt32BE(20) !== height) throw Error('unexpected PNG dimensions');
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
    'edit-layer': str, 'edit-text': str, 'edit-mask': str, 'edit-smart': str, 'edit-blur': str, reference: str, tolerance: str,
  } });
  const [input] = positionals;
  const timeout = Number(values.timeout ?? 180000);
  if (positionals.length !== 1 || !/\.psd$/i.test(input) || !Number.isSafeInteger(timeout) || timeout <= 0 || timeout > 2e9)
    throw Error('usage: node scripts/verify-photopea.mjs file.psd [--out rendered.png] [--timeout ms] [--expect-w N] [--expect-h N] [--expect-layers N] [--reference approved.png] [--tolerance N] [--edit-layer NAME (--edit-text TEXT | --edit-smart file.png | --edit-mask enabled|disabled | --edit-blur N)]');
  const out = path.resolve(values.out ?? input.replace(/\.psd$/i, '.photopea.png'));
  if (!/\.png$/i.test(out)) throw Error('--out requires .png');
  const panel = out.replace(/\.png$/i, '.layers.png');
  const failure = out.replace(/\.png$/i, '.failed.png');
  const reference = path.resolve(values.reference ?? input.replace(/\.psd$/i, '.preview.png'));
  const heatmap = out.replace(/\.png$/i, '.diff.png');
  const sources = [reference, input.replace(/\.psd$/i, '.preview.png'), values['edit-smart']].filter(Boolean).map(f => path.resolve(f));
  if ([out, panel, failure, heatmap].some(file => sources.includes(file)))
    throw Error('output collides with pixel reference or local preview');
  const bytes = fs.readFileSync(input);
  const expected = structure(bytes);
  const edit = await planEdit(expected, bytes, values);
  const editedPath = out.replace(/\.png$/i, '.edited.psd');
  if (edit && fs.existsSync(editedPath)) throw Error(`edited copy already exists: ${editedPath}`);
  let saved, reopened, originalPng, editedPng;
  fs.mkdirSync(path.dirname(out), { recursive: true });
  const session = `psq-${randomUUID().slice(0, 12)}`;
  const cwd = fs.mkdtempSync(path.join(os.tmpdir(), 'psq-'));
  const report = { session, ...pending(!!edit), timings: {}, last: null };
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
      if (route === 'edit' && edit) return res.end(JSON.stringify(edit.steps));
      if (route === 'replacement' && edit?.replacement) return res.end(edit.replacement.data);
      const chunks = [];
      for await (const chunk of req) chunks.push(chunk);
      const body = Buffer.concat(chunks);
      if (expired) return res.writeHead(410).end();
      if (route === 'filter-dialog' && edit?.kind === 'blur') {
        await cli(['run-code', `async page=>(${editRadius})(page,${edit.radius})`], 30000);
      } else if (route === 'original' || route === 'changed') {
        await verifyPng(body, expected);
        if (route === 'original') originalPng = body;
        else editedPng = body;
      } else if (route === 'saved') {
        const document = structure(body);
        saved = { document, bytes: body, errors: differences(expected, document) };
      } else if (route === 'structure') {
        if (phase !== 'structure') throw Error('unexpected structure response');
        const actual = structure(body);
        report.document = actual;
        report.inputTypography = expected.typography;
        inspectStructure(report, expected, actual);
        for (const [key, value] of [['expect-w', actual.width], ['expect-h', actual.height], ['expect-layers', actual.layers.length]]) {
          if (values[key] != null && Number(values[key]) !== value) report.differences.push(`${key}: got ${value}, expected ${values[key]}`);
        }
        report.structurePass = !report.differences.length;
        if (edit) reopened = body;
        advance('screenshot');
        // Force a layout pass after import so the virtualized layer panel repaints.
        await cli(['resize', '1440', '1000'], 30000);
        if (expired) return res.writeHead(410).end();
        await screenshot(panel);
        if (expired) return res.writeHead(410).end();
        report.panel = panel;
      } else if (route === 'export') {
        if (phase !== 'export' || !report.panel) throw Error('missing verified structure or screenshot');
        await verifyPng(body, expected);
        complete(body);
      } else {
        const msg = JSON.parse(body);
        report.last = msg.last ?? report.last;
        if (route === 'error') abort(Error(msg.error));
        if (route === 'step') advance(msg.phase);
      }
      res.end();
    } catch (error) { abort(error); res.writeHead(500).end(); }
  });
  try {
    await new Promise((resolve, reject) => server.once('error', reject).listen(0, '127.0.0.1', resolve));
    await cli(['open'], 30000);
    opened = true;
    await cli(['resize', '1440', '960']);
    advance('navigation');
    timer = setTimeout(() => abort(Error('outer timeout')), timeout + 15000);
    const [, png] = await Promise.all([cli(['goto', `http://127.0.0.1:${server.address().port}${prefix}`]), result]);
    if (edit) await inspectEdit(report, edit, saved, reopened, originalPng, editedPng, png);
    await inspectRender(report, input, png, { ...values, out }, !!edit);
    if (report.structurePass && report.visualStatus !== 'fail' && report.editabilityStatus !== 'fail') {
      if (edit) {
        fs.writeFileSync(editedPath, saved.bytes, { flag: 'wx' });
        report.edited = editedPath;
      }
      publish(out, png);
      report.rendered = out;
    }
  } catch (error) {
    report.pass = false;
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
  process.exitCode = exitCode(report);
}
main().catch(error => { console.log(JSON.stringify({ ...pending(), error: error.message })); process.exitCode = 2; });
