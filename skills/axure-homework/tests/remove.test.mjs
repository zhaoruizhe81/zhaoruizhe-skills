import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { encodePayload, field } from '../scripts/zee-rp/scripts/parse-payload.mjs';
import { encodeRecord, replaceRecords } from '../scripts/zee-rp/scripts/rp-records.mjs';
import { readRp } from '../scripts/zee-rp/scripts/rp-read.mjs';
import { buildGraph, objectGuid } from '../src/core/graph.mjs';
import { audit } from '../src/audit/audit.mjs';
import { removeFromPage } from '../src/repair/remove.mjs';

const scripts = fileURLToPath(new URL('../scripts/', import.meta.url));
const sample = fileURLToPath(new URL('./fixtures/quick-win-rp11.rp', import.meta.url));
const tour = process.env.AXURE_RP9_TOUR ?? '/Applications/Axure RP 9.app/Contents/Resources/DefaultSettings/Training/RP9 Tour.rp';
const input = readFileSync(sample);
const page = 'Quick win - sample';
const panels = { widgets: 'DynamicPanel' };
const get = (g, id, key) => field(g.objects.get(id).body, key);
const ids = (g, id, key) => get(g, id, key).items.map(n => n.value);
const bytes = (g, id) => encodePayload([g.objects.get(id)]);
const targets = g => [...g.objects.values()].filter(o => o.className === 'Axure:DiagramObjectPath')
    .map(o => field(o.body, 'object-id').value);

function fixture(change) {
    const ctx = buildGraph(input), record = ctx.records[8], graph = ctx.graphs.get(8);
    change(graph, record, ctx);
    return replaceRecords(input, [{ record, raw: encodeRecord(record, record.strings, encodePayload(graph.roots)) }]);
}

function checked(result) {
    const report = audit(result);
    assert.equal(report.verdict, 'PASS');
    assert.deepEqual(report.orphanPaths, []);
    assert.equal(report.baseline.readRpDangling, 0);
    assert.equal(report.baseline.readRpProblems, 0);
    return buildGraph(result);
}

test('清空 #8 同时回收六条交互目标，保持其他记录原样，重复操作不重编码', () => {
    const before = buildGraph(input);
    assert.deepEqual(targets(before.graphs.get(8)), [42, 42, 52, 48, 52, 48]);
    const result = removeFromPage(input, page, { widgets: 'all' });
    const ctx = checked(result), g = ctx.graphs.get(8);
    assert.deepEqual(ids(g, 4, 'diagram-objects'), []);
    assert.deepEqual(targets(g), []);
    assert.equal(readRp(result).counts.widgets, 0);
    assert.deepEqual(ctx.records.filter(r => !r.raw.equals(before.records[r.index].raw)).map(r => r.index), [8]);
    assert.equal(removeFromPage(result, page, { widgets: 'all' }), result);
});

test('删除面板仅移除受影响动作，保留同一用例下移动图片的动作及所有幸存元件', () => {
    const before = buildGraph(input).graphs.get(8);
    const result = removeFromPage(input, page, panels);
    const g = checked(result).graphs.get(8);
    assert.deepEqual(targets(g), [48, 48]);
    assert.deepEqual(ids(g, 126, 'children'), [130]);
    assert.deepEqual(ids(g, 145, 'children'), [149]);
    assert.deepEqual(ids(g, 98, 'children'), []);
    assert.deepEqual(get(g, 90, 'node-table').entries, []);
    assert.equal(readRp(result).counts.actions, 2);
    for (const id of [42, 52, 85, 99, 128, 129, 133, 134, 135, 160]) assert.ok(!g.objects.has(id));
    for (const id of ids(before, 4, 'diagram-objects').filter(id => id !== 42 && id !== 52)) {
        assert.ok(bytes(g, id).equals(bytes(before, id)), `元件 #${id} 不应改写`);
    }
});

test('删 ImageBox 或 TextBox 保留其他目标和同编号的面板状态元件', () => {
    const image = checked(removeFromPage(input, page, { widgets: 'ImageBox' }));
    assert.deepEqual(targets(image.graphs.get(8)), [42, 42, 52, 52]);
    assert.ok(image.graphs.get(5).objects.has(11));
    const textbox = fixture((g, record) => {
        g.objects.get(48).classIndex = record.strings.push('Axure:DiagramObject:TextBox');
    });
    const result = checked(removeFromPage(textbox, page, { widgets: 'TextBox' }));
    assert.deepEqual(targets(result.graphs.get(8)), [42, 42, 52, 52]);
    assert.ok(!result.graphs.get(8).objects.has(48));
    assert.ok(result.graphs.get(8).objects.has(31));
    assert.ok(result.graphs.get(6).objects.has(17));
});

