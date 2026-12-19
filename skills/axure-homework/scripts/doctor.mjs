import { spawnSync } from 'node:child_process';
import { readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { detectFileVersion, settingsRoot, versionSpec } from './zee-rp/scripts/version.mjs';
import { prepareTemplate } from '../src/core/templates.mjs';

function check(label, inspect) {
  try {
    console.log(`✓ ${label} ${inspect()}`);
  } catch (error) {
    console.error(`✗ ${label} ${error.message}`);
    process.exitCode = 1;
  }
}

const target = process.argv[2] ?? 9;
check('Node', () => {
  if (Number(process.versions.node.split('.')[0]) < 20) throw new Error('需要 Node ≥ 20');
  return process.version;
});
const pkg = JSON.parse(readFileSync(new URL('../package.json', import.meta.url)));
for (const [name, version] of Object.entries(pkg.dependencies)) check(name, () => {
  const installed = JSON.parse(readFileSync(new URL(`../node_modules/${name}/package.json`, import.meta.url))).version;
  if (version !== installed) throw new Error(`需要 ${version}，当前 ${installed}，请执行 npm ci`);
  return installed;
});
check('Python', () => {
  const cmd = spawnSync('python3', ['-B', '-c', 'import sys,PIL,numpy,scipy,jsonschema; print(sys.version.split()[0], "Pillow", PIL.__version__)'], { encoding: 'utf8' });
  if (cmd.status !== 0) throw cmd.error ?? new Error(cmd.stderr.trim());
  return cmd.stdout.trim();
});
check('空白模板', () => prepareTemplate(target).path);
check('Axure 资源', () => {
  const { version } = versionSpec(target);
  const dir = settingsRoot(version);
  const lib = join(process.env.AXURE_LIBRARY_ROOT || join(dir, 'Libraries'), 'Default.rplib');
  if (!statSync(lib).isFile() || detectFileVersion(readFileSync(lib)) !== version) throw new Error(`请使用 RP${version} 原生库 ${lib}`);
  return dir;
});
