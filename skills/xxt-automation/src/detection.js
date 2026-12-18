// 在页面内执行。滚动区域外仍算可见，零尺寸、透明祖先与隐藏模板不算。
function visible(el) {
  if (!el) {
    globalThis.__xxtVisible = visible;
    return false;
  }
  if (el.closest('template,[hidden],script,style,noscript') ||
      !el.checkVisibility({opacityProperty:true,visibilityProperty:true})) return false;
  const {width,height} = el.getBoundingClientRect();
  return width > 0 && height > 0;
}

export async function install(frame) {
  await frame.evaluate(visible);
}

export async function visibleQuestions(page) {
  const questions=page.locator('.questionLi');
  await install(page);
  const indices=await questions.evaluateAll(nodes=>nodes.flatMap((el,i)=>{
    // 纯图片题的懒加载图片没有固有尺寸，仍需保留题号。
    const lazy=el.querySelector('.mark_name img[data-src],.mark_name img[data-original]');
    const pending=lazy && !lazy.closest('[hidden],template') && lazy.checkVisibility({opacityProperty:true,visibilityProperty:true});
    return globalThis.__xxtVisible(el) || pending ? [i] : [];
  }));
  return indices.map(i=>questions.nth(i));
}

export async function visibleFrame(frame) {
  for (let f=frame; f.parentFrame(); f=f.parentFrame()) {
    const element=await f.frameElement();
    try { if (!await element.evaluate(visible)) return false; }
    finally { await element.dispose(); }
  }
  return !frame.isDetached();
}

export async function detect(frame) {
  if (!await visibleFrame(frame)) return null;
  await install(frame);
  return frame.evaluate(()=>{
    const visible = globalThis.__xxtVisible;
    if (!visible) return null;
    const any = selector => [...document.querySelectorAll(selector)].some(visible);
    const error = [...document.querySelectorAll('#phoneMsg,#pwdMsg,#err-txt,#show_error')]
      .filter(visible).map(el=>el.innerText.trim()).join('');
    // 只检查提示语，排除课程标题、题干、编辑器和正文中的知识点。
    const walker = document.createTreeWalker(document.body ?? document,NodeFilter.SHOW_TEXT);
    const messages=[];
    for (let node; (node=walker.nextNode());) {
      const el=node.parentElement;
      if (!el || !/验证|滑块|登录|识别|点击|点选|拼图/.test(node.data) ||
          el.closest('.catalog_name,.course-name,.courseName,.mark_name,.mark_title,.overHidden2,[contenteditable=true],pre,code') || !visible(el)) continue;
      messages.push(...node.data.split('\n').map(s=>s.trim()));
    }
    const request=/(?:^|[\s，。！：:])请(?:先)?(?:完成|进行|通过|输入|填写)(?:下方|以下)?(?:安全|人工|人机|身份|人脸|短信|图片|图形|滑块|滑动)?(?:验证|人脸识别)/;
    const notice=/(?:^|[\s，。！：:])(?:安全验证|人工验证|手动验证|人机验证|人脸验证|滑动验证|短信验证码|滑块验证)(?:$|[，。！：:])/;
    const action=/(?:^|[\s，。！：:])(?:访问异常.*验证|(?:请)?拖动(?:滑块|.*拼图)|(?:请)?依次点击|请点选|按顺序点击)/;
    const text=messages.filter(s=>request.test(s)||notice.test(s)||action.test(s)).join('\n');
    const slider=any('.geetest_slider_button,.captcha-slider');
    const field=any('input[placeholder*="验证码"],input[name*=captcha i]');
    const challenge=/\/(?:antispiderShowVerify\.ac|captcha)(?:[./]|$)/i.test(location.pathname) ||
      slider || field || any('.geetest_panel') || [...document.querySelectorAll('#captcha,.captcha')].some(el=>
        visible(el) && (el.matches('img,canvas,input,iframe') || [...el.querySelectorAll('img,canvas,input,iframe,button')].some(visible))) || /验证码|验证失败/.test(error) || !!text;
    let type='unknown';
    if (challenge) {
      if (/人脸验证|请完成人脸识别/.test(text)) type='face';
      else if (/短信验证码|短信验证/.test(text)) type='sms';
      else if (slider || /拖动滑块|滑动验证|拖动.*拼图/.test(text)) type='slider';
      else if (/依次点击|请点选|按顺序点击/.test(text)) type='click';
      else if (field && any('img[src*=captcha i],img[id*=code i],canvas')) type='image';
    }
    const auth=/^passport\d*\.chaoxing\.com$/.test(location.hostname) || /\/login(?:[./]|$)/i.test(location.pathname) ||
      messages.some(s=>/(?:^|[\s，。！：:])(?:请(?:先)?(?:重新)?登录|重新登录|扫码登录|登录(?:已)?(?:失效|过期|超时)|未登录)(?:$|[\s，。！：:]|后继续|学习通)/.test(s)) || any('input[type=password]');
    return {code:challenge?'MANUAL':auth?'AUTH':null,type,error:!!error,locked:/锁定|频繁|稍后再试|冻结/.test(error)};
  });
}

export async function signals(page) {
  const results=await Promise.all(page.frames().map(async frame=>{
    try { return await detect(frame); }
    catch(e) {
      if (!frame.isDetached() && !/Execution context was destroyed|Frame has been detached/.test(e.message)) throw e;
    }
  }));
  return results.filter(Boolean);
}
