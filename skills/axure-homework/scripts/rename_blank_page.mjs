import { validateBlank } from '../src/core/templates.mjs';
import { runEdit, renamePages } from '../src/repair/edit.mjs';

const usage = '参数 <空白模板> <输出副本> [9|11]';
runEdit(usage, (buffer, args) => {
  if (args.length > 1) throw new Error(usage);
  const version = validateBlank(buffer, args[0] ?? 9, { requireName: false });
  const result = renamePages(buffer, () => 'Page 1');
  validateBlank(result, version);
  return result;
});
