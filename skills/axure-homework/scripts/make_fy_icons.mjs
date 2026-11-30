// 学生乙 元件绘制：把 submitted.rp 的 9 个 VectorShape 重画为新图标组
// 页名: Page 1 -> 元件绘制, 学生甲 -> 学生乙；字符串表重建去除原姓名
import { readFileSync, writeFileSync } from 'node:fs';
import { readRecords, encodeRecord, replaceRecord } from './zee-rp/scripts/rp-records.mjs';
import { parsePayload, encodePayload, field } from './zee-rp/scripts/parse-payload.mjs';

const SRC = 'submitted.rp';
const OUT = '学生乙_元件绘制.rp';

let file = readFileSync(SRC);

// ---------- 几何定义（归一化 0-1, y 向下, in/out = 手柄绝对坐标） ----------
const K = 0.5523;
function circlePts(cx, cy, r, hole = false) {
  const k = K * r;
  // 逆时针（屏幕坐标 y 向下）：底 → 右 → 顶 → 左，与 Axure 原生 Flow 圆绕向一致
  let pts = [
    [cx, cy + r, [cx - k, cy + r], [cx + k, cy + r]],
    [cx + r, cy, [cx + r, cy + k], [cx + r, cy - k]],
    [cx, cy - r, [cx + k, cy - r], [cx - k, cy - r]],
    [cx - r, cy, [cx - r, cy - k], [cx - r, cy + k]],
  ];
  if (hole) { pts = pts.slice().reverse(); for (const p of pts) { const t = p[2]; p[2] = p[3]; p[3] = t; } }
  return pts;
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
    { pts: circlePts(0.42, 0.42, 0.24, true) },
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
    { pts: circlePts(0.26, 0.37, 0.055, true) },
    { pts: circlePts(0.50, 0.37, 0.055, true) },
    { pts: circlePts(0.74, 0.37, 0.055, true) },
  ]},
  { name: '电池', x: 170, y: 630, subpaths: [
    { pts: [[0.04, 0.34], [0.86, 0.34], [0.86, 0.66], [0.04, 0.66]] },
    { pts: [[0.86, 0.42], [0.97, 0.42], [0.97, 0.58], [0.86, 0.58]] },
  ]},
  { name: '月亮', x: 460, y: 630, subpaths: [
    { pts: circlePts(0.50, 0.52, 0.46) },
    { pts: circlePts(0.74, 0.30, 0.38, true) },
  ]},
  { name: '旗帜', x: 750, y: 630, subpaths: [
    { pts: [[0.16, 0.04], [0.28, 0.04], [0.28, 0.96], [0.16, 0.96]] },
    { pts: [[0.28, 0.10], [0.90, 0.20], [0.68, 0.36], [0.90, 0.52], [0.28, 0.62]] },
  ]},
];
const TEAL_FILL = 4278190080 + 0x1F8A70; // #FF1F8A70

// ---------- payload 图操作 ----------
function walk(node, fn) {
  fn(node);
  if (node.tag === 1) for (const [k, v] of node.entries || []) { fn(k); walk(v, fn); }
  else if (node.tag === 2) for (const it of node.items || []) walk(it, fn);
  else if (node.tag === 9 && node.body) walk(node.body, fn);
}
function findEntry(body, key) {
  if (!body || body.tag !== 1) return null;
  for (const [k, v] of body.entries || []) if (k.text === key) return [k, v];
  return null;
}
function setString(rec, node, text) {
  let idx = rec.strings.indexOf(text);
  if (idx < 0) { idx = rec.strings.length; rec.strings.push(text); }
  node.value = idx + 1; node.text = text;
}
function rebuildStrings(rec, graph) {
  const refs = [];
  for (const root of graph.roots) walk(root, n => { if (n.tag === 8 && n.text != null) refs.push(n); });
  const seen = new Map();
  const next = [];
  for (const n of refs) {
    if (!seen.has(n.text)) { seen.set(n.text, next.length); next.push(n.text); }
    n.value = seen.get(n.text) + 1;
  }
  rec.strings.length = 0;
  for (const t of next) rec.strings.push(t);
}
function setMapV(mapNode, key, v) {
  for (const [k, vv] of mapNode.entries || []) if (k.text === key) { vv.value = v; return; }
  throw new Error('map key missing: ' + key);
}

