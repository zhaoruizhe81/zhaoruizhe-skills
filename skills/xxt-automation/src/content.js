import { createHash } from 'node:crypto';
import { detect, readFrames } from './detection.js';

const excluded = [
  'nav,aside,footer,[role=navigation],[role=complementary],.sidebar,.sideBar,#sidebar,.menu,.breadcrumb',
  '.catalog,.catalog_list,.catalog_name,.chapter_item,.course-name,.courseName,.user-info,.userInfo,.login,.account-info',
  '[aria-hidden=true],[inert],script,style,template,noscript,input,textarea,select,[contenteditable=true]',
  'video,audio,.video-js,.vjs-control-bar,.player-controls,.ans-cc .nullpage',
].join(',');

// 在每个可见 frame 内执行。只取展示内容，保留滚动区域下方的任务。
function readContent({ excluded, owner }) {
  const visible = globalThis.__xxtVisible;
  const body = document.body;
  if (!body || !visible) return [];
  const clean = value => (value || '').replace(/(?:https?:)?\/\/\S+|\?[^\s=]+=\S*/gi, '[网址]')
    .replace(/(?:账号|用户名|学号|密码|口令|cookie|authorization|(?:access_)?token|password|sessionid|_uid|uf|_d|vc3|cpi)\s*[:：=]\s*[^\n]*/gi, '[已隐藏]')
    .replace(/\s+/g, ' ').trim();
  function link(raw) {
    if (!raw?.trim() || /^[?#]/.test(raw.trim())) return '';
    const url = URL.parse(raw, document.baseURI);
    if (url && /(^|\.)chaoxing\.com$/i.test(url.hostname) && /^\/mooc2-ans\/mycourse\/stu\/?$/.test(url.pathname)) return '';
    if (!url || !/^https?:$/.test(url.protocol) || /^passport\d*\./i.test(url.hostname) ||
        /\/(?:login|logout|passport|sso)(?:[./]|$)|(?:token|sessionid)=/i.test(url.pathname)) return '';
    return url.origin + url.pathname;
  }
  function documentType(hint) {
    if (/\.pptx?\b|powerpoint|presentationml|\bpptx?\b|幻灯片/i.test(hint)) return 'ppt';
    if (/\bpdf\b|\/modules\/doc\b/i.test(hint)) return 'pdf';
  }
  const module = location.pathname.match(/\/modules\/([\w-]+)/i)?.[1].toLowerCase();
  const route = new Map([
    ['work', 'quiz'], ['quiz', 'quiz'], ['exam', 'exam'], ['homework', 'homework'],
    ['experiment', 'experiment'], ['insertbbs', 'discussion'], ['discussion', 'discussion'],
    ['vote','interaction'], ['survey','interaction'], ['questionnaire','interaction'], ['interactive','interaction'],
    ['insertlink', 'external'], ['article', 'article'], ['text', 'article'], ['read', 'article'],
  ]).get(module) || (/\/(?:exam|testpaper)/i.test(location.pathname) ? 'exam' :
    /\/work\/doHomeWorkNew\b/i.test(location.pathname) ? 'quiz' : null);
  const frameDoc = documentType([location.pathname, owner.type, owner.title, link(owner.src)].join(' '));
  const headings = 'h1,h2,h3,h4,h5,h6,legend,[role=heading],.title,.topic-title,.topicTitle,.article-title,.file-name';
  const articles = 'article,.article,.richText,.rich-text,.article-content,.articleContent,.ans-cc .ans-text,.ans-article,.read-content';
  const interactions = '.ans-vote,.ans-questionnaire,.ans-interactive';
  const blocks = `${articles},${interactions},.discussion,.topic,.homework,.experiment,.quiz,.exam,[data-task-type],[data-type]`;
  const groups = [];
  function group(root) {
    const data = { root, lines: [], heading: [], links: new Set(), docs: [], question: false, prose: false };
    groups.push(data);
    return data;
  }
  function visit(el, data, heading = false) {
    if (el.matches(excluded) || el.hidden || getComputedStyle(el).display === 'none') return;
    if (el !== body && !frameDoc && !data.root.matches(blocks) &&
        el.matches(`${blocks},section,.task,.card,.ans-cc,div:has(> h1,> h2,> h3,> h4)`)) data = group(el);
    const shown = visible(el);
    if (shown) {
      if (el.matches('.questionLi,.TiMu')) data.question = true;
      if (el.matches('p,.ans-cc')) data.prose = true;
      if (el.matches('embed,object,a[href],img,iframe[src]')) {
        const url = link(el.getAttribute('href') || el.getAttribute('data') || el.dataset.src || el.getAttribute('src'));
        const label = clean(el.title || el.dataset.name || el.getAttribute('aria-label') || el.alt || el.download);
        const type = el.matches('img') ? null : documentType([el.type, url, label].join(' '));
        const iframe = el.matches('iframe');
        if (iframe && !/\.(?:pdf|pptx?)$/i.test(url)) {
          if (route === 'external' && url) data.links.add(url);
          return;
        }
        if (type) data.docs.push({ type, url, label, iframe });
        else if (url) data.links.add(url);
        if (el.matches('img') && label) data.lines.push(label);
      }
    }
    const inHeading = heading || (!data.heading.length && el.matches(headings));
    for (const node of el.childNodes) {
      if (node.nodeType === Node.ELEMENT_NODE) visit(node, data, inHeading);
      else if (shown && node.nodeType === Node.TEXT_NODE && node.data.trim()) {
        data.lines.push(node.data.trim());
        if (inHeading) data.heading.push(node.data.trim());
      }
    }
  }
  visit(body, group(body));

  function classify(data, title, text) {
    const { root } = data;
    const hint = root.dataset.taskType || root.dataset.type || '';
    const name = title || text;
    if (route === 'exam' || root.matches('.exam') || hint === 'exam' || /^(?:期末|期中|在线|课程)?考试/.test(name)) return 'exam';
    if (route === 'homework' || route === 'experiment') return route;
    if (route==='interaction' || root.matches(interactions) || /^(?:interaction|interactive|vote|survey|questionnaire)$/i.test(hint)) return 'interaction';
    if (root.matches('.experiment') || hint === 'experiment' || /^(?:实验|实训|上机|实践报告|实操)/.test(name)) return 'experiment';
    if (root.matches('.homework') || hint === 'homework' || /^(?:课程|课后|章节|提交)?作业/.test(name)) return 'homework';
    if (data.question || root.matches('.quiz') || hint === 'quiz' || /^(?:章节|随堂|单元)?测验/.test(name)) return 'quiz';
    if (root.matches('.discussion,.topic') || hint === 'discussion' || /^(?:课堂|课程|主题|参与)?讨论|^话题/.test(name)) return 'discussion';
    if (hint === 'external' || /^(?:外链|外部链接)/.test(name)) return 'external';
    if (route) return route;
    if (root.matches(articles) || hint === 'article' || /^(图文|阅读材料)/.test(name)) return 'article';
    if (data.docs.length || module === 'video' || module === 'audio' || root.querySelector('video,audio,iframe')) return;
    if (data.prose && text && !/^(?:正在)?加载中[.。…]*$/.test(text)) return 'article';
    if (data.links.size && root.querySelector('a[href]')) return 'external';
  }

  const items = [];
  const active = groups.filter(g => g.lines.length || g.docs.length || g.links.size || g.question);
  if (!active.length && (frameDoc || route)) active.push(groups[0]);
  for (const data of active) {
    const text = clean(data.lines.join('\n')).slice(0, 4000);
    const title = clean(data.heading.join(' ') || data.root.title || owner.title || (module && document.title));
    const links = [...data.links];
    const type = documentType(data.root.dataset.type || '') || frameDoc;
    if (type && !data.docs.length) {
      const url = link(owner.src || location.href);
      data.docs.push({ type, url, label: '' });
    }
    for (const doc of data.docs) {
      const name = doc.label || title || doc.url.split('/').pop() || doc.type.toUpperCase();
      // iframe 宿主仅作元信息兜底，正文来自对应子页面，避免把同级任务写入文档。
      const content = doc.iframe || data.docs.length > 1 ? '' : text;
      items.push({ type: doc.type, title: name.slice(0, 180), text: content, links: doc.url ? [doc.url] : links });
    }
    if (type) continue;
    const kind = classify(data, title, text);
    if (kind) {
      const attachments = data.docs.map(doc => doc.url).filter(Boolean);
      items.push({ type: kind, title: (title || (kind==='quiz'?'章节测验':text) || kind).slice(0, 180), text, links: [...new Set([...links, ...attachments])] });
    }
  }
  return items;
}

async function readFrame(frame) {
    const signal = await detect(frame);
    if (!signal) return;
    if (signal.code) return {code:signal.code};
    let owner = {};
    // 跨域子页面看不到宿主的侧栏和嵌入标题，逐层检查宿主元素。
    for (let current = frame; current.parentFrame(); current = current.parentFrame()) {
      const element = await current.frameElement();
      try {
        const info = await element.evaluate((el, selector) => el.closest(selector) ? null :
          { title: el.title, type: el.type, src: el.src?.split(/[?#]/)[0] }, excluded);
        if (!info) return;
        if (current === frame) owner = info;
      } finally { await element.dispose(); }
    }
    return { frame,items: await frame.evaluate(readContent, { excluded, owner }) };
}

export async function inspectContent(page) {
  const frames = await readFrames(page,readFrame);
  if (frames.some(frame => frame.code === 'MANUAL')) {
    return [{ type: 'verification', key: 'verification', title: '安全验证', text: '', links: [] }];
  }
  if (frames.some(frame => frame.code === 'AUTH')) throw Object.assign(new Error('登录已失效，请重新登录'), { code: 'AUTH' });
  const result = new Map();
  for (const { frame,items } of frames) {
    for (const item of items) {
      const { type, title, text, links } = item;
      const file = links.find(url => /\.(?:pdf|pptx?)$/i.test(url));
      const identity = type === 'pdf' || type === 'ppt' ? file || [title, links] : [title, text, links];
      const key = type === 'quiz' ? 'quiz' : createHash('sha256').update(JSON.stringify([type, identity])).digest('hex');
      const previous = result.get(key);
      if (previous && type === 'quiz') {
        if (text && !previous.text.includes(text)) previous.text = `${previous.text}\n${text}`.trim().slice(0, 4000);
        previous.links = [...new Set([...previous.links, ...links])];
      } else if (!previous || previous.text.length < text.length) {
        const value={type,key,title,text,links};
        Object.defineProperty(value,'frame',{value:frame});
        result.set(key,value);
      }
    }
  }
  return [...result.values()];
}
