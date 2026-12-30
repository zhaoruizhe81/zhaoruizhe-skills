"use strict";

const terminalPalette = {
  background: "#000000", foreground: "#e8e8e8", cursor: "#00ff00", cursorAccent: "#000000",
  black: "#000000", red: "#cd0000", green: "#00cd00", yellow: "#cdcd00",
  blue: "#0000ee", magenta: "#cd00cd", cyan: "#00cdcd", white: "#e5e5e5",
  brightBlack: "#7f7f7f", brightRed: "#ff0000", brightGreen: "#00ff00", brightYellow: "#ffff00",
  brightBlue: "#5c5cff", brightMagenta: "#ff00ff", brightCyan: "#00ffff", brightWhite: "#ffffff"
};

// Use xterm's actual cell measurements. CJK fallback and DPI can affect the grid.
function openPane(host, config, fontFamily, options) {
  const term = new Terminal({
    cols: 100, rows: config.rows || 24, scrollback: config.rows ? 1 : 512,
    fontFamily, fontSize: config.fontSize, theme: {...terminalPalette, ...options.colors},
    cursorStyle: options.cursor || 'block', tabStopWidth: config.tabSize,
    cursorBlink: false, cursorInactiveStyle: "none", disableStdin: true, convertEol: true,
    drawBoldTextInBrightColors: false, allowTransparency: false
  });
  term.open(host);
  const screen = host.querySelector(".xterm-screen");
  const width = screen.clientWidth / term.cols;
  const height = screen.clientHeight / term.rows;
  const cols = Math.floor(term.element.clientWidth / width);
  if (!Number.isFinite(cols) || cols < 2 || !height) throw new Error(`${options.app} pane too narrow for this font`);
  if (config.lineGap) term.options.lineHeight = 1 + config.lineGap / height;
  term.resize(cols, term.rows);
  return {host, term, screen};
}

function occupiedRows({term}) {
  const buffer = term.buffer.active;
  let end = buffer.length;
  const cursor = buffer.baseY + buffer.cursorY;
  while (end > cursor + 1 && !buffer.getLine(end - 1).translateToString(true)) end--;
  return end;
}

// Group soft-wrapped rows after ANSI replay so highlights follow visible output.
function visibleLines(term) {
  const lines = [];
  const buffer = term.buffer.active;
  for (let row = 0; row < term.rows; row++) {
    const line = buffer.getLine(buffer.viewportY + row);
    if (!line.isWrapped || !lines.length) lines.push({start: row, text: ""});
    const last = lines.at(-1);
    const next = row + 1 < term.rows && buffer.getLine(buffer.viewportY + row + 1);
    let end = term.cols;
    // A double-width glyph may leave an unused cell before a wrap. Keep typed spaces.
    if (next?.isWrapped && next.getCell(0).getWidth() === 2) {
      const cell = line.getCell(end - 1);
      if (cell.getWidth() === 1 && !cell.getChars()) end--;
    }
    last.text += line.translateToString(!next?.isWrapped, 0, end);
    last.end = row + 1;
  }
  return lines;
}

function highlight(pane, lines, spec, side) {
  const range = /^(\d+)(?:-(\d+))?$/.exec(spec);
  let first, last;
  if (range) {
    first = Number(range[1]) - 1;
    last = Number(range[2] || range[1]) - 1;
  } else {
    const join = spec.indexOf("..");
    const start = join < 0 ? spec : spec.slice(0, join);
    const end = join < 0 ? spec : spec.slice(join + 2);
    first = start ? lines.findIndex(line => line.text.includes(start)) : -1;
    last = end ? lines.findIndex((line, i) => i >= first && line.text.includes(end)) : -1;
  }
  if (first < 0 || last < first || last >= lines.length) {
    throw new Error(`${side} box does not match the visible terminal: ${spec}`);
  }
  const lineHeight = pane.screen.clientHeight / pane.term.rows;
  const mark = document.createElement("div");
  mark.className = "mark";
  mark.style.top = `${Math.round(lines[first].start * lineHeight)}px`;
  mark.style.bottom = `${Math.round((pane.term.rows - lines[last].end) * lineHeight)}px`;
  pane.host.append(mark);
}

window.renderTerminalPanes = async (hosts, config, options) => {
  const fonts = options.fonts || 'Consolas, Menlo, "DejaVu Sans Mono", "Sarasa Mono SC", "NSimSun", monospace';
  const family = await sessionFont(config.font, fonts, options.app);
  const panes = hosts.map(host => openPane(host, config, family, options));
  await Promise.all(panes.map(({term}, i) => new Promise(resolve => {
    term.write(config.panes[i].text, resolve);
  })));
  const rows = config.rows || Math.max(options.minRows || 1, ...panes.map(occupiedRows));
  if (rows > 512) throw new Error(`${options.app} log exceeds 512 rows; select the visible tail with --rows`);
  for (const {term, host, screen} of panes) {
    term.resize(term.cols, rows);
    host.style.height = `${screen.clientHeight}px`;
  }
  panes[config.focus].term.focus();
  // write() completes before the DOM renderer has presented its final frame.
  for (const {term} of panes) term.refresh(0, rows - 1);
  await new Promise(requestAnimationFrame);
  await new Promise(requestAnimationFrame);
  const tails = panes.map((pane, i) => {
    const boxes = config.panes[i].boxes;
    if (boxes.length) {
      const lines = visibleLines(pane.term);
      for (const spec of boxes) highlight(pane, lines, spec, i ? "right" : "left");
    }
    return pane.term.buffer.active.baseY > 0;
  });
  return tails.some(Boolean) ? ["--rows shows the last screen of the log"] : [];
};
