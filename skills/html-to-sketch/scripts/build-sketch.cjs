#!/usr/bin/env node
const fs = require('node:fs');
const path = require('node:path');
const { readJson, run } = require('./io.cjs');
const { builder } = require('./archive.cjs');

async function main(args) {
  if (args.length !== 2) throw new Error('Usage: node scripts/build-sketch.cjs manifest.json out.sketch');
  const [manifest, out] = args;
  const cfg = readJson(manifest);
  if (!Array.isArray(cfg?.pages) || !cfg.pages.length) throw new Error('manifest.pages must be a nonempty array');
  const inputs = new Set([manifest]);
  function asset(name) {
    if (typeof name !== 'string' || !name) throw new Error('Missing asset path in manifest');
    const file = path.resolve(path.dirname(manifest), name);
    inputs.add(file);
    return file;
  }
  const output = builder(cfg);
  for (const page of cfg.pages) {
    const data = readJson(asset(page.text));
    const png = page.bg == null ? null : fs.readFileSync(asset(page.bg));
    output.add(page, data, png);
  }
  return output.save(out, inputs);
}

run(main);
