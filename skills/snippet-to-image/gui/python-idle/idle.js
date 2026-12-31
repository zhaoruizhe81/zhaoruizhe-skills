"use strict";

const {element, workspace} = SnippetUI;

function menu(parent, shell) {
  const bar = element(parent, 'menubar');
  const actions = shell ? ['Shell', 'Debug'] : ['Format', 'Run'];
  for (const name of ['File', 'Edit', ...actions, 'Options', 'Window', 'Help']) {
    element(bar, `${name.toLowerCase()}-menu`, name, 'span');
  }
}

function restartLine(node, name) {
  const tag = `= RESTART: ${name}`;
  const probe = element(node, 'measure', '0', 'span');
  const cell = probe.getBoundingClientRect().width;
  probe.textContent = tag + ' =';
  const extra = Math.floor((node.getBoundingClientRect().width - probe.getBoundingClientRect().width) / cell);
  node.textContent = extra < 0 ? tag : '='.repeat(Math.ceil(extra / 2)) + tag + ' =' + '='.repeat(Math.floor(extra / 2));
}

function idleWindow(root, c, shell) {
  const framed = c.frame !== 'none';
  const win = element(root, shell ? 'shell' : 'editor');
  if (framed) menu(win, shell);
  const body = element(win, 'body');
  const area = element(body, shell ? 'console' : 'source');
  if (framed) element(body, 'scrollbar');
  const first = shell ? c.firstLine : 1;
  const rows = shell ? c.console : c.code;
  const active = shell && c.code ? first + rows.length - 1 : c.currentLine;
  if (!shell && c.lineNumbers) area.style.setProperty('--digits', Math.max(2, String(rows.length).length));
  if (shell && c.plain) area.classList.add('plain');

  let column = 0;
  rows.forEach((data, i) => {
    const number = first + i;
    const row = element(area, shell ? `shell-line ${data.kind}` : 'source-line');
    row.dataset.line = number;
    if (shell) element(row, data.prompt ? 'prompt' : 'sidebar', data.prompt, 'span');
    else if (c.lineNumbers) element(row, 'line-number', number, 'span');
    const text = editorLine(shell ? data.spans : data, 'line-text');
    row.append(text);
    if (data.module) restartLine(text, data.module);
    if (number === active) {
      row.classList.add('current');
      column = Array.from(text.textContent).length;
      if (framed && (shell || !c.console)) row.classList.add('cursor');
    }
  });
  if (framed) {
    const status = element(win, 'status-bar');
    element(status, 'line', `Ln: ${active}`, 'span');
    element(status, 'column', `Col: ${column}`, 'span');
  }
}

window.renderIdle = async c => {
  const root = workspace(c, 'python-idle');
  const fallback = '"Courier New", Courier, "Liberation Mono", "Sarasa Mono SC", monospace';
  root.style.setProperty('--idle-font', await sessionFont(c.font, fallback, 'Python IDLE'));
  root.style.setProperty('--idle-size', `${c.fontSize}px`);
  root.style.setProperty('--row', `${Math.ceil(c.fontSize * 1.2) + c.lineGap}px`);
  root.style.tabSize = c.tabSize;
  if (c.code) idleWindow(root, c, false);
  if (c.console) idleWindow(root, c, true);
  await document.fonts.ready;
  return [];
};
