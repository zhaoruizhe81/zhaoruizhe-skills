(() => {
  'use strict';

  // Local 16-unit drawings. Only the fixed paths below enter the SVG markup.
  const ink = '#404040', blue = '#005293', gold = '#dfb677', green = '#298234';
  const fill = (d, color = ink) => `<path d="${d}" fill="${color}"/>`;
  const line = (d, color = ink, width = 1) =>
    `<path d="${d}" fill="none" stroke="${color}" stroke-width="${width}"/>`;
  const disc = (color, r = 7) => `<circle cx="8" cy="8" r="${r}" fill="${color}"/>`;
  const small = (drawing, x, y, scale) => `<g transform="translate(${x} ${y}) scale(${scale})">${drawing}</g>`;
  const mirror = drawing => `<g transform="translate(16 0) scale(-1 1)">${drawing}</g>`;
  const page = line('M3.5 1.5h6l3 3v10h-9zM9.5 2v3h3');
  const paper = page + line('M5 7.5h6m-6 2h6m-6 2h4');
  const db = fill('M2 3C2 0 14 0 14 3v10c0 3-12 3-12 0Z') +
    '<ellipse cx="8" cy="3.4" rx="5" ry="1.6" fill="#f3f3f3"/>';
  const grid = fill('M1 2h13v3H1Z') + line('M1.5 5v8.5h12V5M5.5 5v8m4-8v8m-8-5.5h12m-12 3h12');
  const folder = fill('M1 4h5l1-2h7v11H1Z', gold) + line('M1 4.5h12', '#fff4e0');
  const key = color => fill('M6 7a3.6 3.6 0 1 1 3 3L4 15H1v-3z', color) +
    '<circle cx="11.2" cy="4.8" r="1.45" fill="white"/>' + line('M2.5 13.5 7 9M4 10l1 1', '#fff');
  const user = fill('M4 5a4 4 0 1 0 8 0 4 4 0 1 0-8 0M1 15c0-7 14-7 14 0Z', blue);
  const bolt = fill('M7 1h6L9 7h4l-9 9 2-7H3Z', '#bb7800');
  const plug = fill('M5 1h2v3H5zm4 0h2v3H9zM4 5h8v2h-1v4H9v4H7v-4H5V7H4z');
  const close = line('M3 3l10 10M3 13 13 3', 'currentColor', 1.8);
  const remove = line('M3 3l10 10M3 13 13 3', '#ad2715', 2);
  const tick = line('M2 8l4 5 7-11', ink, 2.5);
  const arrow = line('M7 4 3 8l4 4M3 8h10', 'white', 1.8);
  const undo = fill('M1 1v6h6L4.8 4.9C10 1 16 7 8 13l1 1.5C20 7 11-2 3.4 3.4Z', blue);
  const save = fill('M1 1h3v6h7V1l4 4v10H1zm7 0h2v5H8z', blue);
  const indent = line('M1 2.5h14m-14 11h14m-6-8h6m-6 3h6m-6 3h6') +
    fill('M8 8 3 4v3H0v2h3v3Z', blue);
  const plan = line('M1.5 2.5h4v4h-4zM10.5 2.5h4v4h-4zM1.5 10.5h4v4h-4zM6 4.5h4M3.5 7v3');
  const pin = fill('M5 2h6v1h-1v6l2 1v1H9l-1 5-1-5H4v-1l2-1V3H5Z', 'currentColor') +
    line('M7.5 3v6', '#fff', 1);
  const lens = line('M7 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0M6 12l3 3', blue, 1.6);
  const query = small(paper, 3, -1, .9) + small(db, -.5, 7, .56);
  const result = drawing => small(page, 3, -.4, .94) + small(drawing, -.3, 6, .65);
  const cube = text => line('M1.5 4 8 1l6.5 3v5M1.5 4v5m0-5L8 7l6.5-3M8 7v2') +
    `<text x="8" y="14.5" fill="${ink}" font-family="Arial" font-size="6" text-anchor="middle" font-weight="bold" textLength="15" lengthAdjust="spacingAndGlyphs">${text}</text>`;

  const drawings = {
    database: db, folder, table: grid, user, script: paper, remove, close, pin, plug, save, undo, plan,
    server: db + small(disc('#fff', 8) + disc('#409343', 6.5) + fill('M6 4v8l6-4Z', '#fff'), 7, 7, .56),
    offline: db + small(disc('#fff', 8) + remove, 7, 7, .56),
    agent: fill('M5 1h8v7H5ZM2 11h5v4H2zm8 0h5v4h-5Z') + line('M4.5 11V9.5h8V11M8.5 9V8') +
      line('M7 3.5h4m-4 2h4', '#fff'),
    column: line('M3.5 1.5h9v13h-9ZM4 5.5h8m-8 4h8') + fill('M4 2h8v3H4Z'),
    key: key('#c08b06'), foreign: key('#78838d'),
    view: small(grid, 0, 0, .78) + fill('M5 6h11v10H5Z', 'white') + small(grid, 5, 5, .78),
    procedure: paper + small(plug, -1, 6, .68), trigger: page + small(bolt, 0, 1, .87),
    function: line('M2 15q3 0 4-7t5-6M3 6h6M9 9l5 6m-5 0 5-6', blue, 1.5),
    role: small(user, 0, 0, .69) + small(user, 6, 5, .65),
    property: fill('M14 1 10 5 8 3l2-3a5 5 0 0 0-5 7l-5 5 3 3 5-5a5 5 0 0 0 6-9Z'),
    refresh: line('M8 3a5.6 5.6 0 1 0 6 5', blue, 2.2) + fill('M8 0v7l5-4Z', blue),
    add: fill('M7 1h2v6h6v2H9v6H7V9H1V7h6Z', green),
    help: disc(blue) + line('M5.5 6C5 2 11 2 10.5 6q0 1-1.5 2t-1 2m0 1v2', '#fff', 1.7),
    check: disc('#389836') + line('M4 8l3 3 5-7', 'white', 1.8),
    error: disc('#ca3928') + line('M5 5l6 6m0-6-6 6', 'white', 1.9),
    warning: fill('M8 0 16 15H0Z', '#ffca28') + line('M8 5v5m0 1v2', ink, 2),
    execute: line('M5 3v10l7-5Z', green, 2), stop: fill('M4 4h8v8H4Z'), parse: tick,
    back: disc(blue) + arrow, forward: disc(blue) + mirror(arrow), redo: mirror(undo),
    new: small(page, 3, 3, .86) + line('M4 0v8M0 4h8M1 1l6 6M1 7l6-6', '#ad6500'),
    open: fill('M1 5h6l2-2h6v10H2Z', gold) + fill('M0 7h11l3 7H3Z', '#cd9850') +
      line('M1 6Q1 2 6 3L4 1m2 2L4 5', blue, 1.5),
    saveAll: small(save, 5, 0, .7) + fill('M0 5h11v11H0Z', '#d6dbe9') + small(save, 0, 5, .7),
    newQuery: query, mdx: cube('MDX'), dmx: cube('DMX'), xmla: cube('XMLA'), dax: cube('DAX'),
    cut: line('M3 1l7 10m3-10L6 11M7 13a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0M14 13a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0'),
    copy: line('M2.5 5.5h7v9h-7zm4-2v-2h7v9h-2'),
    paste: line('M5 3.5H2.5v11h11v-11H11M5.5 2.5H7V1h2v1.5h1.5v2h-5Z'),
    search: small(folder, 4, 0, .8) + lens,
    toolbox: fill('M1 5h14v3H1zm0 4h6v2h2V9h6v5H1Z') + line('M5.5 4V2.5h5V4'),
    command: line('M.5 3.5h15v10H.5zM3 6l3 2-3 2m4 0h4'),
    activity: line('M0 9h4l1.5-4 3 8 2-10 2 6H16', ink, 1.5),
    monitor: line('M1.5 1.5h13v13h-13ZM2 9l4-4 4 4 4-5M2 11l4 2 5-5 3 3'),
    disconnect: small(plug, 4, 0, .95) + small(remove, -1, 0, .6),
    change: small(plug, 4, 0, .95) + line('M1 1l7 7m-5-8 6 6', blue, 1.7),
    filter: fill('M1 2h14l-6 7v6l-2-1V9Z'),
    actualPlan: plan + small(disc(green) + line('M3 8l4 4 6-8', '#fff', 2), 7, 7, .56),
    estimate: plan + line('M9.5 11.5h5l-2.5 3z'),
    pane: line('M1.5 4.5h11v9h-11zm3-2h10v9h-1M3 7h8', ink, 1.25),
    split: line('M2.5 1.5h11v13h-11zM3 9.5h10M4 11.5h2m1 0h5'),
    stats: fill('M1 4h6v11H1Zm7-3h2v9H8zm3 2h2v7h-2zm3-3h2v10h-2Z') + line('M2 6.5h4m-4 2h4', 'white'),
    text: result(line('M1.5 1.5h13v13h-13zM4 5.5h8m-8 3h8m-8 3h4')),
    grid: result(grid), file: result(page), indent, outdent: mirror(indent),
    parameter: line('M10 11q-5 1-2-4t3 1q-2 5 3 2C18 0 5 1 4 9q0 7 9 5', ink, 1.25) + small(mirror(arrow).replace('white', blue), 0, -2, .7),
    comment: line('M2 2.5h12m-12 9h12m-12 2h12') + line('M2 5.5h8m-8 2h10', green, 1.5),
    uncomment: line('M5 2.5h9m-7 3h7m-7 3h7m-12 3h12m-12 2h12') + small(undo, 0, 2, .5),
    bookmark: fill('M3 1h10v14l-5-3-5 3z'),
    pinSide: `<g transform="rotate(90 8 8)">${pin}</g>`,
    ready: line('M3.5 3h12l-3 10H.5Z', 'white'),
    profiler: line('M2.5 1.5h11v13h-11z') + small(bolt, 3, 2, .7),
  };

  window.si = (parent, kind, size = 16) => {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('class', 'ssms-icon');
    svg.setAttribute('viewBox', '0 0 16 16');
    svg.setAttribute('width', size);
    svg.setAttribute('height', size);
    svg.setAttribute('aria-hidden', 'true');
    svg.dataset.icon = kind;
    svg.innerHTML = Object.hasOwn(drawings, kind) ? drawings[kind] : paper;
    parent.append(svg);
    return svg;
  };
})();
