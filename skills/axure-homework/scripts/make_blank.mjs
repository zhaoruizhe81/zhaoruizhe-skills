// 从带内容的 RP9 单页工程剥出空白单页模板（供 zee-rp 生成管线做种子）
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { readRecords, encodeRecord, replaceRecord } from './zee-rp/scripts/rp-records.mjs';
import { parsePayload, encodePayload, field } from './zee-rp/scripts/parse-payload.mjs';
import { readRp } from './zee-rp/scripts/rp-read.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const SRC = resolve(HERE, process.argv[2] || 'template.rp');
const OUT = resolve(HERE, process.argv[3] || 'blank_rp9.rp');

const isWidget = o => o.className.startsWith('Axure:DiagramObject:') || o.className === 'Axure:Repeater';

const file = readFileSync(SRC);
const before = readRp(file, { path: SRC });
console.log('before:', JSON.stringify({ pages: before.counts.pages, widgets: before.counts.widgets, panelStates: before.counts.panelStates, problems: before.counts.problems }));

const records = readRecords(file);
const pageRecord = records.find(r => r.className === 'Axure:Page');
if (!pageRecord) throw new Error('no Axure:Page record');
const graph = parsePayload(pageRecord);
const pageObj = [...graph.objects.values()].find(o => o.className === 'Axure:Page');
if (!pageObj) throw new Error('no Axure:Page object in payload');
const diagram = graph.objects.get(field(pageObj.body, 'diagram')?.value);
if (!diagram) throw new Error('no diagram object');
const objectsField = field(diagram.body, 'diagram-objects');
console.log('diagram objects before:', objectsField.items.length);

// 1) 清空 diagram-objects 引用列表  2) 从 roots 剪掉全部 widget 对象节点
objectsField.items = [];
const kept = graph.roots.filter(n => !(n.tag === 9 && isWidget(n)));
console.log('roots before:', graph.roots.length, 'kept:', kept.length);

const payload = encodePayload(kept);
const raw = replaceRecord(file, pageRecord, encodeRecord(pageRecord, pageRecord.strings, payload));
writeFileSync(OUT, raw);

const after = readRp(raw, { path: OUT });
console.log('after:', JSON.stringify({ pages: after.counts.pages, widgets: after.counts.widgets, panelStates: after.counts.panelStates, problems: after.counts.problems, danglingRefs: after.counts.danglingRefs }));
if (after.counts.pages !== 1 || after.counts.widgets !== 0 || after.counts.panelStates !== 0 || after.counts.problems !== 0) throw new Error('not blank after strip');
console.log('OK ->', OUT);
