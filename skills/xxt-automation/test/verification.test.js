import test from 'node:test';
import assert from 'node:assert/strict';
import { chromium } from 'playwright';
import { inspect } from '../src/catalog.js';
import { readWithVerification } from '../src/verification.js';

test('只根据可见验证提示分类，未知类型不猜测，不输出页面内容',async t=>{
  const browser=await chromium.launch();
  t.after(()=>browser.close());
  const page=await browser.newPage();
  for (const [type,html] of [
    ['unknown','访问异常，请完成验证'],['click','安全验证，请依次点击文字'],
    ['sms','请输入验证码，短信验证码'],['face','请完成人脸识别'],
    ['image','请输入验证码<input placeholder="验证码"><canvas></canvas>'],
  ]) {
    await page.setContent(`<div>SECRET ${html}</div>`);
    await assert.rejects(readWithVerification(page,()=>inspect(page),false),e=>{
      assert.equal(e.code,'MANUAL');
      assert.deepEqual(e.verification,{type,waiting:false});
      assert.doesNotMatch(JSON.stringify(e),/SECRET/);
      return true;
    });
  }
});
