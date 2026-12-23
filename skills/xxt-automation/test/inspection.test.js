import test from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import fs from 'node:fs';
import {tmpdir} from 'node:os';
import {join,dirname} from 'node:path';
import {chromium} from 'playwright';
import {identity} from '../src/browser.js';
import {learning} from '../src/learning.js';
import {storage} from '../src/store.js';
import {onlineReading} from '../src/reading.js';
import {documentAction,inspectTask} from '../src/inspection.js';
import {inCard} from '../src/card-context.js';

function setup(t) {
  const home=fs.mkdtempSync(join(tmpdir(),'xxt-inspection-'));
  t.after(()=>fs.rmSync(home,{recursive:true,force:true}));
  const db=storage(home);
  const state={cookies:[{name:'_uid',value:'9516651',domain:'.chaoxing.com',path:'/'}],origins:[]};
  const account=identity(state);
  db.write('session',{account,state});
  const index=learning(db,account);
  t.after(()=>index.close());
  index.catalog({cid:'1',clz:'2',name:'课程'},[{id:'3',name:'阅读',done:false}]);
  const add=(type,content={},title=type)=>index.discover('1:2','3',[{type,content,title}])[0];
  return {db,index,add,account,dir:join(home,'workspace',account,'1-2','3')};
}

test('离线提取和页码读取仅用本任务缓存，不把预览当作某页，不动状态',async t=>{
  const {db,index,add}=setup(t);
  t.mock.method(chromium,'launch',()=>assert.fail('离线读取不应启动浏览器'));
  const id=add('article',{text:'图文正文',links:['https://example.invalid/SECRET?token=SECRET']});
  const pdf=add('pdf',{text:'未标页码的预览'});
  const extract=await documentAction(db,'extract',id);
  assert.equal(extract.text,'图文正文');
  assert.doesNotMatch(JSON.stringify(extract),/SECRET/);
  for (const page of [1,'1']) {
    const data=await documentAction(db,'page',id,{page});
    assert.equal(data.page.number,1);
    assert.equal(data.page.text,'图文正文');
  }
  for (const page of [0,-1,'',1.5,'1e0',true,{},'9007199254740992',2])
    await assert.rejects(documentAction(db,'page',id,{page}),{code:'ARGS'});
  const missing=await documentAction(db,'page',pdf,{page:'3'});
  assert.equal(missing.missing,true);
  assert.equal(missing.page,null);
  assert.deepEqual(missing.diagnostics,['missing-file']);
  assert.equal(index.task(id).state,'pending');
  assert.equal(index.task(pdf).reading,null);
  assert.equal(chromium.launch.mock.callCount(),0);
});

test('从两页 PDF 提取第二页时不返回其他页的文字',async t=>{
  const {db,dir,add}=setup(t);
  const id=add('pdf');
  const fixture=spawnSync('python3',['-I','-B','-c',`
import pymupdf,sys
doc=pymupdf.open()
for text in ['first-only','second-only']:
    doc.new_page().insert_text((50,100),text)
sys.stdout.buffer.write(doc.tobytes())`]);
  if (fixture.error?.code==='ENOENT' || /No module named 'pymupdf'/.test(fixture.stderr)) return t.skip('需要本地 PyMuPDF');
  assert.equal(fixture.status,0,String(fixture.stderr));
  const file=join(dir,'materials','slides.pdf');
  fs.mkdirSync(dirname(file),{recursive:true});
  fs.writeFileSync(file,fixture.stdout);
  storage(dir).write(`content-${id}`,{id,type:'pdf',materials:[{name:'slides.pdf',path:file,bytes:fixture.stdout.length}]});
  const data=await documentAction(db,'page',id,{page:'2'});
  assert.deepEqual([data.pageCount,data.page.number,data.page.text],[2,2,'second-only']);
  assert.doesNotMatch(JSON.stringify(data),/first-only/);
});

