import { evaluate } from './expression.mjs';

const check = kind => kind === 'radio' || kind === 'checkbox';
const choice = kind => kind === 'combobox' || kind === 'listbox';
const changeEvent = kind => check(kind) ? 'OnSelectedChange' : choice(kind) ? 'OnSelectionChange' : 'OnTextChange';

// repeat 的符号 ID 使用键的哈希。按展开后树的顺序另建从零开始的下标别名。
function indexPage(root, symbols) {
  const widgets = new Map(), groups = new Map();
  function visit(node, parent, state, repeater) {
    const id = symbols.get(node.name);
    const alias = id?.replace(/\[([a-f0-9]{16})\]/g, (_, key, offset) => {
      const prefix = id.slice(0, offset);
      if (!groups.has(prefix)) groups.set(prefix, new Map());
      const group = groups.get(prefix);
      if (!group.has(key)) group.set(key, group.size);
      return `[${group.get(key)}]`;
    });
    const kind = node.type;
    const item = {
      node, id, alias, parent, state, repeater, kind, name: node.name,
      text: choice(kind) ? node.options[node.selectedIndices?.[0] ?? node.selectedIndex ?? 0] ?? '' : node.value ?? node.text ?? '',
      visible: !node.hidden && node.visible !== false, enabled: !node.disabled,
      checked: node.checked ?? node.selected ?? false, current: node.states?.[0]?.name,
    };
    if (item.name) widgets.set(item.name, item);
    for (const child of node.children ?? []) visit(child, item, null, repeater);
    for (const branch of node.states ?? []) visit(branch.root, item, branch.name, repeater);
    if (kind === 'repeater') {
      item.rows = structuredClone(node.rows);
      item.page = 1;
      visit(node.template, item, null, item);
    }
  }
  visit(root);
  return widgets;
}

