"use strict";

window.sparkCharts = add => {
  function svg(parent, name, attrs) {
    const element = document.createElementNS("http://www.w3.org/2000/svg", name);
    for (const [key, value] of Object.entries(attrs)) element.setAttribute(key, value);
    parent.append(element);
    return element;
  }

  function graph(parent, rows, sql) {
    if (!rows.length) {
      add(parent, "div", "", "No DAG visualization information to display");
      return;
    }
    // Parent IDs refer to logical stages. A retry replaces the previous attempt in the DAG.
    const nodes = new Map();
    for (const row of rows) {
      if (!nodes.has(row.id) || nodes.get(row.id).row.attempt < row.attempt) {
        nodes.set(row.id, {row, children: [], incoming: 0, rank: 0});
      }
    }
    for (const node of nodes.values()) {
      for (const id of node.row.parents || []) {
        if (nodes.has(id)) {
          nodes.get(id).children.push(node);
          node.incoming++;
        }
      }
    }
    const queue = [...nodes.values()].filter(node => !node.incoming);
    const levels = [];
    for (const node of queue) {
      (levels[node.rank] ||= []).push(node);
      for (const child of node.children) {
        child.rank = Math.max(child.rank, node.rank + 1);
        if (--child.incoming === 0) queue.push(child);
      }
    }
    if (queue.length !== nodes.size) throw new Error("Spark DAG contains a cycle");
    const layout = add(parent, "div", "graph");
    const horizontal = !sql && levels.length * 215 <= parent.clientWidth;
    layout.classList.add(horizontal ? "horizontal" : "vertical");
    const capacity = Math.max(1, Math.floor((parent.clientWidth - 32) / (sql ? 125 : 155)));
    for (const level of levels) {
      const band = add(layout, "div", "rank");
      const stacked = !horizontal && level.length > capacity;
      if (stacked) band.classList.add("stacked");
      for (const node of level) {
        node.stacked = stacked;
        const row = node.row;
        const box = add(band, "div", sql ? "operator" : "stage-node");
        box.dataset.id = row.id;
        node.port = box;
        if (sql) {
          add(box, "strong", "", row.name);
          if (row.detail) add(box, "div", "detail", row.detail);
        } else {
          if (row.status === "SKIPPED") box.classList.add("skipped");
          add(box, "div", "stage-label", `Stage ${row.id}`);
          const operation = add(box, "div", "operation");
          add(operation, "div", "", row.name);
          if (horizontal) node.port = add(operation, "div", "port");
        }
      }
    }

    // Measure after wrapping so long labels and local fonts never detach the arrows.
    const bounds = layout.getBoundingClientRect();
    const overlay = svg(layout, "svg", {class: "edges", width: "100%", height: "100%"});
    const marker = svg(svg(overlay, "defs", {}), "marker", {
      id: "arrow", orient: "auto", markerWidth: 7, markerHeight: 6, refX: 7, refY: 3
    });
    svg(marker, "path", {d: "M0 0L7 3 0 6Z", fill: "#333"});
    const bands = [...layout.querySelectorAll(".rank")].map(band => band.getBoundingClientRect());
    for (const node of queue) {
      const b = node.port.getBoundingClientRect();
      node.x = b.left + b.width / 2 - bounds.left;
      node.y = b.top + b.height / 2 - bounds.top;
      node.rx = b.width / 2;
      node.ry = b.height / 2;
    }
    for (const a of queue) {
      for (const b of a.children) {
        const d = edgePath(a, b, bands, bounds, horizontal);
        svg(overlay, "path", {d, class: "edge", "data-from": a.row.id, "data-to": b.row.id, "marker-end": "url(#arrow)"});
      }
    }
  }

  function edgePath(a, b, bands, bounds, horizontal) {
    // Bypass intervening ranks in the outer gutter, leaving node text untouched.
    const adjacent = b.rank === a.rank + 1;
    if (horizontal) {
      const left = bands[a.rank].right - bounds.left + 20;
      const right = bands[b.rank].left - bounds.left - 20;
      const middle = adjacent ? `C${left} ${a.y} ${right} ${b.y}`
        : `H${left} V${bounds.height - 6} H${right} V${b.y} L`;
      return `M${a.x + a.rx} ${a.y} ${middle} ${b.x - b.rx} ${b.y}`;
    }
    const top = bands[a.rank].bottom - bounds.top + 20;
    const bottom = bands[b.rank].top - bounds.top - 20;
    if (adjacent && !a.stacked && !b.stacked) {
      return `M${a.x} ${a.y + a.ry} V${top - 16} C${a.x} ${top} ${b.x} ${bottom} ${b.x} ${bottom + 16} V${b.y - b.ry}`;
    }
    const side = bounds.width - 5;
    const start = a.stacked ? `M${a.x + a.rx} ${a.y}` : `M${a.x} ${a.y + a.ry} V${top}`;
    const end = b.stacked ? `V${b.y} H${b.x + b.rx}` : `V${bottom} H${b.x} V${b.y - b.ry}`;
    return `${start} H${side} ${end}`;
  }

  function timestamp(value) {
    return value ? Date.parse(`${value.replace(" ", "T")}Z`) : NaN;
  }

  function legend(parent, name, entries = []) {
    const label = add(parent, "div", "legend", name);
    for (const [type, text] of entries) add(label, "div", `key ${type}`, text);
    return label;
  }

  function timeAxis(plot, from, to, width) {
    const span = to - from;
    const spacing = span / Math.max(1, Math.floor(width / 96));
    const step = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 15000, 30000,
      60000, 120000, 300000, 600000, 900000, 1800000, 3600000, 7200000, 14400000, 43200000,
      86400000].find(t => t >= spacing) || Math.ceil(spacing / 86400000) * 86400000;
    const axis = add(plot, "div", "axis");
    for (let time = Math.ceil(from / step) * step; time < to; time += step) {
      const x = (time - from) / span;
      const line = add(plot, "div", "tick-line");
      line.style.left = `${100 * x}%`;
      if ((1 - x) * width < 82) continue;
      const iso = new Date(time).toISOString();
      const text = step < 1000 ? iso.slice(17, 23) : step < 60000 ? iso.slice(11, 19)
        : step < 86400000 ? iso.slice(11, 16) : iso.slice(0, 10);
      add(axis, "span", "tick-label", text).style.left = `${100 * x}%`;
    }
    const date = new Date(from);
    const weekday = date.toLocaleDateString("en-US", {timeZone: "UTC", weekday: "short"});
    const month = date.toLocaleDateString("en-US", {timeZone: "UTC", month: "long"});
    add(axis, "div", "axis-date", step < 1000 ? date.toISOString().slice(11, 19) : `${weekday} ${date.getUTCDate()} ${month}`);
  }

  function timeline(parent, c, rows, pager) {
    const tasks = c.view === "stage";
    const jobs = c.view === "jobs";
    const groups = new Map();
    let count = 0;
    const start = tasks ? NaN : timestamp(c.app.started);
    let from = Number.isFinite(start) ? start : Infinity;
    let to = -Infinity;
    function event(group, type, text, at, length) {
      const time = timestamp(at);
      if (!Number.isFinite(time)) return;
      from = Math.min(from, time);
      to = Math.max(to, time + length);
      if (!groups.has(group)) groups.set(group, []);
      const item = {type, text, time, length};
      groups.get(group).push(item);
      count++;
    }
    if (!tasks) {
      for (const e of c.executors) event("Executors", "added", `Executor ${e.id} added`, e.added, 0);
    }
    for (const row of rows) {
      if (tasks) {
        const group = row.host ? `${row.executor} / ${row.host}` : String(row.executor);
        event(group, "task", `Task ${row.index}`, row.launch_time, row.duration);
      } else if (!["PENDING", "SKIPPED"].includes(row.status)) {
        const type = row.status === "FAILED" ? "failed" : ["ACTIVE", "RUNNING"].includes(row.status) ? "running" : "done";
        event(jobs ? "Jobs" : "Stages", type, row.name, row.submitted, row.duration);
      }
    }
    if (!count) {
      add(parent, "div", "", "No events to display");
      return;
    }
    if (c.frame !== "none") {
      const zoom = add(parent, "div", "zoom");
      add(zoom, "span", "check");
      zoom.append("Enable zooming");
    }
    if (tasks) {
      const toolbar = add(parent, "div", "task-tools");
      add(toolbar, "span", "key task", "Task Duration");
      if (c.frame !== "none") pager(toolbar, count, true);
    }
    const chart = add(parent, "div", "time-chart");
    const labels = add(chart, "div", "legends");
    const plot = add(chart, "div", "plot");
    const tracks = [];
    for (const [name, items] of groups) {
      const entries = tasks ? [] : name === "Executors" ? [["added", "Added"], ["failed", "Removed"]]
        : [["done", jobs ? "Succeeded" : "Completed"], ["failed", "Failed"], ["running", jobs ? "Running" : "Active"]];
      const label = legend(labels, name, entries);
      const track = add(plot, "div", "track");
      tracks.push({label, track, items});
    }
    const width = plot.clientWidth;
    const span = Math.max(1, to - from);
    const size = parseFloat(getComputedStyle(chart).fontSize);
    for (const {label, track, items} of tracks) {
      const lanes = [];
      for (const item of items.sort((a, b) => a.time - b.time)) {
        const x = Math.min(width - 2, (item.time - from) * width / span);
        const isPoint = item.type === "added";
        const w = Math.min(width, isPoint ? Math.ceil((item.text.length * .44 + 1.7) * size) : Math.max(2, item.length * width / span));
        const left = Math.min(x, width - w);
        let lane = lanes.findIndex(end => end + 4 <= left);
        if (lane < 0) lane = lanes.length;
        lanes[lane] = left + w;
        const bar = add(track, "div", `event ${item.type}`);
        if (!tasks && w > 14) add(bar, "span", "", item.text);
        bar.title = item.text;
        Object.assign(bar.style, {left: `${left}px`, width: `${w}px`, bottom: `${.65 + lane * 2.45}em`});
        if (isPoint) {
          item.pin = add(plot, "div", "pin");
          item.pin.style.left = `${x}px`;
          item.offset = (.65 + lane * 2.45) * size;
        }
      }
      const height = Math.max(label.offsetHeight, Math.ceil((lanes.length * 2.45 + .65) * size));
      label.style.height = track.style.height = `${height}px`;
    }
    for (const {track, items} of tracks) {
      for (const item of items) {
        if (item.pin) item.pin.style.top = `${track.offsetTop + track.offsetHeight - item.offset}px`;
      }
    }
    timeAxis(plot, from, from + span, width);
  }

  return {graph, timeline};
};
