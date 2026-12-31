(() => {
  'use strict';

  // Access 2016, GCF Working with Tables / Totals Rows, Quackit Design View.
  const labels = {
    'Short Text': '短文本', 'Long Text': '长文本', Number: '数字', 'Large Number': '大整数',
    'Date/Time': '日期/时间', 'Date/Time Extended': '扩展日期/时间', Currency: '货币',
    AutoNumber: '自动编号', 'Yes/No': '是/否', 'OLE Object': 'OLE 对象',
    Hyperlink: '超链接', Attachment: '附件', Calculated: '计算',
    'Long Integer': '长整型', Integer: '整型', Byte: '字节', Single: '单精度型',
    Double: '双精度型', Decimal: '小数', 'Replication ID': '同步复制 ID',
    Yes: '是', No: '否', 'Yes (No Duplicates)': '有(无重复)', 'Yes (Duplicates OK)': '有(有重复)',
    'Text Box': '文本框', 'Combo Box': '组合框', 'List Box': '列表框', 'Check Box': '复选框',
    'Table/Query': '表/查询', 'Value List': '值列表', 'Field List': '字段列表',
  };
  const english = new Map(Object.entries(labels).map(([en, zh]) => [zh, en]));
  const standard = value => english.get(value) || value;
  function local(c, value) {
    const name = standard(value);
    return Object.hasOwn(labels, name) ? at(c, labels[name], name) : value;
  }

  // Render a window of complete records. Keep the original indices for striping and navigation.
  function startAt(count, limit, current) {
    return current < limit ? 0 : Math.min(count - limit, current - Math.floor(limit / 2));
  }

  function scrollbar(parent, count, visible, first, horizontal = false) {
    const bar = ae(parent, `table-scroll ${horizontal ? 'across' : 'down'}`);
    const track = ae(bar, 'table-track');
    const thumb = ae(track, 'table-thumb');
    const total = Math.max(count, visible, 1);
    const size = Math.max(0.09, visible / total);
    thumb.style[horizontal ? 'width' : 'height'] = `${size * 100}%`;
    thumb.style[horizontal ? 'left' : 'top'] = `${(1 - size) * first / Math.max(1, total - visible) * 100}%`;
  }

  function recordBar(root, c, index, first, visible) {
    const bar = ae(root, 'record-bar');
    const count = c.rows.length;
    const pos = count ? index + 1 : Number(c.view === 'datasheet');
    const nav = (kind, disabled) => ae(bar, `record-nav ${kind}${disabled ? ' disabled' : ''}`);
    ae(bar, 'record-label', at(c, '记录:', 'Record:'));
    nav('first', pos <= 1);
    nav('prev', pos <= 1);
    ae(bar, 'record-position', at(c, `${pos} / ${count || pos}`, `${pos} of ${count || pos}`));
    nav('next', pos >= count);
    nav('last', pos >= count);
    nav('new', c.view !== 'datasheet');
    ae(bar, `record-filter${c.filtered ? ' enabled' : ''}`,
      c.filtered ? at(c, '已筛选', 'Filtered') : at(c, '无筛选', 'No Filter'));
    ae(bar, 'record-search', at(c, '搜索', 'Search'));
    if (visible < c.headers.length) scrollbar(bar, c.headers.length, visible, first, true);
  }

  function sheetColumns(grid, c, rows, current) {
    const ctx = document.createElement('canvas').getContext('2d');
    const style = getComputedStyle(grid);
    ctx.font = `${style.fontSize} ${style.fontFamily}`;
    const measure = text => Math.ceil(ctx.measureText((text ?? '').slice(0, 128)).width);
    const fields = new Map(c.fields.map(field => [field.name, field]));
    const available = Math.max(1, grid.clientWidth - 19);
    const column = i => {
      const field = fields.get(c.headers[i]);
      const name = field?.caption || c.headers[i];
      const type = standard(field?.type);
      const sorted = !!c.sort && c.sort === c.headers[i];
      const numeric = c.numeric[i] || ['AutoNumber', 'Currency', 'Number', 'Large Number', 'Date/Time', 'Date/Time Extended'].includes(type);
      const check = type === 'Yes/No' && standard(field.displayControl || 'Check Box') === 'Check Box';
      const width = Math.max(numeric ? 72 : 96, measure(name) + (sorted ? 42 : 28),
        measure(c.totals[i]) + 14, ...rows.map(row => measure(row[i]) + 12));
      return {i, name, sorted, type, numeric, check, width: Math.min(available, width, 320)};
    };

    // Scroll by whole fields, measuring only the columns around the active cell.
    const columns = [];
    let room = available;
    for (let i = current; i >= 0; i--) {
      const item = column(i);
      if (item.width > room) break;
      columns.unshift(item);
      room -= item.width;
    }
    for (let i = current + 1; i < c.headers.length && room >= 64; i++) {
      const item = column(i);
      item.width = Math.min(room, item.width);
      columns.push(item);
      room -= item.width;
    }
    if (room && columns.at(-1).i < c.headers.length - 1) {
      // Avoid leaving a fragment of a heading at the right edge.
      columns.forEach((col, i) => {
        const extra = Math.floor(room / (columns.length - i));
        col.width += extra;
        room -= extra;
      });
    }
    const add = c.view === 'datasheet' && room >= 72;
    const widths = columns.map(item => item.width);
    grid.style.setProperty('--sheet-data-width', `${grid.clientWidth - room}px`);
    if (add) widths.push(Math.min(room, Math.max(108, measure(at(c, '单击以添加', 'Click to Add')) + 30)));
    grid.style.setProperty('--sheet-cols', ['19px', ...widths.map(n => `${n}px`), 'minmax(0, 1fr)'].join(' '));
    return {columns, add};
  }

  function sheetCell(row, col, text, selected) {
    const cell = ae(row, 'sheet-cell');
    if (selected) cell.classList.add('selected');
    if (col.numeric) cell.classList.add('number');
    if (col.type === 'Hyperlink') cell.classList.add('hyperlink');
    if (col.check && /^(yes|no|true|false|是|否|-?1|0)$/i.test(text)) {
      const checked = /^(yes|true|是|-?1)$/i.test(text);
      ae(cell, `sheet-check${checked ? ' checked' : ''}`, text, 'span');
    } else {
      ae(cell, 'sheet-value', text, 'span');
    }
  }

  function datasheet(host, c) {
    const plain = c.frame === 'none';
    // The new-record line comes before totals, so omit it before laying out a grid crop.
    const showNew = c.view === 'datasheet' && !c.gridOnly;
    const total = c.totals.length > 0;
    const count = c.rows.length + Number(showNew);
    const [current, active] = c.selected || [0, 0];
    const limit = (plain ? 32 : 22) - Number(total);
    const first = startAt(count, limit, current);
    const rows = c.rows.slice(first, first + limit);
    const root = ae(host, 'access-sheet');
    const pane = ae(root, 'sheet-pane');
    const grid = ae(pane, 'sheet-grid');
    grid.style.fontSize = `${c.fontSize}px`;
    if (count > limit && !plain) scrollbar(pane, count, limit, first);
    const {columns, add} = sheetColumns(grid, c, rows, active);
    const head = ae(grid, 'sheet-line sheet-head');
    ae(head, 'table-corner');
    for (const col of columns) {
      const item = ae(head, `sheet-heading${col.i === active ? ' current' : ''}`);
      ae(item, 'sheet-title', col.name);
      if (col.sorted) ae(item, `sheet-sort${c.descending ? ' descending' : ''}`);
      ae(item, 'sheet-drop');
    }
    if (add) {
      const extra = ae(head, 'sheet-heading sheet-add');
      ae(extra, 'sheet-title', at(c, '单击以添加', 'Click to Add'));
      ae(extra, 'sheet-drop');
    }
    function record(values, index, isNew = false) {
      const row = ae(grid, 'sheet-line sheet-row');
      if (index % 2) row.classList.add('alternate');
      if (index === current) row.classList.add('current');
      if (isNew) row.classList.add('sheet-new');
      ae(row, 'record-selector');
      for (const col of columns) {
        const text = isNew && col.type === 'AutoNumber' ? at(c, '(新建)', '(New)') : values[col.i];
        sheetCell(row, col, text, index === current && col.i === active);
      }
      if (add) ae(row, 'sheet-unused');
    }
    rows.forEach((values, i) => record(values, first + i));
    if (showNew && first + limit >= count) record([], c.rows.length, true);
    if (total) {
      const row = ae(grid, 'sheet-line sheet-total');
      ae(row, 'record-selector');
      for (const col of columns) {
        const label = col.i === 0 ? at(c, '总计', 'Total') : '';
        ae(row, 'sheet-cell', c.totals[col.i] || label);
      }
      if (add) ae(row, 'sheet-unused');
    }
    const data = ae(grid, 'sheet-data');
    data.style.height = `calc(${1 + rows.length + Number(total)} * var(--sheet-height))`;
    if (plain) return;
    if (count < limit) {
      const blank = ae(grid, 'sheet-line sheet-blank');
      blank.style.height = `calc(${limit - count} * var(--sheet-height))`;
      ae(blank, 'sheet-unused');
      for (const col of columns) ae(blank, 'sheet-unused');
      if (add) ae(blank, 'sheet-unused');
    }
    recordBar(root, c, current, columns[0].i, columns.length);
  }

  function generalProperties(c, f, put) {
    const type = standard(f.type);
    const auto = type === 'AutoNumber';
    const number = type === 'Number';
    const text = type === 'Short Text' || type === 'Long Text' || type === 'Hyperlink';
    const date = type === 'Date/Time' || type === 'Date/Time Extended';
    const yes = at(c, '是', 'Yes'), no = at(c, '否', 'No');
    if (auto || number || type === 'Short Text' || f.size) {
      put('字段大小', 'Field Size', local(c, f.size || (type === 'Short Text' ? '255' : 'Long Integer')));
    }
    if (auto) put('新值', 'New Values', at(c, '递增', 'Increment'));
    if (!['OLE Object', 'Attachment'].includes(type)) put('格式', 'Format', f.format);
    if (number || type === 'Currency') put('小数位数', 'Decimal Places', at(c, '自动', 'Auto'));
    if (type === 'Short Text' || number || date || type === 'Currency' || f.mask) put('输入掩码', 'Input Mask', f.mask);
    put('标题', 'Caption', f.caption);
    if (!auto && !['Calculated', 'Attachment', 'OLE Object'].includes(type)) {
      put('默认值', 'Default Value', f.defaultValue);
      put('验证规则', 'Validation Rule', f.validationRule);
      put('验证文本', 'Validation Text', f.validationText);
    }
    if (!auto && type !== 'Calculated') put('必需', 'Required', f.required ? yes : no);
    if (text) put('允许空字符串', 'Allow Zero Length', yes);
    if (!['OLE Object', 'Attachment', 'Calculated'].includes(type)) {
      const singleKey = f.key && c.fields.filter(field => field.key).length === 1;
      const indexed = f.indexed || (singleKey ? 'Yes (No Duplicates)' : 'No');
      put('索引', 'Indexed', standard(indexed) === 'No' ? at(c, '无', 'No') : local(c, indexed));
    }
    if (text) {
      put('Unicode 压缩', 'Unicode Compression', yes);
      put('输入法模式', 'IME Mode', at(c, '随意', 'No Control'));
      put('输入法语句模式', 'IME Sentence Mode', at(c, '无', 'None'));
    }
    if (type === 'Long Text') {
      put('文本格式', 'Text Format', at(c, '纯文本', 'Plain Text'));
      put('仅追加', 'Append Only', no);
    }
    if (date) put('显示日期选取器', 'Show Date Picker', at(c, '日期', 'For dates'));
    if (!['OLE Object', 'Attachment'].includes(type)) put('文本对齐', 'Text Align', at(c, '常规', 'General'));
  }

  function lookupProperties(c, f, put) {
    const defaultControl = standard(f.type) === 'Yes/No' ? 'Check Box' : 'Text Box';
    const control = standard(f.displayControl || (f.lookupSource || f.lookupType ? 'Combo Box' : defaultControl));
    put('显示控件', 'Display Control', local(c, control));
    if (control !== 'Combo Box' && control !== 'List Box' && !f.lookupSource) return;
    const no = at(c, '否', 'No');
    put('行来源类型', 'Row Source Type', local(c, f.lookupType || 'Table/Query'));
    put('行来源', 'Row Source', f.lookupSource);
    put('绑定列', 'Bound Column', '1');
    put('列数', 'Column Count', '1');
    put('列标题', 'Column Heads', no);
    put('列宽', 'Column Widths', '');
    if (control === 'Combo Box') {
      put('列表行数', 'List Rows', '16');
      put('列表宽度', 'List Width', at(c, '自动', 'Auto'));
      put('限于列表', 'Limit To List', no);
    }
    put('允许多个值', 'Allow Multiple Values', no);
    put('允许编辑值列表', 'Allow Value List Edits', at(c, '是', 'Yes'));
    put('列表项编辑窗体', 'List Items Edit Form', '');
    put('仅显示行来源值', 'Show Only Row Source Values', no);
  }

  function properties(root, c, field) {
    const lookup = c.panel === 'lookup';
    const pane = ae(root, 'field-properties');
    ae(pane, 'field-caption', at(c, '字段属性', 'Field Properties'));
    const body = ae(pane, 'field-body');
    const left = ae(body, 'field-options');
    const tabs = ae(left, 'field-tabs');
    ae(tabs, `field-tab${lookup ? '' : ' active'}`, at(c, '常规', 'General'));
    ae(tabs, `field-tab${lookup ? ' active' : ''}`, at(c, '查阅', 'Lookup'));
    const list = ae(left, 'field-list');
    const put = (zh, en, value) => {
      const row = ae(list, 'field-property');
      ae(row, 'field-label', at(c, zh, en));
      ae(row, 'field-value', value);
    };
    if (field) (lookup ? lookupProperties : generalProperties)(c, field, put);
    const help = lookup ? at(c, '指定在数据表视图中用于显示此字段的控件类型。按 F1 获取帮助。',
      'Choose the type of control used to display this field in Datasheet view. Press F1 for help.') :
      at(c, '数据类型决定可在字段中存储的值的种类。按 F1 获取有关数据类型的帮助。',
        'The data type determines the kind of values that users can store in the field. Press F1 for help on data types.');
    ae(body, 'field-help', help);
  }

  function designer(host, c) {
    const root = ae(host, 'table-design');
    const top = ae(root, 'field-pane');
    const grid = ae(top, 'field-grid');
    grid.style.fontSize = `${c.fontSize}px`;
    const head = ae(grid, 'field-head');
    ae(head, 'table-corner');
    ae(head, 'field-name', at(c, '字段名称', 'Field Name'));
    ae(head, 'field-type', at(c, '数据类型', 'Data Type'));
    ae(head, 'field-description', at(c, '说明(可选)', 'Description (Optional)'));
    const count = c.fields.length;
    const limit = c.frame === 'none' ? Math.min(16, count + 1) : 12;
    const current = c.field ?? 0;
    const first = startAt(count + 1, limit, current);
    for (let i = first; i < first + limit; i++) {
      const f = c.fields[i];
      const row = ae(grid, `field-row${i === current ? ' selected' : ''}`);
      const key = ae(row, 'field-key');
      if (f?.key) accessIcon(key, 'key', 14);
      ae(row, 'field-name', f?.name);
      const type = ae(row, 'field-type');
      ae(type, 'field-type-name', local(c, f?.type), 'span');
      if (i === current) ae(type, 'field-drop');
      ae(row, 'field-description', f?.description);
    }
    if (c.frame !== 'none') scrollbar(top, Math.max(count + 1, 255), limit, first);
    properties(root, c, c.fields[current]);
  }

  window.buildAccessTables = (host, c) => {
    if (c.view === 'designer') designer(host, c);
    else datasheet(host, c);
  };
})();
