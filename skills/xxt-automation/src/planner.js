const day = 86400000;
const china = 8 * 3600000;

// Platform dates are Beijing wall time, independent of the CLI host timezone.
function absolute(value, now) {
  const text = (value || '').normalize('NFKC');
  const dates = [...text.matchAll(/(?<!\d)(?:(\d{4})[-年/.])?(\d{1,2})[-月/.](\d{1,2})日?(?!\d)(?:[ T]*(\d{1,2}):(\d{2})(?::(\d{2}))?)?/g)];
  if (!dates.length) return null;
  const last = dates.at(-1);
  const tail = text.slice(last.index + last[0].length);
  if (/^\s*(?:至|到|[-~—]|:|\d+:)/.test(tail)) return null;
  if (dates.length===1 && /开始|起始|长期|不限/.test(text) && !/截止|结束/.test(text)) return null;
  const [,year,m,d,h='23',min='59',sec=last[4]?'0':'59'] = last;
  if (+h>23 || +min>59 || +sec>59) return null;
  const start = dates.at(-2);
  const current = new Date(now + china).getUTCFullYear();
  let years = [current-1,current,current+1];
  if (year) years = [+year];
  else if (start?.[1]) years = [+start[1] + Number(+m*100 + +d < +start[2]*100 + +start[3])];
  const candidates = years.map(y=>Date.UTC(y,+m-1,+d,+h,+min,+sec))
    .filter(t=>new Date(t).getUTCMonth()===+m-1).map(t=>t-china);
  return candidates.sort((a,b)=>Math.abs(a-now)-Math.abs(b-now))[0] ?? null;
}

function remaining(value) {
  const text = value?.normalize('NFKC').split(/剩余(?:时间)?\s*:?\s*/)[1];
  if (!text) return null;
  const match = text.match(/^(?:(\d+)\s*天\s*)?(?:(\d+)\s*(?:小时|时)\s*)?(?:(\d+)\s*分(?:钟)?\s*)?(?:(\d+)\s*秒)?/);
  const clock = text.slice(match[0].length).match(/^(\d+):([0-5]\d):([0-5]\d)/);
  if (!match[0] && !clock) return null;
  const [,days=0,h=0,m=0,s=0] = match;
  return days*day + (clock ? clock[1]*3600 + clock[2]*60 + +clock[3] : h*3600 + m*60 + +s)*1000;
}

function timing(work, now) {
  const ended = /已结束|已截止|已过期/.test(work.time || '');
  const duration = remaining(work.time);
  const period = absolute(work.period,now);
  const time = absolute(work.time,now);
  const observed = Date.parse(work.observedAt);
  const base = Number.isFinite(observed) ? observed : now;
  const end = period ?? time ?? (duration===null || ended ? null : base+duration);
  return {
    deadline:end===null ? null : new Date(end).toISOString(),
    deadlineSource:period!==null ? 'period' : time!==null ? 'time' : end!==null ? 'remaining' : null,
    expired:ended || (end===null ? null : end<=now),
  };
}

export function plan(courses, now=new Date()) {
  const tasks = [];
  for (const {index,name,id,works,labs} of courses) {
    const course = {index,name,id};
    for (const work of works ?? []) {
      if (!(work.pending ?? /^(未交|未提交|待重做|待完成|未完成|待提交)$/.test(work.status))) continue;
      tasks.push({...work,type:'work',course,...timing(work,+now),
        ...(work.questions && {requirements:requirements(work.questions)})});
    }
    for (const chapter of labs ?? []) {
      if (!chapter.done) tasks.push({...chapter,type:'chapter',course,title:chapter.name,
        status:chapter.done===false?'未完成':null,time:null,deadline:null,deadlineSource:null,expired:null});
    }
  }
  return tasks.sort((a,b)=>Number(!a.deadline)-Number(!b.deadline) ||
    (a.deadline || '').localeCompare(b.deadline || ''));
}

