"use strict";

(() => {
  const icon = window.clientSystemIcon;
  const pct = value => Number.isFinite(value) ? `${value}%` : '';
  const bool = (value,yes,no) => value === true ? yes : value === false ? no : '';

  function processName(parent, item) {
    const name = item.name || '';
    const cell = ws(parent,'cs-name');
    if (item.kind && /\(\d+\)$/.test(name)) icon(cell,'next',11);
    const images = [
      [/任务管理器|task(manager| manager|mgr)/i,'task'], [/explorer|资源管理器/i,'folder'],
      [/edge|浏览器/i,'browser'], [/notepad|记事本/i,'notes'], [/onedrive/i,'cloud'],
      [/terminal|终端|命令提示符|cmd|powershell|console/i,'terminal'],
      [/defender|windows security|安全中心/i,'shield'], [/service host|服务主机/i,'modules'],
      [/settings|设置/i,'settings']
    ];
    const key = images.find(([pattern]) => pattern.test(name))?.[1];
    icon(cell,key || (item.kind === 'system' ? 'modules' : 'windowBox'));
    ws(cell,'cs-label',name);
  }

  function processes(parent,c,t) {
    const rows = c.processes || [], stats = c.stats || {};
    const list = ws(parent,'task-list');
    const header = ws(list,'cs-columns');
    ws(header,'cs-sort',t('名称','Name'));
    ws(header,'',t('状态','Status'));
    const metrics = [['cpu','CPU','%',100],['memory',t('内存','Memory'),' MB',2048],
                     ['disk',t('磁盘','Disk'),' MB/s',50],['network',t('网络','Network'),' Mbps',100]];
    for (const [key,label] of metrics) {
      const cell = ws(header,'cs-total');
      ws(cell,'',pct(stats[key]));
      ws(cell,'',label);
    }
    const groups = [['app',t('应用','Apps')],['background',t('后台进程','Background processes')],
                    ['system',t('Windows 进程','Windows processes')]];
    const selected = c.selected && rows.find(item => item.name === c.selected);
    for (const [kind,title] of groups) {
      const items = rows.filter(item => item.kind === kind);
      if (!items.length) continue;
      const group = ws(list,'cs-group');
      ws(group,'cs-heading',`${title} (${items.length})`);
      for (const _ of metrics) ws(group,'cs-empty');
      for (const item of items) {
        const row = ws(list,'process-row' + (selected === item ? ' selected' : ''));
        processName(row,item);
        const status = ws(row,'cs-status');
        ws(status,'',item.status);
        if (/^(效率模式|efficiency mode)$/i.test(item.status)) icon(status,'leaf');
        for (const [key,,unit,range] of metrics) {
          const value = item[key];
          const cell = ws(row,'cs-metric');
          if (!Number.isFinite(value)) continue;
          cell.textContent = value.toLocaleString(c.locale,{maximumFractionDigits:3}) + unit;
          cell.style.setProperty('--heat',Math.min(1,Math.sqrt(value/range)));
        }
      }
    }
  }

  function startup(parent,c,t,selected) {
    const list = ws(parent,'startup-list');
    const header = ws(list,'cs-columns');
    ws(header,'cs-sort',t('名称','Name'));
    ws(header,'',t('发布者','Publisher'));
    ws(header,'',t('状态','Status'));
    ws(header,'',t('启动影响','Startup impact'));
    for (const item of c.startup || []) {
      const row = ws(list,'startup-row' + (item === selected ? ' selected' : ''));
      processName(row,item);
      ws(row,'',item.publisher);
      ws(row,'',bool(item.enabled,t('已启用','Enabled'),t('已禁用','Disabled')));
      ws(row,'',item.impact);
    }
  }

  function chart(parent,history,mini=false) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
    svg.setAttribute('class',mini ? 'cs-mini' : 'cpu-graph');
    svg.setAttribute('viewBox','0 0 600 100');
    svg.setAttribute('preserveAspectRatio','none');
    parent.append(svg);
    function path(d,className) {
      const line = document.createElementNS(svg.namespaceURI,'path');
      line.setAttribute('d',d);
      line.setAttribute('class',className);
      line.setAttribute('vector-effect','non-scaling-stroke');
      svg.append(line);
    }
    if (!mini) {
      let grid = '';
      for (let x=30;x<600;x+=30) grid += `M${x} 0v100`;
      for (let y=10;y<100;y+=10) grid += `M0 ${y}h600`;
      path(grid,'cs-grid');
    }
    // One-second samples end at the right edge. Leave the unobserved interval blank.
    if (!history.length) return;
    const start = 600 - (history.length-1)*10;
    const points = history.map((v,i) => `${start+i*10} ${100-v}`).join('L');
    if (history.length > 1) path(`M${points}V100H${start}Z`,'cs-fill');
    path(`M${points}` + (history.length === 1 ? 'h-.1' : ''),'cs-line');
  }

  function performance(parent,c,t) {
    const body = ws(parent,'performance');
    const s = c.stats || {}, history = s.history || [];
    if (c.frame !== 'none') {
      const sidebar = ws(body,'cs-resources');
      for (const [key,label] of [['cpu','CPU'],['memory',t('内存','Memory')],['disk',t('磁盘','Disk')],['network',t('网络','Network')]]) {
        const entry = ws(sidebar,`cs-resource cs-${key}`);
        if (key === 'cpu') chart(entry,history,true);
        else {
          const preview = ws(entry,'cs-mini');
          if (Number.isFinite(s[key])) ws(preview,'cs-current').style.height = pct(s[key]);
        }
        const text = ws(entry,'');
        ws(text,'',label);
        ws(text,'cs-muted',[pct(s[key]),key === 'cpu' && s.speed].filter(Boolean).join('  '));
      }
    }
    const details = ws(body,'cs-graph-panel');
    const title = ws(details,'cs-between');
    ws(title,'cs-cpu-title','CPU');
    ws(title,'cs-processor',c.system?.processor);
    const scale = ws(details,'cs-between cs-muted');
    ws(scale,'',t('% 利用率','% Utilization'));
    ws(scale,'','100%');
    chart(details,history);
    const time = ws(details,'cs-between cs-muted');
    ws(time,'',t('60 秒','60 seconds'));
    ws(time,'','0');
    const counters = ws(details,'cs-counters');
    for (const [label,value] of [[t('利用率','Utilization'),pct(s.cpu)],[t('速度','Speed'),s.speed],
      [t('进程','Processes'),s.processes],[t('线程','Threads'),s.threads],[t('句柄','Handles'),s.handles],
      [t('正常运行时间','Up time'),s.uptime]]) {
      const metric = ws(counters,'');
      ws(metric,'cs-muted',label);
      ws(metric,'cs-counter',value);
    }
  }

  function tasks(root,c,t,modern) {
    const tabs = [ ['processes',t('进程','Processes')],['performance',t('性能','Performance')],
      ['history',t('应用历史记录','App history')],['startup',modern ? t('启动应用','Startup apps') : t('启动','Startup')],
      ['users',t('用户','Users')],['details',t('详细信息','Details')],['services',t('服务','Services')] ];
    const selected = c.selected && c.startup?.find(item => item.name === c.selected);
    const action = c.panel === 'startup' ? (selected?.enabled === false ? t('启用','Enable') : t('禁用','Disable')) : t('结束任务','End task');
    const actionable = c.panel === 'startup' ? typeof selected?.enabled === 'boolean' : !!c.selected;
    const shell = ws(root,'cs-tasks');
    if (modern && c.frame === 'workspace') {
      const nav = ws(shell,'cs-rail');
      for (const [key,label] of [['menu',t('导航','Navigation')],...tabs,['settings',t('设置','Settings')]]) {
        const item = ws(nav,key === c.panel ? 'cs-active' : '');
        icon(item,key,18);
        item.setAttribute('aria-label',label);
      }
    }
    const pane = ws(shell,'cs-task-pane');
    if (c.frame !== 'none' && modern) {
      const tools = ws(pane,'cs-tools');
      ws(tools,'cs-page-name',tabs.find(([key]) => key === c.panel)[1]);
      const commands = [['run',t('运行新任务','Run new task'),true]];
      if (c.panel !== 'performance') commands.push([selected?.enabled === false ? 'check' : 'stop',action,actionable]);
      if (c.panel === 'processes') commands.push(['leaf',t('效率模式','Efficiency mode'),false]);
      for (const [key,label,enabled] of commands) {
        const command = ws(tools,'cs-command' + (enabled ? '' : ' cs-disabled'));
        icon(command,key);
        ws(command,'',label);
      }
      icon(tools,'more',19);
    } else if (c.frame !== 'none') {
      if (c.frame === 'workspace') {
        const menu = ws(pane,'cs-menu');
        for (const label of [t('文件(F)','File'),t('选项(O)','Options'),t('查看(V)','View')]) ws(menu,'',label);
      }
      const bar = ws(pane,'cs-tabs');
      for (const [key,label] of tabs) ws(bar,key === c.panel ? 'cs-active' : '',label);
    }
    if (c.panel === 'performance') performance(pane,c,t);
    else if (c.panel === 'startup') startup(pane,c,t,selected);
    else processes(pane,c,t);
    if (!modern && c.frame === 'workspace') {
      const foot = ws(pane,'cs-task-footer');
      icon(foot,'expand',19);
      ws(foot,'',t('简略信息(D)','Fewer details'));
      if (c.panel === 'performance') {
        icon(foot,'startup');
        ws(foot,'cs-link',t('打开资源监视器','Open Resource Monitor'));
      } else ws(foot,'cs-task-action' + (actionable ? '' : ' cs-disabled'),action);
    }
  }

  function settingsNav(root,c,t,modern) {
    const sidebar = ws(root,'settings-nav');
    const network = c.panel === 'network';
    const home = t('主页','Home');
    const system = t('系统','System');
    const section = network ? t('网络和 Internet',modern ? 'Network & internet' : 'Network & Internet') : system;
    const compact = ws(sidebar,'cs-compact');
    icon(compact,'menu',18);
    if (modern) {
      const profile = ws(sidebar,'cs-profile');
      icon(ws(profile,'cs-avatar'),'avatar',38);
      const text = ws(profile,'');
      ws(text,'cs-user',c.user);
      ws(text,'cs-muted',c.domain);
    } else {
      const link = ws(sidebar,'cs-home');
      icon(link,'home',18);
      ws(link,'',home);
    }
    const search = ws(sidebar,'cs-settings-search');
    ws(search,'',t('查找设置','Find a setting'));
    icon(search,'search',15);
    if (!modern) ws(sidebar,'cs-section',section);
    const categories = [
      ['home11',home],['screen',system],['bluetooth',t('蓝牙和其他设备','Bluetooth & devices')],
      ['wifi11',t('网络和 Internet','Network & internet')],['brush',t('个性化','Personalization')],
      ['apps',t('应用','Apps')],['figure',t('帐户','Accounts')],['region',t('时间和语言','Time & language')],
      ['gaming',t('游戏','Gaming')],['access',t('辅助功能','Accessibility')],
      ['shield',t('隐私和安全性','Privacy & security')],['refresh',t('Windows 更新','Windows Update')]
    ];
    const devices = [
      ['display',t('显示','Display')],['sound',t('声音','Sound')],['alerts',t('通知和操作','Notifications & actions')],
      ['focus',t('专注助手','Focus assist')],['power',t('电源和睡眠','Power & sleep')],['storage',t('存储','Storage')],
      ['tablet',t('平板电脑','Tablet')],['multiple',t('多任务处理','Multitasking')],
      ['project',t('投影到此电脑','Projecting to this PC')],['desktop',t('远程桌面','Remote Desktop')],['info',t('关于','About')]
    ];
    const connections = [
      ['status',t('状态','Status')],['wifi',t('WLAN','Wi-Fi')],['ethernet',t('以太网','Ethernet')],['dial',t('拨号','Dial-up')],
      ['vpn','VPN'],['plane',t('飞行模式','Airplane mode')],['hotspot',t('移动热点','Mobile hotspot')],['proxy',t('代理','Proxy')]
    ];
    const wireless = /wlan|wi-?fi|无线/i.test(c.adapter?.name);
    const active = modern ? (network ? 'wifi11' : 'screen') : (network ? (wireless ? 'wifi' : 'ethernet') : 'info');
    for (const [key,label] of modern ? categories : network ? connections : devices) {
      const row = ws(sidebar,'cs-nav-row' + (key === active ? ' cs-active' : ''));
      icon(row,key,modern ? 19 : 17);
      ws(row,'',label);
    }
  }

  function properties(host,rows) {
    const list = ws(host,'cs-properties');
    for (const [label,value] of rows) {
      ws(list,'',label);
      ws(list,'cs-value',value);
    }
  }

  function about(parent,c,t,modern) {
    const sys = c.system || {};
    const rename = t('重命名这台电脑','Rename this PC');
    if (modern) {
      const device = ws(parent,'cs-device');
      ws(device,'cs-computer',c.computer);
      ws(device,'cs-button',rename);
    }
    const hardware = [
      [t('设备名称','Device name'),c.computer],[t('处理器','Processor'),sys.processor],
      [t('机带 RAM','Installed RAM'),sys.ram],[t('设备 ID','Device ID'),sys.deviceId],
      [t('产品 ID','Product ID'),sys.productId],[t('系统类型','System type'),sys.architecture]
    ];
    if (c.domain) hardware.push([t('域','Domain'),c.domain]);
    const software = [
      [t('版本','Edition'),sys.edition],[t('版本号','Version'),sys.release],
      [t('安装日期','Installed on'),sys.installed],[t('操作系统版本','OS build'),sys.build]
    ];
    for (const [key,title,rows,symbol] of [
      ['device-specs',t('设备规格','Device specifications'),hardware,'info'],
      ['windows-specs',t('Windows 规格','Windows specifications'),software,'windows']
    ]) {
      const block = ws(parent,`cs-block ${key}`);
      const header = ws(block,'cs-block-title');
      if (modern) icon(header,symbol,20);
      ws(header,'',title);
      if (modern) {
        ws(header,'cs-button',t('复制','Copy'));
        icon(header,'expand',14);
      }
      properties(block,rows);
      if (!modern) {
        ws(block,'cs-button',t('复制','Copy'));
        if (key === 'device-specs') ws(block,'cs-button',rename);
      }
      if (modern && key === 'device-specs') {
        const related = ws(block,'cs-related');
        ws(related,'',t('相关链接','Related links'));
        ws(related,'cs-link',t('域或工作组','Domain or workgroup'));
        ws(related,'cs-link',t('系统保护','System protection'));
        ws(related,'cs-link',t('高级系统设置','Advanced system settings'));
      }
      if (key === 'windows-specs') {
        ws(block,'cs-link',t('Microsoft 服务协议','Microsoft Services Agreement'));
        ws(block,'cs-link',t('Microsoft 软件许可条款','Microsoft Software License Terms'));
      }
    }
  }

  function network(parent,c,t,modern) {
    const a = c.adapter || {};
    const block = ws(parent,'settings-network cs-block');
    const title = ws(block,'cs-block-title');
    if (modern) {
      icon(title,/wlan|wi-?fi|无线/i.test(a.name) ? 'wifi' : 'ethernet',21);
      ws(title,'',a.name);
      icon(title,'expand',14);
    } else ws(title,'',t('IP 设置','IP settings'));
    const assignments = [[t('IP 分配','IP assignment'),a.automatic],[t('DNS 服务器分配','DNS server assignment'),a.dnsAuto]];
    for (const [label,automatic] of assignments) {
      const line = ws(block,'cs-assignment');
      ws(line,'',label);
      ws(line,'cs-value',bool(automatic,t('自动 (DHCP)','Automatic (DHCP)'),t('手动','Manual')));
      if (modern) ws(line,'cs-button',t('编辑','Edit'));
    }
    if (!modern) {
      ws(block,'cs-button',t('编辑','Edit'));
      ws(block,'cs-block-title',t('属性','Properties'));
    }
    const rows = [
      [t('网络名称','Network name'),a.network],[t('链接速度(接收/传输)','Link speed (Receive/Transmit)'),a.speed],
      [t('IPv4 地址','IPv4 address'),a.ip],[t('IPv4 子网掩码','IPv4 subnet mask'),a.mask],
      [t('IPv4 默认网关','IPv4 default gateway'),a.gateway],
      [t('IPv4 DNS 服务器','IPv4 DNS servers'),[a.dns,a.alternate].filter(Boolean).join('\n')],
      [t('描述','Description'),a.description],[t('物理地址 (MAC)','Physical address (MAC)'),a.mac]
    ];
    if (!modern) rows.unshift([t('名称','Name'),a.name]);
    const details = ws(block,'cs-adapter-data');
    properties(details,rows);
    ws(details,'cs-button',t('复制','Copy'));
  }

  function settings(root,c,t,modern) {
    const shell = ws(root,'cs-settings');
    if (c.frame === 'workspace') settingsNav(shell,c,t,modern);
    const main = ws(shell,'cs-settings-main');
    const isAbout = c.panel === 'about';
    if (c.frame !== 'none') {
      const title = ws(main,'cs-settings-title');
      if (modern) {
        ws(title,isAbout ? '' : 'cs-network-path',isAbout ? t('系统','System') : t('网络和 Internet','Network & internet'));
        icon(title,'next',17);
      }
      ws(title,'',isAbout ? t('关于','About') : modern ? t('查看其他属性','View additional properties') : c.adapter?.network);
    }
    if (isAbout) about(main,c,t,modern);
    else network(main,c,t,modern);
  }

  function controlToolbar(root,c,t,large) {
    if (c.frame === 'workspace') {
      const toolbar = ws(root,'cs-panel-toolbar');
      for (const key of ['back','forward','down','up']) icon(toolbar,key,key === 'down' ? 11 : 17);
      const address = ws(toolbar,'cs-address');
      icon(address,'panel');
      icon(address,'next',10);
      ws(address,'',t('控制面板','Control Panel'));
      icon(address,'next',10);
      if (large) {
        ws(address,'',t('所有控制面板项','All Control Panel Items'));
        icon(address,'next',10);
      }
      icon(address,'down',13);
      icon(address,'reload');
      const search = ws(toolbar,'cs-panel-search');
      ws(search,'',t('搜索控制面板','Search Control Panel'));
      icon(search,'search',15);
    }
    if (c.frame !== 'none') {
      const title = ws(root,'cs-panel-title');
      ws(title,'',t('调整计算机的设置',"Adjust your computer's settings"));
      ws(title,'cs-by',t('查看方式','View by') + t('：',':'));
      ws(title,'cs-link',large ? t('大图标','Large icons') : t('类别','Category'));
      icon(title,'down',10);
    }
  }

  const categories = [
    ['security','系统和安全','System and Security',
      ['查看计算机状态',"Review your computer's status"],
      ['通过文件历史记录保存你的文件备份副本','Save backup copies of your files with File History'],
      ['备份和还原(Windows 7)','Backup and Restore (Windows 7)']],
    ['net','网络和 Internet','Network and Internet',['查看网络状态和任务','View network status and tasks']],
    ['printer','硬件和声音','Hardware and Sound',['查看设备和打印机','View devices and printers'],
      ['添加设备','Add a device'],['调整常用移动设置','Adjust commonly used mobility settings']],
    ['programs','程序','Programs',['卸载程序','Uninstall a program']],
    ['figure','用户帐户','User Accounts',['更改帐户类型','Change account type']],
    ['appearance','外观和个性化','Appearance and Personalization'],
    ['region','时钟和区域','Clock and Region',['更改日期、时间或数字格式','Change date, time, or number formats']],
    ['access','轻松使用','Ease of Access',['让 Windows 建议设置','Let Windows suggest settings'],['优化视频显示','Optimize visual display']]
  ];

  const largeIcons = [
    ['autoplay','自动播放','AutoPlay'],['backup','备份和还原(Windows 7)','Backup and Restore (Windows 7)'],
    ['bitlocker','BitLocker 驱动器加密','BitLocker Drive Encryption'],['appearance','颜色管理','Color Management'],
    ['lock','凭据管理器','Credential Manager'],['calendar','日期和时间','Date and Time'],
    ['defaultApp','默认程序','Default Programs'],['device','设备管理器','Device Manager'],
    ['printer','设备和打印机','Devices and Printers'],['access','轻松使用设置中心','Ease of Access Center'],
    ['folderOptions','文件资源管理器选项','File Explorer Options'],['fileHistory','文件历史记录','File History'],
    ['fonts','字体','Fonts'],['indexing','索引选项','Indexing Options'],['internet','Internet 选项','Internet Options'],
    ['keyboard','键盘','Keyboard'],['mouse','鼠标','Mouse'],['share','网络和共享中心','Network and Sharing Center'],
    ['phone','电话和调制解调器','Phone and Modem'],['battery','电源选项','Power Options'],
    ['programs','程序和功能','Programs and Features'],['recovery','恢复','Recovery'],['region','区域','Region'],
    ['remote','RemoteApp 和桌面连接','RemoteApp and Desktop Connections'],['flag','安全和维护','Security and Maintenance'],
    ['speaker','声音','Sound'],['mic','语音识别','Speech Recognition'],['stack','存储空间','Storage Spaces'],
    ['refresh','同步中心','Sync Center'],['system','系统','System'],['taskbar','任务栏和导航','Taskbar and Navigation'],
    ['troubleshoot','疑难解答','Troubleshooting'],['group','用户帐户','User Accounts'],
    ['firewall','Windows Defender 防火墙','Windows Defender Firewall'],['mobility','Windows 移动中心','Windows Mobility Center'],
    ['work','工作文件夹','Work Folders']
  ];

  function control(root,c,t,modern) {
    const large = c.panel === 'icons';
    const panel = ws(root,'control-panel ' + (large ? 'cs-large' : 'cs-category'));
    controlToolbar(panel,c,t,large);
    const list = ws(panel,'cs-panel-items');
    const selected = (zh,en) => c.selected && [zh,en].includes(c.selected);
    if (large) {
      const tools = modern ? ['modules','Windows 工具','Windows Tools'] : ['modules','管理工具','Administrative Tools'];
      const sorter = new Intl.Collator(c.locale);
      const entries = [...largeIcons,tools].sort((a,b) => sorter.compare(t(a[1],a[2]),t(b[1],b[2])));
      for (const [key,zh,en] of entries) {
        const item = ws(list,'control-item' + (selected(zh,en) ? ' selected' : ''));
        icon(item,key,32);
        ws(item,'',t(zh,en));
      }
      return;
    }
    const columns = [ws(list,'cs-panel-column'),ws(list,'cs-panel-column')];
    categories.forEach(([key,zh,en,...links],index) => {
      const item = ws(columns[index < 4 ? 0 : 1],'control-item' + (selected(zh,en) ? ' selected' : ''));
      const legacy = {security:'shield',figure:'group',net:'network'};
      icon(item,modern ? key : legacy[key] || key,48);
      const body = ws(item,'');
      ws(body,'cs-category-name',t(zh,en));
      for (const [cn,us] of links) {
        const line = ws(body,'cs-link' + (selected(cn,us) ? ' selected' : ''));
        if (key === 'figure') wi(line,'shield',15);
        ws(line,'',t(cn,us));
      }
    });
  }

  window.buildClientSystem = (host,c) => {
    const t = (zh,en) => c.locale === 'zh-CN' ? zh : en;
    const modern = c.version === '11';
    const root = ws(host,'wc-system' + (modern ? ' cs-modern' : ''));
    if (c.view === 'tasks') tasks(root,c,t,modern);
    else if (c.view === 'settings') settings(root,c,t,modern);
    else {
      control(root,c,t,modern);
      if (c.selected && !root.querySelector('.control-panel .selected')) {
        throw new Error(`--node does not match a control panel item: ${c.selected}`);
      }
    }
  };
})();
