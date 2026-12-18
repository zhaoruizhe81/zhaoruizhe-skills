#!/usr/bin/env node
import { Command } from 'commander';
import { tailLogs } from '../src/logs.js';
import { limits } from '../src/capacity.js';
import { storage, clean, message, exitCode } from '../src/store.js';
import { identity, login, launch, withPage, authStatus, forget } from '../src/browser.js';
import { readPassword } from '../src/signin.js';
import { listCourses, chapters } from '../src/catalog.js';
import { active, control, key, select } from '../src/runner.js';
import { background, execute, snapshot } from '../src/jobs.js';
import { accounts } from '../src/accounts.js';
import { listWorks, workDetail } from '../src/works.js';
import { workspace } from '../src/workspace.js';
import { plan } from '../src/planner.js';
import { setTimeout as sleep } from 'node:timers/promises';
import { readWithVerification } from '../src/verification.js';

const json = process.argv.slice(2).includes('--json');
const notify = json ? () => {} : console.log;
let root, db, registry, account, help = '';
const cli = new Command().name('xxt').version('1.0.0').description('学习通课程与播放管理')
  .option('--account <alias>','指定本地账号，默认 default',(name,previous)=>{
    if (previous !== undefined) invalid('只能指定一个账号');
    return name;
  })
  .option('--json','输出单个 JSON 对象').exitOverride();
if (json) cli.configureOutput({writeOut:s => { help += s; },writeErr:()=>{}});

function output(data = {}, code = 0, error = null) {
  process.exitCode = code;
  if (json) console.log(JSON.stringify({account,requiresHuman:[3,4].includes(code), ...data, ok:code===0, code, error}));
  else if (error) console.error(error);
}
function invalid(text) { throw Object.assign(new Error(text),{code:'ARGS'}); }

const management = cli.command('account').description('管理本地账号');
cli.hook('preAction',(_,cmd)=>{
  const selected = cli.opts().account;
  if (cmd.parent === management || cmd.opts().allAccounts || cmd.name()==='limits') {
    if (selected !== undefined) invalid('账号管理和汇总查询不可同时使用 --account');
    return;
  }
  account = selected ?? 'default';
  db = registry.open(account);
});
management.command('add <alias>').description('创建空账号，重复添加保留原数据').action(name=>{
  const created = registry.add(name);
  notify(`${name} ${created?'已创建':'已存在'}`);
  output({account:name,created});
});
function overview(detailed) {
  const rows = registry.names().map(name=>{
    try {
      const store = registry.open(name);
      const hasSession = !!store.read('session');
      const task = snapshot(store.read('tasks'));
      const {state,active,runId,requiresHuman} = task;
      return {account:name,hasSession,...(detailed ? task : {state,active,runId,requiresHuman})};
    } catch(e) {
      return {account:name,state:'error',error:message(e),errorCode:exitCode(e)};
    }
  });
  for (const r of rows) notify(`${r.account}  ${r.error || labels[r.state]}  ${r.hasSession?'有本地会话':''} ${r.course?.name ?? ''}`);
  const failure = rows.find(r=>r.errorCode);
  output({accounts:rows,requiresHuman:rows.some(r=>r.requiresHuman)},failure?.errorCode,failure?.error);
}
management.command('list').description('列出账号和本地会话状态').action(()=>overview(false));
cli.command('limits').description('查询或设置跨账号任务并发上限').option('--max-running <n>','最大任务数 1 至 32').action(async ({maxRunning})=>{
  if (maxRunning!==undefined && !/^[1-9]\d?$/.test(maxRunning)) invalid('并发上限应为 1 至 32 的整数');
  const data = await limits(root.home,maxRunning===undefined ? undefined : Number(maxRunning));
  notify(`任务占用 ${data.running}/${data.maxRunning}，可用 ${data.available}`);
  output(data);
});

