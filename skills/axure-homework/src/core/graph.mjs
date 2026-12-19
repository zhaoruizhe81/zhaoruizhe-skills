import { readManifest, readRecords } from '../../scripts/zee-rp/scripts/rp-records.mjs';
import { parsePayload } from '../../scripts/zee-rp/scripts/parse-payload.mjs';
import { detectFileVersion } from '../../scripts/zee-rp/scripts/version.mjs';

export const ZERO_GUID = '0'.repeat(32);

// 保留文件内的字节序。槽位从 1 开始，全零 GUID 是有效空值，越界才返回 null。
export function resolveGuid(graph, value) {
    const slot = value?.value ?? value;
    if (!Number.isInteger(slot) || slot < 1) return null;
    const guid = graph.roots.find(n => n.tag === 0x1e)?.values?.[slot - 1];
    return typeof guid === 'string' && /^[0-9a-f]{32}$/i.test(guid) ? guid.toLowerCase() : null;
}

export function objectGuid(graph, object) {
    return resolveGuid(graph, object?.id);
}

function append(index, key, item) {
    if (!index.has(key)) index.set(key, []);
    index.get(key).push(item);
}

// readRecords 会跳过损坏的 gzip 成员。逐一对照清单里的记录偏移，排除缩略图等资源。
function missingRecords(manifest, records) {
    const offsets = new Map(records.map(r => [r.offset, r]));
    const parts = [];
    function visit(node, key) {
        for (const [part, relative] of Object.entries(node.parts ?? {})) {
            if (['package', 'DesignDocument', 'DocumentSettings'].includes(part) || part.endsWith('.version')) {
                parts.push({ key, part, offset: manifest.dataStart + 8 + relative });
            }
        }
        for (const [name, child] of Object.entries(node.children ?? {})) visit(child, name);
    }
    visit(manifest.value.root, 'root');
    const errors = [];
    parts.sort((a, b) => a.offset - b.offset).forEach(({ key, part, offset }, ordinal) => {
        const record = offsets.get(offset);
        if (!record || (!part.endsWith('.version') && !record.strings)) errors.push({ kind: 'unreadable-record', ordinal, key, part, offset,
            message: `清单第 ${ordinal + 1} 条 ${part} 记录在偏移 ${offset} 处读取失败` });
    });
    return errors;
}

function parseGraph(record) {
    const graph = parsePayload(record);
    const root = graph.roots.find(n => n.tag === 0xf);
    if (!graph.objects.has(root?.value)) throw new Error('缺少根对象');
    if (graph.roots.at(-1)?.tag !== 0x1c || graph.roots.at(-1).end !== graph.bytes) {
        throw new Error('记录尾标记缺失或载荷截断');
    }
    if (graph.roots.filter(n => n.tag === 0x1e).length !== 1) throw new Error('GUID 表缺失或重复');
    for (const node of graph.nodes) {
        if (node.tag === 8 && node.text === undefined) throw new Error(`字符串索引越界 #${node.value}`);
        if (node.tag !== 9) continue;
        if (graph.objects.get(node.id) !== node) throw new Error(`重复对象编号 #${node.id}`);
        if (!node.className || !objectGuid(graph, node)) throw new Error(`对象 #${node.id} 缺少类名或 GUID`);
    }
    return graph;
}

// 走完整语法树，包括根、映射键、内嵌对象及数组。每个引用只按其最近的所属对象登记一次。
function collectReferences(graph, record, references) {
    function visit(node, holder, field) {
        switch (node.tag) {
            case 9:
                visit(node.body, node.id, '$body');
                break;
            case 1:
                for (const [key, value] of node.entries) {
                    visit(key, holder, field);
                    visit(value, holder, key.text ?? field);
                }
                break;
            case 2:
                for (const item of node.items) visit(item, holder, field);
                break;
            case 3:
            case 0x16:
                references.push({ record, holder, field, tag: node.tag, target: node.value,
                    guid: resolveGuid(graph, node), start: node.start });
                break;
        }
    }
    for (const root of graph.roots) visit(root, null, '$root');
}

export function buildGraph(buffer) {
    const version = detectFileVersion(buffer);
    const manifest = readManifest(buffer);
    const records = readRecords(buffer);
    const parseErrors = missingRecords(manifest, records);
    const graphs = new Map(), byGuid = new Map(), reverse = new Map(), references = [];
    for (const record of records) {
        if (!record.strings) continue; // XML 版本记录没有对象载荷。
        const { index, className } = record;
        let graph;
        try {
            graph = parseGraph(record);
        } catch (error) {
            parseErrors.push({ kind: 'unparseable-record', record: index, className,
                message: error.message.split('; context ')[0].split('; last nodes ')[0] });
            continue;
        }
        graphs.set(index, graph);
        for (const object of graph.objects.values()) {
            const guid = objectGuid(graph, object);
            if (guid !== ZERO_GUID) append(byGuid, guid, { record: index, id: object.id, className: object.className });
        }
        collectReferences(graph, index, references);
    }

    // tag 3 是记录内对象编号。0x16 先在源记录解 GUID，再查所有实际声明该对象的记录。
    for (const edge of references) {
        const { record, tag, target, guid } = edge;
        const local = graphs.get(record).objects.get(target);
        edge.targets = [];
        if (target === 0 || guid === ZERO_GUID) continue;
        if (tag === 3) {
            if (local) edge.targets.push({ record, id: target, className: local.className });
        } else {
            const candidates = byGuid.get(guid) ?? [];
            const sameRecord = candidates.filter(t => t.record === record);
            edge.targets = sameRecord.length ? sameRecord : candidates;
        }
        for (const t of edge.targets) append(reverse, `${t.record}:${t.id}`, edge);
    }
    return { version, records, graphs, byGuid, references, reverse, parseErrors };
}
