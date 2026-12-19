import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { audit } from '../src/audit/audit.mjs';
import { readRp } from '../scripts/zee-rp/scripts/rp-read.mjs';
import { readRecords } from '../scripts/zee-rp/scripts/rp-records.mjs';
import { checkRp } from '../src/quality/rp.mjs';
import { checkSpec } from '../src/quality/spec.mjs';

const root = fileURLToPath(new URL('../', import.meta.url));
const example = join(root, 'scripts/zee-rp/examples/rp-language/booking.json');
for (const target of [9, 11]) test(`RP${target} 使用真实 MCP 生成预约流程并独立回读`, t => {
  const dir = realpathSync(mkdtempSync(join(tmpdir(), `ax-integration-${target}-`)));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const spec = { ...JSON.parse(readFileSync(example)), target };
  const source = join(dir, '预约.json'), output = join(dir, '预约.rp');
  const args = join(dir, 'input.json'), result = join(dir, 'result.json');
  assert.deepEqual(checkSpec(spec, dir).errors, []);
  writeFileSync(source, JSON.stringify(spec));
  writeFileSync(args, JSON.stringify(target === 9 ? { source, output } : { spec, output }));
  const run = spawnSync(process.execPath, [join(root, 'scripts/mcp_call.mjs'), 'generate_prototype', args, '--result', result],
    { cwd: dir, encoding: 'utf8', timeout: 135000 });
  assert.equal(run.status, 0, `${run.error ?? ''}\n${run.stderr}\n${run.stdout}`);
  const response = JSON.parse(readFileSync(result));
  assert.equal(response.status, 'completed');
  assert.equal(response.output, output);
  const buffer = readFileSync(output);
  const report = audit(buffer);
  assert.equal(report.version, target);
  assert.equal(report.verdict, 'PASS', JSON.stringify(report));
  assert.ok(report.crossRecordRefs.length >= 5);
  const { pages, counts } = readRp(buffer);
  assert.deepEqual(pages.map(p => p.name), spec.pages.map(p => p.name));
  assert.equal(counts.widgets, 32);
  assert.equal(counts.panelStates, 2);
  // readRp 的动作计数只覆盖页面层，另查成功面板内的复位文案。
  assert.equal(counts.actions, 13);
  const reset = readRecords(buffer).find(r => r.className === 'Axure:PanelState' && r.strings.includes('再预约一次'));
  assert.ok(reset?.strings.includes('等待填写'));
  const geometry = checkRp(buffer);
  assert.deepEqual(geometry.errors, []);
  assert.equal(geometry.rounded, 8);
});