cli.command('init').description('初始化配置，保留已有设置').action(() => {
  const cfg = db.config();
  if (!db.read('config')) db.write('config',cfg);
  notify(`数据目录 ${db.home}`);
  output({home:db.home});
});
cli.command('doctor').description('检查配置和浏览器').action(async () => {
  db.config();
  const browser = await launch(true);
  const chromium = browser.version();
  await browser.close();
  const hasSession = !!db.read('session');
  notify(`Node ${process.version} · ${db.home} · Chromium ${chromium} 启动正常`);
  notify(hasSession ? '本地有会话，使用 xxt list 检查在线状态' : '尚未登录，请运行 xxt login');
  output({node:process.version,home:db.home,chromium,hasSession});
});
cli.command('login').description('登录学习通，默认手动登录')
  .option('--qr','显示扫码登录入口').option('--username <name>','登录账号')
  .option('--password-stdin','从标准输入读取密码').option('--remember','用系统钥匙串保存凭据并启用重登')
  .option('--wait-verification','遇到验证等待本人操作').action(async ({qr,username,passwordStdin,remember,waitVerification}) => {
  if (qr && (username!==undefined || passwordStdin || remember)) invalid('扫码与密码登录选项冲突');
  if ((username!==undefined)!==!!passwordStdin || (remember && !passwordStdin) || (passwordStdin && !username?.trim()))
    invalid('密码登录需同时指定 --username 和 --password-stdin');
  const credentials = passwordStdin ? {username:username.trim(),password:await readPassword(process.stdin)} : undefined;
  await db.exclusive(() => login(db,notify,{qr,credentials,remember,waitVerification}));
  output({hasSession:true,remembered:!!remember,method:qr?'qr':credentials?'password':'manual'});
});
const auth = cli.command('auth').description('管理登录凭据');
auth.command('status').description('在线检查登录状态，不触发重登').action(async()=>{
  const data = await db.exclusive(()=>authStatus(db));
  notify('当前会话有效');
  output(data);
});
auth.command('forget').description('删除保存的密码，保留会话').action(async()=>{
  await db.exclusive(()=>forget(db));
  notify('已关闭自动重登');
  output({remembered:false,autoLogin:false});
});
cli.command('logout').description('清除本地会话、课程和任务记录').action(async () => {
  await db.exclusive(async () => {
    await forget(db);
    for (const name of ['session','courses','tasks','control']) db.remove(name);
  });
  notify('已清除本地登录状态');
  output({hasSession:false});
});

async function catalog(query,inspect) {
  const courses = [];
  const rows = await db.exclusive(async () => {
    const rows = await withPage(db,new AbortController().signal,async page => {
      const rows = await listCourses(page);
      const selected = inspect ? select(rows,query) : null;
      if (inspect && selected.length !== 1) invalid('inspect 只接受一门课程');
      for (const [i,c] of rows.entries()) {
        if (inspect ? c !== selected[0] : query && (/^\d+$/.test(query) ? Number(query)!==i+1 : !c.name.toLowerCase().includes(query.toLowerCase()))) continue;
        const course = {index:i+1,id:key(c),name:clean(c.name)};
        courses.push(course);
        try {
          const items = await chapters(page,c);
          const marked = items.filter(r => !r.done && r.points > 0);
          Object.assign(course,{completed:items.filter(r=>r.done).length,total:items.length,
            marked:marked.length,points:marked.reduce((n,r)=>n+r.points,0),zero:items.filter(r=>!r.done && r.points===0).length});
          notify(`${course.index}  ${course.name}  章节 ${course.completed}/${course.total} · 正数标记 ${course.marked} 章（合计 ${course.points}）· 零标记 ${course.zero} 章`);
          if (inspect) course.chapters = items.map(r => {
            notify(`  ${r.done?'完成':'待处理'} ${clean(r.name)}`);
            return {id:r.id,name:clean(r.name),done:r.done,points:r.points ?? null};
          });
        } catch (e) {
          if (inspect || ['AUTH','MANUAL'].includes(e.code)) throw e;
          course.error = message(e);
          course.errorCode = exitCode(e);
          notify(`${course.index}  ${course.name}  ${course.error}`);
        }
      }
      return rows;
    });
    db.write('courses',rows);
    return rows;
  });
  if (!rows.length) notify('当前账号暂无课程');
  const failure = courses.find(c=>c.errorCode);
  output(inspect ? {course:courses[0]} : {courses},failure?.errorCode,failure?.error);
}
cli.command('list [query]').description('同步课程及章节进度').action(q=>catalog(q,false));
cli.command('inspect <course>').description('查看一门课的章节明细').action(q=>catalog(q,true));

