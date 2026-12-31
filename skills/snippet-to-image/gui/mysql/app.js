"use strict";

(() => {
  const {element: el, translator, tabs, button, typography, workspace} = SnippetUI;
  const icon = mysqlIcon;

  function connection(host, c) {
    const t = translator(c);
    const form = el(host, 'dialog');
    const row = (parent, title, note) => {
      const r = el(parent, 'field-row');
      el(r, 'label', title);
      const value = el(r, 'field');
      if (note) el(r, 'hint', note);
      return value;
    };
    const field = (parent, key, value, dropdown = false) => {
      const control = el(parent, `input ${key}${dropdown ? ' combo' : ''}`);
      el(control, 'clip', value);
      if (dropdown) icon(control, 'down', 12);
    };
    if (c.frame === 'workspace') {
      const header = el(form, 'form-header');
      field(row(header, t('连接名称:', 'Connection Name:')), 'connection', c.connection);
      field(row(header, t('连接方式:', 'Connection Method:')), 'method', 'Standard (TCP/IP)', true);
    }
    const section = el(form, 'form-body');
    if (c.frame !== 'none') tabs(section, 'settings', [t('参数','Parameters'), 'SSL', t('高级','Advanced')],
      c.panel === 'ssl' ? 1 : c.panel === 'advanced' ? 2 : 0);
    const page = el(section, 'parameters');
    if (c.panel === 'ssl') {
      field(row(page, t('使用 SSL:', 'Use SSL:'), t('设置加密连接的要求。','Choose how to use SSL for the connection.')), '', c.ssl, true);
      for (const title of [t('SSL 密钥:', 'SSL Key File:'), t('SSL 证书:', 'SSL CERT File:'), t('SSL CA 文件:', 'SSL CA File:')]) {
        const file = row(page, title);
        field(file, '', ''); button(file, 'browse', '...');
      }
      field(row(page, t('SSL 密码套件:', 'SSL Cipher:')), '', '');
    } else if (c.panel === 'advanced') {
      field(row(page, t('默认字符集:', 'Default Character Set:')), '', '', true);
      for (const title of [t('使用压缩协议','Use compression protocol'), t('启用明文认证插件','Enable Cleartext Authentication Plugin')]) {
        const line = row(page, ''); el(line, 'checkbox'); el(line, '', title);
      }
      field(row(page, t('其他:', 'Others:'), t('每行一个连接参数。', 'Additional connection parameters, one per line.')), 'multiline', '');
    } else {
      const server = row(page, t('主机名:', 'Hostname:'), t('MySQL 服务器的主机名或 IP 地址和 TCP/IP 端口。',
        'Name or IP address of the server host and TCP/IP port where MySQL server is listening.'));
      field(server, 'hostname', c.host);
      el(server, 'port-label', t('端口:', 'Port:')); field(server, 'port', c.port);
      field(row(page, t('用户名:', 'Username:'), t('用于连接 MySQL 服务器的用户名。',
        'Name of the user to connect with.')), 'username', c.user);
      const password = row(page, t('密码:', 'Password:'), t('若此处未保存密码，连接时会提示输入密码。',
        'The password will be requested when required or you can store it in the vault.'));
      password.classList.add('password');
      button(password, 'store', t('存入凭据库…', 'Store in Vault ...')); button(password, 'clear', t('清除', 'Clear'));
      field(row(page, t('默认架构:', 'Default Schema:'), t('连接后默认使用的架构。可留空。',
        'The schema to use as default schema. Leave blank to select it later.')), 'database', c.database);
    }
    if (c.message || c.panel === 'error') {
      const error = c.panel === 'error';
      const note = el(form, 'status' + (error ? ' error' : ''));
      icon(note, error ? 'fail' : 'info'); el(note,'', c.message || t('连接失败', 'Failed to Connect to MySQL'));
    }
    if (c.frame !== 'none') {
      const footer = el(form, 'form-footer');
      button(footer, 'test-connection', t('测试连接','Test Connection'));
      button(footer, 'ok', t('确定','OK')); button(footer, '', t('取消','Cancel'));
    }
  }

  async function terminal(host, c) {
    if (c.frame === 'workspace') {
      const bar = el(host, 'terminal-tabs tabs');
      const active = el(bar, 'terminal-tab');
      icon(active, 'mysql', 18);
      el(active, 'connection clip', c.connection || 'MySQL 8.0 Command Line Client');
      if (c.database) el(active, 'database clip', c.database);
      icon(active, 'close', 12); icon(bar, 'plus', 16);
      el(bar, 'divider'); icon(bar, 'down', 13);
    }
    const pane = el(el(host, 'console'), 'tty');
    const warnings = await renderTerminalPanes([pane], c, {
      app:'MySQL', minRows:c.frame === 'workspace' ? 12 : 1, cursor:'bar',
      fonts:'"Sarasa Mono SC", "Cascadia Mono", Consolas, Menlo, monospace',
      colors:{background:'#0c0c0c',foreground:'#ccc',cursor:c.panel === 'disconnected' ? '#0c0c0c' : '#eee'}
    });
    // Mark the visible screen only, after reflow, including when --rows has scrolled it.
    const lines = [...pane.querySelectorAll('.xterm-rows > div')];
    const text = lines.map(line => line.textContent.replaceAll('\u00a0',' ').trimEnd());
    const prompt = text.findLastIndex(line => /^(mysql>|\s*(?:-|['"`]|\/\*)>|Enter password:|Password:)/i.test(line));
    if (prompt >= 0) lines[prompt].classList.add('prompt');
    const error = c.panel === 'error' ? text.findLastIndex(Boolean) :
      text.findLastIndex(line => /^(ERROR\b|Access denied)/i.test(line));
    if (error >= 0) lines[error].classList.add('error');
    const first = text.findIndex(line => /^\+-+\+/.test(line));
    if (first >= 0) {
      const last = text.findLastIndex(line => /^\+-+\+/.test(line));
      const bounds = el(pane, 'ascii-table');
      bounds.style.top = `${lines[first].offsetTop}px`;
      bounds.style.height = `${lines[last].offsetTop + lines[last].offsetHeight - lines[first].offsetTop}px`;
    }
    return warnings;
  }

  window.renderMySQL = async c => {
    const host = workspace(c, 'mysql');
    if (c.view === 'terminal') return terminal(host, c);
    if (c.view === 'connection') {
      await typography(host, c, 'MySQL');
      connection(host, c);
    } else {
      await renderWorkbench(host, c);
    }
    await document.fonts.ready;
    return [];
  };
})();
