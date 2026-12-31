"use strict";

(() => {
  const {element: el, translator, toolbar, treeEntry, tabs} = SnippetUI;
  const icon = mysqlIcon;

  function tools(parent, name, keys) {
    return toolbar(el(parent, name), 'wb', keys, (slot, key) => {
      slot.classList.add(key === 'bolt' ? 'execute' : `tool-${key}`);
      icon(slot, key, name === 'main-tools' ? 19 : 16);
    });
  }

  function header(host, c, t) {
    const strip = el(host, 'connections');
    icon(strip, 'home', 19);
    const tab = el(strip, 'connection');
    el(tab, 'clip', c.connection);
    icon(tab, 'close', 10);
    const menu = el(host, 'menu');
    for (const label of t('文件 编辑 视图 查询 数据库 服务器 工具 脚本 帮助',
      'File Edit View Query Database Server Tools Scripting Help').split(' ')) el(menu, '', label);
    const bar = tools(host, 'main-tools', 'new-sql open | info | new-db new-table new-view new-procedure new-function | search');
    for (const key of ['left','bottom','right']) icon(bar,key,20);
  }

  function sidebar(parent, c, t) {
    const nav = el(parent, 'navigator');
    el(nav, 'pane-title', t('导航器', 'Navigator'));
    const title = el(nav, 'schema-label', t('架构', 'SCHEMAS'));
    icon(title,'refresh',15);
    const filter = el(nav, 'filter');
    icon(filter, 'search', 14); el(filter, 'clip', t('筛选对象', 'Filter objects'));
    const tree = el(nav, 'schema-tree');
    function item(depth, key, title, open, style = '') {
      const node = treeEntry(tree, 'schema', depth, open, style);
      icon(node, key, 15); el(node, 'clip', title);
    }
    if (c.database) {
      item(0, 'db', c.database, true, 'database');
      item(1, 'table', t('表','Tables'), !!c.tables.length);
      for (const name of c.tables) item(2, 'table', name, false);
      item(1, 'view', t('视图','Views'), false);
      item(1, 'procedure', t('存储过程','Stored Procedures'), false);
      item(1, 'function', t('函数','Functions'), false);
    }
    if (c.panel !== 'disconnected' && c.database !== 'sys') item(0, 'db', 'sys', false);
    tabs(nav, 'lower', [t('管理','Administration'), t('架构','Schemas')], 1);
    el(nav, 'pane-title', t('信息', 'Information'));
    const info = el(nav, 'info');
    if (c.database) {
      el(info, '', t('架构: ', 'Schema: '), 'b'); el(info, '', c.database, 'span');
    } else el(info,'',t('未选择对象', 'No object selected'));
    tabs(nav, 'lower', [t('对象信息','Object Info'), t('会话','Session')]);
  }

  function query(parent, c, t) {
    if (c.frame !== 'none') {
      const row = el(parent, 'tabs');
      c.tabs.forEach((name,i) => {
        const tab = el(row, `query-tab${i+1 === c.activeTab ? ' active' : ''}`);
        icon(tab, 'sql', 16); el(tab, 'clip', name); icon(tab, 'close', 10);
      });
      const bar = tools(parent, 'editor-tools', 'open save | bolt single plan stop | check undo |');
      const limit = el(bar, 'limit', t('限制 1000 行', 'Limit to 1000 rows'));
      icon(limit, 'down', 12);
      tools(bar, 'format-tools', '| wrap text | search');
    }
    const editor = el(parent, 'editor');
    c.code.forEach((spans, index) => {
      const row = el(editor, 'line');
      el(row, 'number', String(index + 1));
      el(row, 'gutter');
      row.append(editorLine(spans, 'sql-code'));
    });
    el(editor, 'scrollbar');
  }

  function results(parent, c, t) {
    const section = el(parent, 'results');
    if (c.transcript) {
      if (c.frame !== 'none') el(section, 'result-toolbar', t('文本输出','Text Output'));
      el(section, 'console ascii-table', c.transcript, 'pre');
      return;
    }
    const {headers,rows,numeric,selected} = c.result;
    if (c.frame !== 'none') {
      const bar = el(section, 'result-toolbar');
      el(bar, '', t('结果网格', 'Result Grid'), 'b'); icon(bar,'refresh');
      el(bar, 'filter-label', t('筛选行:', 'Filter Rows:')); el(bar, 'filter-box');
      el(bar, '', t('导出/导入:', 'Export/Import:')); icon(bar,'export'); icon(bar,'import');
      el(bar, 'wrap-label', t('折行:', 'Wrap Cell Content:')); icon(bar,'wrap');
    }
    const body = el(section, 'result-body');
    const area = el(body, 'grid-area');
    const grid = el(area, 'result-grid', null, 'table');
    const heading = el(grid, '', null, 'tr');
    el(heading, 'indicator', '', 'th');
    for (const name of headers) el(heading, '', name, 'th');
    rows.forEach((record, i) => {
      const row = el(grid, '', null, 'tr');
      const current = (selected?.[0] || 1) === i+1;
      el(row, `indicator${current ? ' current' : ''}`, null, 'td');
      record.forEach((value,j) => {
        const cell = el(row, numeric[j] ? 'numeric' : '', value, 'td');
        if (value === null) el(cell, 'null', 'NULL', 'span');
        if (current && selected?.[1] === j+1) cell.classList.add('selected-cell');
      });
    });
    if (c.frame !== 'none') {
      const rail = el(body, 'result-rail');
      for (const [key, name] of [['grid', t('结果网格','Result Grid')], ['edit', t('表单编辑器','Form Editor')],
        ['text', t('字段类型','Field Types')], ['plan', t('执行计划','Execution Plan')]]) {
        const item = el(rail, 'rail-item'); icon(item, key, 17); el(item, '', name);
      }
      const foot = el(section, 'result-foot');
      el(foot, 'result-tab', t('结果 1', 'Result 1')); icon(foot, 'close', 9);
      el(foot, 'readonly', t('只读', 'Read Only'));
    }
    const selectedCell = grid.querySelector('.selected-cell');
    if (selectedCell && selectedCell.offsetLeft + selectedCell.offsetWidth > area.clientWidth) {
      area.scrollLeft = selectedCell.offsetLeft + selectedCell.offsetWidth - area.clientWidth;
    }
  }

  function output(parent, c, t) {
    const pane = el(parent, 'output');
    const heading = el(pane, 'pane-title', t('输出','Output'));
    const choice = el(heading, 'limit', t('操作输出','Action Output')); icon(choice, 'down', 12);
    const columns = el(pane, 'output-row headings');
    for (const title of ['', '#', t('时间','Time'), t('操作','Action'), t('消息','Message'),
      t('耗时 / 获取','Duration / Fetch')]) el(columns, '', title);
    const failed = c.panel === 'error' || c.panel === 'disconnected';
    const count = c.result?.rows.length;
    const message = c.message || (failed ? c.transcript : '') || (c.result ?
      t(`返回 ${count} 行`, `${count} row${count===1 ? '' : 's'} returned`) : '');
    if (message) {
      const row = el(pane, 'output-row' + (failed ? ' error' : ''));
      icon(el(row), failed ? 'fail' : c.result ? 'check' : 'info', 14);
      for (const value of ['1',c.time,c.action,message,c.duration]) el(row,'clip',value);
    }
  }

  window.renderWorkbench = async (host, c) => {
    const t = translator(c);
    const mono = await sessionFont(c.font, 'Consolas, "Sarasa Mono SC", Menlo, monospace', 'MySQL');
    host.style.setProperty('--code-font', mono);
    host.style.setProperty('--code-size', `${c.fontSize}px`);
    host.style.setProperty('--code-height', `${Math.ceil(c.fontSize*1.32) + c.lineGap}px`);
    host.style.tabSize = c.tabSize;
    if (c.frame === 'workspace') header(host,c,t);
    const split = el(host, 'split');
    if (c.frame === 'workspace') sidebar(split,c,t);
    const main = el(split, 'query');
    if (c.action || !c.transcript || c.frame === 'workspace') query(main,c,t);
    if (c.result || c.transcript) results(main,c,t);
    if (c.frame === 'workspace' || c.message) output(main,c,t);
    if (c.frame !== 'none') {
      const status = {ready:t('就绪','Ready'), error:t('错误','Error'),
        disconnected:t('已断开连接','Not connected'), continuation:t('等待输入','Waiting for input')};
      const bar = el(host, 'status' + (c.panel === 'error' ? ' error' : ''));
      el(bar, '', status[c.panel]); el(bar, 'editor-state', t('插入', 'INS'));
    }
  };
})();
