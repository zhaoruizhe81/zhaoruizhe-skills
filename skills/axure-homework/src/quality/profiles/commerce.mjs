const quantityName = name => /^(?:q\d*|qty\w*|quantity\w*|count\d*|cart(?:Total|Amount|Items)?\d*)$|(?:qty|quantity|_count)\d*$|数量/i.test(name)
  || /^(?:item|goods|product|sku|dish|order|basket|buy|cart)(?:Count|Num|Size)\w*$/i.test(name);
const sign = text => /^[+＋]$/.test(text) ? 1 : /^[-−－–—]$/.test(text) ? -1 : 0;
const array = v => Array.isArray(v) ? v : [v];

// 单子节点的按钮经常把 click 放在外层 box，符号放在内层 label。
function cell(node) {
  let click;
  while (node) {
    click ??= node.on?.click ?? node.on?.OnClick ?? node.onClick;
    const value = node.text ?? node.value;
    if (value != null || node.children.length !== 1) {
      return { value, click, text: typeof value === 'string' ? value.trim() : value, where: node.where };
    }
    node = node.children[0];
  }
}

function unwrap(expr) {
  if (['number', 'text'].includes(expr?.fn)) return unwrap(expr.args?.[0]);
  if (expr?.expr) return unwrap(expr.expr);
  if (typeof expr !== 'string') return expr;
  return expr.trim().replace(/^=|^\[\[|\]\]$/g, '').trim().replace(/^(?:text|number)\((.*)\)$/, '$1');
}

function reference(expr) {
  const v = unwrap(expr);
  if (v?.variable) return v.variable;
  if (v?.item) return `item.${v.item}`;
  if (v?.widget?.ref) return `@${v.widget.ref}`;
  if (typeof v === 'string' && /^(?:\$|var\.|item\.|@)?[\w-]+$/.test(v) && !/^\d+$/.test(v)) {
    return v.replace(/^\$|^var\./, '');
  }
}

function binary(expr) {
  const v = unwrap(expr);
  if (typeof v !== 'string') return v ?? {};
  const match = v.match(/^(.+?)\s*(>=|<=|!=|==|>|<|\+|-)\s*(-?\d+(?:\.\d+)?|[$@\w.]+)$/);
  if (!match) return {};
  const operand = x => Number.isFinite(Number(x)) ? Number(x) : x;
  return { left: operand(match[1]), op: match[2], right: operand(match[3]) };
}

function protects(condition, key, step) {
  if (typeof condition === 'string') {
    const parts = unwrap(condition).split('||');
    if (parts.length > 1) return parts.every(part => protects(part, key, step));
    const terms = parts[0].split('&&');
    if (terms.length > 1) return terms.some(term => protects(term, key, step));
  }
  const { left, op, right } = binary(condition);
  if (op === '&&') return protects(left, key, step) || protects(right, key, step);
  if (op === '||') return protects(left, key, step) && protects(right, key, step);
  const reversed = reference(right) === key;
  if (!reversed && reference(left) !== key) return false;
  const bound = reversed ? left : right;
  if (!Number.isFinite(bound)) return false;
  if (op === '!=') return bound === 0 && step === 1;
  if (op === '==' || op === (reversed ? '<=' : '>=')) return bound >= step;
  return op === (reversed ? '<' : '>') && Math.floor(bound) + 1 >= step;
}

function assignments(action) {
  if (typeof action === 'string') {
    const match = action.match(/^([\w.$@]+)\s*=\s*(.+)$/);
    return match ? [[reference(match[1]), `=${match[2]}`]] : [];
  }
  if (action?.type === 'set-variable' || action?.['set-variable']) return [[action.variable ?? action['set-variable'], action.value]];
  if (action?.type === 'set-text') return [[`@${action.target?.ref ?? action.target}`, action.text]];
  if (action?.type === 'data-update') return Object.entries(action.set ?? {}).map(([k, v]) => [`item.${k}`, v]);
  if (!action?.type && action?.set) return Object.entries(action.set).map(([k, v]) => [reference(k), v]);
  return [];
}

