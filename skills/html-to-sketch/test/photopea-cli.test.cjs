const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const { PNG } = require('pngjs');
const { canvasChanges } = require('../scripts/verify-photopea.cjs');

function temp(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'photopea-cli-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  return dir;
}

test('only differences within the editor canvas count, including failed restoration', t => {
  const dir = temp(t);
  const image = new PNG({ width: 4, height: 3 });
  image.data.fill(255);
  const save = name => fs.writeFileSync(path.join(dir, name + '.png'), PNG.sync.write(image));
  const bounds = { left: 1, top: 1, right: 3, bottom: 3 };
  save('import');
  image.data[0] = 0;
  save('restored');
  image.data[(1 * 4 + 1) * 4] = 0;
  save('edit');
  assert.deepEqual(canvasChanges(dir, bounds), { edited: 1, restored: 0 });
  save('restored');
  assert.deepEqual(canvasChanges(dir, bounds), { edited: 1, restored: 1 });
  assert.throws(() => canvasChanges(dir, { ...bounds, right: 5 }), /bounds/);
});

test('invalid archives fail before browser startup and produce distinct reports', t => {
  const dir = temp(t);
  const file = path.join(dir, '文件 名.sketch');
  const cli = path.resolve(__dirname, '../scripts/verify-photopea.cjs');
  fs.writeFileSync(file, 'invalid');
  for (let attempt = 0; attempt < 2; attempt++) {
    const result = spawnSync(process.execPath, [cli, file], { encoding: 'utf8', env: { ...process.env, PATH: '' } });
    assert.equal(result.status, 1);
    assert.match(result.stderr, /archive: /);
  }
  const reports = fs.readdirSync(dir).filter(name => name.startsWith('photopea-'));
  assert.equal(reports.length, 2);
  for (const name of reports) {
    const report = JSON.parse(fs.readFileSync(path.join(dir, name, 'report.json'), 'utf8'));
    assert.equal(report.status, 'failed');
    assert.equal(report.stage, 'archive');
  }
  assert.equal(fs.readFileSync(file, 'utf8'), 'invalid');
});
