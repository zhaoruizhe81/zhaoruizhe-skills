const regions = {
  catalog: ['.chapter_item:not(:has(.chapter_item))', 120],
  header: ['.newTestTitle', 120],
  title: ['.ceyan_name', 180],
  score: ['.dividerCon .achievement', 80],
  empty: ['*', 100],
  status: ['*', 72],
};

// 在每层 frame 的本地视口中检查。父层只检查子图所在的区域，iframe 本身可能很长。
function inspectRegion(el, {kind, selector, maxHeight, child}) {
  const excluded = 'nav,aside,footer,dialog,[role=navigation],[role=menu],[role=dialog],[role=alertdialog],[aria-modal=true],' +
    '[hidden],[inert],[aria-hidden=true],[contenteditable],input,textarea,select,[role=textbox],.TiMu,.questionLi,' +
    '.Zy_ulTop,.mark_name,.option,[data-userid],[data-user-id],[data-studentid],[data-uid],[data-watermark]';
  const sensitive = /water[-_]?mark|qr[-_]?code|avatar|user|real[-_]?name|profile|account|student|identity|login|password|answer|question|popup|modal|overlay|dialog|breadcrumb|sidebar|\bnav|menu/i;
  const unsafe = node => node.matches(excluded) || sensitive.test(`${node.id} ${node.className}`);
  const box = el.getBoundingClientRect();
  if (!el.isConnected || el.getRootNode() !== document || !el.checkVisibility({opacityProperty:true, visibilityProperty:true}) ||
      el.getClientRects().length !== 1 || visualViewport?.scale !== 1) return null;
  let {x, y, width, height} = box;
  let text = child?.text;
  if (child) {
    if (!el.matches('iframe,frame')) return null;
    const style = getComputedStyle(el);
    x += el.clientLeft + parseFloat(style.paddingLeft) + child.x;
    y += el.clientTop + parseFloat(style.paddingTop) + child.y;
    ({width, height} = child);
    if (x + width > box.right || y + height > box.bottom) return null;
  } else {
    if (!el.matches(selector) || el.matches('html,body') || height > maxHeight || width > 1800) return null;
    const raw = el.innerText?.normalize('NFKC');
    text = raw?.replace(/[\s\p{Cf}]/gu, '');
    // 仅在检测长数字时豁免带明确标签的有效截止时间。前后快照仍比较原日期。
    const deadline = /截止时间\s*:?\s*(20\d\d-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01]))\s+(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?(?![\d:-])/;
    const numbers = kind === 'title' ? raw.replace(deadline, (match, date) =>
      new Date(date).toISOString().startsWith(date) ? '截止时间' : match).replace(/[\s\p{Cf}]/gu, '') : text;
    if (!text || text.length > 180 || /姓名|学号|工号|考号|身份证|账号|帐号|用户|登录|密码|手机|电话|邮箱|班级|水印|二维码|验证码|答案|选项|解析|个人中心|退出|上一章|下一章|返回首页/.test(text) ||
        /@|(?:https?|data|blob|file|javascript):|\/\/|www\.|[a-z0-9-]+\.[a-z]{2,}\b|[?&]\w+=|token|cookie|sessionid|user(?:id|name)|studentid|password|account|answer|[a-f\d]{20}/i.test(text) ||
        /(?:\d[-()]*){6}/.test(numbers)) return null;
    if (kind === 'empty' && text !== '暂无内容') return null;
    if (kind === 'status' && !/^(?:已完成|待完成|未完成|已截止|已过期|待批阅|已批阅|待批改|已批改|未提交|已提交|已交卷|提交成功|未开始|进行中)$/.test(text)) return null;
    if (kind === 'score' && !/^(?:(?:本次|最终)?(?:成绩|得分|分数):?)?\d{1,3}(?:\.\d+)?分?$/.test(text)) return null;
  }
  let bottom = y + height;
  if (x < 0 || y < 0 || width < 12 || height < 10 || x + width > innerWidth || bottom > innerHeight ||
      width * height > innerWidth * innerHeight * 0.6) return null;

  const intersects = rect => rect.width && rect.height && rect.right > x && rect.bottom > y && rect.left < x + width && rect.top < bottom;
  const safeStyle = (node, allowBackground = false) => {
    const style = getComputedStyle(node);
    if (+style.opacity < 0.95 || style.visibility !== 'visible' || style.filter !== 'none' || style.clipPath !== 'none' ||
        style.maskImage !== 'none' || (!allowBackground && style.backgroundImage !== 'none') || style.transform !== 'none' ||
        style.rotate !== 'none' || style.scale !== 'none' || style.zoom !== '1' || node.shadowRoot ||
        style.borderImageSource !== 'none' || style.listStyleImage !== 'none' || style.content.includes('url(')) return false;
    for (const pseudo of ['::before', '::after']) {
      const css = getComputedStyle(node, pseudo);
      if (css.content === 'none' || css.content === 'normal') continue;
      // 只接受空的装饰和图标字体，拒绝 attr() 注入的文字、图片及浮层。
      if (!/^"[\s\ue000-\uf8ff✓✔]*"$/.test(css.content) || css.backgroundImage !== 'none' || css.position === 'fixed' ||
          (css.position === 'absolute' && (parseFloat(css.height) > 24 || css.inset === '0px'))) return false;
    }
    return true;
  };
  for (let node = el; node; node = node.parentElement) {
    if (unsafe(node) || !safeStyle(node)) return null;
  }
  const statusIcon = status => {
    const icon = status?.querySelector(':scope > i');
    return icon && getComputedStyle(icon).backgroundImage !== 'none' ? icon : null;
  };
  // 卷名或状态带图标时，只在结构和边界明确的卷头中继续检查状态。
  if (!child && kind === 'header') {
    const name = el.querySelector(':scope > .TestTitle_name');
    const status = el.querySelector(':scope > .testTit_status');
    if ((name && getComputedStyle(name).backgroundImage !== 'none') || statusIcon(status)) {
      if (!status || el.childElementCount !== (name ? 2 : 1)) return null;
      const mark = status.getBoundingClientRect();
      if (mark.top < y || mark.bottom > bottom || mark.left < x || mark.right > box.right || mark.width > 280) return null;
      if (name && (name.childElementCount || name.innerText.trim() !== '章节测验' || name.getBoundingClientRect().right >= mark.left ||
          unsafe(name) || !safeStyle(name, true) || getComputedStyle(name).boxShadow !== 'none')) return null;
      for (const part of el.childNodes) {
        if (part.nodeType !== Node.TEXT_NODE || !part.data.trim()) continue;
        const range = document.createRange();
        range.selectNodeContents(part);
        if (name || part.data.trim() !== '章节测验' || range.getBoundingClientRect().right >= mark.left) return null;
      }
      return inspectRegion(status, {kind:'status', selector:'.testTit_status', maxHeight:72});
    }
  }
  let divider = null;
  if (!child) {
    const range = document.createRange();
    const lines = [];
    const chapterNumbers = new Set();
    const markerText = new Set();
    const icon = kind === 'status' && el.matches('.testTit_status') ? statusIcon(el) : null;
    let mark = null, checkmark = null, hiddenTip = null;
    if (kind === 'catalog') {
      const done = '.catalog_state.icon_yiwanc.catalog_tishi56';
      const pending = '.catalog_jindu.catalog_tishi120';
      const marks = el.querySelectorAll(`:scope > .catalog_title .catalog_task :is(${done},${pending})`);
      mark = marks[0];
      if (marks.length > 1) return null;
      if (mark?.matches(done)) {
        const rect = mark.getBoundingClientRect(), style = getComputedStyle(mark);
        if (style.backgroundImage !== 'url("https://mooc2-ans.chaoxing.com/mooc2-ans/images/courselist/icon_yiwanc.png")' ||
            mark.getClientRects().length !== 1 || rect.width !== 24 || rect.height !== 24 || mark.innerText.trim() ||
            rect.left < x || rect.top < y || rect.right > box.right || rect.bottom > bottom ||
            style.boxShadow !== 'none' || mark.querySelector(':scope > :not(span.bntHoverTips)')) return null;
        checkmark = mark;
      }
      // 只有这两种目录标记的隐藏悬浮提示可以跳过，子元素可单独覆盖继承的 visibility。
      const tips = el.querySelectorAll('.bntHoverTips');
      if (tips.length) {
        const tip = tips[0];
        if (tips.length !== 1 || !mark || tip.parentElement !== mark || !tip.matches('span') ||
            (!checkmark && (!mark.matches(pending) ||
              !/^\d+$/.test(mark.querySelector(':scope > span.catalog_points_yi')?.innerText.trim()))) ||
            getComputedStyle(tip).opacity !== '0' || tip.getAnimations({subtree:true}).length) return null;
        for (const part of [tip, ...tip.querySelectorAll('*')]) {
          if ((part !== tip && !part.matches('i')) || part.shadowRoot || getComputedStyle(part).visibility !== 'hidden' ||
              part.checkVisibility({opacityProperty:true, visibilityProperty:true})) return null;
        }
        hiddenTip = tip;
      }
    }
    for (const node of [el, ...el.querySelectorAll('*')]) {
      if (node === icon || hiddenTip?.contains(node)) continue;
      if (!node.getClientRects().length && getComputedStyle(node).display !== 'contents') continue;
      if (!node.matches('div,span,p,i,b,em,strong,small,h1,h2,h3,h4,h5,h6,section,li,dl,dt,dd,label,br,mark,time,font,sup,sub') &&
          !(kind === 'catalog' && node.matches('a,button'))) return null;
      if (node !== el && (unsafe(node) || !safeStyle(node, node === checkmark))) return null;
      const style = getComputedStyle(node);
      if (node !== el && (style.position === 'fixed' || (style.position === 'absolute' &&
          !node.innerText.trim() && node.getBoundingClientRect().width > 32))) return null;
      for (const part of node.childNodes) {
        if (part.nodeType !== Node.TEXT_NODE || !part.data.trim()) continue;
        range.selectNodeContents(part);
        if (icon) {
          range.setStart(part, part.data.length - part.data.trimStart().length);
          range.setEnd(part, part.data.trimEnd().length);
        }
        const ink = style.webkitTextFillColor;
        if (parseFloat(style.fontSize) < 9 || !ink.startsWith('rgb(')) return null;
        let background = node;
        while (background && getComputedStyle(background).backgroundColor === 'rgba(0, 0, 0, 0)') background = background.parentElement;
        if (ink === (background ? getComputedStyle(background).backgroundColor : 'rgb(255, 255, 255)')) return null;
        for (const line of range.getClientRects()) {
          if (!intersects(line) || line.left < x - 1 || line.right > box.right + 1 || line.top < y - 1 || line.bottom > bottom + 1) return null;
          lines.push(line);
          if (mark?.contains(node)) markerText.add(line);
          if (mark && /^\d+(?:\.\d+)*$/.test(part.data.trim())) chapterNumbers.add(line);
        }
      }
    }
    if (!lines.length) return null;
    if (mark) {
      // 目录装饰线通常贯穿整棵章节树。只在可保留全部文字和状态标记时裁掉左边距。
      for (const node of document.querySelectorAll('.chapter_verticalLine')) {
        const rect = node.getBoundingClientRect();
        if (!intersects(rect) || !node.checkVisibility({opacityProperty:true, visibilityProperty:true})) continue;
        const style = getComputedStyle(node);
        if (divider || el.contains(node) || !node.matches('div,span,i') || unsafe(node) || !safeStyle(node, true) ||
            node.childElementCount || node.textContent.trim() || node.getClientRects().length !== 1 ||
            style.position !== 'absolute' || rect.width > 2 || rect.top > y || rect.bottom < bottom ||
            rect.left < x || rect.right > x + Math.min(96, width / 4) || style.boxShadow !== 'none' ||
            style.outlineStyle !== 'none' || style.backdropFilter !== 'none' || node.getAnimations().length ||
            ['::before', '::after'].some(p => getComputedStyle(node, p).content !== 'none')) return null;
        const edge = Math.ceil(rect.right);
        const badge = mark.getBoundingClientRect();
        const crossesBadge = rect.left < badge.right && rect.right > badge.left;
        const markers = el.querySelectorAll('.catalog_state,.catalog_jindu,.catalog_points_yi');
        for (const marker of markers) {
          const r = marker.getBoundingClientRect();
          if (!r.width || !r.height || r.right > box.right || r.top < y || r.bottom > bottom) return null;
          if (r.left < edge && (!crossesBadge || !mark.contains(marker) || r.left < badge.left || r.right > badge.right)) return null;
        }
        const left = lines.filter(line => line.left < edge);
        if (crossesBadge) {
          // 目录虚线穿过状态标记的中心。逐像素核实它在整行背后，不能仅凭 z-index 推断。
          const taskStyle = getComputedStyle(mark.closest('.catalog_task'));
          const points = mark.querySelector(':scope > span.catalog_points_yi');
          if (rect.width !== 2 || rect.left !== badge.left + 12 || badge.left < x || badge.width !== 24 || badge.height !== 24 ||
              taskStyle.position !== 'absolute' || taskStyle.zIndex !== '2' || style.zIndex !== 'auto' || style.pointerEvents !== 'auto' ||
              style.backgroundImage !== 'none' || style.backgroundColor !== 'rgba(0, 0, 0, 0)' || style.opacity !== '1' ||
              style.borderWidth !== '0px 0px 0px 1px' || style.borderLeftStyle !== 'dashed' ||
              style.borderLeftColor !== 'rgb(218, 223, 230)' || style.mixBlendMode !== 'normal' ||
              (!checkmark && (!/^\d+$/.test(points?.innerText.trim()) || mark.innerText.trim() !== points.innerText.trim())) ||
              left.some(line => !markerText.has(line))) return null;
          for (let px = Math.ceil(rect.left); px < rect.right; px++) {
            for (let py = Math.ceil(y); py < Math.floor(bottom); py++) {
              const stack = document.elementsFromPoint(px, py);
              const row = stack.indexOf(el);
              if (row < 0 || stack.indexOf(node) <= row || !el.contains(stack[0])) return null;
              if (py < badge.top || py >= badge.bottom) continue;
              const iconIndex = stack.indexOf(mark);
              if (iconIndex < 0 || iconIndex >= row || (stack[0] !== mark && stack[0] !== points)) return null;
            }
          }
        } else if (!left.length) {
          x = edge;
          width = box.right - x;
        } else {
          // 编号在左侧时只能保留纯色实线，且线与编号之间不能共享像素。
          if (left.length !== 1 || !chapterNumbers.has(left[0]) || left[0].right > Math.floor(rect.left) ||
              style.backgroundImage !== 'none' || !style.backgroundColor.startsWith('rgb(') || style.opacity !== '1' ||
              style.borderWidth !== '0px' || style.mixBlendMode !== 'normal') return null;
        }
        divider = node;
      }
    }
    // 仅取单行文字的 Range。空图标必须完整位于文字之外，不能有外溢的装饰。
    if (icon) {
      const rect = icon.getBoundingClientRect(), style = getComputedStyle(icon);
      const line = lines[0];
      if (icon.className || icon.id || icon.childElementCount || icon.textContent.trim() || unsafe(icon) ||
          icon.getClientRects().length !== 1 || rect.width <= 0 || rect.width > 32 || rect.height <= 0 || rect.height > 32 ||
          rect.left < x || rect.top < y || rect.right > box.right || rect.bottom > bottom ||
          style.position === 'fixed' || style.boxShadow !== 'none' || style.outlineStyle !== 'none' ||
          ['::before', '::after'].some(pseudo => getComputedStyle(icon, pseudo).content !== 'none') ||
          lines.length !== 1 || line.left < x || line.top < y || line.right > box.right || line.bottom > bottom ||
          line.width < 12 || line.width > 280 || line.height < 10 || (rect.right > line.left && rect.left < line.right) ||
          !safeStyle(icon, true)) return null;
      ({x, y, width, height, bottom} = line);
    }
    // 空提示和短标记常独占一整行，收紧左右空白，绝不向元素外扩。
    if (['empty', 'score', 'status'].includes(kind) && width > 280) {
      x = Math.max(x, Math.min(...lines.map(r => r.left)) - 12);
      width = Math.min(box.right, Math.max(...lines.map(r => r.right)) + 12) - x;
      if (width > 280) return null;
    }
  }

  // elementFromPoint 会穿过 pointer-events:none 的水印，所以同时排除相交的外部元素。
  for (const other of document.querySelectorAll('*')) {
    if (other === divider || el.contains(other) || other.contains(el) || !intersects(other.getBoundingClientRect())) continue;
    if (other.checkVisibility({opacityProperty:true, visibilityProperty:true})) return null;
  }
  // Chromium 会把半像素坐标舍入下一行。只取裁剪框内的完整像素，避开圆角。
  const cx = Math.floor(x + width / 2), cy = Math.floor(y + height / 2);
  for (const [a, b] of [[cx, cy], [Math.ceil(x), cy], [Math.floor(x + width) - 1, cy],
    [cx, Math.ceil(y)], [cx, Math.floor(bottom) - 1]]) {
    if (!el.contains(document.elementFromPoint(a, b))) return null;
  }
  return {x, y, width, height, text};
}

