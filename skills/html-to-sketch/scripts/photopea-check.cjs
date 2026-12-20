const { verify } = require('./archive.cjs');

const HAN = /\p{Script=Han}/u;
const TITLE_MAX = 16;
const LINE_MAX = 32;

function normalizeText(value) {
  return typeof value === 'string' ? value.replace(/\r\n?/g, '\n') : value;
}

// Archives follow the repository output format: a single page whose artboards
// hold only direct bitmap and text layers.
async function expectedBoards(bytes) {
  const page = await verify(bytes);
  return page.layers.map((board, boardIndex) => {
    if (typeof board.name !== 'string' || !Array.isArray(board.layers)) {
      throw new Error(`Invalid artboard at boards[${boardIndex}]`);
    }
    return {
      name: board.name,
      layers: board.layers.map((layer, layerIndex) => {
        const position = `boards[${boardIndex}] layers[${layerIndex}]`;
        if (typeof layer.name !== 'string') throw new Error(`Invalid layer name at ${position}`);
        if (layer._class === 'bitmap') return { name: layer.name, text: null };
        if (layer._class !== 'text') {
          throw new Error(`Unsupported layer class at ${position}: ${layer._class}`);
        }
        const text = layer.attributedString?.string;
        if (typeof text !== 'string') throw new Error(`Invalid text layer at ${position}`);
        return { name: layer.name, text };
      }),
    };
  });
}

// Both sides use [{ name, layers: [{ name, text }] }]; callers restore the
// original board order before comparing.
function compareBoards(expected, actual) {
  if (!Array.isArray(expected) || !Array.isArray(actual)) {
    throw new Error('compareBoards requires two board arrays');
  }
  if (expected.length !== actual.length) {
    throw new Error(`Board count mismatch: expected ${expected.length}, got ${actual.length}`);
  }
  let layerCount = 0;
  for (let b = 0; b < expected.length; b++) {
    const want = expected[b];
    const got = actual[b];
    if (!want || typeof want !== 'object' || !got || typeof got !== 'object' ||
        typeof want.name !== 'string' || typeof got.name !== 'string') {
      throw new Error(`Invalid board at boards[${b}]`);
    }
    if (want.name !== got.name) {
      throw new Error(`Board name mismatch at boards[${b}]: expected ${JSON.stringify(want.name)}, got ${JSON.stringify(got.name)}`);
    }
    const boardPos = `boards[${b}] (${JSON.stringify(want.name)})`;
    if (!Array.isArray(want.layers) || !Array.isArray(got.layers)) {
      throw new Error(`Invalid layers at ${boardPos}`);
    }
    if (want.layers.length !== got.layers.length) {
      throw new Error(`Layer count mismatch at ${boardPos}: expected ${want.layers.length}, got ${got.layers.length}`);
    }
    for (let l = 0; l < want.layers.length; l++) {
      const wantLayer = want.layers[l];
      const gotLayer = got.layers[l];
      const layerPos = `${boardPos} layers[${l}]`;
      if (!wantLayer || typeof wantLayer !== 'object' || !gotLayer || typeof gotLayer !== 'object' ||
          typeof wantLayer.name !== 'string' || typeof gotLayer.name !== 'string') {
        throw new Error(`Invalid layer at ${layerPos}`);
      }
      if (wantLayer.name !== gotLayer.name) {
        throw new Error(`Layer name mismatch at ${layerPos}: expected ${JSON.stringify(wantLayer.name)}, got ${JSON.stringify(gotLayer.name)}`);
      }
      const label = `${layerPos} ${JSON.stringify(wantLayer.name)}`;
      for (const [side, value] of [['expected', wantLayer.text], ['actual', gotLayer.text]]) {
        if (value !== null && typeof value !== 'string') {
          throw new Error(`Invalid layer text at ${label} (${side}): ${JSON.stringify(value)}`);
        }
      }
      const wantText = normalizeText(wantLayer.text);
      const gotText = normalizeText(gotLayer.text);
      if (wantText !== gotText) {
        throw new Error(`Layer text mismatch at ${label}: expected ${JSON.stringify(wantText)}, got ${JSON.stringify(gotText)}`);
      }
      layerCount++;
    }
  }
  return { boards: expected.length, layers: layerCount };
}

// Lower tiers win: short multi-character Chinese single-line titles first,
// multiline or long paragraphs last.
function rankText(value) {
  if (typeof value !== 'string') return null;
  const text = normalizeText(value).trim();
  if (!text) return null;
  const chars = [...text];
  const length = chars.length;
  const singleLine = !text.includes('\n');
  const han = chars.filter(ch => HAN.test(ch)).length;
  let tier;
  if (singleLine && han >= 2 && length <= TITLE_MAX && han / length >= 0.5) tier = 0;
  else if (singleLine && han >= 2 && length <= LINE_MAX) tier = 1;
  else if (singleLine && length <= TITLE_MAX) tier = 2;
  else if (singleLine && length <= LINE_MAX) tier = 3;
  else tier = 4;
  return { tier, length };
}

function chooseText(boards) {
  if (!Array.isArray(boards)) return null;
  let best = null;
  for (let b = 0; b < boards.length; b++) {
    const layers = boards[b]?.layers;
    if (!Array.isArray(layers)) continue;
    for (let l = 0; l < layers.length; l++) {
      const rank = rankText(layers[l]?.text);
      if (!rank) continue;
      if (!best || rank.tier < best.tier || (rank.tier === best.tier && rank.length < best.length)) {
        best = { ...rank, board: b, layer: l };
      }
    }
  }
  return best ? { board: best.board, layer: best.layer } : null;
}

module.exports = { expectedBoards, compareBoards, chooseText };
