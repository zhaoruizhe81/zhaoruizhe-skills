(() => {
  'use strict';

  // Layout references: Access 2019 (devpress.csdn.net/v1/article/detail/102741793),
  // Microsoft Support /access/use-the-navigation-pane and CustomGuide /course/access.
  const tr = c => (zh, en) => at(c, zh, en);
  const icon = (...args) => accessIcon(...args);

  function mode(c) {
    if (c.view === 'query') return c.panel === 'result' ? 'home' : 'query';
    if (c.view === 'form') return ['design', 'layout'].includes(c.panel) ? 'form' : 'home';
    if (c.view === 'report') return ['design', 'layout'].includes(c.panel) ? 'report' : 'preview';
    return ['designer', 'relationships'].includes(c.view) ? c.view : 'home';
  }

  function ribbonTabs(host, c, page) {
    const t = tr(c);
    const tabs = ae(host, 'ribbon-tabs');
    const tab = (text, active = false) => ae(tabs, `rb-tab${active ? ' active' : ''}`, text);
    tab(t('文件', 'File'));
    if (page === 'preview') {
      tab(t('打印预览', 'Print Preview'), true);
    } else {
      tab(t('开始', 'Home'), page === 'home');
      tab(t('创建', 'Create'));
      tab(t('外部数据', 'External Data'));
      tab(t('数据库工具', 'Database Tools'));
      tab(t('帮助', 'Help')).classList.add('rb-help');
      const layout = c.panel === 'layout';
      const context = {
        datasheet: t('表格工具', 'Table Tools'), designer: t('表格工具', 'Table Tools'),
        relationships: t('关系工具', 'Relationship Tools'), query: t('查询工具', 'Query Tools'),
        form: layout ? t('窗体布局工具', 'Form Layout Tools') : t('窗体设计工具', 'Form Design Tools'),
        report: layout ? t('报表布局工具', 'Report Layout Tools') : t('报表设计工具', 'Report Design Tools'),
      };
      // Keep the context label beside its tabs when the window title is omitted.
      if (page !== 'home' || c.view === 'datasheet') {
        ae(tabs, 'rb-context', context[c.view]);
        if (c.view === 'datasheet') {
          tab(t('字段', 'Fields'));
          tab(t('表', 'Table'));
        } else {
          tab(t('设计', 'Design'), true);
          if (page === 'form' || page === 'report') {
            tab(t('排列', 'Arrange'));
            tab(t('格式', 'Format'));
            if (page === 'report') tab(t('页面设置', 'Page Setup'));
          }
        }
      }
    }
    const search = ae(tabs, 'rb-search');
    icon(search, 'light');
    ae(search, 'rb-prompt', t('告诉我你想要做什么', 'Tell me what you want to do...'));
    if (search.clientWidth < 128) tabs.classList.add('rb-tight');
    if (search.clientWidth < 100) tabs.classList.add('rb-minimal');
  }

  function combo(host, value, width) {
    const field = ae(host, 'rb-combo', value);
    field.style.width = `${width}px`;
    icon(field, 'dropdown', 11);
  }

  function fontTools(host, t) {
    const tools = ae(host, 'rb-format');
    const font = ae(tools, 'rb-format-line');
    combo(font, t('宋体', 'Calibri'), 138);
    combo(font, '11', 52);
    const row = ae(tools, 'rb-format-line');
    for (const mark of 'BIU') ae(row, `rb-font-${mark}`, mark);
    for (const [where, sequence] of [[font, 'bullets indent | left right'],
      [row, '| letter dropdown paint dropdown | left center right | borders dropdown table dropdown']]) {
      for (const kind of sequence.split(' ')) {
        if (kind === '|') ae(where, 'rb-separator');
        else icon(where, kind, kind === 'dropdown' ? 10 : 16);
      }
    }
  }

  function controls(host, report) {
    const gallery = ae(host, 'rb-gallery');
    const items = ['pointer', 'textbox', 'label', 'button', 'tabs', 'globe', 'form', 'list',
      'combo', 'chart', 'checked', 'clip', 'layout', 'image'];
    for (const kind of items.slice(0, report ? 10 : 14)) {
      icon(ae(gallery, `rb-choice${kind === 'pointer' ? ' rb-on' : ''}`), kind, 29);
    }
    const scroll = ae(gallery, 'rb-gallery-scroll');
    for (let i = 0; i < 3; i++) icon(ae(scroll, 'rb-gallery-step'), 'dropdown', 12);
  }

  // At narrow widths Access first hides some command labels and then folds an
  // entire group into one button. Measure the actual locale and installed font.
  function fitGroups(strip, groups) {
    const available = strip.parentElement.clientWidth - 22;
    const ranked = groups.filter(g => g.priority).sort((a, b) => a.priority - b.priority);
    const changes = [];
    for (const state of ['rb-compact', 'rb-folded']) {
      for (const {node} of ranked) {
        if (strip.offsetWidth <= available) break;
        const before = node.offsetWidth;
        node.classList.add(state);
        if (node.offsetWidth >= before) node.classList.remove(state);
        else changes.push({node, state});
      }
    }
    // Folding can free enough space to restore the labels of other groups.
    for (const {node, state} of changes.reverse()) {
      node.classList.remove(state);
      if (strip.offsetWidth > available) node.classList.add(state);
    }
  }

  function ribbon(host, c) {
    const t = tr(c), page = mode(c);
    const bar = ae(host, 'access-ribbon');
    ribbonTabs(bar, c, page);
    const tools = ae(bar, 'ribbon-tools');
    const strip = ae(tools, 'rb-strip');
    const groups = [];
    let body;
    function group(zh, en, priority = 0, symbol = '', state = '') {
      const node = ae(strip, `rb-group ${state}`);
      groups.push({node, priority});
      body = ae(node, 'rb-body');
      const title = ae(node, 'rb-title', t(zh, en));
      if (state.includes('rb-launch')) icon(title, 'launcher', 10);
      if (priority) {
        const folded = ae(node, 'rb-popup');
        icon(folded, symbol, 22);
        ae(folded, 'rb-popup-title', t(zh, en));
        icon(folded, 'dropdown', 11);
      }
    }
    function command(parent, large, kind, zh, en, flags = '') {
      const button = ae(parent, `rb-command ${large ? 'rb-big' : 'rb-small'} ${flags}`);
      if (kind) icon(button, kind, large ? 32 : 16);
      const label = ae(button, 'rb-label', t(zh, en));
      if (flags.includes('rb-drop')) {
        const inline = large && label.textContent.includes('\n');
        icon(inline ? label : button, 'dropdown', 10);
      }
      return button;
    }
    const big = (...args) => command(body, true, ...args);
    function stack(...commands) {
      const column = ae(body, 'rb-stack');
      for (const args of commands) command(column, false, ...args);
      return column;
    }
    const drop = 'rb-drop', off = 'rb-off', on = 'rb-on';
    const view = kind => big(kind, '视图', 'View', drop);
    const property = ['property', '属性表', 'Property Sheet'];
    const insert = ['insertRows', '插入行', 'Insert Rows'];
    const remove = ['deleteRows', '删除行', 'Delete Rows'];
    const builder = ['builder', '生成器', 'Builder', off];
    const show = ['showTable', '显示表', 'Show\nTable'];
    const titles = ['date', '日期和时间', 'Date and Time'];
    const ready = c.view === 'explorer' ? off : '';

    if (page !== 'query' && page !== 'preview' && page !== 'relationships') {
      group('视图', 'Views', 0, '', ready);
      view(page === 'home' ? 'design' : page === 'designer' ? 'sheet' : page);
    }
    if (page === 'home') {
      group('剪贴板', 'Clipboard', 2, 'paste', 'rb-launch');
      big('paste', '粘贴', 'Paste', 'rb-off rb-drop');
      stack(['cut', '剪切', 'Cut', off], ['copy', '复制', 'Copy', ready], ['brush', '格式刷', 'Format Painter', off]);
      group('排序和筛选', 'Sort & Filter', 6, 'filter', ready);
      big('filter', '筛选器', 'Filter');
      stack(['asc', '升序', 'Ascending'], ['desc', '降序', 'Descending'], ['removeSort', '取消排序', 'Remove Sort', off]);
      stack(['selectedFilter', '选择', 'Selection', drop], ['advanced', '高级', 'Advanced', drop],
        ['filter', '切换筛选', 'Toggle Filter', off]);
      group('记录', 'Records', 5, 'refresh', ready);
      big('refresh', '全部刷新', 'Refresh\nAll', drop);
      stack(['new', '新建', 'New'], ['save', '保存', 'Save'], ['delete', '删除', 'Delete', 'rb-drop rb-off']);
      stack(['totals', '合计', 'Totals'], ['spell', '拼写检查', 'Spelling'], ['more', '其他', 'More', drop]);
      group('查找', 'Find', 4, 'find', ready);
      big('find', '查找', 'Find');
      stack(['replace', '替换', 'Replace'], ['go', '转至', 'Go To', drop], ['pointer', '选择', 'Select', drop]);
      group('文本格式', 'Text Formatting', 1, 'letter', `rb-launch ${ready}`);
      fontTools(body, t);
    } else if (page === 'designer') {
      group('工具', 'Tools');
      big('key', '主键', 'Primary\nKey', c.fields?.[c.field ?? 0]?.key ? on : '');
      big(...builder);
      big('rules', '测试\n验证规则', 'Test Validation\nRules', off);
      stack(insert, remove, ['lookup', '修改查阅', 'Modify Lookups']);
      group('显示/隐藏', 'Show/Hide', 3, 'property');
      big('property', '属性表', 'Property\nSheet');
      big('macro', '索引', 'Indexes');
      group('字段、记录和表格事件', 'Field, Record & Table Events', 1, 'createMacro');
      big('createMacro', '创建数据宏', 'Create Data\nMacros', drop);
      big('editMacro', '重命名/\n删除宏', 'Rename/Delete\nMacro');
      group('关系', 'Relationships', 2, 'relationship');
      big('relationship', '关系', 'Relationships');
      big('dependency', '对象相关性', 'Object\nDependencies');
    } else if (page === 'relationships') {
      group('工具', 'Tools');
      big('editRelation', '编辑关系', 'Edit\nRelationships', c.panel === 'edit' ? on : '');
      stack(['delete', '清除布局', 'Clear Layout'], ['relationReport', '关系报告', 'Relationship Report']);
      group('关系', 'Relationships');
      big(...show);
      stack(['hide', '隐藏表', 'Hide Table'], ['direct', '直接关系', 'Direct Relationships'],
        ['allRelations', '所有关系', 'All Relationships']);
      big('closeDoc', '关闭', 'Close');
    } else if (page === 'query') {
      const sql = c.panel === 'sql';
      group('结果', 'Results');
      view('sheet');
      big('run', '运行', 'Run');
      group('查询类型', 'Query Type', 3, 'selectQuery');
      big('selectQuery', '选择', 'Select', on);
      big('makeTable', '生成表', 'Make\nTable');
      big('append', '追加', 'Append');
      big('update', '更新', 'Update');
      big('crosstab', '交叉表', 'Crosstab');
      big('deleteQuery', '删除', 'Delete');
      stack(['union', '联合', 'Union'], ['globe', '传递', 'Pass-Through'], ['design', '数据定义', 'Data Definition']);
      group('查询设置', 'Query Setup', 2, 'showTable');
      big(...show, sql ? off : '');
      stack(insert, [...remove, off], builder);
      const options = stack(['insertCols', '插入列', 'Insert Columns', off], ['deleteCols', '删除列', 'Delete Columns', off],
        ['returns', '返回:', 'Return:', sql ? off : '']);
      combo(options.lastElementChild, sql ? '' : 'All', 61);
      group('显示/隐藏', 'Show/Hide', 1, 'property');
      big('totals', '汇总', 'Totals', sql ? off : '');
      big('parameter', '参数', 'Parameters', sql ? off : '');
      stack(property, ['names', '表名称', 'Table Names', sql ? off : on]);
    } else if (page === 'preview') {
      group('打印', 'Print');
      big('print', '打印', 'Print');
      group('页面大小', 'Page Size', 3, 'size');
      big('size', '纸张大小', 'Size', drop);
      big('margins', '页边距', 'Margins', drop);
      stack(['checkbox', '仅打印数据', 'Print Data Only', 'rb-check-option']);
      group('页面布局', 'Page Layout', 4, 'portrait');
      big('portrait', '纵向', 'Portrait', on);
      big('landscape', '横向', 'Landscape');
      stack(['insertCols', '列', 'Columns'], ['property', '页面设置', 'Page Setup']);
      group('显示比例', 'Zoom', 2, 'zoom');
      big('zoom', '显示比例', 'Zoom', drop);
      stack(['portrait', '单页', 'One Page'], ['twoPages', '双页', 'Two Pages'], ['layout', '多页', 'More Pages', drop]);
      group('数据', 'Data', 1, 'excel');
      big('refresh', '全部刷新', 'Refresh\nAll', drop);
      big('excel', 'Excel', 'Excel');
      big('pdf', 'PDF 或 XPS', 'PDF or XPS');
      big('mail', '电子邮件', 'E-mail');
      stack(['title', '文本文件', 'Text File'], ['report', '其他', 'More', drop]);
      group('关闭预览', 'Close Preview');
      big('closeDoc', '关闭\n打印预览', 'Close Print\nPreview');
    } else {
      const report = page === 'report';
      group('主题', 'Themes', 2, 'theme');
      big('theme', '主题', 'Themes', drop);
      stack(['colors', '颜色', 'Colors', drop], ['fonts', '字体', 'Fonts', drop]);
      if (report) {
        group('分组和汇总', 'Grouping & Totals', 4, 'group');
        stack(['group', '分组和排序', 'Group & Sort'], ['totals', '汇总', 'Totals', 'rb-drop rb-off'],
          ['hide', '隐藏详细信息', 'Hide Details']);
      }
      group('控件', 'Controls', 1, 'builder');
      controls(body, report);
      big('image', '插入图像', 'Insert\nImage', drop);
      group('页眉/页脚', 'Header / Footer', 3, 'logo');
      if (report) big('pages', '页码', 'Page\nNumbers');
      stack(['logo', '徽标', 'Logo'], ['title', '标题', 'Title'], titles);
      group('工具', 'Tools', 5, 'property');
      big('fields', '添加\n现有字段', 'Add Existing\nFields');
      big('property', '属性表', 'Property\nSheet', on);
      if (c.panel === 'design') big('order', 'Tab 键\n次序', 'Tab\nOrder');
      big('chart', '图表\n设置', 'Chart\nSettings', off);
    }
    icon(tools, 'fold', 16);
    fitGroups(strip, groups);
  }

  function objectKind(c) {
    if (c.view === 'designer' || c.view === 'datasheet') return 'table';
    if (c.view === 'relationships') return 'relationship';
    return c.view;
  }

  function fitNavigation(panel, list, selection) {
    const height = list.clientHeight, full = list.scrollHeight;
    if (height >= full || height < 40) return;
    if (selection && selection.offsetTop + selection.offsetHeight > height) {
      list.scrollTop = Math.round(selection.offsetTop - height / 2);
    }
    const rail = ae(panel, 'ac-nav-scroll');
    const thumb = ae(rail, 'ac-nav-thumb');
    const size = Math.max(16, Math.round((height - 30) * height / full));
    thumb.style.height = `${size}px`;
    thumb.style.top = `${15 + Math.round((height - 30 - size) * list.scrollTop / (full - height))}px`;
  }

  function navigation(host, c, standalone = false) {
    const t = tr(c);
    const panel = ae(host, 'access-nav');
    if (c.database) panel.setAttribute('aria-label', c.database);
    if (!standalone && c.view !== 'explorer' && c.width < 748) {
      panel.classList.add('ac-nav-closed');
      icon(panel, 'expand', 14);
      ae(panel, 'ac-nav-vertical', t('导航窗格', 'Navigation Pane'));
      return;
    }
    if (standalone) panel.classList.add('ac-nav-only');
    const header = ae(panel, 'ac-nav-heading');
    ae(header, 'ac-nav-heading-text', t('所有 Access 对象', 'All Access Objects'));
    icon(header, 'category', 14);
    icon(header, 'collapse', 14);
    const search = ae(panel, 'ac-nav-search');
    ae(search, 'ac-nav-prompt', t('搜索...', 'Search...'));
    icon(search, 'search', 15);
    const pane = ae(panel, 'ac-nav-pane');
    const list = ae(pane, 'ac-nav-items');
    const objects = c.objects || [];
    const selected = objects.find(item => item.name === c.object && item.kind === objectKind(c)) ||
      objects.find(item => item.name === c.object) || (c.view === 'relationships' &&
        objects.find(item => item.kind === 'table' && item.name ===
          (c.selectedTable || c.relations?.[c.relation ?? 0]?.to || c.tables?.[0]?.name)));
    let selection;
    for (const [kind, title] of [['table', t('表', 'Tables')], ['query', t('查询', 'Queries')],
      ['form', t('窗体', 'Forms')], ['report', t('报表', 'Reports')]]) {
      const group = objects.filter(item => item.kind === kind);
      if (!group.length) continue;
      const label = ae(list, 'ac-nav-group', title);
      icon(label, 'up', 13);
      for (const item of group) {
        const row = ae(list, 'nav-object');
        icon(row, kind);
        ae(row, 'ac-nav-name', item.name);
        if (item === selected) {
          row.classList.add('selected');
          selection = row;
        }
      }
    }
    // The document renderer sets the final pane height in the same JS turn.
    queueMicrotask(() => fitNavigation(pane, list, selection));
  }

  function documents(host, c) {
    const t = tr(c);
    const fallback = c.view === 'relationships' ? t('关系', 'Relationships') : c.object;
    const names = c.tabs?.length ? c.tabs : fallback ? [fallback] : [];
    if (!names.length) return;
    const active = Math.min(names.length - 1, Math.max(c.active ?? 0, 0));
    const types = new Map((c.objects || []).map(o => [o.name, o.kind]));
    const bar = ae(host, 'access-tabs');
    const list = ae(bar, 'ac-documents');
    for (const [i, name] of names.entries()) {
      const tab = ae(list, `access-tab${i === active ? ' active' : ''}`);
      const kind = i === active && c.view !== 'explorer' ? objectKind(c) : types.get(name);
      icon(tab, kind || 'table');
      ae(tab, 'ac-tab-text', name);
    }
    const close = icon(bar, 'close', 13);
    if (list.scrollWidth > list.clientWidth) {
      close.before(icon(bar, 'dropdown', 14));
      const current = list.children[active];
      list.scrollLeft = Math.max(0, current.offsetLeft + current.offsetWidth + 14 - list.clientWidth);
    }
  }

  function status(host, c) {
    const t = tr(c), bar = ae(host, 'access-status');
    const names = {
      ready: t('就绪', 'Ready'), sheet: t('数据表视图', 'Datasheet View'),
      design: t('设计视图', 'Design View'), sql: t('SQL 视图', 'SQL View'),
      layout: t('布局视图', 'Layout View'), form: t('窗体视图', 'Form View'),
      preview: t('打印预览', 'Print Preview'), report: t('报表视图', 'Report View'),
    };
    const choices = {
      designer: ['sheet', 'design'], datasheet: ['sheet', 'design'], query: ['sheet', 'sql', 'design'],
      form: ['form', 'layout', 'design'], report: ['report', 'preview', 'layout', 'design'],
    };
    let current = 'ready';
    if (c.view === 'designer') current = 'design';
    if (c.view === 'datasheet' || c.panel === 'result') current = 'sheet';
    if (c.view === 'query' && c.panel !== 'result') current = c.panel === 'sql' ? 'sql' : 'design';
    if (c.view === 'form' || c.view === 'report') {
      current = ['design', 'layout'].includes(c.panel) ? c.panel : c.view === 'form' ? 'form' : 'preview';
    }
    const help = c.view === 'designer' ? t('。   F6 = 切换窗格。   F1 = 帮助。', '.   F6 = Switch panes.   F1 = Help.') : '';
    ae(bar, 'ac-status-text', names[current] + help);
    ae(bar, 'ac-status-lock', t('数字', 'Num Lock'));
    for (const kind of choices[c.view] || []) {
      const button = ae(bar, `ac-shortcut${kind === current ? ' current' : ''}`);
      button.title = names[kind];
      icon(button, kind);
    }
    if (current === 'preview') {
      const scale = ae(bar, 'ac-zoom');
      ae(scale, 'ac-minus', '−');
      ae(scale, 'ac-track');
      ae(scale, 'ac-plus', '+');
      ae(scale, 'ac-percent', '100%');
    }
  }

  window.buildAccessWorkbench = (host, c) => {
    const explorer = c.view === 'explorer';
    if (c.frame === 'none') {
      const main = ae(host, 'access-main');
      if (explorer) navigation(main, c, true);
      return main;
    }
    const workspace = c.frame !== 'session';
    if (workspace) ribbon(host, c);
    const dock = ae(host, 'ac-dock');
    if (workspace) navigation(dock, c);
    const area = ae(dock, 'ac-document');
    if (!explorer || (c.frame === 'session' && c.tabs?.length)) documents(area, c);
    const main = ae(area, `access-main${explorer ? ' ac-blank' : ''}`);
    status(host, c);
    return main;
  };
})();