test('拦截跨账号、非文档、考试和工作区符号链接',async t=>{
  const {db,add,dir}=setup(t);
  t.mock.method(chromium,'launch',()=>assert.fail('不应打开受限任务'));
  const id=add('pdf');
  await assert.rejects(documentAction(db,'download',add('video')),{code:'ARGS'});
  await assert.rejects(documentAction(db,'read',add('ppt',{},'限时测验')),{code:'MANUAL'});
  for (const type of ['exam','verification','external'])
    await assert.rejects(inspectTask(db,add(type),{screenshot:true}),{code:'MANUAL'});
  fs.symlinkSync(db.home,dirname(dir));
  await assert.rejects(documentAction(db,'extract',id),/工作目录/);
  const state={cookies:[{name:'_uid',value:'9999',domain:'.chaoxing.com',path:'/'}],origins:[]};
  db.write('session',{state,account:identity(state)});
  await assert.rejects(inspectTask(db,id),{code:'ARGS'});
  assert.equal(chromium.launch.mock.callCount(),0);
});

function offlineSite(t) {
  const site={...setup(t),visits:[],captures:[],title:'阅读',extra:'',done:false};
  const launch=chromium.launch.bind(chromium);
  t.mock.method(chromium,'launch',async opts=>{
    const browser=await launch(opts);
    const create=browser.newContext.bind(browser);
    browser.newContext=async options=>{
      const ctx=await create({...options,offline:true,serviceWorkers:'block'});
      ctx.on('page',page=>{
        const shot=page.screenshot.bind(page);
        page.screenshot=async opts=>{
          site.captures.push({url:page.url(),html:await page.content()});
          return shot(opts);
        };
      });
      await ctx.route('**/*',route=>{
        const path=new URL(route.request().url()).pathname;
        site.visits.push(path);
        const body={
          '/space/index':'<a href="https://mooc1.chaoxing.com/course?courseid=1&clazzid=2">课程</a>',
          '/course':`<div class="chapter_item" id="cur3" onclick="location.href='/lesson'"><span class="catalog_name">${site.title}</span><i class="catalog_state ${site.done?'icon_yiwanc':''}"></i></div>`,
          '/lesson':`<ul class="prev_ul"><li class="active" data-cardid="1">SECRET卡</li><li onclick="location.href='/forbidden'">考试</li></ul>
            <div class="user-info">姓名SECRET 学号9516651</div><input value="SECRET"><iframe hidden srcdoc="<input type=password>"></iframe>
            <div class="ans-attach-ct"><iframe title="SECRET" jobid="${site.job??'doc'}" data-done="false" src="/modules/pdf/index.html?token=SECRET"></iframe></div>${site.extra}`,
          '/modules/pdf/index.html':`<div class="pdf-reader"><span>1/2</span><button onclick="location.href='/turn'">下一页</button></div>
            <a href="/slides.pdf?token=SECRET">下载</a><script>window.secret='SECRET'</script>`,
        }[path];
        return body?route.fulfill({contentType:'text/html; charset=utf-8',body}):route.abort();
      });
      return ctx;
    };
    return browser;
  });
  t.mock.method(globalThis,'fetch',async url=>{
    assert.equal(url.pathname,'/slides.pdf');
    return new Response('%PDF-1.5\nfixture',{headers:{'content-type':'application/pdf'}});
  });
  site.scan=async()=>{
    const data=await onlineReading(site.db,{courseId:'1:2',chapterId:'3'});
    return data.readers.find(r=>r.type==='pdf').taskId;
  };
  return site;
}

