import { buildGraph, objectGuid, resolveGuid, ZERO_GUID } from '../core/graph.mjs';
import { encodePayload, field, walkNodes } from '../../scripts/zee-rp/scripts/parse-payload.mjs';
import { encodeRecord, replaceRecords } from '../../scripts/zee-rp/scripts/rp-records.mjs';
import { readRp } from '../../scripts/zee-rp/scripts/rp-read.mjs';

const isWidget = o => o.className.startsWith('Axure:DiagramObject:') || o.className === 'Axure:Repeater';
const refIn = (set, n) => n.tag === 3 && set.has(n.value);
const guidTags = new Set([0x11, 0x14, 0x16]);

function refs(body) {
    const ids = [];
    walkNodes([body], n => { if (n.tag === 3) ids.push(n.value); });
    return ids;
}

function reachable(seeds, edges) {
    const seen = new Set(seeds);
    for (const id of seen) for (const next of edges.get(id) ?? []) seen.add(next);
    return seen;
}

// 删除只从切断的边出发。未被选中的元件、记录根和候选集外的入边均保活其子图。
function sweep(ctx, index, seeds, required) {
    const graph = ctx.graphs.get(index);
    const owned = new Map(), edges = new Map(), anchors = new Set();
    if (graph.roots.filter(n => n.tag === 9).length !== graph.objects.size) {
        throw new Error(`记录 #${index} 含嵌套对象定义，无法独立删除`);
    }
    for (const o of graph.objects.values()) {
        const local = [], targets = [];
        walkNodes([o.body], n => {
            if (n.tag === 3) local.push(n.value);
            if (guidTags.has(n.tag) && graph.objects.has(n.value)) targets.push(n.value);
        });
        // GUID 路径只证明依赖，不能据此认定目标也属于被删子树。
        owned.set(o.id, local);
        edges.set(o.id, local.concat(targets));
        if (isWidget(o) && !required.has(o.id)) anchors.add(o.id);
    }
    anchors.add(graph.roots.find(n => n.tag === 0xf).value);
    const candidates = reachable(seeds, owned);
    for (const id of graph.objects.keys()) {
        if (!candidates.has(id)) anchors.add(id);
        else if (ctx.reverse.get(`${index}:${id}`)?.some(e => e.record !== index) &&
            !(required.has(id) && isWidget(graph.objects.get(id)))) {
            anchors.add(id);
        }
    }
    const kept = reachable(anchors, edges);
    for (const id of required) {
        if (kept.has(id)) throw new Error(`记录 #${index} 的对象 #${id} 仍有未处理的入边`);
    }
    graph.roots = graph.roots.filter(n => n.tag !== 9 || kept.has(n.id));
}

function stripMaps(graph, mode, seeds) {
    for (const owner of graph.objects.values()) {
        if (owner.className !== 'Axure:Page' && !(mode === 'all' && isWidget(owner))) continue;
        owner.body.entries = owner.body.entries.filter(([key, value]) => {
            if (!['InteractionMap', 'interactionmap'].includes(key.text)) return true;
            if (value.tag !== 3) throw new Error(`未知交互字段格式 #${owner.id}`);
            const target = graph.objects.get(value.value);
            if (target && target.className !== 'Axure:InteractionTreeMap') throw new Error(`交互字段指向异常 #${owner.id}`);
            seeds.add(value.value);
            return false;
        });
    }
}

// 目标路径、兼容字段和动作参数是按下标配对的。多目标只裁掉受影响的行。
function trimAction(action, paths, seeds) {
    const arrays = action.body.entries.filter(([, v]) => v.tag === 2);
    const targets = arrays.find(([, v]) => v.items.some(n => refIn(paths, n)));
    if (!targets) return;
    const removed = targets[1].items.map(n => refIn(paths, n));
    if (removed.every(Boolean)) {
        if (arrays.some(([k, v]) => /paths$/i.test(k.text) && v.items.some(n => !refIn(paths, n)))) {
            throw new Error(`动作 #${action.id} 的目标路径未对齐`);
        }
        return; // 整条动作交由树剪枝处理
    }
    for (const [key, array] of arrays) {
        const isPath = /paths$/i.test(key.text);
        if ((!isPath && !/Infos$/.test(key.text)) || array.items.length !== removed.length ||
            (isPath && array.items.some((n, i) => refIn(paths, n) !== removed[i]))) {
            throw new Error(`动作 #${action.id} 的 ${key.text} 与目标路径未对齐`);
        }
        array.items = array.items.filter((item, i) => {
            if (removed[i] && item.tag === 3) seeds.add(item.value);
            return !removed[i];
        });
    }
}

// node-table 的键是树节点，值才是事件、用例、动作或注释。同步维护父节点 children。
function pruneTree(graph, map, invalid, seeds) {
    const table = field(map.body, 'node-table');
    if (!table?.entries?.some(([, value]) => refIn(invalid, value))) return;
    const removed = new Set();
    const children = id => field(graph.objects.get(id)?.body ?? {}, 'children')?.items ?? [];
    for (const [key, value] of table.entries) if (refIn(invalid, value)) removed.add(key.value);
    for (const id of removed) for (const n of children(id)) removed.add(n.value);
    for (const id of removed) {
        const parent = field(graph.objects.get(id)?.body ?? {}, 'parent-node')?.value;
        if (graph.objects.get(parent)?.className === 'Axure:Node' && children(parent).every(n => refIn(removed, n))) {
            removed.add(parent);
        }
    }
    table.entries = table.entries.filter(([key, value]) => {
        if (!refIn(removed, key)) return true;
        seeds.add(key.value);
        seeds.add(value.value);
        return false;
    });
    for (const id of removed) {
        const parent = field(graph.objects.get(id)?.body ?? {}, 'parent-node')?.value;
        const list = field(graph.objects.get(parent)?.body ?? {}, 'children');
        if (list && !removed.has(parent)) list.items = list.items.filter(n => !refIn(removed, n));
    }
}

