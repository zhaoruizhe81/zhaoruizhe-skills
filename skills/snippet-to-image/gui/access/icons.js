(() => {
  'use strict';

  // The navigation pane uses small shaded Office object symbols. Ribbon glyphs
  // are flatter, with separate artwork for the large command buttons.
  const gray = '#828282', ink = '#565656', blue = '#4784c5', red = '#e45d3a';
  const gold = '#f3c574', green = '#61a994', white = '#fff';
  const fill = (d, color = gray) => `<path fill="${color}" d="${d}"/>`;
  const line = (d, color = gray, width = 1) =>
    `<path fill="none" stroke="${color}" stroke-width="${width}" d="${d}"/>`;
  const box = (x, y, w, h, color, border = 'none') =>
    `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${color}" stroke="${border}"/>`;
  const place = (shape, x, y, scale) => `<g transform="translate(${x} ${y}) scale(${scale})">${shape}</g>`;
  const text = (value, size, color = ink, style = '') =>
    `<text x="8" y="${8 + size * .36}" fill="${color}" text-anchor="middle" ` +
    `font-family="Arial, sans-serif" font-size="${size}" ${style}>${value}</text>`;

  const table = box(.5, 2.5, 15, 11, '#f8fbff', '#667caa') +
    fill('M1 3h14v2H1zM1 6h3v7H1z', '#b8c9f2') + fill('M1 3h14v1H1z', '#92afe2') +
    line('M1 5.5h14m-14 3h14m-14 3h14M4.5 3v10m5-10v10', '#91a3c4');
  const miniGrid = (bar, edge) => box(.5, .5, 10, 9, '#f8fcff', edge) +
    box(1, 1, 9, 2, bar) + line('M1 5.5h9m-9 2h9M3.5 3v6m3-6v6', '#95b1c6');
  const query = place(miniGrid('#4196a3', '#497888'), 5, 1, 1) + place(miniGrid('#79a1cf', '#476997'), 0, 6, 1);
  const form = box(.5, 1.5, 14, 13, white, '#516693') + box(1, 2, 13, 11, '#e4eaf7') +
    fill('M1 2h13v2H1zM2 13h11v1H2z', '#d46d9d') + line('M2 6.5h3m-3 4h3', '#5475a4') +
    line('M6.5 5.5h6v2h-6zM6.5 9.5h5v2h-5z', '#7788aa');
  const report = box(2.5, 1.5, 11, 13, '#529356', '#355932') +
    fill('M3 2h10v2H3zM3 4h2v10H3z', '#96c092') + line('M6 6.5h6m-6 2h6m-6 2h4', '#a2c69e') +
    line('M1 3.5h3m-3 3h3m-3 3h3m-3 3h3', '#676767');
  const key = fill('M5 8a4.3 4.3 0 1 1 5 2v2l-1 1 1 1-2 2-2-2V9z', '#6d5518') +
    fill('M7 14V8a3.4 3.4 0 1 1 2 0v3l-1 1v3Z', '#ffda57') +
    line('M8.5 8v3M6 6a2 2 0 0 1 4-2', '#bd8217') + fill('M6.5 4a1.5 1.5 0 1 0 3 0a1.5 1.5 0 1 0-3 0', white);
  const relation = line('M5 8h2l3-4h2M7 8l3 4h2', '#757575', 1.1) +
    [[0, 5], [10, 1], [10, 9]].map(([x, y]) => box(x+.5, y+.5, 5, 5, white, '#6480a4') +
      box(x+1, y+1, 4, 1, blue) + box(x+1, y+3, 3, 1, '#b5c2d3')).join('');
  const paper = fill('M3 1h7l3 3v11H3Z', white) + line('M2.5.5h7l4 4v11h-11ZM9.5 1v3.5h4');
  const sheet = box(1.5, 1.5, 13, 13, white, gray) + box(1, 1, 14, 2, blue) +
    line('M2 7.5h12m-12 4h12M5.5 4v10m5-10v10', '#999');
  const plus = fill('M6 1h4v5h5v4h-5v5H6v-5H1V6h5z', green);
  const del = line('M1.8 1.8 14.2 14.2M1.8 14.2 14.2 1.8', gray, 2.2);
  const tick = line('M1.5 8 6 12.8l8.3-10.4', blue, 2.5);
  const pointer = fill('M2 1v13l3-3 3 5 3-1-3-6h5Z', white) +
    line('M2 .9v13l3.1-3.4 3.3 5 2.4-1.3-3-5.4h5.1Z', gray, .7);
  const search = line('M6.2 6.1a4.6 4.6 0 1 1 9.2 0a4.6 4.6 0 1 1-9.2 0', blue, 1.35) +
    line('M7.6 9.5 1.4 15', blue, 2.5);
  const filter = fill('M1 1h14v1L9 8v7H7V8L1 2Z') + line('M1.5 2 7.5 8v7', white, .55);
  const sort = (first, last) => line('M12.5 1v12m-3-3 3 3 3-3', ink) +
    place(text(first, 10, blue), -2, -1.5, .79) + place(text(last, 10, '#8066aa'), -2, 6.5, .79);
  const spark = line('M8 0v16M0 8h16M2 2l12 12M2 14 14 2', gold, 2);
  const pencil = fill('M2 10 11 1l3 3-9 9-4 1z', blue) + line('M9.5 2.5l3 3M2 10l3 3', white, 1);
  const design = fill('M1 1v12h4v-2H3V6l5 5 1-2Z') + place(pencil, 4, 0, .86) +
    fill('M2 13h13v2H2Z', '#e29756') + line('M3.5 14v1m2-1v1m2-1v1m2-1v1m2-1v1m2-1v1', white);
  const run = fill('M6.7 1h2.6l-.7 10H7.4zM6.8 14a1.2 1.2 0 1 0 2.4 0 1.2 1.2 0 1 0-2.4 0', red);
  const macro = line('M1 2.5h7m-7 2h5m-5 2h4m-4 2h4m-4 2h4m-4 2h4m-4 2h4', '#a6a6a6') +
    fill('M9 1h6l-4 5h3L6 16l3-7H6Z', gold);
  const columns = line('M1.5 7v7h13V7M5.5 7v7m5-7v7M1 10.5h14') + box(1, 6, 14, 2, gray);
  const circle = line('M1 8a7 7 0 1 1 14 0A7 7 0 1 1 1 8');
  const checkbox = box(1.5, 1.5, 13, 13, white, gray);
  const image = box(1.5, 2.5, 13, 11, white, gray) + fill('M2 13 7 7l4 5 1-2 2 3Z', '#93b6db') +
    fill('M10 6a1.5 1.5 0 1 0 3 0 1.5 1.5 0 1 0-3 0', gold);
  const align = offset => line(`M1 2.5h14m-14 7h14M${offset} 6h9m-9 7h9`, ink, 1.15);
  const list = box(.5, 1.5, 15, 13, white, gray) + line('M2 4.5h7m-7 2h7m-7 2h7m-7 2h5', '#aaa') +
    line('M10.5 2v12M11 8.5h4') + fill('M11 6l2-3 2 3zm0 4h4l-2 3Z', blue);
  const multiple = box(1.5, 1.5, 13, 8, white, gray) + box(1, 1, 14, 2, gray) +
    box(.5, 7.5, 6, 7, white, gray) + box(8.5, 5.5, 7, 7, white, gray) + box(8, 5, 8, 2, blue);
  const close = line('M3 3l10 10M3 13 13 3', 'currentColor', 1.35);
  const down = fill('M4 6h8l-4 4z', 'currentColor');
  const rows = line('M1.5 6.5h13m-13 3h13m-13 3h13M3 4.5v10', '#999');
  const drawings = {
    table, query, form, report, key, relationship: relation, relationships: relation,
    sheet, datasheet: sheet, design, designer: design, run, check: tick, checkbox, dropdown: down,
    close, delete: del, add: plus, new: place(sheet, 2, 3, .85) + place(spark, 0, 0, .55),
    search, find: search, asc: sort('A', 'Z'), desc: sort('Z', 'A'), filter, pointer, image, macro,
    sql: text('SQL', 7, ink, 'font-weight="bold"'),
    layout: box(1.5, 1.5, 13, 13, white, gray) + line('M1 4.5h13m-13 5h13M5.5 2v12', gray) + box(6, 5, 8, 4, '#ccdbea'),
    save: fill('M1 1h3v6h8V1l3 3v11H1Z', '#8253a3') + box(9, 1, 2, 5, '#8253a3') + box(4, 9, 8, 5, white) + line('M5 10.5h6m-6 2h5'),
    light: line('M6 12C6 9 3 8 3 5a5 5 0 0 1 10 0c0 3-3 4-3 7ZM6 13.5h4M7 15h2', 'currentColor'),
    category: circle + down, collapse: line('M8 4 4 8l4 4m5-8L9 8l4 4', 'currentColor', 1.3),
    expand: line('M3 4l4 4-4 4m5-8 4 4-4 4', 'currentColor', 1.3),
    fold: line('M4 10l4-4 4 4', 'currentColor', 2), up: line('M4 8l4-4 4 4m-8 4 4-4 4 4', 'currentColor', 1.25),
    launcher: line('M3 13V3h10M6 6l7 7m-6 0h6V7', gray, 1.5),
    paste: box(1, 3, 10, 12, gold) + fill('M3 2h2a1.6 1.6 0 0 1 3 0h1v2H3Z') + place(paper, 6, 5, .69),
    cut: line('M5 10 13 1M3 1l8 9M6 12a2.4 2.4 0 1 1-4.8 0 2.4 2.4 0 1 1 4.8 0M15 12a2.4 2.4 0 1 1-4.8 0 2.4 2.4 0 1 1 4.8 0', ink, 1.35),
    copy: place(paper, -1, 0, .76) + place(paper, 5, 4, .76) + line('M8 10.5h6m-6 2h5', blue),
    brush: fill('M2 2h12v5H2ZM2 8h12v2H9v5H7v-5H2Z') + box(2, 2, 12, 3, gold),
    removeSort: place(sort('A','Z'), 0, 0, .82) + place(del, 7, 7, .56),
    selectedFilter: place(filter, 0, 0, .82) + place(macro, 6, 4, .75),
    advanced: place(filter, 0, 0, .8) + place(sheet, 5, 5, .7),
    refresh: paper + line('M13 9a4 4 0 0 0-7 1m0 2a4 4 0 0 0 7-1', green, 1.2) + fill('M10 9h4V5zM5 12v4l4-4Z', green),
    totals: fill('M2 1h12v3h-1V2.5H5L10.5 8 5 13.5h8V12h1v3H2v-1l6-6-6-6Z', ink),
    spell: place(text('ABC', 7), 0, -4, 1) + place(tick, 1, 5, .72),
    replace: place(text('ab', 10), -2, -4, .88) + place(text('ac', 10), 3, 4, .86) + line('M1 9h5m-2-2 2 2-2 2', blue, 1.4),
    go: line('M2 8h11m-5-5 5 5-5 5', blue, 2), more: sheet, windows: multiple,
    left: align(1), center: align(3.5), right: align(6), borders: sheet + line('M1 15 15 1', ink),
    bullets: line('M5 3.5h10M5 8h10m-10 4.5h10M1 3.5h2M1 8h2m-2 4.5h2', ink, 1.6),
    indent: line('M1 2.5h14M1 13.5h14M7 6h8m-8 4h8', ink) + fill('M1 5l5 3-5 3Z'),
    paint: line('M2 9 9 2l5 5-6 6zM4 1l5 6') + fill('M2 9h10l-4 4zM1 13h14v3H1Z', '#666'),
    letter: place(text('A', 13), 1, -1, .88) + box(1, 13, 14, 3, '#df1414'),
    insertRows: rows + place(plus, 0, 0, .54), deleteRows: rows + place(del, 0, 0, .6),
    insertCols: columns + place(plus, 0, 0, .5), deleteCols: columns + place(del, 0, 0, .58),
    builder: line('M5 1l10 10', gray, 2) + place(spark, 0, 3, .55) + place(spark, 5, 10, .38),
    rules: place(paper, 2, 0, .93) + place(sheet, -1, 1, .73) + place(tick, 5, 6, .63),
    lookup: place(sheet, 4, 0, .77) + place(sheet, 0, 5, .7) + place(search, 7, 7, .57),
    property: box(1.5, 1.5, 13, 13, white, gray) + box(1, 1, 14, 2, blue) +
      line('M3 6h1.5M3 9h1.5M3 12h1.5', ink, 1.6) + line('M6 6h6M6 9h6M6 12h6', ink, .7),
    createMacro: sheet + place(paper, 7, 8, .55) + place(spark, 7, 7, .55),
    editMacro: multiple + place(pencil, 6, 6, .65), dependency: sheet + line('M5 12h5m-3-2H4a2 2 0 1 0 0 4h3m1-4h4a2 2 0 1 1 0 4H8', blue, 1.5),
    editRelation: relation + place(pencil, 7, 6, .65), relationReport: paper + place(relation, 3, 5, .65),
    direct: line('M2 2h6v10h6', blue, 1.5) + box(0, 0, 5, 5, gray) + box(10, 10, 5, 5, gray),
    allRelations: relation + place(relation, 2, 5, .66), hide: table + line('M1 14 15 2', gray, 1.5),
    closeDoc: '<rect x="1.5" y="1.5" width="13" height="13" rx="1.5" fill="#e15f40"/>' + line('M5 5l6 6M5 11l6-6', white, 1.6),
    showTable: sheet + box(0, 0, 7, 6, white) + place(plus, 0, 0, .42), selectQuery: place(sheet, 5, 0, .68) + place(sheet, 0, 4, .75),
    makeTable: place(sheet, 0, 0, .93) + place(spark, 0, 0, .48) + place(run, 8, 6, .63),
    append: place(plus, 0, 2, .72) + place(run, 5, 0, 1), update: place(pencil, 0, 2, .82) + place(run, 5, 0, 1),
    crosstab: sheet + box(2, 2, 3, 12, '#bed1e7') + box(2, 2, 12, 2, '#bed1e7') + line('M2 4.5h12m-12 3h12m-12 3h12M5.5 2v12m5-12v12', gray, .6),
    deleteQuery: place(run, -3, 0, 1) + line('M5 8l9 7M6 15l8-7', red, 1.6),
    union: place(circle, 0, 2, .69) + place(circle, 5, 2, .69), globe: circle + line('M1 6.5h14m-14 3h14M8 1a3.5 7 0 1 0 .1 14A3.5 7 0 0 0 8 1', gray, .65),
    returns: place(filter, 0, 0, .77) + place(text('10', 10), 4, 4, .77),
    parameter: multiple + box(8, 8, 8, 8, white) + place(text('?', 15, blue), 7, 7, .58),
    names: sheet + box(1, 1, 14, 6, '#717171') + place(text('XYZ', 7, white), 2, -2, .76),
    theme: box(1.5, 1.5, 13, 13, white, gray) + place(text('Aa', 10, '#415884'), 1, -1, .9) +
      [blue, gold, green, red, '#8d659c'].map((col, i) => box(3+i*2, 11, 2, 2, col)).join(''),
    colors: box(1, 1, 14, 14, '#44546a') + box(8, 1, 7, 7, '#dadada') + box(1, 8, 7, 7, blue) + box(8, 8, 7, 7, '#e2843b'),
    fonts: checkbox + text('A', 11, '#395479'), textbox: box(1.5, 3.5, 13, 9, white, gray) + place(text('ab', 9), 0, 1, .85) + line('M11.5 5v6', ink, .6),
    label: text('Aa', 11, '#757575', 'font-style="italic" font-weight="bold"'),
    button: box(.5, 4.5, 15, 7, '#fcfbfa', gray) + text('xxxx', 5), tabs: line('M1 14V2h5l2 2h7v10ZM7 2h4l2 2', gray, .7),
    list, combo: box(.5, 3.5, 15, 9, white, gray) + line('M10 4v8M2 6h6M2 8h6M2 10h5', gray, .6) + place(down, 7.7, 3, .65),
    checked: checkbox + place(tick, 1, 1, .89), clip: line('M5 8V4a3 3 0 1 1 6 0v8a2 2 0 1 1-4 0V5a1 1 0 1 1 2 0v6', gray, .85),
    logo: place(image, 2, 0, .9) + place(image, 0, 6, .62), title: paper + box(3, 2, 6, 2, gold),
    date: place(sheet, 0, 0, .78) + box(1, 1, 11, 3, '#d77755') + box(7, 7, 8, 8, white) + place(circle + line('M8 3v5h5', blue, 1.6), 6, 6, .62),
    fields: place(sheet, 0, 2, .72) + place(list, 10, 1, .47) + fill('M7 8l4-3v2h4v2h-4v2Z', green),
    group: line('M3 2H1.5v12H3m3-10h8M6 8h8m-8 4h8', blue, 1.4) + line('M8 6h6M8 10h6M8 14h6'),
    chart: box(1, 7, 4, 8, blue) + box(6, 1, 4, 14, gold) + box(11, 4, 4, 11, gray),
    order: rows + line('M11 1q5 2 0 6h4', blue, 1.5), pages: paper + place(text('#', 10, blue), 1, 3, .85),
    print: box(3.5, .5, 9, 6, white, gray) + box(1, 5, 14, 7, gray) + box(3.5, 9.5, 9, 6, white, gray) +
      line('M5 11.5h6m-6 2h6', blue) + box(12, 6, 2, 1, white),
    preview: paper + place(search, 6, 6, .62), zoom: search, size: paper + line('M1 1v14M3 13h10', blue, 1.2),
    margins: paper + line('M4.5 3v10h7V6m-7 0h7', blue, .75), portrait: paper + line('M5 7h6m-6 2h6m-6 2h6m-6 2h4', '#96b8d8'),
    landscape: box(.5, 3.5, 15, 10, white, gray) + line('M2 6h12M2 8h12M2 10h10', '#96b8d8'),
    twoPages: place(paper, -1, 3, .63) + place(paper, 7, 3, .63),
    excel: paper + box(0, 6, 10, 9, '#237346') + place(text('X', 12, white), 0, 5, .63),
    pdf: paper + box(0, 7, 14, 7, '#c44339') + place(text('PDF', 7, white), 0, 3.5, .87),
    mail: box(.5, 3.5, 15, 10, white, gray) + line('M1 4l7 6 7-6', blue),
  };

  const large = {
    sheet: box(1.5, 3.5, 29, 25, white, gray) + box(2, 4, 5, 24, '#b6c9d9') + box(2, 4, 28, 4, blue) +
      line('M2 8.5h28m-28 5h28m-28 5h28m-28 5h28M7.5 8v20m7-20v20m7-20v20', '#a4a4a4') +
      fill('M9 5h4l-2 2zm7 0h4l-2 2zm8 0h4l-2 2z', white),
    key: '<rect x="9" y="2" width="14" height="11" rx="2" fill="#808080"/>' +
      fill('M12 12h8v4l-2 2 2 2-2 2 2 2-4 6h-2l-2-2Z') + fill('M14 6a2 2 0 1 1 4 0a2 2 0 0 1-4 0',white) + line('M15.5 15v12',white),
    selectQuery: box(12.5, 4.5, 18, 18, white, gray) + box(12, 4, 19, 4, blue) + line('M13 11.5h17m-17 4h17m-17 4h17M25.5 8v14') +
      box(.5, 10.5, 19, 18, white, gray) + box(0, 10, 20, 4, blue) + line('M1 17.5h18m-18 4h18m-18 4h18M6.5 14v14m6-14v14', '#aaa'),
    property: box(3.5, 2.5, 24, 26, white, gray) + box(3, 2, 25, 4, blue) +
      line('M7 12h3m-3 5h3m-3 5h3', ink, 2.6) + line('M12 12.5h12m-12 5h12m-12 5h12'),
    run: fill('M13.5 3h5l-1.4 19h-2.2zM14 27a2 2 0 1 1 4 0 2 2 0 0 1-4 0', red),
    form: box(2.5, 3.5, 27, 24, white, gray) + box(2, 3, 28, 4, blue) + line('M5 12.5h7m-7 8h7M14.5 10.5h12v4h-12zM14.5 18.5h12v4h-12z', '#a1a1a1'),
    report: box(5.5, 2.5, 22, 27, white, gray) + box(10, 7, 14, 5, green) + line('M4 5.5h4m-4 4h4m-4 4h4m-4 4h4m-4 4h4m-4 4h4'),
    relationship: line('M12 16h2l6-7M14 16l6 7', ink, 1.25) + [[1,11],[19,3],[19,19]].map(([x,y]) =>
      box(x+.5, y+.5, 11, 10, white, gray) + box(x, y, 12, 3, blue) + line(`M${x+2} ${y+5.5}h8m-8 2h6`, '#b9b9b9')).join(''),
  };

  window.accessIcon = (parent, kind, size = 16) => {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    const big = size >= 24 && Object.hasOwn(large, kind);
    svg.setAttribute('viewBox', big ? '0 0 32 32' : '0 0 16 16');
    svg.setAttribute('class', 'access-icon');
    svg.setAttribute('width', size);
    svg.setAttribute('height', size);
    svg.setAttribute('aria-hidden', 'true');
    svg.dataset.icon = kind;
    // Scene values only select an entry. Markup is entirely local to this file.
    svg.innerHTML = big ? large[kind] : Object.hasOwn(drawings, kind) ? drawings[kind] : paper;
    parent.append(svg);
    return svg;
  };
})();
