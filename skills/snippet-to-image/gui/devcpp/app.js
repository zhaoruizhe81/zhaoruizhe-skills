"use strict";

(() => {
  const {element, tabs} = SnippetUI;
  const {render, icons, icon, tools, combo, tree, editor, output, currentIssue} = NativeIDE;
  const menus = ['文件(F)', '编辑(E)', '搜索(S)', '视图(V)', '项目(P)', '执行(X)', '工具(T)', 'AStyle(A)', '窗口(W)', '帮助(H)'];

  Object.assign(icons, {
    project({path, line}) {
      path('M1 2h14v12H1Z', '#fff', '#304c8b');
      line('M1 4h14', '#237ed5', 3);
      path('M3 7h5v5H3Z', '#f8bd28', '#a56700');
      line('M9 8h5m-5 2h4m-4 2h5', '#357827');
    },
    add(d) {
      icons.file(d);
      d.line('M7 11h9m-4.5-4.5v9', '#238929', 3);
    },
    remove(d) {
      icons.file(d);
      d.line('M7 11h9', '#cb1e1e', 3);
    },
    compile({path, line}) {
      path('M2 2h12v12H2Z', '#fff', '#416d9b');
      line('M3 4h10', '#4e97e5', 2);
      line('M1 9l4 4L14 3', '#245523', 3.5);
      line('M1 9l4 4L14 3', '#54bd28', 2);
    },
    execute(d) {
      icons.project(d);
      d.path('M7 6l8 5-8 4Z', '#4dbf28', '#19621e');
    },
    rebuild({path}) {
      path('M1 8A7 7 0 0 1 12 3l2-2v6H8l2-2Q5 3 1 8Z', '#529ee6', '#235e9d');
      path('M15 8A7 7 0 0 1 4 13l-2 2V9h6l-2 2q5 2 9-3Z', '#8ac845', '#397421');
    },
    debug({line, dot, path}) {
      line('M4 8H1m14 0h-3M5 5 2 2m9 3 3-3M5 11l-3 3m9-3 3 3', '#191919', 1.5);
      dot(8, 4, 3, '#333');
      path('M3 8q1-5 5-4 5 0 5 5 0 5-5 5T3 8Z', '#e84125', '#7d1105');
      line('M8 4v10M5 8h1m4 2h1', '#1f1914', 1.5);
    },
    terminal({path, line}) {
      path('M1 2.5h14v11H1Z', '#181818', '#6a6a6a');
      line('M1 4h14', '#b1cced', 2);
      line('M3 6l3 2-3 2m4 1h4', 'white');
    },
    error({line, dot}) {
      dot(8, 8, 6.5, '#e93621', '#a40e01');
      line('M5 5l6 6m0-6-6 6', '#fff', 2);
    },
    warning({line, path}) {
      path('M8 1 15 14H1Z', '#ffdc44', '#b77802');
      line('M8 5v5m0 1v1.5', '#382e14', 1.8);
    },
    info({line, dot}) {
      dot(8, 8, 6.5, '#418bce', '#285b9b');
      line('M8 4v1.5m0 1.5v5', 'white', 2);
    },
  });

  function toolbar(host, c) {
    const bar = element(host, 'toolbar');
    if (c.frame === 'workspace') {
      const row = tools(bar, 'file open save saveAll | print | cut copy paste | undo -redo | find files | project add remove');
      combo(row, 'TDM-GCC 4.9.2 64-bit Release');
    }
    const actions = tools(bar, 'compile run execute rebuild | debug -stop | breakpoint | terminal');
    if (c.code) combo(actions, c.tabs[c.activeTab - 1]);
  }

  function project(parent, c) {
    const pane = element(parent, 'project');
    const bar = element(pane, 'manager');
    tabs(bar, 'manager', ['项目', '类', '调试']);
    icon(bar, 'close');
    tree(pane, [{name: c.project, icon: 'project', depth: 0, folder: true}, ...c.tree]);
  }

  function diagnosticTable(parent, c) {
    const table = element(parent, 'diagnostics');
    const header = element(table, 'diagnostic-head');
    for (const label of ['行', '列', '文件', '信息']) element(header, 'field', label);
    const selected = currentIssue(c);
    for (const item of c.diagnostics) {
      const row = element(table, 'diagnostic-row');
      row.dataset.severity = item.severity;
      if (item.line != null) row.dataset.line = item.line;
      if (item === selected) row.classList.add('selected');
      const line = element(row, 'field location');
      icon(line, item.severity);
      element(line, 'line', item.line);
      element(row, 'field column', item.column);
      element(row, 'field filename', item.file);
      element(row, 'field message', item.message);
    }
  }

  function results(parent, c) {
    const pane = element(parent, 'tool-window');
    if (c.view === 'run') {
      if (c.frame !== 'none') {
        const bar = element(pane, 'run-tab');
        icon(bar, 'terminal');
        element(bar, 'label', c.runName);
        icon(bar, 'close');
      }
    } else {
      const issues = c.diagnostics.length;
      if (c.frame !== 'none') {
        tabs(pane, 'build', [issues ? `编译器 (${issues})` : '编译器', '资源', '编译日志', '调试', '查找结果', 'TODO'], issues ? 0 : 2);
      }
      if (issues) {
        diagnosticTable(pane, c);
        if (c.console && c.frame !== 'none') element(pane, 'log-header', '编译日志');
      }
    }
    if (c.console) output(pane, c);
  }

  function layout(host, c) {
    const full = c.frame === 'workspace';
    if (c.frame !== 'none') toolbar(host, c);
    const content = element(host, 'workbench');
    if (full) project(content, c);
    const issue = currentIssue(c);
    if (c.code) {
      const pane = editor(content, c, issue?.severity);
      if (issue) pane.dataset.severity = issue.severity;
    }
    if (c.view !== 'editor') results(content, c);
    if (full) {
      const bar = element(host, 'status-bar');
      if (c.code) {
        element(bar, 'position', `行 ${c.currentLine || 1}，列 ${issue?.column || 1}`);
        element(bar, 'count', `共 ${c.code.length} 行`);
        element(bar, 'mode', '插入');
        element(bar, 'label spacer', c.tabs[c.activeTab - 1]);
      } else element(bar, 'label spacer', c.project);
    }
  }

  window.renderDevCpp = c => render(c, 'devcpp', 'Consolas, "Sarasa Mono SC", "Courier New", monospace', menus, layout);
})();
