import { setTimeout as delay } from 'node:timers/promises';

const numeric = value => {
  if (typeof value === 'number' && Number.isFinite(value)) return value;
  if (typeof value === 'string' && /^[-+]?\d+(?:\.\d+)?$/.test(value.trim()) && Number.isFinite(Number(value))) return Number(value);
  throw new Error(`非数值 ${JSON.stringify(value)}`);
};
const ops = new Map([
  ['+', (a,b) => a+b], ['-', (a,b) => a-b], ['*', (a,b) => a*b], ['/', (a,b) => a/b],
  ['>', (a,b) => a>b], ['>=', (a,b) => a>=b], ['<', (a,b) => a<b], ['<=', (a,b) => a<=b],
  ['==', (a,b) => a===b], ['!=', (a,b) => a!==b],
]);
const object = x => x !== null && typeof x === 'object' && !Array.isArray(x);
const scalar = x => ['number', 'boolean', 'string'].includes(typeof x) && (typeof x !== 'number' || Number.isFinite(x));
function fields(value, keys) {
  if (!object(value)) throw new Error('需要 JSON 对象');
  for (const name of Object.keys(value)) if (!keys.includes(name)) throw new Error(`未知字段 ${name}`);
}

// 断言只引用明确声明的观测值，表达式不运行脚本，也不从原型复制预期值。
async function expression(expr, read) {
  if (scalar(expr)) return expr;
  if (object(expr)) {
    fields(expr, ['ref']);
    return read(expr.ref);
  }
  if (!Array.isArray(expr) || expr.length !== 3 || !ops.has(expr[0])) throw new Error(`无效断言 ${JSON.stringify(expr)}`);
  const [op, left, right] = expr;
  const a = await expression(left, read), b = await expression(right, read);
  const apply = ops.get(op);
  const value = ['==', '!='].includes(op) ? apply(a, b) : apply(numeric(a), numeric(b));
  if (!scalar(value)) throw new Error('断言算术结果无效');
  return value;
}

function validateRow(index) {
  if (index !== undefined && (!Number.isSafeInteger(index) || index < 0)) throw new Error('rowIndex 需要非负整数');
}

function observation(ref) {
  if (ref?.page === true) return fields(ref, ['page']);
  if (typeof ref?.variable === 'string' && ref.variable) return fields(ref, ['variable', 'number']);
  if (typeof ref?.widget !== 'string' || !ref.widget || !['text','value','visible','enabled','state'].includes(ref.property)) {
    throw new Error(`无效观测项 ${JSON.stringify(ref)}`);
  }
  fields(ref, ['widget','property','number','rowIndex']);
  validateRow(ref.rowIndex);
}

function validate(scenario) {
  fields(scenario, ['name','observe','steps','browser','invariants']);
  if (!object(scenario.observe) || !Array.isArray(scenario.steps) || !scenario.steps.length) throw new Error('场景需要 observe 和非空 steps');
  if (scenario.browser !== undefined) fields(scenario.browser, ['pages','widgets','start']);
  function validateExpression(expr) {
    if (scalar(expr)) return;
    if (object(expr)) {
      fields(expr, ['ref']);
      if (typeof expr.ref !== 'string' || !Object.hasOwn(scenario.observe, expr.ref)) throw new Error(`未声明观测项 ${expr.ref}`);
      return;
    }
    if (!Array.isArray(expr) || expr.length !== 3 || !ops.has(expr[0])) throw new Error(`无效断言 ${JSON.stringify(expr)}`);
    validateExpression(expr[1]);
    validateExpression(expr[2]);
  }
  for (const ref of Object.values(scenario.observe)) {
    observation(ref);
    if (ref.number !== undefined && typeof ref.number !== 'boolean') throw new Error('number 应为布尔值');
  }
  let checks = 0;
  for (const step of scenario.steps) {
    fields(step, ['event','target','value','expect','name','rowIndex']);
    if (step.event !== undefined) {
      validateRow(step.rowIndex);
      if (!['click','input','change','load'].includes(step.event) || typeof step.target !== 'string' || !step.target) throw new Error('事件或目标无效');
      if (['input','change'].includes(step.event) && !scalar(step.value)) throw new Error('输入缺少 value');
    } else if (step.target !== undefined || step.value !== undefined || step.rowIndex !== undefined || !step.expect) throw new Error('步骤缺少事件或预期');
    if (step.expect !== undefined && !object(step.expect)) throw new Error('expect 应为对象');
    for (const [key, expr] of Object.entries(step.expect ?? {})) {
      if (!Object.hasOwn(scenario.observe, key)) throw new Error(`未声明观测项 ${key}`);
      validateExpression(expr);
      checks++;
    }
  }
  if (scenario.invariants !== undefined && !object(scenario.invariants)) throw new Error('invariants 应为对象');
  for (const expr of Object.values(scenario.invariants ?? {})) validateExpression(expr);
  if (!checks && !Object.keys(scenario.invariants ?? {}).length) throw new Error('场景缺少断言');
}

