(() => {
  "use strict";

  const byId = id => document.getElementById(id);

  function element(tag, className, ...children) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    node.append(...children);
    return node;
  }

  function icon(name, className) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    const use = document.createElementNS(ns, "use");
    use.setAttribute("href", `#${name}`);
    if (className) svg.setAttribute("class", className);
    svg.setAttribute("aria-hidden", "true");
    svg.append(use);
    return svg;
  }

  function buildTree({connection, database, tables}) {
    const tree = byId("tree");
    tree.replaceChildren();
    function item(level, type, label, open, active = false) {
      const row = element("div", active ? "tree-item active" : "tree-item");
      row.style.setProperty("--level", level);
      if (open !== undefined) row.append(icon("branch", open ? "branch open" : "branch"));
      row.append(icon(type, open === undefined ? "leaf" : ""), label);
      tree.append(row);
    }
    item(0, "mysql", connection, true);
    item(1, "db", database, true);
    item(2, "table", "表", tables.length > 0);
    for (const name of tables) item(3, "table", name);
    item(2, "view", "视图", false);
    item(2, "function", "函数", false);
    item(2, "query", "查询", undefined, true);
    item(2, "backup", "备份", false);
  }

  function buildTabs({connection, database, tabs, activeTab}) {
    byId("connection").textContent = connection;
    byId("database").textContent = database;
    byId("query-tabs").replaceChildren(...tabs.map((name, index) => {
      const tab = element("span", "query-tab", icon("query"), element("span", "tab-name", name));
      if (index + 1 === activeTab) tab.classList.add("active");
      if (!name.includes("@")) tab.append(element("span", "tab-origin", `@${database} (${connection})`));
      return tab;
    }));
  }

  async function buildEditor({code, font, fontSize, lineGap, tabSize}) {
    const editor = byId("editor");
    const fallback = 'Consolas, Menlo, "Sarasa Mono SC", "Microsoft YaHei UI", monospace';
    editor.style.fontFamily = await window.sessionFont(font, fallback, "Navicat");
    editor.style.fontSize = `${fontSize}px`;
    editor.style.lineHeight = `${Math.ceil(fontSize * 1.28) + lineGap}px`;
    editor.style.tabSize = tabSize;
    editor.style.setProperty("--gutter-width", `max(36px, ${String(code.length).length + 1}ch + 6px)`);
    const lines = document.createDocumentFragment();
    for (const [index, spans] of (code.length ? code : [[]]).entries()) {
      const number = element("span", "line-number", String(index + 1));
      const text = window.editorLine(spans, "sql-code");
      lines.append(element("div", "sql-line", number, text));
    }
    editor.replaceChildren(lines);
  }

  // Preserve compact columns; share the remaining width between longer values.
  function fitColumns(widths, available) {
    const sorted = widths.slice().sort((a, b) => a - b);
    for (const [index, width] of sorted.entries()) {
      const limit = Math.floor(available / (sorted.length - index));
      if (width > limit) return widths.map(value => Math.min(limit, value));
      available -= width;
    }
    return widths;
  }

  function resultTable({headers, rows, numeric, selected}, offset, widths) {
    const table = element("table");
    const columns = element("colgroup");
    const head = element("tr", "", element("th", "marker"));
    const body = element("tbody");
    const [rowIndex, colIndex] = selected || [];
    table.style.width = `${widths.reduce((total, width) => total + width, markerWidth)}px`;
    for (const width of [markerWidth, ...widths]) {
      const column = element("col");
      column.style.width = `${width}px`;
      columns.append(column);
    }
    for (let col = offset; col < offset + widths.length; col++) {
      head.append(element("th", col + 1 === colIndex ? "current" : "", headers[col]));
    }
    for (const [index, row] of rows.entries()) {
      const current = index + 1 === rowIndex;
      const indicator = element("th", "marker");
      if (current) {
        indicator.classList.add("current");
        indicator.append(icon("cursor"));
      }
      const tr = element("tr", "", indicator);
      for (let col = offset; col < offset + widths.length; col++) {
        const cell = element("td", numeric[col] ? "numeric" : "", row[col] ?? "(Null)");
        if (row[col] === null) cell.classList.add("null");
        if (current && col + 1 === colIndex) cell.classList.add("selected");
        tr.append(cell);
      }
      body.append(tr);
    }
    table.append(columns, element("thead", "", head), body);
    return table;
  }

  const markerWidth = 12;

  function buildResults({results, activeResult}) {
    const tabs = byId("result-tabs");
    const grid = byId("grid");
    byId("results").hidden = !results.length;
    tabs.replaceChildren();
    grid.replaceChildren();
    if (!results.length) return [];
    const labels = ["信息", "摘要", ...results.map((_, index) => `结果 ${index + 1}`), "剖析", "状态"];
    for (const [index, label] of labels.entries()) {
      const tab = element("span", "result-tab", label);
      if (index === activeResult + 1) tab.classList.add("active");
      tabs.append(tab);
    }
    const result = results[activeResult - 1];
    const ctx = document.createElement("canvas").getContext("2d");
    ctx.font = getComputedStyle(grid).font;
    const measure = text => Math.ceil(ctx.measureText(text ?? "(Null)").width) + 14;
    const widths = result.headers.map(name => Math.max(72, measure(name)));
    for (const row of result.rows) {
      row.forEach((value, col) => { widths[col] = Math.max(widths[col], measure(value)); });
    }
    const available = grid.clientWidth - markerWidth;
    // Wrap text first. For wide grids start a new group before splitting a long number.
    let start = 0;
    while (start < widths.length) {
      let end = start;
      let remaining = available;
      while (end < widths.length) {
        const minimum = result.numeric[end] ? widths[end] : 64;
        if (end > start && minimum > remaining) break;
        remaining -= minimum;
        end++;
      }
      grid.append(resultTable(result, start, fitColumns(widths.slice(start, end), available)));
      start = end;
    }
    const groups = grid.childElementCount;
    return groups > 1 ? [`结果 ${activeResult} 共 ${widths.length} 列，已分为 ${groups} 组显示。`] : [];
  }

  window.renderNavicatQuery = async config => {
    const root = byId("workspace");
    root.classList.toggle("dark", config.dark);
    root.dataset.frame = config.frame;
    root.style.width = `${config.width}px`;
    if (config.frame === "workspace") buildTree(config);
    if (config.frame !== "none") buildTabs(config);
    await buildEditor(config);
    await document.fonts.ready;
    return buildResults(config);
  };
})();
