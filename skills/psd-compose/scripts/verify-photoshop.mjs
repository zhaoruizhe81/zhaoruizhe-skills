#!/usr/bin/env node
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { parseArgs } from 'node:util';
import { pathToFileURL } from 'node:url';
import { loadImage } from '@napi-rs/canvas';
import { structure } from './photopea-structure.mjs';
import { pending, inspectStructure, inspectRender, exitCode } from './acceptance.mjs';

// ExtendScript (ES3). Only the isolated temporary document may be saved or closed.
export function jsx(dir) {
  const file = name => `new File(${JSON.stringify(path.join(dir, name))})`;
  return `(function () {
    var dialogs = app.displayDialogs, doc, previous = app.documents.length ? app.activeDocument : null;
    try {
      app.displayDialogs = DialogModes.NO;
      doc = app.open(${file('input.psd')});
      if (doc.fullName.fsName !== ${file('input.psd')}.fsName) { doc = null; throw Error('unexpected document'); }
      var options = new PhotoshopSaveOptions();
      options.layers = true;
      doc.saveAs(${file('roundtrip.psd')}, options, true, Extension.LOWERCASE);
      doc.saveAs(${file('render.png')}, new PNGSaveOptions(), true, Extension.LOWERCASE);
    } finally {
      try { if (doc) doc.close(SaveOptions.DONOTSAVECHANGES); }
      finally { app.displayDialogs = dialogs; if (previous) app.activeDocument = previous; }
    }
  })();`;
}

function run(dir, timeout) {
  const script = path.join(dir, 'verify.jsx');
  fs.writeFileSync(script, jsx(dir));
  const opts = { timeout, encoding: 'utf8', windowsHide: true };
  if (process.platform === 'darwin') {
    const app = 'com.adobe.Photoshop';
    execFileSync('/usr/bin/osascript', ['-e', `POSIX path of (path to application id "${app}")`], { ...opts, stdio: 'pipe' });
    execFileSync('/usr/bin/osascript', ['-e', `on run argv
      set f to POSIX file (item 1 of argv) as alias
      set sourceText to read f as «class utf8»
      tell application id "${app}" to do javascript sourceText
    end run`, script], opts);
  } else if (process.platform === 'win32') {
    execFileSync('powershell.exe', ['-NoProfile', '-NonInteractive', '-Command',
      "$ErrorActionPreference='Stop'; $psApp=New-Object -ComObject Photoshop.Application; $psApp.DoJavaScriptFile($env:PSQ_JSX)"],
    { ...opts, env: { ...process.env, PSQ_JSX: script } });
  } else throw Error('Photoshop automation requires macOS or Windows');
}

export async function verify(input, options, execute = run) {
  const timeout = Number(options.timeout ?? 180000);
  if (!input || !/\.psd$/i.test(input) || !Number.isSafeInteger(timeout) || timeout <= 0) throw Error('expected input.psd and positive timeout');
  const out = path.resolve(options.out ?? input.replace(/\.psd$/i, '.photoshop.png'));
  if (!/\.png$/i.test(out) || [options.reference, input.replace(/\.psd$/i, '.preview.png')].some(f => f && path.resolve(f) === out))
    throw Error('expected separate output PNG');
  const bytes = fs.readFileSync(input), expected = structure(bytes);
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'psq-ps-'));
  try {
    fs.writeFileSync(path.join(dir, 'input.psd'), bytes);
    execute(dir, timeout);
    const actual = structure(fs.readFileSync(path.join(dir, 'roundtrip.psd')));
    const png = fs.readFileSync(path.join(dir, 'render.png'));
    const image = await loadImage(png);
    if (image.width !== expected.width || image.height !== expected.height) throw Error('Photoshop PNG size mismatch');
    const report = pending();
    inspectStructure(report, expected, actual);
    report.errors = report.differences;
    await inspectRender(report, input, png, { ...options, out });
    if (report.structurePass && report.visualStatus !== 'fail') {
      fs.mkdirSync(path.dirname(out), { recursive: true });
      const stage = fs.mkdtempSync(path.join(path.dirname(out), '.psq-ps-'));
      try {
        fs.writeFileSync(path.join(stage, 'render.png'), png);
        fs.renameSync(path.join(stage, 'render.png'), out);
        report.rendered = out;
      } finally { fs.rmSync(stage, { recursive: true, force: true }); }
    }
    return report;
  } finally { fs.rmSync(dir, { recursive: true, force: true }); }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    const str = { type: 'string' };
    const { values, positionals } = parseArgs({ allowPositionals: true, options: { out: str, reference: str, tolerance: str, timeout: str } });
    if (positionals.length !== 1) throw Error('usage: node verify-photoshop.mjs input.psd [--out rendered.png]');
    const report = await verify(positionals[0], values);
    console.log(JSON.stringify(report));
    process.exitCode = exitCode(report);
  } catch (error) {
    console.log(JSON.stringify({ ...pending(), error: error.message }));
    process.exitCode = 2;
  }
}
