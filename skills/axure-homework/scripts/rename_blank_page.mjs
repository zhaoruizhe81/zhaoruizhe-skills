// 把空白 RP9 模板的页面改名为 Page 1（zee-rp 装配管线硬编码目标页名）
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { readRecords, encodeRecord, replaceRecord } from './zee-rp/scripts/rp-records.mjs';
import { parsePayload, encodePayload, field } from './zee-rp/scripts/parse-payload.mjs';
import { readRp } from './zee-rp/scripts/rp-read.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const SRC = resolve(HERE, 'blank_rp9.rp');
const OUT = resolve(HERE, 'blank_rp9_p1.rp');
const NEW_NAME = 'Page 1';

let file = readFileSync(SRC);
const records = readRecords(file);
const docRecord = records.find(r => r.className === 'Axure:DesignDocument');
const graph = parsePayload(docRecord);
let hit = 0;
for (const o of graph.objects.values()) {
  if (o.className !== 'Axure:PackageInfo') continue;
  const nameNode = field(o.body, 'package-name');
  if (nameNode && nameNode.text && nameNode.text !== NEW_NAME) {
    let idx = docRecord.strings.indexOf(NEW_NAME);
    if (idx < 0) { idx = docRecord.strings.length; docRecord.strings.push(NEW_NAME); }
    nameNode.value = idx + 1;
    nameNode.text = NEW_NAME;
    hit++;
  }
}
console.log('renamed PackageInfo count:', hit);
if (hit) {
  const payload = encodePayload(graph.roots);
  file = replaceRecord(file, docRecord, encodeRecord(docRecord, docRecord.strings, payload));
}
writeFileSync(OUT, file);
const summary = readRp(file, { path: OUT });
console.log('pages:', summary.pages.map(p => p.name).join(','), '| widgets:', summary.counts.widgets);
if (summary.pages.map(p => p.name).join(',') !== NEW_NAME) throw new Error('page rename failed');
console.log('OK ->', OUT);