function pruneInteractions(graph, paths, seeds) {
    const reverse = new Map(), maps = [];
    for (const o of graph.objects.values()) {
        if (['Axure:InteractionTreeMap', 'Axure:AnnotationTreeMap'].includes(o.className)) {
            maps.push(o);
            continue;
        }
        if (/^Axure:Interaction.*Action$/.test(o.className)) trimAction(o, paths, seeds);
        if (isWidget(o) || o.className === 'Axure:Page') continue;
        for (const target of refs(o.body)) {
            if (!reverse.has(target)) reverse.set(target, []);
            reverse.get(target).push(o.id);
        }
    }
    const invalid = reachable(paths, reverse);
    for (const map of maps) pruneTree(graph, map, invalid, seeds);
}

function removeInRecord(ctx, index, selected, guids, mode) {
    const graph = ctx.graphs.get(index);
    const required = new Set(selected), seeds = new Set(), paths = new Set(), panels = new Set();
    const matches = n => n.tag === 3 ? selected.has(n.value) : guidTags.has(n.tag) && guids.has(resolveGuid(graph, n));
    if (mode) stripMaps(graph, mode, seeds);
    let changed = seeds.size > 0;
    if (guids.size) {
        for (const o of graph.objects.values()) {
            if (o.className === 'Axure:DiagramObjectPath') {
                walkNodes([o.body], n => { if (matches(n)) paths.add(o.id); });
            } else if (o.className === 'Axure:Annotation' && matches(field(o.body, 'OwnerId') ?? {})) {
                paths.add(o.id);
            } else if (o.className === 'Axure:DynamicPanelInfo' && matches(field(o.body, 'object-id') ?? {})) {
                panels.add(o.id);
            }
        }
        for (const id of [...paths, ...panels]) required.add(id);
        if (paths.size) pruneInteractions(graph, paths, seeds);
        for (const o of graph.objects.values()) {
            if (required.has(o.id)) continue;
            for (const [key, value] of o.body.entries ?? []) {
                if (key.text === 'SubmitButton' && isWidget(o) && matches(value)) {
                    const slot = graph.roots.find(n => n.tag === 0x1e).values.indexOf(ZERO_GUID) + 1;
                    if (!slot) throw new Error('缺少空 GUID');
                    value.value = slot;
                    changed = true;
                }
                if (value.tag !== 2) continue;
                const before = value.items.length;
                if ((key.text === 'diagram-objects' && ['Axure:Diagram', 'Axure:PanelDiagram'].includes(o.className)) ||
                    (key.text === 'DiagramObjects' && o.className === 'Axure:DiagramObject:Layer') ||
                    (key.text === 'dpmanager-collapse-object-ids' && o.className === 'Axure:DocumentSettings')) {
                    value.items = value.items.filter(n => !matches(n));
                } else if ((key.text === 'root-panel-infos' && o.className === 'Axure:PackageInfo') ||
                    (key.text === 'contained-panel-infos' && o.className === 'Axure:PanelDiagramInfo')) {
                    value.items = value.items.filter(n => !refIn(panels, n));
                }
                changed ||= before !== value.items.length;
            }
        }
    }
    for (const id of required) seeds.add(id);
    if (seeds.size) sweep(ctx, index, seeds, required);
    // 未知跨记录关系（例如连接线端点）不可静默留下悬空引用。
    if (guids.size) for (const root of graph.roots) {
        if (root.tag !== 9) continue;
        walkNodes([root.body], n => {
            if (matches(n)) throw new Error(`记录 #${index} 的 #${root.id} 仍引用删除目标 #${n.value}`);
        });
    }
    return changed || seeds.size > 0;
}

export function removeFromPage(buffer, pageName, { widgets, interactions } = {}) {
    if ((!widgets && !interactions) || ![undefined, 'all', 'DynamicPanel', 'TextBox', 'ImageBox'].includes(widgets) ||
        ![undefined, 'page', 'all'].includes(interactions)) throw new Error('请指定有效的删除类型');
    const ctx = buildGraph(buffer);
    if (ctx.parseErrors.length) throw new Error(ctx.parseErrors[0].message);
    const pages = readRp(buffer).pages.filter(p => p.name === pageName);
    if (pages.length !== 1) throw new Error(`页面「${pageName}」匹配 ${pages.length} 条，需唯一命中`);
    const index = pages[0].record, graph = ctx.graphs.get(index);
    if (ctx.records[index]?.className !== 'Axure:Page') throw new Error('目标不是页面记录');
    const selected = new Set(), guids = new Set();
    for (const o of graph.objects.values()) {
        if (!widgets || !isWidget(o) || !(widgets === 'all' || o.className === `Axure:DiagramObject:${widgets}`)) continue;
        const guid = objectGuid(graph, o);
        if (!guid || guid === ZERO_GUID || ctx.byGuid.get(guid)?.length !== 1) {
            throw new Error(`元件 #${o.id} 的 GUID 缺失或有歧义`);
        }
        selected.add(o.id);
        guids.add(guid);
    }
    const edits = [];
    for (const [i, g] of ctx.graphs) {
        const local = i === index;
        if (!local && !g.roots.find(n => n.tag === 0x1e).values.some(id => guids.has(id))) continue;
        if (!removeInRecord(ctx, i, local ? selected : new Set(), guids, local && interactions)) continue;
        const record = ctx.records[i];
        edits.push({ record, raw: encodeRecord(record, record.strings, encodePayload(g.roots)) });
    }
    return replaceRecords(buffer, edits);
}
