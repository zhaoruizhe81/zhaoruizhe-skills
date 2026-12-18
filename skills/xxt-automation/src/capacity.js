import path from 'node:path';
import lockfile from 'proper-lockfile';
import { randomUUID } from 'node:crypto';
import { storage } from './store.js';

function alive({pid}) {
  if (!Number.isSafeInteger(pid) || pid < 1) return false;
  try { process.kill(pid,0); return true; }
  catch (e) { return e.code === 'EPERM'; }
}

// 仅在登记、释放和调整上限时串行写入，浏览器运行期间不持有全局锁。
async function update(root, change) {
  const db = storage(root);
  // proper-lockfile 按目标路径登记锁，须与 default 的账号目录区分。
  const release = await lockfile.lock(path.join(db.home,'capacity.json'),{
    realpath:false, stale:10000,
    retries:{retries:20,minTimeout:30,maxTimeout:100}
  });
  try {
    const capacity = db.read('capacity',{maxRunning:3,jobs:[]});
    capacity.jobs = capacity.jobs.filter(alive);
    change(capacity);
    if (!Number.isInteger(capacity.maxRunning) || capacity.maxRunning<1 || capacity.maxRunning>32)
      throw Object.assign(new Error('并发上限应为 1 至 32 的整数'),{code:'ARGS'});
    db.write('capacity',capacity);
    return summary(capacity);
  } finally { await release(); }
}

function summary({maxRunning,jobs}) {
  const running = jobs.filter(alive).length;
  return {maxRunning,running,available:Math.max(0,maxRunning-running)};
}

export function limits(root,value) {
  if (value === undefined) return summary(storage(root).read('capacity',{maxRunning:3,jobs:[]}));
  return update(root,c=>{ c.maxRunning = value; });
}

export async function withCapacity(root,fn) {
  const id = randomUUID();
  await update(root,c=>{
    if (c.jobs.length >= c.maxRunning)
      throw Object.assign(new Error(`已达到并发任务上限 ${c.maxRunning}，请用 xxt limits 查看`),{code:'ELOCKED'});
    c.jobs.push({pid:process.pid,id});
  });
  try { return await fn(); }
  finally { await update(root,c=>{ c.jobs = c.jobs.filter(job=>job.id!==id); }); }
}
