"use strict";

(() => {
  const {element, tabs} = SnippetUI;
  const {render, icons, icon, tools, combo, title, tree, editor, output, currentIssue} = NativeIDE;
  const menus = ['File', 'Edit', 'View', 'Project', 'Flash', 'Debug', 'Peripherals', 'Tools', 'SVCS', 'Window', 'Help'];

  Object.assign(icons, {
    project({path, line}) {
      path('M1 2h14v12H1Z', '#fff', '#2f4971');
      line('M1 3h14', '#1f6da0', 2.5);
      line('M3 5v5h3m-3-4h4', '#494e61');
      path('M7 5h6v3H7Zm-1 4h6v3H6Z', '#f9cb46', '#936e13');
    },
    target({path, line}) {
      line('M2 1v12h5M2 4h5', '#3b454e');
      path('M5 1.5h8v5H5Z', '#5f9bdf', '#224678');
      path('M5 9.5h8v5H5Z', '#fbcc56', '#9a6919');
    },
    translate(d) {
      icons.source(d);
      d.path('M1 9h4V6l5 4.5-5 4.5v-3H1Z', '#ffe213', '#695122');
    },
    build(d) {
      icons.target(d);
      d.path('M0 6h6V3l5 5-5 5v-3H0Z', '#ffe213', '#73551b');
    },
    rebuild(d) {
      icons.build(d);
      d.line('M12 1v7M8 4h8m-7-3 6 6m0-6-6 6', '#e72e18', 1.4);
    },
    wand({path, line}) {
      path('M1 13 10 4l2 2-9 9Z', '#314c6c', '#061c4a');
      line('M8 7l2 2', '#eee');
      line('M12 0v4m4 0h-3m-4-3 2 2m2 3 2 2m0-7-2 2', '#d77e00', 1.5);
    },
    packs({path, line}) {
      path('M5 3 9 1l4 2v5l-4 2-4-2Z', '#68a6e7', '#195d9a');
      path('M1 8 5 6l4 2v5l-4 2-4-2Z', '#f4bc39', '#885f16');
      path('M8 8l4-2 3.5 2v5L12 15l-4-2Z', '#72ba59', '#286f27');
      line('M1 8l4 2v5m0-5 4-2 3 2v5m0-5 3-2', '#fff');
    },
    load({line, path}) {
      path('M1 10h14v4H1Z', '#616b7e', '#273240');
      line('M2 15h1m2 0h1m2 0h1m2 0h1m2 0h1', '#222', 1.6);
      path('M6 1h4v5h3l-5 5-5-5h3Z', '#4c9efd', '#173aa0');
    },
    debug({path, dot, line}) {
      path('M2 2h12v9H2Z', '#f8f6d8', '#355385');
      line('M3 4h10M3 6h6', '#5796d8');
      dot(10, 9, 4, '#c1ecff', '#2a4662', 1.4);
      line('M13 12l3 3', '#263849', 2.7);
      path('M0 8h4V5l5 5-5 5v-3H0Z', '#ff2913', '#a0160d');
    },
    reset({line, path}) {
      path('M2 2h12v12H2Z', '#f9f9f9', '#7a8590');
      line('M5 12V4h4c3 0 3 4 0 4H5m3 0 3 4', '#e10013', 1.5);
    },
    into({line, path}) {
      line('M1 3h4m5 0h5M1 8h4m5 0h5M1 13h14', '#293542', 1.3);
      path('M7 1h2v6h2l-3 4-3-4h2Z', '#2587d9', '#123a72');
    },
    over({line, path}) {
      line('M2 13h12M5 9h5', '#293542', 1.4);
      line('M2 9Q4-3 13 6', '#1d65b0', 2);
      path('M9 7l6-4v6Z', '#1d65b0');
    },
    out({line, path}) {
      line('M1 3h4m5 0h5M1 8h4m5 0h5M1 13h14', '#293542', 1.3);
      path('M7 11h2V5h2L8 1 5 5h2Z', '#2587d9', '#123a72');
    },
    watch({path, dot}) {
      path('M1 8q7-10 14 0Q8 18 1 8Z', '#fff', '#1a4155');
      dot(8, 8, 3.4, '#3ca6da', '#135984');
      dot(8, 8, 1.5, '#14243e');
    },
    memory({path, line}) {
      line('M3 2v12m3-12v12m4-12v12m3-12v12', '#5e6877', 1.6);
      path('M1 4h14v8H1Z', '#444c58', '#171a22');
      line('M3 7h2m1 0h2m1 0h2m1 0h1M3 9h3m1 0h5', '#c9dbe7');
    },
    scope({path, line}) {
      path('M1 2h14v12H1Z', '#182741', '#404146');
      line('M2 10h3V5h5v5h4', '#66ff34', 1.4);
    },
    symbol({path, line}) {
      path('M2 6 8 3l6 3v6l-6 3-6-3Z', '#86c9ed', '#3d668f');
      line('M2 6l6 3 6-3M8 9v6', '#366890');
    },
  });

  function toolbar(host, c) {
    const bar = element(host, 'toolbar');
    const debug = ['debug', 'registers', 'watch', 'memory'].includes(c.view);
    if (c.frame === 'workspace') {
      tools(bar, `file open save saveAll | cut copy paste | undo -redo | find files | ${debug ? '+' : ''}debug breakpoint | print`);
    }
    const build = tools(bar, 'translate build rebuild -stop | load');
    element(build, 'load-label', 'LOAD');
    combo(build, c.runName);
    tools(build, 'wand | project packs');
    if (debug) tools(bar, 'reset run -stop | into over out | breakpoint | watch memory scope');
  }

  function project(parent, c) {
    const pane = element(parent, 'project');
    title(pane, 'Project');
    const root = {name: `Project: ${c.project}`, depth: 0, folder: true, icon: 'project'};
    const target = {name: c.runName, depth: 1, folder: true, icon: 'target'};
    const records = c.tree.map(item => ({...item, depth: item.depth + 1}));
    tree(pane, [root, target, ...records]);
    tabs(pane, 'dock', ['Project', 'Books', 'Functions']);
  }

  function bindings(pane, records, watch) {
    const table = element(pane, 'bindings');
    const head = element(table, 'binding-head');
    element(head, 'name', watch ? 'Expression' : 'Name');
    element(head, 'value', 'Value');
    if (!watch) element(table, 'register-group', 'Registers');
    for (const record of records) {
      const row = element(table, 'binding-row');
      const name = element(row, 'name');
      if (watch) icon(name, 'symbol');
      element(name, 'binding-name', record.name);
      element(row, 'value', record.value);
    }
    if (watch) element(table, 'new-expression', '<Enter expression>');
  }

  function memory(pane, c) {
    if (c.frame !== 'none') {
      const bar = element(pane, 'address-bar');
      element(bar, 'prompt', 'Address:');
      combo(bar, c.memory[0]?.address || '');
      element(bar, 'periodic', 'Periodic Window Update');
    }
    const dump = element(pane, 'dump');
    let count = 1;
    for (const item of c.memory) {
      count = Math.max(count, item.bytes.length);
      const row = element(dump, 'memory-row');
      element(row, 'address', item.address);
      element(row, 'bytes', item.bytes.join(' '));
      element(row, 'ascii', item.ascii);
    }
    dump.style.setProperty('--count', count);
  }

  const windows = {
    registers: ['Registers'],
    watch: ['Watch 1', 'Watch 2', 'Call Stack + Locals'],
    memory: ['Memory 1', 'Memory 2', 'Memory 3', 'Memory 4'],
  };

  function debugPane(parent, c, key) {
    const pane = element(parent, `debug-pane ${key}`);
    const labels = windows[key];
    if (c.frame !== 'none') title(pane, labels[0]);
    if (key === 'memory') memory(pane, c);
    else bindings(pane, key === 'watch' ? c.variables : c.registers, key === 'watch');
    if (c.frame !== 'none' && labels.length > 1) tabs(pane, 'dock', labels);
  }

  function layout(host, c) {
    const full = c.frame === 'workspace';
    const debug = c.view === 'debug';
    if (c.frame !== 'none') toolbar(host, c);
    const body = element(host, 'workbench');
    const top = element(body, 'top');
    if (full || debug) {
      const side = element(top, 'side');
      if (full) project(side, c);
      if (debug) debugPane(side, c, 'registers');
    }
    const issue = currentIssue(c);
    if (c.code) {
      const pane = editor(top, c, debug || issue ? 'arrow' : null);
      if (issue) pane.dataset.severity = issue.severity;
    }
    if (c.view in windows) debugPane(c.code ? body : top, c, c.view);
    if (debug) {
      const bottom = element(body, 'debug-windows');
      debugPane(bottom, c, 'watch');
      debugPane(bottom, c, 'memory');
    }
    if (c.console && (!debug || c.console.some(row => row.some(span => span.text)))) {
      const pane = element(c.code || debug ? body : top, 'tool-window');
      if (c.frame !== 'none') title(pane, debug ? 'Command' : 'Build Output');
      output(pane, c);
      if (c.frame !== 'none') tabs(pane, 'dock', debug ? ['Command', 'Serial #1'] : ['Build Output', 'Find in Files']);
    }
    if (full) {
      const bar = element(host, 'status-bar');
      element(bar, 'label spacer', c.code ? c.tabs[c.activeTab - 1] : c.project);
      if (c.code) {
        element(bar, 'position', `Ln ${c.currentLine || 1}, Col ${issue?.column || 1}`);
        element(bar, 'mode', 'INS');
      }
      element(bar, 'label', c.runName);
    }
  }

  window.renderKeil = c => render(c, 'keil', 'Consolas, "Sarasa Mono SC", "Courier New", monospace', menus, layout);
})();
