import { chromium } from 'playwright';
import { appendFileSync, existsSync, unlinkSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

// 测试进程拦截所有浏览器请求，模拟登录和课程页面。
const launch = chromium.launch.bind(chromium);
chromium.launch = async options => {
  if (process.env.XXT_HOME) {
    const trace=join(process.env.XXT_HOME,'launch-mode');
    if (existsSync(trace)) writeFileSync(trace,JSON.stringify({headless:options.headless,
      muted:options.headless ? !options.ignoreDefaultArgs?.includes('--mute-audio') : !!options.args?.includes('--mute-audio')}));
  }
  const browser = await launch({...options,headless:true});
  const create = browser.newContext.bind(browser);
  browser.newContext = async options => {
    const ctx = await create({...options, serviceWorkers:'block'});
    const audio = existsSync(join(process.env.XXT_HOME,'audio'));
    const marker = name => join(process.env.XXT_HOME,name);
    const verifyScan = existsSync(marker('verify-scan'));
    const wordFill = existsSync(marker('word-fill'));
    const reading=existsSync(marker('chapter-read'));
    if (reading) await ctx.exposeFunction('pageTurn',()=>{
      appendFileSync(marker('turns'),'1');
      if (existsSync(marker('drop-readback-once'))) writeFileSync(marker('disconnect-once'),'');
      if (!existsSync(marker('no-update'))) writeFileSync(marker('doc-done'),'');
    });
    if (existsSync(marker('chapter-quiz'))) await ctx.exposeFunction('sendQuiz',()=>{
      appendFileSync(marker('attempts'),'1');
      if (!existsSync(marker('no-update'))) writeFileSync(marker('complete'),'');
    });
    if (wordFill) await ctx.exposeFunction('recordSubmission',()=>{
      appendFileSync(marker('attempts'),'1');
      if (!existsSync(marker('no-update'))) writeFileSync(marker('submitted'),'');
    });
    if (audio) await ctx.exposeFunction('recordSeek',seconds=>writeFileSync(join(process.env.XXT_HOME,'seek'),String(seconds)));
    await ctx.route('**/*', async route => {
      const url = new URL(route.request().url());
      let body;
      if (existsSync(marker('verify-chapter')) &&
          ['/modules/pdf/index.html','/modules/mixed/index.html','/modules/audio/index.html'].includes(url.pathname)) {
        return route.fulfill({contentType:'text/html; charset=utf-8',body:'<p>请拖动滑块</p>'});
      }
      if (url.pathname === '/login' && existsSync(marker('scan-qr'))) {
        body='<div id="quickCode">扫码</div><script>setTimeout(()=>{document.cookie="_uid=123;domain=.chaoxing.com;path=/";location.href="https://i.mooc.chaoxing.com/space/index"},800)</script>';
      } else if (url.pathname === '/login' && existsSync(marker('form'))) {
        body = `<div id="captcha"></div><input id="phone"><input type="password" id="pwd"><p id="err-txt"></p>
          <button id="loginBtn" onclick="submitLogin()">登录</button>
          <script>function submitLogin(){
            if (pwd.value!==' mock-pass ') document.getElementById('err-txt').textContent='密码错误'+pwd.value;
            else if(phone.value==='challenge') document.body.innerHTML='<p>请拖动滑块</p>';
            else location.href='/success?other='+(phone.value==='other');
          }</script>`;
      } else if (url.pathname === '/success') {
        if (existsSync(marker('timetable'))) appendFileSync(marker('sign-ins'),'1');
        const value=url.searchParams.get('other')==='true'?'456':'123';
        await ctx.addCookies([{name:'fresh',value:'yes',domain:'.chaoxing.com',path:'/'}]);
        await ctx.addCookies([{name:'_uid',value,domain:'.chaoxing.com',path:'/'}]);
        body='<script>location.href="https://i.mooc.chaoxing.com/space/index"</script>';
      } else if (url.pathname === '/login') {
        const value = process.argv.includes('--account') ? '456' : '123';
        await ctx.addCookies([{name:'_uid',value,domain:'.chaoxing.com',path:'/'}]);
        body = '<script>location.href="https://i.mooc.chaoxing.com/space/index"</script>';
      } else if (url.pathname === '/space/index') {
        const fresh = route.request().headers().cookie?.includes('fresh=yes');
        body = '<a href="/course?courseid=1&clazzid=2">测试课程</a>';
        if (verifyScan || existsSync(marker('second-course'))) body += '<a href="/course?courseid=3&clazzid=4">第二门课程</a>';
        if (existsSync(marker('timetable'))) body=`<nav><button onclick="document.body.innerHTML='请先登录'">我的课程</button>
          <button onclick="document.querySelector('main').innerHTML='<iframe src=https://fixture.chaoxing.com/all-courses></iframe>'"><span>课程</span></button>消息</nav>
          <main><h2>课表</h2><a href="/course?courseId=999&clazzId=888">非课程列表</a></main>`;
        else if (existsSync(marker('false-landing'))) body='<p>请先登录</p>';
        else if (options?.storageState && fresh && existsSync(marker('fake-login'))) body='<input type="password">';
        else if (options?.storageState && fresh && existsSync(marker('transparent-space'))) {
          body=`<div style="opacity:0">${body}<p>我的课程</p><p>暂无课程</p></div>`;
        } else if (options?.storageState && fresh && existsSync(marker('switch-user'))) {
          await ctx.addCookies([{name:'_uid',value:'789',domain:'.chaoxing.com',path:'/'}]);
        } else if (!fresh && existsSync(marker('expired'))) body='<div id="captcha"></div><input type="password">';
        else if (!fresh && existsSync(marker('late-expiry'))) body+=`<script>
          setTimeout(()=>document.body.innerHTML='<input type="password">',800);
        </script>`;
      } else if (url.pathname === '/all-courses') {
        appendFileSync(marker('opened-menu'),'1');
        body=existsSync(marker('no-classes'))?'<p>暂无课程</p>':
          '<a href="/course?courseid=1&clazzid=2">测试课程</a><a href="/course?courseid=3&clazzid=4">第二门课程</a>';
      } else if (url.pathname === '/course' && existsSync(marker('resources'))) {
        body=`<nav><button>资料库</button><span class="nav_content" onclick="document.querySelector('iframe').src='https://mooc1.chaoxing.com/resource-list'">资料</span></nav><iframe></iframe>`;
      } else if (url.pathname === '/resource-list') {
        const file=(name,enabled=true)=>`<li><span class="fileName" title="${name}">手册…</span><span>23 KB</span>
          ${enabled?'<a href="/refused?token=SECRET" title="下载" onclick="event.preventDefault();getManual()">下载</a>':''}</li>`;
        const duplicate=existsSync(marker('duplicate'));
        body=`<style>li:not(:hover) a{display:none}</style><script>
          function getManual(){location.href='/native?sign=SECRET'}
          </script><div class="data_list"><ul><li class="folder"><button class="fileName" title="实验" onclick="location.href='/nested'">实验…</button></li>
          ${file('手册 v2.pdf')}${file('只读.pdf',false)}</ul></div><button onclick="location.href='/page2'">下一页</button>`;
        if (duplicate) body=body.replace('/page2','/page2?duplicate=1');
      } else if (url.pathname === '/page2' || url.pathname === '/nested') {
        const name=url.searchParams.has('duplicate')?'手册 v2.pdf':'课件.zip';
        body='<table><tr><td>'+name+'</td><td>1 MB</td></tr></table>';
      } else if (url.pathname === '/native' || url.pathname === '/refused') {
        appendFileSync(marker('resource-requests'),url.pathname);
        if (url.pathname==='/refused' || !route.request().headers().cookie?.includes('_uid=')) return route.fulfill({status:403});
        return route.fulfill({contentType:'application/octet-stream',headers:{'Content-Disposition':'attachment; filename=manual.pdf'},
          body:existsSync(marker('login-html'))?'<html>SECRET</html>':'%PDF-1.5 manual'});
      } else if (url.pathname === '/course') {
        if (existsSync(join(process.env.XXT_HOME,'works'))) {
          let target='/mooc2/work/list';
          if (verifyScan && url.searchParams.get('courseid')==='3') {
            target=existsSync(marker('verified')) ? '/mooc2/work/list?courseid=3' : '/antispiderShowVerify.ac';
          } else if (verifyScan) writeFileSync(marker('visited-first'),'');
          body = `<span class="nav_content" onclick="location.href='${target}'">作业</span>
            <div class="chapter_item" id="cur10"><span class="catalog_name">上机实验一</span></div>`;
          return route.fulfill({contentType:'text/html; charset=utf-8',body});
        }
        if (existsSync(marker('second-course')) && url.searchParams.get('courseid')==='3') {
          writeFileSync(marker('second-visited'),'');
          return route.fulfill({contentType:'text/html; charset=utf-8',body:
            '<div class="chapter_item" id="cur301"><span class="catalog_name">已完成章节</span><i class="catalog_state icon_yiwanc"></i></div>'});
        }
        const offline = join(process.env.XXT_HOME,'disconnect-once');
        if (reading && existsSync(marker('turns')) && existsSync(marker('drop-readback'))) return route.abort('internetdisconnected');
        const closed = join(process.env.XXT_HOME,'close-once');
        if (existsSync(offline)) {
          unlinkSync(offline);
          return route.abort('internetdisconnected');
        }
        if (existsSync(closed)) {
          unlinkSync(closed);
          return browser.close();
        }
        const done = existsSync(join(process.env.XXT_HOME,'complete'));
        if (existsSync(marker('deep-scan'))) {
          const routes=['empty','article','video','quiz','exam','discussion'];
          const html=routes.map((slug,i)=>{
            const green=slug==='quiz' || slug==='empty' && existsSync(marker('seen-empty'));
            return `<div class="chapter_item" id="cur${101+i}" onclick="location.href='https://mooc1.chaoxing.com/deep/${slug}'">
              <span class="catalog_name">${slug==='exam'?'限时考试':slug==='article' && existsSync(marker('revised'))?'新版材料':slug}</span>
              ${green?'<i class="catalog_state icon_yiwanc"></i>':'<i class="catalog_points_yi">0</i>'}</div>`;
          }).join('');
          return route.fulfill({contentType:'text/html; charset=utf-8',body:html});
        }
        if (existsSync(marker('evidence'))) return route.fulfill({contentType:'text/html; charset=utf-8',body:`
          <div class="chapter_item" id="cur101" onclick="location.href='https://mooc1.chaoxing.com/proof'">
          <span class="catalog_name">8.8 章节测验</span><i class="catalog_state ${done?'icon_yiwanc':''}"></i>
          ${done?'<i class="catalog_points_yi" hidden>9</i>':'<i class="catalog_points_yi">0</i>'}</div>`});
        if (existsSync(marker('multi-card'))) return route.fulfill({contentType:'text/html; charset=utf-8',body:`<div class="chapter_item" id="cur101" onclick="location.href='https://mooc1.chaoxing.com/tabs'"><span class="catalog_name">复合章节</span><i class="catalog_state"></i></div>`});
        const module=reading?'mixed':existsSync(marker('chapter-quiz'))?'work':audio?'audio':'pdf';
        const blocked=reading && existsSync(marker('turns')) && existsSync(marker('block-reopen-once'));
        if (blocked) unlinkSync(marker('block-reopen-once'));
        body = `<div class="chapter_item" id="cur101" ${blocked?'style="pointer-events:none"':''} onclick="location.href='/modules/${module}/index.html'"><span class="catalog_name">阅读</span><i class="catalog_state ${done?'icon_yiwanc':''}"></i></div>`;
      } else if (url.pathname.startsWith('/deep/')) {
        const slug=url.pathname.split('/').at(-1);
        appendFileSync(marker(`seen-${slug}`),'1');
        if (slug==='article' && existsSync(marker('broken-article'))) return route.abort('internetdisconnected');
        body={empty:'<div class="ans-cc"><dl class="nullpage"><dt><img width="240" height="200"></dt><dd>暂无内容</dd></dl></div>',article:'<article>本章仅供参考的自学材料，学习目标是认识数据结构。</article>',
          video:'<div class="ans-attach-ct"><iframe data-type="video" jobid="lesson" data-done="false" srcdoc="<video controls></video>"></iframe></div>',
          quiz:'<iframe width="800" height="480" src="https://mooc2.chaoxing.com/proof-quiz"></iframe>',
          discussion:'<div class="discussion"><h2>主题讨论</h2>实验结果会有哪些不同？</div>',exam:'限时考试'}[slug];
      } else if (url.pathname==='/proof') {
        if (existsSync(marker('challenge'))) body='<p>请拖动滑块</p>';
        else if (existsSync(marker('empty'))) body='<div>暂无内容</div>';
        else if (existsSync(marker('slow-evidence'))) body=`<main aria-busy="true">正在加载</main><script>
          setTimeout(()=>{document.querySelector('main').outerHTML='<section><div class="newTestTitle"><span class="testTit_status">已提交</span><span class="testTit_status">待完成</span></div></section>'},5400);
          </script>`;
        else body=`<nav>SECRET</nav><iframe width="800" height="480" src="https://mooc2.chaoxing.com/proof-quiz"></iframe>`;
      } else if (url.pathname==='/proof-quiz') {
        if (existsSync(marker('expired-evidence'))) body=`<form data-quiz-id="ended">
          <div class="newTestTitle"><div class="TestTitle_name">章节测验</div></div>
          <div class="ceyan_name">算法-章节测验 <span>截止时间：2025-12-31 22:00:00</span> <span>（已截止，不能作答）</span></div>
          <div class="TiMu">单选题 SECRET <input type=radio>A.甲<input type=radio>B.乙</div></form>`;
        else body=`<div class="newTestTitle" hidden>隐藏卷头</div>
          <form data-quiz-id="first"><div class="newTestTitle"><span class="testTit_status">待完成</span></div>
          <div class="TiMu"><h3>单选题 SECRET 已提交</h3><input type=radio>A.甲<input type=radio>B.乙</div>
          <button onclick="sendQuiz()">提交</button></form>
          <form data-quiz-id="second"><div class="newTestTitle"><span class="testTit_status">已完成</span></div>
          <div class="ceyan_name">第二卷 <span class="Finalresult">最终成绩 97.5 分</span></div>
          <div class="dividerCon"><div class="achievement">本次成绩 94 分</div></div>
          <div class="TiMu">单选题 SECRET <input type=radio>A.甲<input type=radio>B.乙</div></form>`;
      } else if (url.pathname==='/tabs') {
        body=`<ul class="prev_ul"><li class="active" data-cardid="1">讲义</li><li data-cardid="2">讲义</li><li data-cardid="3">限时考试</li></ul>
          <iframe id="iframe" src="/card/1"></iframe><script>
          for (const el of document.querySelectorAll('li')) el.onclick=()=>{
            document.querySelector('.active').className='';el.className='active';
            document.querySelector('#iframe').src='/card/'+el.dataset.cardid;
          };</script>`;
      } else if (url.pathname.startsWith('/card/')) {
        if (url.pathname==='/card/3') writeFileSync(marker('restricted-visited'),'');
        body=`<div class="ans-attach-ct"><iframe jobid="same" data-done="${url.pathname==='/card/1'}" title="讲义" src="/modules/ppt/index.html"></iframe></div>`;
      } else if (url.pathname==='/modules/mixed/index.html') {
        body=`<div class="ans-attach-ct ans-job-finished"><iframe jobid="a" title="已学音频" src="/modules/audio/index.html"></iframe></div>
          <div class="ans-attach-ct"><iframe jobid="b" data-done="${existsSync(marker('doc-done'))}" title="幻灯片" src="/modules/ppt/index.html"></iframe></div>
          <div class="ans-attach-ct"><iframe jobid="c" data-done="false" title="测验" src="/modules/work/index.html"></iframe></div>`;
      } else if (url.pathname==='/modules/ppt/index.html') {
        body=`<div class="ppt-reader"><span id="counter">1/2</span><button onclick="counter.innerText='2/2';pageTurn()">下一页</button></div>`;
      } else if (url.pathname==='/modules/work/index.html') {
        body=`<div class="TiMu"><div class="Zy_TItle">单选题 数字</div>
          <label><input type=radio name=n ${existsSync(marker('saved'))?'checked':''}>A. 一</label>
          ${existsSync(marker('partial-quiz'))?'':'<label><input type=radio name=n>B. 二</label>'}</div>
          <button onclick="sendQuiz().then(()=>document.querySelector('output').textContent='提交成功')">提交</button><output></output>`;
      } else if (verifyScan && url.pathname === '/antispiderShowVerify.ac') {
        writeFileSync(marker('slider-shown'),'');
        body='<p>请拖动滑块</p>';
        if (existsSync(marker('auto-return'))) body+=`<script>
          setTimeout(()=>location.replace('/mooc2/work/list?courseid=3&returned=1'),1500);
        </script>`;
      } else if (url.pathname === '/mooc2/work/list') {
        const second=verifyScan && url.searchParams.get('courseid')==='3';
        if (second && url.searchParams.has('returned')) writeFileSync(marker('verified'),'');
        const cid=second?'3':'1';
        const clz=second?'4':existsSync(marker('mismatch'))?'3':'2';
        const submitted=existsSync(join(process.env.XXT_HOME,'submitted'));
        const review=`<li data="/mooc-ans/mooc2/work/eval-list?courseId=${cid}&classId=${clz}&workId=1&enc=SECRET"><div class="right-content"><p class="overHidden2">实验报告0</p><p class="status">未交</p></div></li>`;
        body='<div>1/4</div>'+review+[submitted?'已提交':'未交','已完成','待重做'].map((status,i)=>`<li data="https://mooc1.chaoxing.com/mooc-ans/mooc2/work/${['dowork','view','preview'][i]}?courseId=${cid}&classId=${clz}&workId=${i+1}&enc=SECRET"><div class="right-content"><p class="overHidden2">实验报告${i}</p><p class="status">${status}</p></div></li>`).join('');
      } else if (existsSync(marker('notebook-work')) && url.pathname.endsWith('/work/dowork')) {
        body=`<div class="detailsHead"><h2 class="mark_title">实验报告0</h2>题量: 1</div>
          <div class="questionLi"><h3 class="mark_name">使用 AI 分析数据。运行 demo.py，读取 raw.txt、data.csv、scores.xlsx。生成 figure.png。<br>提交附件格式：.ipynb 和 .mp4</h3></div>`;
      } else if (existsSync(marker('answer-work')) && url.pathname.endsWith('/work/dowork')) {
        body=`<div class="detailsHead"><h2 class="mark_title">实验报告0</h2>题量: 1</div>
          <div class="questionLi"><h3 class="mark_name">填空题 ___ 和 ___</h3><input><textarea></textarea></div>
          <button type="button" onclick="localStorage.record=JSON.stringify(fields.map(f=>f.value));document.querySelector('output').innerText='暂存成功'">暂时保存</button>
          <button class="completeBtn" onclick="recordSubmission()">提交作业</button><output></output>
          <script>const fields=[...document.querySelectorAll('input,textarea')];
          if(localStorage.record)JSON.parse(localStorage.record).forEach((v,i)=>fields[i].value=v)</script>`;
      } else if (wordFill && url.pathname.endsWith('/work/dowork')) {
        const empty=existsSync(marker('empty-blank'));
        const bank=existsSync(marker('missing-bank'))?'':`<div class="blanksBox"><span data-choose-name="A">const</span><span data-choose-name="B">let</span></div>`;
        body=`<div class="detailsHead"><h2 class="mark_title">实验报告0</h2>题量: 5</div>
          <a class="completeBtn" onclick="send()">提交</a><div id="receipt"></div>
          <script>async function send(){if(confirm('确认提交？')){await recordSubmission();receipt.textContent='提交成功';}}</script>`+
          [8,9,8,9,8].map((count,i)=>`<div class="questionLi"><h3 class="mark_name">${i+1}.【选词填空】</h3>
            <div class="fillBlanksChoose"><div class="textContent"><pre>function test() {<br>${Array.from({length:count},(_,j)=>
              `  ${empty && i===4 && j===7 ? '<span class="textTarget">__</span>' : '<span class="textTarget hasFill" data-choose-name="A">const</span>'} x${j}=0;`).join('\n')}\n}</pre></div>
            <div style="opacity:0"><span class="textTarget">SECRET</span></div>${bank}</div></div>`).join('');
      } else if (url.pathname.includes('/mooc-ans/mooc2/work/')) {
        const id=Number(url.searchParams.get('workId'));
        body=`<div class="detailsHead"><h2 class="mark_title">实验报告${id-1}</h2>题量: 2<p>作答时间:周五</p></div>
        <a class="completeBtn">提交</a>`+'<div class="questionLi"><h3 class="mark_name">请上传1份PDF实验报告<img src="data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw=="></h3><div class="edui-for-attachment_new">附件</div><iframe id="ueditor_1" srcdoc="<iframe class=attach-iframe srcdoc=\'&lt;div class=attach&gt;报告.pdf&lt;br&gt;1.5 KB&lt;/div&gt;\'></iframe>"></iframe></div>'.repeat(2);
      } else if (url.pathname === '/modules/audio/index.html') {
        const length = 8000*30;
        const wav = Buffer.alloc(44+length,128);
        wav.write('RIFF');
        wav.write('WAVEfmt ',8);
        wav.write('data',36);
        for (const [i,n] of [[4,length+36],[16,16],[24,8000],[28,8000],[40,length]]) wav.writeUInt32LE(n,i);
        for (const [i,n] of [[20,1],[22,1],[32,1],[34,8]]) wav.writeUInt16LE(n,i);
        body = `<audio muted onseeked="recordSeek(this.currentTime)" src="data:audio/wav;base64,${wav.toString('base64')}"></audio>`;
      } else if (url.pathname === '/modules/pdf/index.html') body = '阅读文档';
      else return route.abort();
      return route.fulfill({contentType:'text/html; charset=utf-8',body});
    });
    return ctx;
  };
  return browser;
};
