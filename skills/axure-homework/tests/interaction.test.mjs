import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { analyze, createSimulator } from '../src/interaction/index.mjs';

const example = name => JSON.parse(readFileSync(new URL(`../scripts/zee-rp/examples/rp-language/${name}.json`, import.meta.url)));
const label = (id, text) => ({ id, type: 'label', text });
const button = (id, click) => ({ id, type: 'button', text: id, on: { click } });
const page = (id, ...children) => ({ id, root: { type: 'box', id: 'root', children } });
const spec = (...pages) => ({ language: 'rp/1', pages });
const click = (sim, target) => sim.act({ event: 'click', target });
const read = (sim, widget, property = 'text') => sim.read({ widget, property });
const set = (variable, value) => ({ type: 'set-variable', variable, value });

test('booking 第二个组件实例、数据集绑定、条件、面板可见性和重置', () => {
  const source = example('booking');
  const { errors, warnings, dependencies } = analyze(source);
  assert.deepEqual([errors, warnings], [[], []]);
  assert.equal(dependencies.variables.selectedItem.writers.length, 2);
  assert.deepEqual(dependencies.variables.selectedItem.readers, ['detail']);
  assert.deepEqual(dependencies.widgets['form/editor/editing/field'].readers, ['form/editor/editing/submit']);
  assert.deepEqual(dependencies.navigation.browse, ['detail']);
  const sim = createSimulator(source);
  assert.throws(() => click(sim, 'open'), /不唯一/);
  click(sim, 'browse/rooms[1]/instance/open');
  assert.equal(sim.read({ page: true }), 'detail');
  assert.equal(sim.read({ variable: 'selectedItem' }), 'room-b');
  assert.equal(read(sim, 'title'), '创新楼会议室 B');
  click(sim, 'reserve');
  click(sim, 'submit');
  assert.equal(read(sim, 'status'), '请输入预约说明');
  assert.equal(read(sim, 'editor', 'state'), 'editing');
  assert.throws(() => click(sim, 'reset'), /不可操作/);
  sim.act({ event: 'input', target: 'form/editor/editing/field', value: '小组练习' });
  click(sim, 'submit');
  assert.equal(read(sim, 'editor', 'state'), 'complete');
  assert.equal(read(sim, 'field', 'visible'), false);
  assert.equal(read(sim, 'status'), '预约已提交');
  click(sim, 'reset');
  assert.equal(read(sim, 'field', 'value'), '');
  assert.equal(read(sim, 'status'), '等待填写');
  click(sim, 'back');
  click(sim, 'back');
  click(sim, dependencies.variables.selectedItem.writers[0]);
  assert.equal(read(sim, 'title'), '图书馆研讨室 A');
});

test('两页共享数值、表达式和 AST 绑定随条件写入刷新，模拟器实例隔离', () => {
  const alpha = { variable: 'alpha' };
  const total = label('total', '=text(var.alpha * 12.5 + var.beta * 7.5 - var.rebate)');
  const count = label('count', { fn: 'text', args: [alpha] });
  const source = spec(
    page('a', total, count, button('more', [set('alpha', { op: '+', left: alpha, right: 1 })]),
      button('next', [{ type: 'navigate', page: 'b' }])),
    page('b', total, count, button('less', { cases: [{ when: { op: '>', left: alpha, right: 0 },
      actions: [set('alpha', { op: '-', left: alpha, right: 1 })] }] }), button('back', [{ type: 'link', page: 'a' }])),
  );
  source.variables = { alpha: { type: 'number', value: 0 }, beta: { type: 'number', value: 2 }, rebate: { type: 'number', value: 1 } };
  const report = analyze(source);
  assert.deepEqual(report.errors, []);
  assert.deepEqual(report.dependencies.variables.alpha.writers, ['a/more', 'b/less']);
  const sim = createSimulator(source);
  const amounts = () => [read(sim, 'count'), read(sim, 'total')];
  assert.deepEqual(amounts(), ['0', '14']);
  click(sim, 'more');
  assert.deepEqual(amounts(), ['1', '26.5']);
  click(sim, 'next');
  assert.deepEqual(amounts(), ['1', '26.5']);
  assert.equal(read(createSimulator(source), 'count'), '0');
  click(sim, 'less');
  click(sim, 'less');
  assert.equal(sim.read({ variable: 'alpha' }), 0);
  assert.deepEqual(amounts(), ['0', '14']);
  click(sim, 'back');
  assert.deepEqual(amounts(), ['0', '14']);
});

