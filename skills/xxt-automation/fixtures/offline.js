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
        if (verifyScan) body += '<a href="/course?courseid=3&clazzid=4">第二门课程</a>';
        if (existsSync(marker('false-landing'))) body='<p>请先登录</p>';
        else if (options?.storageState && fresh && existsSync(marker('fake-login'))) body='<input type="password">';
        else if (options?.storageState && fresh && existsSync(marker('transparent-space'))) {
          body=`<div style="opacity:0">${body}<p>我的课程</p><p>暂无课程</p></div>`;
        } else if (options?.storageState && fresh && existsSync(marker('switch-user'))) {
          await ctx.addCookies([{name:'_uid',value:'789',domain:'.chaoxing.com',path:'/'}]);
        } else if (!fresh && existsSync(marker('expired'))) body='<div id="captcha"></div><input type="password">';
        else if (!fresh && existsSync(marker('late-expiry'))) body+=`<script>
          setTimeout(()=>document.body.innerHTML='<input type="password">',800);
        </script>`;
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
        const offline = join(process.env.XXT_HOME,'disconnect-once');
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
        const module=existsSync(marker('chapter-quiz'))?'work':audio?'audio':'pdf';
        body = `<div class="chapter_item" id="cur101" onclick="location.href='/modules/${module}/index.html'"><span class="catalog_name">阅读</span><i class="catalog_state ${done?'icon_yiwanc':''}"></i></div>`;
      } else if (url.pathname==='/modules/work/index.html') {
        body=`<div class="TiMu"><div class="Zy_TItle">单选题 数字</div>
          <label><input type=radio name=n ${existsSync(marker('saved'))?'checked':''}>A. 一</label>
          <label><input type=radio name=n>B. 二</label></div>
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
