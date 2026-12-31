"use strict";

const {element: add, svg, treeEntry, toolbar, button, report, workspace} = SnippetUI;
const basename = path => path.split(/[\\/]/).pop();
const fileIcon = name => /\.py[wi]?$/i.test(name) ? "python" : "file";

function icon(parent, name) {
  const image = svg(parent, "svg", {class: `icon icon-${name}`, viewBox: "0 0 16 16", "aria-hidden": true});
  svg(image, "use", {href: `#${name}`});
  return image;
}

function actions(parent, names, className = "") {
  return toolbar(add(parent, `actions ${className}`), "py", names, icon);
}

function pathLabel(parent, className, value) {
  const label = add(parent, `${className} label`);
  add(label, "", value, "bdi");
}

// The shared project parser can shorten each tab to its basename.
function activePath(c, file) {
  const parts = [];
  for (const entry of c.tree) {
    parts[entry.depth - 1] = entry.name;
    if (entry.selected) return parts.slice(0, entry.depth);
  }
  return file.split(/[\\/]/);
}

function navigation(root, c, file) {
  const menu = add(root, "menubar");
  for (const name of "File Edit View Navigate Code Refactor Run Tools VCS Window Help".split(" ")) {
    add(menu, "", name);
  }
  const bar = add(root, "toolbar");
  const path = add(bar, "breadcrumbs");
  const parts = [c.project, ...activePath(c, file)];
  if (parts.length > 5) parts.splice(1, parts.length - 4, "…");
  parts.forEach((part, i) => {
    if (i) icon(path, "chevron");
    icon(path, i === 0 ? "project" : i === parts.length - 1 ? fileIcon(part) : "folder");
    add(path, "label", part);
  });
  const config = add(bar, "run-config");
  icon(config, "python");
  add(config, "label", c.runName);
  icon(config, "drop");
  actions(bar, "run bug coverage stop | find", "main-actions");
}

function project(parent, c) {
  const pane = add(parent, "project");
  const header = add(pane, "project-header");
  icon(header, "project");
  add(header, "", "Project");
  icon(header, "drop");
  actions(header, "locate collapse | gear minus");
  const tree = add(pane, "tree");
  let levels = 1;
  function row(type, name, image, depth, expanded, selected) {
    const entry = treeEntry(tree, "project", depth, expanded);
    const node = entry.parentElement;
    node.classList.add(`project-${type}`);
    node.dataset.depth = depth;
    if (expanded != null) node.dataset.expanded = expanded;
    if (selected) node.classList.add("selected");
    icon(entry, image);
    add(entry, "label", name);
    if (type === "root" && c.projectPath) add(entry, "project-path label", c.projectPath);
    levels = Math.max(levels, depth);
  }
  row("root", c.project, "project", 0, true);
  for (const item of c.tree) {
    row(item.folder ? "folder" : "file", item.name, item.folder ? "folder" : fileIcon(item.name),
        item.depth, item.folder ? item.expanded : null, item.selected);
  }
  row("group", "External Libraries", "libraries", 0, false);
  row("group", "Scratches and Consoles", "scratches", 0, false);
  tree.style.setProperty("--levels", levels);
  tree.style.setProperty("--rows", Math.min(15, tree.childElementCount));
}

function editorTabs(editor, c) {
  const strip = add(editor, "editor-tabs");
  const list = add(strip, "tab-list");
  const names = c.tabs.map(basename);
  names.forEach((name, index) => {
    const tab = add(list, "editor-tab");
    if (index + 1 === c.activeTab) tab.classList.add("active");
    icon(tab, fileIcon(name));
    add(tab, "label", name);
    const hint = c.tabHints?.[index] ?? (names.indexOf(name) !== names.lastIndexOf(name)
      ? c.tabs[index].split(/[\\/]/).slice(0, -1).join("/") : "");
    if (hint) add(tab, "tab-hint label", hint);
    icon(tab, "close");
  });
  icon(strip, "more");
}

// Scroll only the local panes, so the capture origin stays at the top left.
function revealActive(root) {
  const list = root.querySelector(".tab-list");
  if (list && list.scrollWidth > list.clientWidth) {
    icon(list.parentElement, "drop");
    const active = list.querySelector(".active");
    list.scrollLeft = Math.max(0, active.offsetLeft + active.offsetWidth - list.clientWidth);
  }
  const selected = root.querySelector(".tree .selected");
  if (selected) {
    const tree = selected.parentElement;
    tree.scrollTop = Math.max(0, selected.offsetTop + selected.offsetHeight + 3 - tree.clientHeight);
  }
}

