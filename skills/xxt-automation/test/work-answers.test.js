import {before,after,test} from 'node:test';
import assert from 'node:assert/strict';
import {chromium} from 'playwright';
import {identity} from '../src/browser.js';
import {workDetail} from '../src/works.js';
import {validateWorkAnswers} from '../src/work-answers.js';

let browser;
before(async()=>{ browser=await chromium.launch({channel:'chromium'}); });
after(()=>browser?.close());

const course={url:'https://mooc1.chaoxing.com/course',cid:'1',clz:'2'};
const question=(title,controls)=>`<div class="questionLi"><h3 class="mark_name">${title}</h3>${controls}</div>`;
const fill=question('填空题 ___ 和 ___','<input><textarea></textarea>');
const toolbar='<div class="edui-toolbar"><div class="edui-for-attachment_new"><button type="button" class="edui-button-body">附件</button></div></div>';
const caseQuestion=(id,content='<br>',extra='')=>`<div class="questionLi" typename="案例分析">
  <h3 class="mark_name">${id}. 【案例分析】请说明理由</h3>
  <input type="hidden" name="answertype${id}" value="26">
  <div class="stem_answer"><div class="eidtDiv">
    <iframe id="ueditor_${id}" srcdoc="<body contenteditable=true>${content}</body>"></iframe>
    <textarea id="answer${id}" style="display:none"></textarea>${extra}
  </div></div></div>`;
const word=count=>question('选词填空',`<div class="fillBlanksChoose"><div class="textContent"><pre>function run() {<br>${
  Array.from({length:count},(_,j)=>`  <span class="textTarget">__</span> x${j}=0;`).join('\n')}\n}</pre></div>
  <div style="opacity:0"><span class="textTarget">忽略</span></div>
  <div class="blanksBox"><span data-choose-name="A">const</span><span data-choose-name="B">let</span></div></div>`);

// 拦截上下文的所有请求。只有暂存按钮能把页面答案带到同一上下文的新标签页。
async function fixture(t,html) {
  const context=await browser.newContext({offline:true});
  t.after(()=>context.close());
  const page=await context.newPage();
  await context.addCookies([{name:'_uid',value:'123',url:course.url}]);
  const account=identity(await context.storageState());
  const state={html,header:'',badge:'',save:'<button type="button" onclick="persist()">暂时保存</button>',persist:true,loads:0};
  await context.route('**/*',route=>{
    const path=new URL(route.request().url()).pathname;
    let body;
    if (path==='/course') body='<a class="nav_content" href="/mooc2/work/list">作业</a>';
    else if (path==='/mooc2/work/list') body=`<li data="/mooc-ans/mooc2/work/dowork?courseId=1&classId=2&workId=7">
      <div class="right-content"><p class="overHidden2">练习一</p><p class="status">未交</p>${state.badge}</div></li>`;
    else if (path.endsWith('/work/dowork')) {
      state.loads++;
      body=`<div class="detailsHead"><h2 class="mark_title">练习一</h2>题量: ${state.html.match(/class="questionLi"/g).length}${state.header}</div>
        <button class="completeBtn" onclick="count('submit')">提交作业</button>${state.save}<output></output>${state.html}
        <script>
        const count=key=>localStorage[key]=Number(localStorage[key]||0)+1;
        const fields=[...document.querySelectorAll('input,textarea,[contenteditable],iframe[id^=ueditor_]:not(.eidtDiv iframe),.answerBg,.textTarget:not([style])')];
        const editors=[...document.querySelectorAll('.eidtDiv iframe[id^=ueditor_]')];
        const value=node=>node.matches('input[type=checkbox],input[type=radio]') ? node.checked :
          node.matches('.answerBg') ? node.classList.contains('selected') : node.matches('.textTarget') ? node.dataset.chooseName :
          node.tagName==='IFRAME' ? node.contentDocument.body.innerText : node.value ?? node.innerText;
        function select(node,key) {
          node.dataset.chooseName=key;
          node.innerText=key==='A' ? 'const' : 'let';
          node.classList.add('hasFill');
        }
        let target;
        document.addEventListener('click',event=>{
          const el=event.target;
          if (el.matches('.textTarget')) target=el;
          if (el.matches('.blanksBox span') && target?.closest('.questionLi')===el.closest('.questionLi')) select(target,el.dataset.chooseName);
          if (el.closest('.answerBg')) el.closest('.answerBg').classList.add('selected');
          if (el.closest('.questionLi')) count('clicks');
        });
        document.addEventListener('input',()=>count('edits'));
        function persist(){
          count('saves');
          // 案例分析只保存隐藏表单值，新页必须从该值重新构建编辑器正文。
          for (const frame of editors) frame.parentElement.querySelector('textarea').value=frame.contentDocument.body.innerHTML;
          if (${state.persist}) localStorage.answers=JSON.stringify(fields.map(value));
          document.querySelector('output').innerText='暂存成功';
        }
        window.onload=()=>{
          if (!localStorage.answers) return;
          const saved=JSON.parse(localStorage.answers);
          fields.forEach((node,i)=>{
            if (node.matches('input[type=checkbox],input[type=radio]')) node.checked=saved[i];
            else if (node.matches('.answerBg')) node.classList.toggle('selected',saved[i]);
            else if (node.matches('.textTarget')) {if(saved[i]) select(node,saved[i]);}
            else if (node.tagName==='IFRAME') node.contentDocument.body.innerText=saved[i];
            else if ('value' in node) node.value=saved[i];
            else node.innerText=saved[i];
          });
          for (const frame of editors) frame.contentDocument.body.innerHTML=frame.parentElement.querySelector('textarea').value;
        };
        </script>`;
    } else return route.abort();
    return route.fulfill({body,contentType:'text/html; charset=utf-8'});
  });
  const read=()=>workDetail(page,course,'7');
  const work=await read();
  const write=(answers,options={},owner=account)=>workDetail(page,course,'7',{answers:{fingerprint:work.fingerprint,answers},...options},owner);
  const counts=()=>page.evaluate(()=>['saves','submit','clicks','edits'].map(k=>Number(localStorage[k]||0)));
  return {work,state,read,write,counts,page};
}

