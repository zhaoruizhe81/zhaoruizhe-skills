"use strict";

function element(className, ...children) {
  const node = document.createElement("div");
  node.className = className;
  node.append(...children);
  return node;
}

function icon(name, symbol = name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  const use = document.createElementNS(ns, "use");
  svg.setAttribute("class", `icon icon-${name}`);
  svg.setAttribute("viewBox", "0 0 16 16");
  svg.setAttribute("aria-hidden", "true");
  use.setAttribute("href", `#i-${symbol}`);
  svg.append(use);
  return svg;
}

function actions(...names) {
  return names.map(name => name === "|" ? element("divider") : element(`action ${name}`, icon(name)));
}

function stripe(config) {
  const left = element("stripe left",
    ...actions("folder", "structure", "more"), element("spacer"), ...actions("services"));
  if (config.code) left.querySelector(".folder").classList.add("selected");
  if (config.view === "debug") left.append(...actions("debug"));
  left.append(...actions("play", "build", "terminal", "problems", "branch"));
  if (config.console) {
    left.querySelector(config.view === "debug" ? ".debug" : ".play").classList.add("selected");
  }
  return left;
}

function fileIcon(name, project = false) {
  if (project && name === ".gitignore") return icon("ignored");
  if (project && /\.iml$/i.test(name)) return icon("module");
  return icon(/\.java$/i.test(name) ? "class" : "file");
}

function projectRow({name, path, depth, kind, expanded, selected, module, status}, config) {
  const file = kind === "file" || kind === "maven";
  const row = element(file ? "project-file" : "project-folder");
  row.dataset.path = path;
  row.dataset.depth = depth;
  row.dataset.kind = kind;
  row.style.setProperty("--depth", depth);
  if (status) row.dataset.status = status;
  if (selected) row.classList.add("selected");
  const label = element("label", kind === "file" ? name.replace(/\.java$/i, "") : name);
  if (module) label.append(" ", element("module-name", `[${module}]`));
  if (file) {
    row.append(kind === "maven" ? icon("maven") : fileIcon(name, !!config.projectTree), label);
  } else {
    row.dataset.expanded = expanded;
    const folder = kind === "module" ? "project" : kind === "package" ? "package" : "folder";
    const symbol = folder === "package" && config.view === "project" ? "package-folder" : folder;
    row.append(icon("chevron"), icon(folder, symbol), label);
  }
  return row;
}

function projectTree(config) {
  const root = element("project-root", icon("chevron"), icon("project"), element("label", config.project));
  root.dataset.path = config.projectPath || config.project;
  root.dataset.depth = 0;
  root.dataset.expanded = config.rootExpanded ?? true;
  if (config.rootSelected) root.classList.add("selected");
  const tree = element("tree", root);
  const project = element("project", tree);
  const standalone = config.view === "project";
  if (!standalone) {
    const header = element("project-header", "Project", icon("chevron"));
    if (!config.projectTree) header.append(element("spacer"), ...actions("expand", "collapse", "more", "minimize"));
    project.prepend(header);
  }
  if (!standalone && !config.projectTree) {
    tree.style.setProperty("--rows", config.code.length);
    config.tabs.forEach((name, index) => {
      const selected = index + 1 === config.activeTab;
      tree.append(projectRow({name, path: name, depth: 1, kind: "file", selected}, config));
    });
    return project;
  }

  project.classList.add("hierarchical");
  if (config.projectPath) root.append(element("project-path", config.projectPath));
  let levels = 1;
  for (const item of config.projectTree || []) {
    levels = Math.max(levels, item.depth);
    tree.append(projectRow(item, config));
  }
  tree.style.setProperty("--levels", levels);
  if (standalone) return project;
  for (const [name, image] of [["External Libraries", "libraries"], ["Scratches and Consoles", "scratches"]]) {
    const group = element("project-group", icon("chevron"), icon(image), element("label", name));
    group.dataset.depth = 0;
    group.dataset.expanded = false;
    tree.append(group);
  }
  tree.style.setProperty("--tree-rows", Math.min(16, tree.childElementCount));
  return project;
}

function revealProjectFile(root) {
  const selected = root.querySelector(".tree .selected");
  if (!selected) return;
  if (!selected.closest(".hierarchical")) {
    selected.scrollIntoView({block: "nearest"});
    return;
  }
  // A wrapped editor can end midway through a tree row. Scroll only the tree, in whole rows.
  const tree = selected.parentElement;
  if (tree.scrollHeight <= tree.clientHeight) return;
  const row = selected.offsetHeight;
  const inset = tree.firstElementChild.offsetTop;
  const height = tree.clientHeight - (tree.clientHeight - 2 * inset) % row;
  tree.style.maxHeight = `${height}px`;
  tree.scrollTop = Math.max(0, selected.offsetTop + row + inset - height);
}

function editorTabs(config) {
  const tabs = element("tab-list");
  config.tabs.forEach((name, index) => {
    const tab = element("editor-tab", fileIcon(name, !!config.projectTree), element("label", name));
    const hint = config.tabHints?.[index];
    if (hint) tab.append(element("tab-hint", hint));
    if (index + 1 === config.activeTab) {
      tab.classList.add("active");
      tab.append(icon("close"));
    }
    tabs.append(tab);
  });
  return element("editor-tabs", tabs, ...actions("more"));
}

