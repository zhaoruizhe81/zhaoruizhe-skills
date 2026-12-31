"use strict";

window.NativeIDE = (() => {
  const {element, svg, workspace, toolbar, treeEntry, tabs} = SnippetUI;

  // A 16-pixel Windows toolbar cell. The drawing functions receive template geometry only.
  const icons = {
    file({path, line}) {
      path('M2.5 1.5h7l4 4v9h-11Z', '#fff', '#637b94');
      line('M9.5 2v4h4', '#87accd');
    },
    source(d) {
      icons.file(d);
      d.line('M10 7.5a3 3 0 1 0 0 4.5', '#1454bf', 1.8);
    },
    header(d) {
      icons.file(d);
      d.line('M5.5 7v6m4-6v6m-4-3h4', '#952b75', 1.5);
    },
    folder({path, line}) {
      path('M1 13.5V3h5l1 1.5h7v9Z', '#f2b349', '#a16c1d');
      path('M1 13.5 3 6.5h12l-2 7Z', '#ffdc77', '#bc8424');
      line('M3.5 7.5H14', '#fffac8');
    },
    open(d) {
      icons.folder(d);
      d.path('M6 5q3-5 7-3l1-1v4l-4-1 1-1q-2-1-5 2', '#1761b4');
    },
    save({path, line}) {
      path('M1.5 1.5h11l2 2v11h-13Z', '#5285c3', '#284886');
      path('M4 2h7v5H4Z', '#dce9fc');
      path('M4 9h8v5H4Z', '#fff', '#23497d');
      line('M9.5 3v3', '#2b4c83', 2);
      line('M5 10.5h6m-6 2h6', '#b5c0db');
    },
    saveAll(d) {
      d.path('M4.5 1.5h8l2 2v8h-10Z', '#6799d2', '#244979');
      d.path('M1.5 4.5h8l2 2v8h-10Z', '#5285c3', '#284886');
      d.path('M4 5h4v3H4ZM3 10h7v4H3Z', 'white');
      d.line('M4 11.5h5', '#8f9cb9');
    },
    print(d) {
      d.path('M3.5 8V1.5h9V8', '#fff', '#70859e');
      d.path('M1 5.5h14v6H1Z', '#a2b5cb', '#516075');
      d.path('M3.5 9.5h9v5h-9Z', '#fff', '#45556a');
      d.line('M5 11h6m-6 2h6', '#446d96');
      d.line('M11 7.5h2', '#0a8310', 1.5);
    },
    cut({dot, line}) {
      line('M5 11 12 1M11 11 4 1', '#506986', 1.6);
      dot(4, 12, 2.3, 'none', '#2156b9', 1.6);
      dot(12, 12, 2.3, 'none', '#2156b9', 1.6);
    },
    copy({path, line}) {
      path('M1.5 1.5h6l2 2v8h-8Z', '#fff', '#596a89');
      line('M3 4.5h4m-4 2h5m-5 2h4', '#637a98');
      path('M6.5 4.5h6l2 2v8h-8Z', '#fff', '#2555a6');
      line('M8 8h5m-5 2h5m-5 2h4', '#4b84c9');
    },
    paste(d) {
      d.path('M1.5 3h11v11h-11Z', '#f7cf7c', '#946831');
      d.path('M4 2h1l1-1h2l1 1h1v2H4Z', '#ceddeb', '#4d6681');
      d.path('M6.5 5.5h6l2 2v7h-8Z', '#fff', '#385381');
      d.line('M8 9h5m-5 2h5m-5 2h4', '#4b84c9');
    },
    undo({path}) {
      path('M1.5 8V2L4 4.5Q14-1 14 12 11 4 6 7l2 2Z', '#64b2ec', '#185593');
    },
    redo(d) {
      d.drawing.setAttribute('transform', 'translate(16 0) scale(-1 1)');
      icons.undo(d);
    },
    find({dot, line}) {
      line('M9 9l5 5', '#354760', 3);
      dot(6, 6, 4.5, '#dcf7ff', '#23599a', 1.6);
      line('M3.5 6q0-2 2-2.5', '#fff', 1.5);
    },
    files(d) {
      icons.folder(d);
      d.line('M10 10l5 5', '#354760', 2.5);
      d.dot(8, 8, 3.5, '#d9f6ff', '#2d63a2', 1.5);
    },
    run({path}) { path('M3.5 1.5 14 8 3.5 14.5Z', '#57bc45', '#13732c'); },
    stop({path}) { path('M2.5 2.5h11v11h-11Z', '#ed5740', '#99322e'); },
    breakpoint({dot}) {
      dot(8, 8, 5.5, '#e82018', '#880400');
      dot(6, 6, 2, '#ff8a7f');
    },
    arrow({path}) { path('M1 5.5h7V2l7 6-7 6v-3.5H1Z', '#ffed00', '#513e07'); },
    close({line}) { line('M4 4l8 8m0-8-8 8', 'currentColor', 1.7); },
    pin({path}) { path('M4 2h8l-2 1v5l2 2H9l-1 5-1-5H4l2-2V3Z', 'currentColor'); },
  };

  function icon(parent, name) {
    const image = svg(parent, 'svg', {class: `glyph ${name}-icon`, viewBox: '0 0 16 16', 'aria-hidden': 'true'});
    const drawing = svg(image, 'g');
    const path = (d, fill, stroke = 'none', width = 1) =>
      svg(drawing, 'path', {d, fill, stroke, 'stroke-width': width, 'stroke-linejoin': 'round'});
    const line = (d, stroke, width) => path(d, 'none', stroke, width);
    const dot = (cx, cy, r, fill, stroke = 'none', width = 1) =>
      svg(drawing, 'circle', {cx, cy, r, fill, stroke, 'stroke-width': width});
    icons[name]({drawing, path, line, dot});
    return image;
  }

  function tools(parent, commands) {
    const row = element(parent, 'tool-row');
    element(row, 'grip');
    return toolbar(row, 'ide', commands, (cell, command) => {
      const name = command.replace(/^[-+]/, '');
      if (command.startsWith('-')) cell.classList.add('muted');
      if (command.startsWith('+')) cell.classList.add('pressed');
      icon(cell, name);
    });
  }

  function combo(parent, value) {
    const box = element(parent, 'combo');
    element(box, 'label', value);
    element(box, 'down');
    return box;
  }

  function title(parent, name, pinned = true) {
    const bar = element(parent, 'dock-title');
    element(bar, 'label', name);
    if (pinned) icon(bar, 'pin');
    icon(bar, 'close');
    return bar;
  }

  function tree(parent, records) {
    const list = element(parent, 'tree');
    let maxDepth = 1;
    for (const item of records) {
      maxDepth = Math.max(maxDepth, item.depth);
      const entry = treeEntry(list, 'tree', item.depth, item.folder ? item.expanded !== false : null);
      const row = entry.parentElement;
      row.dataset.depth = item.depth;
      if (item.folder) row.dataset.expanded = item.expanded !== false;
      if (item.selected) row.classList.add('selected');
      const file = /\.h(pp|xx)?$/i.test(item.name) ? 'header' : /\.(c(pp|xx)?|cc)$/i.test(item.name) ? 'source' : 'file';
      icon(entry, item.icon || (item.folder ? 'folder' : file));
      element(entry, 'label', item.name);
    }
    list.style.setProperty('--levels', maxDepth);
    return list;
  }

  const basename = path => path.split(/[\\/]/).pop();

  function currentIssue(c) {
    return c.currentLine && c.diagnostics.find(item => item.active !== false && item.line === c.currentLine);
  }

  function editor(parent, c, marker) {
    const pane = element(parent, 'editor');
    if (c.frame !== 'none') {
      const bar = tabs(pane, 'editor', c.tabs.map(basename), c.activeTab - 1);
      Array.from(bar.children).forEach((tab, i) => {
        tab.dataset.path = c.tabs[i];
        const name = tab.textContent;
        tab.replaceChildren();
        element(tab, 'label', name);
        if (c.tabHints?.[i]) element(tab, 'label tab-hint', `(${c.tabHints[i]})`);
      });
      icon(bar.querySelector('.active'), 'close');
    }
    const source = element(pane, 'source');
    source.style.setProperty('--digits', Math.max(2, String(c.code.length).length));
    const stops = new Set(c.breakpoints);
    c.code.forEach((spans, index) => {
      const number = index + 1;
      const row = element(source, 'source-line');
      row.dataset.line = number;
      const gutter = element(row, 'gutter');
      const point = element(gutter, 'marker');
      element(gutter, 'line-number', number);
      if (stops.has(number)) {
        row.classList.add('breakpoint');
        icon(point, 'breakpoint');
      }
      if (number === c.currentLine) {
        row.classList.add('current');
        if (marker) icon(point, marker);
      }
      const fold = element(gutter, 'fold');
      if (spans.some(span => span.text.includes('{'))) fold.classList.add('open');
      row.append(editorLine(spans, 'line-text'));
    });
    if (c.frame !== 'none') {
      element(source, 'scroll-y');
      element(source, 'scroll-x');
    }
    return pane;
  }

  function output(parent, c) {
    const pane = element(parent, 'console');
    for (const spans of c.console || []) pane.append(editorLine(spans, 'line-text'));
    if (c.frame !== 'none') element(pane, 'scroll-y');
    return pane;
  }

  async function render(c, name, mono, menus, layout) {
    const host = workspace(c, name);
    host.style.setProperty('--font', await sessionFont(c.font, mono, name));
    host.style.setProperty('--size', `${c.fontSize}px`);
    host.style.setProperty('--line', `${Math.round(c.fontSize * 1.2) + c.lineGap}px`);
    host.style.tabSize = c.tabSize;
    if (c.frame === 'workspace') {
      const menu = element(host, 'menubar');
      for (const entry of menus) element(menu, 'menu', entry);
    }
    layout(host, c);
    await document.fonts.ready;
    // Scroll just the tab strip. Moving an ancestor would alter the crop origin.
    const active = host.querySelector('.editor-tab.active');
    if (active) {
      const strip = active.parentElement;
      strip.scrollLeft = Math.max(0, active.offsetLeft + active.offsetWidth - strip.clientWidth);
    }
    return [];
  }

  return {render, icons, icon, tools, combo, title, tree, editor, output, currentIssue};
})();