test('案例分析三题各填一段正文，暂存一次后从隐藏表单重建并核对，附件入口独立判断',async t=>{
  const html=caseQuestion(1,'<p><br></p>',toolbar)+caseQuestion(2,'<br>',toolbar.replace('<button','<button disabled')).replace('name="answertype','id="answertype')+
    caseQuestion(3).replace('请说明理由','请说明理由<iframe class="attach-iframe" srcdoc="<div class=attach>参考.pdf</div>"></iframe>');
  const {work,write,counts,read}=await fixture(t,html);
  assert.deepEqual(work.questions.map(q=>[q.type,q.writable,q.answered]),Array(3).fill(['short-answer',true,false]));
  assert.deepEqual(work.questions.map(q=>q.canAttach),[true,false,false]);
  assert.deepEqual(work.questions.map(q=>q.attachments),[[],[],['参考.pdf']]);
  const answers=[['分析甲\n第二行\n\n第四行'],['分析乙'],['分析丙']];
  await assert.rejects(write(answers.with(1,['甲','乙'])),{code:'ARGS'});
  const result=await write(answers);
  assert.deepEqual([result.verified,result.saved,result.submitted],[true,true,false]);
  const fresh=await read();
  assert.equal(fresh.fingerprint,work.fingerprint);
  assert.ok(fresh.questions.every(q=>q.writable && q.answered));
  assert.doesNotMatch(JSON.stringify([result,fresh]),/分析甲|分析乙|分析丙/);
  await assert.rejects(write(answers.with(2,['替换已有内容'])),{code:'MANUAL'});
  assert.deepEqual((await counts()).slice(0,2),[1,0]);
});

