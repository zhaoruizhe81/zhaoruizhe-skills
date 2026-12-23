import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync,rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { launch,identity } from '../src/browser.js';
import { readChapter,observeChapter } from '../src/reading.js';
import { learning } from '../src/learning.js';
import { storage } from '../src/store.js';

test('PPT 预览滚过末图后等外层卡片延迟回执，重读同一宿主时跳过',async t=>{
  const home=mkdtempSync(join(tmpdir(),'xxt-ppt-'));
  t.after(()=>rmSync(home,{recursive:true,force:true}));
  const browser=await launch();
  t.after(()=>browser.close());
  const ctx=await browser.newContext({serviceWorkers:'block'});
  await ctx.addCookies([{name:'_uid',value:'100001',domain:'.chaoxing.com',path:'/'}]);
  const owner=identity(await ctx.storageState());
  const page=await ctx.newPage();
  await ctx.route('**/*',route=>{
    const body={
      '/chapter':`<div class="ans-attach-ct" id="slides"><iframe data-type="ppt" jobid="doc" width="500" height="440" src="/modules/pdf/index.html"></iframe></div>
        <div class="ans-attach-ct" data-done="false" jobid="other"><video controls></video></div>
        <script>setTimeout(()=>window.AttachmentSetting={control:true,defaults:{clazzId:42},attachments:[{type:'document',job:true,jobid:'doc'}]},350)</script>`,
      '/modules/pdf/index.html':'<iframe id="panView" width="420" height="320" src="/preview"></iframe>',
      '/preview':`<!doctype html><style>body,ul{margin:0;padding:0}li{height:280px}footer{height:210px}</style>
        <div class="fileBox"><ul>${[1,2,3].map(i=>`<li><img width="240" height="220"><span class="pageNum">${i}</span></li>`).join('')}</ul></div><footer></footer>
        <script>addEventListener('scroll',()=>{
          if(scrollY+innerHeight>=document.documentElement.scrollHeight)
            setTimeout(()=>top.document.querySelector('#slides').classList.add('ans-job-finished'),330);
        })</script>`
    }[new URL(route.request().url()).pathname];
    return body?route.fulfill({contentType:'text/html',body}):route.abort();
  });
  const index=learning(storage(home),owner);
  t.after(()=>index.close());
  index.catalog({cid:'1',clz:'2',name:'test'},[{id:'3',name:'slides',done:false,points:2}]);
  await page.goto('https://mooc1.chaoxing.com/chapter');
  const inspect=()=>observeChapter(page,index,owner,'1:2','3');
  const read=async()=>readChapter(page,index,owner,'1:2','3',await inspect(),{intervalMs:15,settleMs:2000});
  const [r]=await read();
  assert.deepEqual([r.type,r.before,r.beforeEvidence,r.after,r.afterEvidence],['ppt',false,'AttachmentSetting.job',true,'ans-job-finished']);
  assert.equal(r.scrollTop,730);
  assert.equal(index.task(r.id).state,'done');
  assert.equal(index.task(r.id).reading.after,true);
  assert.equal((await read())[0].attempted,false);
  assert.equal(index.points('1:2','3').find(p=>p.type==='video').done,false);
});

test('内嵌图片预览关联外层的独立任务，滚到末页仍等平台确认',async t=>{
  const home=mkdtempSync(join(tmpdir(),'xxt-panview-'));
  t.after(()=>rmSync(home,{recursive:true,force:true}));
  const browser=await launch();
  t.after(()=>browser.close());
  const ctx=await browser.newContext({serviceWorkers:'block'});
  await ctx.addCookies([{name:'_uid',value:'100001',domain:'.chaoxing.com',path:'/'}]);
  const owner=identity(await ctx.storageState());
  const page=await ctx.newPage();
  await ctx.route('**/*',route=>{
    const body={
      '/chapter':'<iframe width="1010" height="731" src="/card"></iframe>',
      '/card':'<div class="ans-cc"><div class="ans-attach-ct"><div class="ans-job-icon" style="height:22px"></div><iframe width="844" height="600" jobid="doc" class="insertdoc-online-pdf" src="/modules/pdf/index.html"></iframe></div></div>',
      '/modules/pdf/index.html':'<div class="docContainer"><iframe id="wpsView" hidden></iframe><iframe id="panView" width="844" height="546" src="/preview"></iframe></div>',
      '/preview':`<div class="fileBox"><ul>${[1,2,3].map(i=>`<li><img width="710" height="650"><span class="pageNum">${i}</span></li>`).join('')}</ul></div>`
    }[new URL(route.request().url()).pathname];
    return body?route.fulfill({contentType:'text/html',body}):route.abort();
  });
  const index=learning(storage(home),owner);
  t.after(()=>index.close());
  index.catalog({cid:'1',clz:'2',name:'test'},[{id:'3',name:'reading',done:false,points:1}]);
  await page.goto('https://fixture.chaoxing.com/chapter');
  const view=await observeChapter(page,index,owner,'1:2','3');
  assert.equal(view.points.length,1);
  const results=await readChapter(page,index,owner,'1:2','3',view,{intervalMs:10,settleMs:10});
  assert.deepEqual(results.map(r=>[r.type,r.page,r.total,r.reason,r.confirmed]),[['pdf',3,3,'end',false]]);
  assert.equal(index.task(results[0].id).state,'unconfirmed');
});

test('同章 PDF 与图文按宿主顺序阅读，跳过已完成图文，两个末页分别保留未确认',async t=>{
  const home=mkdtempSync(join(tmpdir(),'xxt-readcheck-'));
  t.after(()=>rmSync(home,{recursive:true,force:true}));
  const browser=await launch();
  t.after(()=>browser.close());
  const ctx=await browser.newContext({offline:true,serviceWorkers:'block'});
  await ctx.addCookies([{name:'_uid',value:'100001',domain:'.chaoxing.com',path:'/'}]);
  const owner=identity(await ctx.storageState());
  const page=await ctx.newPage();
  let requests=0;
  page.on('request',()=>requests++);
  const index=learning(storage(home),owner);
  t.after(()=>index.close());
  index.catalog({cid:'1',clz:'2',name:'test'},[{id:'3',name:'mixed',done:false,points:2}]);
  await page.setContent(`<iframe jobid="one" data-type="pdf" data-done="false" srcdoc="<div class=pdf-reader style=height:100px;overflow:auto><div style=height:400px>PDF</div></div>"></iframe>
    <iframe jobid="two" data-type="article" data-done="false" srcdoc="<article style=height:120px;overflow:auto><p style=height:430px>article</p></article>"></iframe>
    <iframe jobid="three" data-type="article" data-done="true" srcdoc="<article style=height:90px;overflow:auto><p style=height:410px>done</p></article>"></iframe>`);
  const view=await observeChapter(page,index,owner,'1:2','3');
  const results=await readChapter(page,index,owner,'1:2','3',view,{intervalMs:15,settleMs:10});
  assert.deepEqual(results.map(r=>[r.type,r.reason,r.confirmed]),[
    ['pdf','end',false],['article','end',false],['article','completed',true],
  ]);
  assert.equal(requests,0);
  assert.equal(index.tasks({pending:true}).length,2);
  assert.deepEqual(results.map(r=>index.task(r.id).state),['unconfirmed','unconfirmed','done']);
  assert.equal(await page.frames()[3].locator('article').evaluate(el=>el.scrollTop),0);
});
