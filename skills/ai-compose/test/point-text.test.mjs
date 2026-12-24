import test from 'node:test';
import assert from 'node:assert/strict';
import {
  createDocument, getValue, parseAiStream, parseDictBlock, readAiBytes,
  saveAiFile, serializeAiStream, setText, textToArt,
} from 'ai-file';
import { addPointText } from '../lib/point-text.mjs';
import { textPayload } from '../lib/inspect.mjs';

const board = { name: '正面', width: 240, height: 160 };
const blank = () => serializeAiStream(createDocument({ artboards: [board], layerName: '标题' }));

// 只测试编号、字距和范围的传递。这里的字形和度量为合成数据，不代表实际字体覆盖。
function fixture(text = '山海 2026') {
  const glyphs = [];
  let x = 0;
  for (const ch of text) {
    const advance = ch === ' ' ? 5.25 : ch.charCodeAt(0) < 128 ? 10.5 : 20;
    glyphs.push({ id: ch.charCodeAt(0), x, advance });
    x += advance;
  }
  return { text, font: 'ExampleSC-Regular', size: 20, x: 16.25, y: 72.5, glyphs };
}

function checkStory(doc, spec, text = spec.text) {
  assert.deepEqual(doc.warnings, []);
  assert.equal(doc.layers.length, 1);
  assert.equal(doc.layers[0].layerName, '标题');
  assert.equal(doc.layers[0].children.length, 1);
  const [art] = doc.layers[0].children;
  assert.equal(art.type, 'text');
  assert.equal(art.undoFree, false);
  for (const key of ['StoryIndex', 'FrameIndex', 'FreeUndo']) {
    assert.equal(getValue(art.textObject, key), 0);
  }
  assert.deepEqual(doc.header.documentFonts, [spec.font]);
  assert.deepEqual(doc.text.fonts.map(f => f.postScriptName), [spec.font]);
  assert.equal(doc.text.stories.length, 1);
  assert.equal(doc.text.frames.length, 1);
  const story = doc.text.stories[art.storyIndex];
  const frame = doc.text.frames[story.frameIds[art.frameIndex]];
  assert.equal(frame.kind, 'point');
  assert.deepEqual(doc.text.rulerOrigin, [8071.5, 8111.5]);
  assert.deepEqual(frame.anchor, [8071.5 + spec.x, 8111.5 + spec.y]);
  assert.deepEqual(frame.matrix, [1, 0, 0, 1, 0, 0]);
  assert.equal(story.text, text + '\r');
  assert.deepEqual(story.frameIds, [0]);
  assert.deepEqual(story.paragraphs, []);
  assert.equal(doc.text.defaultParagraph.autoLeading, 1.2);
  for (const runs of [story.chars, story.lines]) {
    assert.equal(runs.length, 1);
    assert.equal(runs[0].start, 0);
    assert.equal(runs[0].length, text.length + 1);
  }
  const { style } = story.chars[0];
  assert.equal(style.font.postScriptName, spec.font);
  assert.equal(style.size, spec.size);
  assert.equal(style.fill.space, 'rgb');
  assert.equal(style.fill.alpha, 1);
  assert.deepEqual(style.fill.values, [0, 0, 0]);
  assert.equal(style.stroke, null);
  const [line] = story.lines;
  assert.equal(line.frameId, frame.id);
  assert.deepEqual(textToArt(doc.text, frame, line.x, line.y), [spec.x, -spec.y]);
  return line;
}

