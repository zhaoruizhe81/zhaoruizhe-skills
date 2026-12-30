(() => {
  'use strict';

  // Layout references: Learn /ssms/f1-help/database-engine-query-editor-sql-server-management-studio,
  // SQLShack's SSMS 18.4 overview (2020) and Petri's SSMS 19.1 tutorial (2023).
  const sqlView = c => ['query', 'result', 'messages', 'plan'].includes(c.view) ||
    (c.view === 'data' && c.panel === 'select');

  function menu(host, c) {
    const bar = se(host, 'ssms-menu');
    const entry = (zh, en) => se(bar, 'ssms-menu-item', tr(c, zh, en));
    entry('文件(F)', 'File');
    entry('编辑(E)', 'Edit');
    entry('视图(V)', 'View');
    if (sqlView(c)) entry('查询(Q)', 'Query');
    entry('项目(P)', 'Project');
    if (c.view === 'data' && c.panel === 'edit') entry('查询设计器(D)', 'Query Designer');
    if (c.view === 'designer') entry('表设计器(T)', 'Table Designer');
    if (c.view === 'diagram') entry('数据库关系图(D)', 'Database Diagram');
    entry('工具(T)', 'Tools');
    entry('窗口(W)', 'Window');
    entry('帮助(H)', 'Help');
  }

  function button(bar, kind, label = '', state = '') {
    const item = se(bar, `ssms-tool ${state}`);
    si(item, kind);
    if (label) se(item, 'tool-caption', label);
    return item;
  }

  function tools(bar, kinds) {
    for (const kind of kinds.split(' ')) {
      if (kind === '|') se(bar, 'ssms-separator');
      else if (kind === '>') se(bar, 'ssms-drop');
      else if (kind.startsWith('-')) button(bar, kind.slice(1), '', 'disabled');
      else button(bar, kind);
    }
  }

  function toolbar(host, c, session) {
    const bars = se(host, 'ssms-tools');
    const newQuery = bar => button(bar, 'newQuery', tr(c, '新建查询', 'New Query'), 'new-query-button');
    if (!session) {
      const standard = se(bars, 'ssms-tool-row standard-tools');
      se(standard, 'ssms-grip');
      tools(standard, 'back > -forward | new > -new > open save saveAll |');
      newQuery(standard);
      tools(standard, 'newQuery mdx dmx xmla dax | cut copy paste | undo > -redo > | monitor | search');
      se(se(standard, 'ssms-combo ssms-search'), 'ssms-drop');
      tools(standard, '| property toolbox command >');
      se(standard, 'ssms-overflow');
      const extra = se(standard, 'ssms-extra-tools');
      se(extra, 'ssms-grip');
      if (c.view === 'designer' || c.view === 'diagram') {
        button(extra, 'key', '', c.view === 'designer' ? 'pressed' : '');
        tools(extra, '| add table view -remove script');
      } else {
        tools(extra, 'comment uncomment | outdent indent | bookmark -back -forward');
      }
      se(extra, 'ssms-overflow');
    }

    const sql = se(bars, 'ssms-tool-row sql-tools');
    se(sql, 'ssms-grip');
    if (session) {
      newQuery(sql);
      se(sql, 'ssms-separator');
    }
    const enabled = sqlView(c) && c.connected !== false;
    if (!sqlView(c)) sql.classList.add('tools-unavailable');
    tools(sql, enabled ? '-plug change |' : 'plug -change |');
    const combo = se(sql, `ssms-combo database-selector${enabled ? '' : ' disabled'}`);
    se(combo, 'ssms-combo-text', sqlView(c) ? c.database : '');
    se(combo, 'ssms-drop');
    se(sql, 'ssms-separator');
    button(sql, 'execute', tr(c, '执行', 'Execute'), `execute-button${enabled ? '' : ' disabled'}`);
    button(sql, 'stop', '', 'stop-button disabled');
    tools(sql, 'parse estimate pane');
    button(sql, 'split', '', 'pressed');
    tools(sql, '| plan');
    button(sql, 'actualPlan', '', c.view === 'plan' ? 'pressed' : '');
    tools(sql, 'stats | text');
    button(sql, 'grid', '', 'pressed');
    tools(sql, 'file | comment uncomment | outdent indent | parameter');
    se(sql, 'ssms-overflow');
  }

  function objectNodes(c) {
    const t = (zh, en) => tr(c, zh, en);
    const norm = name => String(name || '').toLowerCase();
    const expanded = new Set((c.expanded || []).map(norm));
    const is = name => !!c.selected && name === c.selected;
    const open = name => expanded.has(norm(name));
    const leaf = (kind, label, id = label) => ({kind, label, selected: is(id) || is(label)});
    const branch = (kind, id, label, children = [], show = false) => ({
      kind, label, children, selected: kind !== 'folder' && is(id),
      expanded: children.length > 0 && (show || open(id) || open(label) ||
        children.some(child => child.selected || child.expanded)),
    });
    const folder = (zh, en, children, id = en, show) => branch('folder', id, t(zh, en), children, show);
    const entries = (kind, names) => (names || []).map(name => leaf(kind, name));

    function table({name, columns = [], triggers = []}) {
      const fields = columns.map(col => {
        const parts = [col.primary && 'PK', col.foreign && 'FK', col.type,
          col.nullable ? t('允许 Null 值', 'null') : t('不为 Null', 'not null')];
        const kind = col.primary ? 'key' : col.foreign ? 'foreign' : 'column';
        return leaf(kind, `${col.name} (${parts.filter(Boolean).join(', ')})`, `${name}.${col.name}`);
      });
      return branch('table', name, name, [
        folder('列', 'Columns', fields, `${name}.columns`, open(name) || open('columns')),
        folder('键', 'Keys'), folder('约束', 'Constraints'),
        folder('触发器', 'Triggers', entries('trigger', triggers), `${name}.triggers`, open(name) || open('triggers')),
        folder('索引', 'Indexes'), folder('统计信息', 'Statistics'),
      ]);
    }

    const server = c.connection || '';
    if (c.connected === false) return [leaf('offline', `${server} (${t('已断开连接', 'Disconnected')})`, server)];
    const major = parseInt(c.serverVersion, 10);
    const tables = [folder('系统表', 'System Tables'), folder('文件表', 'FileTables'), folder('外部表', 'External Tables')];
    if (Number.isNaN(major) || major >= 14) tables.push(folder('图形表', 'Graph Tables'));
    tables.push(...(c.tables || []).map(table));
    const active = [
      folder('数据库关系图', 'Database Diagrams'),
      folder('表', 'Tables', tables, 'tables', true),
      folder('视图', 'Views', [folder('系统视图', 'System Views'), ...entries('view', c.views)]),
      folder('外部资源', 'External Resources'), folder('同义词', 'Synonyms'),
      folder('可编程性', 'Programmability', [
        folder('存储过程', 'Stored Procedures', [
          folder('系统存储过程', 'System Stored Procedures'), ...entries('procedure', c.procedures),
        ], 'procedures'),
        folder('函数', 'Functions', [folder('系统函数', 'System Functions'), ...entries('function', c.functions)]),
        folder('数据库触发器', 'Database Triggers'), folder('程序集', 'Assemblies'), folder('类型', 'Types'),
        folder('规则', 'Rules'), folder('默认值', 'Defaults'), folder('序列', 'Sequences'),
      ]),
      folder('Service Broker', 'Service Broker'), folder('存储', 'Storage'),
      folder('安全性', 'Security', [
        folder('用户', 'Users', entries('user', c.users), 'users', open('security')),
        folder('角色', 'Roles'), folder('架构', 'Schemas'), folder('非对称密钥', 'Asymmetric Keys'),
        folder('证书', 'Certificates'), folder('对称密钥', 'Symmetric Keys'),
      ], 'databaseSecurity', open('security')),
    ];
    const system = ['master', 'model', 'msdb', 'tempdb'];
    const names = new Set(c.databases || []);
    if (c.database) names.add(c.database);
    const systemDatabases = [], databases = [];
    for (const name of names) {
      const items = system.includes(norm(name)) ? systemDatabases : databases;
      items.push(branch('database', name, name, name === c.database ? active : []));
    }
    const children = [
      folder('数据库', 'Databases', [
        folder('系统数据库', 'System Databases', systemDatabases, 'system'),
        folder('数据库快照', 'Database Snapshots'), ...databases,
      ], 'databases', true),
      folder('安全性', 'Security', [
        folder('登录名', 'Logins', entries('user', c.logins), 'logins', open('security')),
        folder('服务器角色', 'Server Roles'), folder('凭据', 'Credentials'),
        folder('加密提供程序', 'Cryptographic Providers'), folder('审核', 'Audits'),
        folder('服务器审核规范', 'Server Audit Specifications'),
      ], 'security'),
      folder('服务器对象', 'Server Objects'), folder('复制', 'Replication'),
    ];
    // Microsoft Learn, release-notes-19: SSMS 19 hides PolyBase on SQL Server 2022.
    if (major >= 13 && !(major === 16 && c.version === '19')) children.push(folder('PolyBase', 'PolyBase'));
    const express = /\\SQLEXPRESS\d*$/i.test(server);
    if (!express) children.push(folder('Always On 高可用性', 'Always On High Availability'));
    children.push(folder('管理', 'Management'));
    if (!express) {
      children.push(folder('Integration Services 目录', 'Integration Services Catalogs'),
        branch('agent', 'agent', t('SQL Server 代理', 'SQL Server Agent')));
    }
    children.push(branch('profiler', 'profiler', t('XEvent 探查器', 'XEvent Profiler')));
    const detail = [`SQL Server ${c.serverVersion || ''}`.trim(), c.login].filter(Boolean).join(' - ');
    return [branch('server', server, `${server} (${detail})`, children, true)];
  }

  function drawTree(panel, c) {
    const tree = se(panel, 'object-tree');
    const rows = se(tree, 'ssms-branches');
    let selection = null;
    function draw(node, depth) {
      const row = se(rows, 'object-node');
      row.style.setProperty('--depth', depth);
      if (node.children) se(row, `ssms-toggle${node.expanded ? ' expanded' : ''}`);
      si(row, node.kind);
      se(row, 'object-name', node.label);
      if (!selection && node.selected) selection = row;
      if (node.expanded) node.children.forEach(item => draw(item, depth + 1));
    }
    objectNodes(c).forEach(node => draw(node, 0));
    if (!c.selected && c.view === 'explorer') selection = rows.firstElementChild;
    if (selection) selection.classList.add('selected');

    // Chromium can suppress native scroll bars in headless captures. Reserve the
    // same inset for the rows, thumb and visible region used by capture.js.
    const vertical = se(se(panel, 'ssms-scroll vertical'), 'ssms-thumb');
    const horizontal = se(se(panel, 'ssms-scroll horizontal'), 'ssms-thumb');
    function fit() {
      const height = rows.offsetHeight, width = rows.offsetWidth;
      const viewHeight = panel.clientHeight - tree.offsetTop;
      const viewWidth = panel.clientWidth;
      const x = width > viewWidth;
      const y = height > viewHeight - (x ? 16 : 0);
      panel.classList.toggle('scroll-x', x || width > viewWidth - (y ? 16 : 0));
      panel.classList.toggle('scroll-y', y);
      const h = tree.clientHeight, w = tree.clientWidth;
      if (selection) {
        const {offsetTop: top, offsetLeft: left, offsetHeight: row, offsetWidth: span} = selection;
        tree.scrollTop = top + row <= h ? 0 : Math.ceil((top - h / 2) / row) * row;
        // Keep the full label ahead of the expand box when only one will fit.
        tree.scrollLeft = Math.max(0, span <= w ? Math.min(left, left + span + 2 - w) : left - 18);
      }
      function thumb(node, size, full, start, axis, edge) {
        const track = size - 32;
        const length = Math.max(18, Math.floor(track * size / full));
        node.style[axis] = `${length}px`;
        node.style[edge] = `${16 + Math.round((track - length) * start / (full - size))}px`;
      }
      if (y) thumb(vertical, h, height, tree.scrollTop, 'height', 'top');
      if (width > w) thumb(horizontal, w, width, tree.scrollLeft, 'width', 'left');
    }
    fit();
    // The caller mounts the editor or diagram after the shell has been built.
    new ResizeObserver(fit).observe(panel);
  }

  function explorer(host, c) {
    const standalone = c.view === 'explorer';
    const panel = se(host, `object-explorer${standalone ? ' standalone' : ''}`);
    if (c.frame !== 'none') {
      const header = se(panel, 'object-header');
      se(header, 'object-title', tr(c, '对象资源管理器', 'Object Explorer'));
      se(header, 'ssms-drop');
      si(header, 'pin', 14);
      si(header, 'close', 14);
      const bar = se(panel, 'object-tools');
      se(bar, 'object-connect', tr(c, '连接', 'Connect'));
      tools(bar, c.connected === false ? '> plug -disconnect -stop -filter -refresh -activity' :
        '> plug disconnect -stop -filter refresh activity');
    }
    drawTree(panel, c);
  }

  function documents(host, c) {
    const tabs = se(host, 'document-tabs');
    const list = se(tabs, 'document-list');
    const names = c.tabs?.length ? c.tabs : [sqlView(c) ? 'SQLQuery1.sql' : c.selected || c.database];
    const active = Math.max(1, Math.min(names.length, c.activeTab || 1));
    for (const [index, name] of names.entries()) {
      const tab = se(list, 'document-tab');
      se(tab, 'document-name', name);
      if (/\.sql\*?$/i.test(name)) {
        const server = [c.connection, c.database].filter(Boolean).join('.');
        const origin = c.connected === false ? tr(c, '未连接', 'not connected') :
          `${server}${c.login ? ` (${c.login})` : ''}`;
        if (origin) se(tab, 'document-origin', ` - ${origin.length > 18 ? `${origin.slice(0, 3)}...${origin.slice(-12)}` : origin}`);
      }
      if (index + 1 === active) {
        tab.classList.add('active');
        si(tab, 'pinSide', 14);
        si(tab, 'close', 14);
      }
    }
    se(tabs, 'ssms-drop');
    const current = list.children[active - 1];
    list.scrollLeft = Math.max(0, current.offsetLeft + current.offsetWidth - list.clientWidth);
  }

  function status(host, c) {
    const bar = se(host, 'ssms-status');
    si(bar, 'ready');
    se(bar, 'ssms-ready', tr(c, '就绪', 'Ready'));
    if (sqlView(c)) {
      const caret = se(bar, 'ssms-caret');
      se(caret, 'ssms-ln', tr(c, '行 ', 'Ln ') + (c.currentLine || 1));
      se(caret, 'ssms-col', tr(c, '列 1', 'Col 1'));
      se(caret, 'ssms-ch', tr(c, '字符 1', 'Ch 1'));
      se(caret, 'ssms-mode', 'INS');
    }
    se(bar, 'ssms-size-grip');
  }

  window.buildSsmsWorkbench = (host, c) => {
    const standalone = c.view === 'explorer';
    host.style.width = `${Math.max(standalone ? 300 : 640, c.width || (standalone ? 395 : 1250))}px`;
    if (standalone) {
      explorer(host, c);
      return null;
    }
    if (c.frame === 'none') return se(host, 'ssms-main');
    const session = c.frame === 'session';
    if (!session) menu(host, c);
    toolbar(host, c, session);
    const dock = se(host, `ssms-dock${session ? ' session' : ''}`);
    if (!session) explorer(dock, c);
    const doc = se(dock, 'ssms-document');
    documents(doc, c);
    const main = se(doc, 'ssms-main');
    if (!session) status(host, c);
    return main;
  };
})();
