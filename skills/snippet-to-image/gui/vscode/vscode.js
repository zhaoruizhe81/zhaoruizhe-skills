"use strict";

const {element: el, workspace} = SnippetUI;
const {icon, fileIcon, language} = VSCodeIcons;
const path = name => name.replaceAll('\\', '/');
const basename = name => path(name).split('/').pop();
const label = (parent, text) => el(parent, 'label', text, 'span');

function actions(parent, keys, className = 'actions') {
  const bar = el(parent, className);
  for (const key of keys.split(' ')) icon(bar, key);
  return bar;
}

function activityBar(body, debug) {
  const bar = el(body, 'activity');
  for (const key of ['explorer', 'search', 'branch', 'run', 'extensions', 'account', 'settings']) {
    const button = el(bar, 'activity-item');
    if (key === (debug ? 'run' : 'explorer')) button.classList.add('active');
    icon(button, key, true);
  }
}

function section(pane, text, open = true) {
  const row = el(pane, 'section');
  icon(row, open ? 'down' : 'right');
  label(row, text);
  return row;
}

function explorer(body, c) {
  const side = el(body, 'sidebar project');
  const title = el(side, 'side-title', '资源管理器');
  icon(title, 'more');
  const header = section(side, c.project);
  actions(header, 'newFile newFolder refresh collapse');
  const tree = el(side, 'tree');
  const base = c.tree[0]?.depth ?? 0;
  for (const item of c.tree) {
    const row = el(tree, 'tree-row');
    row.style.setProperty('--depth', Math.max(0, item.depth - base));
    if (item.selected) row.classList.add('selected');
    if (item.folder) icon(row, item.expanded ? 'down' : 'right');
    else fileIcon(row, item.name);
    label(row, item.name);
    if (item.selected && c.activeIssues.length) el(row, 'count', c.activeIssues.length);
  }
  section(side, '大纲', false);
  section(side, '时间线', false);
}

function debugSidebar(body, c) {
  const side = el(body, 'sidebar debug');
  const title = el(side, 'side-title', '运行和调试');
  icon(title, 'more');
  const picker = el(side, 'configuration');
  icon(picker, 'play');
  label(picker, c.runName);
  icon(picker, 'down');
  const variables = el(side, 'variables');
  section(variables, '变量');
  if (c.variables.length) section(variables, '局部');
  for (const {name, value} of c.variables) {
    const row = el(variables, 'variable-row');
    el(row, 'variable-name', name);
    row.append(': ');
    const text = el(row, 'variable-value', value);
    if (/^[-+]?\d+(\.\d+)?$/.test(value)) text.classList.add('number');
    if (/^(true|false|null|undefined|True|False|None)$/.test(value)) text.classList.add('keyword');
  }
  section(side, '监视', false);
  const stack = el(side, 'stack');
  section(stack, '调用堆栈');
  if (c.currentLine) {
    const frame = el(stack, 'stack-row selected');
    icon(frame, 'play');
    label(frame, basename(c.file));
    el(frame, 'badge', c.currentLine);
  }
  const points = el(side, 'breakpoints');
  section(points, '断点', !!c.breakpoints.length);
  for (const number of c.breakpoints) {
    const row = el(points, 'point-row');
    icon(row, 'check');
    el(row, 'dot');
    label(row, basename(c.file));
    el(row, 'badge', number);
  }
}

function editorHeader(editor, c) {
  const header = el(editor, 'editor-tabs');
  const tabs = SnippetUI.tabs(header, 'editor', c.tabs.map(basename), c.activeTab - 1);
  tabs.className = 'tab-list';
  Array.from(tabs.children).forEach((tab, i) => {
    const text = tab.textContent;
    tab.replaceChildren();
    fileIcon(tab, c.tabs[i]);
    label(tab, text);
    if (c.tabHints?.[i]) el(tab, 'directory', c.tabHints[i]);
    if (i + 1 === c.activeTab) icon(tab, 'close');
  });
  if (c.view === 'debug') actions(header, 'grip resume stepOver stepInto stepOut restart stop', 'debug-toolbar');
  actions(header, 'split more');
  const crumbs = el(editor, 'breadcrumbs');
  const parts = path(c.file).split('/');
  for (const dir of parts.slice(0, -1)) {
    label(crumbs, dir);
    icon(crumbs, 'right');
  }
  fileIcon(crumbs, c.file);
  label(crumbs, parts.at(-1));
}

