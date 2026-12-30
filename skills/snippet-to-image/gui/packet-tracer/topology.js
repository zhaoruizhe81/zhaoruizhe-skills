"use strict";

(() => {
  const maxHeight = 2400;
  const padding = 12;

  function draw(parent, tag, attrs = {}) {
    const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
    parent.append(node);
    return node;
  }

  function text(parent, type, value, y = 0) {
    const node = draw(parent, 'text', {class: type, y});
    String(value ?? '').split(/\r\n?|\n/).forEach((line, index) => {
      draw(node, 'tspan', {x: 0, dy: index ? '1.2em' : 0}).textContent = line;
    });
    return node;
  }

  // Compress empty cable runs before scaling the lettering. Keep room for both
  // endpoint triangles on short runs, then fit the measured drawing as a whole.
  function layout(width, c) {
    const points = c.devices.concat(c.notes || []);
    const xs = points.map(p => p.x), ys = points.map(p => p.y);
    const left = Math.min(...xs), top = Math.min(...ys);
    const fit = Math.min((width - 84) / Math.max(1, Math.max(...xs) - left),
      (maxHeight - 110) / Math.max(1, Math.max(...ys) - top));
    // Labels and triangles stay upright, so a diagonal needs the same clearance
    // on its longer axis as a horizontal or vertical run.
    const span = (a, b) => Math.max(Math.abs(b.x - a.x), Math.abs(b.y - a.y));
    let minimum = 0;
    const positions = new Map();
    for (const device of c.devices) {
      for (const other of positions.values()) {
        const distance = span(device, other);
        if (distance) minimum = Math.max(minimum, 60 / distance);
      }
      positions.set(device.id, device);
    }
    for (const link of c.links || []) {
      const a = positions.get(link.source), b = positions.get(link.target);
      if (!a || !b) continue;
      const distance = span(a, b);
      if (distance) minimum = Math.max(minimum, 94 / distance);
    }
    const spread = Math.max(Math.min(1, fit), minimum);
    return {
      point: p => ({x: (p.x - left) * spread, y: (p.y - top) * spread}),
      fontSize: (c.fontSize || 11) * Math.min(1.3, Math.max(1, spread / fit))
    };
  }

  function overlaps(box, other, gap = 2) {
    return Math.abs(box.x - other.x) < box.w + other.w + gap &&
      Math.abs(box.y - other.y) < box.h + other.h + gap;
  }

  function crosses({a, b}, {x, y, w, h}) {
    const dx = b.x - a.x, dy = b.y - a.y;
    return Math.abs(x - (a.x + b.x) / 2) < w + 2 + Math.abs(dx) / 2 &&
      Math.abs(y - (a.y + b.y) / 2) < h + 2 + Math.abs(dy) / 2 &&
      Math.abs((x - a.x) * dy - (y - a.y) * dx) < (w + 2) * Math.abs(dy) + (h + 2) * Math.abs(dx);
  }

  // Both directions share one perpendicular, even for B -> A following A -> B.
  function connections(devices, links) {
    const pairs = new Map(), edges = [];
    for (const link of links) {
      const a = devices.get(link.source), b = devices.get(link.target);
      if (!a || !b) continue;
      const key = JSON.stringify([link.source, link.target].sort());
      if (!pairs.has(key)) pairs.set(key, []);
      const edge = {a, b, link};
      pairs.get(key).push(edge);
      edges.push(edge);
    }
    for (const pair of pairs.values()) {
      const {a, b} = pair[0];
      const length = Math.hypot(b.x - a.x, b.y - a.y) || 1;
      const dx = (b.x - a.x) / length, dy = (b.y - a.y) / length;
      pair.forEach((edge, i) => {
        const shift = (i - (pair.length - 1) / 2) * 18;
        const offset = p => ({x: p.x - dy * shift, y: p.y + dx * shift});
        const start = offset(edge.a), end = offset(edge.b);
        const points = [start];
        if (edge.link.medium === 'serial') {
          const elbow = sign => ({x: (start.x + end.x) / 2 + sign * (2 * dx - 6 * dy),
            y: (start.y + end.y) / 2 + sign * (2 * dy + 6 * dx)});
          points.push(elbow(1), elbow(-1));
        }
        points.push(end);
        // Outer lanes converge under the icon instead of ending in mid-air.
        edge.inset = 0;
        if (Math.abs(shift) > 10) {
          edge.inset = Math.min(26, length / 5);
          const inset = edge.a === a ? edge.inset : -edge.inset;
          start.x += dx * inset;
          start.y += dy * inset;
          end.x -= dx * inset;
          end.y -= dy * inset;
          points.unshift(edge.a);
          points.push(edge.b);
        }
        edge.points = points;
        edge.length = length;
      });
    }
    return edges;
  }

  function cable(parent, edge, segments) {
    const {link, points} = edge;
    const group = draw(parent, 'g', {class: 'link', 'data-source': link.source, 'data-target': link.target,
      'data-medium': link.medium || 'straight'});
    if (points.length === 2) {
      const [a, b] = points;
      draw(group, 'line', {class: 'wire', x1: a.x, y1: a.y, x2: b.x, y2: b.y});
    } else {
      draw(group, 'path', {class: 'wire', d: 'M' + points.map(p => `${p.x} ${p.y}`).join('L')});
    }
    for (let i = 1; i < points.length; i++) segments.push({edge, a: points[i - 1], b: points[i]});
    edge.group = group;
  }

  function endpoint(edge, source, occupied, segments) {
    const points = source ? edge.points : [...edge.points].reverse();
    const device = source ? edge.a : edge.b;
    const [a, b] = edge.inset ? points.slice(1) : points;
    const length = Math.hypot(b.x - a.x, b.y - a.y) || 1;
    const dx = (b.x - a.x) / length, dy = (b.y - a.y) / length;
    const gap = 8 / (Math.max(Math.abs(dx), Math.abs(dy)) || 1);
    const limit = Math.min(edge.length / 2 - edge.inset - gap, length, 165);
    const inset = Math.min(limit, Math.max(37, Math.max(device.w, device.h) + 12) - edge.inset);
    let best, fallback;
    for (let distance = inset; distance <= limit; distance += 4) {
      const point = {x: a.x + dx * distance, y: a.y + dy * distance, w: 7, h: 7, dx, dy,
        travel: limit - distance, edge};
      best ||= point;
      if (occupied.some(box => overlaps(box, point, 1))) continue;
      fallback ||= point;
      if (!segments.some(line => line.edge !== edge && crosses(line, point))) {
        best = point;
        fallback = null;
        break;
      }
    }
    const marker = fallback || best;
    const status = source ? edge.link.sourceStatus : edge.link.targetStatus;
    const {x, y} = marker;
    marker.node = draw(edge.group, 'polygon', {class: 'link-marker', 'data-status': status || 'unknown',
      points: `${x},${y - 7} ${x - 7},${y + 7} ${x + 7},${y + 7}`});
    occupied.push(marker);
    return marker;
  }

  function* candidates(item, w, h) {
    const {x, y, dx, dy} = item.anchor;
    if (item.port) {
      // Try both sides of the same cable before walking towards its midpoint.
      const side = Math.abs(dx) >= Math.abs(dy) ? -Math.sign(dx) || 1 : -Math.sign(dy);
      const extent = Math.abs(dy) * w + Math.abs(dx) * h;
      for (const gap of [10, 4, 16, 24, 32]) {
        for (const travel of [0, 8, 16, 24, 32, -9, 44, 56, 68, 80, 92]) {
          if (travel > item.anchor.travel + 12) continue;
          for (const sign of [side, -side]) {
            const offset = sign * (extent + gap);
            yield [x + dx * travel - dy * offset, y + dy * travel + dx * offset];
          }
        }
      }
    } else if (item.note) {
      yield [x + w, y + h];
      yield [x + w, y - h];
      yield [x - w, y + h];
    } else {
      const across = item.anchor.w + w + 5, below = item.anchor.h + h + 1;
      yield [x, y + below];
      yield [x, y - below];
      for (const sign of [1, -1]) {
        yield [x + sign * across, y];
        yield [x + sign * across, y + below];
        yield [x + sign * across, y - below];
      }
    }
  }

  // Keep the port in its half of the run and on the near side of adjacent wires.
  function separated({a, b}, marker, box) {
    function side(p, q, r) {
      return (q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x);
    }
    return side(a, b, marker) * side(a, b, box) < -1e-6 &&
      side(marker, box, a) * side(marker, box, b) < 0;
  }

  function place(item, occupied, segments) {
    const {bounds} = item;
    const w = Math.ceil(bounds.width / 2), h = Math.ceil(bounds.height / 2);
    const {x, y, dx, dy, travel, edge} = item.anchor;
    let first, clear, nearby;
    function usable(box) {
      if (item.port && (box.x - x) * dx + (box.y - y) * dy > travel + 12) return false;
      if (occupied.some(other => overlaps(box, other, other === item.anchor ? .9 : 2))) return false;
      clear ||= box;
      if (segments.some(line => crosses(line, box))) return false;
      nearby ||= box;
      return !item.port || !segments.some(line => line.edge !== edge && separated(line, item.anchor, box));
    }
    for (const [x, y] of candidates(item, w, h)) {
      const box = {x, y, w, h};
      first ||= box;
      if (usable(box)) return box;
    }
    // Search around the endpoint when no perpendicular offset fits the wedge.
    for (let radius = 16; radius <= 96; radius += 8) {
      for (let step = -radius; step < radius; step += 8) {
        for (const [u, v] of [[step, radius], [-step, -radius], [radius, -step], [-radius, step]]) {
          const box = {x: x + u, y: y + v, w, h};
          if (usable(box)) return box;
        }
      }
      if (nearby && radius >= 40) return nearby;
    }
    if (clear) return clear;
    // A very dense group may have no clear space right next to the anchor.
    // Jump to the next free row instead of shifting later labels over earlier ones.
    const column = occupied.filter(box => Math.abs(box.x - first.x) < box.w + w + 2);
    function freeRow(sign) {
      let y = first.y;
      for (const box of column.sort((a, b) => sign * (a.y - b.y) + b.h - a.h)) {
        if (Math.abs(y - box.y) < h + box.h + 2) y = box.y + sign * (h + box.h + 2);
      }
      return y;
    }
    const up = freeRow(-1), down = freeRow(1);
    return {...first, y: first.y - up < down - first.y ? up : down};
  }

  function alignMarker(marker, box, occupied, segments) {
    const {x, y, dx, dy} = marker;
    const travel = Math.min(marker.travel, (box.x - x) * dx + (box.y - y) * dy);
    for (let step = travel; step > 18; step -= 5) {
      const next = {...marker, x: x + dx * step, y: y + dy * step};
      if (occupied.some(other => other !== marker && overlaps(next, other))) continue;
      if (segments.some(line => line.edge !== marker.edge && crosses(line, next))) continue;
      marker.node.setAttribute('transform', `translate(${dx * step} ${dy * step})`);
      marker.x = next.x;
      marker.y = next.y;
      break;
    }
  }

  function fit(svg, width) {
    const box = svg.getBBox();
    const span = Math.ceil(box.width) + 2 * padding;
    const height = Math.ceil(box.height) + 2 * padding;
    const scale = Math.min(1, width / span, maxHeight / height);
    const viewWidth = width / scale;
    const left = Math.round(box.x + (box.width - viewWidth) / 2);
    svg.setAttribute('viewBox', `${left} ${Math.floor(box.y) - padding} ${viewWidth} ${height}`);
    svg.setAttribute('height', Math.min(maxHeight, Math.ceil(height * scale)));
  }

  window.buildPtTopology = (host, c) => {
    host.replaceChildren();
    host.classList.add('topology');
    const width = host.clientWidth || c.width || 460;
    const svg = draw(host, 'svg', {class: 'topology-canvas', width: '100%', height: 1});
    const {point, fontSize} = layout(width, c);
    svg.style.fontSize = `${fontSize}px`;
    if (c.font) svg.style.fontFamily = `${JSON.stringify(c.font)}, Arial, sans-serif`;
    const cables = draw(svg, 'g'), nodes = draw(svg, 'g'), labels = draw(svg, 'g');
    const devices = new Map(), occupied = [], segments = [], captions = [];

    for (const device of c.devices) {
      const {id, kind} = device;
      const {x, y} = point(device);
      const selected = c.selected === id;
      const group = draw(nodes, 'g', {class: selected ? 'device selected' : 'device',
        'data-id': id, 'data-kind': kind});
      const icon = window.ptIcon(kind);
      const w = icon.viewBox.baseVal.width / 2, h = icon.viewBox.baseVal.height / 2;
      icon.setAttribute('x', x - w);
      icon.setAttribute('y', y - h);
      group.append(icon);
      if (selected) draw(group, 'rect', {class: 'selection', x: x - w - 3, y: y - h - 3,
        width: w * 2 + 6, height: h * 2 + 6});
      const anchor = {x, y, w: w + (selected ? 3 : 0), h: h + (selected ? 3 : 0)};
      devices.set(id, anchor);
      occupied.push(anchor);
      const node = draw(group, 'g', {class: 'device-caption'});
      const model = text(node, 'device-model', device.model);
      text(node, 'device-name', device.name ?? id, model.childElementCount * Math.round(fontSize * 1.2));
      captions.push({node, anchor});
    }
    for (const note of c.notes || []) {
      captions.push({node: text(labels, 'note', note.text), note: true, anchor: point(note)});
    }

    const edges = connections(devices, c.links || []);
    for (const edge of edges) cable(cables, edge, segments);
    for (const edge of edges.sort((a, b) => a.length - b.length)) {
      for (const source of [true, false]) {
        const anchor = endpoint(edge, source, occupied, segments);
        const port = source ? edge.link.sourcePort : edge.link.targetPort;
        if (c.showPorts && port) captions.push({node: text(labels, 'port-label', port), anchor, port});
      }
    }

    // Batch all text measurements before moving any captions.
    for (const item of captions) item.bounds = item.node.getBBox();
    for (const item of captions) {
      const box = place(item, occupied, segments);
      occupied.push(box);
      if (item.port) alignMarker(item.anchor, box, occupied, segments);
      const {x, y, width, height} = item.bounds;
      item.node.setAttribute('transform', `translate(${Math.round(box.x - x - width / 2)} ${Math.round(box.y - y - height / 2)})`);
    }
    fit(svg, width);
  };
})();
