"use strict";

const {element: se, localize: tr} = SnippetUI;

window.renderSsms = async c => {
  const host = SnippetUI.workspace(c, 'ssms');
  c.font = await sessionFont(c.font, 'var(--ui-mono)', 'SSMS');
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