test('从空图层写入一个中文点文字对象，字距、段尾、样式和原始字节一致', () => {
  const input = blank();
  const original = input.slice();
  assert.equal(parseAiStream(input).text, undefined);
  const spec = fixture();
  spec.glyphs[1].id = 421;
  spec.glyphs[1].x = 19.75;
  const stream = addPointText(input, spec);
  assert.ok(stream instanceof Uint8Array);
  assert.deepEqual(input, original);
  assert.deepEqual(stream, addPointText(input, spec));
  const doc = parseAiStream(stream);
  assert.equal(doc.artboards[0].name, '正面');
  const line = checkStory(doc, spec);
  assert.deepEqual(line.glyphIds, [23665, 421, 32, 50, 48, 50, 54, 0]);
  assert.deepEqual(line.positions, [0, 19.75, 40, 45.25, 55.75, 66.25, 76.75, 87.25, 87.25]);

  // 在 Txt2 类型视图之外直接核对 ASCII85 解码后的 UTF-16BE 正文与布局关键字。
  const [begin, end] = doc.sections.textDocument;
  const { roots: [block] } = parseDictBlock(doc.statements, begin + 1, end);
  const bytes = Buffer.from(block.binary);
  // “山”是 0x5c71，首字节在 Txt2 括号串里转义为 5c 5c。
  assert.ok(bytes.includes(Buffer.from('28feff5c5c716d7700200032003000320036000d29', 'hex')));
  for (const key of ['CoolTypeFont', 'SimplePaint', 'PC', 'F', 'R', 'L', 'S', 'G']) {
    assert.ok(bytes.includes(`/99 /${key} `), key);
  }
});

test('ASCII85 到达 100 字符切行边界时保留完整终止符', () => {
  const spec = { ...fixture('A'), font: 'E'.repeat(5) };
  const stream = addPointText(blank(), spec);
  assert.match(stream.toString('latin1'), /\r% [^\r]{99}~>\r/);
  assert.ok(textPayload(stream).includes('/CoolTypeFont'));
  checkStory(parseAiStream(stream), spec);
});

test('文字框与字号保持实数类型，单段使用默认段落属性', () => {
  const spec = { ...fixture(), size: 22, x: 14.5, y: 90.5 };
  const stream = addPointText(blank(), spec);
  const raw = textPayload(stream).toString('latin1');
  assert.match(raw, /\/0 \[ 8086\.0 8202\.0 \]/);
  assert.match(raw, /\/1 22\.0 \/89 22\.0/);
  const doc = parseAiStream(stream);
  checkStory(doc, spec);
  assert.equal(doc.text.stories[0].raw.get('0').has('5'), false);
  assert.equal(doc.text.root.get('1').get('0').get('8'), true);
});

test('指定字体度量时，回车使用空格字形和推进量，文字框止于正文末尾', () => {
  // 两组度量取自 Adobe 31 的 multi-export.ai 和 layers.ai，正文使用不含空格的合成字形。
  for (const metrics of [
    { spaceId: 1, spaceAdvance: 6.78369, ascent: 26.78418, descent: 8, fontType: 0,
      version: 'Version 2.115;PS 2.000;hotconv 1.0.81;makeotf.lib2.5.63406' },
    { spaceId: 3, spaceAdvance: 7.7793, ascent: 24.02832, descent: 9.0918, fontType: 1,
      version: 'Version 5.01.2x' },
  ]) {
    const spec = { ...fixture('山海'), metrics };
    const doc = parseAiStream(addPointText(blank(), spec));
    const reopened = readAiBytes(saveAiFile(doc)).document;
    const line = checkStory(reopened, spec);
    assert.deepEqual(line.glyphIds, [23665, 28023, metrics.spaceId]);
    assert.deepEqual(line.positions.slice(0, -1), [0, 20, 40]);
    assert.ok(Math.abs(line.positions.at(-1) - 40 - metrics.spaceAdvance) < 1e-8);
    const { root, fonts, stories } = reopened.text;
    const fontData = root.get('0').get('1').get('0')[0].get('0').get('0');
    // 显式核对 /2，避免 ai-file 将缺失字段读成默认值 0 而误通过。
    assert.equal(fontData.get('2'), metrics.fontType);
    assert.equal(fontData.get('5'), metrics.version);
    assert.equal(fonts[0].fontType, metrics.fontType);
    assert.equal(fonts[0].version, metrics.version);
    let run = stories[0].raw.get('1').get('2')[0];
    for (const kind of ['PC', 'F', 'R', 'R', 'L', 'S']) {
      assert.equal(run.get('99').name, kind);
      run = run.get('6')[0];
    }
    assert.equal(run.get('99').name, 'G');
    assert.deepEqual(run.get('1'), [0, -metrics.ascent, 40, metrics.descent]);
    const [left, top, right, bottom] = run.get('8');
    const [x, y] = reopened.text.frames[0].anchor;
    assert.deepEqual([left, right], [x, x + 40]);
    assert.ok(Math.abs(top - (y - metrics.ascent)) < 1e-8);
    assert.ok(Math.abs(bottom - (y + metrics.descent)) < 1e-8);
  }
});

