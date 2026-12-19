import { trimToSinglePage } from './zee-rp/scripts/trim-to-single-page.mjs';
import { readRp } from './zee-rp/scripts/rp-read.mjs';
import { runEdit } from '../src/repair/edit.mjs';

const usage = '参数 <src> <dst>，仅保留首个页面记录';
runEdit(usage, (buffer, args) => {
  if (args.length) throw new Error(usage);
  const first = readRp(buffer).pages.sort((a, b) => a.record - b.record)[0];
  if (!first || first.counts.widgets || first.counts.interactions) throw new Error('仅可裁剪首个页面为空的实验文件');
  const output = trimToSinglePage(buffer);
  const after = readRp(output);
  if (after.pages.length !== 1 || after.counts.widgets !== first.counts.widgets) throw new Error('裁剪后的页面或元件数量异常');
  return output;
});
