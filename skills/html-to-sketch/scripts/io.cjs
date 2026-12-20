const fs = require('node:fs');
const path = require('node:path');
const { randomUUID } = require('node:crypto');
const { setTimeout: delay } = require('node:timers/promises');

function readJson(file) {
  try {
    return JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(fs.readFileSync(file)));
  } catch (error) {
    throw new Error(`${file}: ${error.message}`, { cause: error });
  }
}

function checkOutput(file, inputs) {
  const target = fs.lstatSync(file, { throwIfNoEntry: false });
  if (!target) return;
  if (!target.isFile()) throw new Error(`Output must be a regular file: ${file}`);
  for (const input of inputs) {
    const source = fs.statSync(input);
    if (source.dev === target.dev && source.ino === target.ino) {
      throw new Error(`Output would overwrite input: ${input}`);
    }
  }
}

async function writeOutput(file, data, inputs) {
  checkOutput(file, inputs);
  const dir = path.dirname(path.resolve(file));
  fs.mkdirSync(dir, { recursive: true });
  const temp = path.join(dir, `.h2s-${randomUUID()}.tmp`);
  const handle = await fs.promises.open(temp, 'wx');
  try {
    try {
      const bytes = Buffer.isBuffer(data) ? data : Buffer.from(data);
      const chunk = 4 * 1024 * 1024;
      for (let start = 0; start < bytes.length; start += chunk) {
        if (start && bytes.length >= 200 * 1024 * 1024) await delay(200);
        await handle.writeFile(bytes.subarray(start, start + chunk));
      }
      await handle.sync();
    } finally {
      await handle.close();
    }
    await fs.promises.rename(temp, file);
  } catch (error) {
    await fs.promises.rm(temp, { force: true });
    throw error;
  }
}

function run(main) {
  main(process.argv.slice(2)).then(result => {
    if (result) console.log(JSON.stringify(result));
  }).catch(error => {
    console.error(`[h2s] ${error.message}`);
    process.exitCode = 1;
  });
}

module.exports = { readJson, checkOutput, writeOutput, run };