function editorPane(parent, c) {
  const area = add(parent, "editor-pane");
  if (c.frame === "workspace") project(area, c);
  const editor = add(area, "editor");
  if (c.frame !== "none") editorTabs(editor, c);
  const source = add(editor, "source");
  source.style.setProperty("--digits", `${Math.max(2, String(c.code.length).length)}ch`);
  const marks = new Set(c.breakpoints);
  c.code.forEach((spans, index) => {
    const n = index + 1;
    const row = add(source, "source-line");
    row.dataset.line = n;
    if (n === c.currentLine) row.classList.add("current");
    const gutter = add(row, "gutter");
    add(gutter, "line-number", n);
    const line = editorLine(spans, "line-text");
    const text = line.textContent;
    if (marks.has(n)) {
      row.classList.add("breakpoint");
      icon(gutter, c.view === "debug" && n === c.currentLine ? "verified" : "breakpoint");
    } else if (/^if\s+__name__\s*==\s*(['"])__main__\1\s*:/.test(text)) {
      icon(gutter, "run");
    }
    if (/^\s*(?:async\s+)?(?:def|class)\s+/.test(text)) add(gutter, "fold-mark");
    let indent = 0;
    for (const ch of text) {
      if (ch === " ") indent++;
      else if (ch === "\t") indent += c.tabSize - indent % c.tabSize;
      else break;
    }
    if (indent > c.tabSize) line.style.setProperty("--indent", `${indent - 1}ch`);
    row.append(line);
  });
}

function status(root, c) {
  const stripe = add(root, "tool-stripe");
  for (const [name, image, view] of [["Version Control", "branch"], ["Run", "run", "run"],
    ["Debug", "bug", "debug"], ["Problems", "problems"], ["Python Console", "console"],
    ["Terminal", "terminal", "terminal"]]) {
    if ((view === "debug" || view === "run") && c.view !== view) continue;
    const tab = add(stripe, c.view === view ? "selected" : "");
    icon(tab, image);
    add(tab, "", name);
  }
  const bar = add(root, "status-bar");
  icon(bar, "windows");
  add(bar, "spacer");
  if (c.currentLine) add(bar, "", `${c.currentLine}:1`);
  add(bar, "", "CRLF");
  add(bar, "", "UTF-8");
  add(bar, "", `${c.tabSize} spaces`);
  if (c.interpreter) pathLabel(bar, "status-interpreter", c.interpreter);
  icon(bar, "lock");
}

function toolHeader(tool, c) {
  const header = add(tool, "tool-header");
  const title = {terminal: "Terminal", run: "Run", debug: "Debug"}[c.view];
  add(header, "tool-title", title + ":");
  const tab = add(header, `${c.view}-tab active`);
  if (c.view !== "terminal") icon(tab, "python");
  add(tab, "label", c.view === "terminal" ? "Local" : c.runName);
  icon(tab, "close");
  if (c.view === "terminal") actions(header, "plus drop");
  add(header, "spacer");
  actions(header, "gear minus");
}

function consolePane(parent, c) {
  const pane = add(parent, "console");
  for (const spans of c.console) pane.append(editorLine(spans, "line-text"));
}

function debuggerPane(tool, c, file) {
  if (c.frame !== "none") {
    actions(tool, "rerun stop | resume pause | step-over step-into step-out | breakpoints mute", "debug-actions");
  }
  const grid = add(tool, "debug");
  const frames = add(grid, "frames");
  const head = add(frames, "pane-header");
  add(head, "", "Frames");
  icon(head, "drop");
  if (file && c.code) {
    const row = add(frames, "frame-row selected");
    icon(row, "python");
    add(row, "label", basename(file) + (c.currentLine ? `:${c.currentLine}` : ""));
  }
  const variables = add(grid, "variables");
  const title = add(variables, "pane-header");
  add(title, "", "Variables");
  add(title, "spacer");
  actions(title, "plus minus");
  for (const {name, value} of c.variables) {
    const row = add(variables, "variable-row");
    icon(row, "variable");
    const text = add(row, "variable-text");
    add(text, "variable-name", name, "span");
    text.append(" = ");
    add(text, "variable-value", value, "span");
  }
  if (c.console) {
    const pane = add(grid, "debug-console");
    add(pane, "pane-header", "Console");
    consolePane(pane, c);
  }
}

function toolWindow(parent, c, file) {
  const tool = add(parent, "tool-window");
  if (c.frame !== "none") toolHeader(tool, c);
  if (c.view === "debug") return debuggerPane(tool, c, file);
  const body = add(tool, "console-body");
  if (c.frame !== "none" && c.view === "run") {
    actions(body, "rerun stop | more", "run-actions");
    actions(body, "up down wrap end clear", "console-actions");
  }
  consolePane(body, c);
}

function settingsTree(parent, projectName) {
  const nav = add(parent, "settings-tree");
  icon(add(nav, "settings-search"), "find");
  for (const [title, open, depth] of [["Appearance & Behavior", false], ["Keymap"], ["Editor", false],
    ["Plugins"], ["Version Control", false], [projectName, true], ["Project Interpreter", null, 1],
    ["Project Structure", null, 1], ["Build, Execution, Deployment", false], ["Languages & Frameworks", false],
    ["Tools", false], ["Settings Sync"], ["Advanced Settings"]]) {
    const entry = treeEntry(nav, "settings", depth || 0, open);
    add(entry, "label", title);
    if (title === "Project Interpreter") entry.parentElement.classList.add("selected");
  }
}

function interpreter(root, c) {
  const body = add(root, "settings");
  const projectName = `Project: ${c.project}`;
  if (c.frame === "workspace") settingsTree(body, projectName);
  const pane = add(body, "interpreter");
  if (c.frame !== "none") {
    const path = add(pane, "settings-header");
    add(path, "label", projectName);
    icon(path, "chevron");
    add(path, "title", "Project Interpreter");
    add(path, "spacer");
    actions(path, "back forward");
  }
  const bar = add(pane, "interpreter-bar");
  add(bar, "", "Project Interpreter:");
  const picker = add(bar, "interpreter-picker");
  if (c.interpreter) icon(picker, "python");
  pathLabel(picker, "interpreter-path", c.interpreter || "<No interpreter>");
  icon(picker, "drop");
  icon(bar, "gear");
  const packages = add(pane, "packages");
  const rows = c.packages.map(({name, version, latest}) => ({cells: [name, version, latest]}));
  const table = report(packages, "package", "", ["Package", "Version", "Latest version"], rows,
    (cell, value) => add(cell, "package-text", value));
  icon(table.querySelector(".package-column"), "drop");
  actions(packages, "plus minus up", "package-actions");
  if (c.frame === "none") return;
  const foot = add(root, "settings-footer");
  icon(foot, "help");
  add(foot, "spacer");
  button(foot, "primary", "OK");
  button(foot, "cancel", "Cancel");
  button(foot, "disabled", "Apply");
}

window.renderPyCharm = async c => {
  const root = workspace(c, "pycharm");
  const mono = '"JetBrains Mono", Consolas, Menlo, "Sarasa Mono SC", monospace';
  root.style.setProperty("--mono", await sessionFont(c.font, mono, "PyCharm"));
  root.style.setProperty("--size", `${c.fontSize}px`);
  root.style.setProperty("--line", `${Math.round(c.fontSize * 1.45) + c.lineGap}px`);
  root.style.setProperty("--tab-stop", `${c.tabSize}ch`);
  root.style.tabSize = c.tabSize;
  if (c.view === "interpreter") {
    interpreter(root, c);
  } else {
    const file = c.tabs[c.activeTab - 1];
    const full = c.code && c.frame === "workspace";
    if (full) navigation(root, c, file);
    const body = add(root, "body");
    if (full) {
      const stripe = add(body, "left-stripe");
      for (const [name, image] of [["1: Project", "folder"], ["7: Structure", "structure"]]) {
        const tab = add(stripe, image === "folder" ? "selected" : "");
        icon(tab, image);
        add(tab, "", name);
      }
    }
    const center = add(body, "center");
    if (c.code) editorPane(center, c);
    if (c.console || c.view === "debug") toolWindow(center, c, file);
    if (full) status(root, c);
  }
  await document.fonts.ready;
  revealActive(root);
  return [];
};
