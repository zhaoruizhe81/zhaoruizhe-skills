import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { simulate } from './simulator.mjs';

// 使用生成器本身解析引用、实例、内联表达式和绑定刷新顺序。原型只经 stdin 传入。
const frontend = `
import json, sys
from rp_language import compile_language, validate_source_tree
try:
    source = json.load(sys.stdin)
    validate_source_tree(source)
    if source.get('tokens'):
        from rp_language_cli import _apply_numeric_tokens
        source = _apply_numeric_tokens(source)
    _, ir = compile_language(source)
    print(json.dumps(ir, allow_nan=False))
except (ValueError, TypeError, KeyError, AttributeError) as error:
    sys.exit(str(error))
`;

function compile(spec) {
  if (typeof spec === 'string') spec = JSON.parse(spec);
  if (!spec || typeof spec !== 'object' || Array.isArray(spec)) throw new Error('需要 RP/1 JSON 对象');
  const result = spawnSync('python3', ['-B', '-c', frontend], {
    cwd: fileURLToPath(new URL('../../scripts/zee-rp/scripts/', import.meta.url)),
    input: JSON.stringify(spec), encoding: 'utf8', maxBuffer: 32 * 1024 * 1024, timeout: 30_000,
  });
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error(result.stderr.trim() || `RP/1 编译失败 ${result.signal ?? result.status}`);
  return JSON.parse(result.stdout);
}

const supported = new Set(`set-variable set-text set-panel-state link show hide toggle enable disable
  set-check set-selected raise-event data-add data-delete data-update data-filter data-clear-filter
  data-sort data-clear-sort data-page`.split(/\s+/));
const expressions = new Set(['literal', 'variable', 'widget', 'item', 'binary', 'call']);

function inspect(ir) {
  const errors = [], warnings = [];
  const ids = new Map(ir.symbols.map(s => [s.name, s.id]));
  const pages = ir.pages.map(p => p.slug);
  const links = new Map(ir.pages.map(p => [p.name, p.slug]));
  const redirects = new Map();
  const navigation = Object.fromEntries(pages.map(id => [id, new Set()]));
  const nodes = keys => Object.fromEntries(keys.map(k => [k, { readers: new Set(), writers: new Set() }]));
  const variables = nodes(Object.keys(ir.variables)), widgets = nodes([...ids.values()]);
  function reads(ast, owner) {
    if (!ast || typeof ast !== 'object') return;
    if (ast.kind && !expressions.has(ast.kind)) {
      errors.push(`${owner} 未支持表达式 ${ast.kind}`);
      return;
    }
    if (ast.kind === 'variable' || ast.variable) variables[ast.name ?? ast.variable].readers.add(owner);
    if (ast.kind === 'widget' || ast.kind === 'item') widgets[ids.get(ast.name ?? ast.repeater)].readers.add(owner);
    for (const child of Object.values(ast)) reads(child, owner);
  }
  for (const page of ir.pages) {
    for (const ix of page.interactions) {
      for (const event of ix.events) for (const branch of event.cases) {
        const owner = ids.get(branch.bridgeCaller ?? ix.trigger) ?? page.slug;
        reads(branch.when, owner);
        for (const action of branch.actions) {
          if (!supported.has(action.type)) errors.push(`${ix.sourcePointer} 未支持动作 ${action.type}`);
          if (action.type === 'link') {
            const destination = links.get(action.page);
            navigation[page.slug].add(destination);
            if (event.event === 'OnLoad' && !branch.when && !branch.condition) redirects.set(page.slug, destination);
          }
          if (action.type === 'set-variable') variables[action.variable].writers.add(owner);
          if (action.target) widgets[ids.get(action.target)].writers.add(owner);
          reads(action.runtime, owner);
          reads(action.predicate, owner);
          reads(action.rows, owner);
          reads(action.updates, owner);
        }
      }
    }
  }
  const reachable = new Set([pages[0]]);
  for (const id of reachable) for (const dest of navigation[id]) reachable.add(dest);
  const visited = new Set();
  for (const id of pages) {
    if (!reachable.has(id)) warnings.push(`从首页无法到达页面 ${id}`);
    navigation[id] = [...navigation[id]];
    const path = new Set();
    for (let p = id; redirects.has(p) && !visited.has(p); p = redirects.get(p)) {
      if (path.has(p)) {
        warnings.push(`加载页面时循环跳转 ${[...path, p].join(' → ')}`);
        break;
      }
      path.add(p);
    }
    for (const p of path) visited.add(p);
  }
  for (const [name, { readers, writers }] of Object.entries(variables)) {
    if (!readers.size) warnings.push(`变量 ${name} ${writers.size ? '只写未读' : '未使用'}`);
  }
  for (const node of [...Object.values(variables), ...Object.values(widgets)]) {
    node.readers = [...node.readers].sort();
    node.writers = [...node.writers].sort();
  }
  return { errors, warnings, pages, dependencies: { variables, widgets, navigation } };
}

export function analyze(spec) {
  try {
    return inspect(compile(spec));
  } catch (error) {
    return { errors: [error.message], warnings: [] };
  }
}

export function createSimulator(spec) {
  const ir = compile(spec);
  const { errors } = inspect(ir);
  if (errors.length) throw new Error(errors.join('\n'));
  return simulate(ir);
}
