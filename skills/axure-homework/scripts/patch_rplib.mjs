import { runEdit, renamePages } from '../src/repair/edit.mjs';
import { readRp } from './zee-rp/scripts/rp-read.mjs';

const names = new Map([['Text field', 'Text Field'], ['Radio button', 'Radio Button'], ['List box', 'List Box']]);
const usage = '参数 <Default.rplib> <另存.rplib>，仅统一控件名，文件版本保持不变';
runEdit(usage, (buffer, args) => {
  if (args.length || !process.argv.slice(2).every(s => /\.rplib$/i.test(s))) throw new Error(usage);
  const result = renamePages(buffer, name => names.get(name) ?? name);
  const pages = readRp(result).pages;
  for (const name of names.values()) {
    if (pages.filter(p => p.name === name).length !== 1) throw new Error(`库页缺失或重名 ${name}`);
  }
  return result;
});
