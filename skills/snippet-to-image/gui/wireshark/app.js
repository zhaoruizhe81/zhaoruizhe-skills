"use strict";

(() => {
  const workspace = document.getElementById("workspace");
  const mono = 'Consolas, Menlo, "Sarasa Mono SC", "Courier New", monospace';

  function add(parent, className, text) {
    const node = document.createElement("div");
    node.className = className;
    if (text != null) node.textContent = text;
    parent.append(node);
    return node;
  }

  function icon(parent, name) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 16 16");
    const use = document.createElementNS(ns, "use");
    use.setAttribute("href", `#${name}`);
    svg.append(use);
    parent.append(svg);
  }

  function tools(zh) {
    const menu = add(workspace, "menubar");
    const labels = zh ? "文件(F) 编辑(E) 视图(V) 跳转(G) 捕获(C) 分析(A) 统计(S) 电话(Y) 无线(W) 工具(T) 帮助(H)"
                      : "File Edit View Go Capture Analyze Statistics Telephony Wireless Tools Help";
    for (const label of labels.split(" ")) add(menu, "menu-item", label);

    const bar = add(workspace, "toolbar");
    const buttons = "fin stop restart options | open save close reload | find back next jump first last scroll colors | zoom-in zoom-out reset resize";
    for (const name of buttons.split(" ")) {
      if (name === "|") add(bar, "divider");
      else icon(add(bar, `tool ${name}`), name);
    }
  }

  function filterBar(zh, filter) {
    const bar = add(workspace, "filter-bar");
    const box = add(bar, filter ? "filter active" : "filter");
    icon(add(box, "bookmark"), "bookmark");
    const hint = zh ? "应用显示过滤器 … <Ctrl-/>" : "Apply a display filter ... <Ctrl-/>";
    add(box, "expression", filter || hint);
    if (filter) add(box, "clear", "×");
    icon(add(box, "apply"), "apply");
    add(box, "down");
    add(bar, "picker", zh ? "表达式…" : "Expression...");
    add(bar, "divider");
    add(bar, "plus", "+");
  }

  function statusBar(zh, {status, filename, total, displayed, profile}) {
    const bar = add(workspace, "status-bar");
    add(bar, "indicator");
    icon(bar, "note");
    add(bar, "status", status || filename);
    const percent = (total ? displayed * 100 / total : 0).toFixed(1);
    const count = zh ? `分组: ${total} · 已显示: ${displayed}` : `Packets: ${total} · Displayed: ${displayed}`;
    add(bar, "counts", `${count} (${percent}%)`);
    add(bar, "profile", `${zh ? "配置" : "Profile"}: ${profile}`);
  }

  function pane(id) {
    const node = add(workspace, "pane");
    node.id = `packet-${id}`;
    return node;
  }

  function scrollBar(parent, start, limit, total) {
    if (total <= limit) return;
    parent.classList.add("clipped");
    const track = add(add(parent, "scrollbar"), "track");
    const thumb = add(track, "thumb");
    const size = Math.max(6, 100 * limit / total);
    thumb.style.height = `${size}%`;
    thumb.style.top = `${(100 - size) * start / (total - limit)}%`;
  }

  function visibleRows(parent, rows, limit) {
    const selected = rows.findIndex(row => row.selected);
    const start = Math.max(0, Math.min(rows.length - limit, selected - Math.floor(limit / 2)));
    scrollBar(parent, start, limit, rows.length);
    return rows.slice(start, start + limit);
  }

  function list({packets, view}) {
    const panel = pane("list");
    const rows = visibleRows(panel, packets, view === "list" ? 56 : 18);
    const digits = Math.max(1, ...rows.map(p => String(p.no).length));
    panel.style.setProperty("--digits", `${digits}ch`);
    const header = add(panel, "heading");
    for (const label of ["No.", "Time", "Source", "Destination", "Protocol", "Length", "Info"]) {
      add(header, "column", label);
    }
    for (const p of rows) {
      const row = add(panel, "packet-row");
      if (p.selected) row.classList.add("selected");
      row.dataset.color = p.color;
      if (p.marker) add(row, "marker").dataset.kind = p.marker;
      for (const field of ["no", "time", "source", "destination", "protocol", "length", "info"]) {
        add(row, field, p[field]);
      }
    }
  }

  function details(config) {
    const panel = pane("details");
    const rows = visibleRows(panel, config.details, config.view === "details" ? 56 : 18);
    for (const item of rows) {
      const row = add(panel, "detail-row");
      row.style.paddingLeft = `min(36%, ${item.depth * 1.45}em)`;
      if (!item.depth) row.classList.add("root");
      if (item.selected) row.classList.add("selected");
      const toggle = add(row, "toggle");
      if (item.branch) toggle.classList.add(item.expanded ? "expanded" : "collapsed");
      add(row, item.link ? "field link" : "field", item.text);
    }
  }

  function hex(value, digits) {
    return value.toString(16).padStart(digits, "0");
  }

  function bytes({bytes, highlight, view}) {
    const panel = pane("bytes");
    if (!bytes.length) return;
    const digits = Math.max(4, (bytes.length - 1).toString(16).length);
    const probe = add(panel, "measure", "0000000000");
    const unit = probe.getBoundingClientRect().width / 10;
    probe.remove();
    // Account for the offset gutter, inter-column spaces and two groups of eight.
    const room = (panel.clientWidth - 17) / unit;
    const columns = [16, 8, 4, 2, 1].find(n => digits + 5 + n * 4 + (n === 16 ? 2 : 0) <= room) || 1;
    panel.style.setProperty("--offset", `${digits + 2}ch`);
    panel.style.setProperty("--hex", `${3 * columns + (columns === 16 ? 1 : 0)}ch`);

    const [first, end] = highlight || [0, 0];
    const limit = view === "bytes" ? 64 : 12;
    const total = Math.ceil(bytes.length / columns);
    const focus = Math.floor(first / columns);
    const selectedRows = Math.ceil(end / columns) - focus;
    const context = Math.max(0, Math.floor((limit - selectedRows) / 2));
    // On narrow screens a 16-byte block may wrap onto several display rows.
    const block = 16 / columns;
    const anchor = Math.max(0, Math.min(total - limit, focus - context));
    const start = anchor - anchor % block;
    const count = limit + (anchor - start);
    scrollBar(panel, start, count, total);
    for (let i = start; i < Math.min(total, start + count); i++) {
      const offset = i * columns;
      const row = add(panel, "byte-row");
      const active = offset < end && offset + columns > first;
      add(row, active ? "offset active" : "offset", hex(offset, digits));
      const codes = add(row, "hex");
      const ascii = add(row, "ascii");
      for (let j = offset; j < Math.min(offset + columns, bytes.length); j++) {
        const value = bytes[j];
        const printable = value >= 32 && value <= 126;
        const code = add(codes, "byte", hex(value, 2));
        const char = add(ascii, printable ? "byte" : "byte dot", printable ? String.fromCharCode(value) : ".");
        for (const el of [code, char]) {
          el.dataset.offset = j;
          if (j >= first && j < end) el.classList.add("selected");
        }
      }
    }
  }

  window.renderWireshark = async config => {
    const {width, fontSize, font, lineGap, view, language} = config;
    const frame = config.frame || (view === "packets" ? "workspace" : "none");
    const zh = language !== "en";
    document.documentElement.lang = zh ? "zh-CN" : "en";
    workspace.replaceChildren();
    workspace.style.width = `${width}px`;
    workspace.style.setProperty("--mono", await window.sessionFont(font, mono, "Wireshark"));
    workspace.style.setProperty("--size", `${fontSize}px`);
    workspace.style.setProperty("--row", `${Math.ceil(fontSize * 1.4) + lineGap}px`);
    workspace.style.setProperty("--byte-row", `${Math.ceil(fontSize * 1.25) + lineGap}px`);
    if (frame === "workspace") tools(zh);
    if (frame !== "none") filterBar(zh, config.filter);
    if (view === "packets" || view === "list") list(config);
    if (view === "packets" || view === "details") details(config);
    if (view === "packets" || view === "bytes") bytes(config);
    if (frame !== "none") statusBar(zh, config);
    await document.fonts.ready;
    return [];
  };
})();
