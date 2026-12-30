(() => {
  "use strict";

  // Scroll only the owning pane. scrollIntoView can move the workspace being captured.
  function reveal(pane, target, header = 0) {
    if (!target) return;
    const area = pane.getBoundingClientRect();
    const box = target.getBoundingClientRect();
    const top = area.top + pane.clientTop;
    const bottom = top + pane.clientHeight;
    const right = area.left + pane.clientLeft + pane.clientWidth;
    const step = header ? box.height : 1;
    if (box.bottom > bottom && step) pane.scrollTop += Math.ceil((box.bottom - bottom) / step) * step;
    if (box.top < top + header) pane.scrollTop -= Math.ceil(top + header - box.top);
    if (box.right > right) pane.scrollLeft += Math.ceil(box.right - right);
  }

  // Chromium's headless mode hides the native scroll bars. Reuse the same
  // static Windows tracks as Object Explorer, with independent grid offsets.
  function positionGrid(pane) {
    const port = pane.querySelector(".grid-viewport");
    const table = port.firstElementChild;
    const width = table.offsetWidth, height = table.offsetHeight;
    const y = height > pane.clientHeight - (width > pane.clientWidth ? 16 : 0);
    const x = width > pane.clientWidth - (y ? 16 : 0);
    pane.classList.toggle("scroll-y", y);
    pane.classList.toggle("scroll-x", x);
    const cell = port.querySelector(".result-cell.selected, .design-row.selected .design-name");
    reveal(port, cell, table.tHead.offsetHeight);
    function thumb(direction, size, total, offset, length, start) {
      const node = se(se(pane, `ssms-scroll ${direction}`), "ssms-thumb");
      const track = Math.max(0, size - 32);
      const extent = Math.min(track, Math.max(12, Math.floor(track * size / total)));
      node.style[length] = `${extent}px`;
      node.style[start] = `${16 + Math.round((track - extent) * offset / (total - size))}px`;
    }
    if (y) thumb("vertical", port.clientHeight, height, port.scrollTop, "height", "top");
    if (x) thumb("horizontal", port.clientWidth, width, port.scrollLeft, "width", "left");
  }

  function editor(root, c) {
    const pane = se(root, "sql-editor");
    const scroll = se(pane, "sql-scroll");
    if (c.font) scroll.style.fontFamily = c.font;
    const lines = c.code.length ? c.code : [[]];
    const [first, last] = c.selection || [];
    scroll.style.setProperty("--number-width", c.lineNumbers ? `${Math.max(3, String(lines.length).length + 1)}ch` : "0px");
    let statement = false;
    lines.forEach((spans, index) => {
      const n = index + 1;
      const row = se(scroll, "sql-line");
      row.classList.toggle("selected", n >= first && n <= last);
      row.classList.toggle("current", n === c.currentLine);
      const gutter = se(row, "sql-gutter");
      if (c.lineNumbers) se(gutter, "line-number", n);
      const code = window.editorLine(spans, "sql-code");
      row.append(code);
      // Outline the visible statement blocks without parsing or executing SQL.
      const text = code.textContent.trim();
      if (/^GO(?:\s+\d+)?(?:\s*--.*)?$/i.test(text)) statement = false;
      else if (text && !text.startsWith("--")) {
        gutter.classList.add(statement ? "sql-guide" : "sql-fold");
        statement = !/;\s*(?:--.*)?$/.test(text);
        if (!statement) gutter.classList.add("sql-end");
      } else if (statement) gutter.classList.add("sql-guide");
    });
    if (c.frame !== "none") {
      const side = se(pane, "sql-vertical");
      se(side, "sql-split");
      const track = se(side, "sql-track");
      se(track, "sql-thumb");
      se(track, "sql-position");
      const bottom = se(pane, "sql-bottom");
      se(bottom, "sql-zoom", "100 %");
      se(bottom, "sql-track");
    }
  }

  function positionEditor(pane) {
    const scroll = pane.querySelector(".sql-scroll");
    const selected = scroll.querySelectorAll(".sql-line.selected");
    const focus = selected[0] || scroll.querySelector(".sql-line.current");
    if (focus) {
      const last = selected[selected.length - 1] || focus;
      const end = last.offsetTop + last.offsetHeight;
      scroll.scrollTop = Math.min(focus.offsetTop, Math.max(0, end - scroll.clientHeight));
      if (selected.length) {
        // One transparent capture target covers all visible selected rows.
        const region = se(scroll, "sql-selection");
        const top = Math.max(scroll.scrollTop, focus.offsetTop);
        region.style.top = `${top}px`;
        region.style.height = `${Math.min(end, scroll.scrollTop + scroll.clientHeight) - top}px`;
      }
    }
    const track = pane.querySelector(".sql-vertical .sql-track");
    if (!track) return;
    const total = Math.max(scroll.scrollHeight, 1);
    const thumb = track.querySelector(".sql-thumb");
    thumb.style.height = `${scroll.clientHeight / total * 100}%`;
    thumb.style.top = `${scroll.scrollTop / total * 100}%`;
    const mark = track.querySelector(".sql-position");
    if (focus) mark.style.top = `${(focus.offsetTop + focus.offsetHeight / 2) / total * 100}%`;
    else mark.hidden = true;
  }

  // Only the diagnostic and its accompanying detail are red. SSMS emits the
  // completion timestamp, PRINT output and affected-row counts as normal text.
  function diagnosticLines(text) {
    let detail = false;
    return text.split(/\r\n?|\n/).map(line => {
      const value = line.trimStart();
      const heading = /^(?:Msg|消息)\s*\d+\s*[,，]\s*(?:Level|级别)\s*(\d+)/i.exec(value);
      const normal = /^(?:$|(?:Completion time|完成时间)\s*[:：]|[（(].*(?:rows? affected|受影响|影响了)|Commands completed successfully|命令已成功完成)/i;
      const error = /^(?:(?:错误|Error)\s*[:：\d]|SQL Server (?:Error|blocked access)|Microsoft SQL Server, Error:|Sqlcmd:\s*Error|\[Microsoft\].*\[SQL Server\])/i;
      const sql = /^(?:The statement has been terminated\.|语句已终止|Incorrect syntax near |Invalid (?:column|object) name |违反了.*约束|(?:对象名|列名)\s*.*无效)/i;
      const failed = heading ? Number(heading[1]) >= 11 : error.test(value) || sql.test(value) || (detail && !normal.test(value));
      detail = Boolean(heading && failed);
      return {line, failed};
    });
  }

  function tabs(output, c, messages) {
    const strip = se(output, "result-tabs");
    function tab(label, icon, active) {
      const item = se(strip, active ? "result-tab active" : "result-tab");
      si(item, icon, 14);
      se(item, "", label, "span");
    }
    if (!messages || c.results.length) tab(tr(c, "结果", "Results"), "table", !messages);
    tab(tr(c, "消息", "Messages"), "script", messages);
  }

  function grid(parent, result, active, edit, columns) {
    const pane = se(parent, "result-grid");
    pane.classList.toggle("active", active);
    pane.classList.toggle("edit-grid", edit);
    const table = se(se(pane, "grid-viewport"), "ssms-grid", null, "table");
    const head = se(se(table, "", null, "thead"), "", null, "tr");
    se(head, "row-marker", null, "th");
    for (const name of result.headers) se(head, "", name, "th");
    const body = se(table, "", null, "tbody");
    const [row, col] = result.selected || [0, 0];
    const identity = edit && new Set(columns.filter(column => column.identity).map(column => column.name));
    function record(values, index, insert) {
      const line = se(body, insert ? "insert-row" : "", null, "tr");
      const marker = se(line, "row-marker", edit ? null : index + 1, "th");
      if (insert) marker.textContent = "*";
      else if (edit && index === row) se(marker, "row-pointer");
      values.forEach((value, i) => {
        const cell = se(line, "result-cell", null, "td");
        cell.classList.toggle("null", value === null);
        if (result.numeric?.[i]) cell.classList.add("numeric");
        if (edit && identity.has(result.headers[i])) cell.classList.add("identity");
        if (!insert && index === row && i === col) {
          if (result.selected) cell.classList.add("selected");
          else if (active) cell.classList.add("focused");
        }
        if (edit && cell.matches(".selected, .focused")) se(cell, "edit-value", value ?? "NULL", "span");
        else cell.textContent = value ?? "NULL";
      });
    }
    result.rows.forEach((values, index) => record(values, index, false));
    if (edit) record(result.headers.map(() => null), -1, true);
  }

  function records(output, c, result) {
    const nav = se(output, "edit-records");
    const count = result.rows.length;
    const current = count ? (result.selected?.[0] ?? 0) + 1 : 0;
    function arrow(direction, disabled) {
      se(nav, `record-arrow ${direction}${disabled ? " disabled" : ""}`);
    }
    arrow("back end", current <= 1);
    arrow("back", current <= 1);
    se(nav, "record-number", current);
    se(nav, "record-count", tr(c, `共 ${count} 条`, `of ${count}`));
    arrow("next", current >= count);
    arrow("next end", current >= count);
    arrow("next new", false);
    se(nav, "record-stop");
  }

  function results(root, c, messages, lines) {
    const output = se(root, "ssms-output");
    const edit = c.view === "data" && c.panel === "edit";
    if (!edit && c.frame !== "none") tabs(output, c, messages);
    if (messages) {
      const pane = se(output, "messages");
      if (c.font) pane.style.fontFamily = c.font;
      lines.forEach(({line, failed}, i) => {
        if (i) pane.append("\n");
        se(pane, failed ? "message-error" : "", line, "span");
      });
    } else if (edit) {
      const columns = c.table?.columns || [];
      const result = c.results[c.activeResult - 1] || {headers: columns.map(col => col.name), rows: []};
      grid(output, result, true, true, columns);
      if (c.frame !== "none") records(output, c, result);
    } else {
      const list = se(output, "result-list");
      c.results.forEach((result, i) => grid(list, result, i + 1 === c.activeResult, false));
    }
  }

  function status(root, c, failed) {
    const bar = se(root, "query-status");
    const state = se(bar, "query-state");
    if (!c.connected) {
      bar.classList.add("disconnected");
      si(state, "error");
      se(state, "", tr(c, "未连接。", "Not connected."));
      return;
    }
    const ran = c.results.length || c.messages || c.rowCount != null;
    si(state, failed ? "warning" : "check");
    const label = failed ? tr(c, "查询已完成，但有错误。", "Query completed with errors.") :
      ran ? tr(c, "查询已成功执行。", "Query executed successfully.") : tr(c, "已连接。", "Connected.");
    se(state, "", label);
    for (const value of [c.connection, c.login, c.database]) {
      if (value) se(bar, "query-field", value);
    }
    if (c.elapsed) se(bar, "query-time", c.elapsed);
    if (c.rowCount != null) se(bar, "query-count", tr(c, `${c.rowCount} 行`, `${c.rowCount} ${c.rowCount === 1 ? "row" : "rows"}`));
  }

  function properties(parent, c, column) {
    const pane = se(parent, "column-properties");
    if (c.frame !== "none") {
      se(pane, "properties-tab", tr(c, "列属性", "Column Properties"));
    }
    const body = se(pane, "properties-body");
    if (c.frame !== "none") {
      const tools = se(body, "properties-toolbar");
      se(tools, "properties-group");
      se(tools, "properties-sort", "A\nZ");
      si(se(tools, "properties-page"), "script");
    }
    const list = se(body, "properties-list");
    if (!column) return;
    const yes = tr(c, "是", "Yes"), no = tr(c, "否", "No");
    const general = tr(c, "(常规)", "(General)");
    function property(name, value, cls = "") {
      const item = se(list, `property-row ${cls}`);
      se(item, "property-name", name);
      se(item, "property-value", value ?? "");
    }
    se(list, "property-category", general);
    property(tr(c, "(名称)", "(Name)"), column.name);
    property(tr(c, "允许 Null 值", "Allow Nulls"), column.nullable ? yes : no, "readonly");
    property(tr(c, "数据类型", "Data Type"), column.type);
    property(tr(c, "默认值或绑定", "Default Value or Binding"), column.default);
    se(list, "property-category", tr(c, "表设计器", "Table Designer"));
    property(tr(c, "说明", "Description"), column.description);
    property(tr(c, "标识规范", "Identity Specification"), column.identity ? yes : no, column.identity ? "expanded" : "collapsed");
    if (column.identity) {
      property(tr(c, "(是标识)", "(Is Identity)"), yes, "child");
      property(tr(c, "标识增量", "Identity Increment"), column.increment, "child");
      property(tr(c, "标识种子", "Identity Seed"), column.seed, "child");
    }
    if (c.frame !== "none") se(body, "properties-help", general);
  }

  function designer(root, c) {
    const pane = se(root, "table-designer");
    const fields = se(pane, "design-fields");
    const table = se(se(fields, "grid-viewport"), "ssms-grid design-grid", null, "table");
    const head = se(se(table, "", null, "thead"), "", null, "tr");
    for (const label of ["", tr(c, "列名", "Column Name"), tr(c, "数据类型", "Data Type"), tr(c, "允许 Null 值", "Allow Nulls")]) {
      se(head, "", label, "th");
    }
    const body = se(table, "", null, "tbody");
    const columns = c.table.columns;
    [...columns, null].forEach((column, index) => {
      const active = index === c.selectedColumn;
      const row = se(body, column ? "design-row" : "design-new", null, "tr");
      row.classList.toggle("selected", active);
      const marker = se(row, "design-marker", null, "th");
      if (active) se(marker, "row-pointer");
      if (column?.primary || column?.foreign) {
        si(marker, column.primary ? "key" : "foreign", 13);
      }
      const name = se(row, "design-name", null, "td");
      se(name, "", column?.name ?? "", "span");
      se(row, "design-type", column?.type ?? "", "td");
      const cell = se(row, "design-null", null, "td");
      se(cell, column?.nullable ? "design-check checked" : "design-check");
    });
    properties(pane, c, columns[c.selectedColumn]);
  }

  // Without Object Explorer the shell has no intrinsic height. Give the flex
  // document a preferred size, still allowing a fixed-height host to resize it.
  function sizeDocument(root, c, lineHeight) {
    const editor = root.querySelector(".sql-scroll");
    const messages = root.querySelector(".messages");
    const grids = root.querySelectorAll(".result-grid");
    const framed = c.frame !== "none";
    const top = editor ? editor.childElementCount * lineHeight + (framed ? 17 : 0) : 0;
    let bottom = messages ? messages.scrollHeight : 0;
    const sizes = Array.from(grids, grid => {
      const table = grid.querySelector("table");
      return table.offsetHeight + (table.offsetWidth > grid.clientWidth ? 16 : 0);
    });
    grids.forEach((grid, i) => {
      const size = sizes[i] + (i ? 4 : 0);
      grid.style.setProperty("--grid-height", `${size}px`);
      bottom += size;
    });
    if (framed) {
      if (root.querySelector(".result-tabs")) bottom += 26;
      if (root.querySelector(".edit-records")) bottom += 24;
      if (root.querySelector(".query-status")) bottom += 23;
    } else if (top && bottom) bottom += 2;
    const minimum = c.frame === "workspace" ? 540 : framed ? 360 : 0;
    const height = Math.max(minimum, Math.min(860, top + bottom));
    root.style.height = `${height}px`;
    if (editor && root.classList.contains("split")) {
      const preferred = framed ? height * (grids.length > 1 ? .38 : .5) : top;
      const share = top + bottom <= height ? Math.min(Math.max(top, preferred), height - bottom) :
        Math.min(height * .65, Math.max(height * .32, preferred));
      root.style.setProperty("--editor-share", `${100 * share / height}%`);
    }
  }

  window.buildSsmsQuery = (host, c) => {
    const root = se(host, "ssms-query");
    root.classList.toggle("frameless", c.frame === "none");
    const lineHeight = Math.ceil(c.fontSize * 1.16) + c.lineGap;
    root.style.setProperty("--sql-size", `${c.fontSize}px`);
    root.style.setProperty("--sql-height", `${lineHeight}px`);
    root.style.tabSize = c.tabSize;
    if (c.view === "designer") {
      root.style.height = c.frame === "none" ? "460px" : "580px";
      designer(root, c);
      positionGrid(root.querySelector(".design-fields"));
      return;
    }
    const select = c.view === "data" && c.panel === "select" && c.frame !== "none" && Array.isArray(c.code);
    const showEditor = c.view === "query" || select;
    const panel = c.view === "query" ? c.panel : c.view;
    const lines = diagnosticLines(c.messages || "");
    if (showEditor) {
      editor(root, c);
      if (panel !== "editor") root.classList.add("split");
    }
    if (panel !== "editor") results(root, c, panel === "messages", lines);
    if (c.frame !== "none" && !(c.view === "data" && c.panel === "edit")) {
      status(root, c, lines.some(item => item.failed));
    }
    sizeDocument(root, c, lineHeight);
    if (showEditor) positionEditor(root);
    const list = root.querySelector(".result-list");
    if (list) reveal(list, list.querySelector(".active"));
    for (const pane of root.querySelectorAll(".result-grid")) positionGrid(pane);
  };
})();
