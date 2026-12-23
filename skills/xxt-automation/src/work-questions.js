// 在题目所在页面执行。普通读取只返回公开信息，在线核对用的原值不进入清单。
export function readQuestion(el, request) {
  const index=typeof request==='number' ? request : request.index;
  const visible=globalThis.__xxtVisible;
  const all=(root,selector)=>[...root.querySelectorAll(selector)].filter(visible);
  const title=all(el,'.mark_name')[0];
  const question={number:index+1,text:title?.innerText.trim() || '',
    options:all(el,'.answerBg .answer_p,.mark_letter li,.stem_answer .answer_p').map(e=>e.innerText.trim()),
    images:el.querySelectorAll('.mark_name img,.fillBlanksChoose img').length,attachments:[]};
  const unsafe=node=>!node || !visible(node) || !!node.closest('a[href]:not([href="#"]),button:not([type=button]),[type=submit],.completeBtn,:disabled,[disabled],[readonly],[aria-readonly=true],[aria-disabled=true],[aria-hidden=true],.disabled,[inert],.edui-dialog') ||
    !!node.querySelector('.completeBtn,button:not([type=button]),[type=submit],a[href]:not([href="#"])') || /submit|提交/i.test(node.closest('[onclick]')?.getAttribute('onclick') || '');
  const controls=selector=>all(el,selector).filter(node=>!node.closest('.mark_name,.edui-toolbar,.edui-dialog'));
  const fields=controls('input:not([type]),input[type=text],input[type=number],textarea,select,[contenteditable=true],[contenteditable=""],[contenteditable=plaintext-only],iframe[id^="ueditor_"]');
  const native=controls('input[type=radio],input[type=checkbox],[role=radio],[role=checkbox]');
  let supported=!!question.text && all(el,'.mark_name').length===1 && !el.querySelector('.questionLi,.subQuestion,.sub-question,[data-sub-question]');
  function result(q,values,targets=[],words=[]) {
    q.writable=supported && targets.length>0 && !targets.some(unsafe) && !words.some(unsafe);
    if (typeof request==='number') return q;
    const graphics=all(el,'img,svg,math,iframe.attach-iframe').filter(node=>!node.closest('.edui-toolbar,.edui-dialog,[contenteditable]'))
      .map(node=>node.dataset.src || node.dataset.original || node.src || node.outerHTML);
    const structure=[el.dataset.questionId || el.getAttribute('questionid') || el.id,graphics,
      targets.map(node=>[node.tagName,node.type,node.name,node.dataset.key,node.maxLength])];
    const row={question:q,structure,values};
    if (!request.action) return row;
    if (!q.writable || JSON.stringify(row)!==request.expected) return null;
    return (request.action==='word' ? words : targets)[request.position];
  }
  const choose=all(el,'.fillBlanksChoose')[0];
  if (!choose && !/^(?:[\d.、．\s]+)?[【[(（]?\s*选词填空/.test(question.text)) {
    const hint=question.text.replace(/^[\d.、．\s【[()（）]+/,'');
    const caseStudy=/^案例分析/.test(hint) || /^案例分析题?$/.test(el.getAttribute('typename')?.trim());
    const type=/^多(?:项选择|选)/.test(hint) ? 'multiple' : /^单(?:项选择|选)/.test(hint) ? 'single' :
      /^判断/.test(hint) ? 'judgment' : /^填空/.test(hint) ? 'fill' : caseStudy || /^(简答|问答|论述)/.test(hint) ? 'short-answer' : 'unsupported';
    if (caseStudy) {
      // 案例分析也可能包含子题。只认题内唯一的正文编辑器，隐藏的 answer 表单不是填写目标。
      const codes=el.querySelectorAll('input[type=hidden][name^=answertype],input[type=hidden][id^=answertype]');
      const editor=fields[0];
      if (type!=='short-answer' || codes.length!==1 || codes[0].value!=='26' || !editor?.matches('.stem_answer .eidtDiv iframe') ||
          !/^ueditor_\d+$/.test(editor.id) || controls('.stem_answer iframe').length!==1) supported=false;
    }
    const custom=controls('.answerBg,.stem_answer .hoverDiv,.mark_letter li').filter(node=>!node.querySelector('.answerBg,.hoverDiv,.mark_letter li'));
    const choices=native.length ? native : custom;
    // 有的页面将题型和题干分开渲染，文本框及编辑器中的内容始终排除。
    const extra=controls('.questionContent,.question-content,.textContent,.stem_text,.stem_title,.stem_name,.questionStem')
      .filter(node=>!node.querySelector('input,textarea,iframe,select,[contenteditable],.answerBg,.mark_name') &&
        !node.closest('[contenteditable],.answerBg,.hoverDiv,label,textarea,select'))
      .map(node=>node.innerText.trim()).filter(Boolean);
    question.text=[...new Set([question.text,...extra])].join('\n');
    const fieldValues=fields.map(node=>{
      const target=node.tagName==='IFRAME' ? node.contentDocument?.body : node;
      if (!target || target.querySelector('iframe,img,video,audio,object,embed,canvas,math,svg,input,textarea,select,[contenteditable]')) {
        supported=false;
        return '';
      }
      if (!target.matches('textarea,input') && (!target.isContentEditable || unsafe(target))) supported=false;
      let value=target.value ?? target.innerText;
      // UEditor 每次回车新增一段。整块读 innerText 会在相邻段落间额外插入一个换行。
      if (node.tagName==='IFRAME' && target.children.length &&
          [...target.childNodes].every(n=>n.nodeName==='P' || (n.nodeType===Node.TEXT_NODE && !n.data.trim()))) {
        value=[...target.children].map(p=>p.innerText==='\n' && !p.textContent ? '' : p.innerText).join('\n');
      }
      value=value.replace(/\r\n?/g,'\n');
      // 空白富文本编辑器常保留一个占位 <br>，innerText 会读到换行。
      return target.isContentEditable && !value.trim() ? '' : value;
    });
    const states=fieldValues.map(value=>!!value.trim());
    const active='.check_answer,.check_answer_dx,.selected,.checked';
    const checked=node=>node.matches('input') ? node.checked : node.hasAttribute('aria-checked') ? node.getAttribute('aria-checked')==='true' :
      node.matches(active) || !!node.querySelector(active) || !!node.closest('.answerBg.selected,.hoverDiv.selected');
    const groups=Map.groupBy(choices,node=>node.matches('input[type=radio]') && node.name || node.closest('[role=radiogroup],[role=group],.stem_answer'));
    for (const group of groups.values()) states.push(group.some(checked));
    question.answered=states.length ? states.every(Boolean) : null;
    question.type=type;
    if (type==='fill' || type==='short-answer') {
      const slots=question.text.match(/_{2,}|【空\d+】|[（(]\s*[）)]/g)?.length;
      if (type==='fill') question.blanks=fieldValues.map((value,i)=>({number:i+1,filled:!!value.trim()}));
      if (choices.length || !fields.length || (type==='fill' ? slots && slots!==fields.length : fields.length!==1)) supported=false;
      return result(question,fieldValues,fields);
    }
    if (type==='unsupported') return result(question,fieldValues);
    const multiple=type==='multiple';
    if (fields.length || groups.size!==1 || choices.length<2 || choices.length>26 || (type==='judgment' && choices.length!==2)) supported=false;
    const selected=[];
    question.choices=choices.map((node,i)=>{
      const row=node.closest('.answerBg,.hoverDiv,label,li');
      const label=[...(node.labels??[])].find(visible);
      const container=row && row!==el && el.contains(row) ? row : label ?? node;
      const raw=(container.innerText || node.getAttribute('aria-label') || node.nextSibling?.textContent || node.value || '').trim();
      const prefix=raw.match(/^([A-Z])(?:[.．、:：)）]\s*|\s+|$)/);
      const marker=container.querySelector('.num_option')?.innerText.trim().replace(/[.．、:：)）]$/,'');
      const keys=[node.dataset.key,container.dataset.key,marker,prefix?.[1],/^[A-Z]$/.test(node.value) ? node.value : null].filter(Boolean);
      const key=keys[0] || String.fromCharCode(65+i);
      const role=node.getAttribute('role');
      if (!raw || !/^[A-Z]$/.test(key) || keys.some(k=>k!==key) ||
          (native.length && (role || node.type)!==(multiple?'checkbox':'radio')) ||
          (role && !['true','false'].includes(node.getAttribute('aria-checked')))) supported=false;
      if (checked(node)) selected.push(key);
      return {key,text:raw.slice(prefix?.[0].length || 0).trim() || raw};
    });
    if (new Set(question.choices.map(c=>c.key)).size!==choices.length || (!multiple && selected.length>1)) supported=false;
    question.options=question.choices.map(c=>`${c.key}. ${c.text}`);
    question.selected=selected;
    return result(question,selected,choices);
  }

  const passage=all(el,'.textContent').find(node=>node.querySelector('.textTarget')) ?? choose;
  const words=all(el,'.blanksBox [data-choose-name]');
  const bank=words.map(node=>({
    label:node.dataset.chooseName.trim(),text:node.innerText.trim(),
  }));
  const blanks=[],targets=[];
  function read(node) {
    if (node.nodeType===Node.TEXT_NODE) return node.data;
    if (!(node instanceof HTMLElement) || node.matches('script,style,template,.blanksBox,.mark_name') ||
        node.closest('[hidden]') || !node.checkVisibility({opacityProperty:true,visibilityProperty:true})) return '';
    if (node.matches('.textTarget')) {
      const number=blanks.length+1;
      const value=node.innerText.trim();
      const label=node.dataset.chooseName?.trim();
      const matches=bank.filter(entry=>label ? entry.label===label : node.classList.contains('hasFill') && value===entry.text);
      const selected=matches.length===1 && (value===matches[0].text || value===matches[0].label) ? matches[0].label : null;
      if (!selected && (label || node.classList.contains('hasFill') || !/^(?:[_＿\s]*|\d+|【空\d+】)$/.test(value))) supported=false;
      targets.push(node);
      blanks.push({number,selected});
      return `【空${number}】`;
    }
    if (node.tagName==='BR') return '\n';
    const text=[...node.childNodes].map(read).join('');
    return /^(block|list-item|table-row)$/.test(getComputedStyle(node).display) && text && !text.endsWith('\n') ? text+'\n' : text;
  }
  const stem=passage ? read(passage).trim() : '';
  const missing=!stem.replace(/【空\d+】/g,'').trim() || !blanks.length || !bank.length ||
    bank.some(w=>!w.label || /[\s:/]/.test(w.label) || !w.text) || new Set(bank.map(w=>w.label)).size!==bank.length ||
    all(el,'.textTarget').length>blanks.length;
  if (missing || fields.length || native.length) supported=false;
  return result({...question,type:'word-fill',stem,wordBank:bank,blanks,missing,
    options:bank.map(w=>`${w.label}. ${w.text}`),answered:!missing && blanks.every(b=>b.selected!==null)},
    blanks.map(b=>b.selected),targets,words);
}
