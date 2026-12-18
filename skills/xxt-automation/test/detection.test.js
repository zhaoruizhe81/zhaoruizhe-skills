import test from 'node:test';
import assert from 'node:assert/strict';
import { chromium } from 'playwright';
import { inspect } from '../src/catalog.js';
import { study } from '../src/lesson.js';
import { classify } from '../src/verification.js';
import { visibleQuestions } from '../src/detection.js';

async function fixture(t,html) {
  const browser=await chromium.launch();
  t.after(()=>browser.close());
  const page=await browser.newPage();
  await page.setContent(html);
  return page;
}

test('空容器、透明祖先、隐藏密码框和课程正文不触发验证或登录',async t=>{
  const page=await fixture(t,`<div id=captcha style="height:20px"></div>
    <div style="opacity:0"><div class=captcha-slider>请拖动滑块</div><p>请先登录</p></div>
    <input style="visibility:hidden" type=password><template>人脸验证</template>
    <p>验证码的设计原理</p><p>安全验证算法</p><div class=mark_name>请输入验证码</div>
    <div class=catalog_name>请完成人脸验证</div><p>章节测验</p>`);
  await inspect(page);
  assert.equal(await classify(page),'unknown');
  assert.match((await study(page)).manual,/测验/);
  await page.evaluate(()=>document.body.insertAdjacentHTML('beforeend','<input type=password>'));
  await assert.rejects(inspect(page),{code:'AUTH'});
  await assert.rejects(study(page),{code:'AUTH'});
});

test('隐藏外层 iframe 排除整个子树，显示后识别滑块并优先于登录',async t=>{
  const page=await fixture(t,`<p>章节测验</p><iframe style="opacity:0" srcdoc='<iframe srcdoc="请先登录"></iframe><div class=captcha-slider style="height:24px"></div>'></iframe>`);
  assert.equal((await inspect(page)).length,1);
  assert.equal(await classify(page),'unknown');
  assert.match((await study(page)).manual,/测验/);
  await page.locator('iframe').evaluate(el=>el.style.opacity='1');
  await assert.rejects(inspect(page),{code:'MANUAL'});
  assert.equal(await classify(page),'slider');
  assert.equal((await study(page)).verification,true);
  await page.frames()[1].locator('div').evaluate(el=>el.hidden=true);
  await assert.rejects(inspect(page),{code:'AUTH'});
});

test('隐藏题目不占题号，屏幕下方的题目仍保留',async t=>{
  const page=await fixture(t,`<div class=questionLi hidden>模板</div><div style="opacity:0"><div class=questionLi>透明</div></div>
    <div style="height:3000px"></div><div class=questionLi>第一题</div>`);
  const items=await visibleQuestions(page);
  assert.equal(items.length,1);
  assert.equal(await items[0].innerText(),'第一题');
});