async function workCommand(input,id,opts) {
  const interval=Number(opts.interval??5);
  if (!Number.isInteger(interval)||interval<2||interval>300) invalid('扫描间隔应为 2 至 300 秒');
  if (opts.download && (opts.file || opts.existing || opts.submit)) invalid('下载素材与上传、提交请分开执行');
  if (id && !/^\d+$/.test(id)) invalid('请使用 works 返回的作业 ID');
  if (id && !opts.file && !opts.existing && (opts.question || opts.submit)) invalid('请指定 --file 或 --existing');
  if (opts.existing && (opts.file || !opts.submit)) invalid('--existing 只用于提交已暂存附件，不能与 --file 混用');
  if (opts.question && !/^[1-9]\d*$/.test(opts.question)) invalid('题号从 1 开始');
  if (opts.submit && opts.submit!==id) invalid('正式提交需用 --submit 再次指定相同的作业 ID');
  const result=await db.exclusive(()=>withPage(db,new AbortController().signal,async page=>{
    const owner=db.read('session').account;
    async function checkOwner() {
      if (identity(await page.context().storageState())!==owner) throw Object.assign(new Error('账号变更'),{code:'AUTH'});
    }
    const rows=await readWithVerification(page,()=>listCourses(page),opts.waitVerification);
    const chosen=select(rows,input,opts.all);
    if (id && chosen.length!==1) invalid('请选择一门课程');
    const courses=[];
    let next=Date.now()+interval*1000;
    async function pace() {
      await sleep(Math.max(0,next-Date.now()));
      next=Date.now()+interval*1000;
    }
    const progress=opts.todo ? workspace(db,owner) : null;
    const targets=chosen.map(key);
    const details=!!opts.details;
    if (opts.resume) {
      const old=progress.read('progress');
      if (!old || old.finished || old.details!==details || JSON.stringify(old.targets)!==JSON.stringify(targets) ||
          !Array.isArray(old.courses) || old.courses.some((c,i)=>c.id!==targets[i])) invalid('没有匹配的未完成扫描，请核对选课和 --details');
      for (const [i,c] of old.courses.entries()) courses.push({...c,index:rows.indexOf(chosen[i])+1});
    }
    function checkpoint(verification=null) {
      progress.write('progress',{updatedAt:new Date().toISOString(),scanned:courses.length,total:chosen.length,
        all:opts.all,finished:courses.length===chosen.length,targets,details,verification,courses});
    }
    if (progress) checkpoint();
    for (const c of chosen.slice(courses.length)) {
      const course={index:rows.indexOf(c)+1,id:key(c),name:clean(c.name)};
      if (id) {
        const work=await workDetail(page,c,id,{...opts,submit:opts.submit===id},owner);
        if (!opts.download) return {course,work};
        await checkOwner();
        const dir=workspace(db,owner,course,id);
        const {downloadMaterials}=await import('../src/materials.js');
        const materials=await downloadMaterials(page,workspace(db,owner,course,id,true).home);
        const data={course,work,materials,directory:dir.home,updatedAt:new Date().toISOString()};
        dir.write('manifest',data);
        return data;
      }
      const scan=async()=>{
        await checkOwner();
        return listWorks(page,c,opts.pending,opts.details,pace);
      };
      Object.assign(course,await readWithVerification(page,scan,opts.waitVerification,progress?checkpoint:undefined));
      if (opts.todo) {
        await checkOwner();
        for (const work of course.works??[]) {
          const dir=workspace(db,owner,course,work.id);
          work.directory=dir.home;
          dir.write('task',{course:{index:course.index,id:course.id,name:course.name},work});
        }
      }
      courses.push(course);
      if (progress) checkpoint();
    }
    if (opts.todo) {
      const dir=workspace(db,owner);
      const issues=courses.flatMap(c=>[
        ...(c.error||c.warning?[{index:c.index,error:c.error,warning:c.warning,code:c.errorCode??7}]:[]),
        ...(c.works??[]).filter(w=>w.detailError).map(w=>({index:c.index,id:w.id,error:w.detailError,code:7})),
      ]);
      const data={scanned:courses.length,updatedAt:new Date().toISOString(),directory:dir.home,issues,tasks:plan(courses)};
      dir.write(opts.all?'todo':'selection',data);
      return data;
    }
    return {courses};
  }));
  if (!json) console.log(JSON.stringify(result,null,2));
  if (result.materials?.some(m=>m.error)) return output(result,2,'部分素材下载失败，请查看 materials');
  if (result.issues?.length) return output(result,result.issues[0].code,'扫描有缺项，请查看 issues');
  const failure=result.courses?.find(c=>c.errorCode);
  output(result,failure?.errorCode,failure?.error);
}
cli.command('todo [courses]').description('按截止时间列出待办，默认扫描全部课程')
  .option('--resume','从同一选课范围上次中断的课程继续')
  .option('--interval <seconds>','主要页面访问间隔，默认 5 秒')
  .option('--wait-verification','等待本人在浏览器完成验证后继续')
  .option('--all','全部课程').option('--details','逐项打开作业，补充作答时间和文件要求')
  .action((courses,opts)=>workCommand(courses,null,{...opts,all:opts.all||!courses,pending:true,todo:true}));
