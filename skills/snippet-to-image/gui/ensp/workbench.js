"use strict";

// Fixed artwork only. Device names, models and project text are inserted via textContent.
const toolShapes = {
  new: '<path fill="#fff" d="M4 2h9l4 4v12H4z"/><path d="M13 2v5h4M7 10h7M7 13h6"/>',
  sheet: '<path fill="#eff9ff" d="M5 4h14l-4 13H2z"/>',
  open: '<path fill="#ffd669" d="M1 5h7l2 2h9v10H1z"/><path fill="#fff2aa" d="M1 17l3-8h16l-3 8z"/>',
  save: '<path fill="#6faade" d="M3 2h13l2 2v14H3Z"/><path fill="#fff" d="M6 2h9v6H6zM6 11h9v6H6z"/><path stroke="#eb9a35" d="M6 3h8"/>',
  print: '<path fill="#fff" d="M5 2h10v11H5z"/><path fill="#a2c9d9" d="M2 7h16v8H2z"/><path fill="#fff" d="M5 12h10v6H5z"/><path d="M7 14h6M7 16h6"/>',
  undo: '<path fill="#ffde54" stroke="#aa790e" d="M2 9l7-6v4q11-1 8 10-2-7-8-6v4Z"/>',
  pointer: '<path fill="#fff" stroke="#555" d="M5 2l11 10-5 1 3 5-3 1-3-5-3 3z"/>',
  pan: '<path fill="#ffdb9d" stroke="#a67850" d="M6 17l-4-7q-1-3 2-2l2 2V4q1-2 2 0v5-7q1-2 2 0v7-6q1-2 2 0v6-4q2-2 2 0v6l2-2q3-2 2 1l-5 8z"/>',
  remove: '<path stroke="#ca5c50" stroke-width="4" d="M5 5l10 10M5 15L15 5"/><path stroke="#ffa58f" stroke-width="2" d="M5 4l10 10M5 14L15 4"/>',
  erase: '<path fill="#fff" d="M6 2h12v10l-6 6H2V6z"/><path fill="#87aabd" d="M2 7h10v11H2z"/><path stroke="#e65c48" stroke-width="2" d="M12 12l6 6m0-6-6 6"/>',
  note: '<path fill="#fff" d="M2 4h16v10h-7l-4 4v-4H2z"/><path stroke="#4c93c0" stroke-width="2" d="M5 9h1m3 0h1m3 0h1"/>',
  label: '<rect x="3" y="3" width="14" height="14" rx="1" fill="#fff9bb"/><path stroke="#dba85c" stroke-width="3" d="M4 14h12"/>',
  zoom: '<circle cx="8" cy="8" r="6" fill="#eaf8ff"/><path stroke-width="3" d="M13 13l5 5"/><path stroke="#739d19" stroke-width="2" d="M4 8h8"/>',
  fit: '<path fill="#89b4db" d="M1 3h18v14H1z"/><path stroke="#fff" d="M4 8l2-2v8m4-6v1m0 3v1m3-5 2-2v8"/>',
  start: '<path fill="#aada55" stroke="#638e31" d="M4 2l14 8-14 8Z"/><path fill="#dcf893" stroke="none" d="M5 4l9 5H5z"/>',
  stop: '<rect x="4" y="4" width="12" height="12" fill="#ff7b66" stroke="#ae584a"/><path stroke="#ffb4a5" stroke-width="4" d="M5 7h10"/>',
  inspect: '<rect x="2" y="2" width="16" height="16" fill="#9dc2e6"/><circle cx="9" cy="8" r="4" fill="#fff"/><path d="M12 11l4 4" stroke-width="2"/>',
  tree: '<path d="M4 3v12h9M4 6h9" stroke-width="2"/><path fill="#fafafa" d="M10 3h6v6h-6zM10 12h6v6h-6z"/>',
  pane: '<rect x="2" y="3" width="16" height="14" fill="#e9f4ff"/><path d="M8 3v14M2 6h16"/>',
  cli: '<rect x="2" y="3" width="16" height="14" rx="1" fill="#263746"/><path stroke="#fff" d="M5 7l3 3-3 3m5 0h5"/>',
  NE40E: '<path fill="#183558" d="M5 3 9 1l6 2v15l-3 2-7-2z"/><path fill="#80a7c9" d="M5 3l7 2v14l-7-2z"/><path stroke="#d8ecf6" d="M6 6l5 1m-5 1 5 1m-5 1 5 1m-5 1 5 1"/><path stroke="#1a3450" d="M7 14v2m2-2v2"/>',
  NE5000E: '<path fill="#24527e" stroke="#152e51" d="M4 4v12c0 4 12 4 12 0V4z"/><path stroke="#102f53" d="M4 8c0 4 12 4 12 0M4 12c0 4 12 4 12 0"/><ellipse fill="#647f9c" cx="10" cy="4" rx="6" ry="3"/><path stroke="#d5e6f5" d="M6 4h8m-4-2v4m-3-4 6 4m0-4L7 6"/>',
  site: '<path fill="#e14d48" stroke="none" d="M10 15Q2 9 9 2l1 10 2-10q6 6-2 13M8 15Q0 14 2 5zM12 15l6-10q3 9-6 10M3 16h14v2H3z"/>',
  settings: '<circle cx="10" cy="10" r="6" fill="#c9d8da" stroke-width="4" stroke-dasharray="3 2"/><circle cx="10" cy="10" r="3" fill="#fff"/>',
  help: '<circle cx="10" cy="10" r="8" fill="#f5b846"/><path stroke="#fff" stroke-width="2" d="M7 8c0-5 8-4 6 0l-3 3v1m0 2v1"/>',
  cable: '<path fill="black" stroke="none" d="M11 1h7l-9 8 5 3-12 7 7-7-5-3z"/>'
};
toolShapes.redo = `<g transform="translate(20 0) scale(-1 1)">${toolShapes.undo}</g>`;
toolShapes.saveAs = toolShapes.save + '<path stroke="#be7921" stroke-width="3" d="M10 18l8-8"/>';
toolShapes.zoomIn = toolShapes.zoom + '<path stroke="#739d19" stroke-width="2" d="M8 4v8"/>';
for (const key of ['new', 'sheet']) toolShapes[key] += '<circle cx="15" cy="15" r="4" fill="#9bd252"/><path d="M12 15h6m-3-3v6" stroke="#fff"/>';

