#!/usr/bin/env node
import { readFileSync } from 'node:fs';

const args = process.argv.slice(2);
const asJson = args.includes('--json');
const paths = args.filter(arg => arg !== '--json');
const file = paths[0] ?? null;

function printReport(report) {
    if (asJson) return console.log(JSON.stringify(report, null, 2));
    const base = report.baseline;
    console.log(`Axure RP${report.version}  ${report.file}`);
    console.log(`基线 pages=${base.pages} widgets=${base.widgets} problems=${base.readRpProblems} dangling=${base.readRpDangling}`);
    console.log(`已扫描 ${report.scannedRecords} 条记录，跨记录 object-id ${report.crossRecordRefs.length} 条`);
    for (const [label, items] of [
        ['解析失败', report.parseErrors], ['扫描缺失', report.coverageIssues],
        ['[A] 悬空 extref (0x16)', report.danglingExtref], ['[B] 悬空 objref (3)', report.danglingObjref],
        ['[B2] 孤儿路径（提示）', report.orphanPaths], ['[C] RP9 生成页特征', report.synthPages],
        ['[D] 样式差异（提示）', report.styleIssues],
    ]) {
        console.log(`${label} ${items.length}`);
        for (const item of items.slice(0, 20)) {
            const at = item.record == null ? '' : `记录 #${item.record} `;
            const target = item.target == null ? '' : ` -> ${item.target}`;
            const detail = item.signatures?.join(', ') ?? `#${item.holder}.${item.field}${target} ${item.reason}`;
            console.log(`  ${at}${item.message ?? `${item.page} ${detail}`}`);
        }
        if (items.length > 20) console.log(`  另有 ${items.length - 20} 项，详见 --json`);
    }
    console.log(`RESULT: ${report.verdict}`);
}

try {
    if (paths.length !== 1 || file.startsWith('--')) {
        throw new Error('用法 node scripts/audit_rp.mjs <file.rp> [--json]');
    }
    const { audit } = await import('../src/audit/audit.mjs');
    const report = audit(readFileSync(file), { file });
    printReport(report);
    process.exitCode = report.verdict === 'PASS' ? 0 : 1;
} catch (error) {
    const message = error.message;
    if (asJson) {
        console.log(JSON.stringify({ file, verdict: 'FAIL', error: message, scannedRecords: 0,
            baseline: { pages: null, widgets: null, readRpProblems: null, readRpDangling: null },
            parseErrors: [{ kind: error.code ?? 'input', message }], coverageIssues: [],
            danglingObjref: [], danglingExtref: [], orphanPaths: [], crossRecordRefs: [],
            synthPages: [], errorFields: [], styleIssues: [] }));
    } else console.error(`审计失败 ${message}`);
    process.exitCode = 2;
}