const formats = /(?<![a-z])(?:docx?|xlsx?|pptx?|pdf|zip|rar|7z|jpe?g|png|gif|bmp|svg|psd|ai|mp[34]|mov|avi|wmv|wav|html?|css|js|py|cpp|java|sql|ipynb|dwg|rp|pkt|circ|txt|csv|wps)(?![a-z\d])/gi;
const naming = /命名|文件名|以.+为名|重命名/;
const submit = /提交|上传|上交|交付|交作业|交件/;
const reference = /参考|素材|模板|示例|样例|下载|原始数据/;
const excluded = /(?:无需|无须|不必|不需(?:要)?|不用|不要|不得|禁止|请勿|不可|不允许|免|不)(?:单独|再|另行)?(?:提交|上传|上交)|(?:不接受|不支持|不包含|不要附带|不包括)/;
const processFile = /输入(?:文件|数据)?|读取|导入|生成|保存为|导出|中间(?:文件|产物)|输出(?:文件|结果)?|过程文件|数据集|运行|处理步骤|实验步骤|源数据/;
const formatLabel = /(?:附件|文件|报告|视频|作业)?格式(?:要求|为|需|仅|限|[：:\s])|附件类型/;
const submissionHeading=/^[一二三四五六七八九十\d.、（()）\s【]*(?:最终|正式|作业)?(?:提交|上交|交付|上传)(?:的)?(?:附件|内容|文件|材料|要求|说明|清单|格式|物|方式|成果|如下|项)*(?:[：:】]|$)/;
const sectionEnd=/评分(?:标准|细则|要求)|注意事项|实验(?:目标|目的|环境|内容|步骤)|任务描述|操作说明|参考资料/;

function fileClauses(text) {
  // 拆开同一句中的操作步骤、交件要求与括号里的排除项，保留各段原文。
  return text.split(/[。；;\n，,]|(?=(?:[请并再后]|最终|仅需|只需|仅|只)(?:提交|上传|上交))|(?=[（(](?:无需|不要|不必|不需|不接受|不包括|请勿))/)
    .map(part=>part.trim()).filter(Boolean);
}
const quantity = /([0-9]+|[一二两三四五六七八九十]+)\s*(?:个|份|张|段|件)\s*(?!文件夹)(?:[a-z0-9.]+\s*)?(?:文件(?!夹)|附件|压缩包|(?:实验)?报告|图片|截图|照片|视频|文档|作品|表格|源代码|作业|音频|论文|演示文稿|(?=[、）)]|$))/gi;

function number(value) {
  if (/^\d+$/.test(value)) return +value;
  const digit = s=>'零一二三四五六七八九'.indexOf(s.replace('两','二'));
  if (value.length===1 && value!=='十') return digit(value);
  const parts = value.split('十');
  if (parts.length===2) return (parts[0]?digit(parts[0]):1)*10 + (parts[1]?digit(parts[1]):0);
  return null;
}

export function requirements(questions=[]) {
  return questions.map((q,i)=>{
    const result = {number:q.number ?? i+1,formats:[],naming:[],count:null,evidence:[],
      references:(q.attachments ?? []).filter(Boolean)};
    const counts = [];
    let section=false,continued=false;
    for (const line of fileClauses(q.text || '')) {
      const found = [...line.matchAll(formats)].filter(m=>m[0].toLowerCase()!=='ai' || line[m.index-1]==='.').map(m=>m[0]);
      const negative=excluded.test(line);
      const direct=!negative && submit.test(line);
      const process=!direct && (processFile.test(line) || reference.test(line) || sectionEnd.test(line));
      if (negative || process || !direct && /[：:]$/.test(line) && !formatLabel.test(line)) section=false;
      if (submissionHeading.test(line)) section=true;
      const delivery=!negative && !process && (direct || section || formatLabel.test(line) || naming.test(line) ||
        continued && found.length && /^(?:[（(\d.)）、\s]+|和|及|或|以及|\.|[a-z])/i.test(line));
      continued=!!delivery;
      if (!delivery) {
        if (negative || reference.test(line)) result.references.push(line);
        else if (found.length) (result.otherFiles??=[]).push(line);
        continue;
      }
      result.formats.push(...found.map(f=>f.toLowerCase()));
      if (naming.test(line)) result.naming.push(line);
      const amounts = [...line.matchAll(quantity)];
      if (submit.test(line) || /共计?|数量|文件(?!夹)|附件/.test(line) || found.length) {
        for (const match of amounts) counts.push(/至少|最多|不超过|不少于|\d\s*[-~至到]\s*\d/.test(line)?null:number(match[1]));
      }
      if (found.length || naming.test(line) || submit.test(line) || amounts.length) result.evidence.push(line);
    }
    result.formats = [...new Set(result.formats)];
    if (counts.length===1) result.count = counts[0];
    return result;
  });
}
