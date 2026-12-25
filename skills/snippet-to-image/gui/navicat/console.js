"use strict";

// Wrap on measured cells, keeping combining characters together and CJK columns aligned.
function writeLines(host, config, cell) {
  const columns = Math.floor((host.clientWidth - 23) / cell);
  if (columns < 2) throw new Error("Navicat viewport too narrow for this font");
  const rows = document.createDocumentFragment();
  for (const line of config.lines) {
    let row = document.createElement("div");
    let column = 0;
    let ascii = "";
    function flush() {
      if (ascii) row.append(ascii);
      ascii = "";
    }
    for (const glyph of line) {
      const wide = Array.isArray(glyph);
      let width = wide ? glyph[1] : 1;
      if (glyph === "\t") width = Math.min(columns - column, config.tabSize - column % config.tabSize);
      if (column && (column === columns || column + width > columns)) {
        flush();
        rows.append(row);
        row = document.createElement("div");
        column = 0;
        if (glyph === "\t") width = Math.min(columns, config.tabSize);
      }
      if (wide) {
        flush();
        const span = document.createElement("span");
        span.style.width = `${width * cell}px`;
        span.textContent = glyph[0];
        row.append(span);
      } else {
        ascii += glyph === "\t" ? " ".repeat(width) : glyph;
      }
      column += width;
    }
    flush();
    rows.append(row);
  }
  host.replaceChildren(rows);
}

window.renderNavicat = async config => {
  const root = document.getElementById("workspace");
  const toolbar = document.getElementById("toolbar");
  const host = document.getElementById("transcript");
  root.classList.toggle("dark", config.dark);
  toolbar.hidden = config.frame !== "session";
  if (!toolbar.hidden) buildToolbar(toolbar, config.dark);
  const fonts = '"Courier New", Consolas, Menlo, "Sarasa Mono SC", "NSimSun", monospace';
  host.style.fontFamily = await sessionFont(config.font, fonts, "Navicat");
  host.style.fontSize = `${config.fontSize}px`;
  const measure = document.createElement("canvas").getContext("2d");
  measure.font = `${config.fontSize}px ${host.style.fontFamily}`;
  const metrics = measure.measureText("M");
  const cell = Math.ceil(metrics.width);
  const height = Math.max(Math.round(config.fontSize * 1.23), metrics.fontBoundingBoxAscent + metrics.fontBoundingBoxDescent);
  host.style.setProperty("--row", `${height + config.lineGap}px`);
  host.style.letterSpacing = `${cell - metrics.width}px`;
  writeLines(host, config, cell);
  await document.fonts.ready;
  return [];
};