test('案例分析排除只读、隐藏、嵌套控件、附件正文、多控件和题型冲突',async t=>{
  const cases=[caseQuestion(1,'<br>',toolbar).replace('contenteditable=true','contenteditable=false'),
    caseQuestion(2,'<br>',toolbar).replace('contenteditable=true','contenteditable=true aria-readonly=true'),
    caseQuestion(3).replace('<iframe','<iframe hidden'),caseQuestion(4,'<input>'),
    caseQuestion(5,'<iframe class=attach-iframe></iframe>'),caseQuestion(6,'<br>','<textarea></textarea>'),
    caseQuestion(7,'<br>','<input type=radio>'),caseQuestion(8).replace('value="26"','value="4"'),
    caseQuestion(9,'<br>','<div class=subQuestion>子题</div>'),caseQuestion(10).replace('style="display:none"',''),
    caseQuestion(11,'<br>',toolbar+'<iframe id="ueditor_12" srcdoc="<body contenteditable=true><br></body>"></iframe>')];
  const {work,counts,write}=await fixture(t,cases.join(''));
  assert.deepEqual(work.questions.map(q=>q.writable),cases.map(()=>false));
  assert.deepEqual(work.questions.map(q=>q.canAttach),cases.map(()=>false));
  await assert.rejects(write(cases.map(()=>['测试'])),{code:'MANUAL'});
  assert.deepEqual(await counts(),[0,0,0,0]);
});

test('案例分析受限页面即使保留可编辑正文和附件工具栏也不标为可写',async t=>{
  const {state,read}=await fixture(t,caseQuestion(1,'已有答案',toolbar));
  state.header='<span>剩余时间 1:00</span>';
  const work=await read();
  assert.equal(work.restricted,true);
  assert.equal(work.fingerprint,undefined);
  const [q]=work.questions;
  assert.deepEqual([q.answered,q.writable,q.canAttach],[true,false,false]);
});

test('选择、判断、填空和三种简答编辑器逐题暂存，新页回读且重复填答零写入',async t=>{
  const html=question('单选题 方向','<label><input type=radio name=d>A. 东</label><label><input type=radio name=d>B. 西</label>')+
    question('多选题 数字','<label><input type=checkbox>一</label><label><input type=checkbox>二</label><label><input type=checkbox>三</label>')+
    question('判断题 真或假','<div class="stem_answer"><div class="answerBg">正确</div><div class="answerBg">错误</div></div>')+
    fill+question('简答题 说明','<textarea></textarea>')+question('简答题 措施','<div contenteditable=true><br></div>')+
    question('简答题 理由','<iframe id="ueditor_1" srcdoc="<body contenteditable=true><br></body>"></iframe>');
  const {work,write,counts,read}=await fixture(t,html);
  assert.deepEqual(work.questions.map(q=>q.type),['single','multiple','judgment','fill','short-answer','short-answer','short-answer']);
  assert.deepEqual(work.questions[0].choices,[{key:'A',text:'东'},{key:'B',text:'西'}]);
  assert.equal(work.blankCount,2);
  const answers=[['B'],['C','A'],['A'],['第一空','第二空'],['多行\n简答'],['可编辑区文本'],['编辑器正文']];
  const result=await write(answers);
  assert.deepEqual([result.verified,result.saved,result.submitted,result.filledCount],[true,true,false,2]);
  assert.deepEqual(result.questions[1].selected,['A','C']);
  assert.equal((await read()).fingerprint,work.fingerprint);
  assert.doesNotMatch(JSON.stringify(result),/第一空|编辑器正文|可编辑区文本/);
  const original=await counts();
  assert.deepEqual(original.slice(0,2),[1,0]);
  assert.equal((await write(answers)).saved,true);
  assert.deepEqual(await counts(),original);
});

test('五题 42 空按题内次序点选，同标签可复用，保留原有一致值',async t=>{
  const sizes=[8,9,8,9,8];
  const html=sizes.map(word).join('').replace('class="textTarget">__','class="textTarget hasFill" data-choose-name="A">const');
  const {work,write,counts}=await fixture(t,html);
  const answers=sizes.map((size,i)=>Array.from({length:size},(_,j)=>(i+j)%2?'B':'A'));
  assert.equal(work.filledCount,1);
  const saved=await write(answers);
  assert.deepEqual([saved.saved,saved.filledCount,saved.fingerprint],[true,42,work.fingerprint]);
  assert.deepEqual(saved.questions.map(q=>q.blanks.map(b=>b.selected)),answers);
  assert.deepEqual(await counts(),[1,0,82,0]);
});

