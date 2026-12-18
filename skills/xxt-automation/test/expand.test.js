import test from 'node:test';
import assert from 'node:assert/strict';
import { expandQueue } from '../src/jobs.js';

test('扩展全课程保留原顺序，更新链接，区分班级，不丢失原课程',()=>{
  const a={cid:'1',clz:'1'}, b={cid:'1',clz:'2'}, c={cid:'2',clz:'1'};
  const latest={...a,url:'fresh'};
  assert.deepEqual(expandQueue([a,c],[b,c,latest,b]),[latest,c,b]);
  assert.throws(()=>expandQueue([a,c],[b,c]),{code:'ARGS'});
});
