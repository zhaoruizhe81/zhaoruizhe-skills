"use strict";

const {element: ae, localize: at} = SnippetUI;

window.renderAccess = async c => {
  const host = SnippetUI.workspace(c, 'access');
  await SnippetUI.typography(host, c, 'Access', {relative: true});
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
