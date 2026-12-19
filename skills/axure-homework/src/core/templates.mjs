import { existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { detectFileVersion, versionSpec } from '../../scripts/zee-rp/scripts/version.mjs';
import { readRp } from '../../scripts/zee-rp/scripts/rp-read.mjs';
import { readRecords } from '../../scripts/zee-rp/scripts/rp-records.mjs';
import { audit } from '../audit/audit.mjs';

export function validateBlank(buffer, target, { requireName = true } = {}) {
  const version = detectFileVersion(buffer);
  if (version !== versionSpec(target).version) throw new Error(`需要 RP${target} 模板，文件实际为 RP${version}`);
  const { pages, counts } = readRp(buffer);
  const records = readRecords(buffer);
  const single = records.filter(r => r.className === 'Axure:Page').length === 1;
  if (!single || pages.length !== 1 || pages[0].record == null ||
      ['widgets','masters','panelStates','actions','interactions','problems','danglingRefs'].some(k => counts[k]) ||
      records.some(r => r.className === 'Axure:PanelState')) {
    throw new Error(`需要单页空白模板，检测到 ${pages.length} 页、${counts.widgets} 个元件、${counts.problems} 个问题`);
  }
  if (requireName && pages[0].name !== 'Page 1') throw new Error('请将空白模板的唯一页面命名为 Page 1');
  if (audit(buffer).verdict !== 'PASS') throw new Error('空白模板深度审计失败，请运行 audit_rp.mjs 检查');
  return version;
}

export function prepareTemplate(target = process.env.AXURE_TARGET_VERSION || 9) {
  const { version, templateEnv, defaultTemplate } = versionSpec(target);
  const local = fileURLToPath(new URL(`../../templates/blank_rp${version}_p1.rp`, import.meta.url));
  const path = resolve(process.env.AXURE_BLANK_TEMPLATE || process.env[templateEnv] || (existsSync(local) ? local : defaultTemplate));
  if (!existsSync(path)) throw new Error(`缺少 RP${version} 空白模板，请设置 ${templateEnv}，当前路径 ${path}`);
  validateBlank(readFileSync(path), version);
  return { path, version };
}
