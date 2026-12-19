import { statSync } from 'node:fs';
import { isAbsolute, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { pageNodes } from './tree.mjs';
import { checkCommerce } from './profiles/commerce.mjs';

const assets = fileURLToPath(new URL('../../scripts/zee-rp/assets/mobile-primitives/', import.meta.url));
const isFile = path => statSync(path, { throwIfNoEntry: false })?.isFile();

function checkImage({ src, where }, dir, report) {
  if (typeof src !== 'string' || !src.trim()) return report.errors.push(`[图片无 src] ${where}`);
  const name = src.trim();
  if (/^(?:https?:\/\/|data:image\/)/i.test(name)) return report.warns.push(`[图片需复核] ${where} 非本地图片`);
  const path = resolve(dir, name);
  if (isFile(path)) return;
  // 对齐引擎 load_image_asset 的内置图标和手机壳别名。
  if (!isAbsolute(name) && !name.split(/[\\/]/).includes('..')) {
    const candidates = [name, `icons/${name}`, `icons/icon-${name}.png`,
      ...['iphone-x-black', 'iphone-x-white', 'iphone-6-8'].map(k => `shells/${k}/${name}`)];
    if (candidates.some(c => isFile(join(assets, c)))) return;
  }
  report.errors.push(`[图片丢失] ${where} ${path}`);
}

function checkBox(node, palette, report) {
  const { w, h, where, children, text, opacity } = node;
  const radius = node.radius ?? node.rounded ?? node.borderRadius;
  const token = node.fill ?? node.bg ?? node.background;
  const fill = typeof token === 'string' && token.startsWith('$') ? palette?.[token.slice(1)] : token;
  if (!Number.isFinite(w) || !Number.isFinite(h) || typeof fill !== 'string' || opacity === 0) return;
  if (/^#(?:EEEEEE|E5E5E5|CCCCCC|DDDDDD|D9D9D9|F0F0F0)(?:FF)?$/i.test(fill) && w * h > 8000) {
    report.warns.push(`[占位灰块] ${where} ${w}x${h} fill=${fill}，请确认用途`);
  }
  if (children.length || text != null || node.title || node.icon || node.gradient || opacity < 1) return;
  if (/^#[\da-f]{6}(?:ff)?$/i.test(fill) && w >= 24 && w <= 72 && Math.abs(w - h) <= 2 && radius >= 8) {
    report.errors.push(`[色块占位] ${where} ${w}x${h} 纯色 ${fill} 圆角 ${radius}`);
  }
}

export function checkSpec(spec, dir, { profile = 'auto' } = {}) {
  if (!['auto', 'generic', 'commerce'].includes(profile)) throw new Error(`未知检查模式 ${profile}`);
  const report = { pages: 0, nodes: 0, errors: [], warns: [] };
  if (!Array.isArray(spec?.pages) || !spec.pages.length) {
    report.errors.push('[spec 无效] pages 必须是非空数组');
    return report;
  }
  report.pages = spec.pages.length;
  spec.pages.forEach((page, index) => {
    const nodes = pageNodes(spec, page, index, report.errors);
    report.nodes += nodes.length;
    for (const node of nodes) {
      if (node.type === 'image') checkImage(node, dir, report);
      if (['box', 'card', 'stack', 'row', 'column', 'grid'].includes(node.type)) checkBox(node, spec.palette, report);
    }
    if (profile !== 'generic') checkCommerce(page, nodes, spec.variables, report, profile === 'commerce');
  });
  return report;
}
