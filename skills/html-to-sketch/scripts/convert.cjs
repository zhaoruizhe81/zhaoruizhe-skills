#!/usr/bin/env node
const path = require('node:path');
const { builder } = require('./archive.cjs');
const { launch, capture } = require('./browser.cjs');
const { checkOutput, run } = require('./io.cjs');
const { parse } = require('./options.cjs');

async function main(argv) {
  const options = parse(argv, true);
  if (!options) return;
  const { files, out, w, h } = options;
  const inputs = new Set(files);
  checkOutput(out, inputs);
  const output = builder({ canvas: { w, h } });
  const browser = await launch(options);
  try {
    for (const file of files) {
      const { data, png } = await capture(browser, file, options, inputs);
      output.add({ name: path.parse(file).name }, data, png);
    }
  } finally {
    await browser.close();
  }
  return output.save(out, inputs);
}

run(main);
