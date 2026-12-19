import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { encodePayload, field, parsePayload } from '../scripts/zee-rp/scripts/parse-payload.mjs';
import { encodeRecord, readRecords, replaceRecord } from '../scripts/zee-rp/scripts/rp-records.mjs';
import { buildGraph, objectGuid, resolveGuid } from '../src/core/graph.mjs';
import { audit } from '../src/audit/audit.mjs';

const sample = fileURLToPath(new URL('./fixtures/quick-win-rp11.rp', import.meta.url));
const cli = fileURLToPath(new URL('../scripts/audit_rp.mjs', import.meta.url));
const tour = process.env.AXURE_RP9_TOUR ?? '/Applications/Axure RP 9.app/Contents/Resources/DefaultSettings/Training/RP9 Tour.rp';
const buffer = readFileSync(sample);
const records = readRecords(buffer);

function edit(index, change, original = buffer) {
    const record = original === buffer ? records[index] : readRecords(original)[index];
    const graph = parsePayload(record);
    change(graph, record);
    return replaceRecord(original, record, encodeRecord(record, record.strings, encodePayload(graph.roots)));
}

function breakPath(value) {
    return edit(8, graph => {
        const node = field(graph.objects.get(99).body, 'object-id');
        assert.equal(node.value, 42);
        node.value = value;
    });
}

test('RP11 原生 Error 和样式差异保留为提示，反向索引按记录隔离', () => {
    const report = audit(buffer, { file: sample });
    assert.equal(report.verdict, 'PASS');
    assert.equal(report.file, sample);
    assert.equal(report.baseline.pages, 2);
    assert.equal(report.baseline.widgets, 30);
    assert.equal(report.scannedRecords, records.filter(r => r.strings).length);
    assert.equal(report.synthPages.length, 0);
    assert.ok(report.errorFields.some(e => e.record === 8 && e.holder === 42));
    assert.ok(report.styleIssues.some(e => e.holder === 85 && e.field === 'MatchInfo'));
    const { graphs, reverse, byGuid } = buildGraph(buffer);
    const graph = graphs.get(8);
    assert.equal(objectGuid(graph, graph.objects.get(42)), '7630550c4816fe458104581fb7f0e9ee');
    assert.equal(resolveGuid(graph, 3), '0'.repeat(32));
    assert.equal(resolveGuid(graph, 987654), null);
    assert.deepEqual(byGuid.get(resolveGuid(graph, 1)).map(t => t.record), [4, 8]);
    assert.deepEqual(reverse.get('8:99').map(e => e.field), ['panelobjectpaths', 'PanelPaths']);
});

test('RP9 Tour 七条路径跨记录解析，实际对象删除后同一 GUID 槽不再能作为目标',
    { skip: !existsSync(tour) && !process.env.AXURE_RP9_TOUR }, () => {
        const original = readFileSync(tour);
        const report = audit(original);
        assert.equal(report.version, 9);
        assert.equal(report.verdict, 'PASS');
        assert.equal(report.crossRecordRefs.length, 7);
        const first = report.crossRecordRefs.find(e => e.record === 4 && e.holder === 55);
        assert.equal(first.targetRecord, 5);
        assert.equal(first.targetId, 209);
        const broken = edit(5, graph => {
            graph.roots = graph.roots.filter(n => n.id !== first.targetId);
        }, original);
        const result = audit(broken);
        assert.equal(result.verdict, 'FAIL');
        assert.ok(result.danglingExtref.some(e => e.guid === first.guid && e.holder === first.holder));
    });

test('RP9 元件 Error 签名按记录汇总', { skip: !existsSync(tour) && !process.env.AXURE_RP9_TOUR }, () => {
    const input = edit(5, (graph, record) => {
        graph.objects.get(209).body.entries.push([{ tag: 8, value: record.strings.push('Error') }, { tag: 25, value: false }]);
    }, readFileSync(tour));
    const report = audit(input);
    assert.equal(report.verdict, 'FAIL');
    assert.equal(report.synthPages[0].record, 5);
});

test('动作使用的 #8 #99.object-id 越界、无对象、错误类型均失败', () => {
    for (const [slot, reason] of [[987654, 'invalid-guid-index'], [8, 'missing-guid-target'], [85, 'wrong-object-type']]) {
        const report = audit(breakPath(slot));
        assert.equal(report.verdict, 'FAIL');
        assert.equal(report.baseline.readRpDangling, 0);
        assert.equal(report.danglingExtref.length, 1);
        const [issue] = report.danglingExtref;
        assert.deepEqual([issue.record, issue.holder, issue.field, issue.target, issue.reason], [8, 99, 'object-id', slot, reason]);
        assert.deepEqual(issue.sources.map(s => s.holder), [97, 97]);
    }
});