export function simulate(ir) {
  const variables = new Map(Object.entries(ir.variables).map(([k, v]) => [k, v.value]));
  const symbols = new Map(ir.symbols.map(s => [s.name, s.id]));
  const pages = new Map(ir.pages.map(p => [p.name, p]));
  let page, widgets, events, depth = 0, firings = 0;

  function widget(name, rowIndex) {
    const base = widgets.get(name);
    if (!base) throw new Error(`页面 ${page.slug} 找不到元件 ${name}`);
    if (!base.repeater) return base;
    const row = base.repeater.view[rowIndex];
    if (!row) throw new Error(`中继器 ${base.repeater.id} 没有可见行 ${rowIndex}`);
    if (!row.widgets.has(name)) row.widgets.set(name, { ...base, row });
    return row.widgets.get(name);
  }

  function resolve(ref, rowIndex) {
    if (typeof ref !== 'string' || !ref) throw new Error('需要元件 ID');
    const exact = [], suffix = [];
    for (const w of widgets.values()) {
      const ids = [w.id, w.alias, w.repeater && w.id?.replace('/item/', '/')].filter(Boolean);
      if (w.name === ref || ids.includes(ref) || ids.includes(`${page.slug}/${ref}`)) exact.push(w);
      else if (ids.some(id => id.endsWith('/' + ref))) suffix.push(w);
    }
    const hits = exact.length ? exact : suffix;
    if (hits.length !== 1) throw new Error(`${page.slug} 元件 ${ref} ${hits.length ? '不唯一，请指定路径' : '不存在'}`);
    if (rowIndex !== undefined && (!hits[0].repeater || !Number.isInteger(rowIndex) || rowIndex < 0)) {
      throw new Error(`无效中继器行 ${rowIndex}`);
    }
    return widget(hits[0].name, rowIndex ?? 0);
  }

  function effective(w, key) {
    while (w) {
      if (!w[key] || (key === 'visible' && w.state && w.parent.current !== w.state)) return false;
      w = w.parent?.repeater ? widget(w.parent.name, w.row.index) : w.parent;
    }
    return true;
  }

  function value(ast, row, item = row?.item) {
    return evaluate(ast, variables, name => widget(name, row?.index), item);
  }

  function refresh(rep) {
    let rows = rep.rows.filter(r => !rep.filter || value(rep.filter, null, r));
    if (rep.sort) {
      const { column, ascending } = rep.sort;
      rows.sort((a, b) => (a[column] < b[column] ? -1 : a[column] > b[column] ? 1 : 0) * (ascending ? 1 : -1));
    }
    const size = rep.node.pageSize || rows.length || 1;
    rep.page = Math.max(1, Math.min(rep.page, Math.ceil(rows.length / size)));
    rows = rows.slice((rep.page - 1) * size, rep.page * size);
    rep.view = rows.map((item, index) => ({ item, index, widgets: new Map() }));
    for (const row of rep.view) fire(rep.name, 'OnItemLoad', row);
  }

  function data(action, rep, row) {
    const matches = item => value(action.predicate, row, item);
    switch (action.type) {
      case 'data-add':
        for (const cells of action.rows) rep.rows.push(Object.fromEntries(cells.map((cell, i) => [action.columns[i], value(cell, row)])));
        break;
      case 'data-delete': rep.rows = rep.rows.filter(item => !matches(item)); break;
      case 'data-update':
        for (const item of rep.rows) if (matches(item)) {
          for (const update of action.updates) item[update.column] = value(update.runtime, row, item);
        }
        break;
      case 'data-filter': case 'data-clear-filter': rep.filter = action.predicate; rep.page = 1; break;
      case 'data-sort': rep.sort = action; break;
      case 'data-clear-sort': rep.sort = null; break;
      case 'data-page':
        rep.page = ({ next: rep.page + 1, previous: rep.page - 1, last: Infinity })[action.pageType] ?? Number(action.page);
        break;
      default: throw new Error(`未支持动作 ${action.type}`);
    }
  }

  function change(w, next) {
    if (w.kind !== 'input' && !choice(w.kind)) {
      if (typeof next !== 'boolean') throw new Error(`${w.id} 需要布尔值`);
      if (w.checked === next) return;
      const group = w.kind === 'radio' ? 'group' : 'selectionGroup';
      if (next && w.node[group]) for (const other of widgets.values()) {
        if (other.name !== w.name && other.node[group] === w.node[group]) change(widget(other.name, w.row?.index), false);
      }
      w.checked = next;
      return fire(w.name, 'OnSelectedChange', w.row);
    }
    if (choice(w.kind)) {
      if (!w.node.options.includes(next)) throw new Error(`${w.id} 未声明选项 ${next}`);
      if (w.text === next) return;
    }
    w.text = String(next);
    fire(w.name, changeEvent(w.kind), w.row);
  }

  function run(actions, row) {
    // 同一 case 里对同一中继器的连续修改只在最后一次修改后加载行。
    const active = widgets, last = new Map();
    for (const a of actions) if (a.type.startsWith('data-')) last.set(a.target, a);
    for (const a of actions) {
      const w = a.target && widget(a.target, row?.index);
      const next = a.runtime ? value(a.runtime, row) : a.text ?? a.value ?? a.checked;
      switch (a.type) {
        case 'link': return load(pages.get(a.page));
        case 'set-variable': variables.set(a.variable, next); break;
        case 'set-text': w.text = String(next); break;
        case 'set-check': case 'set-selected': change(w, next); break;
        case 'show': case 'hide': case 'toggle': w.visible = a.type === 'toggle' ? !w.visible : a.type === 'show'; break;
        case 'enable': case 'disable': w.enabled = a.type === 'enable'; break;
        case 'set-panel-state':
          if (w.current === a.state) break;
          w.current = a.state;
          fire(w.name, 'OnPanelStateChange', row);
          break;
        case 'raise-event': fire(w.name, a.eventType === 278 ? 'OnPanelStateChange' : 'OnClick', row); break;
        default:
          data(a, w, row);
          if (last.get(w.name) === a) refresh(w);
      }
      if (active !== widgets) return;
    }
  }

  function fire(trigger, name, row) {
    const cases = events.get(trigger)?.get(name);
    if (!cases) return;
    if (depth >= 64) throw new Error(`E_RUNTIME_LIMIT ${page.slug} 事件递归超过 64 层`);
    depth++;
    const active = widgets;
    try {
      let matched = false;
      for (const branch of cases) {
        if (branch.isNewIfGroup) matched = false;
        if (matched && ['else', 'else-if'].includes(branch.condition)) continue;
        if (branch.when && !value(branch.when, row)) continue;
        if (++firings > 10_000) throw new Error(`E_RUNTIME_LIMIT ${page.slug} 单步触发超过 10000 个用例`);
        matched = true;
        run(branch.actions, row);
        if (active !== widgets) return;
      }
    } finally {
      depth--;
    }
  }

  function load(destination) {
    page = destination;
    widgets = indexPage(page.root, symbols);
    const active = widgets;
    events = new Map(page.interactions.map(ix => [ix.trigger, new Map(ix.events.map(e => [e.event, e.cases]))]));
    for (const trigger of events.keys()) {
      const w = widgets.get(trigger);
      if (w?.kind === 'repeater') refresh(w);
      else fire(trigger, 'OnLoad');
      if (active !== widgets) return;
    }
    for (const w of widgets.values()) if (w.kind === 'repeater' && !w.view) refresh(w);
  }

  function act({ event, target, value, rowIndex }) {
    firings = 0;
    if (event === 'load' && (!target || target === 'page' || target === page.slug)) return fire('page', 'OnLoad');
    const w = resolve(target, rowIndex);
    if (event === 'load') return fire(w.name, 'OnLoad', w.row);
    if (!effective(w, 'visible') || !effective(w, 'enabled')) throw new Error(`${w.id} 不可操作`);
    if (event === 'click') {
      if (check(w.kind)) change(w, w.kind === 'radio' || !w.checked);
      return fire(w.name, 'OnClick', w.row);
    }
    if (event === 'change' || event === 'input') {
      if (event === 'change' && value === undefined) return fire(w.name, changeEvent(w.kind), w.row);
      if (value == null || !(w.kind === 'input' || choice(w.kind) || check(w.kind))) throw new Error(`${w.id} 无效输入`);
      return change(w, value);
    }
    throw new Error(`未支持事件 ${event}`);
  }

  function read(ref) {
    if (ref.page === true) return page.slug;
    if (ref.variable !== undefined) {
      if (!variables.has(ref.variable)) throw new Error(`未声明变量 ${ref.variable}`);
      return variables.get(ref.variable);
    }
    const w = resolve(ref.widget, ref.rowIndex);
    switch (ref.property) {
      case 'text': return w.text;
      case 'value': return check(w.kind) ? w.checked : w.text;
      case 'visible': case 'enabled': return effective(w, ref.property);
      case 'state': if (w.kind === 'dynamic-panel') return w.current;
    }
    throw new Error(`${w.id} 未支持属性 ${ref.property}`);
  }

  load(ir.pages[0]);
  return { act, read };
}
