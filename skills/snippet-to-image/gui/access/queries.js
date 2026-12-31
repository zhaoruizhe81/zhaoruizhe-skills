(() => {
  'use strict';

  // Visual references: Microsoft Support (Relationships window, Edit Relationships,
  // parameter prompts) and Quackit (Access 2016 Query Designer and SQL View).
  function svg(parent, tag, attrs) {
    const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, value);
    parent.append(node);
    return node;
  }

  function scrollbars(host, horizontal = true) {
    ae(host, 'aq-track aq-vertical');
    if (horizontal) ae(host, 'aq-track aq-horizontal');
  }

  function check(parent, checked, label) {
    const box = ae(parent, 'aq-check');
    box.setAttribute('role', 'checkbox');
    box.setAttribute('aria-checked', String(!!checked));
    if (checked) accessIcon(box, 'check', 12);
    if (label) ae(parent, 'aq-option-text', label);
  }

  function tableBox(stage, c, table, selected, focus) {
    const node = ae(stage, `relation-table${selected ? ' selected' : ''}`);
    node.dataset.table = table.name;
    ae(node, 'relation-title', table.name);
    if (c.view === 'query') ae(node, 'relation-field all-fields', '*');
    const rows = new Map();
    for (const field of table.fields) {
      const row = ae(node, 'relation-field');
      row.classList.toggle('focused', selected && field.name === focus);
      if (field.key) accessIcon(row, 'key', 13).setAttribute('aria-label', at(c, '主键', 'Primary Key'));
      ae(row, 'relation-field-name', field.name);
      rows.set(field.name, row);
    }
    return {node, rows, x: table.x, y: table.y, links: new Set()};
  }

  function arrange(boxes, width) {
    const placed = [], pending = [];
    let maxWidth = 0, maxHeight = 0;
    for (const box of boxes) {
      box.w = box.node.offsetWidth;
      box.h = box.node.offsetHeight;
      maxWidth = Math.max(maxWidth, box.w);
      maxHeight = Math.max(maxHeight, box.h);
      if (box.x == null || box.y == null) pending.push(box);
      else placed.push(box);
    }
    const stepX = maxWidth + 72, stepY = maxHeight + 54;
    // Compact empty space in wide saved layouts before scaling the lettering.
    // Reserve a channel for the two cardinality marks between adjacent boxes.
    if (placed.length) {
      const left = Math.min(...placed.map(b => b.x));
      const right = Math.max(...placed.map(b => b.x));
      const top = Math.min(...placed.map(b => b.y));
      const bottom = Math.max(...placed.map(b => b.y));
      const room = Math.max(0, width - maxWidth - 60);
      const fitX = Math.min(1, room / Math.max(1, right - left));
      const fitY = Math.min(1, Math.max(450, stepY * placed.length) / Math.max(1, bottom - top));
      const originX = right > room + 30 ? 30 : left;
      const originY = top > 450 ? 16 : top;
      placed.sort((a, b) => a.x - b.x);
      placed.forEach((box, i) => {
        box.x = Math.round(originX + (box.x - left) * fitX);
        box.y = Math.round(originY + (box.y - top) * fitY);
        for (let j = 0; j < i; j++) {
          const b = placed[j];
          if (box.y < b.y + b.h + 12 && box.y + box.h + 12 > b.y)
            box.x = Math.max(box.x, b.x + b.w + 46);
        }
      });
    }
    if (!pending.length) return;
    // Follow related tables along each row, reversing at the edge so that a
    // chain of joins continues in the same column on the next row.
    const cols = Math.max(1, Math.floor((width + 12) / stepX));
    let slot = 0, previous = null;
    while (pending.length) {
      const next = pending.find(b => previous?.links.has(b)) ||
        pending.find(b => b.links.size === 1) || pending[0];
      pending.splice(pending.indexOf(next), 1);
      let x, y;
      do {
        const row = Math.floor(slot / cols), col = slot++ % cols;
        x = 34 + (row % 2 ? cols - col - 1 : col) * stepX;
        y = 16 + row * stepY;
      } while (placed.some(b => x < b.x + b.w + 44 && x + next.w + 44 > b.x &&
        y < b.y + b.h + 32 && y + next.h + 32 > b.y));
      Object.assign(next, {x, y});
      placed.push(next);
      previous = next;
    }
  }

  // Each port stays on its field, including after wrapping a long field name.
  // Try the two sides of each table and prefer a clear channel between them.
  function route(boxes, a, b, start, end, used) {
    let best, cost = Infinity;
    function consider(points) {
      let score = points.length * 10;
      for (let i = 1; i < points.length; i++) {
        const [x, y] = points[i - 1], [u, v] = points[i];
        const l = Math.min(x, u), r = Math.max(x, u), t = Math.min(y, v), d = Math.max(y, v);
        score += r - l + d - t;
        if (score >= cost) return;
        if (boxes.some(k => l < k.x + k.w && r > k.x && t < k.y + k.h && d > k.y)) score += 1e6;
        if (x === u && used.has(x)) score += 90;
      }
      if (score < cost) { cost = score; best = points; }
    }
    for (const dir of [1, -1]) for (const other of [-1, 1]) {
      const x = a.x + (dir > 0 ? a.w : 0), u = b.x + (other > 0 ? b.w : 0);
      const p = x + dir * 23, q = u + other * 23;
      const first = [x, start], last = [u, end];
      if (dir === other || (u - x) * dir >= 36) {
        const mid = dir === other ? (dir > 0 ? Math.max(p, q) : Math.min(p, q)) : Math.round((x + u) / 2);
        for (const lane of [mid, p, q]) {
          if ((lane - x) * dir >= 18 && (lane - u) * other >= 18)
            consider([first, [lane, start], [lane, end], last]);
        }
      }
      // Route a longer join around intervening tables instead of through them.
      for (const y of [Math.min(a.y, b.y) - 15, Math.max(a.y + a.h, b.y + b.h) + 15]) {
        consider([first, [p, start], [p, y], [q, y], [q, end], last]);
      }
    }
    for (let i = 1; i < best.length - 1; i += 2) used.add(best[i][0]);
    return best;
  }

  function drawJoin(lines, boxes, link, used) {
    const {a, b, relation} = link;
    const source = a.rows.get(relation.field), target = b.rows.get(relation.foreign);
    if (!source || !target) return;
    const top = lines.getBoundingClientRect().top;
    const center = row => {
      const rect = row.getBoundingClientRect();
      return Math.round(rect.top - top + rect.height / 2);
    };
    const points = route(boxes, a, b, center(source), center(target), used);
    svg(lines, 'path', {class: 'relation-line', d: `M${points.join(' L')}`});
    if (!relation.integrity) return;
    function end([x, y], [towards], label) {
      const dir = Math.sign(towards - x);
      svg(lines, 'path', {class: 'relation-end', d: `M${x} ${y}h${dir * 16}`});
      svg(lines, 'text', {x: x + dir * 8, y: y - 3, class: 'relation-cardinality'}).textContent = label;
    }
    end(points[0], points[1], '1');
    end(points.at(-1), points.at(-2), relation.oneToOne ? '1' : '∞');
  }

  function diagram(host, c) {
    const map = ae(host, 'relationship-map');
    const stage = ae(map, 'relation-stage');
    const lines = svg(stage, 'svg', {class: 'relation-lines', width: 1, height: 1});
    const active = c.relations[c.relation] || c.relations[0];
    const selected = c.tables.find(t => t.name === (c.selectedTable || c.object)) ||
      c.tables.find(t => t.name === active?.to) || c.tables[0];
    const tables = new Map();
    for (const t of c.tables) {
      const focus = t.name === active?.to ? active.foreign :
        t.name === active?.from ? active.field : t.fields[0]?.name;
      tables.set(t.name, tableBox(stage, c, t, t === selected, focus));
    }
    const links = [];
    for (const relation of c.relations) {
      const a = tables.get(relation.from), b = tables.get(relation.to);
      if (!a || !b) continue;
      a.links.add(b);
      b.links.add(a);
      links.push({a, b, relation});
    }
    const boxes = [...tables.values()], width = map.clientWidth - 17;
    arrange(boxes, width);
    let left = 0, top = 0, right = 1, bottom = 1;
    for (const box of boxes) {
      box.node.style.left = `${box.x}px`;
      box.node.style.top = `${box.y}px`;
      left = Math.min(left, box.x - 30);
      top = Math.min(top, box.y - 16);
      right = Math.max(right, box.x + box.w + 30);
      bottom = Math.max(bottom, box.y + box.h + 24);
    }
    const used = new Set();
    for (const link of links) drawJoin(lines, boxes, link, used);
    const scale = Math.min(1, width / (right - left), 3000 / (bottom - top));
    stage.style.transform = `scale(${scale}) translate(${-left}px, ${-top}px)`;
    map.style.height = `${Math.ceil((bottom - top) * scale) + 17}px`;
    scrollbars(map);
    if (c.panel === 'edit' && active) editRelationship(map, c, active);
  }

  function dialog(parent, className, title) {
    const box = ae(parent, `aq-dialog ${className}`);
    const bar = ae(box, 'aq-caption');
    ae(bar, 'aq-caption-name', title);
    ae(bar, 'aq-help', '?');
    ae(bar, 'aq-close');
    return ae(box, 'aq-dialog-body');
  }

  function buttons(parent, c) {
    const group = ae(parent, 'aq-buttons');
    ae(group, 'aq-button primary', at(c, '确定', 'OK'));
    ae(group, 'aq-button', at(c, '取消', 'Cancel'));
    return group;
  }

  function editRelationship(map, c, r) {
    const body = dialog(map, 'edit-relationship', at(c, '编辑关系', 'Edit Relationships'));
    const settings = ae(body, 'aq-settings');
    const pair = ae(settings, 'aq-table-pair');
    ae(pair, 'aq-label', at(c, '表/查询:', 'Table/Query:'));
    ae(pair, 'aq-label', at(c, '相关表/查询:', 'Related Table/Query:'));
    ae(pair, 'aq-combo', r.from);
    ae(pair, 'aq-combo', r.to);
    const fields = ae(settings, 'aq-field-pair');
    ae(fields, 'aq-combo', r.field);
    ae(fields, 'aq-related', r.foreign);
    for (let i = 0; i < 4; i++) ae(fields, 'aq-blank');
    scrollbars(fields, false);
    const group = ae(settings, 'aq-referential');
    check(ae(group, 'integrity'), r.integrity, at(c, '实施参照完整性', 'Enforce Referential Integrity'));
    group.classList.toggle('disabled', !r.integrity);
    check(ae(group, 'cascade-update'), r.integrity && r.cascadeUpdate,
      at(c, '级联更新相关字段', 'Cascade Update Related Fields'));
    check(ae(group, 'cascade-delete'), r.integrity && r.cascadeDelete,
      at(c, '级联删除相关记录', 'Cascade Delete Related Records'));
    const type = ae(settings, 'aq-relation-type');
    ae(type, 'aq-label', at(c, '关系类型:', 'Relationship Type:'));
    ae(type, 'aq-readonly', r.oneToOne ? at(c, '一对一', 'One-To-One') : at(c, '一对多', 'One-To-Many'));
    const groupButtons = buttons(body, c);
    ae(groupButtons, 'aq-button', at(c, '联接类型...', 'Join Type...'));
    ae(groupButtons, 'aq-button', at(c, '新建...', 'Create New...'));
    const height = body.parentElement.offsetHeight + 54;
    if (height > map.clientHeight) map.style.height = `${height}px`;
  }

  function design(host, c) {
    const root = ae(host, 'query-design');
    diagram(root, c);
    ae(root, 'aq-splitter');
    const grid = ae(root, 'qbe-grid');
    const rows = [['field', '字段', 'Field'], ['table', '表', 'Table']];
    if (c.columns.some(col => col.total)) rows.push(['total', '总计', 'Total']);
    rows.push(['sort', '排序', 'Sort'], ['show', '显示', 'Show'],
      ['criteria', '条件', 'Criteria'], ['or', '或', 'or']);
    // Like the Access viewport, keep complete, readable columns on screen.
    const space = grid.clientWidth - 5 * c.fontSize - 17;
    const visible = Math.max(1, Math.floor(space / (5.5 * c.fontSize)));
    const count = Math.min(visible, Math.max(c.columns.length, Math.ceil(space / 134), 1));
    grid.style.setProperty('--aq-columns', count);
    for (const [key, zh, en] of [['selector', '', ''], ...rows, ...Array(4).fill(['empty', '', ''])]) {
      const row = ae(grid, `qbe-row qbe-${key}`);
      ae(row, 'qbe-label', zh ? at(c, zh, en) + ':' : '');
      for (let i = 0; i < count; i++) {
        const col = c.columns[i];
        const cell = ae(row, 'qbe-cell');
        if (key === 'show') check(cell, col?.show);
        else if (col?.[key]) cell.textContent = col[key];
      }
    }
    scrollbars(grid);
  }

  function parameter(host, c) {
    const stage = ae(host, 'aq-prompt-stage');
    const body = dialog(stage, 'query-parameter', at(c, '输入参数值', 'Enter Parameter Value'));
    ae(body, 'aq-prompt', c.parameter.prompt);
    ae(body, 'aq-value', c.parameter.value);
    buttons(body, c);
  }

  function sql(host, c) {
    const area = ae(host, 'access-sql', null, 'pre');
    area.style.fontSize = `${c.fontSize}px`;
    if (c.selection) {
      // Keep line separators in the text, including original CRLF pairs.
      const lines = c.sql.split(/(?<=\n)|(?<=\r)(?!\n)/);
      const [first, last] = c.selection;
      area.append(lines.slice(0, first - 1).join(''));
      const selected = lines.slice(first - 1, last).join('');
      const mark = ae(area, 'sql-selection', selected, 'span');
      if (!selected.trim()) mark.classList.add('aq-blank-selection');
      area.append(lines.slice(last).join(''));
    } else area.textContent = c.sql;
    scrollbars(area, false);
  }

  window.buildAccessQueries = (host, c) => {
    if (c.view === 'relationships') diagram(host, c);
    else if (c.panel === 'design') design(host, c);
    else if (c.panel === 'parameter') parameter(host, c);
    else if (c.panel === 'sql') sql(host, c);
  };
})();
