"use strict";

(() => {
  function heading(parent, c, design = false) {
    const band = ae(parent, 'af-heading');
    // Use the shaded object symbol rather than the large ribbon command.
    accessIcon(ae(band, 'af-logo'), c.view);
    ae(band, 'af-title', c.title || c.object);
    if (c.date) ae(band, 'af-date', design ? '=Date()' : c.date);
  }

  function scroll(parent, vertical = false) {
    const bar = ae(parent, vertical ? 'af-scroll af-vertical' : 'af-scroll');
    ae(bar, 'af-thumb');
  }

  function navigation(parent, c, count, index, kind) {
    const page = kind === 'page';
    const bar = ae(parent, 'af-nav ' + (kind === 'sub' ? 'af-sub-nav' : 'record-bar'));
    ae(bar, 'af-nav-label', page ? at(c, '页:', 'Page:') : at(c, '记录:', 'Record:'));
    const arrow = (name, disabled) => ae(bar, `af-arrow af-${name}${disabled ? ' af-off' : ''}`);
    arrow('first', index <= 0);
    arrow('previous', index <= 0);
    const position = count ? index + 1 : 0;
    ae(bar, 'af-position', page ? position : at(c, `${position} / ${count}`, `${position} of ${count}`));
    arrow('next', index + 1 >= count);
    arrow('last', index + 1 >= count);
    arrow('new', page);
    ae(bar, 'af-filter', at(c, '无筛选', 'No Filter'));
    if (!page) ae(bar, 'af-search', at(c, '搜索', 'Search'));
    scroll(bar);
  }

  function subform(parent, c) {
    const sub = c.subform;
    const box = ae(parent, 'subform');
    if (sub.title) ae(box, 'af-sub-title', sub.title);
    const table = ae(box, 'af-sheet');
    const header = ae(table, 'af-sheet-head');
    ae(header, 'af-sheet-corner');
    const count = Math.max(1, Math.floor((box.clientWidth - 19) / Math.max(60, c.fontSize * 4)));
    const visible = sub.headers.slice(0, count);
    for (const name of visible) ae(header, 'af-sheet-label', name);
    sub.rows.forEach((row, r) => {
      const line = ae(table, 'af-sheet-row');
      ae(line, r ? 'af-sheet-mark' : 'af-sheet-mark af-current');
      visible.forEach((_, i) => ae(line, sub.numeric[i] ? 'af-number' : '', row[i]));
    });
    if (sub.headers.length > count) scroll(box);
    navigation(box, c, sub.rows.length, 0, 'sub');
  }

  function select(box, design) {
    box.classList.add('selected');
    if (design) {
      const edges = ae(box, 'af-handles');
      for (let i = 0; i < 8; i++) ae(edges, 'af-handle');
    }
  }

  function checkField(field) {
    return ['Yes/No', '是/否'].includes(field?.type) &&
      (!field.displayControl || ['Check Box', '复选框'].includes(field.displayControl));
  }

  function checkbox(box, value, design) {
    box.classList.add('af-boolean');
    const mark = ae(box, 'af-check', null, 'span');
    if (design) return;
    const text = String(value ?? '').trim();
    const checked = /^(true|yes|是|-?1)$/i.test(text);
    const unchecked = /^(false|no|否|0)$/i.test(text);
    if (checked) mark.classList.add('checked');
    mark.setAttribute('role', 'checkbox');
    mark.setAttribute('aria-checked', checked || unchecked ? String(checked) : 'mixed');
  }

  function fields(parent, c, field) {
    const design = c.panel === 'design';
    const stack = ae(parent, 'af-fields');
    if (c.panel === 'layout' && c.headers.length) ae(stack, 'af-move');
    c.headers.forEach((name, i) => {
      ae(stack, 'af-label', name);
      const box = ae(stack, 'form-control' + (design ? ' design-control' : ''));
      const value = design ? name : c.rows[c.record]?.[i];
      if (checkField(c.fields?.[i])) checkbox(box, value, design);
      else {
        if (c.numeric[i] && !design) box.classList.add('af-number');
        ae(box, 'af-value', value, 'span');
      }
      if (i === field) select(box, design);
    });
  }

  function form(parent, c, field) {
    heading(parent, c);
    const body = ae(parent, 'form-body');
    ae(body, 'af-selector' + (c.rows.length ? ' af-current' : ''));
    fields(body, c, field);
    if (c.subform) subform(body, c);
    if (c.footer) ae(parent, 'af-form-footer', c.footer);
    navigation(parent, c, c.rows.length, c.record, 'record');
  }

  // A grouped field occupies its own section, leaving its column blank on detail lines.
  function columns(parent, c) {
    const group = c.group ? c.headers.indexOf(c.group) : -1;
    const order = c.headers.map((_, i) => i).filter(i => i !== group);
    if (group >= 0) order.unshift(group);
    // Fall back to Access's stacked layout when the labels cannot fit across the page.
    const stacked = order.length * Math.max(40, c.fontSize * 3) > Math.min(792, parent.clientWidth - 44);
    if (stacked) parent.classList.add('af-stacked');
    const tracks = order.map(i => `minmax(0, ${c.numeric[i] ? 1 : 1.35}fr)`);
    parent.style.setProperty('--af-columns', tracks.join(' '));
    if (group >= 0) parent.style.setProperty('--af-group-width', `${100 / order.length}%`);
    return {group, order, stacked};
  }

  function reportLine(parent, c, cols, kind, row, selected = -1, active = true) {
    const design = c.panel === 'design';
    const line = ae(parent, `af-line report-${kind}`);
    for (const i of cols.order) {
      if (kind === 'group' && i !== cols.group) continue;
      if (kind === 'detail' && i === cols.group && cols.order.length > 1) {
        if (!cols.stacked) ae(line, 'af-indent');
        continue;
      }
      const cell = ae(line, 'af-cell' + (design ? ' design-control' : ''));
      if (cols.stacked && kind !== 'labels') ae(cell, 'af-inline-label', c.headers[i], 'span');
      if (c.numeric[i] && !design) cell.classList.add('af-number');
      ae(cell, 'af-value', row[i], 'span');
      if (i === selected && (kind !== 'detail' || i !== cols.group)) {
        if (active) select(cell, design);
        else cell.classList.add('af-linked');
      }
    }
    return line;
  }

  function summary(c) {
    if (c.footer) return c.footer;
    if (c.panel === 'design') return '=Count(*)';
    const total = c.pages > 1 ? at(c, '本页记录数', 'Records on page') : at(c, '记录总数', 'Total records');
    return `${total}: ${c.rows.length}`;
  }

  function report(parent, c, field) {
    const layout = c.panel === 'layout';
    const area = ae(parent, 'af-paper-area');
    const page = ae(area, 'report-page');
    heading(page, c);
    const cols = columns(page, c);
    const table = ae(page, 'af-report-table');
    if (!cols.stacked || !c.rows.length) {
      const headers = reportLine(table, c, cols, 'labels', c.headers);
      if (layout) ae(headers, 'af-move');
      if (layout && !c.rows.length && field >= 0) select(headers.children[cols.order.indexOf(field)], false);
    }
    const selected = layout ? field : -1;
    // Keep the order of first appearance and the original record index within each group.
    const groups = new Map();
    c.rows.forEach((row, i) => {
      const key = row[cols.group];
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(i);
    });
    let stripe = false;
    for (const indices of groups.values()) {
      if (cols.group >= 0) {
        reportLine(table, c, cols, 'group', c.rows[indices[0]], selected, indices.includes(c.record));
      }
      for (const i of indices) {
        const detail = reportLine(table, c, cols, 'detail', c.rows[i], selected, i === c.record);
        if (stripe) detail.classList.add('af-stripe');
        stripe = !stripe;
      }
    }
    ae(page, 'af-summary', summary(c));
    ae(page, 'af-page-number', at(c, `第 ${c.page} 页，共 ${c.pages} 页`, `Page ${c.page} of ${c.pages}`));
    if (layout) scroll(parent);
    else if (c.frame !== 'none') navigation(parent, c, c.pages, c.page - 1, 'page');
  }

  function ruler(parent) {
    const top = ae(parent, 'af-ruler');
    ae(top, 'af-origin');
    ae(top, 'af-scale');
  }

  function section(parent, label, name) {
    ae(parent, 'af-section-label', label);
    const band = ae(parent, 'af-band');
    ae(band, 'af-scale af-side');
    return ae(band, 'af-grid ' + name);
  }

  function formDesign(surface, c, field) {
    const body = section(surface, at(c, '主体', 'Detail'), 'form-body');
    fields(body, c, field);
    if (c.subform) {
      const inset = ae(body, 'subform');
      if (c.subform.title) ae(inset, 'af-sub-title', c.subform.title);
      ruler(inset);
      section(inset, at(c, '窗体页眉', 'Form Header'), 'af-closed');
      const detail = section(inset, at(c, '主体', 'Detail'), 'af-inset');
      fields(detail, {...c.subform, panel: 'design'}, -1);
      section(inset, at(c, '窗体页脚', 'Form Footer'), 'af-closed');
      scroll(inset);
    }
    const foot = section(surface, at(c, '窗体页脚', 'Form Footer'), c.footer ? 'af-foot' : 'af-closed');
    if (c.footer) ae(foot, 'design-control', c.footer);
  }

  function reportDesign(surface, c, field) {
    const cols = columns(surface, c);
    const labels = section(surface, at(c, '页面页眉', 'Page Header'), cols.stacked ? 'af-closed' : 'af-columns');
    if (!cols.stacked) reportLine(labels, c, cols, 'labels', c.headers);
    if (cols.group >= 0) {
      const group = section(surface, `${c.group} ${at(c, '页眉', 'Header')}`, 'af-columns');
      reportLine(group, c, cols, 'group', c.headers, field);
    }
    const body = section(surface, at(c, '主体', 'Detail'), 'af-columns');
    reportLine(body, c, cols, 'detail', c.headers, field);
    const foot = section(surface, at(c, '页面页脚', 'Page Footer'), 'af-foot');
    ae(foot, 'design-control', at(c, '="第 " & [Page] & " 页，共 " & [Pages] & " 页"',
      '="Page " & [Page] & " of " & [Pages]'));
    const end = section(surface, at(c, '报表页脚', 'Report Footer'), 'af-foot');
    ae(end, 'design-control', summary(c));
  }

  function design(parent, c, field) {
    const sheet = ae(parent, 'design-surface');
    const report = c.view === 'report';
    ruler(sheet);
    const label = report ? at(c, '报表页眉', 'Report Header') : at(c, '窗体页眉', 'Form Header');
    heading(section(sheet, label, 'af-head-section'), c, true);
    if (report) reportDesign(sheet, c, field);
    else formDesign(sheet, c, field);
    scroll(parent, true);
    scroll(parent);
  }

  // Chinese Access uses centimetres. Each vertical ruler restarts at its section boundary.
  function markRulers(root, c) {
    const step = at(c, 96 / 2.54, 96);
    root.style.setProperty('--af-unit', `${step}px`);
    root.style.setProperty('--af-tick', `${step / at(c, 4, 8)}px`);
    for (const scale of root.querySelectorAll('.af-scale')) {
      const vertical = scale.classList.contains('af-side');
      const length = vertical ? scale.clientHeight : scale.clientWidth;
      for (let i = 1; i * step + 7 <= length; i++) {
        const mark = ae(scale, 'af-mark', i, 'span');
        mark.style[vertical ? 'top' : 'left'] = `${i * step}px`;
      }
    }
  }

  function propertySheet(root, c, field) {
    const t = (zh, en) => at(c, zh, en);
    const sheet = ae(root, 'property-sheet');
    const check = c.view === 'form' && checkField(c.fields?.[field]);
    const type = check ? t('复选框', 'Check Box') : field >= 0 ? t('文本框', 'Text Box') :
      (c.view === 'form' ? t('窗体', 'Form') : t('报表', 'Report'));
    const title = ae(sheet, 'af-prop-title', t('属性表', 'Property Sheet'));
    ae(title, 'af-close', '×');
    ae(sheet, 'af-prop-type', t('选择类型:  ', 'Selection type:  ') + type);
    ae(sheet, 'af-prop-name', field >= 0 ? c.headers[field] : type);
    const tabs = ae(sheet, 'af-tabs');
    for (const name of t(['格式', '数据', '事件', '其他', '全部'], ['Format', 'Data', 'Event', 'Other', 'All'])) {
      ae(tabs, 'af-tab', name);
    }
    const list = ae(sheet, 'af-props');
    const item = (zh, en, value, action = false) => {
      const row = ae(list, 'af-prop');
      ae(row, 'af-key', t(zh, en));
      ae(row, 'af-content', value);
      if (action) ae(row, 'af-build', '...');
    };
    const yes = t('是', 'Yes');
    const no = t('否', 'No');
    if (field < 0) {
      item('记录源', 'Record Source', c.source, true);
      item('标题', 'Caption', c.title);
      item('弹出方式', 'Pop Up', no);
      item('模式', 'Modal', no);
      item('默认视图', 'Default View', c.view === 'form' ? t('单个窗体', 'Single Form') : t('报表视图', 'Report View'));
      return;
    }
    item('名称', 'Name', c.headers[field]);
    item('控件来源', 'Control Source', c.headers[field], true);
    if (check) {
      item('默认值', 'Default Value', c.fields[field].defaultValue);
      item('可用', 'Enabled', yes);
      item('锁定', 'Locked', no);
      item('可见', 'Visible', yes);
      item('显示时机', 'Display When', t('总是', 'Always'));
      return;
    }
    item('格式', 'Format');
    item('小数位数', 'Decimal Places', t('自动', 'Auto'));
    if (c.view === 'form') {
      item('输入掩码', 'Input Mask');
      item('默认值', 'Default Value');
      item('有效性规则', 'Validation Rule');
      item('有效性文本', 'Validation Text');
      item('可用', 'Enabled', yes);
      item('锁定', 'Locked', no);
    } else {
      item('运行总和', 'Running Sum', no);
      item('隐藏重复项', 'Hide Duplicates', no);
      item('可扩大', 'Can Grow', yes);
      item('可缩小', 'Can Shrink', no);
    }
    item('可见', 'Visible', yes);
    item('显示时机', 'Display When', t('总是', 'Always'));
    item('背景样式', 'Back Style', t('普通', 'Normal'));
    item('背景色', 'Back Color', t('背景 1', 'Background 1'));
    item('特殊效果', 'Special Effect', t('平面', 'Flat'));
    item('边框样式', 'Border Style', t('实线', 'Solid'));
    item('边框宽度', 'Border Width', t('最细线', 'Hairline'));
    item('字体名称', 'Font Name', t('微软雅黑', 'Calibri'));
    item('字体粗细', 'Font Weight', t('常规', 'Normal'));
    item('倾斜', 'Font Italic', no);
    item('下划线', 'Font Underline', no);
    item('文本对齐', 'Text Align', t('常规', 'General'));
  }

  window.buildAccessForms = (host, c) => {
    const root = ae(host, `af-object access-${c.view} af-${c.panel}`);
    root.style.setProperty('--af-size', `${c.fontSize}px`);
    if (c.frame === 'none') root.classList.add('af-bare');
    const canvas = ae(root, 'af-canvas');
    const field = c.control ? c.headers.indexOf(c.control) : (c.headers.length ? 0 : -1);
    if (c.panel === 'layout' || c.panel === 'design') propertySheet(root, c, field);
    if (c.panel === 'design') design(canvas, c, field);
    else if (c.view === 'form') form(canvas, c, field);
    else report(canvas, c, field);
    if (c.panel === 'design') markRulers(root, c);
  };
})();
