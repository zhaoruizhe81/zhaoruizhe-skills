#!/usr/bin/env node
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { checkSpec } from '../src/quality/spec.mjs';

function main(args) {
  let specPath, rpPath, profile;
  for (let i = 0; i < args.length; i++) {
    const arg = args[i];
    if (arg === '--rp' && !rpPath && args[i + 1] && !args[i + 1].startsWith('-')) rpPath = args[++i];
    else if (arg === '--profile' && !profile && ['auto','generic','commerce'].includes(args[i + 1])) profile = args[++i];
    else if (arg && !arg.startsWith('-') && !specPath) specPath = arg;
    else return usage();
  }
  if (!specPath) return usage();
  return run(specPath, rpPath, profile);
}

function usage() {
  console.error('usage: node check_ui_quality.mjs <spec.json> [--rp <file.rp>] [--profile auto|generic|commerce]');
  return 2;
}

async function run(specPath, rpPath, profile) {
  let report;
  try {
    report = checkSpec(JSON.parse(readFileSync(specPath, 'utf8')), dirname(resolve(specPath)), { profile });
  } catch (error) {
    report = { pages: 0, nodes: 0, errors: [`[spec 无效] ${specPath} ${error.message}`], warns: [] };
  }
  const { pages, nodes, errors, warns } = report;
  console.log(`pages=${pages} nodes=${nodes}`);
  if (rpPath) {
    try {
      const { checkRp } = await import('../src/quality/rp.mjs');
      const rp = checkRp(readFileSync(rpPath));
      errors.push(...rp.errors);
      warns.push(...rp.warns);
      console.log(`RP${rp.version} vectors=${rp.vectors} rounded=${rp.rounded}`);
    } catch (error) {
      errors.push(`[RP 读取失败] ${rpPath} ${error.message}`);
    }
  }
  if (warns.length) console.log('\nWARN:\n  ' + warns.join('\n  '));
  if (errors.length) console.log('\nFAIL:\n  ' + errors.join('\n  '));
  console.log(`\nRESULT: ${errors.length ? 'FAIL' : 'PASS'} (${errors.length} errors, ${warns.length} warns)`);
  return errors.length ? 1 : 0;
}

process.exitCode = await main(process.argv.slice(2));
