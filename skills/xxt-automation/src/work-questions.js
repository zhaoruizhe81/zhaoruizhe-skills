// 在题目所在页面执行。按 DOM 顺序标注空位，不修改正在作答的页面。
export function readQuestion(el, index) {
  const visible=globalThis.__xxtVisible;
  const all=(root,selector)=>[...root.querySelectorAll(selector)].filter(visible);
  const title=el.querySelector('.mark_name');
  const question={number:index+1,text:title?.innerText.trim() || '',
    options:all(el,'.answerBg .answer_p,.mark_letter li,.stem_answer .answer_p').map(e=>e.innerText.trim()),
    images:el.querySelectorAll('.mark_name img,.fillBlanksChoose img').length,attachments:[]};
  const choose=all(el,'.fillBlanksChoose')[0];
  if (!choose && !/^(?:[\d.、．\s]+)?[【[(（]?\s*选词填空/.test(question.text)) {
    // 只读是否已填写，不将自由文本答案复制到清单或日志。
    const controls=selector=>all(el,selector).filter(node=>!node.closest('.mark_name,.edui-toolbar,.edui-dialog'));
    const fields=controls('input:not([type]),input[type=text],input[type=number],textarea,select,[contenteditable=true]');
    const choices=controls('input[type=radio],input[type=checkbox],[role=radio],[role=checkbox]');
    const editors=controls('iframe[id^="ueditor_"]');
    const states=fields.map(node=>!!(node.value ?? node.innerText).trim());
    for (const editor of editors) {
      const body=editor.contentDocument?.body;
      states.push(!!body?.innerText.trim() && !body.querySelector('iframe.attach-iframe'));
    }
    if (choices.length) {
      const groups=Map.groupBy(choices,node=>node.name || node.closest('[role=radiogroup],[role=group]'));
      for (const group of groups.values()) states.push(group.some(node=>node.checked || node.getAttribute('aria-checked')==='true'));
    } else if (all(el,'.answerBg,.stem_answer .hoverDiv').length) {
      const groups=all(el,'.stem_answer').filter(group=>all(group,'.answerBg,.hoverDiv').length);
      for (const group of groups.length ? groups : [el]) {
        states.push(!!all(group,'.check_answer,.check_answer_dx,.answerBg.selected').length);
      }
    }
    question.answered=states.length ? states.every(Boolean) : null;
    return question;
  }

  const passage=all(el,'.textContent').find(node=>node.querySelector('.textTarget')) ?? choose;
  const bank=all(el,'.blanksBox [data-choose-name]').map(node=>({
    label:node.dataset.chooseName.trim(),text:node.innerText.trim(),
  }));
  const blanks=[];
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
  return {...question,type:'word-fill',stem,wordBank:bank,blanks,missing,
    options:bank.map(w=>`${w.label}. ${w.text}`),answered:!missing && blanks.every(b=>b.selected!==null)};
}
