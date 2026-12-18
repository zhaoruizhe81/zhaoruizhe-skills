import fs from 'node:fs';
import path from 'node:path';
import { storage } from './store.js';

// 昵称和课程名会变。只用登录身份摘要、课程、班级和作业的稳定标识建目录。
export function workspace(db,account,course,id,materials=false) {
  if (!/^[a-f0-9]{64}$/.test(account) || (course && !/^\d+:\d+$/.test(course.id)) ||
      (id!==undefined && (!course || !/^\d+$/.test(id)))) throw new Error('工作目录标识无效');
  let dir=db.home;
  for (const key of ['workspace',account,course?.id.replace(':','-'),id,materials && 'materials'].filter(Boolean)) {
    dir=path.join(dir,key);
    try { fs.mkdirSync(dir,{mode:0o700}); }
    catch(e) { if (e.code!=='EEXIST') throw e; }
    if (!fs.lstatSync(dir).isDirectory()) throw new Error('工作目录异常或为符号链接');
  }
  return storage(dir);
}
