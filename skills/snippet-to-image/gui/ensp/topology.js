"use strict";

(() => {
  function draw(parent, tag, attrs = {}) {
    const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
    parent.append(node);
    return node;
  }

  function caption(parent, type, text) {
    const node = draw(parent, 'text', {class: type});
    String(text).split(/\r\n?|\n/).forEach((line, i) => {
      draw(node, 'tspan', {x: 0, dy: i ? '1.2em' : 0}).textContent = line;
    });
    return node;
  }

  // Separating axes for a rectangle and a line segment, including the line normal.
  function crosses({a, b}, x, y, w, h) {
    const dx = b.x - a.x, dy = b.y - a.y;
    return Math.abs(x - (a.x + b.x) / 2) < w + Math.abs(dx) / 2 &&
      Math.abs(y - (a.y + b.y) / 2) < h + Math.abs(dy) / 2 &&
      Math.abs((x - a.x) * dy - (y - a.y) * dx) < w * Math.abs(dy) + h * Math.abs(dx);
  }

  // Prefer the same gap between wires as the port, so its name can't be mistaken
  // for an adjoining cable. The anchor is on its own wire by construction.
  function separated({a, b}, p, x, y) {
    const side = point => (x - p.x) * (point.y - p.y) - (y - p.y) * (point.x - p.x);
    if (side(a) * side(b) >= 0) return false;
    const across = (u, v) => (b.x - a.x) * (v - a.y) - (b.y - a.y) * (u - a.x);
    return across(p.x, p.y) * across(x, y) < -1e-6;
  }

  // Use spare canvas space only when adjacent devices have no room for a port name.
  function spacing(host, c, fontSize) {
    if (!c.showPorts || !c.links?.some(link => link.sourcePort || link.targetPort)) return 1;
    let nearest = Infinity, width = 0, height = 0;
    for (let i = 0; i < c.devices.length; i++) {
      const a = c.devices[i];
      for (let j = 0; j < i; j++) {
        const b = c.devices[j], dx = Math.abs(a.x - b.x), dy = Math.abs(a.y - b.y);
        if (dx || dy) nearest = Math.min(nearest, Math.hypot(dx, dy));
        width = Math.max(width, dx);
        height = Math.max(height, dy);
      }
    }
    return Math.max(1, Math.min(1.5, (54 + 5.5 * fontSize) / nearest,
      (host.clientWidth - 160) / Math.max(width, 1), 1940 / Math.max(height, 1)));
  }

  // In a fan-out, move the endpoint and its label together along the same half of
  // the cable. Reserve more room around other dots than the label's own gap.
  function placePort(item, occupied, wires) {
    const {port, dx, dy, travel} = item;
    for (const bounds of [item.bounds, item.wrappedBounds]) {
      if (!bounds) break;
      const w = Math.ceil(bounds.width / 2), h = Math.ceil(bounds.height / 2);
      for (let step = 0; step <= travel; step += 8) {
        const anchor = {x: port.x + dx * step, y: port.y + dy * step};
        if (wires.some(edge => edge !== item.wire && crosses(edge, anchor.x, anchor.y, 6, 6))) continue;
        if (step && occupied.some(box => box !== port && Math.abs(box.x - anchor.x) < box.w + 5 &&
          Math.abs(box.y - anchor.y) < box.h + 5)) continue;
        const spots = portSpots(Math.round(anchor.x), Math.round(anchor.y), dx, dy, w, h, false);
        const spot = spots.find(([x, y]) => !occupied.some(box => box !== port &&
          Math.abs(box.x - x) < w + (box.dot ? 11 : box.w + 2) &&
          Math.abs(box.y - y) < h + (box.dot ? 11 : box.h + 2)) &&
          !wires.some(edge => crosses(edge, x, y, w + 2, h + 2) || separated(edge, anchor, x, y)));
        if (!spot) continue;
        Object.assign(port, anchor);
        port.dot.setAttribute('cx', port.x);
        port.dot.setAttribute('cy', port.y);
        if (bounds === item.wrappedBounds) {
          item.node.replaceChildren(...item.wrapped.childNodes);
          item.bounds = bounds;
        }
        return spot;
      }
    }
  }

  function arrange(captions, occupied, wires) {
    // Read text metrics together, before any placement changes the drawing.
    // Give short cables first pick of space. A longer one can move its labels farther out.
    captions.sort((a, b) => (a.travel ?? -1) - (b.travel ?? -1));
    for (const item of captions) {
      item.bounds = item.node.getBBox();
      if (item.wrapped) item.wrappedBounds = item.wrapped.getBBox();
    }
    for (const item of captions) {
      let best = item.port && placePort(item, occupied, wires);
      item.wrapped?.remove();
      const {node, bounds, candidates, avoidLines, port} = item;
      const w = Math.ceil(bounds.width / 2), h = Math.ceil(bounds.height / 2);
      const spots = best ? [] : candidates(w, h);
      const clear = ([x, y]) => !occupied.some(box =>
        Math.abs(box.x - x) < box.w + w + 2 && Math.abs(box.y - y) < box.h + h + 1);
      let fallback, unobstructed;
      best ||= spots.find(spot => {
        if (!clear(spot)) return false;
        fallback ||= spot;
        const [x, y] = spot;
        if (avoidLines && wires.some(edge => crosses(edge, x, y, w + 2, h + 2))) return false;
        unobstructed ||= spot;
        return !port || !wires.some(edge => separated(edge, port, x, y));
      });
      best ||= unobstructed || fallback;
      if (!best) {
        // Dense fan-out. Find the nearest free row on either side of the requested anchor.
        const [x, y] = spots[0];
        const column = occupied.filter(box => Math.abs(box.x - x) < box.w + w + 2);
        let up = y, down = y;
        for (const box of column.sort((a, b) => (a.y - a.h) - (b.y - b.h))) {
          if (Math.abs(box.y - down) < box.h + h + 1) down = box.y + box.h + h + 1;
        }
        for (const box of column.sort((a, b) => (b.y + b.h) - (a.y + a.h))) {
          if (Math.abs(box.y - up) < box.h + h + 1) up = box.y - box.h - h - 1;
        }
        best = [x, y - up < down - y ? up : down];
      }
      const [x, y] = best;
      occupied.push({x, y, w, h});
      node.setAttribute('transform', `translate(${x} ${Math.round(y - bounds.y - bounds.height / 2)})`);
    }
  }

  function portSpots(x, y, dx, dy, w, h, extended = true) {
    const sx = Math.sign(dx) || 1, sy = Math.sign(dy) || -1;
    const above = [[x, y - h - 5], [x, y + h + 5]];
    const beside = [[x + sx * (w + 6), y], [x - sx * (w + 6), y]];
    const spots = Math.abs(dx) > Math.abs(dy) ? above.concat(beside) : beside.concat(above);
    for (const sign of [-1, 1]) {
      spots.push([x + sx * w, y + sign * (h + 6)], [x + sign * (w + 7), y + sy * h]);
      spots.push([x + sign * (w + 7), y - sy * h], [x - sx * w, y + sign * (h + 6)]);
    }
    if (!extended) return spots;
    // A short fan-out can leave only a wedge of whitespace between two cables.
    for (const gap of [10, 16, 24, 32, 40, 52]) {
      for (const a of [sx, -sx]) {
        for (const b of [sy, -sy]) {
          const row = y + b * (h + gap);
          spots.push([x + a * (w + gap), y + b * h], [x + a * (w + gap), y + b * (h + gap / 2)],
            [x + a * (w - 6), row], [x + a * w, row], [x + a * (w + 6), row]);
        }
      }
    }
    return spots;
  }

  // Separate parallel links, including those listed in the opposite direction.
  function connections(devices, links) {
    const pairs = new Map(), edges = [];
    for (const link of links) {
      const a = devices.get(link.source), b = devices.get(link.target);
      if (!a || !b) continue;
      const key = JSON.stringify([link.source, link.target].sort());
      if (!pairs.has(key)) pairs.set(key, []);
      const pair = pairs.get(key);
      const edge = {link, a, b};
      edges.push(edge);
      pair.push(edge);
    }
    for (const pair of pairs.values()) {
      if (pair.length === 1) continue;
      const {a, b} = pair[0];
      const distance = Math.hypot(b.x - a.x, b.y - a.y) || 1;
      const pitch = Math.min(10, 24 / (pair.length - 1));
      pair.forEach((edge, i) => {
        const offset = (i - (pair.length - 1) / 2) * pitch / distance;
        const shift = p => ({x: p.x - (b.y - a.y) * offset, y: p.y + (b.x - a.x) * offset});
        edge.a = shift(edge.a);
        edge.b = shift(edge.b);
      });
    }
    return edges;
  }

  window.buildTopology = (host, c) => {
    host.replaceChildren();
    const svg = draw(host, 'svg', {class: 'topology-canvas', width: 1, height: 1});
    const fontSize = c.fontSize || 12;
    const spread = spacing(host, c, fontSize);
    svg.style.fontSize = `${fontSize}px`;
    if (c.font) svg.style.fontFamily = `${JSON.stringify(c.font)}, Arial, sans-serif`;
    const cables = draw(svg, 'g'), nodes = draw(svg, 'g'), labels = draw(svg, 'g');
    const devices = new Map(), occupied = [], captions = [];

    for (const device of c.devices) {
      // eNSP stores the upper-left corner of a 54 px cell, independent of icon shape.
      const x = device.x * spread + 27, y = device.y * spread + 27;
      const selected = c.selected === device.name;
      const group = draw(nodes, 'g', {class: selected ? 'device selected' : 'device',
        'data-name': device.name, 'data-kind': device.kind});
      const icon = window.enspIcon(device.kind, c.palette);
      icon.setAttribute('x', x - 27);
      icon.setAttribute('y', y - 27);
      group.append(icon);
      if (selected) draw(group, 'rect', {class: 'selection', x: x - 27, y: y - 27, width: 54, height: 54});
      devices.set(device.name, {x, y});
      occupied.push({x, y, w: 26, h: 26});
      captions.push({node: caption(group, 'device-name', device.name), avoidLines: true,
        candidates: (w, h) => [[x, y + 27 + h], [x, y - 27 - h], [x + 8, y + 27 + h],
          [x - 8, y + 27 + h], [x + 30 + w, y], [x - 30 - w, y]]});
    }

    for (const label of c.labels || []) {
      const x = label.x * spread, y = label.y * spread;
      captions.push({node: caption(labels, 'topology-label', label.text),
        candidates: (w, h) => [[x + w, y + h], [x + w, y - h - 2], [x + w, y + 3 * h + 2]]});
    }

    const wires = connections(devices, c.links || []);
    for (const wire of wires) {
      const {a, b, link} = wire;
      const group = draw(cables, 'g', {class: 'link', 'data-source': link.source, 'data-target': link.target,
        'data-status': link.status || 'unknown', 'data-medium': link.medium || 'Copper'});
      draw(group, 'line', {x1: a.x, y1: a.y, x2: b.x, y2: b.y});
      const length = Math.hypot(b.x - a.x, b.y - a.y) || 1;
      function endpoint(origin, other, port, inset) {
        const dx = (other.x - origin.x) / length, dy = (other.y - origin.y) / length;
        // Leave the device name below the icon clear of a downward link's dot.
        const clearance = dy > .88 ? (31 + Math.ceil(fontSize * 1.2)) / dy : 0;
        const distance = Math.min(length * .44, Math.max(inset, clearance));
        const x = origin.x + dx * distance, y = origin.y + dy * distance;
        const dot = draw(group, 'circle', {class: 'link-dot', cx: x, cy: y, r: 3.4});
        const point = {x, y, w: 3.4, h: 3.4, dot};
        occupied.push(point);
        if (c.showPorts && port) {
          const node = caption(labels, 'port-label', port);
          const split = port.replace(/^([A-Za-z]{4,})(?=\d)/, '$1\n');
          const wrapped = split === port ? null : caption(labels, 'port-label', split);
          captions.push({node, wrapped, avoidLines: true, port: point, dx, dy, wire,
            travel: Math.min(108, length * .46 - distance),
            candidates: (w, h) => portSpots(Math.round(x), Math.round(y), dx, dy, w, h)});
        }
      }
      endpoint(a, b, link.sourcePort, 49);
      endpoint(b, a, link.targetPort, 37);
    }

    arrange(captions, occupied, wires);
    const box = svg.getBBox();
    const left = Math.floor(box.x) - 12, top = Math.floor(box.y) - 12;
    const width = Math.ceil(box.x + box.width) + 12 - left;
    const height = Math.ceil(box.y + box.height) + 12 - top;
    const scale = Math.min(1, 2048 / height, 16384 / width);
    svg.setAttribute('viewBox', `${left} ${top} ${width} ${height}`);
    svg.setAttribute('width', width * scale);
    svg.setAttribute('height', height * scale);
  };
})();
