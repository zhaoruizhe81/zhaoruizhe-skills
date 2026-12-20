'use strict';

const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const JSZip = require('jszip');
const { PNG } = require('pngjs');
const { builder, verify } = require('../scripts/archive.cjs');
const { expectedBoards, compareBoards, chooseText } = require('../scripts/photopea-check.cjs');

const W = 24;
const H = 12;
const LONG_PARAGRAPH = '这是一段很长的中文段落，用来描述页面里的详细说明文字，不适合作为快速验证的目标内容。';

function scratch(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'h2s-photopea-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  return dir;
}

function backgroundPng() {
  const png = new PNG({ width: W, height: H });
  for (let i = 3; i < png.data.length; i += 4) png.data[i] = 255;
  return PNG.sync.write(png);
}

async function buildArchive(t, boards) {
  const dir = scratch(t);
  const out = path.join(dir, 'sample.sketch');
  const doc = builder({ canvas: { w: W, h: H } });
  for (const { spec, data, png } of boards) doc.add(spec, data, png);
  await doc.save(out, []);
  return { out, bytes: fs.readFileSync(out) };
}

async function editArchive(bytes, mutate) {
  const zip = await JSZip.loadAsync(bytes);
  await mutate(zip);
  return zip.generateAsync({ type: 'nodebuffer', compression: 'DEFLATE' });
}

async function editPage(bytes, mutate) {
  return editArchive(bytes, async zip => {
    const document = JSON.parse(await zip.file('document.json').async('string'));
    const ref = `${document.pages[0]._ref}.json`;
    const page = JSON.parse(await zip.file(ref).async('string'));
    mutate(page);
    zip.file(ref, JSON.stringify(page));
  });
}

test('expectedBoards returns original board order with bitmap null and text strings', async t => {
  const { bytes } = await buildArchive(t, [
    {
      spec: { name: '首页' },
      data: { texts: [
        { t: '你好，设计稿', cls: 'title' },
        { t: LONG_PARAGRAPH, cls: 'copy' },
        { t: '第一行\n第二行', cls: 'multiline' },
      ] },
      png: backgroundPng(),
    },
    { spec: { name: '尾页' }, data: { texts: [{ t: '尾页画板文字', cls: 'tail' }] } },
  ]);

  const boards = await expectedBoards(bytes);
  assert.deepEqual(boards, [
    {
      name: '首页',
      layers: [
        { name: 'screen', text: null },
        { name: 'title', text: '你好，设计稿' },
        { name: 'copy', text: LONG_PARAGRAPH },
        { name: 'multiline', text: '第一行\n第二行' },
      ],
    },
    { name: '尾页', layers: [{ name: 'tail', text: '尾页画板文字' }] },
  ]);

  const page = await verify(bytes);
  assert.equal(page.layers.length, 2);
  await assert.rejects(verify(bytes, 3), /Artboard count mismatch/);
  await assert.rejects(verify(bytes, 1), /Artboard count mismatch/);
});

test('expectedBoards rejects multi-page and damaged archives', async t => {
  const { bytes } = await buildArchive(t, [
    { spec: { name: '唯一页' }, data: { texts: [{ t: '正文', cls: 'body' }] } },
  ]);

  const multiPage = await editArchive(bytes, async zip => {
    const document = JSON.parse(await zip.file('document.json').async('string'));
    document.pages.push({ _class: 'MSJSONFileReference', _ref: 'pages/second' });
    zip.file('document.json', JSON.stringify(document));
    zip.file('pages/second.json', JSON.stringify({ _class: 'page', do_objectID: 'second', name: 'Second', layers: [] }));
  });
  await assert.rejects(expectedBoards(multiPage), /exactly one page/);

  await assert.rejects(expectedBoards(Buffer.from('not a zip archive')));
  const missingMeta = await editArchive(bytes, zip => zip.remove('meta.json'));
  await assert.rejects(expectedBoards(missingMeta), /Missing archive entry: meta\.json/);
});