async function capture(locator, kind, signal) {
  const [selector, maxHeight] = regions[kind];
  const handles = [];
  try {
    if (await locator.count() !== 1) return null;
    // 固定本次节点，避免滚动或截图期间同一选择器重新命中另一份卷。
    const target = await locator.elementHandle({timeout:800, signal});
    handles.push(target);
    if (!await target.isVisible()) return null;
    signal.throwIfAborted();
    // 屏外跨域 iframe 的动画帧可能被暂停，需先滚入视口再等待 Playwright 检查稳定性。
    await target.evaluate(el => el.scrollIntoView({behavior:'instant', block:'center', inline:'nearest'}));
    await target.scrollIntoViewIfNeeded({timeout:1200, signal});
    let frame = await target.ownerFrame();
    if (!frame) return null;
    while (frame.parentFrame()) {
      handles.push(await frame.frameElement());
      frame = frame.parentFrame();
    }
    async function snapshot() {
      let child = null;
      for (const handle of handles) {
        signal.throwIfAborted();
        child = await handle.evaluate(inspectRegion, {kind, selector, maxHeight, child});
        if (!child) return null;
      }
      return child;
    }
    const before = await snapshot();
    if (!before) return null;
    const x = Math.ceil(before.x), y = Math.ceil(before.y);
    const clip = {x, y, width:Math.floor(before.x + before.width) - x, height:Math.floor(before.y + before.height) - y};
    const png = await locator.page().screenshot({clip, type:'png', scale:'css', caret:'initial', timeout:1800, signal});
    if (png.readUInt32BE(16) !== clip.width || png.readUInt32BE(20) !== clip.height ||
        JSON.stringify(await snapshot()) !== JSON.stringify(before)) return null;
    return png;
  } finally {
    await Promise.allSettled(handles.map(handle => handle.dispose()));
  }
}

export async function captureRegion(locator, {kind} = {}) {
  if (!Object.hasOwn(regions, kind)) return null;
  const controller = new AbortController();
  let timer;
  try {
    const timeout = new Promise(resolve => {
      timer = setTimeout(() => { controller.abort(); resolve(null); }, 4000);
    });
    return await Promise.race([capture(locator, kind, controller.signal), timeout]);
  } catch {
    return null;
  } finally { clearTimeout(timer); }
}
