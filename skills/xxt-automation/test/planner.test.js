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
