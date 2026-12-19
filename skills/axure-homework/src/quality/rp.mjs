import { readRp } from '../../scripts/zee-rp/scripts/rp-read.mjs';
import { readRecords } from '../../scripts/zee-rp/scripts/rp-records.mjs';
import { field, parsePayload } from '../../scripts/zee-rp/scripts/parse-payload.mjs';

const RADIUS = 3221225543;
const GEOMETRY_MODE = 3221225552;

function hasCurve(point) {
  const path = field(point, 'Path');
  return ['LowerHandle', 'HigherHandle'].some(key => {
    const handle = field(point, key);
    const offsets = ['X', 'Y'].map(axis => field(handle ?? {}, axis)?.value - field(path ?? {}, axis)?.value);
    return offsets.every(Number.isFinite) && offsets.some(n => n !== 0);
  });
}

function inspectVector(graph, widget, record, report) {
  report.vectors++;
  const style = graph.objects.get(field(widget.body, 'MyStyle')?.value);
  const props = field(style?.body ?? {}, 'PropList')?.items ?? [];
  const get = key => field(props.find(p => field(p, 'DOAName')?.value === key) ?? {}, 'Value')?.value;
  const name = field(field(widget.body, 'name-block') ?? {}, 'text')?.text;
  const where = `record#${record.index} widget#${widget.id} ${name ?? ''}`;
  if (!style) return report.errors.push(`[圆角样式缺失] ${where} MyStyle`);
  const radius = get(RADIUS);
  if (radius === undefined || radius === 0) return;
  if (!Number.isFinite(radius) || radius < 0) return report.errors.push(`[圆角半径异常] ${where} radius=${radius}`);
  report.rounded++;
  const paths = field(widget.body, 'ControlPoints')?.items ?? [];
  const points = paths.flatMap(path => path.items ?? []);
  const detail = `${where} radius=${radius} ControlPoints=${points.length}`;
  if (get(GEOMETRY_MODE) === 0) report.errors.push(`[圆角模式异常] ${detail} DOAName=${GEOMETRY_MODE} 值为 0`);
  // 原生圆形可仅用四个曲线锚点。引擎对不超过半像素的圆角会主动退化为直线。
  if (!points.length || (radius > 0.5 && !points.some(hasCurve))) {
    report.errors.push(`[圆角几何异常] ${detail} 未找到有效曲线手柄`);
  }
}

export function checkRp(buffer) {
  const rp = readRp(buffer);
  const fatal = rp.problems.find(p => ['unreadable-record', 'unparseable-record', 'missing-page-record', 'unresolved-panel-state', 'dangling-ref'].includes(p.kind));
  if (fatal) throw new Error(fatal.message);
  if (!rp.pages.length) throw new Error('RP 中没有可读取的页面');
  const report = { version: rp.version, vectors: 0, rounded: 0, errors: [], warns: [] };
  for (const record of readRecords(buffer)) {
    if (!record.strings?.includes('Axure:DiagramObject:VectorShape')) continue;
    const graph = parsePayload(record);
    for (const widget of graph.objects.values()) {
      if (widget.className === 'Axure:DiagramObject:VectorShape') inspectVector(graph, widget, record, report);
    }
  }
  if (report.rounded) report.warns.push(`[圆角需实开确认] ${report.rounded} 处正半径，仍需在 Axure 画布和发布页核对外观`);
  return report;
}
