import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { storage } from '../src/store.js';
import { tailLogs } from '../src/logs.js';

function fixture(t) {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), 'xxt-logs-'));
  t.after(() => fs.rmSync(home, {recursive:true, force:true}));
  return storage(home, () => {});
}

test('旧配置补齐默认值，日志参数只接受范围内整数', t => {
  const db = fixture(t);
  db.write('config', {retries:0});
  const cfg = db.config();
  assert.equal(cfg.retries, 0);
  assert.equal(cfg.logMaxBytes, 5242880);
  assert.equal(cfg.logBackups, 3);
  for (const [key, values] of Object.entries({
    logMaxBytes:[1023, 104857601, 1024.1, '1024'], logBackups:[-1, 11, 1.2, null],
  })) {
    for (const value of values) {
      db.write('config', {[key]:value});
      assert.throws(() => db.log('x'), new RegExp(key));
    }
  }
  db.write('config', {logMaxBytes:104857600, logBackups:10});
  assert.equal(db.config().logBackups, 10);
});

test('按 UTF-8 字节轮转，跨文件保序，账号隔离，缩减备份后清理旧文件', t => {
  const db = fixture(t);
  const other = storage(path.join(db.home, 'accounts', 'demo'), () => {});
  other.log('独立');
  db.write('config', {logMaxBytes:1024, logBackups:2});
  db.log('甲'.repeat(166));
  db.log('乙'.repeat(158));
  const file = path.join(db.home, 'run.log');
  assert.equal(fs.statSync(file).size, 1024);
  for (const mark of '丙丁戊') db.log(mark.repeat(180));
  assert.deepEqual(tailLogs(db.home, 10).map(line => line.at(-1)), ['丙','丁','戊']);
  assert.deepEqual(tailLogs(db.home, 2).map(line => line.at(-1)), ['丁','戊']);
  assert.equal(fs.existsSync(`${file}.3`), false);
  assert.equal(fs.statSync(file).mode & 0o077, 0);
  db.write('config', {logMaxBytes:1024, logBackups:0});
  db.log('己'.repeat(180));
  assert.equal(tailLogs(db.home, 10).length, 1);
  assert.match(tailLogs(other.home, 1)[0], /独立$/);
});

test('连续写入复用配置，显式刷新重新读取', t => {
  const db = fixture(t);
  db.config();
  fs.writeFileSync(path.join(db.home, 'config.json'), '{');
  db.log('a');
  db.log('b');
  assert.throws(() => db.config(), /读取失败/);
  db.remove('config');
  db.log('c');
  assert.equal(tailLogs(db.home, 3).length, 3);
});

test('有界读取历史文件，忽略残行和空行，写入和读取均脱敏', t => {
  const db = fixture(t);
  assert.deepEqual(tailLogs(db.home, 1), []);
  for (const n of [0, 1001, 1.5, NaN]) assert.throws(() => tailLogs(db.home, n), RangeError);
  const file = path.join(db.home, 'run.log');
  fs.writeFileSync(`${file}.2`, '旧记录\n');
  fs.writeFileSync(`${file}.1`, `https://example.test/${'密'.repeat(5000)}\r\n\n历史 HTTPS://example.test/token\x1b\n`);
  db.log('新\n记录 https://example.test/secret');
  assert.doesNotMatch(fs.readFileSync(file, 'utf8'), /secret/);
  const lines = tailLogs(db.home, 3);
  assert.deepEqual(lines.slice(0, 2), ['旧记录', '历史 [网址]']);
  assert.match(lines[2], /新 记录 \[网址\]$/);
});
