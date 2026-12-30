"use strict";

(() => {
  function header(host, c, site, t) {
    const path = ws(host,'iis-path');
    ws(path,'iis-back','←　→');
    const crumbs = ws(path,'iis-crumbs');
    wi(crumbs,site ? 'globe' : 'site');
    for (const text of [c.server,t('网站','Sites'),site?.name].filter(Boolean)) {
      ws(crumbs,'','▸');
      ws(crumbs,'',text);
    }
    ws(crumbs,'','▸');
    wi(path,'refresh');
    wi(path,'help',17);
    ws(host,'iis-menu',t('文件(F)　　 视图(V)　　 帮助(H)','File　　 View　　 Help'));
  }

  function connections(root,c,site,t) {
    const tree = ws(root,'iis-connections');
    ws(tree,'iis-side-title',t('连接','Connections'));
    const tools = ws(tree,'iis-tools');
    for (const name of ['site','document','folder','globe']) wi(tools,name);
    function row(level,icon,text,expanded=null,current=false) {
      const line = ws(tree,'iis-node');
      line.style.paddingLeft = `${4 + 17*level}px`;
      ws(line,'iis-chevron',expanded === null ? '' : expanded ? '⌄' : '›');
      const item = ws(line,current ? 'iis-active-node' : '');
      wi(item,icon);
      ws(item,'',text,'span');
    }
    row(0,'site',t('起始页','Start Page'));
    row(0,'dns',c.server,true);
    row(1,'document',t('应用程序池','Application Pools'));
    row(1,'folder',t('网站','Sites'),true,!site);
    for (const entry of c.sites) row(2,'globe',entry.name,false,site === entry);
  }

  function actions(root,c,selected,t) {
    const aside = ws(root,'iis-actions');
    ws(aside,'iis-side-title',t('操作','Actions'));
    const group = text => ws(aside,'iis-action-group',text);
    function command(icon,text,disabled=false) {
      const line = ws(aside,'iis-command'+(disabled?' disabled':''));
      if (icon) wi(line,icon);
      ws(line,'',text);
    }
    if (c.panel === 'documents') {
      command('document',t('添加...','Add...'));
      command('arrow',t('返回到“功能”视图','Back to Features View'));
    } else {
      if (c.panel === 'sites') {
        command('site',t('添加网站...','Add Website...'));
        command('refresh',t('刷新','Refresh'));
      }
      if (selected) {
        group(t('编辑网站','Edit Site'));
        command('folder',t('浏览','Explore'));
        command('document',t('编辑权限...','Edit Permissions...'));
        command('',t('绑定...','Bindings...'));
        command('',t('基本设置...','Basic Settings...'));
        group(t('管理网站','Manage Website'));
        command('refresh',t('重新启动','Restart'),selected.state === 'stopped');
        command('start',t('启动','Start'),selected.state === 'started');
        command('stop',t('停止','Stop'),selected.state === 'stopped');
        if (selected.bindings.length) group(t('浏览网站','Browse Website'));
        for (const b of selected.bindings) command('globe',t('浏览 ','Browse ')+bindingText(b));
        command('',t('高级设置...','Advanced Settings...'));
      }
    }
    command('help',t('帮助','Help'));
  }

  function filter(host,t,home) {
    const strip = ws(host,'iis-filter');
    ws(strip,'',t('筛选:','Filter:'));
    ws(strip,'iis-combo','');
    ws(strip,'iis-muted',t('开始(G)','Go'));
    wi(strip,'document');
    ws(strip,'',t('全部显示(A)','Show All'));
    ws(strip,'',t('分组依据:','Group by:'));
    ws(strip,'iis-combo',home ? t('区域','Area') : t('不进行分组','No grouping'));
    ws(strip,'','▦ ▾');
  }

  function row(host,cls,cells,icon) {
    const line = ws(host,'iis-row '+cls);
    cells.forEach((text,i) => {
      const cell = ws(line,'iis-cell');
      if (!i && icon) wi(cell,icon);
      ws(cell,'',text,'span');
    });
    return line;
  }

  function bindingText(b) {
    return `${b.host || b.ip}:${b.port} (${b.protocol})`;
  }

  function siteList(host,c,t) {
    const table = ws(host,'iis-grid iis-sites');
    row(table,'iis-heading',[t('名称','Name'),'ID',t('状态','Status'),t('绑定','Binding'),t('路径','Path')]);
    for (const site of c.sites) {
      const started = t('已启动','Started');
      const status = site.state === 'started' ? started : site.state === 'stopped' ? t('已停止','Stopped') : site.state;
      const protocols = [...new Set(site.bindings.map(b=>b.protocol))];
      const suffix = status && protocols.length ? ` (${protocols.join(', ')})` : '';
      const line = row(table,'iis-site'+(site.name === c.selected?' selected':''),
        [site.name,site.id,status+suffix,site.bindings.map(bindingText).join(', '),site.path],'globe');
      line.dataset.name = site.name;
    }
  }

  function features(host,t) {
    const panel = ws(host,'iis-features');
    const entries = [
      ['headers','HTTP 响应标头','HTTP Response Headers'], ['mime','MIME 类型','MIME Types'],
      ['lock','SSL 设置','SSL Settings'], ['network','处理程序映射','Handler Mappings'],
      ['error','错误页','Error Pages'], ['modules','模块','Modules'], ['gpo','默认文档','Default Document'],
      ['folder','目录浏览','Directory Browsing'], ['shield','请求筛选','Request Filtering'], ['log','日志','Logging'],
      ['user','身份验证','Authentication'], ['cache','输出缓存','Output Caching'], ['compression','压缩','Compression']
    ];
    const group = (name,items) => {
      ws(panel,'iis-feature-heading',name);
      const grid = ws(panel,'iis-icons');
      for (const [icon,zh,en] of items) {
        const item = ws(grid,'iis-feature');
        wi(item,icon,32);
        ws(item,'',t(zh,en));
      }
    };
    group('IIS',entries);
    group(t('管理','Management'),[['config','配置编辑器','Configuration Editor']]);
  }

  function bindings(host,site,t) {
    const dialog = ws(host,'iis-bindings');
    const top = ws(dialog,'iis-binding-content');
    const table = ws(top,'iis-grid');
    row(table,'iis-heading',[t('类型','Type'),t('主机名','Host Name'),t('端口','Port'),t('IP 地址','IP Address')]);
    for (const b of site.bindings) row(table,'iis-binding',[b.protocol,b.host,b.port,b.ip]);
    const buttons = ws(top,'iis-buttons');
    for (const label of [t('添加(A)...','Add...'),t('编辑(E)...','Edit...'),t('删除(R)','Remove'),t('浏览(B)','Browse')]) ws(buttons,'iis-button',label);
    ws(dialog,'iis-button',t('关闭(C)','Close'));
  }

  function documents(host,site,t) {
    ws(host,'iis-hint',t('使用此功能指定当客户端未请求特定文件名时返回的默认文件。按优先级顺序设置默认文档。',
      'Use this feature to specify a default file to return when clients do not request a specific file. Set default documents in order of priority.'));
    const table = ws(host,'iis-grid iis-documents');
    row(table,'iis-heading',[t('名称','Name'),t('条目类型','Entry Type')]);
    for (const doc of site.documents) row(table,'iis-document',[doc.name,doc.inherited ? t('继承','Inherited') : t('本地','Local')]);
  }

  window.buildIis = (host,c) => {
    const t = (zh,en) => c.locale === 'zh-CN' ? zh : en;
    const selected = c.sites.find(s=>s.name===c.selected);
    const current = c.panel === 'sites' ? null : selected;
    if (c.frame === 'workspace') header(host,c,current,t);
    const shell = ws(host,'iis-shell');
    if (c.frame !== 'none' && c.width >= 700) connections(shell,c,current,t);
    const center = ws(shell,'iis-center');
    if (c.frame !== 'none') {
      const heading = ws(center,'iis-title');
      wi(heading,current ? 'globe' : 'site',32);
      const name = {documents:t('默认文档','Default Document'),sites:t('网站','Sites'),
        bindings:t('网站绑定','Site Bindings'),home:current?.name+t(' 主页',' Home')};
      ws(heading,'',name[c.panel]);
      if (c.panel === 'sites' || c.panel === 'home') filter(center,t,c.panel === 'home');
    }
    if (c.panel === 'sites') siteList(center,c,t);
    if (c.panel === 'home') features(center,t);
    if (c.panel === 'documents') documents(center,current,t);
    if (c.panel === 'bindings') bindings(center,current,t);
    if (c.frame !== 'none' && c.width >= 970) actions(shell,c,selected,t);
    if (c.frame === 'workspace') ws(host,'iis-foot',t('功能视图　　 内容视图','Features View　　 Content View'));
  };
})();
