import fs from 'node:fs';
import path from 'node:path';
import { storage } from './store.js';

const alias = /^[a-z0-9][a-z0-9_-]{0,63}$/;
function invalid(text) { throw Object.assign(new Error(text),{code:'ARGS'}); }

function directory(dir, create = false) {
  if (create) {
    try { fs.mkdirSync(dir,{mode:0o700}); return true; }
    catch (e) { if (e.code !== 'EEXIST') throw e; }
  }
  const stat = fs.lstatSync(dir,{throwIfNoEntry:false});
  if (stat && !stat.isDirectory()) invalid('账号路径必须是独立目录，禁止符号链接');
  return create ? false : Boolean(stat);
}

// 目录本身就是账号索引。并发创建不同账号无需共享写锁。
export function accounts(root, notify) {
  const base = path.join(root.home,'accounts');
  function resolve(name,create) {
    if (!alias.test(name)) invalid('账号别名须为 1 至 64 位小写字母、数字、下划线或短横线，以字母或数字开头');
    if (name === 'default') return create ? false : root;
    const dir = path.join(base,name);
    if (create) {
      directory(base,true);
      return directory(dir,true);
    }
    if (!directory(base) || !directory(dir)) invalid(`账号不存在，请先执行 xxt account add ${name}`);
    return storage(dir,notify);
  }
  function names() {
    const entries = directory(base) ? fs.readdirSync(base,{withFileTypes:true}) : [];
    return ['default',...entries.filter(e=>e.isDirectory() && alias.test(e.name) && e.name!=='default').map(e=>e.name).sort()];
  }
  return {names,add:name=>resolve(name,true),open:name=>resolve(name,false)};
}
