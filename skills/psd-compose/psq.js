#!/usr/bin/env node
// psq - the single command: compose a declarative manifest into a layered PSD.
//   psq compose manifest.json -o out.psd
import { parseArgs } from 'node:util';
import path from 'node:path';
import { compose } from './lib/assemble.js';

const { positionals, values } = parseArgs({
  allowPositionals: true,
  options: { output: { type: 'string', short: 'o' } },
});

const [cmd, manifestPath] = positionals;
if (cmd !== 'compose' || !manifestPath) {
  console.error('usage: psq compose <manifest.json> [-o out.psd]');
  process.exit(2);
}

const out = values.output ?? path.basename(manifestPath, '.json') + '.psd';

try {
  const r = await compose(manifestPath, out);
  console.log(`memory: estimated ${r.memory.estimatedMiB} MiB / budget ${r.memory.budgetMiB} MiB`);
  for (const warning of r.warnings) console.error(`warning: ${warning}`);
  for (const l of r.layers) {
    const fx = l.effects === '-' ? '' : ` effects=${l.effects}`;
    const tx = l.text === '-' ? '' : ` text=${l.text}`;
    const placement = (l.clipping ? ' clipping=OK' : '') + (l.smartObject ? ' smartObject=OK' : '') +
      (l.artboard ? ' artboard=OK' : '') + (l.label !== 'none' ? ` label=${l.label}` : '') +
      (l.lock.length ? ` lock=${l.lock.join(',')}` : '') +
      (l.adjustment ? ` adjustment=${l.adjustment}` : '') + (l.filters ? ` filters=${l.filters}` : '') +
      (l.vectorMask || l.vectorFill ? ` paths=${l.vectorMask ?? 0} fill=${l.vectorFill ?? '-'} stroke=${l.vectorStroke ? 'on' : 'off'}` : '') +
      (l.bounds ? ` bounds=${l.bounds.join(',')}` : '');
    console.log(
      `  ${l.ok ? 'OK ' : 'BAD'} layer "${l.name}" blend=${l.blend} opacity=${l.opacity}${fx}${tx}${placement}`,
    );
  }
  console.log(`gate passed: ${r.out} (${r.width}x${r.height})`);
  console.log(`preview: ${r.preview}`);
} catch (err) {
  console.error(`compose failed: ${err.message}`);
  process.exit(1);
}
