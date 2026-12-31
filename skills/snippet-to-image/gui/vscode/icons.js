"use strict";

window.VSCodeIcons = (() => {
  const {svg} = SnippetUI;
  // The activity bar has a 24px grid. All other tools use a 16px grid.
  const activity = {
    explorer: 'M8 6.5V2h9l4.5 4.5V18H17 M17 2v5h4.5 M2.5 6.5h9L16 11v11H2.5z M11 6.5V11h5',
    search: 'M21.5 9.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0 M9 15 1.5 22.5',
    branch: 'M8 7v10 M8 16c0-5 10-3 10-8V7 M10.5 4.5a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0 M20.5 4.5a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0 M10.5 19.5a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0',
    run: 'M3 4v17l7-4.5M3 4l8 5 M18 4h4v5 M22 4l-7 7 M11 14h9v4a4.5 4.5 0 0 1-9 0z M13 14v-1a2.5 2.5 0 0 1 5 0v1 M11 14l-2-2 M20 14l2-2 M8 17h3m9 0h3 M11 20l-2 2m11-2 2 2 M15.5 17v5',
    extensions: 'M2 4h8v8H2z M2 14h8v8H2z M12 14h8v8h-8z M17 1l5.5 5.5L17 12l-5.5-5.5z',
    account: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M15.5 9a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0 M5 19q.8-4 7-4t7 4',
    settings: 'M10 1.5h4l.6 3 1.8.8 2.7-1.7 2.5 3-1.7 2.7.6 1.6 2 .6v3l-2.7.6-.8 1.7 1.6 2.5-2.6 2.4-2.8-1.5-1.5.6-.5 1.7h-3.1l-.7-2.6-1.9-.8-2.6 1.4L2.5 18l1.7-2.7-.7-1.7-2-.5V10l2.7-.6.8-1.8-1.6-2.5L6 2.7l2.7 1.6.8-.3z M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
  };
  const tools = {
    right: 'M6 3.5 10.5 8 6 12.5', down: 'M3.5 6 8 10.5 12.5 6', up: 'M3.5 10 8 5.5l4.5 4.5',
    more: 'M2.5 8h1m4 0h1m4 0h1', close: 'M3.5 3.5l9 9m-9 0 9-9', add: 'M2 8h12M8 2v12',
    split: 'M1.5 2.5h13v11h-13z M8 3v10', collapse: 'M5 2.5h8.5V11 M2.5 5.5h8v8h-8z M4.5 9.5h4',
    newFile: 'M6 1.5h4l3.5 3.6v9.4H3V9 M9 1.5V6h4 M.5 5h7 M4 1.5v7',
    newFolder: 'M6 3h1l2.5 2.5h5v8h-13V9 M.5 5H7M3.75 1.5v7',
    refresh: 'M13.5 6a5.5 5.5 0 1 0 0 4 M13.5 1.5V6H9', trash: 'M2 3.5h12 M6 3V1.5h4V3 M4 4v10h8V4 M6.5 6v6 M9.5 6v6',
    terminal: 'M1.5 2.5h13v11h-13z M4 5l3 3-3 3 M8 11h4', bell: 'M2 12h12l-2-3V6a4 4 0 0 0-8 0v3z M7 14q1 2 2 0 M8 1v1',
    remote: 'M2 1.5 6.5 6 2 10.5 M14 5.5 9.5 10l4.5 4.5', braces: 'M6 1.5C2 1.5 6 8 2 8c4 0 0 6.5 4 6.5 M10 1.5c4 0 0 6.5 4 6.5-4 0 0 6.5-4 6.5',
    error: 'M14.5 8a6.5 6.5 0 1 1-13 0 6.5 6.5 0 1 1 13 0 M5.5 5.5l5 5m-5 0 5-5',
    warning: 'M8 1.5 15 14H1z M8 6v3.5m0 2v.5', info: 'M14.5 8a6.5 6.5 0 1 1-13 0 6.5 6.5 0 1 1 13 0 M7 7h1v4h1 M8 4.5V5',
    filter: 'M1 2.5h14l-5.5 6V13l-3 1V8.5z', clear: 'M1 3h11M1 6h8M1 9h5 M9 9l5 5m-5 0 5-5',
    play: 'M4 2l9 6-9 6z', resume: 'M2.5 2v12 M5.5 2.5l8 5.5-8 5.5z', stop: 'M3 3h10v10H3z',
    stepOver: 'M2 9a6 6 0 0 1 11.5-2 M13.5 3v5h-5 M8 12v.5', stepInto: 'M8 1.5v8m-4-4 4 4 4-4 M8 13v.5',
    stepOut: 'M8 10V2m-4 4 4-4 4 4 M8 13v.5', restart: 'M2 7a6 6 0 1 1 1 5 M2 2v5h5',
    check: 'M1.5 1.5h13v13h-13z M4 8l3 3 5-6', grip: 'M6 3v.2m4-.2v.2M6 8v.2m4-.2v.2M6 13v.2m4-.2v.2',
    file: 'M3 1.5h6L13 6v8.5H3z M9 1.5V6h4 M5.5 9h5m-5 2h4',
    html: 'M5.5 4 1.5 8l4 4 M10.5 4l4 4-4 4 M9.5 2l-3 12', css: 'M6.5 2 4 14 M12 2 9.5 14 M2 6h12 M1 10h12',
    md: 'M1 3h14v10H1z M3 10V6l2 2 2-2v4 M11 6v4m-1.5-1.5L11 10l1.5-1.5',
  };

  function icon(parent, name, large = false) {
    const size = large ? 24 : 16;
    const node = svg(parent, 'svg', {class: `icon i-${name}`, viewBox: `0 0 ${size} ${size}`, 'aria-hidden': true});
    svg(node, 'path', {d: (large ? activity : tools)[name]});
  }

  const languages = new Map(Object.entries({
    py: 'Python', js: 'JavaScript', mjs: 'JavaScript', jsx: 'JavaScript React', ts: 'TypeScript', tsx: 'TypeScript React',
    json: 'JSON', jsonc: 'JSON with Comments', html: 'HTML', css: 'CSS', md: 'Markdown', java: 'Java', c: 'C', h: 'C',
    cpp: 'C++', cs: 'C#', go: 'Go', rs: 'Rust', sql: 'SQL', yaml: 'YAML', yml: 'YAML', vue: 'Vue',
    sh: 'Shell Script', ps1: 'PowerShell', xml: 'XML', php: 'PHP', rb: 'Ruby', log: 'Log',
  }));
  const ext = file => file.split('.').pop().toLowerCase();
  const language = file => languages.get(ext(file)) || '纯文本';

  function fileIcon(parent, file) {
    const type = ext(file);
    if (type === 'py') {
      const node = svg(parent, 'svg', {class: 'file-icon', viewBox: '0 0 16 16', 'aria-hidden': true});
      const d = 'M8 1Q4.5 1 4.5 3v1H8v.8H3Q1 4.8 1 8t2 3.2h.8V9.8Q3.8 7.5 6 7.5h4q1.5 0 1.5-1.8V3Q11.5 1 8 1 M6.7 2.9a.65.65 0 1 1-1.3 0 .65.65 0 1 1 1.3 0';
      svg(node, 'path', {d, fill: '#519aba', 'fill-rule': 'evenodd'});
      svg(node, 'path', {d, fill: '#e5b657', 'fill-rule': 'evenodd', transform: 'rotate(180 8 8)'});
    } else if (['html', 'css', 'md', 'xml', 'json', 'jsonc'].includes(type)) {
      icon(parent, type.startsWith('json') ? 'braces' : type === 'xml' ? 'html' : type);
    } else if (languages.has(type)) {
      const node = svg(parent, 'svg', {class: 'file-icon', viewBox: '0 0 16 16', 'aria-hidden': true});
      const label = ({jsx: 'JS', mjs: 'JS', tsx: 'TS', cpp: 'C++', cs: 'C#', java: 'J', vue: 'V', yaml: 'Y'})[type] || type.toUpperCase();
      const color = ['js', 'jsx', 'mjs'].includes(type) ? '#cbcb41' : type === 'java' ? '#cc6d2e' : '#519aba';
      svg(node, 'text', {x: 8, y: 12, 'text-anchor': 'middle', fill: color,
        'font-size': label.length > 2 ? 8 : 11, 'font-weight': 700}).textContent = label;
    } else icon(parent, 'file');
  }
  return {icon, fileIcon, language};
})();