test('提供 metrics 后缺失或无效字段会报错，避免回退到合成度量', () => {
  const input = blank();
  const spec = fixture('海');
  const valid = { spaceId: 1, spaceAdvance: 4, ascent: 17, descent: 5, fontType: 0, version: 'Version 1' };
  for (const [key, value] of Object.entries({
    spaceId: 0, spaceAdvance: NaN, ascent: 0, descent: -5, fontType: -1, version: ' ',
  })) {
    for (const bad of [undefined, value]) {
      const metrics = { ...valid, [key]: bad };
      assert.throws(() => addPointText(input, { ...spec, metrics }), new RegExp(`metrics\\.${key}`));
    }
  }
});

test('英文、中文、全角标点和需要转义的字节保持逐字定位', () => {
  for (const text of ['City', '山海', '山海，City 2028！', '山(海)\\']) {
    const spec = fixture(text);
    const line = checkStory(parseAiStream(addPointText(blank(), spec)), spec);
    assert.deepEqual(line.glyphIds.slice(0, -1), spec.glyphs.map(g => g.id));
    assert.deepEqual(line.positions.slice(0, -2), spec.glyphs.map(g => g.x));
  }
});

test('内存 .ai 保存、改字、重开再改字，正文和样式范围随之更新', () => {
  const spec = fixture();
  const doc = parseAiStream(addPointText(blank(), spec));
  let file = readAiBytes(saveAiFile(doc));
  assert.equal(checkStory(file.document, spec).glyphIds.length, spec.text.length + 1);
  for (const text of ['山海之间 2027', '山海，City 2028！']) {
    const { document, container } = file;
    setText(document, document.layers[0].children[0], text);
    file = readAiBytes(saveAiFile(document, container));
    const line = checkStory(file.document, spec, text);
    // ai-file 0.1.0 保留原始布局缓存，长度变化时回读丢弃过期字位，并未执行重排。
    assert.deepEqual(line.glyphIds, []);
    assert.deepEqual(line.positions, []);
  }
});

test('记录 ai-file 0.1.0 的限制：等长换字后重开，正文已变，缓存字形仍旧', () => {
  const spec = fixture('山海 2026');
  const doc = parseAiStream(addPointText(blank(), spec));
  const originalIds = checkStory(doc, spec).glyphIds;
  setText(doc, doc.layers[0].children[0], '山海 2027');
  const reopened = readAiBytes(saveAiFile(doc)).document;
  const line = checkStory(reopened, spec, '山海 2027');
  assert.deepEqual(line.glyphIds, originalIds);
});

test('拒绝重复插入、多画板、非单行、缺字及错误的字形度量', () => {
  const input = blank();
  const spec = fixture('海');
  assert.throws(() => addPointText(addPointText(input, spec), spec), /空图层/);
  const multi = createDocument({ artboards: [board, board] });
  assert.throws(() => addPointText(serializeAiStream(multi), spec), /单画板/);
  const invalid = (change, reason) => assert.throws(() => addPointText(input, { ...spec, ...change }), reason);
  for (const text of ['', '山\r海', '山\n海', '𠀀']) invalid({ text }, /text/);
  invalid({ font: 'Bad\rName' }, /font/);
  invalid({ size: 0 }, /size/);
  invalid({ y: NaN }, /y/);
  invalid({ glyphs: [] }, /glyphs/);
  for (const change of [{ id: 0 }, { advance: Infinity }, { x: NaN }]) {
    invalid({ glyphs: [{ ...spec.glyphs[0], ...change }] }, /glyphs\[0\]/);
  }
});
