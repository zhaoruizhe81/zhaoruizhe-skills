import test from 'node:test';
import assert from 'node:assert/strict';
import { readPsd, writePsdBuffer } from 'ag-psd';
import { verifyLayers } from '../lib/gate.js';
import { describeLayer, differences, structure } from '../scripts/photopea-structure.mjs';

const size = { width: 301, height: 97 };
const color = { r: 21, g: 78, b: 234 };
const layer = {
  name: 'curve', hidden: false, opacity: 1, blendMode: 'normal',
  vectorMask: { paths: [{ operation: 'combine', fillRule: 'non-zero', knots: [
    { linked: true, points: [-5, 12, 10, 12, 25, 12] },
    { linked: false, points: [65, 40, 70, 50, 72, 71] },
    { linked: false, points: [120, 5, 120, 5, 120, 5] },
  ] }] },
  vectorFill: { type: 'solid', name: 'Sky', style: 'linear', smoothness: 0.735,
    colorStops: [{ color, location: 0.123, midpoint: 0.456 }, { color, location: 1 }],
    opacityStops: [{ location: 0, opacity: 0.813 }, { location: 1, opacity: 1 }] },
  vectorStroke: { strokeEnabled: true, fillEnabled: true, opacity: 0.874,
    lineWidth: { units: 'Pixels', value: 4 }, lineDashSet: [{ units: 'Points', value: 2 }],
    lineAlignment: 'center', content: { type: 'color', color: { ...color } } },
};
const doc = item => ({ ...size, layers: [describeLayer(item)] });
const gate = (a, b) => verifyLayers([a], [b], 'layers', [], size);

test('real PSD round trip preserves curves, gradient quantization and stroke descriptors', () => {
  const bytes = writePsdBuffer({ ...size, children: [layer] });
  const back = readPsd(bytes, { skipLayerImageData: true, skipCompositeImageData: true }).children[0];
  assert.equal(gate(layer, back)[0].vectorMask, 1);
  assert.equal(back.vectorStroke.opacity, 0.87);
  assert.equal(back.vectorFill.colorStops[0].midpoint, 0.46);
  const summary = structure(bytes).layers[0];
  assert.equal(summary.vectorMask.paths[0].knots[0].linked, true);
  assert.equal(summary.vectorStroke.content.color.b, 234);
  assert.equal(summary.vectorFill.name, 'Sky');
});

test('both checks catch vector losses and changes, including every handle coordinate', () => {
  const edits = [
    ['vectorMask', undefined], ['vectorFill', undefined], ['vectorStroke', undefined],
    ['vectorMask.disable', true], ['vectorMask.invert', true], ['vectorMask.fillStartsWithAllPixels', true],
    ['vectorMask.paths.0.open', true], ['vectorMask.paths.0.operation', 'subtract'],
    ['vectorMask.paths.0.fillRule', 'even-odd'], ['vectorMask.paths.0.knots.0.linked', false],
    ['vectorMask.paths.0.knots', []], ['vectorFill.colorStops.0.color.r', 1],
    ['vectorFill.colorStops.0.location', 0.54], ['vectorFill.opacityStops.0.opacity', 0.4],
    ['vectorStroke.content.color.b', 0], ['vectorStroke.lineWidth.value', 2],
    ['vectorStroke.lineDashSet.0.units', 'Pixels'], ['vectorStroke.lineAlignment', 'outside'],
    ['vectorStroke.strokeEnabled', false], ['vectorStroke.fillEnabled', false],
    ...Array.from({ length: 6 }, (_, i) => [`vectorMask.paths.0.knots.0.points.${i}`, 44]),
  ];
  for (const [path, value] of edits) {
    const changed = structuredClone(layer);
    const keys = path.split('.'), field = keys.pop();
    keys.reduce((obj, key) => obj[key], changed)[field] = value;
    const diagnostic = path.replace(/\.(\d+)/g, '[$1]');
    assert.throws(() => gate(layer, changed), e => e.message.includes(diagnostic), path);
    assert.ok(differences(doc(layer), doc(changed)).join().includes(diagnostic), path);
  }
});

test('8.24 tolerance follows each document axis through nested groups', () => {
  const group = { name: 'group', hidden: false, children: [layer] };
  const changed = structuredClone(group);
  const points = changed.children[0].vectorMask.paths[0].knots[0].points;
  points[0] += 300 / 2 ** 24;
  points[1] += 96 / 2 ** 24;
  gate(group, changed);
  assert.deepEqual(differences(doc(group), doc(changed)), []);
  points[1] += 2 / 2 ** 24;
  assert.throws(() => gate(group, changed), /points\[1\]/);
  assert.match(differences(doc(group), doc(changed)).join(), /points\[1\]/);
});

test('only Photopea may add an inactive stroke to a fill-only shape', () => {
  const { vectorStroke, ...fillOnly } = layer;
  const saved = structuredClone(fillOnly);
  saved.vectorStroke = { strokeEnabled: false, fillEnabled: true, lineWidth: { units: 'Pixels', value: 1 } };
  Object.assign(saved.vectorFill, { dither: false, reverse: false, offset: { x: 0, y: 0 } });
  assert.deepEqual(differences(doc(fillOnly), doc(saved)), []);
  assert.throws(() => gate(fillOnly, saved), /vectorStroke/);
  saved.vectorStroke.fillEnabled = false;
  assert.match(differences(doc(fillOnly), doc(saved)).join(), /vectorStroke/);
  saved.vectorStroke = vectorStroke;
  assert.match(differences(doc(fillOnly), doc(saved)).join(), /vectorStroke/);
  delete saved.vectorStroke;
  saved.vectorFill.offset.x = 0.1;
  assert.match(differences(doc(fillOnly), doc(saved)).join(), /offset.x/);
});
