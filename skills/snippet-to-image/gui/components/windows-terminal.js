"use strict";

(() => {
  const {element, svg, workspace, tabs} = SnippetUI;
  const campbell = {
    black: '#0c0c0c', red: '#c50f1f', green: '#13a10e', yellow: '#c19c00',
    blue: '#0037da', magenta: '#881798', cyan: '#3a96dd', white: '#cccccc',
    brightBlack: '#767676', brightRed: '#e74856', brightGreen: '#16c60c', brightYellow: '#f9f1a5',
    brightBlue: '#3b78ff', brightMagenta: '#b4009e', brightCyan: '#61d6d6', brightWhite: '#f2f2f2'
  };
  const classic = {
    black: '#000000', red: '#800000', green: '#008000', yellow: '#808000',
    blue: '#000080', magenta: '#800080', cyan: '#008080', white: '#c0c0c0',
    brightBlack: '#808080', brightBlue: '#0000ff'
  };

  function glyph(parent, path, size = 16) {
    const icon = svg(parent, 'svg', {width: size, height: size, viewBox: '0 0 16 16'});
    svg(icon, 'path', {d: path, fill: 'none', stroke: 'currentColor', 'stroke-linecap': 'round',
      'stroke-linejoin': 'round', 'stroke-width': 1.1});
  }

  function profile(parent, label, app) {
    const icon = svg(parent, 'svg', {width: 16, height: 16, viewBox: '0 0 16 16'});
    const ps = /powershell|pwsh/i.test(label) || (app === 'powershell' && !/cmd|命令提示符|command prompt/i.test(label));
    if (ps) {
      const core = /pwsh|powershell (?:7|core)/i.test(label);
      svg(icon, 'path', {d: 'M3.2 2H16l-3.2 12H0Z', fill: core ? '#39454f' : '#2474c8'});
      svg(icon, 'path', {d: 'M3.2 2H16L3 8Z', fill: core ? '#65737f' : '#4f9ddd'});
      svg(icon, 'path', {d: 'm6 4.8 3 3-4.8 3.1m4.4.2h2.8', stroke: 'white', fill: 'none',
        'stroke-width': 1.4, 'stroke-linecap': 'round', 'stroke-linejoin': 'round'});
    } else {
      svg(icon, 'rect', {x: .5, y: 2.5, width: 15, height: 11, stroke: '#b6b6b6', fill: '#101010'});
      svg(icon, 'path', {d: 'M1 3h14v1H1zm2 3 3 2-3 2V9l1.4-1L3 7zm3 4h4v1H6z', fill: '#f7f7f7'});
    }
  }

  function tabBar(host, c) {
    const bar = element(host, 'wt-bar shell-tab-bar');
    const list = tabs(bar, 'shell', c.tabs, c.activeTab - 1);
    Array.from(list.children).forEach((tab, i) => {
      tab.replaceChildren();
      profile(tab, c.tabs[i], c.app);
      element(tab, 'wt-name', c.tabs[i]);
      glyph(tab, 'M4 4l8 8m0-8-8 8', 14);
    });
    glyph(element(bar, 'wt-add'), 'M8 2.5v11M2.5 8h11');
    glyph(element(bar, 'wt-drop'), 'M3.5 6 8 10.5 12.5 6', 14);
    list.querySelector('.active').scrollIntoView({block: 'nearest', inline: 'nearest'});
  }

  // One tab strip owns both panes. Each log replays in its own terminal buffer.
  window.renderShellConsole = async (host, c) => {
    const modern = c.view === 'windows-terminal';
    const ise = c.view === 'ise';
    const framed = c.frame !== 'none';
    const ps = c.app === 'powershell';
    const background = modern ? '#0c0c0c' : ps ? '#012456' : '#000000';
    const foreground = modern ? '#cccccc' : ps ? '#eeedf0' : '#c0c0c0';
    host.style.setProperty('--shell-bg', background);
    if (modern && framed) tabBar(host, c);
    const consoleArea = element(host, 'shell-console');
    if (c.panes.length === 2) {
      consoleArea.style.gridTemplateColumns = `minmax(0, ${c.split}fr) 2px minmax(0, ${100 - c.split}fr)`;
    }
    const terminals = c.panes.map((_, i) => {
      if (i) element(consoleArea, 'wt-divider shell-divider');
      const pane = element(consoleArea, `shell-pane ${i ? 'right' : 'left'}`);
      if (i === c.focus) pane.classList.add('focused');
      const tty = element(pane, 'shell-tty');
      if (!modern && framed) element(pane, 'shell-scroll');
      return tty;
    });
    const warnings = await renderTerminalPanes(terminals, c, {
      app: modern ? 'Windows Terminal' : ps ? 'Windows PowerShell' : 'Command Prompt',
      minRows: !framed ? 1 : ise ? 7 : 12,
      cursor: modern || ise ? 'bar' : 'underline',
      fonts: (modern ? '"Cascadia Mono", "Cascadia Code", ' : '') + 'Consolas, "Sarasa Mono SC", "NSimSun", monospace',
      colors: {...(modern ? campbell : classic), background, foreground, cursor: foreground, cursorAccent: background}
    });
    if (warnings.length) consoleArea.classList.add('scrolled');
    return warnings;
  };

  window.renderWindowsTerminal = c => renderShellConsole(workspace(c, c.app), c);
})();
