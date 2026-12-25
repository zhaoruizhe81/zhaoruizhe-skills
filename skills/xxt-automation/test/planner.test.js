import test from 'node:test';
import assert from 'node:assert/strict';
import { plan, requirements } from '../src/planner.js';

const now = new Date('2026-12-31T23:00:00+08:00');
const course = {index:2,id:'9:8',name:'数字电路'};
const work = {id:'17',title:'实验一',status:'待重做',lab:true,pending:true};

test('跨课程按北京时间截止时间排序，保留过期、详情异常及未完成章节',()=>{
  const tasks = plan([
    {...course,works:[{...work,time:'剩余1天 2小时 3分钟 4秒',detailError:'读取失败'},
      {...work,id:'18',pending:false,status:'已交'},
      {...work,id:'19',time:'已结束'},
      {...work,id:'20',time:'剩余3分钟',period:'2026-12-30 12:00 至 01-01 00:30',
        mode:'preview',editable:false,questions:[{text:'提交一份PDF报告'}]}],labs:null},
    {index:3,id:'4:5',name:'编程',works:[{...work,id:'13',time:'截止时间：12月31日 22:00'}],
      labs:[{id:'c1',name:'上机',done:false,points:2},{id:'c2',done:true}]},
    {works:null,labs:null},
  ],now);
  assert.deepEqual(tasks.map(t=>t.id),['13','20','17','19','c1']);
  assert.deepEqual(tasks.map(t=>t.expired),[true,false,false,true,null]);
  assert.deepEqual(tasks.map(t=>t.deadlineSource),['time','period','remaining',null,null]);
  assert.deepEqual(tasks.map(t=>t.deadline),['2026-12-31T14:00:00.000Z','2026-12-31T16:30:00.000Z',
    '2027-01-01T17:03:04.000Z',null,null]);
  assert.deepEqual(tasks[1].course,course);
  assert.equal(tasks[1].type,'work');
  assert.equal(tasks[1].editable,false);
  assert.equal(tasks[1].requirements[0].count,1);
  assert.equal(tasks[2].detailError,'读取失败');
  assert.equal(tasks[2].editable,undefined);
  assert.equal(tasks[4].type,'chapter');
  assert.equal(tasks[4].points,2);
});

test('无年份取最近跨年日期，残缺时间与无效日期保持未知',()=>{
  const get = (time,period,at=now)=>plan([{works:[{...work,time,period}]}],at)[0];
  assert.equal(get('截止 1/2 10:00').deadline,'2027-01-02T02:00:00.000Z');
  assert.equal(get('截止 12-31 23:30',null,new Date('2027-01-01T00:30+08:00')).expired,true);
  assert.equal(get('剩余时间：01:20:30','周五').deadline,'2026-12-31T16:20:30.000Z');
  assert.equal(get('剩余0分钟').expired,true);
  const earlier = {...work,time:'剩余1分钟',observedAt:'2026-12-31T22:58:00+08:00'};
  assert.equal(plan([{works:[earlier]}],now)[0].expired,true);
  assert.equal(get('截止 2026年12月31日').deadline,'2026-12-31T15:59:59.000Z');
  for (const period of ['周五','2026-12-31 08:00 至 不限','2026-02-30 08:00','2026-12-31 25:00']) {
    assert.equal(get(null,period).deadline,null,period);
    assert.equal(get(null,period).expired,null,period);
  }
});

test('逐题保留命名和依据，参考附件、题号、文件夹不参与交件数量',()=>{
  const [first,second,third] = requirements([
    {number:5,text:'5. 下载参考素材 data.xlsx。请上传两个 PDF 文件，文件名为学号+姓名.pdf。',attachments:['样例.zip',null]},
    {text:'第3题（20分）创建3个文件夹，提交源文件（.psd）和预览图（JPG）。'},
    {text:'上传至少2张截图，格式 PNG。'},
  ]);
  assert.deepEqual(first,{number:5,formats:['pdf'],naming:['文件名为学号+姓名.pdf'],count:2,
    evidence:['请上传两个 PDF 文件','文件名为学号+姓名.pdf'],references:['样例.zip','5. 下载参考素材 data.xlsx']});
  assert.deepEqual(second.formats,['psd','jpg']);
  assert.equal(second.count,null);
  assert.equal(third.count,null);
  assert.deepEqual(third.formats,['png']);
});

test('只提取正式提交格式，保留输入文件、过程产物和提交原文',()=>{
  const [item]=requirements([{text:`AI 课程设计：用 Python 运行 demo.py，读取 data.txt、data.csv 和 data.xlsx。
    下载参考材料 guide.pdf。生成统计图 result.png。提交附件格式：.ipynb 和 .mp4。其他 .py 文件无需提交。`}]);
  assert.deepEqual(item.formats,['ipynb','mp4']);
  assert.deepEqual(item.evidence,['提交附件格式：.ipynb 和 .mp4']);
  assert.equal(item.otherFiles.length,3);
  assert.deepEqual(item.references,['下载参考材料 guide.pdf','其他 .py 文件无需提交']);
});

test('跨行提交清单止于过程说明，AI 仅以扩展名出现时识别',()=>{
  const [list,design,none]=requirements([
    {text:'提交内容：\n（1）Notebook（.ipynb）\n（2）演示视频 .MP4\n输入文件：\n数据.csv\n保存为 result.xlsx'},
    {text:'提交 AI 设计报告 PDF，上传 .ai 源文件，不要提交 .png'},
    {text:'读取 .csv，导出 .xlsx 和 .png。参考 AI 生成的说明书.pdf。'},
  ]);
  assert.deepEqual(list.formats,['ipynb','mp4']);
  assert.deepEqual(design.formats,['pdf','ai']);
  assert.deepEqual(none.formats,[]);
});

test('同一句的输入、生成、提交与排除项分开，提交清单不跨评分章节',()=>{
  for (const text of [
    '先读取 data.csv 生成图表.png 后提交 .ipynb 和 .mp4',
    '提交附件格式：\n1. 项目文件（.ipynb）\n2. 演示视频（.mp4）\n三、评分标准\n代码规范 .py',
    '下载 data.csv 并提交 .ipynb 和 .mp4（不要提交 .png）',
  ]) assert.deepEqual(requirements([{text}])[0].formats,['ipynb','mp4'],text);
});
