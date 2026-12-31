(() => {
  "use strict";

  const nullLines = ["(NULL)"];
  const fallback = '"Sarasa Mono SC", "Noto Sans Mono CJK SC", "Microsoft YaHei", sans-serif';
  const font = block => `${block.size}px ${JSON.stringify(block.font)}, ${fallback}`;
  // The shared canvas only measures text. All grid lines and cells are DOM content.
  const ctx = document.createElement("canvas").getContext("2d");

  window.measureDataGrid = async block => {
    await document.fonts.ready;
    ctx.font = font(block);
    const measure = text => Math.ceil(ctx.measureText(text).width);
    const digit = Math.max(...Array.from("0123456789", measure));
    const gutter = Math.max(2 * block.size, digit * String(block.total).length + 2 * block.pad);
    const widths = (block.samples || block.header).map(() => 3 * block.size);
    function include(row) {
      row.forEach((cell, index) => {
        for (const line of cell ?? nullLines) {
          widths[index] = Math.max(widths[index], measure(line));
        }
      });
    }
    if (block.samples) {
      include(block.samples);
    } else {
      include(block.header);
      block.rows.forEach(include);
    }
    return [gutter, ...widths.map(width => width + 2 * block.pad)];
  };

  window.buildDataGrid = async (host, block) => {
    const {header, rows, start, colors, numeric, rule, pad, vpad, lineHeight} = block;
    const widths = block.widths ? block.widths.slice() : await window.measureDataGrid(block);
    const natural = widths.reduce((sum, width) => sum + width + rule, rule);
    const width = Math.max(natural, Math.ceil(block.minWidth));
    if (![width, block.height].every(n => Number.isSafeInteger(n) && n > 0) ||
        !(width * block.height <= block.maxPixels)) {
      throw new Error(`image too large (max ${block.maxPixels} pixels). Reduce --scale or paginate`);
    }
    // Keep preceding column boundaries fixed when the cropped SQL is wider.
    widths[widths.length - 1] += width - natural;
    const grid = document.createElement("div");
    grid.className = "datagrid";
    grid.style.font = ctx.font = font(block);
    grid.style.lineHeight = `${lineHeight}px`;
    grid.style.gridTemplateColumns = widths.map(value => `${value}px`).join(" ");
    grid.style.gap = grid.style.padding = `${rule}px`;
    // Chromium rounds font ascenders and descenders independently of the OpenType box.
    const {fontBoundingBoxAscent: up, fontBoundingBoxDescent: down} = ctx.measureText("0");
    const baseline = up + Math.floor((lineHeight - up - down) / 2);
    const shift = Math.max(-vpad, Math.min(vpad, block.ascent + Math.floor(block.gap / 2) - baseline));
    grid.style.setProperty("--grid-padding", `${vpad + shift}px ${pad}px ${vpad - shift}px`);
    for (const [key, color] of Object.entries(colors)) grid.style.setProperty(`--grid-${key}`, color);

    const [selectedRow, selectedColumn] = block.selected || [];
    function appendRow(row, number) {
      for (let column = 0; column <= row.length; column++) {
        const value = column ? row[column - 1] : [number ? String(number) : ""];
        const cell = document.createElement("div");
        if (!number) cell.classList.add("header");
        else if (!column) cell.classList.add("gutter");
        else if (numeric[column - 1]) cell.classList.add("numeric");
        if (value === null) cell.classList.add("null");
        if (number === selectedRow && column === selectedColumn) cell.classList.add("selected");
        const lines = value ?? nullLines;
        if (lines.length === 1) {
          cell.textContent = lines[0];
        } else {
          // Explicit line boxes preserve empty leading and trailing lines.
          for (const text of lines) {
            const line = document.createElement("span");
            line.textContent = text;
            cell.append(line);
          }
        }
        grid.append(cell);
      }
    }
    appendRow(header, 0);
    rows.forEach((row, index) => appendRow(row, start + index));
    host.replaceChildren(grid);
  };
})();
