// 从项目根目录执行 node scripts/axure_publish.mjs <命令>，所有路径均为绝对路径。
// inspect --version 9|11                       只读列出同版本的进程、窗口、菜单和对话框
// inspect /abs/project.rp                     只读按文件版本和唯一 AXDocument 定位
// publish /abs/project.rp --output /abs/empty [--timeout-ms 120000]
//   先在 macOS 打开本次副本并置前。只支持唯一文档和可读的 AX 本地发布路径、按钮，
//   可从已开的本地对话框继续。路径必须与指定空目录的物理路径完全相同。需要 swift 和辅助功能权限。
// watch /abs/project.rp --output /abs/empty [--timeout-ms 120000]
//   启动后人工核对目录并点本地发布。只读取文件，适合 Qt 自绘控件或焦点被抢的场景。
// verify /abs/project.rp --output /abs/html --since-ms 1797706120000
//   离线复查，时间戳须用本次发布开始前的 Date.now()。只支持标准压缩格式的 Axure HTML。
// JSON 输出。0 成功，1 暂停或超时，2 参数或读取失败。保留现场，超时后先核查结果再决定重试。
import { parseArgs } from 'node:util';
import { classifyDialog } from '../src/runtime/dialogs.mjs';
import { inspectAxure } from '../src/runtime/axure.mjs';
import { checkPublication, project, publish } from '../src/runtime/publish.mjs';

async function main() {
  const { positionals, values } = parseArgs({ allowPositionals: true, options: {
    version: { type: 'string' }, output: { type: 'string' }, 'timeout-ms': { type: 'string' }, 'since-ms': { type: 'string' },
  } });
  const [mode, file] = positionals;
  const { output, version, 'timeout-ms': timeout, 'since-ms': since } = values;
  if (mode === 'inspect' && positionals.length <= 2 && output === undefined && timeout === undefined && since === undefined &&
      (file ? version === undefined : ['9', '11'].includes(version))) {
    const input = file ? project(file) : { version: Number(version) };
    const state = inspectAxure(input.version, 15000, input.file);
    for (const process of state.processes ?? [state]) {
      for (const window of process.windows) if (window.kind === 'dialog') window.dialog = classifyDialog(window);
    }
    return { status: 'observed', ...state };
  }
  if (positionals.length === 2 && output && version === undefined) {
    if (mode === 'verify' && since && timeout === undefined) {
      const input = project(file);
      const { signature, ...publication } = checkPublication({ ...input, output }, Number(since));
      return { status: publication.ok ? 'completed' : 'incomplete', file, version: input.version, output, sinceMs: Number(since), publication };
    }
    if (['publish', 'watch'].includes(mode) && since === undefined) {
      return publish({ mode, file, output, timeoutMs: Number(timeout ?? 120000) });
    }
  }
  throw new Error('用法见 scripts/axure_publish.mjs 文件头，命令为 inspect、publish、watch 或 verify');
}

try {
  const result = await main();
  console.log(JSON.stringify(result, null, 2));
  if (!['completed', 'observed'].includes(result.status)) process.exitCode = 1;
} catch (error) {
  console.log(JSON.stringify({ status: 'failed', reason: error.message }));
  process.exitCode = 2;
}
