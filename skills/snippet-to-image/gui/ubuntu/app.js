"use strict";

(() => {
  const {element: add, svg, translator, workspace, typography} = SnippetUI;
  const {icon, symbol, ubuntu} = UbuntuIcons;

  function shell(root, c, t) {
    root.classList.add('desktop');
    const bg = add(root, 'wallpaper');
    const scene = svg(bg, 'svg', {viewBox: '0 0 1280 720', preserveAspectRatio: 'xMidYMid meet'});
    svg(scene, 'use', {href: '#jelly', transform: 'translate(784 248) rotate(34) scale(.91)'});
    if (c.frame === 'none') return root;

    const bar = add(root, 'topbar');
    add(bar, 'activities', t('活动', 'Activities'));
    if (c.view !== 'desktop') {
      const active = add(bar, 'app-name');
      symbol(active, {files: 'folder', settings: 'gear', terminal: 'terminal'}[c.view]);
      add(active, '', {files: t('文件', 'Files'), settings: t('设置', 'Settings'), terminal: t('终端', 'Terminal')}[c.view]);
      add(active, 'triangle');
    }
    add(bar, 'clock', c.time || t('4月21日  10:24', 'Apr 21  10:24'));
    const tray = add(bar, 'tray');
    if (c.locale === 'zh-CN') add(tray, 'input-method', 'zh');
    for (const name of ['network', 'volume', 'power']) symbol(tray, name, 15);
    add(tray, 'triangle');
    const dock = add(root, 'dock');
    const apps = ['firefox', 'mail', 'files', 'writer', 'store', 'help', 'terminal'];
    if (c.view === 'settings') apps.push('settings');
    for (const name of [...apps, 'trash', 'applications']) {
      const slot = add(dock, `launcher ${name === c.view ? 'running' : ''}`);
      if (name === 'applications' || name === 'trash') slot.classList.add(name);
      icon(slot, name);
    }
    return add(root, 'workarea');
  }

  function control(host, name, style = '') {
    symbol(add(host, `control ${style}`), name);
  }

  async function terminal(host, c) {
    const bar = add(host, 'toolbar');
    control(bar, 'plus', 'new-tab');
    const tabs = add(bar, 'tabs');
    for (const [i, name] of c.tabs.entries()) {
      const tab = add(tabs, i === c.active ? 'tab active' : 'tab');
      add(tab, 'ellipsis', name);
      symbol(tab, 'close', 14);
    }
    control(bar, 'search', 'search');
    control(bar, 'menu');
    tabs.querySelector('.active').scrollIntoView({inline: 'nearest', block: 'nearest'});
    const surface = add(host, 'terminal');
    const tty = add(surface, 'tty');
    return renderTerminalPanes([tty], c, {
      app: 'Ubuntu Terminal', minRows: c.frame === 'workspace' ? 24 : 1,
      fonts: '"Ubuntu Mono", "DejaVu Sans Mono", "Liberation Mono", Menlo, "Sarasa Mono SC", monospace',
      colors: {
        background: '#300a24', foreground: '#eeeeec', cursor: '#eeeeec', cursorAccent: '#300a24',
        black: '#2e3436', red: '#cc0000', green: '#4e9a06', yellow: '#c4a000', blue: '#3465a4',
        magenta: '#75507b', cyan: '#06989a', white: '#d3d7cf', brightBlack: '#555753',
        brightRed: '#ef2929', brightGreen: '#8ae234', brightYellow: '#fce94f', brightBlue: '#729fcf',
        brightMagenta: '#ad7fa8', brightCyan: '#34e2e2', brightWhite: '#eeeeec',
      },
    });
  }

  function navItem(host, key, label, active) {
    const row = add(host, active ? 'nav-item current' : 'nav-item');
    symbol(row, key);
    add(row, 'ellipsis', label);
  }

  function places(t) {
    return [['recent', t('最近使用', 'Recent')], ['star', t('星标', 'Starred')], ['home', t('主目录', 'Home')],
            ['screen', t('桌面', 'Desktop')], ['doc', t('文档', 'Documents')], ['download', t('下载', 'Downloads')],
            ['music', t('音乐', 'Music')], ['image', t('图片', 'Pictures')], ['video', t('视频', 'Videos')],
            ['trash', t('回收站', 'Trash')], ['other', t('其他位置', 'Other Locations')]];
  }

  function filesToolbar(host, c, t) {
    const bar = add(host, 'toolbar');
    control(bar, 'back', 'back');
    control(bar, 'next', 'forward');
    const path = add(bar, 'path');
    const crumbs = c.path.split('/').filter(Boolean);
    if (crumbs[0] === '~') crumbs[0] = t('主目录', 'Home');
    if (c.path.startsWith('/')) crumbs.unshift('/');
    for (const [i, name] of crumbs.entries()) {
      if (i) symbol(path, 'next', 12);
      else symbol(path, name === '/' ? 'other' : 'home');
      add(path, 'crumb ellipsis', name);
    }
    control(bar, 'search', 'search');
    control(bar, c.panel === 'list' ? 'grid' : 'list', 'view-mode');
    control(bar, 'down', 'sort');
    control(bar, 'menu');
    const sidebar = add(host, 'sidebar');
    const current = crumbs.at(-1);
    const entries = places(t);
    for (const [key, name] of entries) {
      navItem(sidebar, key, name, current === name ||
        (key === 'home' && !entries.some(([, label]) => label === current) && crumbs[0] === t('主目录', 'Home')));
    }
  }

  function fileIcon(host, file, t) {
    let type = file.type;
    if (type === 'file') {
      const ext = file.name.toLowerCase().split('.').at(-1);
      if (['png', 'jpg', 'jpeg', 'gif'].includes(ext)) type = 'image';
      if (['py', 'sh', 'js', 'java', 'c', 'cpp', 'json'].includes(ext)) type = 'code';
      if (['zip', 'tar', 'gz', 'xz', '7z'].includes(ext)) type = 'archive';
      if (ext === 'pdf') type = 'pdf';
    }
    const emblem = type === 'folder' && places(t).find(([, name]) => name === file.name);
    icon(host, type, emblem?.[0]);
  }

  function files(host, c, t) {
    if (c.view === 'files' && c.frame !== 'none') filesToolbar(host, c, t);
    const list = c.panel === 'list';
    const panel = add(host, `file-list ${list ? 'list' : 'icons'}`);
    if (list) {
      const header = add(panel, 'file-head');
      add(header, '', t('名称', 'Name'));
      add(header, '', t('大小', 'Size'));
      add(header, '', t('修改时间', 'Modified'));
      symbol(header, 'star', 14);
    }
    for (const item of c.files) {
      const row = add(panel, item.selected ? 'file selected' : 'file');
      const entry = add(row, 'entry');
      fileIcon(entry, item, t);
      add(entry, 'filename', item.name);
      if (list) {
        add(row, 'ellipsis', item.size);
        add(row, 'ellipsis', item.modified);
        symbol(row, 'star', 15);
      }
    }
    if (!c.files.length && c.view === 'files') {
      const empty = add(panel, 'empty-folder');
      symbol(empty, 'folder', 76);
      add(empty, '', t('文件夹为空', 'Folder is Empty'));
    }
  }

  function settingsHeader(host, c, t) {
    const bar = add(host, 'toolbar');
    const left = add(bar, 'settings-tools');
    control(left, 'search');
    add(left, 'ellipsis', t('设置', 'Settings'));
    control(left, 'menu');
    add(bar, 'panel-name', c.panel === 'about' ? t('关于', 'About') : t('网络', 'Network'));
    const sidebar = add(host, 'sidebar');
    const links = c.panel === 'network' ? [
      ['wifi', 'Wi-Fi', 'Wi-Fi'], ['network', '网络', 'Network'], ['bluetooth', '蓝牙', 'Bluetooth'],
      ['image', '背景', 'Background'], ['star', '外观', 'Appearance'], ['search', '搜索', 'Search'],
      ['grid', '应用程序', 'Applications'], ['lock', '隐私', 'Privacy'], ['user', '在线账号', 'Online Accounts'],
      ['volume', '声音', 'Sound'], ['power', '电源', 'Power'], ['screen', '显示器', 'Displays'],
    ] : [
      ['power', '电源', 'Power'], ['screen', '显示器', 'Displays'], ['mouse', '鼠标和触摸板', 'Mouse & Touchpad'],
      ['keyboard', '键盘', 'Keyboard'], ['printer', '打印机', 'Printers'], ['screen', 'Wacom 数位板', 'Wacom Tablet'],
      ['other', '可移动介质', 'Removable Media'], ['star', '颜色', 'Color'], ['language', '区域和语言', 'Region & Language'],
      ['access', '辅助功能', 'Accessibility'], ['user', '用户', 'Users'], ['grid', '默认应用程序', 'Default Applications'],
      ['recent', '日期和时间', 'Date & Time'], ['about', '关于', 'About'],
    ];
    for (const [key, zh, en] of links) navItem(sidebar, key, t(zh, en), key === c.panel);
  }

  function settings(host, c, t) {
    if (c.frame !== 'none') settingsHeader(host, c, t);
    const panel = add(host, `settings-panel ${c.panel}`);
    if (c.panel === 'about') {
      const brand = add(panel, 'brand');
      ubuntu(brand);
      add(brand, 'wordmark', 'ubuntu');
    }
    let group, previous;
    for (const [i, item] of c.settings.entries()) {
      if (previous !== item.group) {
        group = add(panel, 'group');
        previous = item.group;
      }
      const row = add(group, item.selected ? 'setting selected' : 'setting');
      if (c.panel === 'network') symbol(row, i ? 'lock' : 'network', 19);
      add(row, 'label', item.name);
      add(row, 'value', item.value);
      if (c.panel === 'network') control(row, i ? 'next' : 'gear');
    }
  }

  window.renderUbuntu = async c => {
    const t = translator(c);
    const root = workspace(c, 'ubuntu');
    if (c.view !== 'terminal') await typography(root, c, 'Ubuntu', {relative: true});
    const surface = c.view === 'desktop' || c.frame === 'workspace' ? shell(root, c, t) : root;
    const host = c.view === 'desktop' ? surface : add(surface, `window ${c.view === 'terminal' ? 'console' : c.view}`);
    if (c.view === 'terminal') return terminal(host, c);
    if (c.view === 'settings') settings(host, c, t);
    else files(host, c, t);
    return [];
  };
})();
