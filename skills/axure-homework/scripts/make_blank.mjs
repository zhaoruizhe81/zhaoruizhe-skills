import { validateBlank } from '../src/core/templates.mjs';
import { runEdit } from '../src/repair/edit.mjs';

const usage = '参数 <Axure 原生空白模板> <输出副本> [9|11]';
runEdit(usage, (buffer, args) => {
  if (args.length > 1) throw new Error(usage);
  validateBlank(buffer, args[0] ?? 9);
  return buffer;
});