function tool(key) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 20 20');
  svg.setAttribute('class', `tool-${key}`);
  svg.setAttribute('fill', 'none');
  svg.setAttribute('stroke', '#6b859d');
  svg.setAttribute('stroke-linejoin', 'round');
  svg.innerHTML = toolShapes[key];
  return svg;
}

function toolbar(parent, width) {
  const strip = add(parent, 'toolbar');
  const primary = add(strip, 'tools');
  const keys = ['new', 'sheet', 'open', 'save', 'saveAs', 'print', 'undo', 'redo', 'pointer', 'pan', 'remove',
                'erase', 'note', 'label', 'zoomIn', 'zoom', 'fit', 'start', 'stop', 'inspect', 'tree', 'pane', 'cli'];
  const count = Math.floor((width - 18) / (width <= 850 ? 26 : 31)) - 4;
  const visible = count < keys.length ? [...keys.filter(k => !['start', 'stop', 'cli'].includes(k)).slice(0, count - 3),
                                         'start', 'stop', 'cli'] : keys;
  primary.append(...visible.map(tool));
  add(strip, 'utilities').append(...['note', 'site', 'settings', 'help'].map(tool));
}

function rail(host, direction) {
  const track = add(host, `rail ${direction}`);
  track.append(document.createElement('i'));
}

function palette(host, c) {
  const en = c.locale === 'en-US';
  const bar = add(host, 'palette');
  add(bar, 'palette-head', en ? 'Routers' : '路由器');
  const types = add(bar, 'categories');
  for (const kind of ['router', 'switch', 'ap', 'firewall', 'pc', 'cloud', 'cable']) {
    add(types, kind === 'router' ? 'chosen' : '').append(kind === 'cable' ? tool('cable') : enspIcon(kind, 'blue'));
  }
  add(bar, 'palette-head', 'AR201');
  const models = add(bar, 'models');
  for (const name of ['AR201', 'AR1220', 'AR2220', 'AR2240', 'AR3260', 'Router', 'NE40E', 'NE5000E']) {
    const model = add(models, 'model');
    model.append(name.startsWith('NE') ? tool(name) : enspIcon('router', 'blue'));
    add(model, 'model-name', name);
  }
  rail(models, 'v');
  const info = add(bar, 'hardware-info');
  const caption = document.createElement('b');
  caption.textContent = 'AR201';
  info.append(caption, en ? '1 CON/AUX port,\n8 FE ports,\n1 WAN uplink port,\n1 USB port.' :
    '1个CON/AUX接口，\n固定8个FE接口，\n1个WAN侧Uplink接口，\n1个USB接口。');
}

function buildWorkbench(workspace, c) {
  if (c.frame === 'none') return buildTopology(add(workspace, 'topology'), c);
  if (c.frame === 'workspace') toolbar(workspace, c.width);
  const body = add(workspace, 'workbench');
  if (c.frame === 'workspace') palette(body, c);
  const viewport = add(body, 'canvas-viewport');
  buildTopology(add(viewport, 'topology'), c);
  rail(viewport, 'v');
  rail(viewport, 'h');
  const n = c.devices.length, selected = Number(Boolean(c.selected)), en = c.locale === 'en-US';
  const status = add(workspace, 'status', en ? `Total: ${n}  Selected: ${selected}` : `总数: ${n}  选中: ${selected}`);
  const help = document.createElement('span');
  help.textContent = en ? 'Help and Feedback' : '获取帮助与反馈';
  status.append(help);
}