test('切断交互字段保护共享树，删除面板保护共享样式、出边指向的元件及跨记录路径', () => {
    const shared = fixture((g, record, ctx) => {
        get(g, 1, 'interactionmap').value = 90;
        get(g, 42, 'MyStyle').value = 55;
        get(g, 42, 'SubmitButton').value = 23;
        const state = ctx.graphs.get(5);
        get(g, 99, 'object-id').value = g.roots[0].values.push(objectGuid(state, state.objects.get(11)));
    });
    const result = removeFromPage(shared, page, { ...panels, interactions: 'page' });
    const ctx = checked(result), g = ctx.graphs.get(8);
    assert.equal(get(g, 1, 'interactionmap'), undefined);
    assert.equal(get(g, 44, 'InteractionMap').value, 90);
    assert.ok(g.objects.has(90) && g.objects.has(99));
    assert.equal(get(g, 23, 'MyStyle').value, 55);
    assert.ok(g.objects.has(55));
    assert.ok(ctx.reverse.get('5:11').some(e => e.holder === 99 && e.record === 8));
    const all = checked(removeFromPage(shared, page, { interactions: 'all' })).graphs.get(8);
    assert.deepEqual(targets(all), []);
    assert.equal(get(all, 44, 'InteractionMap'), undefined);
    assert.ok(all.objects.has(42));
});

test('RP9 Tour 同步清理图层、跨记录双目标动作参数及面板索引',
    { skip: !existsSync(tour) && !process.env.AXURE_RP9_TOUR }, () => {
        const src = readFileSync(tour), before = buildGraph(src);
        const ctx = checked(removeFromPage(src, 'Tour', panels));
        const g = ctx.graphs.get(5), state = ctx.graphs.get(4);
        const layer = ids(before.graphs.get(5), 171, 'DiagramObjects');
        assert.ok(layer.includes(209));
        assert.deepEqual(ids(g, 171, 'DiagramObjects'), layer.filter(id => id !== 209));
        assert.ok(!g.objects.has(209) && !g.objects.has(551));
        for (const [action, path, info] of [[51, 56, 58], [78, 81, 83]]) {
            assert.deepEqual(ids(state, action, 'WidgetPaths'), [path]);
            assert.deepEqual(ids(state, action, 'panelobjectpaths'), [path]);
            assert.deepEqual(ids(state, action, 'FadeInfos'), [info]);
            assert.ok(bytes(state, info).equals(bytes(before.graphs.get(4), info)));
        }
        assert.deepEqual(ctx.reverse.get('5:208').map(e => e.holder).filter(id => [56, 66, 81].includes(id)), [56, 66, 81]);
        assert.deepEqual(ids(ctx.graphs.get(10), 8, 'root-panel-infos'), []);
        assert.deepEqual(ids(ctx.graphs.get(10), 13, 'root-panel-infos'), [109]);
        assert.ok(!ids(ctx.graphs.get(12), 1, 'dpmanager-collapse-object-ids').includes(38));
        assert.ok(ctx.records[9].raw.equals(before.records[9].raw));
    });

test('未知入边阻止删除，避免改写无关元件或制造断链', () => {
    const bad = fixture(g => { get(g, 23, 'MyStyle').value = 42; });
    assert.throws(() => removeFromPage(bad, page, panels), /入边/);
    const sameName = fixture((g, r) => {
        g.objects.get(23).body.entries.push([{ tag: 8, value: r.strings.push('DiagramObjects') },
            { tag: 2, items: [{ tag: 3, value: 42 }] }]);
    });
    assert.throws(() => removeFromPage(sameName, page, panels), /入边/);
    const mismatch = fixture(g => { get(g, 129, 'WidgetPaths').items.push({ tag: 3, value: 136 }); });
    assert.throws(() => removeFromPage(mismatch, page, panels), /未对齐/);
    assert.throws(() => removeFromPage(input, '不存在', panels), /页面/);
});

test('七个 CLI 支持显式路径和页面，模式参数兼容旧顺序，输出不可覆盖', t => {
    const dir = mkdtempSync(join(tmpdir(), 'axure-remove-'));
    t.after(() => rmSync(dir, { recursive: true, force: true }));
    for (const [script, widgets, actions, mode] of [
        ['clear_login', 0, 0], ['strip_dp', 28, 2], ['strip_dup_login', 28, 0],
        ['strip_imagebox', 24, 4], ['strip_textbox', 30, 6], ['strip_page_im', 30, 6],
        ['strip_login_part', 30, 0, 'all'], ['strip_login_part', 30, 6, 'page'],
    ]) {
        const dst = join(dir, `${script}-${mode}.rp`);
        const args = [sample, dst, page];
        if (mode === 'all') args.unshift(mode);
        if (mode === 'page') args.splice(2, 0, mode);
        const run = () => spawnSync(process.execPath, [join(scripts, `${script}.mjs`), ...args], { encoding: 'utf8' });
        const result = run();
        assert.equal(result.status, 0, `${script} ${result.stderr}`);
        const counts = readRp(readFileSync(dst)).counts;
        assert.deepEqual([counts.widgets, counts.actions], [widgets, actions], script);
        if (script === 'clear_login') assert.notEqual(run().status, 0);
    }
    assert.ok(readFileSync(sample).equals(input));
});
