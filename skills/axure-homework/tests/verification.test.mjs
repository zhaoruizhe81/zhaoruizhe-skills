import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, readdirSync, rmSync, statSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createSimulator } from '../src/interaction/index.mjs';
import { prepareSession } from '../src/runtime/isolated.mjs';
import { runScenario } from '../src/verification/scenario.mjs';
import { checkSpec } from '../src/quality/spec.mjs';

const load = file => JSON.parse(readFileSync(new URL(`../${file}.json`, import.meta.url)));
const example = name => load(`scripts/zee-rp/examples/rp-language/${name}`);
const order = () => load('examples/verification/order');
const scenario = name => load(`examples/verification/${name}.scenario`);

test('两类业务共用场景运行器，复位、门槛和返回后的值都要符合独立预期', async () => {
  for (const [name, spec, steps, checks] of [['order', order(), 16, 40], ['booking', example('booking'), 7, 15]]) {
    const result = await runScenario(createSimulator(spec), scenario(name));
    assert.equal(result.verdict, 'PASS', result.error);
    assert.equal(result.coverage.steps, steps);
    assert.equal(result.coverage.passed, checks);
  }
});

test('篡改单价后即使表达式能编译，也在第一个金额偏差处失败', async () => {
  const spec = order();
  const due = spec.pages[0].root.children.find(w => w.id === 'due');
  due.text = due.text.replace('12.5', '13.5');
  const result = await runScenario(createSimulator(spec), scenario('order'));
  assert.equal(result.verdict, 'FAIL');
  assert.match(result.error, /步骤 3 .*due 预期 12.5，实际 13.5/);
  assert.equal(result.trace.length, 3);
});

test('中继器按可见行选择，逐步检查另一行未被修改', async () => {
  const qty = rowIndex => ({ widget: 'items/quantity', property: 'text', rowIndex, number: true });
  const plan = { observe: { first: qty(0), second: qty(1) },
    invariants: { unchanged: ['==', { ref: 'first' }, 3] },
    steps: [{ event: 'click', target: 'items/item/pick', rowIndex: 1 },
      { event: 'click', target: 'bump', expect: { second: 2 } }] };
  const sim = () => createSimulator(example('runtime-inventory'));
  const good = await runScenario(sim(), plan);
  assert.equal(good.verdict, 'PASS', good.error);
  assert.equal(good.coverage.passed, 3);
  plan.steps[0].rowIndex = 0;
  delete plan.steps[1].expect;
  assert.match((await runScenario(sim(), plan)).error, /unchanged/);
});

test('异步更新只重读，错误场景在首次动作前中止', async () => {
  let actions = 0, reads = 0;
  const adapter = { act() { actions++; }, read() { return ++reads >= 2 ? '1' : '0'; } };
  const plan = { observe: { x: { variable: 'unrelated', number: true } },
    steps: [{ event: 'click', target: 'start', expect: { x: 1 } }] };
  assert.equal((await runScenario(adapter, plan, { settleMs: 1000 })).verdict, 'PASS');
  for (const expr of [['eval', 1, 2], { ref: 'missing' }, { ref: 'x', ignored: true }]) {
    await assert.rejects(runScenario(adapter, { ...plan, invariants: { bad: expr } }));
  }
  await assert.rejects(runScenario(adapter, { ...plan, steps: [{ event: 'click', target: 'start' }] }), /缺少断言/);
  assert.equal(actions, 1);
  assert.equal(reads, 2);
});

test('通用视觉检查与商城提示分离', () => {
  const spec = { pages: [{ id: 'summary', name: '汇总', root: { type: 'label', text: '合计 ¥50' } }] };
  const errors = profile => checkSpec(spec, '.', { profile }).errors;
  assert.deepEqual(errors('auto'), []);
  assert.match(errors('commerce').join(), /金额写死/);
  spec.pages[0].name = '支付';
  assert.match(errors('auto').join(), /金额写死/);
  assert.deepEqual(errors('generic'), []);
});

test('两次启动准备独立的原件副本、备份根和全新发布目录，不启动 GUI', t => {
  const dir = mkdtempSync(join(tmpdir(), 'session-test-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const source = new URL('../templates/blank_rp9_p1.rp', import.meta.url);
  const first = prepareSession(source, dir), second = prepareSession(source, dir);
  assert.notEqual(first.home, second.home);
  for (const s of [first, second]) {
    assert.ok(s.args.includes(`HOME=${s.home}`) && s.args.includes(`CFFIXED_USER_HOME=${s.home}`));
    assert.equal(s.args.at(-1), s.file);
    assert.notEqual(statSync(s.file).ino, statSync(source).ino);
    assert.deepEqual(readFileSync(s.file), readFileSync(source));
    assert.deepEqual(readdirSync(s.output), []);
  }
});
