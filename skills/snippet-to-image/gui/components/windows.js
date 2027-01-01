"use strict";

const ws = SnippetUI.element;

function connections(host, c) {
  const t = SnippetUI.translator(c);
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
