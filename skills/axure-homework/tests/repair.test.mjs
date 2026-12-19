import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, linkSync, mkdtempSync, readFileSync, readdirSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { field, encodePayload } from '../scripts/zee-rp/scripts/parse-payload.mjs';
import { readRp } from '../scripts/zee-rp/scripts/rp-read.mjs';
import { audit } from '../src/audit/audit.mjs';
import { buildGraph } from '../src/core/graph.mjs';
import { transformFile, writeExclusive } from '../src/core/io.mjs';
import { validateBlank } from '../src/core/templates.mjs';
import { editRecords, renamePages, stripErrors } from '../src/repair/edit.mjs';
import { repairPaths } from '../src/repair/paths.mjs';

const fixture = fileURLToPath(new URL('./fixtures/quick-win-rp11.rp', import.meta.url));
const original = readFileSync(fixture);
const mapping = { record: 8, holder: 99, from: 987654, to: 42 };
const broken = editRecords(original, r => r.index === 8, graph => {
  field(graph.objects.get(99).body, 'object-id').value = mapping.from;
  return true;
});
function scratch(t) {
  const dir = mkdtempSync(join(tmpdir(), 'ax-repair-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  return dir;
}
function run(script, status, ...args) {
  const path = fileURLToPath(new URL(`../scripts/${script}.mjs`, import.meta.url));
  const result = spawnSync(process.execPath, [path, ...args], { encoding: 'utf8' });
  assert.equal(result.status, status, result.stderr + result.stdout);
}

test('修复只改一条已证实悬空的路径，保留合法跨记录与空 GUID', t => {
  const dir = scratch(t), src = join(dir, '损坏.rp'), map = join(dir, 'map.json');
  writeFileSync(src, broken);
  writeFileSync(map, JSON.stringify([mapping]));
  assert.equal(audit(broken).verdict, 'FAIL');
  const expected = buildGraph(original).graphs;
  for (const script of ['fix_one', 'fix_state1', 'fix_paths3']) {
    const out = join(dir, script + '.rp');
    run(script, 0, src, out, map);
    const result = readFileSync(out);
    assert.equal(audit(result).verdict, 'PASS');
    const actual = buildGraph(result).graphs;
    assert.equal(actual.size, expected.size);
    for (const [i, graph] of expected) assert.deepEqual(encodePayload(actual.get(i).roots), encodePayload(graph.roots));
  }
  assert.deepEqual(readFileSync(src), broken);
});

test('错误旧值、合法引用、非面板、空目标、重复映射都被拦截', () => {
  assert.throws(() => repairPaths(original, [{ ...mapping, from: 42 }]), /悬空/);
  for (const change of [{ from: 1 }, { holder: 98 }, { to: 23 }, { to: 3 }, { to: 999999 }]) {
    assert.throws(() => repairPaths(broken, [{ ...mapping, ...change }]), /悬空|动态面板|唯一/);
  }
  assert.throws(() => repairPaths(broken, [mapping, mapping]), /重复/);
});

test('同路径、硬链接、悬空链接、处理期间输出被抢占或源改变均保留原始数据', t => {
  const dir = scratch(t), src = join(dir, 'in'), dst = join(dir, 'out');
  writeFileSync(src, original);
  linkSync(src, join(dir, 'alias'));
  symlinkSync(dst, join(dir, 'dangling'));
  for (const name of ['in','alias','dangling']) assert.throws(() => transformFile(src, join(dir, name), b => b), /禁止覆盖/);
  assert.throws(() => transformFile(src, dst, () => broken), /新增 danglingExtref/);
  assert.equal(existsSync(dst), false);
  assert.throws(() => transformFile(src, dst, b => { writeExclusive(dst, 'other'); return b; }), /禁止覆盖/);
  assert.equal(readFileSync(dst, 'utf8'), 'other');
  assert.deepEqual(readFileSync(src), original);
  assert.throws(() => transformFile(src, join(dir, 'new'), b => { writeFileSync(src, 'changed'); return b; }), /输入文件已改变/);
  assert.deepEqual(readdirSync(dir).sort(), ['alias','dangling','in','out']);
});

test('RP11 原生 Error 默认保留，显式实验只移除假值', () => {
  assert.throws(() => stripErrors(original), /allow-rp11/);
  const input = editRecords(original, r => r.index === 8, graph => {
    field(graph.objects.get(42).body, 'Error').value = true;
    return true;
  });
  const after = audit(stripErrors(input, undefined, true));
  assert.deepEqual(after.errorFields.map(i => i.holder), [42]);
});

test('非空模板和版本错误均不落盘，缩略图裁剪后改名不影响四个导出配置', t => {
  const dir = scratch(t), out = join(dir, 'out.rp'), tmp = join(dir, 'trim.rp');
  run('make_blank', 1, fixture, out, '11');
  assert.equal(existsSync(out), false);
  run('trim_drive', 0, fixture, tmp);
  const blank = readFileSync(tmp);
  assert.equal(validateBlank(blank, 11), 11);
  const named = join(dir, 'named.rp');
  writeFileSync(named, renamePages(blank, () => '空白页'));
  assert.equal(readRp(readFileSync(named)).pages[0].name, '空白页');
  run('rename_blank_page', 1, named, out, '9');
  assert.equal(existsSync(out), false);
  run('rename_blank_page', 0, named, out, '11');
  const result = readFileSync(out);
  const doc = [...buildGraph(result).graphs.values()].flatMap(g => [...g.objects.values()]);
  const names = doc.filter(o => o.className === 'Axure:PackageInfo').map(o => field(o.body,'package-name').text);
  assert.deepEqual(names.sort(), ['CSV Report 1', 'HTML 1', 'Page 1', 'Print 1', 'Word Doc 1']);
  run('make_blank', 0, out, join(dir, 'copy.rp'), '11');
  assert.deepEqual(readFileSync(join(dir, 'copy.rp')), result);
});