// ---------- 阶段 A：图标手术（最后一个 Page 记录） ----------
{
  const recs = readRecords(file);
  const pages = recs.filter(r => r.className === 'Axure:Page');
  const rec = pages[pages.length - 1];
  const graph = parsePayload(rec);
  const objects = [...graph.objects.values()];
  const shapes = objects.filter(o => o.className === 'Axure:DiagramObject:VectorShape').sort((a, b) => a.id - b.id);
  const styles = objects.filter(o => o.className === 'Axure:Style');
  const styleById = new Map(styles.map(s => [s.id, s]));
  if (shapes.length !== ICONS.length) throw new Error(`shape 数不匹配: ${shapes.length}`);
  const S = t => { let i = rec.strings.indexOf(t); if (i < 0) { i = rec.strings.length; rec.strings.push(t); } return i + 1; };
  const k8 = t => ({ tag: 8, value: S(t), text: t });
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
  for (const [i, sh] of shapes.entries()) {
    const spec = ICONS[i];
    const [, cpNode] = findEntry(sh.body, 'ControlPoints');
    cpNode.items = spec.subpaths.map(sp => ({ tag: 2, items: sp.pts.map(pt) }));
    const msNode = findEntry(sh.body, 'MyStyle')[1];
    const st = styleById.get(msNode.value);
    if (!st) throw new Error('style 未找到: ' + msNode.value);
    const [, pl] = findEntry(st.body, 'PropList');
    for (const item of pl.items) {
      const [, nm] = findEntry(item, 'DOAName');
      if (!nm) continue;
      const [, val] = findEntry(item, 'Value');
      if (nm.value === 3221225577) { setMapV(val, 'Width', 170); setMapV(val, 'Height', 170); }       // Size
      else if (nm.value === 3221225573) { setMapV(val, 'X', spec.x); setMapV(val, 'Y', spec.y); }     // Location
      else if (nm.value === 3221225522) { val.value = 0; }                                            // rotation
      else if (nm.value === 3221225479) { const [, fc] = findEntry(val, 'fill-color'); fc.value = TEAL_FILL; } // Fill
    }
    const [, nb] = findEntry(sh.body, 'name-block');
    const tEntry = findEntry(nb, 'text');
    if (tEntry) setString(rec, tEntry[1], spec.name);
  }
  file = replaceRecord(file, rec, encodeRecord(rec, rec.strings, encodePayload(graph.roots)));
  console.log('阶段A完成: 9 图标已重画');
}

// ---------- 阶段 B：改名扫荡（逐 record，改动即重启循环防对象失效） ----------
for (;;) {
  let changed = false;
  const recs = readRecords(file);
  for (const rec of recs) {
    if (!rec.raw) continue;
    if (rec.className && rec.className.startsWith('xml:')) continue;
    let graph;
    try { graph = parsePayload(rec); } catch { continue; }
    let touched = false;
    for (const root of [...graph.roots, ...graph.objects.values()]) walk(root, n => {
      if (n.tag === 8 && n.text === '学生甲') { setString(rec, n, '学生乙'); touched = true; }
      else if (n.tag === 8 && n.text === 'Page 1') { setString(rec, n, '元件绘制'); touched = true; }
    });
    if (touched) {
          file = replaceRecord(file, rec, encodeRecord(rec, rec.strings, encodePayload(graph.roots)));
      console.log('阶段B改写:', rec.className);
      changed = true;
      break;
    }
  }
  if (!changed) break;
}

writeFileSync(OUT, file);
console.log('written', OUT, file.length, 'bytes');

const { readRp } = await import('./zee-rp/scripts/rp-read.mjs');
const summary = readRp(file, { path: OUT });
console.log('pages:', summary.pages.map(p => p.name).join(' | '), '| widgets:', summary.counts.widgets);
