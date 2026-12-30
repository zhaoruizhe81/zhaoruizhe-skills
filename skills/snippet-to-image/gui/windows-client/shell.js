"use strict";

(() => {
  const icon = (...args) => window.clientShellArt.icon(...args);
  const selected = (c, name) => c.selected && c.selected === name ? ' selected' : '';
  const pcName = t => t('此电脑', 'This PC');

  function apps(t) {
    return [
      ['edge','Microsoft Edge','M'], ['mail',t('邮件','Mail'),'Y'], ['calendar',t('日历','Calendar'),'R'],
      ['store','Microsoft Store','M'], ['photos',t('照片','Photos'),'Z'], ['settings',t('设置','Settings'),'S'],
      ['calculator',t('计算器','Calculator'),'J'], ['clock',t('时钟','Clock'),'S'], ['notepad',t('记事本','Notepad'),'J'],
      ['paint',t('画图','Paint'),'H'], ['explorer',t('文件资源管理器','File Explorer'),'W'], ['terminal',t('终端','Terminal'),'Z'],
    ].map(([kind,name,zh]) => ({kind,name,letter:t(zh,name[0])}));
  }

  function taskbar(root,c,t,modern) {
    const bar = ws(root,'taskbar');
    const group = ws(bar,'sh-launchers');
    const active = c.panel === 'start';
    icon(ws(group,'sh-windows' + (active ? ' sh-open' : '')),modern ? 'start11' : 'start10',modern ? 25 : 18);
    const search = ws(group,'sh-search');
    icon(search,'search',18);
    if (c.frame === 'workspace') ws(search,'sh-label',modern ? t('搜索','Search') : t('在这里输入你要搜索的内容','Type here to search'));
    icon(ws(group,'sh-switch'),modern ? 'taskview' : 'tasks',modern ? 24 : 19);
    const pinned = c.pinned.length ? c.pinned : ['explorer','edge','store','mail'].map(kind => ({kind}));
    for (const app of pinned.slice(0,Math.ceil(c.width / 34))) icon(ws(group,'sh-pin'), app.kind, 24);

    const tray = ws(bar,'sh-tray');
    if (c.frame === 'workspace') icon(tray,'up',16);
    if (modern) ws(tray,'sh-lang',t('中','ENG'));
    icon(tray,c.wireless ? 'wifi' : 'lan',17);
    icon(tray,'volume',17);
    if (!modern) ws(tray,'sh-lang',t('中','ENG'));
    if (c.time || c.date) {
      const clock = ws(tray,'sh-clock');
      if (c.time) ws(clock,'sh-label',c.time);
      if (c.date) ws(clock,'sh-label',c.date);
    }
    if (!modern && c.frame === 'workspace') icon(tray,'notify',17);
  }

  function pinnedApps(host,c,items,modern) {
    const grid = ws(host,'sh-pinned');
    for (const {kind,name} of items.slice(0,modern ? 18 : 9)) {
      const tile = ws(grid,'sh-tile' + selected(c,name));
      icon(tile,kind,modern ? 33 : 38);
      ws(tile,'sh-app-name',name);
    }
  }

  function startMenu(root,c,t,modern) {
    const menu = ws(root,'start-menu');
    const defaults = apps(t);
    const pins = c.pinned.length ? c.pinned : defaults;
    if (modern) {
      const search = ws(menu,'sh-start-search');
      icon(search,'search',17);
      ws(search,'sh-label',t('搜索应用、设置和文档','Search for apps, settings, and documents'));
      const heading = ws(menu,'sh-menu-heading');
      ws(heading,'',t('已固定','Pinned'));
      const all = ws(heading,'sh-all',t('所有应用','All apps'));
      icon(all,'next',12);
      pinnedApps(menu,c,pins,true);
      ws(menu,'sh-menu-heading',t('推荐的项目','Recommended'));
      ws(menu,'sh-menu-empty',t('最近添加的应用和打开的文件将显示在这里。','Recently added apps and opened files will appear here.'));
      const bottom = ws(menu,'sh-menu-foot');
      icon(ws(bottom,'sh-avatar'),'user',22);
      ws(bottom,'sh-label',c.user || t('用户','User'));
      icon(bottom,'power',17);
    } else {
      const rail = ws(menu,'sh-rail');
      icon(rail,'menu');
      icon(ws(rail,'sh-avatar'),'user',19);
      for (const item of ['doc','pic','options','power']) icon(rail,item,17);
      const list = ws(menu,'sh-programs');
      const rows = [...defaults].sort((a,b) => a.letter.localeCompare(b.letter) || a.name.localeCompare(b.name,c.locale));
      let prev;
      for (const {kind,name,letter} of rows) {
        if (letter !== prev) ws(list,'sh-alpha',letter);
        prev = letter;
        const row = ws(list,'sh-program');
        icon(row,kind,29);
        ws(row,'sh-label',name);
      }
      const bottom = list.getBoundingClientRect().bottom;
      const clipped = [...list.children].find(row => row.getBoundingClientRect().bottom > bottom);
      if (clipped) {
        const heading = clipped.previousElementSibling;
        if (heading?.classList.contains('sh-alpha')) heading.remove();
        clipped.classList.add('sh-overflow');
      }
      const groups = ws(menu,'sh-groups');
      ws(groups,'sh-group-title',t('生产力','Productivity'));
      pinnedApps(groups,c,pins.slice(0,6),false);
      if (pins.length > 6) {
        ws(groups,'sh-group-title',t('探索','Explore'));
        pinnedApps(groups,c,pins.slice(6),false);
      }
    }
  }

  function desktop(root,c,t,modern) {
    if (c.frame !== 'none' || c.panel !== 'start') {
      const shortcuts = ws(root,'sh-shortcuts');
      const items = c.shortcuts.length ? c.shortcuts : [{name:t('回收站','Recycle Bin'),kind:'bin'}, {name:'Microsoft Edge',kind:'edge'}];
      for (const {name,kind} of items) {
        const item = ws(shortcuts,'desktop-icon' + selected(c,name));
        const link = !['pc','bin','folder','network','document'].includes(kind);
        icon(ws(item,link ? 'sh-link' : 'sh-symbol'),kind,36);
        ws(item,'sh-shortcut-name',name);
      }
    }
    if (c.panel === 'start') startMenu(root,c,t,modern);
    if (c.frame !== 'none') taskbar(root,c,t,modern);
  }

  function signIn(root,c,t,modern) {
    const other = t('其他用户','Other user');
    const account = ws(root,'account');
    icon(ws(account,'sh-avatar'),'user',modern ? 86 : 112);
    ws(account,'sh-username',c.user || other);
    if (!c.user) ws(account,'sh-entry',t('用户名','User name'));
    const blank = ws(account,'sh-entry sh-password');
    ws(blank,'',t('密码','Password'));
    icon(ws(blank,'sh-enter'),'forward',21);
    const domain = c.domain || (!c.user && c.computer);
    if (domain) ws(account,'sh-domain',t(`登录到: ${domain}`,`Sign in to: ${domain}`));
    if (c.frame === 'workspace' && c.user && c.domain) {
      const switcher = ws(root,'sh-switcher');
      for (const name of [c.user,other]) {
        const row = ws(switcher,'sh-user-row');
        icon(ws(row,'sh-avatar'),'user',24);
        ws(row,'sh-label',name);
      }
    }
    if (c.frame !== 'none') {
      const tools = ws(root,'sh-login-tools');
      ws(tools,'',t('中','ENG'));
      for (const kind of [c.wireless ? 'wifi' : 'lan','access','power']) icon(tools,kind,21);
    }
  }

  function address(host,c,t,modern) {
    const row = ws(host,'sh-address');
    const unc = c.path?.startsWith('\\\\');
    const parts = (c.path || '').split('\\').filter(Boolean);
    const title = parts.at(-1) || pcName(t);
    for (const arrow of ['back','forward','down','parent']) icon(row,arrow,arrow === 'down' ? 11 : 16);
    const box = ws(row,'sh-address-box');
    icon(box,unc ? 'network' : !parts.length ? 'pc' : modern ? 'folder' : 'folder10',17);
    const trail = ws(box,'sh-crumbs');
    if (unc) parts.unshift(t('网络','Network'));
    else if (!parts.length || /^[A-Za-z]:$/.test(parts[0])) parts.unshift(pcName(t));
    for (const part of parts.slice(-12)) {
      const crumb = ws(trail,'sh-crumb');
      icon(crumb,'next',12);
      ws(crumb,'sh-label',part);
    }
    icon(trail,'next',12);
    icon(box,'down',12);
    icon(box,'refresh',15);
    const search = ws(row,'sh-find');
    if (modern) icon(search,'search',14);
    ws(search,'sh-label',t(`在 ${title} 中搜索`,`Search ${title}`));
    if (!modern) icon(search,'search',14);
    // Show the leaf and its nearest parents, even when the full path won't fit.
    if (trail.scrollWidth > trail.clientWidth || parts.length > 12) {
      const more = icon(trail,'more',14);
      trail.prepend(more);
      while (trail.scrollWidth > trail.clientWidth && trail.childElementCount > 3) more.nextElementSibling.remove();
    }
  }

  function commands(host,c,t) {
    const bar = ws(host,'sh-commands');
    function menu(kind,label) {
      const btn = ws(bar,'sh-command');
      icon(btn,kind,17);
      ws(btn,'',label);
      icon(btn,'down',11);
    }
    menu('add',t('新建','New'));
    const ops = ws(bar,'sh-ops' + (c.selected ? '' : ' sh-disabled'));
    for (const kind of ['cut','copy','paste','rename','share','delete']) icon(ops,kind,17);
    menu('sort',t('排序','Sort'));
    menu('list',t('查看','View'));
    icon(bar,'more',18);
    const details = ws(bar,'sh-details');
    icon(details,'panel',17);
    ws(details,'',t('详细信息','Details'));
  }

  function ribbon(host,c,t) {
    const files = c.panel === 'files';
    const tabs = ws(host,'sh-tabs');
    ws(tabs,'',t('文件','File'));
    ws(tabs,'',files ? t('主页','Home') : t('计算机','Computer'));
    if (files) ws(tabs,'',t('共享','Share'));
    ws(tabs,'',t('查看','View'));
    icon(tabs,'up',15);
    wi(tabs,'help');
    const strip = ws(host,'sh-ribbon');
    const group = title => {
      const item = ws(strip,'sh-ribbon-group');
      ws(item,'sh-ribbon-caption',title);
      return item;
    };
    function large(parent,kind,label) {
      const button = ws(parent,'sh-tool');
      icon(button,kind,31);
      ws(button,'',label);
    }
    function stack(parent,items) {
      const column = ws(parent,'sh-tool-column');
      for (const [kind,name] of items) {
        const item = ws(column,'sh-tool-small');
        icon(item,kind,14);
        ws(item,'',name);
      }
    }
    if (files) {
      const buffer = group(t('剪贴板','Clipboard'));
      large(buffer,'pin',t('固定到\n快速访问','Pin to Quick\naccess'));
      large(buffer,'copy',t('复制','Copy'));
      large(buffer,'pasteColor',t('粘贴','Paste'));
      stack(buffer,[['cut',t('剪切','Cut')],['doc',t('复制路径','Copy path')],['paste',t('粘贴快捷方式','Paste shortcut')]]);
      const organize = group(t('组织','Organize'));
      large(organize,'folder10',t('移动到','Move to'));
      large(organize,'folder',t('复制到','Copy to'));
      large(organize,'close',t('删除','Delete'));
      large(organize,'rename',t('重命名','Rename'));
      const create = group(t('新建','New'));
      large(create,'folder10',t('新建\n文件夹','New\nfolder'));
      stack(create,[['text',t('新建项目','New item')],['star',t('轻松访问','Easy access')]]);
      const open = group(t('打开','Open'));
      large(open,'text',t('属性','Properties'));
      stack(open,[['explorer',t('打开','Open')],['notepad',t('编辑','Edit')],['refresh',t('历史记录','History')]]);
      stack(group(t('选择','Select')),[['list',t('全部选择','Select all')],['panel',t('全部取消','Select none')],['check',t('反向选择','Invert selection')]]);
    } else {
      const location = group(t('位置','Location'));
      large(location,'text',t('属性','Properties'));
      large(location,'explorer',t('打开','Open'));
      large(location,'rename',t('重命名','Rename'));
      const network = group(t('网络','Network'));
      large(network,'network',t('访问\n媒体','Access\nmedia'));
      large(network,'shareDisk',t('映射网络\n驱动器','Map network\ndrive'));
      large(network,'folder',t('添加一个\n网络位置','Add a network\nlocation'));
      const system = group(t('系统','System'));
      large(system,'settings',t('打开设置','Open Settings'));
      stack(system,[['delete',t('卸载或更改程序','Uninstall or change a program')],['pc',t('系统属性','System properties')],['settings',t('管理','Manage')]]);
    }
  }

  function navigation(host,c,t,modern) {
    const tree = ws(host,'explorer-tree');
    function entry(kind,name,arrow,active = false,pin = false,child = false) {
      const row = ws(tree,'sh-tree-row' + (active ? ' sh-current' : '') + (child ? ' sh-child' : ''));
      const expander = ws(row,'sh-expander');
      if (arrow) icon(expander,arrow,12);
      icon(row,kind,17);
      ws(row,'sh-label',name);
      if (pin) icon(row,'pin',12);
    }
    const network = c.path?.startsWith('\\\\');
    const folders = [['pc',t('桌面','Desktop')],['downloads',t('下载','Downloads')],['text',t('文档','Documents')],['photos',t('图片','Pictures')],['music',t('音乐','Music')],['video',t('视频','Videos')]];
    if (modern) {
      entry('home',t('主文件夹','Home'));
      entry('cloud','OneDrive','next');
      ws(tree,'sh-tree-rule');
    } else entry('star',t('快速访问','Quick access'),'down');
    for (const [kind,name] of folders.slice(0,modern ? 6 : 4)) entry(kind,name,null,false,true,!modern);
    if (modern) ws(tree,'sh-tree-rule');
    else entry('cloud','OneDrive','next');
    entry('pc',pcName(t),network ? 'next' : 'down',!network && !c.path);
    if (!network) {
      if (!modern) for (const [kind,name] of folders) entry(kind,name,'next',false,false,true);
      if (c.panel === 'pc') {
        for (const d of c.drives) entry(d.path ? 'shareDisk' : 'disk',driveName(d,t),'next',false,false,true);
      } else if (/^[A-Za-z]:/.test(c.path)) {
        const letter = c.path.slice(0,2);
        entry('disk',`${t('本地磁盘','Local Disk')} (${letter})`,'next',true,false,true);
      }
    }
    entry('network',t('网络','Network'),network ? 'down' : 'next');
    if (network) entry('pc',c.path.split('\\')[2],'next',true,false,true);
  }

  function files(list,c,t,modern) {
    const head = ws(list,'sh-file-head');
    for (const name of t(['名称','修改日期','类型','大小'],['Name','Date modified','Type','Size'])) ws(head,'',name);
    if (!c.files.length) ws(list,'sh-empty',t('此文件夹为空。','This folder is empty.'));
    for (const f of c.files) {
      const row = ws(list,'file-row' + selected(c,f.name));
      const name = ws(row,'sh-file-name');
      icon(name,!modern && f.kind === 'folder' ? 'folder10' : f.kind,17);
      ws(name,'sh-label',f.name);
      for (const key of ['modified','type','size']) ws(row,'sh-label',f[key]);
    }
  }

  function driveName(d,t) {
    const label = d.name || (d.path ? '' : t('本地磁盘','Local Disk'));
    return [label,d.path && (label ? `(${d.path})` : d.path),`(${d.letter})`].filter(Boolean).join(' ');
  }

  function drives(list,c,t,modern) {
    function section(name,count) {
      const label = ws(list,'sh-section');
      icon(label,'down',13);
      ws(label,'',`${name} (${count})`);
      return ws(list,'sh-drive-grid');
    }
    if (!modern) {
      const folders = section(t('文件夹','Folders'),6);
      const names = t(['桌面','文档','下载','音乐','图片','视频'],['Desktop','Documents','Downloads','Music','Pictures','Videos']);
      ['pc','text','downloads','music','photos','video'].forEach((kind,index) => {
        const item = ws(folders,'sh-known');
        const symbol = ws(item,'sh-symbol');
        icon(symbol,'folder10',43);
        icon(symbol,kind,25);
        ws(item,'',names[index]);
      });
    }
    for (const remote of [false,true]) {
      const group = c.drives.filter(d => Boolean(d.path) === remote);
      if (!group.length && (remote || c.drives.length)) continue;
      const grid = section(remote ? t('网络位置','Network locations') : t('设备和驱动器','Devices and drives'),group.length);
      for (const d of group) {
        const item = ws(grid,'drive' + (selected(c,d.letter) || selected(c,d.name)));
        icon(item,remote ? 'shareDisk' : d.letter === 'C:' ? 'windowsDisk' : 'disk',46);
        const details = ws(item,'sh-drive-info');
        ws(details,'sh-label',driveName(d,t));
        const meter = ws(details,'sh-meter');
        const fill = ws(meter,d.free < d.size * .1 ? 'sh-low' : '');
        fill.style.width = `${100 * (1 - d.free/d.size)}%`;
        ws(details,'sh-capacity',t(`${d.free} GB 可用，共 ${d.size} GB`,`${d.free} GB free of ${d.size} GB`));
      }
    }
  }

  function mapDrive(host,c,t) {
    const {letter,path,reconnect,other} = c.mapping;
    const sheet = ws(host,'map-drive');
    const form = ws(sheet,'sh-map-body');
    if (c.frame === 'workspace') {
      ws(form,'sh-map-title',t('你想映射哪个网络文件夹?','What network folder would you like to map?'));
      ws(form,'sh-map-intro',t('指定连接的驱动器号和文件夹。','Specify the drive letter for the connection and the folder that you want to connect to.'));
    }
    const pair = ws(form,'sh-map-fields');
    ws(pair,'',t('驱动器(D):','Drive:'));
    const drive = ws(pair,'sh-combo sh-letter',letter);
    icon(drive,'down',14);
    ws(pair,'',t('文件夹(O):','Folder:'));
    const field = ws(pair,'sh-combo sh-path');
    ws(field,'sh-label',path);
    icon(field,'down',14);
    ws(pair,'sh-button',t('浏览(B)...','Browse...'));
    ws(pair,'sh-example',t('示例: \\\\服务器\\共享名','Example: \\\\server\\share'));
    for (const [state,label] of [[reconnect,t('登录时重新连接(R)','Reconnect at sign-in')],[other,t('使用其他凭据连接(C)','Connect using different credentials')]]) {
      const check = ws(pair,'sh-choice');
      const tick = ws(check,'sh-tick');
      if (state) icon(tick,'check',12);
      ws(check,'',label);
    }
    if (c.frame !== 'none') {
      ws(form,'sh-map-link',t('连接到可用于存储文档和图片的网站。','Connect to a Web site that you can use to store your documents and pictures.'));
      const buttons = ws(sheet,'sh-map-footer');
      ws(buttons,'sh-button sh-default',t('完成(F)','Finish'));
      ws(buttons,'sh-button',t('取消','Cancel'));
    }
  }

  function explorer(root,c,t,modern) {
    if (c.panel === 'map') return mapDrive(root,c,t);
    if (c.frame !== 'none') {
      const bar = ws(root,'explorer-bar');
      if (c.frame === 'workspace') {
        if (modern) commands(bar,c,t);
        else ribbon(bar,c,t);
      }
      address(bar,c,t,modern);
    }
    const main = ws(root,'sh-main');
    if (c.frame === 'workspace') navigation(main,c,t,modern);
    const list = ws(main,'file-list');
    if (c.panel === 'pc') drives(list,c,t,modern);
    else files(list,c,t,modern);
    if (c.frame === 'workspace') {
      const count = c.panel === 'pc' ? c.drives.length + (modern ? 0 : 6) : c.files.length;
      const status = ws(root,'sh-status');
      ws(status,'', t(`${count} 个项目`,`${count} item${count === 1 ? '' : 's'}`));
      if (c.selected) ws(status,'',t('选中 1 个项目','1 item selected'));
      icon(status,'list',17);
      icon(status,'pic',16);
    }
  }

  window.buildClientShell = (host,c) => {
    const t = (zh,en) => c.locale === 'zh-CN' ? zh : en;
    const modern = c.version === '11';
    const cls = c.view === 'desktop' ? 'win-desktop' : c.view === 'login' ? 'sign-in' : 'explorer';
    const root = ws(host,`client-shell ${cls} ${modern ? 'sh-modern' : 'sh-classic'}`);
    root.dataset.frame = c.frame;
    if (c.view === 'explorer') return explorer(root,c,t,modern);
    window.clientShellArt.wallpaper(ws(root,'sh-scenery'),modern);
    if (c.view === 'login') signIn(root,c,t,modern);
    else desktop(root,c,t,modern);
  };
})();
