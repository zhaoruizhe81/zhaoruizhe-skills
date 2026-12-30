"use strict";

(() => {
  function svg(parent, tag, attrs) {
    const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
    parent.append(node);
    return node;
  }

  // Keep linework and HTML labels in one coordinate system. Only the viewport
  // participates in document sizing, even for very large manual coordinates.
  function canvas(host) {
    const viewport = se(host, 'ssms-graph-viewport');
    const stage = se(viewport, 'ssms-graph-stage');
    const lines = svg(stage, 'svg', {class: 'ssms-graph-lines', width: 1, height: 1});
    const width = viewport.clientWidth;
    let left = 0, top = 0, right = 1, bottom = 1;
    function include(x, y, pad = 0) {
      left = Math.min(left, x - pad);
      top = Math.min(top, y - pad);
      right = Math.max(right, x + pad);
      bottom = Math.max(bottom, y + pad);
    }
    function place(box) {
      box.node.style.left = `${box.x}px`;
      box.node.style.top = `${box.y}px`;
      include(box.x, box.y, 3);
      include(box.x + box.w, box.y + box.h);
    }
    function fit(padding) {
      const height = bottom - top + padding;
      const scale = Math.min(1, width / (right - left + padding), 3000 / height);
      stage.style.transform = `scale(${scale}) translate(${-left}px, ${-top}px)`;
      viewport.style.height = `${Math.ceil(height * scale)}px`;
    }
    return {stage, lines, width, include, place, fit};
  }

  // The row selector and the one-side endpoint use the same yellow key,
  // with its teeth pointing towards the table at the end of a relationship.
  function key(parent, transform) {
    const g = svg(parent, 'g', {transform});
    svg(g, 'path', {d: 'M0 0L2 -1H8A4 4 0 1 1 8 1H7V3H5V1H4V2H2Z',
      fill: '#ffed00', stroke: '#181818', 'stroke-width': 1});
    svg(g, 'circle', {cx: 13, cy: 0, r: 1, fill: '#181818'});
  }

  function tableBox(stage, c, table) {
    const selected = c.selected === table.name;
    const node = se(stage, `diagram-table${selected ? ' selected' : ''}`);
    node.dataset.table = table.name;
    const title = table.name.replace(/^([^.]+)\.([^.]+)$/, '$2 ($1)');
    se(node, 'diagram-title', title);
    const fields = se(se(node, 'diagram-grid'), 'diagram-fields');
    const header = se(fields, 'diagram-header');
    se(header, 'diagram-selector');
    se(header, 'diagram-name', tr(c, '列名', 'Column Name'));
    se(header, 'diagram-type', tr(c, '数据类型', 'Data Type'));
    se(header, 'diagram-null', tr(c, '允许 Null 值', 'Allow Nulls'));
    const rows = new Map();
    for (const column of table.columns) {
      const row = se(fields, `diagram-column${column.foreign ? ' foreign' : ''}`);
      const selector = se(row, 'diagram-selector');
      if (column.primary) {
        const icon = svg(selector, 'svg', {class: 'primary-key', width: 11, height: 14,
          viewBox: '0 0 11 14', 'aria-label': tr(c, '主键', 'Primary Key')});
        key(icon, 'translate(6 13) rotate(-90) scale(.75)');
      }
      se(row, 'diagram-name', column.name);
      se(row, 'diagram-type', column.type);
      const check = se(se(row, 'diagram-null'), column.nullable ? 'checked' : '', null, 'span');
      check.setAttribute('role', 'checkbox');
      check.setAttribute('aria-checked', String(column.nullable));
      rows.set(column.name, row);
    }
    return {node, rows, x: table.x, y: table.y, neighbors: new Set(), ports: []};
  }

  function measure(box) {
    const rect = box.node.getBoundingClientRect();
    box.w = Math.ceil(rect.width);
    box.h = Math.ceil(rect.height);
    if (box.rows) {
      for (const [name, row] of box.rows) {
        const bounds = row.getBoundingClientRect();
        box.rows.set(name, Math.round(bounds.top - rect.top + bounds.height / 2));
      }
    }
  }

  // Reserve explicit positions first. Start at the most connected table and
  // give its neighbors the closest unoccupied cells, preferring side ports.
  function arrangeTables(boxes, width) {
    const placed = boxes.filter(b => b.x != null);
    const free = boxes.filter(b => b.x == null);
    if (!free.length) return;
    const dx = Math.max(...free.map(b => b.w)) + 86;
    const dy = Math.max(...free.map(b => b.h)) + 68;
    const cols = Math.min(free.length === 3 ? 3 : Math.ceil(Math.sqrt(free.length)),
      Math.max(1, Math.floor((width * 1.2 + 46) / dx)));
    const slots = [];
    for (let i = 0; slots.length < free.length; i++) {
      const x = 22 + i % cols * dx, y = 20 + Math.floor(i / cols) * dy;
      if (!placed.some(b => x < b.x + b.w + 44 && x + dx - 42 > b.x &&
        y < b.y + b.h + 34 && y + dy - 34 > b.y)) slots.push({x, y});
    }
    const center = {x: (slots[0].x + slots[slots.length - 1].x) / 2, y: slots[0].y};
    const linked = b => [...b.neighbors].filter(other => other.x != null);
    while (free.length) {
      free.sort((a, b) => linked(b).length - linked(a).length || b.neighbors.size - a.neighbors.size);
      const box = free.shift(), targets = linked(box);
      if (!targets.length && box.neighbors.size > 1) targets.push(center);
      const distance = p => targets.reduce((sum, t) => sum + Math.abs(t.x - p.x) / dx +
        1.2 * Math.abs(t.y - p.y) / dy, 0);
      let best = 0;
      for (let i = 1; i < slots.length; i++) {
        if (distance(slots[i]) < distance(slots[best])) best = i;
      }
      Object.assign(box, slots.splice(best, 1)[0]);
    }
  }

  function ports(box, name, other) {
    const {x, y, w, h} = box;
    const row = box.rows.get(name) ?? Math.round(h / 2);
    // Align vertical connections on slightly different table widths.
    const center = x + w / 2, adjacent = other.x + other.w / 2;
    const mid = Math.round(Math.abs(center - adjacent) < 16 ? (center + adjacent) / 2 : center);
    function port(px, py, dx, dy) {
      const p = {x: px, y: py, dx, dy};
      // A primary key can have several incoming references on the same side.
      for (let i = 0; i < 16; i++) {
        const shift = Math.ceil(i / 2) * (i % 2 ? 16 : -16);
        const u = px + shift * Math.abs(dy), v = py + shift * Math.abs(dx);
        if ((dy && (u < x + 10 || u > x + w - 10)) || (dx && (v < y + 10 || v > y + h - 10))) continue;
        if (box.ports.every(q => Math.abs(q.x - u) + Math.abs(q.y - v) >= 14)) {
          return {...p, x: u, y: v, penalty: Math.abs(shift)};
        }
      }
      return {...p, penalty: 400};
    }
    return [port(x + w, y + row, 1, 0), port(x, y + row, -1, 0),
      port(mid, y + h, 0, 1), port(mid, y, 0, -1)];
  }

  function route(boxes, link, from, to, used) {
    const sources = ports(from, link.column, to), targets = ports(to, link.reference, from);
    const stub = p => ({x: p.x + 23 * p.dx, y: p.y + 23 * p.dy});
    let best, score = Infinity;
    function consider(a, b, points) {
      const path = [a];
      for (const p of points.concat(b)) {
        const last = path.at(-1), prev = path.at(-2);
        if (p.x === last.x && p.y === last.y) continue;
        if (prev && ((prev.x === last.x && last.x === p.x) || (prev.y === last.y && last.y === p.y))) {
          if ((p.x - last.x) * (last.x - prev.x) + (p.y - last.y) * (last.y - prev.y) < 0) return;
          path.pop();
        }
        path.push(p);
      }
      let cost = a.penalty + b.penalty + 22 * path.length + (a.dy || b.dy ? 42 : 0);
      const segments = [];
      for (let i = 1; i < path.length; i++) {
        const p = path[i - 1], q = path[i];
        const x = Math.min(p.x, q.x), y = Math.min(p.y, q.y);
        const r = Math.max(p.x, q.x), d = Math.max(p.y, q.y);
        cost += r - x + d - y;
        if (cost >= score) return;
        if (boxes.some(t => x < t.x + t.w && r > t.x && y < t.y + t.h && d > t.y)) cost += 1e6;
        if (cost >= score) return;
        segments.push({x, y, r, d});
      }
      for (const s of segments) {
        for (const t of used) {
          if (s.r < t.x || s.d < t.y || t.r < s.x || t.d < s.y) continue;
          cost += (s.x === s.r) === (t.x === t.r) ? 180 : 24;
          if (cost >= score) return;
        }
      }
      if (cost < score) {
        score = cost;
        best = {path, segments};
      }
    }
    for (const a of sources) {
      for (const b of targets) {
        if (from === to && a.dx === b.dx && a.dy === b.dy && Math.abs(a.y - b.y) < 14) continue;
        const p = stub(a), q = stub(b);
        const x = Math.round((p.x + q.x) / 2), y = Math.round((p.y + q.y) / 2);
        consider(a, b, [p, {x, y: p.y}, {x, y: q.y}, q]);
        consider(a, b, [p, {x: p.x, y}, {x: q.x, y}, q]);
        consider(a, b, [p, {x: p.x, y: q.y}, q]);
        consider(a, b, [p, {x: q.x, y: p.y}, q]);
      }
    }
    // A staggered manual layout can block the midpoint of every direct route.
    if (score >= 1e6) {
      for (const a of sources) for (const b of targets) {
        const p = stub(a), q = stub(b);
        for (const t of boxes) {
          for (const x of [t.x - 24, t.x + t.w + 24]) consider(a, b, [p, {x, y: p.y}, {x, y: q.y}, q]);
          for (const y of [t.y - 24, t.y + t.h + 24]) consider(a, b, [p, {x: p.x, y}, {x: q.x, y}, q]);
        }
      }
    }
    from.ports.push(best.path[0]);
    to.ports.push(best.path.at(-1));
    used.push(...best.segments);
    return best.path;
  }

  function diagram(host, c) {
    const graph = canvas(host);
    const byName = new Map(c.tables.map(t => [t.name, tableBox(graph.stage, c, t)]));
    const boxes = [...byName.values()];
    boxes.forEach(measure);
    for (const link of c.relations) {
      const a = byName.get(link.from), b = byName.get(link.to);
      a.neighbors.add(b);
      b.neighbors.add(a);
    }
    arrangeTables(boxes, graph.width);
    boxes.forEach(graph.place);
    const used = [];
    for (const link of c.relations) {
      const path = route(boxes, link, byName.get(link.from), byName.get(link.to), used);
      path.forEach(p => graph.include(p.x, p.y, 9));
      const line = svg(graph.lines, 'g', {class: 'relation', fill: 'none'});
      svg(line, 'title', {}).textContent = [link.name, `${link.from}.${link.column} → ${link.to}.${link.reference}`]
        .filter(Boolean).join('\n');
      const d = 'M' + path.map(p => `${p.x} ${p.y}`).join('L');
      svg(line, 'path', {d, stroke: '#898989', 'stroke-width': 4});
      svg(line, 'path', {d, stroke: '#f5f5f5', 'stroke-width': 2});
      const orient = p => `translate(${p.x} ${p.y}) rotate(${Math.atan2(p.dy, p.dx) * 180 / Math.PI})`;
      svg(line, 'path', {class: 'many', transform: orient(path[0]), stroke: '#181818', fill: 'white',
        d: 'M8 0C-1 -11 -1 11 8 0C17 -11 17 11 8 0Z'});
      key(line, orient(path.at(-1)));
    }
    graph.fit(24);
  }

  // SSMS 18 and 19 share the flat Showplan artwork. Draw on a 32-unit grid.
  function operatorIcon(parent, {operator, logical}) {
    const icon = svg(parent, 'svg', {class: 'plan-symbol', viewBox: '0 0 32 32', width: 28, height: 28});
    const ink = '#424242', blue = '#0078d7', purple = '#cc48c4';
    const line = (d, stroke = ink, width = 2) => svg(icon, 'path', {d, stroke, fill: 'none', 'stroke-width': width});
    const solid = (d, fill = ink) => svg(icon, 'path', {d, fill});
    const page = () => line('M3 5H29V27H3Z M3 7H29', ink, 2.4);
    const down = 'M16 11V23M11.5 18.5L16 23L20.5 18.5';
    const kind = operator.toLowerCase().split(' (')[0];
    if (/index (seek|scan)$/.test(kind)) {
      const seek = kind.endsWith('seek'), clustered = kind.startsWith('clustered');
      const tree = svg(icon, 'g', {transform: seek ? 'translate(0 1)' : 'translate(4 0) scale(.85 .92)'});
      svg(tree, 'path', {d: `M16 3V20M${clustered ? 7 : 6} 19V9H${seek ? 20 : 25}${seek ? '' : 'V19'}`,
        stroke: ink, 'stroke-width': 2, fill: 'none'});
      for (const [cx, cy] of [[16, 3], [clustered ? 7 : 6, 19], [16, 19], [25, 19]]) {
        svg(tree, 'circle', {cx, cy, r: 2.2, fill: ink});
      }
      if (clustered) svg(tree, 'path', {d: 'M5 14Q1 19 5 24M27 14Q31 19 27 24',
        stroke: ink, 'stroke-width': 1.8, fill: 'none'});
      line(seek ? 'M23 2V12M23 9L26 12M25 24V29M21 25L25 29L29 25' :
        'M3 2V28H26V23M21 27L26 22L31 27', blue, 2.3);
    } else if (kind.includes('lookup')) {
      line('M10 10V3H23L29 9V29H10V18M23 3V9H29');
      solid('M22 3H23L29 9H22Z');
      line('M2 14H17M13 10L17 14L13 18', blue, 2.6);
    } else if (kind === 'hash match') {
      line('M16 3H29V29H16V20M16 12V3 M19 7H26M19 11H26M19 16H26M19 21H26M19 25H26');
      solid('M2 4H13V9H2Z', blue);
      line('M7 11V16H18M14 12L18 16L14 20', blue, 2.5);
    } else if (kind === 'nested loops') {
      line('M7 8V3H29V29H7V13M3 17L7 13L11 17', blue, 2.3);
      line('M23 19V24H14V8H23V15M19 11L23 15L27 11', purple, 2.3);
    } else if (kind === 'adaptive join') {
      line('M27 3H14V10M21 14V7H29V27H15V24M17 17H27M17 22H27');
      line('M27 7H20V13H5M9 9L5 13L9 17M4 21L10 27M4 27L10 21', blue, 2.4);
    } else if (kind.includes('merge join')) {
      line('M13 25V29H3V14H12M20 14H29V29H20V25');
      line('M5 22H9L16 15L23 22H27M16 15V3M11 8L16 3L21 8', blue, 2.7);
    } else if (kind.includes('sort')) {
      line('M3 3H29V29H3Z M6 16L9.5 7H10.5L14 16M7 13H13M6 18H13L7 25H14');
      line('M21 7V24M17 20L21 24L25 20', blue, 2.3);
    } else if (kind === 'compute scalar') {
      line('M13 26H3V4H29V12M3 7H29M17 13H29V29H17Z');
      line('M19 17H27M20 21H22M24 21H26M20 25H22M24 25H26');
    } else if (kind.includes('aggregate')) {
      line('M3 5H13V29H3ZM5 9H11M5 13H11M5 17H11M5 21H11M5 25H11');
      line('M16 7L20 11L16 15M16 19L20 23L16 27M30 7H24L28 11L24 15H30M30 19H24L28 23L24 27H30');
    } else if (kind === 'filter') {
      solid('M2 4H30L19 17V26L13 29V17Z', '#c1ddf6');
      line('M2 4H30L19 17V26L13 29V17ZM5 7H27', blue, 1.8);
    } else if (kind === 'parallelism') {
      line('M3 16H30M8 11L3 16L8 21', blue, 2.8);
      if (!/distribute/i.test(logical)) line('M29 3L16 16L29 29', blue, 2.8);
      if (/repartition|distribute/i.test(logical)) {
        line('M15 5H10V10M10 5L21 16L10 27V22M10 27H15', blue, 2.4);
      }
    } else if (kind === 'segment' || kind === 'sequence project') {
      const segment = kind === 'segment';
      line('M3 5H14V27H3ZM3 7H14M6 11H11M6 15H11M6 19H11M6 23H11', segment ? blue : ink);
      line('M18 5H29V27H18ZM18 7H29M21 19H26M21 23H26');
      line('M21 11H26M21 15H26', segment ? ink : purple);
      if (!segment) {
        line('M10 15H19M15 11L19 15L15 19', 'white', 5);
        line('M10 15H19M15 11L19 15L15 19', blue);
      }
    } else if (kind === 'sequence') {
      line('M7 5H20L25 10V27H7Z');
      solid('M19 5L25 11H19ZM9 8H13V12H9ZM9 14H13V18H9ZM15 14H19V18H15ZM9 20H13V24H9ZM15 20H19V24H15ZM20 20H23V24H20Z');
    } else if (kind === 'bitmap') {
      for (let y = 6; y < 28; y += 10) {
        for (let x = 6; x < 28; x += 13) {
          const start = x + (y === 16 ? 3 : 0);
          svg(icon, 'circle', {cx: start, cy: y, r: 3, stroke: ink, 'stroke-width': 2, fill: 'none'});
          line(`M${start + (y === 16 ? -6 : 6)} ${y - 4}v8`);
        }
      }
    } else if (kind === 'table-valued function') {
      line('M8 25H3V3H29V11M4 6H28M11 14H29V29H11Z');
      line('M14 26Q17 26 17 21Q17 17 21 18M15 21H20M21 20L26 25M26 20L21 25', ink, 1.5);
    } else if (kind === 'concatenation') {
      line('M7 14H3V3H18V11M22 18H29V29H14V22M14 12V20M10 16H18');
      line('M8 16H20M14 10V22', blue);
    } else if (kind.includes('spool')) {
      line('M7 5H25V27H7ZM7 7H25');
      solid('M12 12a4 2.5 0 1 0 8 0a4 2.5 0 1 0-8 0M14 16H18V20H20V23H12V20H14Z', purple);
    } else if (kind.includes('scan')) {
      if (kind === 'constant scan') {
        line('M13 5H3V27H29V5H19M3 7H13M19 7H29');
        line('M16 2V20', blue);
      } else page();
      line(down, blue, 2.5);
    } else if (kind === 'top' || kind === 'assert') {
      page();
      line('M6 12H22M24 12H26', kind === 'top' ? '#dfa34d' : blue);
      line('M6 16H22M24 16H26M6 20H22M24 20H26M6 24H22M24 24H26');
      if (kind === 'assert') line('M6 20H22', blue);
    } else if (kind.endsWith('insert')) {
      solid('M16 4H30V30H24V22H6V16H8V20H22V14H16V12H24V6H16Z');
      solid('M6 2H10V6H14V10H10V14H6V10H2V6H6Z', '#12b95e');
    } else if (kind.endsWith('delete')) {
      line('M13 13V5H3V29H13V21M3 13H16M3 21H22V16');
      line('M19 3L29 13M19 13L29 3', '#e43b30', 3.5);
    } else if (kind.endsWith('update')) {
      line('M15 5H29V29H15V23M20 13H29M22 21H29');
      solid('M2 6L6 2L9 5L5 9ZM7 11L11 7L19 15L15 19ZM17 21L21 17V21Z', blue);
    } else if (kind === 'select' || kind === 'result') {
      page();
      for (let y = 11; y < 26; y += 4) line(`M6 ${y}h5m2 0h5m2 0h5`);
    } else {
      line('M3 3H29V29H3ZM11 9H21M16 9V23M11 23H21');
    }
  }

  const physicalNames = new Map(Object.entries({
    'Table Scan': '表扫描', 'Index Scan': '索引扫描', 'Index Seek': '索引查找',
    'Clustered Index Scan': '聚集索引扫描', 'Clustered Index Seek': '聚集索引查找',
    'Key Lookup': '键查找', 'RID Lookup': 'RID 查找', 'Nested Loops': '嵌套循环',
    'Merge Join': '合并联接', 'Hash Match': '哈希匹配', 'Compute Scalar': '计算标量',
    'Filter': '筛选器', 'Sort': '排序', 'Stream Aggregate': '流聚合', 'Parallelism': '并行',
    'Concatenation': '串联', 'Table Spool': '表假脱机', 'Index Spool': '索引假脱机',
    'Constant Scan': '常量扫描', 'Table Insert': '表插入', 'Table Update': '表更新', 'Table Delete': '表删除'
  }));

  function planNode(stage, c, op) {
    const selected = c.selected === op.id;
    const node = se(stage, `plan-node${selected ? ' selected' : ''}`);
    node.dataset.id = op.id;
    node.dataset.operator = node.title = op.operator;
    operatorIcon(node, op);
    const caption = se(node, 'plan-caption');
    const label = tr(c, physicalNames.get(op.operator) || op.operator, op.operator);
    se(caption, 'plan-operator', label);
    if (op.logical && op.logical !== label) se(caption, 'plan-logical', `(${op.logical})`);
    if (op.object) se(caption, 'plan-object', op.object);
    if (op.cost != null) se(caption, 'plan-cost', `${tr(c, '开销', 'Cost')}: ${Math.round(op.cost)} %`);
    if (op.rows != null) se(caption, 'plan-rows', `${tr(c, '行数', 'Rows')}: ${op.rows}`);
    if (op.details) se(caption, 'plan-details', op.details);
    return node;
  }

  function arrow(lines, child, columnStart) {
    const {parent, op, index} = child;
    const x = parent.x + parent.w + 2, end = child.x - 2;
    const y = parent.mid + (index ? 5 : parent.op.children.length > 1 ? -5 : 0);
    const bend = columnStart - 30;
    const half = Math.min(5, 0.65 + Math.log10(1 + (op.rows ?? 1)) * .65);
    const point = half + 1.5;
    const stem = index ? `H${bend + half}V${child.mid - half}H${end}v${2 * half}H${bend - half}V${y + half}` :
      `H${end}v${2 * half}`;
    svg(lines, 'path', {class: 'plan-edge', stroke: '#9b9b9b', 'stroke-width': .9, fill: '#e6e6e6',
      d: `M${x} ${y}l${point} ${-point}v1.5${stem}H${x + point}v1.5Z`});
  }

  function statementHeader(host, c) {
    const {sql, cost} = c.plan;
    const statement = se(host, 'plan-statement');
    const query = tr(c, '查询', 'Query') + ` ${c.queryId || 1}:`;
    const batch = tr(c, '(与该批有关的)查询开销', 'Query cost (relative to the batch)');
    se(statement, 'plan-query', cost == null ? query : `${query} ${batch}: ${Math.round(cost)}%`);
    if (!sql) return;
    const wrap = se(statement, 'plan-text');
    const text = se(wrap, 'plan-sql', sql);
    // Very long statements get their own fit so the tree stays legible. Keep
    // the original text in the DOM, including comments, whitespace and tabs.
    if (text.offsetHeight > 960) {
      text.style.whiteSpace = 'normal';
      const scale = Math.min(1, Math.sqrt(960 / text.offsetHeight));
      text.style.width = `${100 / scale}%`;
      const height = text.offsetHeight;
      const fit = Math.min(scale, 960 / height);
      text.style.transform = `scale(${fit})`;
      wrap.style.height = `${Math.ceil(height * fit)}px`;
    }
  }

  function plan(host, c) {
    statementHeader(host, c);
    const graph = canvas(host);
    const nodes = [], widths = [], heights = [];
    // First inputs stay level with their consumer. Each later input begins
    // underneath the preceding subtree, as in the SSMS Showplan viewer.
    let row = 0;
    function visit(op, depth, parent, index) {
      if (index) row++;
      const box = {node: planNode(graph.stage, c, op), op, depth, row, parent, index};
      nodes.push(box);
      op.children.forEach((child, i) => visit(child, depth + 1, box, i));
    }
    visit(c.plan.root, 0, null, 0);
    for (const box of nodes) {
      measure(box);
      widths[box.depth] = Math.max(widths[box.depth] || 0, box.w);
      heights[box.row] = Math.max(heights[box.row] || 0, box.h);
    }
    const starts = (sizes, initial, gap) => sizes.map(size => {
      const start = initial;
      initial += size + gap;
      return start;
    });
    const cols = starts(widths, 6, 54), rows = starts(heights, 7, 28);
    for (const box of nodes) {
      box.x = cols[box.depth] + Math.floor((widths[box.depth] - box.w) / 2);
      box.mid = rows[box.row] + Math.floor(heights[box.row] / 2);
      box.y = box.mid - Math.floor(box.h / 2);
      graph.place(box);
      if (box.parent) arrow(graph.lines, box, cols[box.depth]);
    }
    graph.fit(12);
  }

  window.buildSsmsGraphs = (host, c) => {
    const view = se(host, c.view === 'diagram' ? 'database-diagram' : 'execution-plan');
    view.style.fontSize = `${c.fontSize || 12}px`;
    if (c.view === 'diagram') diagram(view, c);
    else plan(view, c);
  };
})();
