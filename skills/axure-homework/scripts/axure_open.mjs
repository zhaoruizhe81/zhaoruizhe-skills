#!/usr/bin/env node
import { openIsolated, publishIsolated } from '../src/runtime/isolated.mjs';

try {
  const [file, flag] = process.argv.slice(2);
  if (!file || process.argv.length > 4 || (flag !== undefined && flag !== '--publish-local')) throw new Error('用法 node scripts/axure_open.mjs <file.rp> [--publish-local]');
  const result = flag ? await publishIsolated(file) : openIsolated(file);
  console.log(JSON.stringify(result, null, 2));
  if (flag && result.status !== 'completed') process.exitCode = 1;
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
