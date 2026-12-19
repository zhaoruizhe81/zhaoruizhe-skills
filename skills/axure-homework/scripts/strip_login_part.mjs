import { runRemove } from '../src/repair/remove-cli.mjs';

// <src> <dst> [page|all] [pageName]，也兼容模式在首位的调用。
const args = process.argv.slice(2);
const isMode = value => value === 'page' || value === 'all';
let interactions = 'page';
if (isMode(args[0])) interactions = args.shift();
else if (isMode(args[2])) [interactions] = args.splice(2, 1);
else if (isMode(args[3])) interactions = args.pop();
runRemove({ interactions }, '登录', args, '[page|all] ');