test('页面加载，禁用、隐藏及 change 对输入绑定的影响', () => {
  const target = { ref: 'name' };
  const home = page('home', { id: 'name', type: 'input', value: '' },
    label('mirror', { widget: target }), button('allow', [{ type: 'show', target }, { type: 'enable', target }]));
  home.on = { load: [set('seen', true), { type: 'hide', target }, { type: 'disable', target }] };
  const sim = createSimulator({ ...spec(home), variables: { seen: { type: 'boolean', value: false } } });
  assert.equal(sim.read({ variable: 'seen' }), true);
  assert.equal(read(sim, 'name', 'enabled'), false);
  assert.throws(() => sim.act({ event: 'input', target: 'name', value: 'A' }), /不可操作/);
  click(sim, 'allow');
  sim.act({ event: 'change', target: 'name', value: 'B' });
  assert.equal(read(sim, 'mirror'), 'B');
  sim.act({ event: 'load', target: 'home' });
  assert.equal(read(sim, 'name', 'visible'), false);
});

test('中继器按当前可见行取值，更新、分页、过滤及排序重新绑定', () => {
  const sim = createSimulator(example('runtime-inventory'));
  const cell = (rowIndex, widget) => sim.read({ widget: `items/${widget}`, rowIndex, property: 'text' });
  assert.equal(cell(1, 'title'), '机械键盘');
  sim.act({ event: 'click', target: 'items/item/pick', rowIndex: 1 });
  click(sim, 'bump');
  assert.equal(cell(1, 'quantity'), '2');
  assert.equal(cell(0, 'quantity'), '3');
  click(sim, 'next');
  assert.equal(cell(0, 'title'), '显示器');
  assert.throws(() => cell(2, 'title'), /没有可见行/);
  click(sim, 'filter');
  click(sim, 'sort');
  assert.equal(cell(0, 'title'), '数据结构');
});

test('静态定位断链、错误表达式和未支持动作，非法步骤及引用不会静默通过', () => {
  for (const [node, pattern] of [
    [button('go', [{ type: 'link', page: 'missing' }]), /E_PAGE.*missing/],
    [button('go', [set('missing', 1)]), /E_VARIABLE.*missing/],
    [button('go', [{ type: 'show', target: { ref: 'missing' } }]), /E_REFERENCE.*missing/],
    [button('go', [{ type: 'wait', ms: 2 }]), /未支持动作 wait/],
    [label('bad', { fn: 'unknownFn', args: [0] }), /E_FUNCTION.*unknownFn/],
  ]) {
    const source = spec(page('a', node));
    assert.match(analyze(source).errors.join('\n'), pattern);
    assert.throws(() => createSimulator(source), pattern);
  }
  assert.match(analyze(spec(page('a'), page('isolated'))).warnings.join('\n'), /isolated/);
  const sim = createSimulator(example('counter'));
  assert.throws(() => sim.read({ variable: 'missing' }), /missing/);
  assert.throws(() => read(sim, 'increment', 'state'), /state/);
  assert.throws(() => sim.act({ event: 'bogus', target: 'increment' }), /bogus/);
  click(sim, 'increment');
  assert.equal(read(sim, 'value'), 'Count: 1');
});

test('加载时导航循环由事件深度限制中止', () => {
  const home = page('loop', label('x', 'x'));
  home.on = { load: [{ type: 'link', page: 'loop' }] };
  assert.match(analyze(spec(home)).warnings.join('\n'), /循环跳转.*loop/);
  assert.throws(() => createSimulator(spec(home)), /E_RUNTIME_LIMIT/);
});
