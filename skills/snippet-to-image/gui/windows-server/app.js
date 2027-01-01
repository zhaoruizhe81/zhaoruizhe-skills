"use strict";

function eventTile(host,c) {
  const t = SnippetUI.translator(c);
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

window.renderWindowsServer = async c => {
  const host = SnippetUI.workspace(c, 'windows-server');
  await SnippetUI.typography(host, c, 'Windows Server');
  if (c.panel === 'events') eventTile(host,c);
  else if (['dashboard','roles'].includes(c.view)) buildManager(host,c);
  else if (['dns','dhcp','ad','gpo'].includes(c.view)) buildMmc(host,c);
  else if (c.view === 'iis') buildIis(host,c);
  else if (c.view === 'ipv4' && c.panel === 'connections') connections(host,c);
  else buildProperties(host,c);
  await document.fonts.ready;
  return [];
};
