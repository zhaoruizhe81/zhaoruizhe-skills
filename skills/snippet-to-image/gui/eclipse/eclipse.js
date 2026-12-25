"use strict";

function box(className, ...children) {
  const node = document.createElement("div");
  node.className = className;
  node.append(...children);
  return node;
}

function label(value, className = "label") {
  const node = document.createElement("span");
  node.className = className;
  node.textContent = value;
  return node;
}

function tab(name, icon, active, hint) {
  const item = box("view-tab", eclipseIcon(icon), label(name));
  if (hint) item.append(label(hint, "tab-hint"));
  if (active) {
    item.classList.add("active");
    item.append(eclipseIcon("close"));
  }
  return item;
}

function header(tabs, tools) {
  const bar = box("view-header", box("tab-list", ...tabs));
  if (tools) bar.append(box(`${tools}-actions view-actions`, eclipseToolbar(tools)));
  bar.append(box("view-controls", eclipseIcon("minimize"), eclipseIcon("maximize")));
  return bar;
}

// Only whole neighbouring tabs fit beside the selected one. The active title can ellipsize.
function fitTabs(list) {
  if (list.scrollWidth <= list.clientWidth) return;
  const tabs = Array.from(list.children);
  const current = tabs.findIndex(item => item.classList.contains("active"));
  const widths = tabs.map(item => item.getBoundingClientRect().width);
  let remaining = list.getBoundingClientRect().width - widths[current];
  for (const step of [-1, 1]) {
    for (let i = current + step; tabs[i]; i += step) {
      if (widths[i] <= remaining) remaining -= widths[i];
      else tabs[i].hidden = true;
    }
  }
}

function treeRow(item, icon, title) {
  const arrow = box("tree-arrow");
  const row = box("tree-row", arrow, box("tree-item", icon, title));
  row.style.setProperty("--depth", item.depth);
  row.dataset.depth = item.depth;
  row.dataset.kind = item.kind;
  if (item.path != null) row.dataset.path = item.path;
  if (item.status) row.dataset.status = item.status;
  if (item.hasChildren) row.dataset.expanded = !!item.expanded;
  if (item.selected) row.classList.add("selected");
  return row;
}

function packageExplorer(config) {
  const pane = box("package-explorer");
  if (config.frame !== "none") {
    pane.append(header([tab("Package Explorer", "packageExplorer", true)], "explorer"));
  }
  const items = config.projectTree || [];
  const root = treeRow({depth: 0, path: config.project, kind: "project", selected: config.rootSelected,
    expanded: config.rootExpanded ?? true, hasChildren: !!items.length || config.rootExpanded === false},
    eclipseIcon("project"), label(config.project));
  root.classList.add("project-root");
  const tree = box("tree", root);
  let levels = 1;
  items.forEach((item, index) => {
    levels = Math.max(levels, item.depth);
    const title = label(item.name);
    const suffix = item.kind === "library" && item.name.match(/\[[^\]]+\]$/);
    if (suffix) {
      title.textContent = item.name.slice(0, suffix.index);
      title.append(label(suffix[0], "detail"));
    }
    const java = item.kind === "file" && /\.java$/i.test(item.name);
    const hasChildren = java || item.hasChildren || item.kind === "library" || items[index + 1]?.depth > item.depth;
    tree.append(treeRow({...item, hasChildren}, eclipseIcon(java ? "java" : item.kind), title));
  });
  tree.style.setProperty("--levels", levels);
  tree.style.setProperty("--rows", Math.min(8, tree.childElementCount));
  pane.append(tree);
  return pane;
}

