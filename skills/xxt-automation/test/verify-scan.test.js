import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { storage } from '../src/store.js';
import { identity } from '../src/browser.js';

// 在离线拦截器之后监听实际课程请求，避免把滑块页的加载时间算进间隔。
const traceCourses='data:text/javascript,'+encodeURIComponent(`
  import { chromium } from ${JSON.stringify(import.meta.resolve('playwright'))};
  import { appendFileSync } from 'node:fs';
  const launch=chromium.launch.bind(chromium);
  chromium.launch=async options=>{
    const browser=await launch(options);
    const create=browser.newContext.bind(browser);
    browser.newContext=async options=>{
      const context=await create(options);
      context.on('request',request=>{
        const url=new URL(request.url());
        if (url.pathname==='/course') appendFileSync(process.env.XXT_HOME+'/visits',
          JSON.stringify([url.searchParams.get('courseid'),performance.now()])+'\\n');
      });
      return context;
    };
    return browser;
  };
`);

function setup(t) {
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'xxt-verify-scan-'));
  t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
  const state={cookies:[{name:'_uid',value:'123',domain:'.chaoxing.com',path:'/'}],origins:[]};
  storage(dir).write('session',{state,account:identity(state)});
  const marker=name=>path.join(dir,name);
  fs.writeFileSync(marker('launch-mode'),'');
  fs.writeFileSync(marker('works'),'');
  fs.writeFileSync(marker('verify-scan'),'');
  async function run(expected,...args) {
    const result=await promisify(execFile)(process.execPath,
      ['--import','./fixtures/offline.js','--import',traceCourses,'bin/xxt.js','todo','--interval','2',...args,'--json'],
      {env:{...process.env,XXT_HOME:dir},timeout:30000}).catch(error=>{
        if (error.killed || !Number.isInteger(error.code)) throw error;
        return error;
      });
    assert.equal(result.code??0,expected,result.stderr || result.stdout);
    const data=JSON.parse(result.stdout);
    assert.deepEqual(JSON.parse(fs.readFileSync(marker('launch-mode'),'utf8')),
      {headless:!args.includes('--wait-verification'),muted:true});
    assert.equal(data.code,expected);
    if (!args.includes('--resume')) {
      const visits=fs.readFileSync(marker('visits'),'utf8').trim().split('\n').map(line=>JSON.parse(line));
      const next=visits.findIndex(([id])=>id==='3');
      assert.ok(next>0 && visits[next-1][0]==='1','应从第一门课进入第二门课');
      const gap=visits[next][1]-visits[next-1][1];
      t.diagnostic(`跨课程请求间隔 ${gap.toFixed(1)} ms`);
      assert.ok(gap>=1900,`跨课程请求间隔过短：${gap.toFixed(1)} ms`);
    }
    return data;
  }
  return {marker,run};
}

function assertComplete(data) {
  assert.equal(data.scanned,2);
  assert.deepEqual(data.issues,[]);
  assert.deepEqual(data.tasks.map(task=>task.course.id).sort(),['1:2','1:2','1:2','3:4','3:4','3:4']);
}

test('todo 遇到第二门课滑块时退出 4，解除后 --resume 跳过第一门课',async t=>{
  const {marker,run}=setup(t);
  const paused=await run(4);
  assert.ok(fs.existsSync(marker('slider-shown')));
  assert.equal(paused.verification?.type,'slider');
  fs.unlinkSync(marker('visited-first'));
  fs.writeFileSync(marker('verified'),'');
  assertComplete(await run(0,'--resume'));
  assert.equal(fs.existsSync(marker('visited-first')),false);
});

test('todo --wait-verification 在滑块页面自行跳回后继续扫描',async t=>{
  const {marker,run}=setup(t);
  fs.writeFileSync(marker('auto-return'),'');
  const data=await run(0,'--wait-verification');
  assert.ok(fs.existsSync(marker('slider-shown')));
  assert.ok(fs.existsSync(marker('verified')));
  assertComplete(data);
});