// Only mark the reported token. Preserve each original span's colour and whitespace.
function underline(line, issues) {
  const content = line.textContent;
  const tokens = [];
  for (const issue of issues.toSorted((a, b) => a.column - b.column)) {
    const start = issue.column - 1;
    if (start < 0 || start < tokens.at(-1)?.end) continue;
    const token = content.slice(start).match(/^[\p{L}\p{N}_$]+|^./u)?.[0];
    if (token) tokens.push({start, end: start + token.length, severity: issue.severity});
  }
  let offset = 0;
  let index = 0;
  for (const span of line.children) {
    const text = span.textContent;
    let cursor = 0;
    while (index < tokens.length && tokens[index].start < offset + text.length) {
      const {start, end, severity} = tokens[index];
      if (!cursor) span.replaceChildren();
      const left = Math.max(0, start - offset);
      span.append(text.slice(cursor, left));
      cursor = Math.min(text.length, end - offset);
      el(span, `squiggle ${severity}`, text.slice(left, cursor), 'span');
      if (end > offset + text.length) break;
      index++;
    }
    if (cursor) span.append(text.slice(cursor));
    offset += text.length;
    if (index === tokens.length) break;
  }
}

function minimap(source, c) {
  const map = el(source, 'minimap', null, 'canvas');
  map.width = 96;
  map.height = Math.min(720, 2 * c.code.length);
  const ctx = map.getContext('2d');
  for (let y = 0; y < map.height; y += 2) {
    let x = 0;
    for (const span of c.code[y / 2]) {
      ctx.fillStyle = span.fg;
      for (const ch of span.text) {
        if (ch !== ' ' && ch !== '\t') ctx.fillRect(x, y, 1, 1.5);
        x += ch === '\t' ? c.tabSize - x % c.tabSize : 1;
        if (x >= map.width) break;
      }
      if (x >= map.width) break;
    }
  }
}

function editorPane(main, c) {
  const editor = el(main, 'editor');
  if (c.frame !== 'none') editorHeader(editor, c);
  const source = el(editor, 'source');
  source.style.setProperty('--digits', Math.max(2, String(c.code.length).length));
  const points = new Set(c.breakpoints);
  c.code.forEach((spans, i) => {
    const number = i + 1;
    const row = el(source, 'source-line');
    row.dataset.line = number;
    const gutter = el(row, 'gutter');
    const marker = el(gutter, 'marker');
    el(gutter, 'line-number', number);
    if (points.has(number)) {
      row.classList.add('breakpoint');
      el(marker, 'dot');
    }
    if (number === c.currentLine) {
      row.classList.add('current');
      if (c.view === 'debug') el(marker, 'pointer');
    }
    const line = editorLine(spans, 'line-text');
    let indent = 0;
    for (const ch of line.textContent) {
      if (ch === ' ') indent++;
      else if (ch === '\t') indent += c.tabSize - indent % c.tabSize;
      else break;
    }
    if (indent >= c.tabSize) line.style.setProperty('--indent', `${indent}ch`);
    const issues = c.issues.get(number);
    if (issues) underline(line, issues);
    row.append(line);
  });
  if (c.frame !== 'none') minimap(source, c);
}

function problems(panel, c) {
  const list = el(panel, 'problems');
  const groups = new Map();
  for (const issue of c.diagnostics) {
    const file = path(issue.file);
    if (!groups.has(file)) groups.set(file, []);
    groups.get(file).push(issue);
  }
  if (!groups.size) el(list, 'empty', '尚未在工作区中检测到问题。');
  for (const [file, issues] of groups) {
    if (file) {
      const heading = el(list, 'problem-file');
      icon(heading, 'down');
      fileIcon(heading, file);
      label(heading, basename(file));
      el(heading, 'directory', file.split('/').slice(0, -1).join('/'));
      el(heading, 'badge', issues.length);
    }
    for (const issue of issues) {
      const row = el(list, `problem-row ${issue.severity}`);
      if (issue === c.selected) row.classList.add('selected');
      icon(row, issue.severity);
      const message = el(row, 'problem-text', issue.message);
      if (issue.line != null) el(message, 'location', `[行 ${issue.line}, 列 ${issue.column}]`, 'span');
      else row.classList.add('unlocated');
    }
  }
}

