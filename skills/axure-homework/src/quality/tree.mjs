const shorthand = new Set(`box card row column grid stack label paragraph button badge input divider image icon
  sparkline dynamic-panel panel repeater repeat use when data-table searchable-list form-card kv-list detail-card
  wizard-card master-detail tab-bar nav-bar progress-bar phone-shell stat-row list-item`.split(/\s+/));

function bind(value, env) {
  if (typeof value === 'string' && value.startsWith('$') && Object.hasOwn(env, value.slice(1))) return env[value.slice(1)];
  if (!value || typeof value !== 'object') return value;
  if (Array.isArray(value)) return value.map(item => bind(item, env));
  if (typeof value.$ === 'string') {
    return value.$.split('.').reduce((obj, key) => obj && Object.hasOwn(obj, key) ? obj[key] : undefined, env);
  }
  if (typeof value.format === 'string') return value.format.replace(/\{([\w.-]+)\}/g, (_, key) => bind({ $: key }, env));
  return Object.fromEntries(Object.entries(value).map(([key, v]) => [key, bind(v, env)]));
}

// 只展开当前页面可达的实例。状态和模板单独入表，避免把不同状态的按钮配成一组。
export function pageNodes(spec, page, index, errors) {
  const name = page?.name || page?.id || `pages[${index}]`;
  const nodes = [];
  function visit(raw, parent, env = {}, stack = []) {
    const bad = reason => { errors.push(`[spec 无效] ${parent} ${reason}`); return null; };
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return bad('缺少有效节点');
    const type = raw.type ?? Object.keys(raw).find(k => shorthand.has(k) && typeof raw[k] === 'string');
    if (typeof type !== 'string' || !type.trim()) return bad('节点缺少 type');
    const where = `${parent} / ${raw.id || raw[type] || type}`;
    if (type === 'use') {
      const key = raw.component ?? raw.use;
      const def = spec.components?.[key];
      if (!def?.root) return bad(`找不到组件 ${key}`);
      if (stack.includes(key)) return bad(`组件循环引用 ${[...stack, key].join(' -> ')}`);
      const args = raw.args ?? Object.fromEntries(Object.keys(def.params ?? {}).map(k => [k, raw[k]]));
      return visit(def.root, `${where} (${key})`, bind(args, env), [...stack, key]);
    }
    const { children = [], states, views, template, then, else: otherwise, ...props } = raw;
    if (!Array.isArray(children)) return bad(`${where} children 应为数组`);
    const node = { ...bind(props, env), type, where, children: [] };
    nodes.push(node);
    const child = (n, path = where, scope = env) => visit(n, path, scope, stack);
    node.children = children.map((n, i) => child(n, `${where}[${i}]`)).filter(Boolean);
    for (const group of [states, views]) {
      for (const [key, state] of Object.entries(group ?? {})) {
        const root = state?.root ?? state?.tree ?? state?.body ?? state;
        const branch = Array.isArray(root) ? { children: root } : root;
        child(branch?.children && !branch.type ? { type: 'box', ...branch } : branch, `${where}/${state?.id ?? key}`);
      }
    }
    for (const branch of [then, otherwise]) if (branch) child(branch);
    if (type === 'repeat') {
      const rows = spec.datasets?.[raw.dataset]?.rows;
      if (!Array.isArray(rows)) return bad(`${where} 找不到数据集 ${raw.dataset}`);
      rows.forEach((row, i) => child(template, `${where}[${i}]`, { ...env, [raw.as ?? 'item']: row }));
    } else if (template || type === 'repeater' || raw.repeater?.template) {
      const t = template ?? raw.repeater?.template;
      child(t?.root ?? t, `${where}/template`);
    }
    return node;
  }
  visit(page?.root, name);
  return nodes;
}
