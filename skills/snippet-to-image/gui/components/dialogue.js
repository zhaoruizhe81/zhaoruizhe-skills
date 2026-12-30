"use strict";

// Messages are shared by the four Chinese assistants. Labels and URLs stay inert.
window.dialogueMessage = message => {
  function add(parent, cls, value = '') {
    const el = document.createElement('div');
    el.className = cls;
    el.textContent = value;
    parent.append(el);
    return el;
  }
  const row = document.createElement('div');
  const user = message.role === 'user';
  row.className = `message ${message.role}`;
  if (message.files?.length) {
    const files = add(row, 'files');
    for (const name of message.files) {
      const card = add(files, 'attachment');
      const ext = name.match(/\.([a-z0-9]{1,5})$/i)?.[1].toUpperCase() || 'FILE';
      const kind = /^(XLSX?|CSV)$/.test(ext) ? 'sheet' : /^(PDF|PPTX?)$/.test(ext) ? 'slide' : 'doc';
      add(card, `file-mark ${kind}`, ext.slice(0, 3));
      const text = add(card, 'file-info');
      add(text, 'file-name', name);
      add(text, 'file-ext', ext);
    }
  }
  if (message.images?.length) {
    const pictures = add(row, 'pictures');
    for (const src of message.images) {
      const image = document.createElement('img');
      image.alt = '';
      image.src = src;
      pictures.append(image);
    }
  }
  if (message.thinking) {
    const thinking = add(row, 'thinking');
    add(thinking, 'thought-title', '深度思考  ⌃');
    add(thinking, 'thought-body', message.thinking);
  }
  if (message.text) {
    const rich = add(row, 'rich');
    if (user || !message.nodes?.length) rich.textContent = message.text;
    else appendRich(rich, message.nodes);
  }
  if (message.sources?.length) {
    const sources = add(row, 'sources');
    add(sources, 'source-title', `参考来源 · ${message.sources.length}`);
    const list = add(sources, 'source-list');
    message.sources.forEach(({title, site, url, snippet}, i) => {
      const card = add(list, 'source-card');
      const head = add(card, 'source-site');
      add(head, 'source-index', String(i + 1));
      head.append(site || url || '参考资料');
      add(card, 'source-name', title);
      if (snippet) add(card, 'source-desc', snippet);
      if (site && url) add(card, 'source-url', url);
    });
  }
  if (!user) {
    const actions = add(row, 'message-actions');
    for (const d of [
      'M8 8h12v13H8z M15 5V3H3v13h2',
      'M4 10a8 8 0 1 1 2 8 M4 4v6h6',
      'M7 10v11H3V10z M7 10l5-8q3 0 2 6h5q3 0 2 4l-2 7q-.4 2-3 2H7',
      'M7 14V3H3v11z M7 14l5 8q3 0 2-6h5q3 0 2-4l-2-7q-.4-2-3-2H7',
      'M14 4l7 6-7 6v-4q-7 0-11 7 0-11 11-11z'
    ]) {
      const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('viewBox', '0 0 24 24');
      const path = document.createElementNS(svg.namespaceURI, 'path');
      path.setAttribute('d', d);
      svg.append(path);
      actions.append(svg);
    }
  }
  return row;
};
