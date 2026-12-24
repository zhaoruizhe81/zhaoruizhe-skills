import { parseAiStream, writeDict } from 'ai-file';

// 字段按 ai-file@0.1.0 的 text/txt2.js 及本地 Adobe 31 点文字对照组织。
const dict = fields => new Map(Object.entries(fields));
const tagged = (name, fields) => new Map([['99', { name }], ...Object.entries(fields)]);
const resources = values => dict({ 0: values.map(value => dict({ 0: value })) });
const id = index => ({ raw: `d27aaef4-34a5-460a-8b1d-${String(index).padStart(12, '0')}` });
const sheet = (index, fields) => new Map([['97', id(index)], ...Object.entries(fields)]);
const real = value => ({ real: value });
const precision = 10;

// Txt2 的实数与索引是不同类型。即使字号为整数，也须保留小数点。
function encodeText(root) {
  const fields = map => [...map].map(([k, v]) => `/${k} ${encode(v)}`).join(' ');
  function encode(v) {
    if (v instanceof Map) return `<< ${fields(v)} >>`;
    if (Array.isArray(v)) return `[ ${v.map(encode).join(' ')} ]`;
    if (typeof v === 'boolean' || Number.isSafeInteger(v)) return String(v);
    if (typeof v === 'number' || v.real !== undefined) {
      const n = v.real ?? v;
      if (!Number.isFinite(n) || Math.abs(n) >= 1e21) throw new RangeError('Txt2 实数超出范围');
      return n.toFixed(precision).replace(/(\.\d*?)0+$/, '$1').replace(/\.$/, '.0');
    }
    if (v.name) return `/${v.name}`;
    const bytes = v.raw ?? Buffer.from('\ufeff' + v, 'utf16le').swap16().toString('latin1');
    return '(' + bytes.replace(/[\\()]/g, '\\$&') + ')';
  }
  return Buffer.from(' ' + fields(root), 'latin1');
}

function validate({ id, text, font, size, x, y, glyphs, metrics, tracking = 0 }) {
  if (typeof text !== 'string' || !text || /[\x00-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff]/.test(text)) {
    throw new TypeError('text 须为非空单行 BMP 文字');
  }
  if (typeof font !== 'string' || !font || /[^!-~]|[()<>\[\]{}/%]/.test(font)) {
    throw new TypeError('font 须为 PostScript 字体名');
  }
  if (!Number.isFinite(size) || size <= 0) throw new RangeError('size 须为正数');
  if (!Number.isInteger(tracking) || tracking < -1000 || tracking > 10000) {
    throw new RangeError(`${id}.tracking 须为 -1000 到 10000 之间的整数`);
  }
  if (!Number.isFinite(x) || !Number.isFinite(y)) throw new RangeError('x、y 须为有限数值');
  // readTextDocument 按 UTF-16 码元检查字形数。暂不支持合字、拆字和代理对。
  if (!Array.isArray(glyphs) || glyphs.length !== text.length) {
    throw new RangeError('glyphs 须与 text 逐字对应，不含段尾回车');
  }
  for (const [i, g] of glyphs.entries()) {
    if (!Number.isInteger(g?.id) || g.id <= 0 || g.id > 65535) {
      throw new RangeError(`glyphs[${i}].id 缺字或字形编号无效`);
    }
    if (!Number.isFinite(g.x) || !Number.isFinite(g.advance) || g.advance < 0 || !Number.isFinite(g.x + g.advance)) {
      throw new RangeError(`glyphs[${i}].x 或 advance 无效`);
    }
  }
  if (metrics === undefined) return;
  if (metrics?.postScriptName !== undefined && metrics.postScriptName !== font) {
    throw new Error(`${id}.font 与字形度量的字体不一致`);
  }
  if (!Number.isInteger(metrics?.spaceId) || metrics.spaceId <= 0 || metrics.spaceId > 65535) {
    throw new RangeError('metrics.spaceId 须为有效空格字形编号');
  }
  for (const key of ['spaceAdvance', 'ascent', 'descent']) {
    if (!Number.isFinite(metrics[key]) || metrics[key] <= 0) {
      throw new RangeError(`metrics.${key} 须为正的 pt 数值`);
    }
  }
  if (!Number.isSafeInteger(metrics.fontType) || metrics.fontType < 0) {
    throw new RangeError('metrics.fontType 须为非负整数');
  }
  if (typeof metrics.version !== 'string' || !metrics.version.trim()) {
    throw new TypeError('metrics.version 须为非空版本字符串');
  }
}

