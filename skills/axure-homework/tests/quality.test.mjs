import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';
import { checkSpec } from '../src/quality/spec.mjs';
import { checkRp } from '../src/quality/rp.mjs';
import { encodeRecord, readRecords, replaceRecords } from '../scripts/zee-rp/scripts/rp-records.mjs';
import { encodePayload, field, parsePayload } from '../scripts/zee-rp/scripts/parse-payload.mjs';

const script = name => fileURLToPath(new URL(`../scripts/${name}`, import.meta.url));
const booking = script('zee-rp/examples/rp-language/booking.json');
const fixture = fileURLToPath(new URL('./fixtures/quick-win-rp11.rp', import.meta.url));
function cli(status, ...args) {
  const result = spawnSync(process.execPath, [script('check_ui_quality.mjs'), ...args], { encoding: 'utf8' });
  const output = result.stdout + result.stderr;
  assert.equal(result.status, status, output);
  assert.match(output, [/RESULT: PASS/, /RESULT: FAIL/, /usage:/][status]);
  return output;
}
function scratch(t) {
  const dir = mkdtempSync(join(tmpdir(), 'axure-ui-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  return dir;
}
const row = (...children) => ({ type: 'row', children });
const label = text => ({ type: 'label', text });
const button = (text, click) => ({ type: 'button', text, on: { click } });
const spec = (root, name = '示例') => ({ pages: [{ name, root }] });
const errors = (root, name) => checkSpec(spec(root, name), '.').errors.join('\n');

test('空输入、缺失根节点、无效 JSON 和错误参数均非零退出', t => {
  const path = join(scratch(t), 'spec.json');
  for (const value of ['{', 'null', '{}', '{"pages":[]}', '{"pages":[{}]}', '{"pages":[{"root":{}}]}']) {
    writeFileSync(path, value);
    assert.match(cli(1, path), /spec 无效/);
  }
  cli(2);
  cli(2, booking, '--rp');
  cli(2, '--rp', fixture);
  cli(2, booking, '--other');
});

test('booking 原样通过，第二行数据实例内的图片问题可定位', () => {
  assert.match(cli(0, booking), /pages=3 nodes=\d+/);
  const source = JSON.parse(readFileSync(booking, 'utf8'));
  source.components.RoomCard.root.children.push({ type: 'image', src: { $: 'item.photo' } });
  source.datasets.rooms.rows[0].photo = script('assets/ic_cart.png');
  source.datasets.rooms.rows[1].photo = 'missing-room.png';
  const result = checkSpec(source, '.');
  assert.equal(result.errors.length, 1, result.errors.join('\n'));
  assert.match(result.errors[0], /场地预约.*rooms\[1\].*RoomCard.*missing-room/);
});

test('相对图片按 spec 目录解析，嵌套实例单独绑定，未用组件不参与', t => {
  const dir = scratch(t);
  const file = join(dir, 'plan.json');
  const source = spec({ type: 'use', component: 'Wrap', args: { file: 'a.png' } });
  source.components = {
    Wrap: { root: { id: 'photo', use: 'Photo', args: { path: { $: 'file' } } } },
    Photo: { root: { type: 'image', src: { $: 'path' } } },
    Unused: { root: { type: 'image', src: 'absent.jpg' } },
  };
  writeFileSync(file, JSON.stringify(source));
  assert.match(cli(1, file), /图片丢失.*Wrap.*Photo.*a.png/);
  writeFileSync(join(dir, 'a.png'), readFileSync(script('assets/ic_cart.png')));
  cli(0, file);
  assert.match(errors({ type: 'image', src: dir }), /图片丢失/);
  assert.match(errors({ type: 'image', src: ' ' }), /图片无 src/);
  source.components.Photo.root = { type: 'use', component: 'Wrap' };
  assert.match(checkSpec(source, dir).errors[0], /循环引用/);
  assert.match(errors({ type: 'use', component: 'Unknown' }), /找不到组件/);
});

test('六位 RGB 的蓝色通道为零仍不透明，透明色、文字和子元素不算色块', () => {
  const box = { type: 'box', w: 32, h: 32, radius: 10, fill: '#ffaa00' };
  for (const fill of ['#ffaa00', '#000000', '#ff0000ff']) assert.match(errors({ ...box, fill }), /色块占位/);
  for (const change of [{ fill: '#ffaa0000' }, { fill: '#12345680' }, { text: '+' }, { children: [label('确认')] }]) {
    assert.equal(errors({ ...box, ...change }), '');
  }
  const result = checkSpec(spec({ ...box, w: 120, h: 120, fill: '#EEEeee' }), '.');
  assert.deepEqual(result.errors, []);
  assert.match(result.warns[0], /占位灰块/);
});

const count = { variable: 'cups' };
const write = (delta, variable = 'cups') => ({ type: 'set-variable', variable, value: { op: '+', left: { variable }, right: delta } });
const guard = { op: '>', left: count, right: 0 };
const minus = (when = guard, action = write(-1)) => button('−', { cases: [{ when, actions: [action] }] });
const plus = button('+', [write(1)]);
const value = label({ fn: 'text', args: [count] });

test('动态面板下的 repeater.template 检出缺号和空动作，跨状态不配对', () => {
  const root = { type: 'dynamic-panel', states: { first: { root: { type: 'repeater', template: row(value, plus) } }, second: row(minus()) } };
  assert.match(errors(root), /只有加没有减.*first.*template/);
  assert.match(errors(row(label('1'), button('-', []), button('+', [{ type: 'link', page: 'p' }]))), /数量动作无效.*\n.*数量动作无效/);
  assert.match(errors(row(value, minus(), button('＋', [write(-1)]))), /数量动作无效/);
  assert.match(errors(row(value, minus(guard, write(-1, 'other')), plus)), /数量动作无效/);
  assert.equal(errors(row(label({ variable: 'username' }), button('+', []))), '');
});

test('下限保护校验同一变量、方向、步长、所有分支，支持反向比较和嵌套点击', () => {
  for (const bad of [button('-', [write(-1)]), minus({ ...guard, op: '>=' }), minus({ ...guard, left: { variable: 'other' } }),
    minus(guard, write(-2)), button('-', { cases: [{ when: guard, actions: [write(-1)] }, { else: true, actions: [write(-1)] }] })]) {
    assert.match(errors(row(value, bad, plus)), /零值保护/);
  }
  for (const good of [minus(), minus({ op: '<=', left: 1, right: count }), minus({ ...guard, op: '>=', right: 2 }, write(-2)),
    button('-', { cases: [{ when: '=$cups > 0', do: { set: { $cups: '=$cups - 1' } } }] })]) {
    assert.equal(errors(row(value, good, { ...row(label('+')), onClick: [write(1)] })), '');
  }
});

test('加减写入相同的错误变量、同按钮混入反向动作、零值分支可绕开条件均失败', () => {
  const wrong = { variable: 'unrelated' };
  assert.match(errors(row(value, button('+', [write(1, 'unrelated')]), minus({ ...guard, left: wrong }, write(-1, 'unrelated')))), /数量动作无效/);
  assert.match(errors(row(value, plus, button('-', { cases: [
    { when: guard, actions: [write(-1)] }, { else: true, actions: [write(1)] },
  ] }))), /反向更新/);
  assert.match(errors(row(value, plus, minus('=$vip == 1 || $cups > 0'))), /零值保护/);
  assert.equal(errors(row(value, plus, minus('=$vip == 1 && $cups > 0'))), '');
  assert.equal(errors(row(button('+'), label('放大缩小'), button('-'))), '');
});

test('中继器数量更新接受 item 条件和 data-update', () => {
  const update = op => ({ type: 'data-update', target: 'cart', set: { qty: `=item.qty ${op} 1` } });
  const stepper = condition => row(button('-', { cases: [{ when: condition, do: [update('-')] }] }), label({ item: 'qty' }), button('+', [update('+')]));
  assert.equal(errors(stepper('=item.qty > 0')), '');
  assert.match(errors(stepper('=item.qty >= 0')), /零值保护/);
});

test('合计文案与金额可拆分，非 q0..5 及无变量支付页可查，历史订单和动态金额不误报', () => {
  for (const variable of ['q27', 'cartCount', 'qtyCoffee', 'quantity']) {
    assert.match(errors(row(label({ variable }), row(label('合计'), label('￥ 34.50')))), /金额写死/);
  }
  assert.match(errors(row(row(value, plus, minus()), label('应付'), label('¥'), label('19.9'))), /金额写死/);
  assert.match(errors(button('立即支付 ¥55', []), '支付方式'), /金额写死/);
  assert.match(errors(label({ fn: 'concat', args: ['合计 ¥', 30] }), '结算'), /金额写死/);
  assert.equal(errors(label({ fn: 'concat', args: ['合计 ¥', count] }), '结算'), '');
  assert.equal(errors(row(label({ variable: 'q22' }), label('实付 ¥38')), '历史订单'), '');
  assert.equal(errors(row(label({ variable: 'theme' }), label('实付 ¥38'))), '');
  assert.equal(errors(row(label('合计'), label('¥'), label(count), label('商品 ¥19')), '购物车'), '');
});

test('--rp 直接读取真实 RP11，参数可前置，文件不存在、非 RP 和截断均失败', t => {
  assert.match(cli(0, '--rp', fixture, booking), /RP11 vectors=[1-9]\d* rounded=\d+/);
  const file = join(scratch(t), 'bad.rp');
  assert.match(cli(1, booking, '--rp', file), /RP 读取失败/);
  assert.match(cli(1, booking, '--rp', booking), /RP 读取失败/);
  writeFileSync(file, readFileSync(fixture).subarray(0, 64));
  assert.match(cli(1, booking, '--rp', file), /RP 读取失败/);
});

// 在内存副本中为同一矩形切换 DOA 和路径，保留真实容器、对象引用与序列化流程。
function rectangle({ mode, curved }) {
  const file = readFileSync(fixture);
  for (const record of readRecords(file).filter(r => r.className === 'Axure:Page')) {
    const graph = parsePayload(record);
    for (const w of graph.objects.values()) {
      if (w.className !== 'Axure:DiagramObject:VectorShape') continue;
      const points = field(w.body, 'ControlPoints')?.items?.[0]?.items;
      if (points?.length !== 4) continue;
      const style = graph.objects.get(field(w.body, 'MyStyle').value);
      const props = field(style.body, 'PropList');
      const property = (key, tag, value) => {
        const p = structuredClone(props.items[0]);
        field(p, 'DOAName').value = key;
        Object.assign(field(p, 'Value'), { tag, value });
        return p;
      };
      props.items = props.items.filter(p => ![3221225543, 3221225552].includes(field(p, 'DOAName').value));
      props.items.push(property(3221225543, 6, 12));
      if (mode !== undefined) props.items.push(property(3221225552, 5, mode));
      for (const point of points) {
        for (const key of ['LowerHandle', 'HigherHandle']) {
          for (const axis of ['X', 'Y']) field(field(point, key), axis).value = curved ? 0.25 : NaN;
        }
      }
      const raw = encodeRecord(record, record.strings, encodePayload(graph.roots));
      return replaceRecords(file, [{ record, raw }]);
    }
  }
  assert.fail('样本未找到矩形');
}

test('真实二进制中的正半径配直角路径或模式 0 均失败，带曲线手柄可通过', t => {
  const path = join(scratch(t), 'square.rp');
  writeFileSync(path, rectangle({ curved: false }));
  assert.match(cli(1, booking, '--rp', path), /圆角几何异常.*radius=12 ControlPoints=4/);
  assert.match(checkRp(rectangle({ curved: true, mode: 0 })).errors.join('\n'), /圆角模式异常.*3221225552/);
  const ok = checkRp(rectangle({ curved: true }));
  assert.ok(ok.rounded > 0);
  assert.deepEqual(ok.errors, []);
});
