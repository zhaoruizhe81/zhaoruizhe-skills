import { spawn } from 'node:child_process';
import { join } from 'node:path';
import { createInterface } from 'node:readline';

// 每次启动一个服务，只允许一个在途请求。关闭管道后等子进程退出再交付结果。
export function callMcp(engine, name, args, { env = process.env, timeoutMs = 120_000 } = {}) {
  return new Promise((resolve, reject) => {
    const grouped = process.platform !== 'win32';
    const child = spawn(process.execPath, [join(engine, 'bin/mcp.mjs')], {
      cwd: engine, env, detached: grouped, stdio: 'pipe',
    });
    const lines = createInterface({ input: child.stdout, crlfDelay: Infinity });
    let id = 1;
    let reply, failure, shutdownTimer, killTimer;
    const method = () => id === 1 ? 'initialize' : 'tools/call';
    const deadline = setTimeout(() => fail(new Error(`${method()} 超时 (${timeoutMs} ms)`)), timeoutMs);
    const interrupt = () => fail(new Error('MCP 调用中断'));
    process.once('SIGINT', interrupt);
    process.once('SIGTERM', interrupt);

    function signal(value) {
      if (!child.pid) return;
      try {
        if (grouped) process.kill(-child.pid, value);
        else child.kill(value);
      } catch (error) {
        if (error.code !== 'ESRCH') failure ??= error;
      }
    }

    function terminate() {
      if (killTimer) return;
      signal('SIGTERM');
      killTimer = setTimeout(() => signal('SIGKILL'), 500);
    }

    function fail(error) {
      if (failure) return;
      failure = error;
      clearTimeout(shutdownTimer);
      child.stdin.destroy();
      terminate();
    }

    child.on('error', fail);
    child.stdin.on('error', fail);
    lines.on('error', fail);
    child.stderr.on('error', fail);
    child.stderr.setEncoding('utf8').on('data', text => process.stderr.write(text));
    child.once('close', (code, exitSignal) => {
      clearTimeout(deadline);
      clearTimeout(shutdownTimer);
      clearTimeout(killTimer);
      process.off('SIGINT', interrupt);
      process.off('SIGTERM', interrupt);
      lines.close();
      const stoppedByDriver = killTimer && ['SIGTERM', 'SIGKILL'].includes(exitSignal);
      if (!reply || (code !== 0 && !stoppedByDriver)) {
        failure ??= new Error(`${method()} 子进程退出 (${exitSignal ?? code})`);
      }
      if (failure) reject(Object.assign(failure, { reply }));
      else resolve(reply.result);
    });

    function send(message) {
      child.stdin.write(JSON.stringify({ jsonrpc: '2.0', ...message }) + '\n');
    }

    lines.on('line', line => {
      if (failure || reply || !line.trim()) return;
      try {
        const message = JSON.parse(line);
        if (message?.jsonrpc !== '2.0') throw new Error('无效 JSON-RPC 版本');
        if (typeof message.method === 'string') {
          if (message.id != null) {
            const response = message.method === 'ping' ? { result: {} }
              : { error: { code: -32601, message: 'Method not found' } };
            send({ id: message.id, ...response });
          }
          return;
        }
        if (message.error) {
          reply = message;
          throw new Error(`${method()} JSON-RPC ${message.error.code} ${message.error.message}`);
        }
        if (message.id !== id || !message.result || typeof message.result !== 'object' || Array.isArray(message.result)) {
          reply = message;
          throw new Error(`${method()} JSON-RPC 响应与请求不匹配`);
        }
        if (id === 1) {
          send({ method: 'notifications/initialized' });
          id = 2;
          send({ id, method: method(), params: { name, arguments: args } });
        } else {
          reply = message;
          clearTimeout(deadline);
          child.stdin.end();
          shutdownTimer = setTimeout(terminate, 500);
        }
      } catch (error) {
        fail(error);
      }
    });
    send({ id, method: method(), params: {
      protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'driver', version: '1.0.0' },
    } });
  });
}