function outlinePane(config) {
  const items = config.outline || [];
  const tree = box("tree outline-tree");
  items.forEach((item, index) => {
    let kind = item.kind === "package" ? "outlinePackage" : item.kind;
    if (kind === "class" && item.main) kind = "mainClass";
    if (item.private && ["method", "field"].includes(kind)) kind = "private";
    const icon = box("outline-icon", eclipseIcon(kind));
    if (item.static || item.final) {
      icon.append(eclipseIcon(item.static && item.final ? "staticFinal" : item.final ? "final" : "static"));
    }
    const title = label(item.name);
    const split = item.name.lastIndexOf(" : ");
    if (split >= 0) {
      title.textContent = item.name.slice(0, split);
      title.append(label(item.name.slice(split), "detail"));
    }
    const row = treeRow({...item, expanded: true,
      hasChildren: items[index + 1]?.depth > item.depth}, icon, title);
    row.dataset.line = item.line;
    tree.append(row);
  });
  return box("outline", header([tab("Outline", "outline", true), tab("Task List", "tasks")]),
    box("secondary-toolbar", eclipseToolbar("outline")), tree);
}

// Side views are sized by the editor. Scroll within each tree without moving the screenshot.
function revealSelection(tree) {
  if (!tree.clientHeight || tree.scrollHeight <= tree.clientHeight) return;
  const selected = tree.querySelector(".selected");
  if (!selected) return;
  const height = selected.offsetHeight;
  const visible = Math.floor(tree.clientHeight / height) * height;
  tree.style.maxHeight = `${visible}px`;
  tree.scrollTop = Math.max(0, selected.offsetTop + height - visible);
}

function debugPane(config) {
  const tree = box("tree debug-stack");
  const stack = config.debugStack || [];
  const icons = ["console", "process", "thread", "stack"];
  stack.forEach((name, depth) => {
    const kind = icons[depth] || "stack";
    tree.append(treeRow({depth, kind, expanded: true, hasChildren: depth < stack.length - 1,
      selected: kind === "stack"}, eclipseIcon(kind), label(name)));
  });
  return box("debug-view", header([tab("Debug", "debug", true), tab("Project Explorer", "projectExplorer")],
    "explorerDebug"), tree, box("horizontal-scroll"));
}

function variablesPane(config) {
  const grid = box("variable-grid", box("variable-header", label("Name"), label("Value")));
  for (const variable of config.variables || []) {
    const name = box("variable-name", eclipseIcon("localVariable"), label(variable.name));
    grid.append(box("variable-row", name, label(variable.value, "variable-value")));
  }
  grid.append(box("empty-rows"));
  const tabs = [tab("Variables", "variables", true), tab("Breakpoints", "breakpoints"),
    tab("Expressions", "expressions")];
  return box("variables", header(tabs), box("secondary-toolbar", eclipseToolbar("variables")), grid,
    box("variable-detail", box("vertical-scroll"), box("horizontal-scroll")));
}

function editorPane(config) {
  const pane = box("editor");
  if (config.frame !== "none") {
    const tabs = config.tabs.map((name, i) => {
      const image = /\.java$/i.test(name) ? "java" : "file";
      const item = tab(name, image, i + 1 === config.activeTab, config.tabHints?.[i]);
      item.classList.add("editor-tab");
      return item;
    });
    pane.append(header(tabs));
  }
  const source = box("source");
  source.style.setProperty("--digits", Math.max(2, String(config.code.length).length));
  const breakpoints = new Set(config.breakpoints);
  const folds = new Set(config.folds);
  const method = config.methodRange;
  config.code.forEach((spans, index) => {
    const number = index + 1;
    const marker = box("marker");
    const fold = box("fold");
    const gutter = box("gutter", marker, label(number, "line-number"), fold);
    const text = editorLine(spans, "line-text");
    // Allow a chained call to wrap at a member access without changing its text.
    for (let i = spans.length - 1; i > 0; i--) {
      if (spans[i].text === ".") text.children[i].before(document.createElement("wbr"));
    }
    const row = box("source-line", gutter, text);
    row.dataset.line = number;
    if (number === config.currentLine) row.classList.add("current");
    if (method && number >= method[0] && number <= method[1]) row.classList.add("in-method");
    if (breakpoints.has(number)) {
      row.classList.add("breakpoint");
      marker.append(eclipseIcon("breakpoint", 15));
    }
    if (folds.has(number)) fold.append(box("fold-mark"));
    source.append(row);
  });
  if (config.frame !== "none") source.append(box("vertical-scroll"), box("horizontal-scroll"));
  pane.append(source);
  return pane;
}

