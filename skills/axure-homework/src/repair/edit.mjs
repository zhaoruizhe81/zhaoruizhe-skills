import { field, encodePayload, parsePayload } from '../../scripts/zee-rp/scripts/parse-payload.mjs';
import { readRecords, replaceRecords, encodeRecord } from '../../scripts/zee-rp/scripts/rp-records.mjs';
import { readRp } from '../../scripts/zee-rp/scripts/rp-read.mjs';
import { detectFileVersion } from '../../scripts/zee-rp/scripts/version.mjs';
import { transformFile } from '../core/io.mjs';

export function editRecords(buffer, select, edit) {
  const records = readRecords(buffer).filter(select);
  if (!records.length) throw new Error('找不到待修改的记录');
  const changes = [];
  for (const record of records) {
    const graph = parsePayload(record);
    if (edit(graph, record)) {
      changes.push({ record, raw: encodeRecord(record, record.strings, encodePayload(graph.roots)) });
    }
  }
  return replaceRecords(buffer, changes);
}

export function pageIndex(buffer, name) {
  const pages = readRp(buffer).pages.filter(p => p.name === name);
  if (pages.length !== 1 || pages[0].record == null) throw new Error(`页面不存在或重名 ${name}`);
  return pages[0].record;
}

export function intern(record, text) {
  const index = record.strings.indexOf(text);
  return { tag: 8, text, value: index === -1 ? record.strings.push(text) : index + 1 };
}

export function renamePages(buffer, rename) {
  return editRecords(buffer, r => r.className === 'Axure:DesignDocument', (graph, record) => {
    let changed = false;
    for (const obj of graph.objects.values()) {
      if (obj.className !== 'Axure:PackageInfo') continue;
      const pair = field(obj.body, 'package-id')?.values;
      if (!pair || record.strings[pair[0] - 1] !== 'Axure:Page') continue;
      const name = field(obj.body, 'package-name');
      if (name?.tag !== 8) throw new Error('页面名称结构异常');
      const text = rename(name.text);
      if (text !== name.text) {
        Object.assign(name, intern(record, text));
        changed = true;
      }
    }
    return changed;
  });
}

export function stripErrors(buffer, pageName, allow11 = false) {
  if (detectFileVersion(buffer) === 11 && !allow11) throw new Error('RP11 原生元件含有 Error 字段，确需实验时请显式传 --allow-rp11');
  const page = pageName === undefined ? null : pageIndex(buffer, pageName);
  const select = r => page === null ? ['Axure:Page', 'Axure:PanelState'].includes(r.className) : r.index === page;
  return editRecords(buffer, select, graph => {
    let removed = 0;
    for (const obj of graph.objects.values()) {
      if (!obj.className?.startsWith('Axure:DiagramObject:') && obj.className !== 'Axure:Repeater') continue;
      const entries = obj.body.entries;
      // 只去掉生成器附带的布尔假值。保留显式错误状态及同名业务字段。
      obj.body.entries = entries.filter(([k, v]) => !(k.text === 'Error' && v.tag === 25 && v.value === false));
      removed += entries.length - obj.body.entries.length;
    }
    return removed > 0;
  });
}

export function runEdit(usage, callback) {
  try {
    const [src, dst, ...args] = process.argv.slice(2);
    if (!src || !dst) throw new Error(usage);
    const path = transformFile(src, dst, buffer => callback(buffer, args));
    console.log(`已写入 ${path}`);
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}

export function stripCommand(onePage) {
  const usage = `参数 <src> <dst>${onePage ? ' <页面名>' : ''} [--allow-rp11]`;
  runEdit(usage, (buffer, args) => {
    const allow11 = args.at(-1) === '--allow-rp11';
    if (allow11) args.pop();
    if (args.length !== Number(onePage)) throw new Error(usage);
    return stripErrors(buffer, args[0], allow11);
  });
}
