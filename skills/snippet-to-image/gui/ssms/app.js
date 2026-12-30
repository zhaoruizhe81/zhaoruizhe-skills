"use strict";

function se(parent, className, text = null, tag = 'div') {
  const node = document.createElement(tag);
  node.className = className;
  if (text != null) node.textContent = text;
  parent.append(node);
  return node;
}

function tr(c, zh, en) {
  return c.locale === 'en-US' ? en : zh;
}

window.renderSsms = async c => {
  const host = document.querySelector('#workspace');
  document.documentElement.lang = c.locale;
  host.style.width = `${c.width}px`;
  host.dataset.version = c.version;
  host.dataset.view = c.view;
  host.dataset.frame = c.frame;
  host.replaceChildren();
  c.font = await sessionFont(c.font, 'Consolas, "Sarasa Mono SC", monospace', 'SSMS');
  if (['connect', 'database', 'security', 'backup', 'restore'].includes(c.view)) {
    buildSsmsDialogs(host, c);
  } else {
    const main = buildSsmsWorkbench(host, c);
    if (['plan', 'diagram'].includes(c.view)) buildSsmsGraphs(main, c);
    else if (c.view !== 'explorer') buildSsmsQuery(main, c);
  }
  await document.fonts.ready;
  return [];
};