function panelHeader(panel, c) {
  const header = el(panel, 'panel-header');
  const tabs = SnippetUI.tabs(header, 'panel', ['问题', '输出', '调试控制台', '终端'],
    {problems: 0, debug: 2, terminal: 3}[c.view]);
  if (c.diagnostics.length) el(tabs.firstElementChild, 'badge', c.diagnostics.length);
  if (c.view === 'terminal') {
    const session = el(header, 'session-name');
    icon(session, 'terminal');
    label(session, c.runName);
    actions(header, 'add down split trash more');
  } else {
    const field = el(header, 'filter', '筛选器');
    icon(field, 'filter');
    actions(header, c.view === 'debug' ? 'clear' : 'collapse');
  }
  actions(header, 'up close', 'panel-controls');
}

function outputPanel(main, c) {
  const panel = el(main, 'panel');
  if (c.frame !== 'none') panelHeader(panel, c);
  if (c.view === 'problems') return problems(panel, c);
  const log = el(panel, 'console');
  for (const spans of c.console || []) log.append(editorLine(spans, 'line-text'));
  if (c.view === 'debug' && c.frame !== 'none') icon(log, 'right');
}

function statusBar(root, c) {
  const status = el(root, 'status');
  icon(el(status, 'remote'), 'remote');
  for (const kind of ['error', 'warning']) {
    const count = el(status, `status-${kind}`);
    icon(count, kind);
    count.append(String(c.diagnostics.filter(d => d.severity === kind).length));
  }
  if (c.view === 'debug') {
    const session = el(status, 'debug-name');
    icon(session, 'play');
    label(session, c.runName);
  }
  el(status, 'spacer');
  if (c.code) {
    el(status, 'position', `行 ${c.currentLine || 1}, 列 ${c.selected?.column || 1}`);
    el(status, 'indent', `空格: ${c.tabSize}`);
    el(status, 'encoding', 'UTF-8');
    el(status, 'eol', 'LF');
    const mode = el(status, 'language');
    icon(mode, 'braces');
    label(mode, language(c.file));
  }
  icon(status, 'bell');
}

window.renderVSCode = async config => {
  const c = {...config, issues: new Map(), activeIssues: config.diagnostics.filter(d => d.active)};
  c.file = path(c.tabs[c.activeTab - 1] || '');
  for (const issue of c.activeIssues) {
    if (!c.code || issue.line < 1 || issue.line > c.code.length) continue;
    if (!c.issues.has(issue.line)) c.issues.set(issue.line, []);
    c.issues.get(issue.line).push(issue);
  }
  c.selected = c.issues.get(c.currentLine)?.[0];
  const root = workspace(c, 'vscode');
  root.dataset.mode = c.dark ? 'dark' : 'light';
  const font = await sessionFont(c.font, 'Consolas, Menlo, "Sarasa Mono SC", monospace', 'VS Code');
  root.style.setProperty('--font', font);
  root.style.setProperty('--size', `${c.fontSize}px`);
  root.style.setProperty('--line', `${Math.round(c.fontSize * 1.35) + c.lineGap}px`);
  root.style.setProperty('--tab', `${c.tabSize}ch`);
  root.style.tabSize = c.tabSize;
  const body = el(root, 'body');
  const debug = c.view === 'debug';
  const standalone = c.view === 'terminal' && !c.code;
  if (c.frame === 'workspace' && !standalone) {
    activityBar(body, debug);
    if (debug) debugSidebar(body, c);
    else explorer(body, c);
  }
  const main = el(body, 'main');
  if (c.code) editorPane(main, c);
  if (c.view !== 'editor') outputPanel(main, c);
  if (c.frame !== 'none' && !standalone) statusBar(root, c);
  await document.fonts.ready;
  // Scroll the tab strip alone so the selected file survives narrow captures.
  const tab = root.querySelector('.editor-tab.active');
  if (tab) tab.parentElement.scrollLeft = tab.offsetLeft + tab.offsetWidth - tab.parentElement.clientWidth;
  return [];
};
