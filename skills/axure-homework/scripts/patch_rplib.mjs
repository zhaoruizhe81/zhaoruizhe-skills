// 从 RP11 应用复制 Default.rplib 并把库页名改成 RP9 命名，供 zee-rp 克隆控件用
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { readRecords, encodeRecord, replaceRecord } from './zee-rp/scripts/rp-records.mjs';
import { parsePayload, encodePayload, field } from './zee-rp/scripts/parse-payload.mjs';
import { readRp } from './zee-rp/scripts/rp-read.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const SRC = '/Applications/Axure RP 11.app/Contents/Resources/DefaultSettings/Libraries/Default.rplib';
const FAKE = resolve(HERE, 'fake_rp9/Contents/Resources/DefaultSettings/Libraries');
const OUT = join(FAKE, 'Default.rplib');

const RENAME = { 'Text field': 'Text Field', 'Radio button': 'Radio Button', 'List box': 'List Box' };

mkdirSync(FAKE, { recursive: true });
let file = readFileSync(SRC);
const records = readRecords(file);
const docRecord = records.find(r => r.className === 'Axure:DesignDocument');
const graph = parsePayload(docRecord);
let renamed = [];
for (const o of graph.objects.values()) {
  if (o.className !== 'Axure:PackageInfo') continue;
  const nameNode = field(o.body, 'package-name');
  if (nameNode && nameNode.text && RENAME[nameNode.text]) {
    const newText = RENAME[nameNode.text];
    let idx = docRecord.strings.indexOf(newText);
    if (idx < 0) { idx = docRecord.strings.length; docRecord.strings.push(newText); }
    nameNode.value = idx + 1;
    nameNode.text = newText;
    renamed.push(newText);
  }
}
console.log('renamed:', renamed.join(', ') || '(none)');
if (renamed.length) {
  const payload = encodePayload(graph.roots);
  file = replaceRecord(file, docRecord, encodeRecord(docRecord, docRecord.strings, payload));
}
writeFileSync(OUT, file);
const summary = readRp(file, { path: OUT });
const names = summary.pages.map(p => p.name);
console.log('pages:', names.length, '| has Text Field:', names.includes('Text Field'));
if (!names.includes('Text Field')) throw new Error('rename failed');
console.log('OK ->', OUT);
