#!/usr/bin/env node
const { launch, capture } = require('./browser.cjs');
const { checkOutput, writeOutput, run } = require('./io.cjs');
const { parse } = require('./options.cjs');

async function main(argv) {
  const options = parse(argv, false);
  if (!options) return;
  const { files, mode, out } = options;
  const inputs = new Set(files);
  checkOutput(out, inputs);
  const browser = await launch(options);
  try {
    const { data, png } = await capture(browser, files[0], options, inputs);
    await writeOutput(out, png || JSON.stringify(data, null, 2), inputs);
    return png ? { out, mode, bytes: png.length } : { out, mode, layers: data.texts.length };
  } finally {
    await browser.close();
  }
}

run(main);