function composeLine({ glyphs, x, y, size, metrics }, frameId) {
  const last = glyphs.at(-1);
  const width = last.x + last.advance;
  // 仅旧合成样本省略 metrics。传入时要求全套度量，避免混用估计值。
  const { spaceId, spaceAdvance, ascent, descent } = metrics ?? {
    spaceId: 0, spaceAdvance: 0, ascent: size * 0.8, descent: size * 0.2,
  };
  // Adobe 31 对照样本：段尾回车使用空格字形，推进仅计入位置表末项，/1 和 /8 止于正文末尾。
  const ids = [...glyphs.map(g => g.id), spaceId];
  const positions = [...glyphs.map(g => g.x), width, width + spaceAdvance];
  const run = tagged('G', {
    1: [0, -ascent, width, descent].map(real),
    8: [x, y - ascent, x + width, y + descent].map(real),
    21: dict({ 0: ids, 1: positions.map(real) }),
  });
  const strike = tagged('S', { 6: [run], 15: dict({ 0: ids.length }) });
  const line = tagged('L', { 6: [strike] });
  const region = tagged('R', { 6: [tagged('R', { 6: [line] })] });
  const frame = tagged('F', { 6: [region], 10: frameId });
  return tagged('PC', { 6: [frame] });
}

function pointFrame({ x, y, rotate = 0 }, index) {
  // Txt2 与场景均为 y 向下。矩阵固定基线锚点，字距及排版框保持未旋转的局部值。
  const transform = dict({});
  if (rotate !== 0) {
    const angle = (rotate % 360) * Math.PI / 180;
    // 用实际写入的系数计算平移，避免工作区大坐标放大舍入误差。
    const c = Number(Math.cos(angle).toFixed(precision)), s = Number(Math.sin(angle).toFixed(precision));
    transform.set('2', [c, s, -s, c, x - c * x + s * y, y - s * x - c * y].map(real));
  }
  return sheet(8 + index * 2, { 0: [real(x), real(y)], 2: transform });
}

const paint = rgb => tagged('SimplePaint', { 0: dict({ 0: 1, 1: [1, ...rgb].map(real) }) });

function pointStory(spec, index) {
  const { text, size, rgb, fontIndex, tracking } = spec;
  const value = text + '\r';
  const runs = data => dict({ 0: [dict({ 0: data, 1: value.length })] });
  const features = dict({ 0: fontIndex, 1: real(size), ...(tracking && { 8: tracking }),
    ...(rgb && { 53: paint(rgb) }), 89: real(size) });
  const charSheet = sheet(7 + index * 2, { 0: '', 5: 0, 6: features });
  // 单段继承默认段落，与两份 Adobe 点文字对照一致，不生成段落覆盖记录。
  const model = dict({ 0: value, 6: runs(dict({ 0: charSheet })), 10: dict({ 0: 4, 2: true }) });
  const view = dict({ 0: [dict({ 0: index })], 1: runs(dict({ 1: 0 })), 2: [composeLine(spec, index)] });
  return dict({ 0: model, 1: view, 4: dict({ 0: 7, 1: 11, 2: 0, 3: 'Illustrator' }) });
}

function textRoot(specs, fonts) {
  const { size } = specs[0];
  const character = dict({ 0: 0, 1: real(size), 4: true, 6: real(1), 7: real(1), 53: paint([0, 0, 0]), 56: true, 57: false });
  const paragraph = dict({ 0: 0, 7: 1.2 });
  // 保留 M1 字体 UUID 及已有样式和文字框编号。新增字体从最后一个框之后分配。
  const fontSheets = Array.from(fonts, ([font, { metrics, index }]) => {
    const data = metrics ? dict({ 0: font, 2: metrics.fontType, 5: metrics.version }) : dict({ 0: font });
    const uuid = index ? 6 + specs.length * 2 + index : 1;
    return new Map([['99', { name: 'CoolTypeFont' }], ...sheet(uuid, { 0: data })]);
  });
  const tables = dict({
    1: resources(fontSheets),
    5: resources([sheet(5, { 0: '[Normal Character Style]', 6: character })]),
    6: resources([sheet(6, { 0: '[Normal Paragraph Style]', 5: paragraph })]),
    8: resources(specs.map(pointFrame)),
  });
  const prefs = dict({ 1: 0, 2: 0, 3: .583, 4: .333, 5: .583, 6: .333, 7: .7,
    8: true, 11: 6, 15: dict({ 0: 'Hunspell' }), 16: true, 17: 0 });
  return new Map([['98', dict({ 0: 9 })], ['0', tables], ['1', dict({ 0: prefs, 1: specs.map(pointStory), 2: character, 3: paragraph })]]);
}

