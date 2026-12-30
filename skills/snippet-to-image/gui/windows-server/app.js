"use strict";

function ws(parent, className, text=null, tag='div') {
  const el = document.createElement(tag);
  el.className = className;
  if (text !== null) el.textContent = text;
  parent.append(el);
  return el;
}

function eventTile(host,c) {
  const t = (zh,en) => c.locale === 'zh-CN' ? zh : en;
  const tile = ws(host,'event-tile');
  if (c.frame === 'workspace') {
    const title = ws(tile,'event-title');
    wi(title,'document',24);
    ws(title,'',t('事件','EVENTS'));
    ws(title,'event-tasks',t('任务  ▾','TASKS  ▾'));
  }
  if (c.frame !== 'none') {
    const filter = ws(tile,'event-tools');
    ws(filter,'event-filter',t('筛选','Filter'));
    ws(filter,'',t(`事件总数: ${c.events.length}`,`Events total: ${c.events.length}`));
    wi(filter,'refresh');
  }
  const columns = [['machine','服务器名称','Server Name'],['id','事件 ID','Event ID'],['level','级别','Level'],
                   ['source','来源','Source'],['log','日志','Log'],['time','日期和时间','Date and Time']];
  const list = ws(tile,'event-list');
  const line = ws(list,'event-head');
  for (const [,zh,en] of columns) ws(line,'',t(zh,en));
  c.events.forEach((event,i) => {
    const row = ws(list,'event-row' + (i === 0 ? ' selected' : ''));
    for (const [key] of columns) ws(row,'',event[key] || '');
  });
  const first = c.events[0];
  if (first.message) {
    const detail = ws(tile,'event-message');
    ws(detail,'event-name',t(`事件 ${first.id}，${first.source}`,`Event ${first.id}, ${first.source}`));
    ws(detail,'event-text',first.message);
  }
}

function connections(host, c) {
  const t = (zh,en) => c.locale === 'zh-CN' ? zh : en;
  if (c.frame === 'workspace') {
    const path = ws(host,'net-path');
    ws(path,'net-back','←　→　↑');
    const crumbs = ws(path,'net-crumbs');
    wi(crumbs,'network');
    for (const name of [t('控制面板','Control Panel'),t('网络和 Internet','Network and Internet'), t('网络连接','Network Connections')]) {
      ws(crumbs,'','›');
      ws(crumbs,'',name);
    }
    ws(path,'net-search',t('搜索 网络连接','Search Network Connections'));
  }
  if (c.frame !== 'none') {
    const tools = ws(host,'net-tools');
    for (const label of [t('组织 ▾','Organize ▾'),t('禁用此网络设备','Disable this network device'),
                         t('诊断此连接','Diagnose this connection'),t('重命名此连接','Rename this connection'),
                         t('查看此连接的状态','View status of this connection')]) ws(tools,'',label);
    wi(tools,'help');
  }
  const list = ws(host,'net-adapters');
  for (const a of c.adapters) {
    const item = ws(list,'net-adapter' + (a.name === c.selected ? ' selected' : ''));
    wi(item,'network',48);
    const labels = ws(item,'');
    ws(labels,'',a.name);
    ws(labels,'',a.network);
    ws(labels,'',a.description);
  }
  if (c.frame === 'workspace') ws(host,'net-count',t(`${c.adapters.length} 个项目　　选中 1 个项目`,`${c.adapters.length} items　　1 item selected`));
}

window.renderWindowsServer = async c => {
  const host = document.getElementById('workspace');
  document.documentElement.lang = c.locale;
  host.style.width = `${c.width}px`;
  host.style.fontFamily = await sessionFont(c.font, '"Segoe UI", "Microsoft YaHei", Arial, sans-serif', 'Windows Server');
  host.style.fontSize = `${c.fontSize}px`;
  host.style.lineHeight = `calc(1.35em + ${c.lineGap}px)`;
  host.dataset.frame = c.frame;
  host.dataset.view = c.view;
  if (c.panel === 'events') eventTile(host,c);
  else if (['dashboard','roles'].includes(c.view)) buildManager(host,c);
  else if (['dns','dhcp','ad','gpo'].includes(c.view)) buildMmc(host,c);
  else if (c.view === 'iis') buildIis(host,c);
  else if (c.view === 'ipv4' && c.panel === 'connections') connections(host,c);
  else buildProperties(host,c);
  await document.fonts.ready;
  return [];
};
