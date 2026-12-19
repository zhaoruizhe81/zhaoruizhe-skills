const operators = {
  '+': (a, b) => a + b, '-': (a, b) => a - b, '*': (a, b) => a * b, '/': (a, b) => b ? a / b : 0,
  '==': (a, b) => a === b, '!=': (a, b) => a !== b, '<': (a, b) => a < b, '>': (a, b) => a > b,
  '<=': (a, b) => a <= b, '>=': (a, b) => a >= b, '&&': (a, b) => a && b, '||': (a, b) => a || b,
};
const functions = {
  text: String, number: a => Number(a) || 0, concat: (...args) => args.join(''), not: a => !a,
  lower: a => a.toLowerCase(), upper: a => a.toUpperCase(), length: a => a.length,
  contains: (a, b) => a.includes(b), remove: (a, b) => a.replace(b, ''),
};

// 页面数据绑定仍用 {variable} 和 {left,op,right}，普通表达式已编译为带 kind 的 AST。
export function evaluate(ast, variables, widget, row) {
  const value = child => evaluate(child, variables, widget, row);
  if (ast == null) throw new Error('缺少表达式');
  if (typeof ast !== 'object') return ast;
  if (ast.runtime) return value(ast.runtime);
  if (ast.kind === 'literal') return ast.value;
  if (ast.kind === 'variable' || ast.variable) return variables.get(ast.name ?? ast.variable);
  if (ast.kind === 'widget') {
    const target = widget(ast.name);
    return ['checked', 'selected'].includes(ast.accessor) ? target.checked : target.text;
  }
  if (ast.kind === 'item') {
    if (!row || !Object.hasOwn(row, ast.field)) throw new Error(`缺少中继器行字段 ${ast.field}`);
    return row[ast.field];
  }
  if (Object.hasOwn(operators, ast.op)) return operators[ast.op](value(ast.left), value(ast.right));
  if (ast.kind === 'call' && Object.hasOwn(functions, ast.fn)) return functions[ast.fn](...ast.args.map(value));
  throw new Error(`未支持表达式 ${ast.fn ?? ast.op ?? ast.kind}`);
}
