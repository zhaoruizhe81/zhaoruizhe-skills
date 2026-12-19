// 学生乙 元件绘制：把 submitted.rp 的 9 个 VectorShape 重画为新图标组
// 页名: Page 1 -> 元件绘制, 学生甲 -> 学生乙。只追加字符串并重定向引用。
import { parseArgs } from 'node:util';
import { transformFile } from '../src/core/io.mjs';
import { readRecords, encodeRecord, replaceRecords } from './zee-rp/scripts/rp-records.mjs';
import { parsePayload, encodePayload, field } from './zee-rp/scripts/parse-payload.mjs';
import { readRp } from './zee-rp/scripts/rp-read.mjs';

// ---------- 几何定义（归一化 0-1, y 向下, in/out = 手柄绝对坐标） ----------
const K = 0.5523;
function circlePts(cx, cy, r) {
  const k = K * r;
  // 逆时针（屏幕坐标 y 向下）：底 → 右 → 顶 → 左，与 Axure 原生 Flow 圆绕向一致
  return [
    [cx, cy + r, [cx - k, cy + r], [cx + k, cy + r]],
    [cx + r, cy, [cx + r, cy + k], [cx + r, cy - k]],
    [cx, cy - r, [cx + k, cy - r], [cx - k, cy - r]],
    [cx - r, cy, [cx - r, cy - k], [cx - r, cy + k]],
  ];
}

// 屏幕坐标系中外轮廓有向面积为负，孔洞为正。反转锚点时同时交换入、出手柄。
function oriented({ pts, hole = false }) {
  const area = pts.reduce((sum, [x, y], i) => {
    const [nx, ny] = pts[(i + 1) % pts.length];
    return sum + x * ny - nx * y;
  }, 0);
  return (area > 0) === hole ? pts : pts.slice().reverse().map(([x, y, low, high]) => [x, y, high, low]);
}
function starPts() {
  const cx = 0.5, cy = 0.55, R = 0.48, r = 0.20;
  const pts = [];
  for (let i = 0; i < 10; i++) {
    const a = (-90 + i * 36) * Math.PI / 180;
    const rad = i % 2 === 0 ? R : r;
    pts.push([cx + rad * Math.cos(a), cy + rad * Math.sin(a)]);
  }
  return pts;
}
const ICONS = [
  { name: '放大镜', x: 170, y: 170, subpaths: [
    { pts: circlePts(0.42, 0.42, 0.38) },
    { pts: circlePts(0.42, 0.42, 0.24), hole: true },
    { pts: [[0.663, 0.577], [0.983, 0.897], [0.897, 0.983], [0.577, 0.663]] },
  ]},
  { name: '心形', x: 460, y: 170, subpaths: [
    { pts: [
      [0.50, 0.30, [0.62, 0.16], [0.38, 0.16]],
      [0.26, 0.07, [0.40, 0.07], [0.12, 0.07]],
      [0.05, 0.40, [0.05, 0.23], [0.05, 0.58]],
      [0.50, 0.92, [0.16, 0.55], [0.84, 0.55]],
      [0.95, 0.40, [0.95, 0.58], [0.95, 0.23]],
      [0.74, 0.07, [0.88, 0.07], [0.60, 0.07]],
    ] },
  ]},
  { name: '五角星', x: 750, y: 170, subpaths: [{ pts: starPts() }]},
  { name: '闪电', x: 170, y: 400, subpaths: [
    { pts: [[0.62, 0.02], [0.16, 0.56], [0.44, 0.56], [0.34, 0.98], [0.84, 0.42], [0.54, 0.42]] },
  ]},
  { name: '水滴', x: 460, y: 400, subpaths: [
    { pts: [
      [0.50, 0.04, [0.66, 0.30], [0.34, 0.30]],
      [0.15, 0.62, [0.15, 0.38], [0.15, 0.80]],
      [0.50, 0.97, [0.32, 0.97], [0.68, 0.97]],
      [0.85, 0.62, [0.85, 0.80], [0.85, 0.38]],
    ] },
  ]},
  { name: '对话气泡', x: 750, y: 400, subpaths: [
    { pts: [[0.06, 0.12], [0.94, 0.12], [0.94, 0.62], [0.42, 0.62], [0.28, 0.90], [0.28, 0.62], [0.06, 0.62]] },
    { pts: circlePts(0.26, 0.37, 0.055), hole: true },
    { pts: circlePts(0.50, 0.37, 0.055), hole: true },
    { pts: circlePts(0.74, 0.37, 0.055), hole: true },
  ]},
  { name: '电池', x: 170, y: 630, subpaths: [
    { pts: [[0.04, 0.34], [0.86, 0.34], [0.86, 0.66], [0.04, 0.66]] },
    { pts: [[0.86, 0.42], [0.97, 0.42], [0.97, 0.58], [0.86, 0.58]] },
  ]},
  { name: '月亮', x: 460, y: 630, subpaths: [
    // 相交的两个圆会把月牙外部也填上颜色，沿内外弧构造单一闭合路径。
    { pts: [
      [0.54, 0.04, [0.36, 0.16], [0.24, 0.02]],
      [0.04, 0.50, [0.04, 0.24], [0.04, 0.75]],
      [0.50, 0.96, [0.25, 0.96], [0.74, 0.96]],
      [0.96, 0.56, [0.93, 0.78], [0.78, 0.69]],
      [0.44, 0.50, [0.58, 0.64], [0.31, 0.37]],
    ] },
  ]},
  { name: '旗帜', x: 750, y: 630, subpaths: [
    { pts: [[0.16, 0.04], [0.28, 0.04], [0.28, 0.96], [0.16, 0.96]] },
    { pts: [[0.28, 0.10], [0.90, 0.20], [0.68, 0.36], [0.90, 0.52], [0.28, 0.62]] },
  ]},
];
const TEAL_FILL = 4278190080 + 0x1F8A70; // #FF1F8A70

