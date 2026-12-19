#!/usr/bin/env node
import { parseArgs } from 'node:util';
import { readFileSync } from 'node:fs';
import { analyze, createSimulator } from '../src/interaction/index.mjs';
import { runScenario } from '../src/verification/scenario.mjs';

const load = path => JSON.parse(readFileSync(path, 'utf8'));
// 中继器使用当前可见行号，浏览器端由场景指定该行的唯一选择器。
const rowKey = (id, index) => index === undefined ? id : `${id}[${index}]`;
function publishedPage(browser) {
  return {
    read: ({ widget, rowIndex, ...rest }) => browser.read({ ...rest, widget: rowKey(widget, rowIndex) }),
    act: ({ target, rowIndex, ...rest }) => browser.act({ ...rest, target: rowKey(target, rowIndex) }),
  };
}
async function verify() {
  const { positionals, values } = parseArgs({ allowPositionals: true, options: { html: { type: 'string' } } });
  if (!positionals.length || positionals.length > 2 || (values.html !== undefined && (!values.html || positionals.length !== 2))) {
    throw new Error('用法 node scripts/verify_interactions.mjs spec.json [scenario.json [--html 发布目录]]');
  }
  const spec = load(positionals[0]);
  const analysis = await analyze(spec);
  const report = { verdict: 'FAIL', analysis };
  if (analysis.errors.length) return report;
  if (positionals[1]) {
    const scenario = load(positionals[1]);
    report.simulation = await runScenario(await createSimulator(spec), scenario);
    if (report.simulation.verdict !== 'PASS') return report;
    if (values.html) {
      if (!scenario.browser?.pages || !scenario.browser.start) throw new Error('浏览器验证需要 browser.pages 和 browser.start');
      if (Object.values(scenario.observe).some(ref => ref.variable)) throw new Error('变量观测只适用于模拟，请在浏览器场景中观测页面或元件属性');
      const { createBrowser } = await import('../src/runtime/browser.mjs');
      const browser = await createBrowser({ ...scenario.browser, dir: values.html });
      try { report.browser = await runScenario(publishedPage(browser), scenario, { settleMs: 1500 }); }
      finally { await browser.close(); }
      if (report.browser.verdict !== 'PASS') return report;
    }
  }
  report.verdict = 'PASS';
  return report;
}

try {
  const report = await verify();
  console.log(JSON.stringify(report, null, 2));
  process.exitCode = report.verdict === 'PASS' ? 0 : 1;
} catch (error) {
  console.log(JSON.stringify({ verdict: 'FAIL', error: error.message }));
  process.exitCode = 1;
}
