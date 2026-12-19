import { readFileSync } from 'node:fs';
import { field } from '../../scripts/zee-rp/scripts/parse-payload.mjs';
import { audit } from '../audit/audit.mjs';
import { buildGraph, resolveGuid } from '../core/graph.mjs';
import { editRecords, runEdit } from './edit.mjs';

export function repairPaths(buffer, mappings) {
  if (!Array.isArray(mappings) || !mappings.length) throw new Error('需要非空引用映射数组');
  const { danglingExtref } = audit(buffer);
  const index = buildGraph(buffer);
  const edits = new Map();
  for (const { record, holder, from, to } of mappings) {
    if (![record, holder, from, to].every(Number.isSafeInteger) || record < 0 || holder < 1 || from < 1 || to < 1) {
      throw new Error('请按审计报告指定 record、holder、from 和目标 GUID 槽位 to');
    }
    const issue = danglingExtref.find(i => i.record === record && i.holder === holder &&
      i.field === 'object-id' && i.tag === 0x16 && i.target === from);
    const graph = index.graphs.get(record);
    if (!issue || graph?.objects.get(holder)?.className !== 'Axure:DiagramObjectPath') {
      throw new Error(`记录 ${record} #${holder} 与悬空交互路径不符`);
    }
    const candidates = index.byGuid.get(resolveGuid(graph, to)) ?? [];
    const local = candidates.filter(c => c.record === record);
    const targets = local.length ? local : candidates;
    const type = targets[0]?.className;
    if (targets.length !== 1 || !(type.startsWith('Axure:DiagramObject:') || type === 'Axure:Repeater')) {
      throw new Error(`目标槽位 ${to} 未唯一对应元件`);
    }
    if (issue.sources.some(s => /panel.*paths/i.test(s.field)) && type !== 'Axure:DiagramObject:DynamicPanel') {
      throw new Error('面板操作的目标必须是动态面板');
    }
    if (!edits.has(record)) edits.set(record, new Map());
    if (edits.get(record).has(holder)) throw new Error(`重复映射 ${record} #${holder}`);
    edits.get(record).set(holder, to);
  }
  return editRecords(buffer, r => edits.has(r.index), (graph, record) => {
    for (const [holder, to] of edits.get(record.index)) {
      field(graph.objects.get(holder).body, 'object-id').value = to;
    }
    return true;
  });
}

export function fixCommand() {
  const usage = '参数 <src> <dst> <映射.json>，映射为 [{"record":8,"holder":99,"from":987654,"to":42}]';
  runEdit(usage, (buffer, args) => {
    if (args.length !== 1) throw new Error(usage);
    return repairPaths(buffer, JSON.parse(readFileSync(args[0], 'utf8')));
  });
}
