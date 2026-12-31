"use strict";

function ae(parent, className, text = null, tag = 'div') {
  const node = document.createElement(tag);
  node.className = className;
  if (text !== null) node.textContent = text;
  parent.append(node);
  return node;
}

function at(c, zh, en) {
  return c.locale === 'en-US' ? en : zh;
}

window.renderAccess = async c => {
  const host = document.querySelector('#workspace');
  document.documentElement.lang = c.locale;
  host.replaceChildren();
  Object.assign(host.dataset, {view: c.view, panel: c.panel, frame: c.frame, version: c.version});
  host.style.width = `${c.width}px`;
  host.style.fontFamily = await sessionFont(c.font, '"Segoe UI", "Microsoft YaHei", sans-serif', 'Access');
  host.style.fontSize = `${c.fontSize}px`;
  host.style.lineHeight = `${1.35 + c.lineGap / c.fontSize}`;
  const main = buildAccessWorkbench(host, c);
  if (c.view === 'datasheet' || c.view === 'designer' || (c.view === 'query' && c.panel === 'result')) {
    buildAccessTables(main, c);
  } else if (c.view === 'relationships' || c.view === 'query') {
    buildAccessQueries(main, c);
  } else if (c.view === 'form' || c.view === 'report') {
    buildAccessForms(main, c);
  }
  await document.fonts.ready;
  return [];
};
