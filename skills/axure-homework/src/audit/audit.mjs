import { field } from '../../scripts/zee-rp/scripts/parse-payload.mjs';
import { readRp } from '../../scripts/zee-rp/scripts/rp-read.mjs';
import { buildGraph, ZERO_GUID } from '../core/graph.mjs';

const structural = new Set(['children', 'parent-node', 'tree', 'node-table']);
const widgetFields = new Set(['object-id', 'object-id2', 'object-id-2', 'rdo-path', 'repeater-path']);
const isWidget = name => name.startsWith('Axure:DiagramObject:') || name === 'Axure:Repeater';
// ix-actions.mjs 的 raise-event 以该保留 GUID 表示当前页面。
const currentPage = '78563412cdabefcdefababcdeffedcba';

function targetMatches(fieldName, target) {
    if (widgetFields.has(fieldName)) return isWidget(target.className);
    if (fieldName === 'diagram-id') return ['Axure:PanelDiagram', 'Axure:Diagram'].includes(target.className);
    return true;
}

function checkPath(index, report, issue) {
    const incoming = index.reverse.get(`${issue.record}:${issue.holder}`) ?? [];
    const sources = incoming.filter(e => !structural.has(e.field))
        .map(({ record, holder, field }) => ({ record, holder, field }));
    const list = sources.length ? report.danglingExtref : report.orphanPaths;
    list.push({ ...issue, sources });
}

function checkReferences(index, report, pageName) {
    for (const edge of index.references) {
        const { record, holder, field: key, target, tag, guid, targets } = edge;
        if (target === 0 || guid === ZERO_GUID) continue;
        const source = index.graphs.get(record).objects.get(holder);
        const isPath = source?.className === 'Axure:DiagramObjectPath';
        const info = { page: pageName(record), record, holder, field: key, tag, target, guid };
        if (tag === 3) {
            if (!targets.length) report.danglingObjref.push({ ...info, reason: 'missing-local-object' });
            continue;
        }
        if (isPath && (field(source.body, 'is-dummy')?.value || (key === 'object-id' && guid === currentPage))) continue;
        const match = targets.find(t => targetMatches(key, t));
        if (match) {
            if (match.record !== record && key === 'object-id') {
                report.crossRecordRefs.push({ ...info, targetRecord: match.record, targetId: match.id });
            }
            continue;
        }
        const reason = !guid ? 'invalid-guid-index' : targets.length ? 'wrong-object-type' : 'missing-guid-target';
        if (isPath) checkPath(index, report, { ...info, reason });
        else report.danglingExtref.push({ ...info, reason });
    }
}

function checkObjects(index, report, pageName) {
    for (const [record, graph] of index.graphs) {
        const page = pageName(record);
        const signatures = new Set();
        for (const { id: holder, className, body } of graph.objects.values()) {
            if (className === 'Axure:DiagramObjectPath' && !field(body, 'is-dummy')?.value) {
                const node = field(body, 'object-id');
                if (node?.tag !== 0x16) checkPath(index, report, { page, record, holder, field: 'object-id',
                    tag: node?.tag ?? null, target: node?.value ?? null, reason: 'invalid-path-field' });
            }
            if (isWidget(className) && field(body, 'Error')) {
                report.errorFields.push({ page, record, holder, className });
                if (index.version === 9) signatures.add(className);
            }
            // 文档的全局样式与页面样式使用不同默认值。原生元件也有缺 MatchInfo 的情况。
            if (className !== 'Axure:Style' || !/Page|PanelState|Master/.test(index.records[record].className)) continue;
            if (field(body, 'All')?.value === true) {
                report.styleIssues.push({ page, record, holder, field: 'All', reason: 'all-true' });
            }
            if (!field(body, 'MatchInfo')) {
                report.styleIssues.push({ page, record, holder, field: 'MatchInfo', reason: 'missing-match-info' });
            }
        }
        if (signatures.size) report.synthPages.push({ page, record, signatures: [...signatures] });
    }
}

export function audit(buffer, { file = null } = {}) {
    const index = buildGraph(buffer);
    const parseErrors = [...index.parseErrors];
    let summary;
    try {
        summary = readRp(buffer, { path: file });
    } catch (error) {
        parseErrors.push({ kind: 'read-rp', message: error.message.split('; context ')[0].split('; last nodes ')[0] });
    }
    const counts = summary?.counts;
    const pages = new Map(summary?.pages.map(p => [p.record, p.name]));
    const pageName = record => pages.get(record) ?? `${index.records[record].className} #${record}`;
    const report = {
        file, version: index.version,
        baseline: {
            pages: counts?.pages ?? null, widgets: counts?.widgets ?? null,
            readRpProblems: counts?.problems ?? null, readRpDangling: counts?.danglingRefs ?? null,
            note: 'readRp 统计仅供对照，引用按对象图独立核验。',
        },
        scannedRecords: index.graphs.size, parseErrors,
        coverageIssues: (summary?.problems ?? []).filter(p => ['missing-page-record', 'unresolved-panel-state'].includes(p.kind)),
        danglingExtref: [], danglingObjref: [], orphanPaths: [], crossRecordRefs: [],
        synthPages: [], errorFields: [], styleIssues: [],
    };
    if (!counts?.pages || !index.graphs.size) {
        report.coverageIssues.push({ kind: 'no-pages', message: '没有可核验的页面' });
    }
    checkReferences(index, report, pageName);
    checkObjects(index, report, pageName);
    report.verdict = [parseErrors, report.coverageIssues, report.danglingObjref, report.danglingExtref, report.synthPages]
        .some(list => list.length) ? 'FAIL' : 'PASS';
    return report;
}