// Keep whole tabs around the active file when the remaining files need the overflow menu.
function fitTabs(root) {
  const list = root.querySelector(".tab-list");
  if (!list || list.scrollWidth <= list.clientWidth) return;
  list.after(...actions("chevron"));
  const tabs = Array.from(list.children);
  const current = tabs.indexOf(list.querySelector(".active"));
  const widths = tabs.map(tab => tab.getBoundingClientRect().width);
  let available = list.clientWidth - widths[current];
  for (let i = current - 1; i >= 0; i--) {
    if (widths[i] > available) {
      for (const tab of tabs.slice(0, i + 1)) tab.hidden = true;
      break;
    }
    available -= widths[i];
  }
  for (let i = current + 1; i < tabs.length; i++) {
    available -= widths[i];
    if (available < 0) tabs[i].hidden = true;
  }
}

// Indentation can cross token boundaries. A tab advances to the next display stop.
function indentation(spans, tabSize) {
  let column = 0;
  for (const span of spans) {
    for (const char of span.text) {
      if (char === " ") column++;
      else if (char === "\t") column += tabSize - column % tabSize;
      else return column;
    }
  }
  return column;
}

function editorPane(config) {
  const editor = element("editor");
  if (config.frame !== "none") editor.append(editorTabs(config));
  const source = element("source");
  source.style.setProperty("--digits", `${Math.max(2, String(config.code.length).length)}ch`);
  const breakpoints = new Set(config.breakpoints);
  const runLines = new Set(config.runLines);
  config.code.forEach((spans, index) => {
    const number = index + 1;
    const current = number === config.currentLine;
    const gutter = element("gutter", element("line-number", String(number)));
    const text = editorLine(spans, "line-text");
    const row = element("source-line", gutter, text);
    const indent = indentation(spans, config.tabSize);
    if (indent > config.tabSize) text.style.setProperty("--guides", `${indent - 1}ch`);
    if (breakpoints.has(number)) {
      row.classList.add("breakpoint");
      gutter.append(icon(current && config.view === "debug" ? "verified" : "breakpoint"));
    }
    if (runLines.has(number)) gutter.append(icon("run"));
    if (current) row.classList.add("current");
    source.append(row);
  });
  editor.append(source);
  const pane = element("editor-pane");
  if (config.frame === "workspace") pane.append(projectTree(config));
  pane.append(editor);
  return pane;
}

function toolHeader(config) {
  const debug = config.view === "debug";
  const tab = element("run-tab", icon(debug ? "live" : "application"),
    element("label", config.runName), icon("close"));
  return element("tool-header", element("title", debug ? "Debug" : "Run"),
    tab, element("spacer"), ...actions("more", "minimize"));
}

function toolbar(debug) {
  if (!debug) {
    return element("toolbar run-actions", ...actions("rerun", "stopped", "|", "camera", "profile", "more"));
  }
  return element("toolbar debug-actions",
    ...actions("redebug", "stop", "|", "resume", "pause", "step-over", "step-into", "step-out",
      "|", "breakpoints", "mute", "more"),
    element("debug-tab", "Threads & Variables"), element("debug-tab active", "Console"),
    element("spacer"), ...actions("layout"));
}

function toolWindow(config) {
  const tool = element("tool-window");
  const body = element("console-body");
  if (config.frame !== "none") {
    tool.append(toolHeader(config), toolbar(config.view === "debug"));
    body.append(element("console-actions", ...actions("up", "down", "wrap", "end", "print", "clear")));
  }
  const console = element("console");
  for (const spans of config.console) console.append(editorLine(spans, "line-text"));
  body.append(console);
  tool.append(body);
  return tool;
}

window.renderIdea = async config => {
  const root = document.getElementById("workspace");
  const standalone = config.view === "project";
  const fonts = standalone
    ? 'Inter, "Segoe UI", system-ui, "PingFang SC", "Microsoft YaHei UI", sans-serif'
    : '"JetBrains Mono", Consolas, Menlo, "Sarasa Mono SC", "Microsoft YaHei", monospace';
  const family = await window.sessionFont(config.font, fonts, "IntelliJ IDEA");
  root.style.width = `${config.width}px`;
  root.style.setProperty("--font", family);
  root.style.setProperty("--size", `${config.fontSize}px`);
  root.style.setProperty("--line", `${Math.round(config.fontSize * 1.5) + config.lineGap}px`);
  root.style.setProperty("--tab-stop", `${config.tabSize}ch`);
  root.style.tabSize = config.tabSize;
  root.dataset.frame = config.frame;
  root.dataset.view = config.view;
  if (standalone) {
    root.replaceChildren(projectTree(config));
    await document.fonts.ready;
    return [];
  }
  const center = element("center");
  if (config.code) center.append(editorPane(config));
  if (config.console) center.append(toolWindow(config));
  root.replaceChildren(center);
  if (config.frame === "workspace") {
    root.prepend(stripe(config));
    root.append(element("stripe right", ...actions("bell", "database")));
  }
  await document.fonts.ready;
  fitTabs(root);
  revealProjectFile(root);
  return [];
};
