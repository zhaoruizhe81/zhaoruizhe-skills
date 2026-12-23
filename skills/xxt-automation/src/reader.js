import { setTimeout as delay } from 'node:timers/promises';
import { identity } from './browser.js';
import { detect, frameChanged, readFrames, visibleFrame, install } from './detection.js';

const excluded = 'aside,nav,[role=navigation],.sidebar,.catalog,.catalog_list,.chapter_item,.quiz,.exam,.homework,.questionLi,.TiMu,[aria-hidden=true],[inert],[contenteditable=true]';

async function readerHost(frame) {
  if (!await visibleFrame(frame)) return null;
  let panView = false;
  for (let f = frame; f.parentFrame(); f = f.parentFrame()) {
    const host = await f.frameElement();
    try {
      const preview = await host.evaluate((el, selector) => el.closest(selector) ? null : el.matches('iframe#panView'), excluded);
      if (preview === null) return null;
      if (f === frame) panView = preview;
    }
    finally { await host.dispose(); }
  }
  return {panView};
}

// 在阅读器内取样。执行动作前重读同一组证据，翻页只返回当前按钮的句柄。
function reader({ type, excluded, expected, panView }) {
  const visible = globalThis.__xxtVisible;
  if (!visible || !document.body) return null;
  const find = (root, selector) => [...root.querySelectorAll(selector)].filter(el => visible(el) && !el.closest(excluded));
  const article = type === 'article';
  const module = location.pathname.match(/\/modules\/(\w+)/i)?.[1].toLowerCase();
  if (['work','quiz','exam','homework','insertlink','discussion','insertbbs'].includes(module)) return null;
  const pdf = '.pdf-reader,.pdf-viewer,.pdfViewer,#pdfViewer,[data-type=pdf],[data-task-type=pdf],[data-reader=pdf]';
  const ppt = '.ppt-reader,.ppt-viewer,.pptViewer,#pptViewer,[data-type=ppt],[data-task-type=ppt],[data-reader=ppt]';
  const shared = '.reader,#reader,.doc-reader,.doc-viewer,#viewerContainer,#viewer,.viewer,[data-reader],body > .fileBox';
  const prose = 'article,.article,.richText,.rich-text,.article-content,.articleContent,[data-type=article],[data-task-type=article]';
  const selector = article ? prose : `${pdf},${ppt},${shared}`;
  const roots = find(document, selector).filter(el => !el.parentElement?.closest(selector));
  if (roots.length > 1) return null;
  let root = roots[0];
  if (article) {
    if (!root) {
      const blocks = find(document, '.ans-cc,main:has(p),section:has(p)');
      if (blocks.length === 1) root = blocks[0];
      else if (['article','read','text'].includes(module) || find(document, 'body > p').length) root = document.body;
    }
    if (!root || (!root.innerText.trim() && !find(root, 'img').length) || /^(?:正在)?加载中[.。…]*$/.test(root.innerText.trim())) return null;
  } else {
    // panView 自己承载文档，外层模块的滚动条只属于预览宿主。
    if (find(document, 'iframe#panView').length) return null;
    const opposite = type === 'pdf' ? ppt : pdf;
    if (module === (type === 'pdf' ? 'ppt' : 'pdf') || root?.matches(opposite) || (root && find(root, opposite).length)) return null;
    if (!root && ['doc',type].includes(module)) root = document.body;
    if (!root) return null;
  }

  let page = null, total = null, next = [], images, lastImage;
  if (!article && root.matches('body > .fileBox')) {
    const lists = find(root, ':scope > ul');
    if (lists.length !== 1) return null;
    images = find(lists[0], ':scope > li');
    // 每个图片容器都有自己的页码标签，不能将它们当作工具栏的当前页。
    if (!images.length || images.some(li => !li.querySelector(':scope > img + span.pageNum'))) return null;
    const img = images.at(-1).querySelector(':scope > img:has(+ span.pageNum)');
    if (img.currentSrc || img.getAttribute('src')?.trim() || img.getAttribute('srcset')?.trim()) {
      lastImage = !img.complete ? 'loading' : img.naturalWidth > 0 && img.naturalHeight > 0 ? 'loaded' : 'failed';
    }
    if (!images.some(li => visible(li.querySelector(':scope > img'))) &&
        (!lastImage || !img.checkVisibility({opacityProperty:true,visibilityProperty:true}))) return null;
    total = images.length;
  } else if (!article) {
    // PDF.js 的工具栏和滚动区是兄弟节点，不把整个宿主页面当作工具栏。
    let controls = root;
    if (root.matches('#viewerContainer,#viewer,.pdfViewer')) {
      const toolbar = find(root.closest('#outerContainer') || document, '#toolbarViewer,#toolbarContainer,.toolbar')
        .find(el => find(el, '#pageNumber').length && find(el, '#numPages').length);
      if (toolbar) controls = toolbar;
    }
    const ignored = '.textLayer,.annotationLayer,.page[data-page-number],.comments,.discussion';
    const fields = (selector, pattern) => find(controls, selector)
      .filter(el => !el.closest(ignored))
      .map(el => (el.value ?? el.innerText).trim().match(pattern)).filter(Boolean);
    const current = fields('#pageNumber,#pageNum,#currentPage,#curPage,.page-number,.pageNumber,.pageNum,.current-page,.currentPage,.curPage,.page-num',
      /^(?:第\s*)?(\d+)\s*页?$/);
    const count = fields('#numPages,#pageCount,#totalPage,#totalPages,.numPages,.pageCount,.page-count,.total-page,.total-pages,.totalPage,.totalPages',
      /^(?:共|of|[/／])?\s*(\d+)\s*页?$/i);
    const pairs = fields('.page-info,.pageInfo,.page-count,.page-number,.pageNum,.pager,.pagination,span,output,label,div:not(:has(*))',
      /^(?:第\s*)?(\d+)\s*页?\s*(?:[/／]|of|[，,]?\s*共)\s*共?\s*(\d+)\s*页?$/i);
    const pages = new Set([...current,...pairs].map(m => Number(m[1])));
    const totals = new Set([...count.map(m => Number(m[1])),...pairs.map(m => Number(m[2]))]);
    if (pages.size > 1 || totals.size > 1) return null;
    page = [...pages][0] ?? null;
    total = [...totals][0] ?? null;
    if ([page,total].some(n => n !== null && (!Number.isSafeInteger(n) || n < 1)) || (total && page > total)) return null;

    next = find(controls, 'button,a,[role=button],input[type=button],#nextPage,.nextPage,.next-page,[title="下一页"]').filter(el => {
      if (el.closest(`${ignored},form,[download],[target],[form],.catalog_name`) || el.parentElement?.closest('a,button,[role=button]') ||
          el.matches('[type=submit],[type=reset]') || !/^(?:#|javascript:void\(0\);?)?$/i.test(el.getAttribute('href') || '')) return false;
      if (controls === document.body && !el.closest('.toolbar,.pager,.pagination,#toolbarViewer,#nextPage,.nextPage,.next-page')) return false;
      const labels = [el.getAttribute('aria-label'),el.title,el.value,el.innerText].map(s => s?.trim()).filter(Boolean);
      const name = /^(?:下一页|下一张|下一张幻灯片|next (?:page|slide))$/i;
      return (labels.some(s => name.test(s)) || el.matches('#nextPage,.nextPage,.next-page,#next.toolbarButton')) &&
        labels.every(s => name.test(s) || /^(?:next|[>›»→❯])$/i.test(s));
    });
  }

  const doc = document.scrollingElement;
  const scrollable = el => el.clientHeight && el.scrollHeight > el.clientHeight + 1 && /^(auto|scroll)$/.test(getComputedStyle(el).overflowY);
  const inner = find(root, '#viewerContainer,#viewer,.pdfViewer,.reader-content,.doc-content,.article-content,.articleContent,.pages,[data-reader-scroll]').filter(scrollable);
  if (inner.length > 1) return null;
  let scroller = inner[0] || root;
  while (scroller && scroller !== doc && !scrollable(scroller)) {
    if (scroller.scrollHeight > scroller.clientHeight + 1 && /^(hidden|clip)$/.test(getComputedStyle(scroller).overflowY)) return null;
    scroller = scroller.parentElement;
  }
  scroller ||= doc;
  if (!scroller) return null;
  // 只有独立 panView 图片预览包含正文以外的文档页尾，普通任务共用的滚动条仍以正文为界。
  const preview = !!(panView && images && scroller === doc);
  const height = scroller === doc && !preview ? innerHeight : scroller.clientHeight;
  const top = scroller === doc ? 0 : scroller.getBoundingClientRect().top + scroller.clientTop;
  const scrollTop = Math.max(0, scroller.scrollTop);
  const bottom = preview || root.contains(scroller) ? scroller.scrollHeight : scrollTop + root.getBoundingClientRect().bottom - top;
  const scrollMax = Math.max(0, Math.ceil(Math.min(scroller.scrollHeight,bottom) - height));
  if (scrollMax > 1 && /^(hidden|clip)$/.test(getComputedStyle(scroller).overflowY)) return null;
  const atBottom = scrollTop >= scrollMax - (preview ? 0 : 1);
  const sheets = images ?? (article ? [] : find(root, '.page[data-page-number],.pdfViewer > .page,.pages > .page'));
  if (images || (sheets.length > 1 && !page)) {
    const active = atBottom ? sheets.at(-1) : sheets.find(el => el.getBoundingClientRect().bottom > top + 1) ?? images?.at(-1);
    if (active) page = images ? sheets.indexOf(active) + 1 : Number(active.dataset.pageNumber) || sheets.indexOf(active) + 1;
    if (!total && sheets.every((el,i) => !el.dataset.pageNumber || Number(el.dataset.pageNumber) === i+1)) total = sheets.length;
  }
  const paged = !!(!images && page && total && sheets.length < 2 && (next.length || scrollMax <= 1));
  if (!article && !paged && scrollMax <= 1 && !sheets.length) return null;
  const loading = preview && document.readyState !== 'complete';
  const atEnd = atBottom && !loading && (!lastImage || lastImage === 'loaded') &&
    (article || (page && total ? page === total : !page && !total && !next.length));
  const progress = paged ? (page - 1 + (atBottom ? 1 : scrollTop / scrollMax)) / total :
    scrollMax > 1 ? Math.min(1, scrollTop / scrollMax) : Number(atEnd);
  const state = {mode:paged ? 'pages' : 'scroll',page,total,progress,atEnd,scrollTop,scrollMax};
  if (preview) state.preview = true;
  if (loading) state.loading = true;
  if (lastImage) state.lastImage = lastImage;
  if (!expected) return state;
  if (atEnd || loading || state.preview !== expected.preview || state.lastImage !== expected.lastImage ||
      Object.keys(state).some(k => state[k] !== expected[k])) return 'changed';
  if (!atBottom) {
    scroller.scrollBy({top:Math.min(scrollMax-scrollTop,Math.max(1,Math.floor(height*0.8))),behavior:'instant'});
    return 'scroll';
  }
  if (!paged || next.length !== 1 || next[0].closest(':disabled,[disabled],[aria-disabled=true],.disabled')) return 'blocked';
  return next[0];
}

export async function inspectReader(frame, type) {
  if (!['pdf','ppt','article'].includes(type)) return null;
  const host = await readerHost(frame);
  if (!host) return null;
  await install(frame);
  return frame.evaluate(reader, {type,excluded,...host});
}

async function advance(frame, type, expected, signal) {
  const host = await readerHost(frame);
  if (!host) return 'changed';
  signal?.throwIfAborted();
  const handle = await frame.evaluateHandle(reader, {type,excluded,expected,...host});
  try {
    signal?.throwIfAborted();
    const button = handle.asElement();
    if (!button) return (await handle.jsonValue()) || 'changed';
    await button.click({timeout:1000,signal});
    return 'next';
  } catch (error) {
    signal?.throwIfAborted();
    if (error.name === 'TimeoutError') return 'blocked';
    throw error;
  } finally { await handle.dispose(); }
}

// atEnd 只描述页面位置。平台任务状态由调用方另行回查。
export async function readOnline(frame, type, {signal,progress = () => {},intervalMs = 5000,
  stallMs = 5000,maxSteps = 2000,owner} = {}) {
  signal?.throwIfAborted();
  const page = frame.page();
  const account = async () => identity({cookies:await page.context().cookies()});
  const initial = owner ?? await account();
  const url = frame.url();
  let last;
  const stop = (reason, snapshot = last) => ({...snapshot,atEnd:false,reason});
  async function check() {
    const states = await readFrames(page, detect, signal);
    const prompts = states.filter(s => s.code === 'MANUAL');
    if (prompts.length) {
      const type = prompts.find(s => s.type !== 'unknown')?.type ?? 'unknown';
      throw Object.assign(new Error('请在原网页完成验证'), {code:'MANUAL',verification:{type,waiting:false}});
    }
    if (states.some(s => s.code === 'AUTH') || await account() !== initial)
      throw Object.assign(new Error('登录失效或身份已变化'), {code:'AUTH'});
    signal?.throwIfAborted();
    return !frame.isDetached() && frame.url() === url;
  }
  try {
    if (!await check()) return stop('changed');
    let current = await inspectReader(frame,type);
    if (!current) return stop('unsupported');
    if (frame.parentFrame()) {
      const host = await frame.frameElement();
      try {
        if (!await host.evaluate(el => el.id === 'panView')) await host.scrollIntoViewIfNeeded({timeout:1000,signal});
      }
      finally { await host.dispose(); }
    }
    for (let step = 0; ; step++) {
      signal?.throwIfAborted();
      last = current;
      progress({...last});
      signal?.throwIfAborted();
      // 预览文档加载后宿主才开始监听滚动。懒加载的末图则等进入末页再核对。
      const deadline = Date.now() + stallMs;
      while (current.loading || (current.page === current.total && current.lastImage === 'loading')) {
        if (Date.now() >= deadline) return stop(current.lastImage === 'loading' ? 'image-timeout' : 'load-timeout', current);
        await delay(Math.min(100,deadline-Date.now()),undefined,{signal});
        if (!await check()) return stop('changed');
        current = await inspectReader(frame,type);
        if (!current || current.preview !== last.preview || current.total !== last.total || current.scrollTop !== last.scrollTop)
          return stop('changed');
      }
      if (current.lastImage === 'failed' && current.page === current.total) return stop('image-failed',current);
      last = current;
      const until = Date.now() + intervalMs;
      do {
        await delay(Math.min(500,until-Date.now()),undefined,{signal});
        if (!await check()) return stop('changed');
      } while (Date.now() < until);
      current = await inspectReader(frame,type);
      if (!current || current.preview !== last.preview || current.page !== last.page || current.total !== last.total || current.scrollTop !== last.scrollTop)
        return stop('changed');
      signal?.throwIfAborted();
      if (current.atEnd && last.atEnd && current.scrollMax === last.scrollMax) return {...current,reason:'end'};
      if (step >= maxSteps) return stop('limit');
      if (current.scrollMax !== last.scrollMax || current.lastImage !== last.lastImage || current.loading) continue;
      const action = await advance(frame,type,current,signal);
      if (action !== 'scroll' && action !== 'next') return stop(await check() ? action : 'changed');
      // 异步翻页期间只读，不因页码暂时没更新而重复点击。
      const moveDeadline = Date.now() + stallMs;
      for (;;) {
        if (!await check()) return stop('changed');
        current = await inspectReader(frame,type);
        if (current) {
          if (current.preview !== last.preview) return stop('changed');
          if (action === 'scroll' && current.scrollTop > last.scrollTop) break;
          if (action === 'next' && current.page !== last.page) {
            if (current.page !== last.page + 1 || current.total !== last.total) return stop('changed');
            break;
          }
        }
        if (Date.now() >= moveDeadline) return stop('stalled');
        await delay(Math.min(100,moveDeadline-Date.now()),undefined,{signal});
      }
    }
  } catch (error) {
    signal?.throwIfAborted();
    if (frameChanged(error)) return stop('changed');
    throw error;
  }
}