async function sample(adapter, scenario, step, entry) {
  const values = new Map();
  async function read(key) {
    if (typeof key !== 'string' || !Object.hasOwn(scenario.observe, key)) throw new Error(`未声明观测项 ${key}`);
    if (!values.has(key)) {
      const { number, ...ref } = scenario.observe[key];
      const value = await adapter.read(ref);
      if (!scalar(value)) throw new Error(`观测项 ${key} 无有效值`);
      values.set(key, number ? numeric(value) : value);
    }
    return values.get(key);
  }
  entry.assertions = [];
  try {
    for (const [key, expr] of Object.entries(step.expect ?? {})) {
      const actual = await read(key), expected = await expression(expr, read);
      entry.assertions.push({ key, actual, expected, pass: actual === expected });
    }
    for (const [key, expr] of Object.entries(scenario.invariants ?? {})) {
      const actual = await expression(expr, read);
      entry.assertions.push({ invariant: key, actual, expected: true, pass: actual === true });
    }
  } finally {
    entry.values = Object.fromEntries(values);
  }
  const bad = entry.assertions.find(a => !a.pass);
  if (bad) throw new Error(`${bad.key ?? bad.invariant} 预期 ${JSON.stringify(bad.expected)}，实际 ${JSON.stringify(bad.actual)}`);
}

export async function runScenario(adapter, scenario, { settleMs = 0 } = {}) {
  validate(scenario);
  if (!Number.isSafeInteger(settleMs) || settleMs < 0 || settleMs > 60000) throw new Error('settleMs 无效');
  const trace = [];
  const report = { name: scenario.name, verdict: 'FAIL', trace };
  for (const [index, step] of scenario.steps.entries()) {
    const { name, event, target, value, rowIndex } = step;
    const entry = { step: index + 1, name, event, target, rowIndex };
    trace.push(entry);
    try {
      if (event) await adapter.act({ event, target, value, rowIndex });
      // 页面跳转及异步更新可能晚于鼠标事件。仅重读状态，绝不重复提交操作。
      const until = Date.now() + settleMs;
      for (;;) {
        try { await sample(adapter, scenario, step, entry); break; }
        catch (error) {
          if (Date.now() >= until) throw error;
          await delay(50);
        }
      }
    } catch (error) {
      entry.error = error.message;
      report.error = `步骤 ${entry.step} ${name ?? target ?? ''} ${error.message}`;
      break;
    }
  }
  const assertions = trace.flatMap(step => step.assertions ?? []);
  report.coverage = { steps: trace.length, planned: scenario.steps.length, assertions: assertions.length,
    passed: assertions.filter(a => a.pass).length, observed: [...new Set(trace.flatMap(step => Object.keys(step.values ?? {})))] };
  if (!report.error) report.verdict = 'PASS';
  return report;
}