function changes(click) {
  const result = [];
  for (const branch of click?.cases ?? [{ actions: click?.actions ?? click }]) {
    if (!branch || branch.when === false) continue;
    const spent = new Map();
    for (const action of array(branch.actions ?? branch.do)) {
      for (const [key, value] of assignments(action)) {
        if (!key) continue;
        const clamped = value?.fn === 'max' && value.args?.includes(0);
        const expr = clamped ? value.args.find(v => v !== 0) : value;
        const { left, op, right } = binary(expr);
        let delta;
        if (reference(left) === key && Number.isFinite(right) && ['+', '-'].includes(op)) delta = op === '+' ? right : -right;
        if (reference(right) === key && Number.isFinite(left) && op === '+') delta = left;
        if (delta < 0) spent.set(key, (spent.get(key) ?? 0) - delta);
        const guarded = clamped || protects(branch.when, key, spent.get(key)) ||
          (action.type === 'data-update' && protects(action.where, key, -delta));
        const unknown = delta == null && !(['+', '-'].includes(op) && Number.isFinite(right)) &&
          (value?.fn || value?.op || /^=|^\[\[/.test(value));
        result.push({ key, delta, guarded, unknown });
      }
    }
  }
  return result;
}

function checkQuantity(node, cells, variables, report) {
  const buttons = cells.filter(c => sign(c.text));
  if (!buttons.length) return false;
  const both = new Set(buttons.map(c => sign(c.text))).size === 2;
  const actions = buttons.map(btn => changes(btn.click));
  const writers = actions.flat().filter(c => c.delta).map(c => c.key);
  const refs = new Set();
  const displayed = new Set();
  let numeric = false;
  for (const { text } of cells) {
    if (/^\d+$/.test(text)) numeric = true;
    if (typeof text === 'string' && !/^(?:\$|=|\[\[)/.test(text)) continue;
    const key = reference(text);
    if (key) displayed.add(key);
    if (key && (writers.includes(key) || quantityName(key) || variables?.[key]?.type === 'number' || typeof variables?.[key] === 'number')) refs.add(key);
  }
  if (!numeric && !refs.size && !writers.some(quantityName) && !(both && (writers.length || displayed.size))) return false;
  if (!both) report.errors.push(`${sign(buttons[0].text) > 0 ? '[只有加没有减]' : '[只有减没有加]'} ${node.where}`);
  const target = !numeric && displayed.size === 1 ? [...displayed][0] : writers.find(key => !refs.size || refs.has(key)) ?? [...refs][0];
  buttons.forEach(({ text, where }, i) => {
    const relevant = actions[i].filter(c => !target || c.key === target);
    const direction = sign(text);
    const label = `${where} 「${text}」${target ?? ''}`;
    if (relevant.some(c => c.delta * direction < 0)) {
      report.errors.push(`[数量动作无效] ${label} 存在反向更新`);
    } else if (!relevant.some(c => c.delta * direction > 0)) {
      if (relevant.some(c => c.unknown)) report.warns.push(`[数量动作需复核] ${label} 未识别表达式方向或下限`);
      else report.errors.push(`[数量动作无效] ${label} 缺少对应方向的点击更新`);
    }
    if (relevant.some(c => c.delta < 0 && !c.guarded)) report.errors.push(`[缺少零值保护] ${label} 减量可能使数量为负`);
  });
  return true;
}

const hint = /合计|实付|应付|小计|支付|总计|结算|总价|总额|付款金额/;
const currency = /[¥￥]\s*\d|\d\s*元/;
function literal(value) {
  if (typeof value === 'number') return String(value);
  if (typeof value === 'string' && !/^(?:=|\[\[|\$)|\$\{/.test(value.trim())) return value.trim();
  if (['concat', 'text'].includes(value?.fn) && Array.isArray(value.args)) {
    const parts = value.args.map(literal);
    if (parts.every(Boolean)) return parts.join('');
  }
  return '';
}

function usesQuantity(value) {
  if (typeof value === 'string') return [...value.matchAll(/(?:\$|var\.|item\.)([\w-]+)/g)].some(m => quantityName(m[1]));
  if (!value || typeof value !== 'object') return false;
  if ([value.variable, value.item, value['set-variable']].some(k => typeof k === 'string' && quantityName(k))) return true;
  return Object.values(value).some(usesQuantity);
}

function checkMoney(nodes, report) {
  for (const node of nodes) {
    const text = literal(node.text);
    if (hint.test(text) && (currency.test(text) || /(?:合计|应付|实付|小计|总价|总额|支付金额)\s*[：:]?\s*\d+\.\d+$/.test(text))) {
      report.errors.push(`[金额写死] ${node.where} 「${text}」`);
    }
    const texts = node.children.map(c => literal(cell(c).text));
    for (let i = 0; i < texts.length - 1; i++) {
      const key = texts[i];
      if (!hint.test(key) || currency.test(key) || /(?:支付方式|支付时间|支付状态)/.test(key)) continue;
      let amount = texts[i + 1];
      if (/^[¥￥]$/.test(amount)) amount += texts[i + 2] ?? '';
      if (/^[¥￥]?\s*\d[\d,]*(?:\.\d+)?\s*元?$/.test(amount)) {
        report.errors.push(`[金额写死] ${node.where} 「${key} ${amount}」`);
      }
    }
  }
}

export function checkCommerce(page, nodes, variables, report, explicit) {
  const name = `${page?.name ?? ''} ${page?.id ?? ''}`;
  const history = /历史|订单列表|我的订单|订单记录|history|order[-_]?list/i.test(name);
  let cart = explicit || /购物车|结算|支付|收银台|确认订单|checkout|payment|\bcart\b/i.test(name) || usesQuantity([page?.on, page?.bindings]);
  let stepper = false;
  for (const node of nodes) {
    if (node.children.length > 1 && checkQuantity(node, node.children.map(cell), variables, report)) stepper = true;
    cart ||= usesQuantity([node.text, node.value, node.on, node.onClick]);
  }
  if (stepper || (cart && !history)) checkMoney(nodes, report);
}