// ---------- payload 图操作 ----------
function str(rec, text) {
  let idx = rec.strings.indexOf(text);
  if (idx < 0) { idx = rec.strings.length; rec.strings.push(text); }
  return { tag: 8, value: idx + 1, text };
}

function drawIcons(rec, graph, widgets) {
  const shapes = widgets.map(w => graph.objects.get(w.id)).sort((a, b) => a.id - b.id);
  const k8 = t => str(rec, t);
  const int = value => ({ tag: 5, value });
  const f6 = v => ({ tag: 6, value: v });
  const b25 = v => ({ tag: 25, value: v });
  const m1 = entries => ({ tag: 1, entries });
  const xyMap = (x, y) => m1([[k8('X'), f6(x)], [k8('Y'), f6(y)]]);
  const pt = (p) => {
    const [x, y, hin, hout] = p;
    return m1([
      [k8('Path'), xyMap(x, y)],
      [k8('LowerHandle'), xyMap(hin ? hin[0] : NaN, hin ? hin[1] : NaN)],
      [k8('HigherHandle'), xyMap(hout ? hout[0] : NaN, hout ? hout[1] : NaN)],
      [k8('HigherSegmentExists'), b25(true)],
    ]);
  };
  const usedStyles = new Set();
  for (const [i, sh] of shapes.entries()) {
    const spec = ICONS[i];
    const cp = field(sh.body, 'ControlPoints');
    const label = field(field(sh.body, 'name-block') ?? {}, 'text');
    const style = graph.objects.get(field(sh.body, 'MyStyle')?.value);
    if (cp?.tag !== 2 || label?.tag !== 8 || style?.className !== 'Axure:Style' || usedStyles.has(style.id)) {
      throw new Error(`图形 #${sh.id} 缺少路径、名称或独立样式`);
    }
    usedStyles.add(style.id);
    Object.assign(label, k8(spec.name));
    cp.items = spec.subpaths.map(sp => ({ tag: 2, items: oriented(sp).map(pt) }));
    const props = field(style.body, 'PropList')?.items;
    if (!props) throw new Error(`图形 #${sh.id} 缺少 PropList`);
    // RP11 的稀疏样式可能未显式指定填充、位置等属性。
    function put(key, value) {
      const prop = m1([[k8('DOAName'), int(0xc0000000 + key)], [k8('Value'), value]]);
      const idx = props.findIndex(item => (field(item, 'DOAName')?.value & 0x3fffffff) === key);
      if (idx < 0) props.push(prop);
      else props[idx] = prop;
    }
    put(105, m1([[k8('Width'), f6(170)], [k8('Height'), f6(170)]]));
    put(101, xyMap(spec.x, spec.y));
    put(50, f6(0));
    put(7, m1([[k8('fill-type'), k8('solid')], [k8('fill-color'), int(TEAL_FILL)]]));
    put(15, f6(0));
  }
}

function redraw(file, pageName) {
  const summary = readRp(file);
  const vectors = page => page.widgets.filter(w => w.type === 'VectorShape');
  const pages = summary.pages.filter(page => (!pageName || page.name === pageName) && vectors(page).length === ICONS.length);
  if (pages.length !== 1) throw new Error(`需要唯一包含 9 个 VectorShape 的页面，匹配 ${pages.length} 页，可用 --page 指定`);
  const page = pages[0];
  const guidIndex = summary.sitemap.pages[summary.pages.indexOf(page)].guidIndex;
  const replacements = [];
  for (const record of readRecords(file)) {
    const target = record.index === page.record;
    const rename = page.name === 'Page 1' && record.className === 'Axure:DesignDocument';
    if (!target && !rename && !record.strings?.includes('学生甲')) continue;
    const graph = parsePayload(record);
    let changed = false;
    for (const node of graph.nodes) {
      if (node.tag === 8 && node.text === '学生甲') {
        Object.assign(node, str(record, '学生乙'));
        changed = true;
      }
    }
    if (rename) {
      const info = [...graph.objects.values()].find(o => o.className === 'Axure:PackageInfo' &&
        field(o.body, 'package-id')?.values?.[1] === guidIndex);
      const name = field(info?.body ?? {}, 'package-name');
      if (name?.text !== page.name) throw new Error('找不到目标页 PackageInfo');
      Object.assign(name, str(record, '元件绘制'));
      changed = true;
    }
    if (target) {
      drawIcons(record, graph, vectors(page));
      changed = true;
    }
    if (changed) replacements.push({ record, raw: encodeRecord(record, record.strings, encodePayload(graph.roots)) });
  }
  return replaceRecords(file, replacements);
}

try {
  const { values, positionals } = parseArgs({ allowPositionals: true, options: {
    page: { type: 'string' }, help: { type: 'boolean', short: 'h' },
  } });
  const usage = '用法 node make_fy_icons.mjs [submitted.rp] [学生乙_元件绘制.rp] [--page 页名]';
  if (positionals.length > 2) throw new Error(usage);
  if (values.help) console.log(usage);
  else {
    const [src = 'submitted.rp', dst = '学生乙_元件绘制.rp'] = positionals;
    const output = transformFile(src, dst, file => redraw(file, values.page));
    console.log('已重绘 9 个图标', output);
  }
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
