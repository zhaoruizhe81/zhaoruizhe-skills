"use strict";

(() => {
  const {element, svg, tabs, toolbar, translator, workspace} = SnippetUI;

  // All symbols are local SVG paths. Script names and content only enter text nodes.
  function icon(parent, key, size = 16) {
    const image = svg(parent, 'svg', {width: size, height: size, viewBox: '0 0 16 16',
      fill: 'none', stroke: '#485b70', 'stroke-linejoin': 'round'});
    svg(image, 'use', {href: `#ise-${key}`});
  }

  function commands(host, t) {
    const menu = element(host, 'ise-menu');
    const labels = t(['文件(F)', '编辑(E)', '视图(V)', '工具(T)', '调试(D)', '加载项(A)', '帮助(H)'],
                     ['File', 'Edit', 'View', 'Tools', 'Debug', 'Add-ons', 'Help']);
    for (const label of labels) element(menu, 'ise-command', label);
    const bar = toolbar(element(host, 'ise-toolbar'), 'ise',
      'new open save | cut copy paste | undo redo | clear | run selection stop | powershell | top side maximized | commands help',
      (button, key) => {
        if (key === 'top') button.classList.add('pressed');
        if (['cut', 'copy', 'undo', 'redo', 'stop'].includes(key)) button.classList.add('disabled');
        icon(button, key);
      });
    const more = element(bar, 'ise-more');
    icon(more, 'more', 12);
  }

  function scriptBar(host, c) {
    const bar = element(host, 'ise-tab-bar shell-tab-bar');
    const list = tabs(bar, 'shell', c.tabs, c.activeTab - 1);
    for (const tab of list.children) {
      const title = tab.textContent.split(/[\\/]/).pop();
      tab.replaceChildren();
      element(tab, 'ise-title', title);
      icon(tab, 'close', 13);
    }
    icon(element(bar, 'ise-collapse'), 'collapse', 14);
    list.querySelector('.active').scrollIntoView({block: 'nearest', inline: 'nearest'});
  }

  function editor(host, c) {
    const script = element(host, 'ise-editor');
    if (c.frame !== 'none') scriptBar(script, c);
    const paper = element(script, 'ise-paper');
    const lines = element(paper, 'ise-source');
    lines.style.fontSize = `${c.fontSize}px`;
    lines.style.lineHeight = `${Math.ceil(c.fontSize * 1.26) + c.lineGap}px`;
    lines.style.tabSize = c.tabSize;
    lines.style.setProperty('--digits', Math.max(2, String(c.code.length).length));
    c.code.forEach((spans, i) => {
      const row = element(lines, 'ise-line');
      if (c.currentLine === i + 1) row.classList.add('current');
      element(row, 'ise-number', i + 1);
      row.append(editorLine(spans, 'ise-text'));
    });
    if (c.frame !== 'none') {
      element(paper, 'shell-scroll');
      element(host, 'ise-divider shell-divider');
    }
  }

  function status(host, c, t) {
    const bar = element(host, 'ise-status');
    element(bar, 'ise-ready', t('就绪', 'Ready'));
    const n = c.currentLine || 1;
    element(bar, 'ise-location', t(`行 ${n}，列 1`, `Ln ${n}, Col 1`));
    icon(bar, 'minus', 13);
    element(bar, 'ise-zoom');
    icon(bar, 'plus', 13);
    icon(bar, 'grip', 14);
  }

  window.renderIse = async c => {
    const host = workspace(c, c.app);
    const t = translator(c);
    if (c.frame === 'workspace') commands(host, t);
    editor(host, c);
    const warnings = await renderShellConsole(host, c);
    // The shared terminal loads the requested local font once for both panes.
    if (c.font) host.querySelector('.ise-source').style.fontFamily = 'SessionFont, var(--ui-mono)';
    if (c.frame === 'workspace') status(host, c, t);
    return warnings;
  };
})();