test('expectedBoards rejects unsupported layers, bad text layers and missing images', async t => {
  const { bytes } = await buildArchive(t, [
    { spec: { name: '首页' }, data: { texts: [{ t: '正常文字', cls: 'title' }] }, png: backgroundPng() },
  ]);

  const unsupported = await editPage(bytes, page => {
    page.layers[0].layers.push({
      _class: 'shapeGroup', name: 'shape', frame: { x: 0, y: 0, width: 4, height: 4 }, layers: [],
    });
  });
  await assert.rejects(expectedBoards(unsupported), /Unsupported layer class at boards\[0\] layers\[2\]: shapeGroup/);

  const brokenText = await editPage(bytes, page => {
    delete page.layers[0].layers[1].attributedString;
  });
  await assert.rejects(expectedBoards(brokenText), /Invalid text layer at boards\[0\] layers\[1\]/);

  const missingImage = await editArchive(bytes, zip => {
    const image = Object.keys(zip.files).find(name => /^images\/.*\.png$/.test(name));
    assert.ok(image, '归档应包含背景图');
    zip.remove(image);
  });
  await assert.rejects(expectedBoards(missingImage), /Missing image: images\//);
});

test('compareBoards accepts equal structures and normalizes CR/CRLF to LF', () => {
  const expected = [
    {
      name: '首页',
      layers: [
        { name: 'screen', text: null },
        { name: 'title', text: '第一行\n第二行' },
      ],
    },
    { name: '尾页', layers: [{ name: 'tail', text: '单行' }] },
  ];
  const actual = [
    {
      name: '首页',
      layers: [
        { name: 'screen', text: null },
        { name: 'title', text: '第一行\r\n第二行' },
      ],
    },
    { name: '尾页', layers: [{ name: 'tail', text: '单行' }] },
  ];
  assert.deepEqual(compareBoards(expected, actual), { boards: 2, layers: 3 });
  actual[0].layers[1].text = '第一行\r第二行';
  assert.deepEqual(compareBoards(expected, actual), { boards: 2, layers: 3 });

  const crlfExpected = [{ name: '页', layers: [{ name: 'text', text: 'A\r\nB\rC' }] }];
  const lfActual = [{ name: '页', layers: [{ name: 'text', text: 'A\nB\nC' }] }];
  assert.deepEqual(compareBoards(crlfExpected, lfActual), { boards: 1, layers: 1 });
});

test('compareBoards reports positions for count, name, order, background and text mismatches', () => {
  const expected = [
    {
      name: '首页',
      layers: [
        { name: 'screen', text: null },
        { name: 'title', text: '你好' },
      ],
    },
    { name: '尾页', layers: [{ name: 'tail', text: '尾页' }] },
  ];
  const clone = () => JSON.parse(JSON.stringify(expected));

  assert.throws(() => compareBoards(expected, expected.slice(0, 1)),
    /Board count mismatch: expected 2, got 1/);
  assert.throws(() => compareBoards(expected.slice(0, 1), expected),
    /Board count mismatch: expected 1, got 2/);

  const swappedBoards = clone().reverse();
  assert.throws(() => compareBoards(expected, swappedBoards),
    /Board name mismatch at boards\[0\]: expected "首页", got "尾页"/);

  const missingLayer = clone();
  missingLayer[0].layers.pop();
  assert.throws(() => compareBoards(expected, missingLayer),
    /Layer count mismatch at boards\[0\] \("首页"\): expected 2, got 1/);

  const swappedLayers = clone();
  [swappedLayers[0].layers[0], swappedLayers[0].layers[1]] = [swappedLayers[0].layers[1], swappedLayers[0].layers[0]];
  assert.throws(() => compareBoards(expected, swappedLayers),
    /Layer name mismatch at boards\[0\] \("首页"\) layers\[0\]: expected "screen", got "title"/);

  const changedBackground = clone();
  changedBackground[0].layers[0].text = 'screen';
  assert.throws(() => compareBoards(expected, changedBackground),
    /Layer text mismatch at boards\[0\] \("首页"\) layers\[0\] "screen": expected null, got "screen"/);

  const changedText = clone();
  changedText[0].layers[1].text = '你好！';
  assert.throws(() => compareBoards(expected, changedText),
    /Layer text mismatch at boards\[0\] \("首页"\) layers\[1\] "title": expected "你好", got "你好！"/);

  const renamedLayer = clone();
  renamedLayer[1].layers[0].name = 'tail_renamed';
  assert.throws(() => compareBoards(expected, renamedLayer),
    /Layer name mismatch at boards\[1\] \("尾页"\) layers\[0\]: expected "tail", got "tail_renamed"/);

  assert.throws(() => compareBoards(expected, null), /requires two board arrays/);
  const invalidText = clone();
  invalidText[0].layers[1].text = undefined;
  assert.throws(() => compareBoards(expected, invalidText),
    /Invalid layer text at boards\[0\] \("首页"\) layers\[1\] "title" \(actual\)/);
});

test('chooseText skips bitmaps and paragraphs, preferring short multi-character Chinese titles', () => {
  const boards = [
    {
      name: '首页',
      layers: [
        { name: 'screen', text: null },
        { name: 'paragraph', text: LONG_PARAGRAPH },
        { name: 'glyph_0', text: '你' },
        { name: 'title', text: '欢迎使用设计系统' },
        { name: 'english', text: 'Hello' },
      ],
    },
    { name: '第二页', layers: [{ name: 'shorter', text: '页面标题' }] },
  ];
  assert.deepEqual(chooseText(boards), { board: 1, layer: 0 });
  assert.deepEqual(chooseText([boards[0]]), { board: 0, layer: 3 });

  const fallback = [
    {
      name: '只有段落',
      layers: [
        { name: 'multiline', text: '第一行\n第二行' },
        { name: 'english', text: 'JSONEND' },
        { name: 'long', text: 'A very long paragraph that should never win while a short line exists.' },
      ],
    },
  ];
  assert.deepEqual(chooseText(fallback), { board: 0, layer: 1 });
});

test('chooseText returns null when boards contain no text', () => {
  assert.equal(chooseText(null), null);
  assert.equal(chooseText([]), null);
  assert.equal(chooseText([{ name: '首页', layers: [{ name: 'screen', text: null }] }]), null);
  assert.equal(chooseText([{ name: 'a', layers: [{ name: 'empty', text: '' }, { name: 'blank', text: ' \r\n\t ' }] }]), null);
  assert.equal(chooseText([{ name: 'a' }, null]), null);
});

test('builder archive flows through expectedBoards and chooseText', async t => {
  const { bytes } = await buildArchive(t, [
    {
      spec: { name: '首页' },
      data: { texts: [
        { t: LONG_PARAGRAPH, cls: 'copy' },
        { t: '设计稿标题', cls: 'title' },
        { t: '第一行\n第二行', cls: 'multiline' },
      ] },
      png: backgroundPng(),
    },
  ]);

  const expected = await expectedBoards(bytes);
  assert.deepEqual(chooseText(expected), { board: 0, layer: 2 });

  // 模拟 Photopea 面板逆序，再由主流程还原原顺序后比对。
  const panels = expected
    .map(board => ({
      name: board.name,
      layers: [...board.layers].reverse().map(layer => ({
        ...layer,
        text: typeof layer.text === 'string' ? layer.text.replace(/\n/g, '\r\n') : layer.text,
      })),
    }))
    .reverse();
  const restored = panels.reverse().map(board => ({ name: board.name, layers: board.layers.reverse() }));
  assert.deepEqual(compareBoards(expected, restored), { boards: 1, layers: 4 });
});