test('离线校验逐题检查数量、标签、选项、文本及作业身份',()=>{
  const work={id:'7',courseId:'1:2',fingerprint:'fp',questions:[{type:'multiple',choices:[{key:'A'},{key:'B'}]},
    {type:'fill',blanks:[{},{}]},{type:'word-fill',blanks:[{}],wordBank:[{label:'D'}]},{type:'short-answer'}]};
  const answers=[['A'],['甲','乙'],['D'],['简答']];
  const check=options=>validateWorkAnswers(work,{fingerprint:'fp',answers,...options});
  assert.deepEqual(check({}),answers);
  for (const options of [{fingerprint:'替换'},{answers:[]},{courseId:'1:3'},{workId:'8'},{submit:true}])
    assert.throws(()=>check(options),{code:'ARGS'});
  for (const [i,picks] of [[0,['A','A']],[0,['C']],[1,['甲']],[1,['','乙']],[2,['X']],[3,['a','b']],[3,[null]]])
    assert.throws(()=>check({answers:answers.with(i,picks)}),{code:'ARGS'});
});

test('回执成功但新页面没有答案时只确认当页，不重试暂存',async t=>{
  const {write,state,counts}=await fixture(t,fill);
  state.persist=false;
  const result=await write([['甲','乙']]);
  assert.deepEqual([result.verified,result.saved,result.submitted],[true,false,false]);
  assert.deepEqual((await counts()).slice(0,2),[1,0]);
});

test('题目、账号、受限标志或保存入口异常时零写入，禁止夹带提交',async t=>{
  const {write,state,counts}=await fixture(t,fill);
  const send=()=>write([['甲','乙']]);
  await assert.rejects(write([['甲','乙']],{submit:true}),{code:'ARGS'});
  await assert.rejects(write([['甲','乙']],{},'其他身份'),{code:'AUTH'});
  state.badge='限时作答';
  await assert.rejects(send(),{code:'MANUAL'});
  assert.equal(state.loads,1);
  state.badge='';
  state.header='<span>剩余时间 2:00</span>';
  await assert.rejects(send(),{code:'MANUAL'});
  state.header='';
  state.html=fill.replace('和','或');
  await assert.rejects(send(),{code:'ARGS'});
  state.html=fill;
  state.save='<form><button>暂时保存</button></form>';
  await assert.rejects(send(),{code:'MANUAL'});
  assert.deepEqual(await counts(),[0,0,0,0]);
});

test('整卷预检阻止覆盖后题已有文字，未知题型也不会动前题',async t=>{
  const {write,counts,state,read,page}=await fixture(t,fill+question('简答题','<textarea>已有文字</textarea>'));
  await assert.rejects(write([['甲','乙'],['新内容']]),{code:'MANUAL'});
  state.html=fill+question('排序题','<input>');
  const {fingerprint}=await read();
  await assert.rejects(write([],{answers:{fingerprint,answers:[['甲','乙'],['a']]}}),{code:'ARGS'});
  assert.equal(await page.locator('input').first().inputValue(),'');
  assert.deepEqual(await counts(),[0,0,0,0]);
});

test('填写途中题干或另一空被脚本替换时立即停止，不碰后项或暂存按钮',async t=>{
  const {state,write,page,counts}=await fixture(t,fill);
  for (const action of ["this.closest('.questionLi').querySelector('h3').innerText='填空题 已换题'",
    "this.nextElementSibling.value='其他答案'"]) {
    state.html=fill.replace('<input>',`<input oninput="${action}">`);
    await assert.rejects(write([['甲','乙']]),{code:'MANUAL'});
    assert.notEqual(await page.locator('textarea').inputValue(),'乙');
  }
  assert.deepEqual(await counts(),[0,0,0,2]);
});

test('已有选项、选词冲突或词库与选中值矛盾均不点击',async t=>{
  const html=question('单选题 方向','<label><input type=radio name=d checked>A. 东</label><label><input type=radio name=d>B. 西</label>')+
    word(1).replace('class="textTarget">__','class="textTarget hasFill" data-choose-name="A">const');
  const {state,write,counts}=await fixture(t,html);
  await assert.rejects(write([['B'],['A']]),{code:'MANUAL'});
  await assert.rejects(write([['A'],['B']]),{code:'MANUAL'});
  state.html=html.replace('hasFill" data-choose-name="A"','hasFill" data-choose-name="B"');
  await assert.rejects(write([['A'],['A']]),{code:'MANUAL'});
  assert.deepEqual(await counts(),[0,0,0,0]);
});
