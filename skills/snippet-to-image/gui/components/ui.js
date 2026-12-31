"use strict";

window.SnippetUI = (() => {
  // Tags, classes and SVG geometry come from templates. Scene strings are text only.
  function element(parent, className = '', text = null, tag = 'div') {
    const node = document.createElement(tag);
    node.className = className;
    if (text != null) node.textContent = text;
    parent.append(node);
    return node;
  }

  function svg(parent, tag, attrs = {}) {
    const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, value);
    parent.append(node);
    return node;
  }

  const localize = (c, zh, en) => c.locale === 'en-US' ? en : zh;
  const translator = c => (zh, en) => localize(c, zh, en);

  function workspace(c, theme) {
    const host = document.getElementById('workspace');
    document.documentElement.lang = c.locale || 'zh-CN';
    host.replaceChildren();
    host.classList.add('ui-workspace');
    Object.assign(host.dataset, {
      uiTheme: theme, view: c.view, panel: c.panel ?? '', frame: c.frame, version: c.version ?? ''
    });
    host.style.width = `${c.width}px`;
    return host;
  }

  // Unitless line heights scale with child fonts. Win32 dialogs inherit a fixed height.
  async function typography(host, c, app, {font = c.font, relative = false} = {}) {
    host.style.fontFamily = await sessionFont(font, 'var(--ui-font)', app);
    host.style.fontSize = `${c.fontSize}px`;
    host.style.lineHeight = relative ? `${1.35 + c.lineGap / c.fontSize}` : `calc(1.35em + ${c.lineGap}px)`;
  }

  // Keep each application's class names alongside shared styles for region captures.
  function tabs(parent, prefix, labels, active = 0, activeClass = 'active') {
    const bar = element(parent, `${prefix}-tabs ui-tabs`);
    bar.setAttribute('role', 'tablist');
    labels.forEach((label, index) => {
      const tab = element(bar, `${prefix}-tab`, label);
      tab.setAttribute('role', 'tab');
      tab.setAttribute('aria-selected', String(index === active));
      if (index === active) tab.classList.add(activeClass);
    });
    return bar;
  }

  function mark(parent, className, checked, {radio = false, tag = 'div', checkedClass = 'checked'} = {}) {
    const node = element(parent, className, null, tag);
    node.setAttribute('role', radio ? 'radio' : 'checkbox');
    node.setAttribute('aria-checked', checked === 'mixed' ? 'mixed' : String(!!checked));
    if (checked && checked !== 'mixed' && checkedClass) node.classList.add(checkedClass);
    return node;
  }

  function button(parent, className, label, icon) {
    const control = element(parent, `${className} ui-button`);
    if (icon) icon(control);
    element(control, '', label, 'span');
    return control;
  }

  function toolbar(bar, prefix, commands, draw) {
    bar.classList.add('ui-toolbar');
    for (const key of commands.split(' ')) {
      if (key === '|') element(bar, `${prefix}-separator ui-separator`);
      else draw(element(bar, `${prefix}-tool ui-tool`), key);
    }
    return bar;
  }

  // A negative depth denotes a root without a disclosure slot. Leaves reserve it.
  function treeEntry(tree, prefix, depth, open, currentClass) {
    const row = element(tree, `${prefix}-node ui-tree-row`);
    row.style.setProperty('--depth', depth);
    if (depth >= 0) {
      const toggle = element(row, `${prefix}-toggle ui-toggle`);
      if (open != null) toggle.classList.add(open ? 'open' : 'closed');
    }
    const entry = element(row, `${prefix}-entry ui-tree-entry`);
    if (currentClass) entry.classList.add(currentClass);
    return entry;
  }

  function report(parent, prefix, className, headers, rows, drawCell, selected = row => row.selected) {
    const table = element(parent, `${prefix}-table ui-report ${className}`);
    const head = element(table, `${prefix}-head ui-report-head`);
    for (const title of headers) element(head, `${prefix}-column ui-column`, title);
    rows.forEach((record, index) => {
      const row = element(table, `${prefix}-row ui-report-row`);
      if (selected(record, index)) row.classList.add('selected');
      record.cells.forEach((value, column) => {
        const cell = element(row, `${prefix}-cell ui-cell`);
        drawCell(cell, value, column, record);
      });
    });
    return table;
  }

  return Object.freeze({element, svg, localize, translator, workspace, typography,
    tabs, mark, button, toolbar, treeEntry, report});
})();
