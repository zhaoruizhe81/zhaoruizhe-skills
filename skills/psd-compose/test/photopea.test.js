import test from 'node:test';
import assert from 'node:assert/strict';
import { describeLayer, differences, fontWarnings } from '../scripts/photopea-structure.mjs';

const px = value => ({ value, units: 'Pixels' });
const common = { enabled: true, present: true, opacity: 0.75, blendMode: 'normal',
  size: px(4), color: { r: 44, g: 75, b: 15 } };
const title = { name: '标题', hidden: false, opacity: 0.9, blendMode: 'multiply',
  text: { text: '城市 City\n春日 2026' }, mask: { disabled: false }, effects: {
    stroke: [{ ...common, position: 'outside', fillType: 'color' }],
    dropShadow: [{ ...structuredClone(common), angle: 113, distance: px(14), useGlobalLight: false,
      choke: px(0), noise: 0, antialiased: false, layerConceals: true }],
  } };
const root = { name: '排版', hidden: true, opacity: 0.92, blendMode: 'normal',
  children: [{ name: '标题组', children: [title] }] };
const describe = layer => ({ layers: [describeLayer(layer)] });
const expected = describe(root);

test('independent comparison checks appearance, adjustments, filters and shared sources', () => {
  const layer = { fillOpacity: 0.3, mask: { userMaskDensity: 0.4, userMaskFeather: 7 },
    effects: { bevel: { angle: 89 } }, placedLayer: { filter: { enabled: true, list: [
      { type: 'gaussian blur', enabled: true, filter: { radius: { value: 2, units: 'Pixels' } } },
    ] } } };
  const a = { layers: [describeLayer(layer), describeLayer({adjustment:{type:'brightness/contrast',brightness:20}})] };
  a.layers[0].smartObject.source = 0;
  const b = structuredClone(a);
  const smart = b.layers[0];
  smart.fillOpacity = 0.2;
  smart.mask.density = 0;
  smart.mask.feather = 6;
  smart.styles.bevel[0].angle++;
  smart.filters.list[0].filter.radius.value++;
  smart.smartObject.source++;
  b.layers[1].adjustment.brightness++;
  assert.equal(differences(a,b).length, 7);
});

test('paragraph dimensions and effective run values survive style deduplication', () => {
  const text = { text: 'AB', shapeType: 'box', boxBounds: [0,0,100,50], style: { fontSize: 12 },
    styleRuns: [{ length: 1, style: { tracking: 10 } }, { length: 1, style: { tracking: 25 } }] };
  const before = describe({ text: structuredClone(text) });
  for (const run of text.styleRuns) run.style.fontSize = 12;
  delete text.style.fontSize;
  assert.deepEqual(differences(before, describe({ text })), []);
  text.styleRuns[1].style.tracking++;
  text.boxBounds[2]++;
  assert.equal(differences(before, describe({ text })).length, 2);
});

function mutate(path, value) {
  const changed = structuredClone(root);
  const parts = path.split('.');
  const key = parts.pop();
  const target = parts.reduce((obj, part) => obj[part], changed);
  target[key] = value;
  return differences(expected, describe(changed));
}

const prefix = 'children.0.children.0.';
const heading = { name: '标题', indices: [0, 1, 0], text: '城城\n市 A', font: '甲' };

test('同名层按路径匹配，字体待验独立于结构差异', () => {
  const other = { ...heading, indices: [1, 0], font: '乙' };
  const input = [heading, other], output = [other, { ...heading, font: '丙' }];
  assert.deepEqual(fontWarnings(input, output), [
    { layer: '标题', indices: [0, 1, 0], characters: '城市A', from: '甲', to: '丙', status: '待验' },
  ]);
  assert.deepEqual(differences({ ...expected, typography: input }, { ...expected, typography: output }), []);
  assert.deepEqual(fontWarnings([heading], [other]), []);
});

test('分段字体按 UTF-16 计长，继承默认字体并准确列出替代字符', () => {
  const input = { ...heading, text: '𠮷日AB', runs: [{ length: 3 }, { length: 2, font: '乙' }] };
  const output = { ...input, runs: [{ length: 2, font: '丙' }, { length: 1 },
    { length: 1, font: '乙' }, { length: 1, font: '丁' }] };
  assert.deepEqual(fontWarnings([input], [output]).map(w => [w.characters, w.from, w.to]),
    [['𠮷', '甲', '丙'], ['B', '乙', '丁']]);
  const shifted = { ...input, runs: [{ length: 2 }, { length: 3, font: '乙' }] };
  assert.equal(fontWarnings([input], [shifted])[0].characters, '日');
});

test('同字体拆段、合段与改字引起的长度变化不告警', () => {
  const edited = { ...heading, text: '城市夜景', runs: [{ length: 2 }, { length: 2, font: '甲' }] };
  assert.deepEqual(fontWarnings([heading], [edited]), []);
  const input = { ...heading, text: '城A', runs: [{ length: 1 }, { length: 1, font: '乙' }] };
  const output = { ...input, text: '城市夜景A', runs: [{ length: 4 }, { length: 1, font: '乙' }] };
  assert.deepEqual(fontWarnings([input], [output]), []);
});

test('隐藏组和深层文字的逐字段差异包含完整路径', () => {
  const cases = { hidden: false, blendMode: 'screen', opacity: 0.4 };
  const nested = { hidden: true, blendMode: 'normal', opacity: 0.5, 'mask.disabled': true,
    'text.text': '改字', 'effects.disabled': true, 'effects.scale': 0.75,
    'effects.stroke.0.position': 'inside', 'effects.stroke.0.fillType': 'gradient',
    'effects.dropShadow.0.angle': 114, 'effects.dropShadow.0.distance.value': 15,
    'effects.dropShadow.0.useGlobalLight': true, 'effects.dropShadow.0.noise': 0.1,
    'effects.dropShadow.0.choke.value': 3, 'effects.dropShadow.0.antialiased': true,
    'effects.dropShadow.0.layerConceals': false };
  for (const style of ['stroke', 'dropShadow']) {
    for (const [key, value] of Object.entries({ enabled: false, present: false, opacity: 0.6,
      blendMode: 'screen', 'size.value': 5, 'size.units': 'Percent',
      'color.r': 45, 'color.g': 76, 'color.b': 16 })) nested[`effects.${style}.0.${key}`] = value;
  }
  for (const [path, value] of Object.entries(nested)) cases[prefix + path] = value;
  for (const [path, value] of Object.entries(cases)) {
    const errors = mutate(path, value);
    const field = path.replace('effects.', 'styles.').replace('text.text', 'text').replace(/\.(\d+)/g, '[$1]');
    assert.equal(errors.length, 1, path);
    assert.ok(errors[0].startsWith(`document.layers[0].${field}:`), errors[0]);
  }
});

test('不透明度、RGB 和尺寸分别限定误差，缺失或新增效果必须报错', () => {
  assert.deepEqual(differences(expected, structuredClone(expected)), []);
  for (const [path, base, tolerance] of [['opacity', 0.9, 1 / 255],
    ['effects.stroke.0.opacity', 0.75, 1 / 255], ['effects.dropShadow.0.color.r', 44, 0.5],
    ['effects.stroke.0.size.value', 4, 1e-6]]) {
    assert.deepEqual(mutate(prefix + path, base + tolerance), []);
    assert.equal(mutate(prefix + path, base + tolerance + 0.00001).length, 1);
  }
  assert.equal(mutate(prefix + 'effects.stroke', []).length, 1);
  assert.equal(mutate(prefix + 'effects.dropShadow.1', common).length, 1);
});
