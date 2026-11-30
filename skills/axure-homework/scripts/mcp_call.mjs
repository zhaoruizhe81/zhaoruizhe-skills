// 通过 stdio 驱动 zee-rp MCP 服务器调用工具
// 用法: node mcp_call.mjs <toolName> <input.json>
import { spawn } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const ZEE = join(HERE, 'zee-rp');
const toolName = process.argv[2];
const input = JSON.parse(readFileSync(resolve(HERE, process.argv[3]), 'utf8'));

const child = spawn('node', [join(ZEE, 'bin', 'mcp.mjs')], { stdio: ['pipe', 'pipe', 'pipe'], cwd: ZEE });
let buf = '';
const send = obj => child.stdin.write(JSON.stringify(obj) + '\n');
const pending = new Map();
let nextId = 1;

child.stdout.on('data', d => {
  buf += d.toString();
  let idx;
  while ((idx = buf.indexOf('\n')) >= 0) {
    const line = buf.slice(0, idx).trim();
    buf = buf.slice(idx + 1);
    if (!line) continue;
    let msg;
    try { msg = JSON.parse(line); } catch { continue; }
    if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); }
  }
});
child.stderr.on('data', d => process.stderr.write('[mcp-err] ' + d.toString()));

const request = (method, params) => new Promise(res => {
  const id = nextId++;
  pending.set(id, res);
  send({ jsonrpc: '2.0', id, method, params });
});

const initRes = await request('initialize', {
  protocolVersion: '2024-11-05',
  capabilities: {},
  clientInfo: { name: 'driver', version: '0.0.1' },
});
send({ jsonrpc: '2.0', method: 'notifications/initialized' });
console.log('server:', initRes.result?.serverInfo?.name, initRes.result?.serverInfo?.version);

const t0 = Date.now();
const res = await request('tools/call', { name: toolName, arguments: input });
const secs = ((Date.now() - t0) / 1000).toFixed(1);
console.error(`[tool ${toolName} took ${secs}s]`);
const value = res.result?.structuredContent ?? res.result;
const text = typeof value === 'string' ? value : JSON.stringify(value, null, 1);
// 大结果截断输出，保留完整到文件
const full = resolve(HERE, 'mcp_last_result.json');
await import('node:fs').then(fs => fs.writeFileSync(full, text));
console.log(text.length > 4000 ? text.slice(0, 4000) + `\n...[truncated, full at ${full}]` : text);
child.kill();
process.exit(0);