export function textSection(specs, board) {
  // Web 按 16383 pt 工作区内居中的单画板定位点文字，原生标尺仍须映射到画稿坐标。
  const left = (16383 - (board.right - board.left)) / 2;
  const top = (16383 - (board.top - board.bottom)) / 2;
  const fonts = new Map();
  const placed = specs.map(spec => {
    validate(spec);
    const { font, metrics } = spec;
    if (!fonts.has(font)) {
      if (fonts.size && (!metrics?.postScriptName || !specs[0].metrics?.postScriptName)) {
        throw new Error(`${spec.id}.font 多字体需要按字体预检的度量`);
      }
      fonts.set(font, { metrics, index: fonts.size });
    }
    const entry = fonts.get(font);
    if (entry.metrics?.version !== metrics?.version || entry.metrics?.fontType !== metrics?.fontType) {
      throw new Error(`${spec.id}.font 同名字体的版本或格式不一致`);
    }
    return { ...spec, fontIndex: entry.index, x: left + spec.x, y: top + spec.y };
  });
  const lines = writeDict({
    type: 'AI11TextDocument',
    binary: encodeText(textRoot(placed, fonts)),
    entries: [{ attr: 'RulerOrigin', values: [left - board.left, top + board.top] }],
    ops: [], close: [],
  });
  // ASCII85 续行若以 '_' 起头，会被 ai-file 的词法器当成 %_ 原生指令。
  // ai-file 按 100 字符切行，边界可能把 ASCII85 终止符拆成两行。
  const last = lines.indexOf('%>');
  if (last > 0 && lines[last - 1].endsWith('~')) {
    lines[last - 1] += '>';
    lines.splice(last, 1);
  }
  const escaped = lines.map(line => line.startsWith('%') ? '% ' + line.slice(1) : line);
  return ['%AI11_BeginTextDocument', ...escaped, '%AI11_EndTextDocument'].join('\r')
    .replace(':\r/ASCII85Decode', ': /ASCII85Decode');
}

// 每个 story 仅一个文字框，AI11Text 的 FrameIndex 是 story 内序号。
export const textArt = index => [
  '/AI11Text :',
  '0 /FreeUndo ,',
  '0 /FrameIndex ,',
  `${index} /StoryIndex ,`,
  '1 /TextAntialiasing ,',
  ';',
].join('\r');

/** 在 ai-file 的单画板空图层流中创建一个黑色点文字对象。坐标为画板左上起算的基线，单位 pt。 */
export function addPointText(stream, spec) {
  if (!(stream instanceof Uint8Array)) throw new TypeError('stream 须为 Uint8Array');
  const doc = parseAiStream(stream);
  const { statements, layers, artboards } = doc;
  if (doc.warnings.length || doc.sections.textDocument || artboards.length !== 1 ||
      layers.length !== 1 || layers[0].children.length) {
    throw new Error('需要单画板、单空图层且无文字文档的原生流');
  }
  // statement.start 包含前导换行。只在语句边界插入，保留原有中文转义、图层属性和尾部。
  const header = statements.find(s => s.op === '%' && s.text === '%EndComments');
  const setup = statements.find(s => s.op === '%' && s.text === '%EndSetup');
  const end = statements.find(s => s.op === 'LB');
  if (!header || !setup || !end || header.start >= setup.start || setup.start >= end.start) {
    throw new Error('原生流缺少有效的头、设置区或图层结束标记');
  }
  const insert = lines => Buffer.from('\r' + lines, 'latin1');
  return Buffer.concat([
    stream.subarray(0, header.start), insert(`%%DocumentFonts: ${spec.font}`),
    stream.subarray(header.start, setup.start), insert(textSection([spec], artboards[0])),
    stream.subarray(setup.start, end.start), insert('0 0 0 1 0 0 0 Xa\r' + textArt(0)), stream.subarray(end.start),
  ]);
}