function outputPane(config) {
  const full = config.frame === "workspace";
  const debug = config.view === "debug";
  const pane = box("tool-window");
  if (config.frame !== "none") {
    const tabs = [];
    if (full) {
      tabs.push(tab("Problems", "problems", !config.console));
      if (debug) tabs.push(tab("Debug Shell", "debugShell"));
      else tabs.push(tab("Javadoc", "javadoc"), tab("Declaration", "declaration"));
    }
    if (config.console) {
      const consoleTab = tab("Console", "console", true);
      if (debug) tabs.unshift(consoleTab);
      else tabs.push(consoleTab);
    }
    const tools = debug ? "consoleDebug" : "console";
    pane.append(header(tabs, config.console ? tools : "problems"));
    if (debug && !full) pane.append(box("secondary-toolbar debug-actions", eclipseToolbar("debug")));
  }
  if (!config.console) {
    pane.classList.add("problems");
    pane.append(box("problem-header", ...["Description", "Resource", "Path", "Location", "Type"]
      .map(name => label(name))));
    return pane;
  }
  if (config.consoleTitle && config.frame !== "none") pane.append(label(config.consoleTitle, "console-title"));
  const output = box("console");
  for (const spans of config.console) output.append(editorLine(spans, "line-text"));
  if (config.frame !== "none") output.append(box("vertical-scroll"), box("horizontal-scroll"));
  pane.append(output);
  return pane;
}

function statusBar(config) {
  const line = config.currentLine;
  const offset = line && config.code?.slice(0, line - 1).reduce((total, spans) =>
    total + 1 + spans.reduce((n, span) => n + span.text.length, 0), 0);
  return box("status-bar", label("Writable"), label("Smart Insert"),
    label(offset == null ? "" : `${line} : 1 : ${offset}`), box("status-space"), eclipseIcon("lightbulb"));
}

window.renderEclipse = async config => {
  const root = document.getElementById("workspace");
  const standalone = config.view === "project";
  const full = config.frame === "workspace" && !standalone;
  const debug = config.view === "debug";
  const family = standalone ? '"Segoe UI", "Microsoft YaHei UI", Arial, sans-serif'
    : 'Consolas, Menlo, "Sarasa Mono SC", "Microsoft YaHei UI", monospace';
  root.style.setProperty("--font", await sessionFont(config.font, family, "Eclipse"));
  root.style.setProperty("--size", `${config.fontSize}px`);
  root.style.setProperty("--line", `${Math.round(config.fontSize * 1.25) + config.lineGap}px`);
  root.style.setProperty("--cell", config.font ? "1ch" : `${config.fontSize * 9 / 16}px`);
  root.style.setProperty("--adjust", config.font ? "none" : "ch-width 0.5625");
  root.style.setProperty("--editor-height", `${Math.round(config.width * 670 / 1920)}px`);
  root.style.setProperty("--output-height", `${Math.round(config.width * 222 / 1920)}px`);
  root.style.width = `${config.width}px`;
  root.style.tabSize = config.tabSize;
  root.dataset.view = config.view;
  root.dataset.frame = config.frame;
  root.replaceChildren();
  if (standalone) {
    root.append(packageExplorer(config));
  } else {
    const panes = box(full ? "workbench" : "session");
    if (full) {
      const menus = ["File", "Edit", "Source", "Refactor", "Navigate", "Search", "Project", "Run", "Window", "Help"];
      root.append(box("menubar", ...menus.map(name => label(name))),
        box("main-toolbar", eclipseToolbar(debug ? "mainDebug" : "main")));
      panes.append(debug ? debugPane(config) : packageExplorer(config));
      if (config.code) panes.append(debug ? variablesPane(config) : outlinePane(config));
    }
    if (config.code) panes.append(editorPane(config));
    if (config.console || full) panes.append(outputPane(config));
    root.append(panes);
    if (full) root.append(statusBar(config));
  }
  await document.fonts.ready;
  root.querySelectorAll(".tab-list").forEach(fitTabs);
  root.querySelectorAll(".workbench .tree").forEach(revealSelection);
  return [];
};
