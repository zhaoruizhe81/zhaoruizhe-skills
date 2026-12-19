// node scripts/mcp_call.mjs <tool> <input.json> [--result <新文件.json>] [--timeout-ms <毫秒>]
import { mkdtempSync, readFileSync, realpathSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { basename, dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { writeExclusive } from '../src/core/io.mjs';
import { newDestination, prepareGeneration, verifyGeneration } from '../src/generate/prototype.mjs';
import { callMcp } from '../src/generate/stdio.mjs';

const scripts = dirname(fileURLToPath(import.meta.url));
const engine = join(scripts, 'zee-rp');
const temporaryResult = () => join(mkdtempSync(join(tmpdir(), 'mcp-')), 'result.json');

function toolValue(result) {
  if (result.structuredContent != null) return result.structuredContent;
  if (!Array.isArray(result.content)) throw new Error('MCP 工具响应缺少 content 或 structuredContent');
  if (result.content.length === 1 && result.content[0].type === 'text') {
    try { return JSON.parse(result.content[0].text); } catch { /* 普通文本保留原响应 */ }
  }
  return result;
}

let resultFile, response, value;
try {
  const { positionals, values } = parseArgs({ allowPositionals: true, options: {
    result: { type: 'string' }, 'timeout-ms': { type: 'string', default: '120000' },
  } });
  const [tool, input] = positionals;
  if (positionals.length !== 2 || !tool || !input) {
    throw new Error('用法 node scripts/mcp_call.mjs <tool> <input.json> [--result <新文件.json>] [--timeout-ms <毫秒>]');
  }
  const args = JSON.parse(readFileSync(resolve(scripts, input), 'utf8'));
  if (!args || typeof args !== 'object' || Array.isArray(args)) throw new Error('工具参数必须是 JSON 对象');
  if (values.result !== undefined) {
    const requested = newDestination(engine, values.result);
    if (!/\.json$/i.test(requested) || /\.rp\.baseline\.json$/i.test(requested) ||
        (dirname(requested) === realpathSync.native(scripts) && basename(requested).toLowerCase() === 'mcp_last_result.json') ||
        [args.source, args.sourcePath, args.spec, args.output].some(path => typeof path === 'string' && resolve(path) === requested)) {
      throw new Error('--result 需要独立的新 .json 文件路径');
    }
    resultFile = requested;
  }
  const timeoutMs = Number(values['timeout-ms']);
  if (!Number.isInteger(timeoutMs) || timeoutMs < 1 || timeoutMs > 2 ** 31 - 1) {
    throw new Error('--timeout-ms 需要 1 至 2147483647 之间的整数');
  }
  let request = { args, env: { ...process.env } };
  if (tool === 'generate_prototype') {
    const { prepareTemplate } = await import('../src/core/templates.mjs');
    request = prepareGeneration(engine, args, prepareTemplate, timeoutMs);
  }
  request.env.PYTHONDONTWRITEBYTECODE = '1';
  response = await callMcp(engine, tool, request.args, { env: request.env, timeoutMs });
  value = toolValue(response);
  if (response.isError || value?.ok === false || ['failed', 'error', 'conflict'].includes(value?.status)) {
    throw new Error(value?.message || value?.diagnostics?.[0]?.message || `${tool} 调用失败`);
  }
  if (tool === 'generate_prototype') verifyGeneration(value, request.args.output);
} catch (error) {
  process.exitCode = 1;
  console.error(`[mcp] ${error.message}`);
  value = { status: 'failed', message: error.message, diagnostics: value?.diagnostics, response: error.reply ?? response };
}

// 保留完整 MCP 内容（含图片和文本），终端只展示业务结果摘要。
function save(file, record) {
  writeExclusive(file, JSON.stringify(record, null, 2) + '\n');
  console.error(`[mcp] result=${file}`);
}
try {
  const record = process.exitCode || response === value ? value
    : value && typeof value === 'object' && !Array.isArray(value) ? { ...value, response } : { value, response };
  save(resultFile ?? temporaryResult(), record);
} catch (error) {
  process.exitCode = 1;
  console.error(`[mcp] 结果写入失败 ${error.message}`);
  value = { status: 'failed', message: error.message, response: response ?? value };
  try { save(temporaryResult(), value); } catch { console.error(JSON.stringify(value)); }
}
const text = JSON.stringify(value, null, 2);
console.log(text.length > 4000 ? `${text.slice(0, 4000)}\n…` : text);