test('定向检查关联可见卡、任务点和阅读器，隔离截图，任务变化时不给错页',async t=>{
  const site=offlineSite(t);
  const {db,index,dir}=site;
  const id=await site.scan();
  const before=index.task(id);
  const data=await documentAction(db,'inspect',id,{screenshot:true});
  assert.equal(data.matched,true);
  assert.equal(data.cardId,before.cardId);
  assert.equal(data.points[0].id,before.pointId);
  assert.deepEqual([data.reader.page,data.reader.total],[1,2]);
  assert.equal(data.frames.length,2);
  assert.equal(data.frames[1].counts.reader,1);
  assert.equal(dirname(data.screenshot),dir);
  assert.equal(fs.statSync(data.screenshot).mode&0o777,0o600);
  assert.equal(fs.readFileSync(data.screenshot).subarray(1,4).toString(),'PNG');
  assert.equal(site.captures[0].url,'about:blank');
  assert.doesNotMatch(JSON.stringify([data,site.captures]),/SECRET|9516651|chaoxing|token|<script|_uid/i);
  site.job='different';
  const changed=await inspectTask(db,id,{screenshot:true});
  assert.equal(changed.changed,true);
  assert.equal(changed.reason,'point-missing');
  assert.notEqual(changed.points[0].id,before.pointId);
  assert.equal(changed.screenshot,null);
  assert.equal(site.captures.length,1);
  assert.deepEqual(index.task(id),before);
  assert.ok(!site.visits.some(p=>['/turn','/forbidden'].includes(p)));
  assert.equal(globalThis.fetch.mock.callCount(),0);
});

test('视频源未就绪时只确认唯一任务点，不把同一点的其它媒体当成旧片段',async t=>{
  const site=offlineSite(t);
  const {db,index}=site;
  site.extra='<div class="ans-attach-ct"><iframe jobid="video-test" data-type="video" srcdoc="<video controls></video>"></iframe></div>';
  const doc=await site.scan();
  const {cardId,points}=await inspectTask(db,doc);
  const point=points.find(p=>p.type==='video');
  assert.ok(point);
  const [id]=inCard({id:cardId},()=>index.media('1:2','3',[{type:'video',index:1,mediaId:'old',point}]));
  const before=index.task(id);
  const result=await inspectTask(db,id);
  assert.deepEqual([result.matched,result.matchScope],[true,'point']);
  site.extra=site.extra.replace('video controls','video controls preload=none src=/other.mp4');
  const changed=await inspectTask(db,id);
  assert.deepEqual([changed.changed,changed.reason,changed.matchScope],[true,'media-mismatch','point']);
  assert.deepEqual(index.task(id),before);
});

test('目录变为考试时不打开章节，登录、验证和身份切换均无截图',async t=>{
  const site=offlineSite(t);
  const id=site.index.tasks()[0].id;
  site.title='限时考试';
  await assert.rejects(inspectTask(site.db,id,{screenshot:true}),{code:'MANUAL'});
  assert.ok(!site.visits.includes('/lesson'));
  site.title='阅读';
  for (const [extra,code] of [['<input type=password>','AUTH'],['<div>请完成安全验证</div>','MANUAL'],
    ['<script>document.cookie="_uid=222; domain=.chaoxing.com; path=/"</script>','AUTH']]) {
    site.extra=extra;
    await assert.rejects(inspectTask(site.db,id,{screenshot:true}),{code});
  }
  assert.deepEqual(site.captures,[]);
  assert.equal(fs.existsSync(site.dir),false);
});

test('仅 download 取可见直链，read 以目录已完成回执为准',async t=>{
  const site=offlineSite(t);
  const id=await site.scan();
  const download=await documentAction(site.db,'download',id);
  assert.equal(download.downloaded,true);
  assert.equal(globalThis.fetch.mock.callCount(),1);
  assert.equal(download.materials[0].path,join(site.dir,'materials','slides.pdf'));
  assert.doesNotMatch(JSON.stringify(download),/SECRET|token|_uid/i);
  site.done=true;
  const read=await documentAction(site.db,'read',id);
  assert.equal(read.confirmed,true);
  assert.equal(read.scope,'chapter');
  assert.equal(read.attempted,false);
  assert.doesNotMatch(JSON.stringify(read),/SECRET|token|_uid/i);
  assert.ok(!site.visits.some(p=>['/turn','/forbidden'].includes(p)));
});
