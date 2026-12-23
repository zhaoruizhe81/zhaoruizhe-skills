import { createHash } from 'node:crypto';
import { setTimeout as delay } from 'node:timers/promises';
import { readQuestion } from './work-questions.js';
import { saveDraft } from './work-files.js';
import { normalize, validatePicks } from './quiz-fields.js';

const choiceTypes=['single','multiple','judgment'];
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
function fail(message,code='MANUAL') { throw Object.assign(new Error(message),{code}); }

// 只绑定题目和控件结构。已选项、文本内容和临时页面地址不参与指纹。
export function workFingerprint(course,work,rows) {
  const questions=rows.map(({question:q,structure})=>[q.number,q.type,q.text,q.options,q.stem,q.wordBank,q.blanks?.length,structure]);
  return createHash('sha256').update(JSON.stringify([course.cid,course.clz,work.id,work.title,questions])).digest('hex');
}

export function validateWorkAnswers(work,body) {
  const questions=work?.questions;
  if (!Array.isArray(questions) || !questions.length || typeof work.fingerprint!=='string' || !work.fingerprint || work.fingerprint!==body?.fingerprint ||
      (body.workId!==undefined && body.workId!==work.id) || (body.courseId!==undefined && body.courseId!==work.courseId) ||
      !Array.isArray(body.answers) || body.answers.length!==questions.length || body.submit)
    fail('请核对课程、作业、题目指纹和答案数量，填答与提交须分开','ARGS');
  return Array.from(questions,(q,i)=>{
    const picks=body.answers[i];
    const options=q?.choices ?? q?.options;
    if (!validatePicks({...q,options},picks) || (choiceTypes.includes(q.type) &&
        (options.length<2 || options.some(c=>!c?.key) || (q.type==='judgment' && options.length!==2))))
      fail(`第 ${i+1} 题的题型、答案数量或内容不匹配`,'ARGS');
    if (choiceTypes.includes(q.type)) {
      return options.map(c=>c.key).filter(key=>picks.includes(key));
    }
    return picks.map(normalize);
  });
}

// 只读页面外围提示，题干中的“考试”或“倒计时”不参与判定。
export function workState() {
  const visible=globalThis.__xxtVisible;
  const all=selector=>[...document.querySelectorAll(selector)].filter(el=>visible(el) && !el.closest('.questionLi,.edui-dialog,[contenteditable]'));
  const restricted=/考试|(?<!不)限时|倒计时|剩余(?:答题|作答|时间)|(?:答题|作答)时长|已截止|已过期|已结束|监考|禁止切屏/;
  const walker=document.createTreeWalker(document.body ?? document,NodeFilter.SHOW_TEXT);
  let blocked=restricted.test(document.title) || all('.timer,#timer,.countdown,#countDown,[data-countdown],.exam,[data-task-type=exam]').length>0;
  for (let node; !blocked && (node=walker.nextNode());) {
    const el=node.parentElement;
    if (restricted.test(node.data) && el && !el.closest('.questionLi,[contenteditable],nav') && visible(el)) blocked=true;
  }
  const dialogs=all('dialog,[role=dialog],[role=alertdialog],.modal,.layui-layer,.dialog,.popDiv,.popWin,.popBox');
  if (dialogs.length || [...document.querySelectorAll('.edui-dialog')].some(visible)) blocked=true;
  const saves=all('a,button,[role=button],input[type=button],input[type=submit]').filter(el=>(el.innerText || el.value || '').trim()==='暂时保存');
  const save=saves[0];
  const canSave=saves.length===1 && !save.closest('.completeBtn,:disabled,[disabled],[aria-disabled=true],.disabled,[inert]') &&
    !(save.form && save.type==='submit') && !/submit|提交/i.test(save.getAttribute('onclick') || '') &&
    (!save.hasAttribute('href') || /^(?:#|javascript:;?|javascript:void\(0\);?)$/i.test(save.getAttribute('href')));
  return {blocked,canSave};
}

async function act(item,row,index,action,position,value) {
  const handle=await item.evaluateHandle(readQuestion,{index,action,position,expected:JSON.stringify(row)});
  try {
    const node=handle.asElement();
    if (!node) fail(`第 ${index+1} 题内容或控件发生变化，请重新核对`);
    if (action!=='fill') return await node.click({timeout:3000});
    const frame=await node.contentFrame();
    const field=frame ? await frame.locator('body').elementHandle({timeout:3000}) : node;
    try {
      if (!await field.evaluate(el=>!(el.value ?? el.innerText).trim())) fail(`第 ${index+1} 题已填内容发生变化`);
      await field.fill(value,{timeout:3000});
      await field.evaluate(el=>el.blur());
    } finally { if (frame) await field.dispose(); }
  } finally { await handle.dispose(); }
}

function matches(state,fingerprint,expected) {
  return state.detail.editable && state.detail.fingerprint===fingerprint && state.rows.length===expected.length &&
    state.rows.every(({question,values},i)=>question.writable && same(values,expected[i]));
}

// 每次操作固定已核对的实际节点。选词按题内顺序点空位、点标签，禁止直接改页面标记。
export async function fillWorkAnswers(page,initial,body,read,reopen,{transient=false}={}) {
  const {fingerprint,questions}=initial.detail;
  const wanted=validateWorkAnswers(initial.detail,body);
  const expected=initial.rows.map(row=>[...row.values]);
  const check=state=>{
    if (!matches(state,fingerprint,expected)) fail('题目、控件或已填答案发生变化，请人工核对');
    return state;
  };
  check(initial);
  for (const [i,q] of questions.entries()) {
    const conflict=choiceTypes.includes(q.type) ? expected[i].length && !same(expected[i],wanted[i]) :
      expected[i].some((value,j)=>value && value!==wanted[i][j]);
    if (conflict) fail(`第 ${i+1} 题已有不同答案，请人工核对`);
  }
  const changed=!same(wanted,expected);
  const stable=async()=>{
    await delay(150);
    return check(await read(true));
  };
  let state=await stable();
  if (changed && !transient && !state.canSave) fail('未找到唯一可核实的暂时保存入口');
  try {
    for (const [i,q] of questions.entries()) {
      if (same(expected[i],wanted[i])) continue;
      const use=(action,position,value)=>act(state.items[i],state.rows[i],i,action,position,value);
      for (const [j,value] of wanted[i].entries()) {
        if (choiceTypes.includes(q.type)) {
          await use('choice',q.choices.findIndex(c=>c.key===value));
          expected[i].push(value);
        } else {
          if (expected[i][j]===value) continue;
          if (q.type==='word-fill') {
            await use('blank',j);
            state=check(await read());
            await use('word',q.wordBank.findIndex(w=>w.label===value));
          } else await use('fill',j,value);
          expected[i][j]=value;
        }
        state=check(await read());
      }
    }
    state=await stable();
    if (!same(wanted,expected) || !state.detail.questions.every(q=>q.answered)) fail('作业逐题回读不一致，请人工核对');
    if (transient) return {...state.detail,transient:true,verified:true,saved:null,submitted:false};
    if (changed) {
      if (!state.canSave) fail('暂存入口已变化，请人工核对');
      await saveDraft(page);
    }
    const saved=await reopen(fresh=>matches(fresh,fingerprint,wanted) && fresh.detail.questions.every(q=>q.answered));
    return {...state.detail,verified:true,saved,submitted:false};
  } catch (error) {
    if (['AUTH','MANUAL'].includes(error.code)) throw error;
    fail('作业填答或暂存结果未确认，请人工核对，勿重复操作');
  }
}