cli.command('works [courses]').description('查看作业和实验章节')
  .option('--interval <seconds>','主要页面访问间隔，默认 5 秒')
  .option('--wait-verification','等待本人在浏览器完成验证后继续')
  .option('--all','所有课程').option('--pending','仅未交、待重做等及未完成实验章节')
  .action((courses,opts)=>workCommand(courses,null,opts));
cli.command('work <course> <id>').description('查看作业详情或上传文件')
  .option('--download','下载题图和参考附件，保存题目清单')
  .option('--file <paths...>','上传附件并暂存').option('--question <n>','题目序号，从 1 开始')
  .option('--existing <names...>','核对指定题目已暂存的全部文件名后提交')
  .option('--submit <id>','上传后提交整份作业，需重复作业 ID')
  .action(workCommand);

async function start(options) {
  options.root = root.home;
  if (options.background) {
    const {data,code,error} = await background(db,options);
    if (data) notify(`任务 ${data.runId} · ${data.state}`);
    return output(data,code,error);
  }
  const task = await execute(db,options);
  const code = task.errorCode || (task.state==='incomplete' ? 2 : 0);
  output(snapshot(task),code,code ? task.detail : null);
}
cli.command('start [courses]').description('按编号或名称启动，多个用逗号分隔')
  .option('--all','同步全部课程并依次学习').option('--background','后台运行').action((input,opts) => {
    if (Boolean(input) === Boolean(opts.all)) invalid('请选择课程或使用 --all');
    return start({input,...opts});
  });
for (const [action,desc] of [['pause','暂停播放'],['stop','停止并保留队列'],['resume','继续任务或恢复队列']]) {
  const cmd = cli.command(action).description(desc);
  if (action === 'resume') cmd.option('--background','后台恢复');
  cmd.action(async opts => {
    if (action === 'resume' && !active(db.read('tasks'))) return start({resume:true,...opts});
    await control(db,action);
    notify(`任务已接收 ${action}`);
    output(snapshot(db.read('tasks')));
  });
}
const labels = {idle:'暂无任务',interrupted:'意外中断，可执行 xxt resume',running:'运行中',paused:'暂停',stopped:'已停止',done:'已完成',manual:'待人工处理',error:'异常',pending:'未完成',incomplete:'未全部完成',waiting:'等待'};
for (const name of ['status','report']) {
  const cmd = cli.command(name).description(name==='status'?'任务快照':'任务与章节明细');
  if (name==='status') cmd.option('--all-accounts','汇总所有账号的任务状态');
  cmd.action(opts => {
    if (opts.allAccounts) return overview(true);
    const data = snapshot(db.read('tasks'),name==='report');
    notify(labels[data.state]);
    if (data.stale) notify('心跳超过 20 秒未更新，请检查进程和日志');
    for (const c of data.courses) {
      notify(`${c.name}  ${labels[c.state]}  ${c.total == null ? '' : `${c.completed}/${c.total}`} ${c.error || ''}`);
      for (const item of c.chapters ?? c.manual) notify(`  ${labels[item.state]} ${item.name}`);
    }
    if (data.chapter) notify(`最近章节 ${data.chapter.name}`);
    if (data.detail) notify(data.detail);
    output(data);
  });
}
cli.command('logs').description('查看最近日志').option('--tail <n>','行数 1 至 1000','20').action(({tail}) => {
  if (!/^[1-9]\d*$/.test(tail) || Number(tail)>1000) invalid('行数应为 1 至 1000');
  const lines = tailLogs(db.home,Number(tail));
  lines.forEach(line=>notify(line));
  output({lines});
});

try {
  root = storage(undefined,notify);
  registry = accounts(root,notify);
  await cli.parseAsync();
} catch (e) {
  if (e.code?.startsWith('commander.')) {
    if (json) output(e.exitCode ? {} : {help:help.trim()},e.exitCode ? 8 : 0,e.exitCode ? message(e) : null);
    else process.exitCode = e.exitCode ? 8 : 0;
  } else output({...e.authStatus,verification:e.verification},exitCode(e),message(e));
}
