"use strict";

(() => {
  function add(parent, name, text) {
    const node = document.createElement('div');
    node.className = name;
    if (text !== undefined) node.textContent = text;
    parent.append(node);
    return node;
  }

  // The two tool strips use 26 px glyphs on a 37 px pitch.
  const lens = '<g fill="none" stroke="currentColor" stroke-width="2.8"><circle cx="9.7" cy="9.7" r="7.6"/><path d="M15.2 15.2l8.6 8.6" stroke-linecap="round"/></g>';
  const undo = '<path d="M4.5 15.8h3.9V9.5a6.5 6.5 0 0 1 13 0H19a4.1 4.1 0 1 0-8.2 0v6.3h4L9.6 24z"/>';
  const sheet = '<path fill="white" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" d="M2 7h10l5 5v12H2zM12 7v5h5"/><path stroke="currentColor" stroke-width="1.5" d="M5 15h9m-9 3h9m-9 3h9"/>';
  const lines = '<path fill="none" stroke="white" stroke-width="1.6" d="M7.8 8.9h10.4M7.8 13.9h10.4M7.8 18.9h5"/>';
  const selection = '<path d="M.5 7V1.5h5M8 1.5h10m2 0h5V7M.5 13v4.5h5m2 0h10" fill="none" stroke="currentColor" stroke-width="2.2"/>';
  const info = '<circle cx="13" cy="13" r="13"/><path stroke="white" stroke-width="1.7" d="M13 8v1.8m0 2V19"/>';
  const shapes = {
    new: '<path d="M5 0h10v7h7v18q0 1-1 1H5q-1 0-1-1V1q0-1 1-1m12 0 5 5h-5z"/>',
    open: '<path d="M1 3h10l2 2h12q1 0 1 1v16q0 1-1 1H1q-1 0-1-1V4q0-1 1-1"/><path d="M3 9h20" stroke="white" stroke-width="1.8"/>',
    save: '<path d="M2.5 1.3H7v7.5h10V1.3h2l5.7 5.8v16.1q0 1.5-1.5 1.5H2.8q-1.5 0-1.5-1.5V2.8q0-1.5 1.2-1.5m10.8 0h2.6v6h-2.6z"/>',
    print: '<path d="M6 0h14v6h4.5Q26 6 26 7.5V19h-5v-4H5v4H0V7.5Q0 6 1.5 6H6zM6 17h14v9H6z"/><circle cx="22.5" cy="10" r=".9" fill="white"/>',
    info,
    profile: '<path d="M0 26v-1.5c0-3 6.8-4.5 6.8-6.5 0-1.2-1.8-3.4-1.8-6.4C5 8.4 6.6 7 9.5 7S14 8.4 14 11.6c0 3-1.8 5.2-1.8 6.4 0 2 6.8 3.5 6.8 6.5V26zM16 1h10v3H16zm-1.5 7H25v3H14.5z"/><circle cx="16" cy="2.5" r="2.5"/><circle cx="23.5" cy="9.5" r="2.5"/>',
    wizard: '<path d="M1 5 12 0l8 22q1 3-2 3H2q-3 0-1-4l2-1L8 5zm15 1 3.8-1.4 5 19.2-2.4.9z"/><path fill="white" d="m10 5 2-1 1 2-2 1zm-1 5 1.1 2.2L12 13l-2 1-1 2-1-2-2-1 2-1zm5 4 2 1-1 2-2-1zM6 18l2 1-1 2-2-1z"/>',
    copy: '<path fill="white" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" d="M8 2.5h10l5.5 5.4V19H8zm10 0V8h5.5M17 11h4m-4 3h4"/>' + sheet,
    paste: '<path d="M4 5q0-3 3-3h3l2-2h4l2 2h3q2.5 0 2.5 3v17q0 2.5-2.5 2.5H4z"/>' + sheet,
    undo,
    redo: `<g transform="translate(26 0) scale(-1 1)">${undo}</g>`,
    inspect: lens,
    zoomIn: lens + '<path stroke="currentColor" stroke-width="2.2" d="M5.6 9.7h8.2M9.7 5.6v8.2"/>',
    resetZoom: lens + '<path fill="none" stroke="currentColor" stroke-width="1.7" d="M7.8 14V6.8h2.4c3.2 0 3.2 3.6-.1 3.6H8m2 0 3 3.6"/>',
    zoomOut: lens + '<path stroke="currentColor" stroke-width="2.2" d="M5.6 9.7h8.2"/>',
    window: '<rect y="4.3" width="26" height="17.4" rx="1.5"/><path fill="white" d="M2.7 8.5h20.6v10.4H2.7zM22 6h1v1h-1z"/>',
    list: '<rect y="1.5" width="26" height="23" rx="1.4"/><path fill="white" d="M3 6.4h20v15H3zM22 3h1v1h-1z"/><path d="M7 9.5h2m1 0h9M7 14h2m1 0h9M7 18h2m1 0h9" stroke="currentColor" stroke-width="2"/>',
    document: '<rect x="4" width="18" height="26" rx="1.2"/>' + lines,
    rack: '<path d="M0 3h26v9H0zm5 10.5h20V19l-4.4 3.6V18H.5zM.5 19h19v3.6H.5z"/><path fill="white" d="M1.8 4.5h17.5v3.2H1.8zM21 5h3v1h-3zM2 9h1v1H2zm3 0h1v1H5zm3 0h1v1H8zM5 19h.5v4H5zm5 0h.5v4H10zm5 0h.5v4H15z"/>',
    cluster: '<path fill-rule="evenodd" d="M.5.5h25v25H.5zM3 6.4V23h20V6.4zM7 20.5a4 4 0 0 1-.4-8 3.7 3.7 0 0 1 4-2 5 5 0 0 1 9.4 2.1 4.1 4.1 0 0 1-1 7.9z"/><g fill="none" stroke="white" stroke-width=".6"><ellipse cx="15" cy="13" rx="3.2" ry="1.5"/><ellipse cx="10.3" cy="17" rx="3.2" ry="1.5"/></g>',
    help: '<path d="M8.7 8C8.7 2 17.5 2 17.5 7.6c0 4-4.5 3.6-4.5 8.2" stroke="currentColor" stroke-linecap="round" stroke-width="4" fill="none"/><circle cx="13" cy="22" r="2"/>',
    select: selection + '<path d="M18 11l8 2.5-3.5 1.7 3.4 4.3-1.2 1-3.5-4.3L18 19z"/>',
    remove: '<path d="M0 13 9 4h16q1 0 1 1v16q0 1-1 1H9z"/><path d="m13 9 8 8m0-8-8 8" stroke="white" stroke-width="1.8"/>',
    resize: selection + '<path d="m16 10 6 .8-2.3 2.1 4 4 2-2 .3 7.5-6.4-1 2.5-2.4-4-4-2.1 2z"/>',
    note: '<path d="M4 0h3v2h2V0h8v2h2V0h3v25l-1 1H5l-1-1z"/>' + lines,
    line: '<path stroke="currentColor" stroke-width="4" d="M5.6 20.5 20.7 5.5"/>',
    rectangle: '<rect x="2" y="6" width="22" height="13.3" rx="1.2"/>',
    ellipse: '<ellipse cx="13" cy="13" rx="10.8" ry="6"/>',
    freeform: '<path d="M10 7a6.7 6.7 0 1 1 9 6c-1 8-8 14-14 11C-1 21 2 9 10 7"/>',
    simple: '<path d="M1 4h24q1 0 1 1v16l-1 1h-3v4h-4v-4H1l-1-1V5z"/><path d="m4 8.4 9 5 9-5" stroke="white" stroke-width="1.8" fill="none"/>',
    complex: '<path fill-rule="evenodd" d="M0 8 13 0l13 8v18H0zm2.2.7L13 15l10.8-6.3L13 3z"/>',

    logical: '<path d="m4 15 9-11 8.7 14.5" opacity=".48" stroke="currentColor" stroke-width=".9" fill="none"/><ellipse cx="4" cy="15" rx="3.6" ry="3"/><ellipse cx="13" cy="4" rx="3.6" ry="3"/><ellipse cx="21.7" cy="18.5" rx="3.6" ry="3"/>',
    physical: '<path d="M4.5 1.5h17v23h-17zM5 5h16M5 12h16M5 18h16M5 21h16" opacity=".65" stroke="currentColor" stroke-width=".8" fill="none"/>',
    back: '<path d="M0 9 9.5 2v5.3h7.2C29 7.3 29 23.6 17 23.6v-3.1c8.3 0 8.3-10.1-.3-10.1H9.5v5.2z"/>',
    addCloud: '<path d="M4.3 17.5a4.6 4.6 0 0 1-.3-9 5.6 5.6 0 0 1 6.1-5.1 6.9 6.9 0 0 1 12.5 3.8 5.5 5.5 0 0 1-2.1 10.3zM18 15h3.5v11H18zM14 19h11.5v3.5H14z"/>',
    pan: '<path d="M8.5 6 13 0l4.5 6zm0 14h9L13 26zM6 9v8l-6-4zm14 0 6 4-6 4z"/><circle cx="13" cy="13" r="1.7"/>',
    picture: '<path d="m.5 23 7.7-13 5.1 7 3.7-5 8.5 11z"/><circle cx="20.5" cy="7" r="3.6"/>',
    clock: '<g stroke="currentColor" fill="none"><g stroke-width="1.8"><circle cx="8.5" cy="17.7" r="7.6"/><ellipse cx="8.5" cy="17.7" rx="3.2" ry="7.6"/><path d="M1.5 15.5h14m-14 4.3h14"/></g><path d="M13 3.2h13M13 10h13" stroke-width="2.6"/></g><circle cx="16.5" cy="3.2" r="2.4"/><circle cx="23" cy="10" r="2.4"/>',
    restart: '<path d="M7 5 13 0v4C28.5 5 28 26 13 26A11.5 11.5 0 0 1 5.7 5.7l1.8 2.2A8.7 8.7 0 1 0 13 6.7v3z"/><circle cx="13" cy="14.8" r="1.6"/>',
    fast: '<path d="M2 4.6 12 11V4.6L24.5 13 12 21.4V15L2 21.4z"/>',
    realtime: '<circle cx="13" cy="13" r="13"/><path stroke="#017cad" d="M13 6.5V14l3 3" stroke-width="1.6" fill="none"/>',
    simulation: '<path d="M4 18A9.5 9.5 0 0 1 9 4V1h7v3a9.6 9.6 0 0 1 5 14h5v6h-6v-4h-1v4h-6v-4h-1v4H6v-4H5v4H0v-6z"/><path stroke="#0d274d" stroke-width="3" d="M7 12h12"/>',

    board: '<path fill="#48899c" d="M1 4h23v17H1z"/><path d="M1 4h23v1H1zM3 6h7v3H3zm9 1h2v2h-2zM16 6h6v4h-6zM8 12h5v4H8zm-6 6h7v1H2zm10 0h4v1h-4zM21 12h4v2h-4zM2 11h3v2H2z" fill="#28373e"/><path fill="none" stroke="#8cb5bd" stroke-width=".7" d="M2 5v5h9V5m2 0v6h10m-8-6v5h9M2 16h4v-4h1v4l2 1h10v-5h-4v8M3 14h2m12 0v2m3 1h3v2h-3z"/><path stroke="#bf8669" d="M3 7h2m0 3h2m-1 4h2m8-6h3M2 18h1"/>',
    cabinet: '<path fill="#90bacb" d="M2 6 5 3h19v17L21 23H2z"/><path fill="#5298ae" d="M2 6h19v17H2z"/><path fill="#006c86" d="m21 6 3-3v17l-3 3z"/><path fill="none" stroke="#97c2d1" stroke-width=".65" d="M3.5 7.5H14v14H3.5zM6 9v12m2-12v12m2-12v12m2-12v12"/>',
    wireless: '<path fill="#90bacb" d="M1 7 4 5h21v13l-3 3H1z"/><path fill="#5298ae" d="M1 7h21v14H1z"/><path fill="#006c86" d="m22 7 3-2v13l-3 3z"/><path stroke="white" stroke-width="1.45" fill="none" d="M5.5 10q-2.4 4 0 8M9 12q-1.5 2 0 4m6-4q1.5 2 0 4m3-6q2 4 0 8"/><circle cx="12" cy="14" r="1.3" fill="white"/>',
    fire: '<path d="M1 11h14V5l10 9-10 8v-6H1z"/>',
    edit: '<path d="m3 18 14-14 5 5-14 14-6 1zM18 3l3-3 5 5-3 3z"/><path d="m4 19 3 3-4 1z" fill="white"/>',
    delete: '<path stroke="currentColor" stroke-width="4" d="m4 4 18 18M22 4 4 22"/>'
  };

  function glyph(name) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 26 26');
    svg.setAttribute('fill', 'currentColor');
    // Only the fixed drawings above and below are SVG markup. All labels use textContent.
    svg.innerHTML = shapes[name];
    return svg;
  }

  function tools(workspace, zh) {
    const menu = add(workspace, 'menubar pt-menu');
    const items = zh ? ['文件', '编辑', '选项', '视图', '工具', '扩展', '窗口', '帮助'] :
      ['File', 'Edit', 'Options', 'View', 'Tools', 'Extensions', 'Window', 'Help'];
    for (const item of items) add(menu, 'pt-menu-item', item);

    const toolbar = add(workspace, 'toolbar pt-tools');
    function row(groups) {
      const strip = add(toolbar, 'pt-strip');
      for (const group of groups) {
        const block = add(strip, 'pt-tool-group');
        block.append(...group.map(glyph));
      }
      return strip;
    }
    row([
      ['new', 'open', 'save', 'print', 'info', 'profile', 'wizard'],
      ['copy', 'paste', 'undo', 'redo'],
      ['zoomIn', 'resetZoom', 'zoomOut', 'window', 'list'],
      ['document', 'rack', 'cluster']
    ]).append(glyph('help'));
    row([
      ['select', 'inspect', 'remove', 'resize'],
      ['note', 'line', 'rectangle', 'ellipse', 'freeform'],
      ['simple', 'complex']
    ]);
  }

  function key(parent, icon, label, state = '') {
    const button = add(parent, `pt-key pt-key-${icon} ${state}`);
    button.append(glyph(icon));
    if (label) add(button, 'pt-key-label', label);
  }

  function logicalBar(workspace, zh, time) {
    const bar = add(workspace, 'logical-bar pt-navy');
    key(bar, 'logical', zh ? '逻辑' : 'Logical', 'pt-on');
    key(bar, 'physical', zh ? '物理' : 'Physical');
    add(bar, 'pt-coordinates', 'x:, y:');
    add(bar, 'pt-root', zh ? '根' : 'Root');
    key(bar, 'back', '', 'pt-dim');
    key(bar, 'addCloud');
    key(bar, 'pan', '', 'pt-dim');
    key(bar, 'picture');
    key(bar, 'clock', time, 'pt-on');
  }

  function modeBar(workspace, zh, elapsed) {
    const bar = add(workspace, 'mode-bar pt-navy');
    add(bar, 'pt-elapsed', (zh ? '时间: ' : 'Time: ') + elapsed);
    key(bar, 'restart');
    key(bar, 'fast');
    key(bar, 'realtime', zh ? '实时' : 'Realtime', 'pt-on');
    key(bar, 'simulation', zh ? '仿真' : 'Simulation');
  }

  function canvas(workspace, c) {
    const viewport = add(workspace, 'pt-viewport');
    const host = add(viewport, 'topology');
    const vertical = add(viewport, 'pt-rail pt-vertical');
    const horizontal = add(viewport, 'pt-rail pt-horizontal');
    window.buildPtTopology(host, c);
    // The scroll thumbs reflect the final visible fraction of the 4000 px sheet.
    for (const [rail, length] of [[vertical, host.clientHeight], [horizontal, host.clientWidth]]) {
      const size = Math.floor((length - 36) * Math.min(1, length / 4000));
      rail.style.setProperty('--pt-thumb', `${Math.max(24, size)}px`);
    }
  }

  function categories(parent, zh) {
    const palette = add(parent, 'palette');
    const types = add(palette, 'pt-types');
    add(types, 'pt-kind pt-network').append(...['router', 'server', 'switch'].map(k => window.ptIcon(k)));
    add(types, 'pt-kind pt-endpoints').append(...['server', 'pc', 'phone'].map(k => window.ptIcon(k)));
    add(types, 'pt-kind').append(glyph('board'));
    add(types, 'pt-kind pt-cables');
    add(types, 'pt-kind pt-folder');
    add(types, 'pt-kind').append(window.ptIcon('cloud'));
    add(types, 'pt-kind pt-folder');
    const search = add(palette, 'pt-device-search');
    search.append(glyph('inspect'));
    add(search, 'pt-search-box', zh ? '搜索设备' : 'Search for device');
    const families = add(palette, 'pt-families');
    for (const kind of ['router', 'switch', 'cabinet', 'wireless', 'firewall', 'cloud']) {
      add(families, 'pt-kind').append(shapes[kind] ? glyph(kind) : window.ptIcon(kind));
    }
  }

  function models(parent, zh) {
    const models = add(parent, 'models');
    const rack = add(models, 'pt-model-rack');
    for (const name of ['PT8200', '4331', '4321', 'IR8340', '1941', '2901', '2911', '819IOX', '819HGW']) {
      const model = add(rack, 'pt-model');
      model.append(window.ptIcon('router'));
      add(model, 'pt-model-number', name);
    }
    add(rack, 'pt-rail pt-horizontal');
    const hint = add(models, 'pt-model-hint', zh ? '（选择设备' : '(Select a Device');
    const extra = document.createElement('span');
    extra.textContent = zh ? '并拖放至工作区' : ' to Drag and Drop to the Workspace';
    hint.append(extra, zh ? '）' : ')');
  }

  function scenario(parent, zh) {
    const panel = add(parent, 'pt-scenario');
    const row = add(panel, 'pt-scenario-row');
    add(row, 'pt-info').append(glyph('info'));
    add(row, 'pt-scenario-choice', zh ? '场景 0' : 'Scenario 0');
    add(panel, 'pt-scenario-new', zh ? '新建' : 'New');
    add(panel, 'pt-scenario-delete', zh ? '删除' : 'Delete');
    add(panel, 'pt-scenario-toggle', zh ? '切换 PDU 列表窗口' : 'Toggle PDU List Window');
  }

  const statuses = new Map([['Successful', '成功'], ['Failed', '失败'], ['In Progress', '进行中']]);

  function pduList(parent, zh, pdus) {
    const table = add(parent, 'pdu-list');
    const header = add(table, 'pt-pdu-row pt-pdu-head');
    const labels = zh ? ['发送', '上次状态', '源', '目的地', '类型', '颜色', '时间(秒)', '周期性', '编号', '编辑', '删除'] :
      ['Fire', 'Last Status', 'Source', 'Destination', 'Type', 'Color', 'Time(sec)', 'Periodic', 'Num', 'Edit', 'Delete'];
    for (const label of labels) add(header, 'pt-pdu-cell', label);
    pdus.forEach((pdu, index) => {
      const row = add(table, 'pt-pdu-row');
      add(row, 'pt-pdu-cell').append(glyph('fire'));
      add(row, 'pt-pdu-cell', zh ? statuses.get(pdu.status) ?? pdu.status : pdu.status);
      add(row, 'pt-pdu-cell', pdu.source);
      add(row, 'pt-pdu-cell', pdu.destination);
      add(row, 'pt-pdu-cell', pdu.type);
      add(add(row, 'pt-pdu-cell'), 'pt-swatch').style.backgroundColor = pdu.color;
      add(row, 'pt-pdu-cell', pdu.time);
      add(row, 'pt-pdu-cell', pdu.periodic ? (zh ? '是' : 'Y') : (zh ? '否' : 'N'));
      add(row, 'pt-pdu-cell', index);
      add(row, 'pt-pdu-cell').append(glyph('edit'));
      add(row, 'pt-pdu-cell').append(glyph('delete'));
    });
  }

  function dock(workspace, zh, pdus = []) {
    const panel = add(workspace, 'pt-dock');
    categories(panel, zh);
    models(panel, zh);
    add(panel, 'pt-splitter');
    scenario(panel, zh);
    pduList(panel, zh, pdus);
  }

  window.buildPtWorkbench = (workspace, c) => {
    const zh = c.locale === 'zh-CN';
    if (c.frame === 'none') return window.buildPtTopology(add(workspace, 'topology'), c);
    if (c.frame === 'workspace') tools(workspace, zh);
    logicalBar(workspace, zh, c.time);
    canvas(workspace, c);
    modeBar(workspace, zh, c.elapsed);
    if (c.frame === 'workspace') dock(workspace, zh, c.pdus);
  };
})();
