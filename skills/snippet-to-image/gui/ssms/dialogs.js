"use strict";

(() => {
  function button(parent, text, state = '') {
    return se(parent, `sd-button ${state}`, text);
  }

  function choice(parent, label, checked, style = '') {
    const row = se(parent, `sd-choice ${style}`);
    const mark = se(row, checked ? 'sd-mark sd-checked' : 'sd-mark');
    mark.setAttribute('role', row.classList.contains('sd-radio') ? 'radio' : 'checkbox');
    mark.setAttribute('aria-checked', checked ? 'true' : 'false');
    if (label) se(row, 'sd-text', label);
    return row;
  }

  function field(parent, value, style = '') {
    const box = se(parent, `sd-field ${style}`);
    se(box, 'sd-text', value);
    return box;
  }

  function line(parent, label, value, style = '', action = '') {
    const row = se(parent, 'sd-line');
    se(row, 'sd-caption', label);
    field(row, value, style);
    if (action) button(row, action, action === '...' ? 'sd-browse' : '');
    return row;
  }

  function grid(parent, name, columns) {
    const list = se(parent, `sd-grid ${name}`);
    const header = se(list, 'sd-row sd-head');
    for (const title of columns) se(header, 'sd-text', title);
    return list;
  }

  function scroll(parent, direction = 'horizontal') {
    const rail = se(parent, `sd-rail sd-${direction}`);
    se(rail, 'sd-track');
  }

  function buttons(parent, c, t) {
    const bar = se(parent, 'dialog-buttons');
    const connecting = c.view === 'connect';
    button(bar, connecting ? t('连接(C)', 'Connect') : t('确定', 'OK'), 'sd-default');
    button(bar, t('取消', 'Cancel'));
    if (connecting || c.view === 'restore') button(bar, t('帮助(H)', 'Help'));
    if (connecting) button(bar, c.encrypt || c.trust ? t('选项(O) <<', 'Options <<') : t('选项(O) >>', 'Options >>'));
  }

  function connect(root, c, t) {
    const sql = c.auth === 'sql';
    if (c.frame !== 'none') se(root, 'sd-banner', 'SQL Server');
    const form = se(root, 'dialog-body');
    line(form, t('服务器类型(T):', 'Server type:'), t('数据库引擎', 'Database Engine'), 'sd-combo');
    line(form, t('服务器名称(S):', 'Server name:'), c.connection, 'server-name sd-drop sd-focus sd-selection');
    line(form, t('身份验证(A):', 'Authentication:'), sql ? t('SQL Server 身份验证', 'SQL Server Authentication') :
      t('Windows 身份验证', 'Windows Authentication'), 'authentication sd-combo');
    const credentials = se(form, sql ? 'sd-signin' : 'sd-signin sd-disabled');
    line(credentials, sql ? t('登录名(L):', 'Login:') : t('用户名(U):', 'User name:'), c.login, 'sd-drop');
    line(credentials, t('密码(P):', 'Password:'), '', 'sd-password');
    choice(credentials, t('记住密码(R)', 'Remember password'), false);

    // SSMS 18/19 keep these checkboxes on Connection Properties, separate from Login.
    if (c.encrypt || c.trust) {
      const properties = se(form, 'sd-connection-properties');
      se(properties, 'sd-rule', t('连接属性', 'Connection Properties'));
      choice(properties, t('加密连接(E)', 'Encrypt connection'), c.encrypt);
      choice(properties, t('信任服务器证书(T)', 'Trust server certificate'), c.trust);
    }
  }

  function pageList(c, t) {
    const general = t('常规', 'General');
    const options = t('选项', 'Options');
    const securables = t('安全对象', 'Securables');
    if (c.view === 'security') {
      if (['user', 'membership', 'permissions'].includes(c.panel)) {
        return {user: general, owned: t('拥有的架构', 'Owned Schemas'), membership: t('成员身份', 'Membership'),
          permissions: securables, properties: t('扩展属性', 'Extended Properties')};
      }
      return {login: general, roles: t('服务器角色', 'Server Roles'), mapping: t('用户映射', 'User Mapping'),
        securables, status: t('状态', 'Status')};
    }
    if (c.view === 'backup') return {general, media: t('介质选项', 'Media Options'), backup: t('备份选项', 'Backup Options')};
    if (c.view === 'restore') return {general, files: t('文件', 'Files'), options};
    return {general, options, groups: t('文件组', 'Filegroups')};
  }

  function navigation(parent, c, t) {
    const pages = se(parent, 'dialog-pages');
    se(pages, 'sd-strip', t('选择页', 'Select a page'));
    const tree = se(pages, 'sd-tree');
    const active = c.panel || (c.view === 'security' ? 'login' : 'general');
    for (const [key, label] of Object.entries(pageList(c, t))) {
      const page = se(tree, 'sd-page');
      si(page, 'property', 14);
      se(page, key === active ? 'sd-current' : '', label);
    }
    se(pages, 'sd-strip', t('连接', 'Connection'));
    const connection = se(pages, 'sd-connection');
    if (c.view === 'restore') {
      const details = se(connection, 'sd-profile');
      si(details, 'server');
      se(details, 'sd-text', c.login ? `${c.connection} [${c.login}]` : c.connection);
    } else {
      se(connection, '', t('服务器:', 'Server:'));
      se(connection, 'sd-text', c.connection);
      se(connection, '', t('连接:', 'Connection:'));
      se(connection, 'sd-text', c.connected === false ? t('未连接', 'Not connected') : c.login);
    }
    const link = se(connection, 'sd-link');
    if (c.view !== 'restore') si(link, 'server', 15);
    se(link, '', t('查看连接属性', 'View connection properties'));
    se(pages, 'sd-strip', t('进度', 'Progress'));
    const status = se(pages, 'sd-progress');
    se(status, 'sd-wheel');
    se(status, '', t('就绪', 'Ready'));
  }

  function toolbar(parent, t) {
    const bar = se(parent, 'sd-tools');
    si(bar, 'script');
    se(bar, 'sd-script', t('脚本(S)', 'Script'));
    si(bar, 'help');
    se(bar, '', t('帮助', 'Help'));
  }

  function recovery(c, t) {
    if (c.recovery === 'simple') return t('简单', 'Simple');
    if (c.recovery === 'bulk') return t('大容量日志', 'Bulk-logged');
    return t('完整', 'Full');
  }

  function database(body, c, t) {
    line(body, t('数据库名称(N):', 'Database name:'), c.database, 'sd-focus');
    line(body, t('所有者(O):', 'Owner:'), c.owner || t('<默认值>', '<default>'), '', '...');
    choice(body, t('使用全文索引(U)', 'Use full-text indexing'), true, 'sd-disabled sd-index');
    se(body, 'sd-caption', t('数据库文件(F):', 'Database files:'));
    const files = grid(body, 'database-files', [t('逻辑名称', 'Logical Name'), t('文件类型', 'File Type'),
      t('文件组', 'Filegroup'), t('初始大小 (MB)', 'Initial Size (MB)'), t('自动增长/最大大小', 'Autogrowth / Maxsize'),
      t('路径', 'Path'), t('文件名', 'File Name')]);
    for (const file of c.files) {
      const row = se(files, 'sd-row');
      se(row, 'sd-text', file.name);
      se(row, 'sd-text', file.kind === 'log' ? t('日志', 'LOG') : t('行数据', 'ROWS Data'));
      se(row, 'sd-text', file.kind === 'log' ? t('不适用', 'Not Applicable') : file.filegroup);
      se(row, 'sd-text', file.size);
      for (const value of [file.growth, file.path]) {
        const edit = se(row, 'sd-cell-edit');
        se(edit, 'sd-text', value);
        button(edit, '...', 'sd-browse');
      }
      se(row, 'sd-text', file.filename);
    }
    scroll(files);
    const actions = se(body, 'sd-actions');
    button(actions, t('添加(A)', 'Add'));
    button(actions, t('删除(R)', 'Remove'), 'sd-disabled');
  }

  function options(body, c, t) {
    const standard = t('<默认值>', '<default>');
    line(body, t('排序规则(C):', 'Collation:'), c.collation || standard, 'sd-combo');
    line(body, t('恢复模式(R):', 'Recovery model:'), recovery(c, t), 'sd-combo sd-focus');
    line(body, t('兼容级别(L):', 'Compatibility level:'), standard, 'sd-combo');
    line(body, t('包含类型(T):', 'Containment type:'), t('无', 'None'), 'sd-combo');
    se(body, 'sd-other', t('其他选项(O):', 'Other options:'));
    const tools = se(body, 'sd-sort');
    si(se(tools, 'sd-categories'), 'table');
    se(tools, 'sd-alpha', 'A\nZ');
    si(tools, 'property', 15);
    const list = se(body, 'sd-properties');
    const auto = t('自动关闭', 'Auto Close');
    const group = (name, entries) => {
      se(list, 'sd-group', name);
      for (const [key, value] of entries) {
        const row = se(list, 'sd-setting');
        se(row, key === auto ? 'sd-text sd-current' : 'sd-text', key);
        se(row, 'sd-text', value);
      }
    };
    group(t('自动', 'Automatic'), [
      [auto, 'False'], [t('自动创建增量统计信息', 'Auto Create Incremental Statistics'), 'False'],
      [t('自动创建统计信息', 'Auto Create Statistics'), 'True'], [t('自动收缩', 'Auto Shrink'), 'False'],
      [t('自动更新统计信息', 'Auto Update Statistics'), 'True'],
      [t('自动异步更新统计信息', 'Auto Update Statistics Asynchronously'), 'False'],
    ]);
    group(t('游标', 'Cursor'), [[t('提交时关闭游标', 'Close Cursor on Commit Enabled'), 'False'],
      [t('默认游标', 'Default Cursor'), 'GLOBAL']]);
    group(t('数据库范围的配置', 'Database Scoped Configurations'), [
      [t('旧基数估计', 'Legacy Cardinality Estimation'), 'OFF'],
      [t('辅助数据库的旧基数估计', 'Legacy Cardinality Estimation For Secondary'), 'PRIMARY'],
      ['Max DOP', '0'], [t('辅助数据库的 Max DOP', 'Max DOP For Secondary'), ''],
      [t('参数探查', 'Parameter Sniffing'), 'ON'], [t('辅助数据库的参数探查', 'Parameter Sniffing For Secondary'), 'PRIMARY'],
    ]);
    scroll(list, 'vertical');
    se(body, 'sd-description', auto);
  }

  function login(body, c, t) {
    const s = c.security;
    const sql = s.auth === 'sql';
    const account = line(body, t('登录名(N):', 'Login name:'), s.name || s.login, 'sd-focus', t('搜索(S)...', 'Search...'));
    if (sql) account.lastElementChild.classList.add('sd-disabled');
    const types = se(body, 'sd-types');
    choice(types, t('Windows 身份验证(W)', 'Windows authentication'), !sql, 'sd-radio');
    choice(types, t('SQL Server 身份验证(S)', 'SQL Server authentication'), sql, 'sd-radio');
    const policy = se(types, sql ? 'sd-policy' : 'sd-policy sd-disabled');
    line(policy, t('密码(P):', 'Password:'), '', 'sd-password');
    line(policy, t('确认密码(C):', 'Confirm password:'), '', 'sd-password');
    choice(policy, t('指定旧密码', 'Specify old password'), false, 'sd-disabled');
    line(policy, t('旧密码:', 'Old password:'), '', 'sd-password').classList.add('sd-disabled', 'sd-old');
    choice(policy, t('强制实施密码策略', 'Enforce password policy'), true);
    choice(policy, t('强制密码过期', 'Enforce password expiration'), true);
    choice(policy, t('用户在下次登录时必须更改密码', 'User must change password at next login'), true);
    for (const label of [t('映射到证书', 'Mapped to certificate'), t('映射到非对称密钥', 'Mapped to asymmetric key')]) {
      const row = se(types, 'sd-line');
      choice(row, label, false, 'sd-radio');
      field(row, '', 'sd-combo sd-disabled');
    }
    const mapping = se(types, 'sd-line');
    choice(mapping, t('映射到凭据', 'Map to Credential'), false);
    field(mapping, '', 'sd-combo');
    button(mapping, t('添加', 'Add'));
    const mapped = se(types, 'sd-line sd-mapped');
    se(mapped, 'sd-caption', t('映射的凭据', 'Mapped Credentials'));
    const list = grid(mapped, 'sd-credentials', [t('凭据', 'Credential'), t('提供程序', 'Provider')]);
    scroll(list);
    button(mapped, t('删除', 'Remove'));
    line(body, t('默认数据库(D):', 'Default database:'), c.database, 'sd-combo');
    line(body, t('默认语言(L):', 'Default language:'), t('<默认值>', '<default>'), 'sd-combo');
  }

  function user(body, c, t) {
    const s = c.security;
    const windows = s.auth === 'windows';
    se(body, 'sd-caption', t('用户类型(T):', 'User type:'));
    field(body, windows ? t('Windows 用户', 'Windows user') : t('带登录名的 SQL 用户', 'SQL user with login'), 'sd-combo');
    const data = se(body, 'sd-user-fields');
    function entry(title, value, browse, focus = false) {
      se(data, 'sd-caption', title);
      const row = se(data, 'sd-actions');
      field(row, value, focus ? 'sd-focus' : '');
      button(row, '...', browse ? 'sd-browse' : 'sd-browse sd-disabled');
    }
    entry(t('用户名(U):', 'User name:'), s.user || s.name || (windows ? s.login : ''), windows, true);
    if (!windows) entry(t('登录名(L):', 'Login name:'), s.login, true);
    entry(t('默认架构(D):', 'Default schema:'), s.schema, true);
  }

  function roles(body, c, t) {
    const s = c.security;
    line(body, t('登录名:', 'Login name:'), s.name || s.login, 'sd-readonly');
    se(body, 'sd-caption', t('服务器角色(R):', 'Server roles:'));
    const list = se(body, 'sd-grid server-roles');
    const names = new Set(['bulkadmin', 'dbcreator', 'diskadmin', 'processadmin', 'public',
      'securityadmin', 'serveradmin', 'setupadmin', 'sysadmin', ...s.roles]);
    for (const role of names) {
      const fixed = role === 'public';
      choice(list, role, fixed || s.roles.includes(role), fixed ? 'sd-disabled' : '');
    }
  }

  function membership(body, c, t) {
    const selected = new Set(c.security.membership);
    const names = new Set(['db_accessadmin', 'db_backupoperator', 'db_datareader', 'db_datawriter', 'db_ddladmin',
      'db_denydatareader', 'db_denydatawriter', 'db_owner', 'db_securityadmin', ...selected]);
    se(body, 'sd-caption', t('数据库角色成员身份(M):', 'Database role membership:'));
    const list = se(body, 'sd-grid database-roles');
    se(list, 'sd-role-heading', t('角色成员', 'Role Members'));
    for (const role of names) choice(list, role, selected.has(role));
  }

  function permissions(body, c, t) {
    const s = c.security;
    line(body, t('用户名:', 'User name:'), s.user || s.name || s.login, 'sd-readonly');
    const head = se(body, 'sd-split');
    se(head, '', t('安全对象(S):', 'Securables:'));
    button(head, t('搜索(S)...', 'Search...'));
    const objects = grid(body, 'sd-objects', ['', t('架构', 'Schema'), t('名称', 'Name'), t('类型', 'Type')]);
    let object = s.object;
    if (object) {
      const row = se(objects, 'sd-row sd-highlight');
      const types = {table: t('表', 'Table'), view: t('视图', 'View'),
        procedure: t('存储过程', 'Stored Procedure'), function: t('函数', 'Function')};
      const type = Object.hasOwn(types, s.objectType) ? s.objectType : 'table';
      const dot = object.lastIndexOf('.');
      const schema = dot < 0 ? s.schema : object.slice(0, dot);
      si(se(row, 'sd-center'), type, 14);
      se(row, 'sd-text', schema);
      se(row, 'sd-text', object.slice(dot + 1));
      se(row, 'sd-text', types[type]);
      if (dot < 0 && schema) object = `${schema}.${object}`;
    }
    const actions = se(body, 'sd-split');
    se(actions, 'sd-text', object ? t(`${object} 的权限:`, `Permissions for ${object}:`) : t('权限:', 'Permissions:'));
    button(actions, t('列权限(C)...', 'Column Permissions...'), 'sd-disabled');
    const tabs = se(body, 'sd-tabs');
    se(tabs, 'sd-tab sd-active', t('显式', 'Explicit'));
    se(tabs, 'sd-tab', t('有效', 'Effective'));
    const box = se(body, 'sd-tab-body');
    const list = grid(box, 'permissions', [t('权限', 'Permission'), t('授予者', 'Grantor'),
      t('授予', 'Grant'), t('具有授予权限', 'With Grant'), t('拒绝', 'Deny')]);
    for (const p of s.permissions) {
      const row = se(list, 'sd-row');
      se(row, 'sd-text', p.name);
      se(row, '');
      choice(row, '', p.grant, 'sd-center sd-grant');
      choice(row, '', p.withGrant, 'sd-center sd-with-grant');
      choice(row, '', p.deny, 'sd-center sd-deny');
    }
  }

  function backupType(kind, t) {
    if (kind === 'differential') return t('差异', 'Differential');
    if (kind === 'log') return t('事务日志', 'Transaction Log');
    return t('完整', 'Full');
  }

  function backup(body, c, t) {
    const b = c.backup;
    se(body, 'sd-rule', t('源', 'Source'));
    const source = se(body, 'sd-source');
    line(source, t('数据库(D):', 'Database:'), b.source || c.database, 'sd-combo');
    line(source, t('恢复模式:', 'Recovery model:'), c.recovery ? recovery(c, t).toUpperCase() : '', 'sd-disabled');
    line(source, t('备份类型(T):', 'Backup type:'), backupType(b.kind, t), 'sd-combo');
    choice(source, t('仅复制备份(C)', 'Copy-only backup'), b.copyOnly, b.kind === 'differential' ? 'sd-disabled' : '');
    const component = se(source, b.kind === 'log' ? 'sd-component sd-disabled' : 'sd-component');
    se(component, 'sd-caption', t('备份组件:', 'Backup component:'));
    choice(component, t('数据库(B)', 'Database'), true, 'sd-radio');
    const file = se(component, 'sd-line');
    choice(file, t('文件和文件组(F):', 'Files and filegroups:'), false, 'sd-radio');
    field(file, '', 'sd-disabled');
    button(file, '...', 'sd-browse sd-disabled');
    se(body, 'sd-rule', t('目标', 'Destination'));
    line(se(body, 'sd-source'), t('备份到(K):', 'Back up to:'), t('磁盘', 'Disk'), 'sd-combo');
    const targets = se(body, 'sd-targets');
    const paths = se(targets, 'backup-destination');
    se(paths, 'sd-path', b.path);
    const actions = se(targets, 'sd-stack');
    button(actions, t('添加(A)...', 'Add...'));
    button(actions, t('删除(R)', 'Remove'), b.path ? '' : 'sd-disabled');
    button(actions, t('内容(O)', 'Contents'), 'sd-disabled');
    if (b.name) {
      se(body, 'sd-rule', t('备份集', 'Backup set'));
      line(se(body, 'sd-source'), t('名称(N):', 'Name:'), b.name);
    }
  }

  function restore(body, c, t) {
    const b = c.backup;
    const device = Boolean(b.path);
    const db = t('数据库(D):', 'Database:');
    se(body, 'sd-rule', t('源', 'Source'));
    const source = se(body, 'sd-source');
    const from = se(source, 'sd-line');
    choice(from, db, !device, 'sd-radio');
    field(from, device ? '' : b.source, device ? 'sd-combo sd-disabled' : 'sd-combo');
    const path = se(source, 'sd-line');
    choice(path, t('设备(E):', 'Device:'), device, 'sd-radio');
    field(path, b.path, device ? 'sd-readonly' : 'sd-disabled');
    button(path, '...', device ? 'sd-browse' : 'sd-browse sd-disabled');
    line(source, t('数据库(A):', 'Database:'), device ? b.source : '', device ? 'sd-combo' : 'sd-combo sd-disabled')
      .classList.add('sd-device-db');
    se(body, 'sd-rule', t('目标', 'Destination'));
    const target = se(body, 'sd-source');
    line(target, t('数据库(B):', 'Database:'), b.destination, 'sd-drop sd-focus sd-selection');
    const last = b.sets.filter(set => set.selected).at(-1);
    let point = t('至最近一次进行的备份', 'The last backup taken');
    if (last && last.finish) point += ` (${last.finish})`;
    line(target, t('还原到(R):', 'Restore to:'), point, 'sd-readonly', t('时间线(T)...', 'Timeline...'));
    se(body, 'sd-rule', t('还原计划', 'Restore plan'));
    se(body, 'sd-caption', t('要还原的备份集(S):', 'Backup sets to restore:'));
    const list = grid(body, 'restore-sets', [t('还原', 'Restore'), t('名称', 'Name'), t('组件', 'Component'),
      t('类型', 'Type'), t('服务器', 'Server'), t('数据库', 'Database'), t('开始日期', 'Start Date'),
      t('完成日期', 'Finish Date'), t('大小', 'Size')]);
    for (const set of b.sets) {
      const row = se(list, 'sd-row');
      choice(row, '', set.selected, 'sd-center');
      for (const value of [set.name, set.kind === 'log' ? '' : t('数据库', 'Database'), backupType(set.kind, t),
        set.server, set.database, set.start, set.finish, set.size]) se(row, 'sd-text', value);
    }
    scroll(list);
    button(se(body, 'sd-actions'), t('验证备份介质(V)', 'Verify Backup Media'), b.sets.length ? '' : 'sd-disabled');
  }

  window.buildSsmsDialogs = (host, c) => {
    const t = (zh, en) => tr(c, zh, en);
    const root = se(host, 'ssms-dialog');
    const framed = c.frame !== 'none';
    if (!framed) root.classList.add('sd-bare');
    if (c.view === 'connect') {
      root.classList.add('connect-dialog');
      connect(root, c, t);
    } else {
      const main = se(root, 'sd-main');
      if (framed) navigation(main, c, t);
      const content = se(main, 'sd-content');
      if (framed) toolbar(content, t);
      const render = {
        database: c.panel === 'options' ? options : database,
        security: {login, user, roles, membership, permissions}[c.panel || 'login'],
        backup, restore,
      }[c.view];
      const body = se(content, `dialog-body sd-${render.name}`);
      render(body, c, t);
    }
    if (framed) buttons(root, c, t);
  };
})();