test('只有结构字段引用的路径记为孤儿，样式 All=true 单独提示', () => {
    const report = audit(edit(8, graph => {
        for (const key of ['panelobjectpaths', 'PanelPaths']) field(graph.objects.get(97).body, key).items = [];
        field(graph.objects.get(98).body, 'children').items.push({ tag: 3, value: 99 });
        field(graph.objects.get(99).body, 'object-id').value = 987654;
        field(graph.objects.get(85).body, 'All').value = true;
    }));
    assert.equal(report.verdict, 'PASS');
    assert.deepEqual(report.orphanPaths.map(e => e.holder), [99]);
    assert.ok(report.styleIssues.some(e => e.holder === 85 && e.field === 'All'));
});

test('tag 3 不可跨记录，原白名单字段与结构字段中的真悬空均失败', () => {
    const report = audit(edit(8, graph => {
        field(graph.objects.get(42).body, 'SubmitButton').value = 87;
        field(graph.objects.get(98).body, 'children').items.push({ tag: 3, value: 987654 });
    }));
    assert.equal(report.verdict, 'FAIL');
    assert.ok(report.danglingObjref.some(e => e.field === 'SubmitButton' && e.target === 87));
    assert.ok(report.danglingObjref.some(e => e.field === 'children' && e.target === 987654));
});

test('零值和非固定槽位的全零 GUID 均保留，槽位 3 本身不是哨兵', () => {
    assert.equal(audit(edit(8, graph => {
        field(graph.objects.get(42).body, 'SubmitButton').value = 0;
        field(graph.objects.get(100).body, 'diagram-id').value = 0;
        graph.roots.find(n => n.tag === 30).values[7] = '0'.repeat(32);
        field(graph.objects.get(1).body, 'AdaptiveViewSet').value = 8;
    })).verdict, 'PASS');
    const report = audit(edit(8, graph => { graph.roots.find(n => n.tag === 30).values[2] = '1'.repeat(32); }));
    assert.ok(report.danglingObjref.some(e => e.target === 3));
});

test('页面事件保留 GUID 只对路径 object-id 生效', () => {
    const result = audit(edit(8, graph => {
        const slot = graph.roots.find(n => n.tag === 30).values.push('78563412cdabefcdefababcdeffedcba');
        field(graph.objects.get(99).body, 'object-id').value = slot;
        field(graph.objects.get(100).body, 'diagram-id').value = slot;
    }));
    assert.deepEqual(result.danglingExtref.map(e => e.field), ['diagram-id']);
});

test('非页面、嵌套映射键和非 object-id 的外部引用不漏扫', () => {
    const report = audit(edit(11, graph => {
        graph.objects.get(1).body.entries.push([{ tag: 3, value: 987654 }, { tag: 2, items: [{ tag: 22, value: 765432 }] }]);
    }));
    assert.equal(report.verdict, 'FAIL');
    assert.ok(report.danglingObjref.some(e => e.record === 11 && e.target === 987654));
    assert.ok(report.danglingExtref.some(e => e.record === 11 && e.target === 765432));
});

test('载荷损坏或 gzip 记录被引擎跳过时报告解析失败', () => {
    const record = records[8];
    const raw = Buffer.from(record.raw);
    raw.writeUInt32LE(0xffff, record.payloadStart);
    const corrupt = audit(replaceRecord(buffer, record, raw));
    assert.equal(corrupt.verdict, 'FAIL');
    assert.ok(corrupt.parseErrors.some(e => e.record === 8 && /ffff/.test(e.message)));
    const missing = Buffer.from(buffer);
    missing[record.offset] ^= 1;
    const skipped = audit(missing);
    assert.equal(skipped.verdict, 'FAIL');
    assert.ok(skipped.parseErrors.some(e => e.offset === record.offset && e.kind === 'unreadable-record'));
});

test('CLI --json 成功、审计失败、输入错误分别退出 0、1、2，输出可直接解析', t => {
    const dir = mkdtempSync(join(tmpdir(), 'rp-audit-'));
    t.after(() => rmSync(dir, { recursive: true, force: true }));
    const bad = join(dir, 'bad.rp');
    writeFileSync(bad, breakPath(987654));
    for (const [args, expected] of [[[sample, '--json'], 0], [['--json', bad], 1], [['--json'], 2],
        [[join(dir, 'missing.rp'), '--json'], 2], [[cli, '--json'], 2]]) {
        const run = spawnSync(process.execPath, [cli, ...args], { encoding: 'utf8' });
        assert.equal(run.status, expected, run.stderr);
        const report = JSON.parse(run.stdout);
        assert.equal(report.verdict, expected === 0 ? 'PASS' : 'FAIL');
        if (expected === 1) assert.equal(report.danglingExtref[0].target, 987654);
        if (expected === 2) assert.ok(report.parseErrors.length);
    }
});
