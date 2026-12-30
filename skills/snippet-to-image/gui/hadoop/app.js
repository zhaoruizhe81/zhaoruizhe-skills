"use strict";

(() => {
  const root = document.getElementById("workspace");

  function add(parent, tag, cls = "", text) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text != null) el.textContent = text;
    parent.append(el);
    return el;
  }

  function draw(parent, tag, attrs, text) {
    const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value);
    if (text != null) el.textContent = text;
    parent.append(el);
    return el;
  }

  const count = value => value.toLocaleString("en-US");
  const percent = value => `${value.toFixed(2)}%`;
  const ratio = (n, total) => total ? 100 * n / total : 0;
  const seconds = value => value == null ? "" : `${value}s`;

  function bytes(value) {
    const units = ["B", "KB", "MB", "GB", "TB", "PB", "EB"];
    let i = 0;
    while (value >= 1024 && i < units.length - 1) {
      value /= 1024;
      i++;
    }
    return `${i ? value.toFixed(2) : value} ${units[i]}`;
  }

  function address(host, port) {
    if (!host) return "";
    const name = host.includes(":") && !host.startsWith("[") ? `[${host}]` : host;
    return port ? `${name}:${port}` : name;
  }

  function heading(parent, title, secondary = false) {
    return add(parent, secondary ? "h2" : "h1", "", title);
  }

  function facts(parent, pairs) {
    const table = add(parent, "table", "facts");
    const body = add(table, "tbody");
    for (const [key, value, link] of pairs) {
      const tr = add(body, "tr");
      add(tr, "th", link ? "link" : "", key).scope = "row";
      add(tr, "td", "", value);
    }
    return table;
  }

  function grid(parent, cls, columns) {
    const table = add(parent, "table", cls);
    const tr = add(add(table, "thead"), "tr");
    for (const label of columns) add(tr, "th", "", label).scope = "col";
    add(table, "tbody");
    return table;
  }

  function row(table, values, cls) {
    const tr = add(table.tBodies[0], "tr", cls);
    const labels = table.tHead.rows[0].cells;
    values.forEach((value, i) => {
      const td = add(tr, "td", "", value);
      td.dataset.label = labels[i].textContent;
    });
    return tr;
  }

  function empty(table, text) {
    const tr = add(table.tBodies[0], "tr", "empty");
    add(tr, "td", "", text).colSpan = table.tHead.rows[0].cells.length;
  }

  function progress(parent, value) {
    const track = add(parent, "div", "progress");
    track.title = percent(value);
    const bar = add(track, "div", "progress-bar");
    bar.style.width = `${Math.min(100, Math.max(0, value))}%`;
    if (value >= 70) bar.classList.add(value >= 85 ? "danger" : "warning");
  }

  function capacity(td, disk) {
    const box = add(td, "div", "capacity");
    add(box, "span", "", bytes(disk.capacity));
    // The disk meter includes non-DFS space. Block pool usage is shown separately.
    progress(box, Math.round(ratio(disk.used + disk.non_dfs, disk.capacity)));
  }

  function icon(parent, glyph, color, label) {
    const svg = draw(parent, "svg", {class: `icon ${color}`, viewBox: "0 0 16 16", "aria-label": label});
    draw(svg, "use", {href: `#${glyph}`});
  }

  function navigation(view) {
    const tabs = add(add(root, "nav", "navbar"), "div", "container");
    add(tabs, "span", "brand", "Hadoop");
    add(tabs, "span", view === "namenode" ? "active" : "", "Overview");
    if (view !== "datanode") {
      add(tabs, "span", view === "datanodes" ? "active" : "", "Datanodes");
      for (const label of ["Datanode Volume Failures", "Snapshot", "Startup Progress"]) {
        add(tabs, "span", "", label);
      }
    }
    add(tabs, "span", "utilities", "Utilities");
  }

  function deviation(values) {
    const mean = values.reduce((sum, x) => sum + x, 0) / values.length;
    return Math.sqrt(values.reduce((sum, x) => sum + (x - mean) ** 2, 0) / values.length);
  }

  function usageStats(nodes) {
    const values = nodes.filter(n => n.state !== "Dead").map(n => n.percent).sort((a, b) => a - b);
    if (!values.length) return "";
    const middle = Math.floor(values.length / 2);
    const median = values.length % 2 ? values[middle] : (values[middle - 1] + values[middle]) / 2;
    return [values[0], median, values.at(-1), deviation(values)].map(percent).join(" / ");
  }

  function namenode(main, {cluster: nn, summary: s, nodes, frame}) {
    const overview = add(main, "section", "overview");
    if (nn.missing_blocks && nn.state.toLowerCase() === "active") {
      add(overview, "div", "alert", `There are ${count(nn.missing_blocks)} missing blocks. ` +
        "Please check the logs or run fsck in order to identify the missing blocks.");
    }
    if (frame !== "none") {
      const title = heading(overview, "Overview ");
      const detail = add(title, "small", "", nn.host ? `'${address(nn.host, nn.port)}'` : "");
      if (nn.state) {
        const symbol = {
          active: ["check", "green"], standby: ["standby", "blue"], observer: ["check", "yellow"],
          unavailable: ["down", "red"], safemode: ["ban", "amber"], disabled: ["tool", "amber"]
        }[nn.state.toLowerCase()];
        detail.append(" (");
        if (Array.isArray(symbol)) icon(detail, ...symbol, nn.state);
        detail.append(`${nn.state})`);
      }
    }
    facts(overview, [["Started:", nn.started], ["Version:", nn.version], ["Compiled:", nn.compiled],
      ["Cluster ID:", nn.cluster_id], ["Block Pool ID:", nn.block_pool_id]]);

    const summary = add(main, "section", "summary");
    heading(summary, "Summary");
    const mode = typeof nn.safemode === "boolean" ? (nn.safemode ? "on" : "off") : nn.safemode;
    if (mode) add(summary, "p", "", /^(on|off)$/i.test(mode) ? `Safemode is ${mode}.` : mode);
    const files = nn.files + nn.directories;
    const totals = `${count(files)} files and directories`;
    add(summary, "p", "", s.blocks == null ? `${totals}.` :
      `${totals}, ${count(s.blocks)} blocks = ${count(files + s.blocks)} total filesystem object(s).`);
    const inState = state => nodes.filter(n => n.state === state).length;
    const pairs = [
      ["Configured Capacity:", bytes(s.capacity)],
      ["DFS Used:", `${bytes(s.used)} (${percent(s.percent)})`],
      ["Non DFS Used:", bytes(s.non_dfs)],
      ["DFS Remaining:", `${bytes(s.remaining)} (${percent(ratio(s.remaining, s.capacity))})`]
    ];
    if (Number.isFinite(nn.block_pool_used)) {
      const share = percent(ratio(nn.block_pool_used, s.capacity));
      pairs.push(["Block Pool Used:", `${bytes(nn.block_pool_used)} (${share})`]);
    }
    pairs.push(
      ["DataNodes usages% (Min/Median/Max/stdDev):", usageStats(nodes)],
      ["Live Nodes", `${s.live} (Decommissioned: ${s.decommissioned}, In Maintenance: ${inState("In maintenance")})`, true],
      ["Dead Nodes", s.dead, true],
      ["Decommissioning Nodes", inState("Decommission in progress"), true],
      ["Total Datanode Volume Failures", s.failed_volumes, true],
      ["Number of Under-Replicated Blocks", count(nn.under_replicated)],
      ["Number of Missing Blocks", count(nn.missing_blocks)],
      ["Number of Corrupt Blocks", count(nn.corrupt_blocks)]
    );
    if (s.cache_capacity || s.cache_used) {
      pairs.push(["Cache Capacity:", bytes(s.cache_capacity)], ["Cache Used:", bytes(s.cache_used)]);
    }
    facts(summary, pairs);
  }

  const legend = [
    ["In service", "check", "green"], ["Down", "down", "red"], ["Decommissioning", "ban", "green"],
    ["Decommissioned", "ban", "amber"], ["Decommissioned & dead", "ban", "red"],
    ["Entering Maintenance", "tool", "green"], ["In Maintenance", "tool", "amber"],
    ["In Maintenance & dead", "tool", "red"]
  ];

  function histogram(main, bins) {
    const section = add(main, "section", "histogram");
    heading(section, "Datanode usage histogram", true);
    const width = section.clientWidth;
    const scale = Math.min(parseFloat(getComputedStyle(section).fontSize) / 14, width / 410);
    const plot = Math.floor(width * .9);
    const start = Math.min(30 * scale, width * .05);
    const y = 120 * scale;
    const svg = draw(section, "svg", {width, height: Math.ceil(154 * scale), role: "img",
      "aria-label": "Disk usage of each DataNode (%)", "font-size": 10 * scale, "text-anchor": "middle"});
    const peak = Math.max(1, ...bins);
    const step = plot / bins.length;
    bins.forEach((n, i) => {
      const x = start + step * i;
      const height = n / peak * 110 * scale;
      const group = draw(svg, "g", {class: "bar", "data-count": n});
      draw(group, "rect", {x: x + 1, y: y - height, width: step - 1, height, fill: "#5fa33f"});
      if (n) {
        const inside = height >= 17 * scale;
        draw(group, "text", {x: x + step / 2, y: y - height + (inside ? 13 : -3) * scale,
          fill: inside ? "white" : "#333"}, count(n));
      }
    });
    draw(svg, "line", {x1: start, y1: y + .5, x2: start + plot, y2: y + .5, stroke: "black"});
    for (let i = 0; i <= 10; i++) {
      const x = start + i * plot / 10;
      draw(svg, "line", {x1: x, x2: x, y1: y, y2: y + 6 * scale, stroke: "black"});
      draw(svg, "text", {x, y: y + 16 * scale}, i * 10);
    }
    draw(svg, "text", {x: start + plot / 2, y: y + 30 * scale, "font-size": 15 * scale},
      "Disk usage of each DataNode (%)");
  }

  function controls(parent, length, stateFilter = false) {
    const tools = add(parent, "div", "controls");
    if (stateFilter) {
      const label = add(tools, "div", "", "DataNode State ");
      add(label, "span", "select", "All");
    }
    const show = add(tools, "div", "", "Show ");
    add(show, "span", "select", [25, 50, 100].find(n => n >= length) || "All");
    show.append(" entries");
    add(add(tools, "div", "search", "Search: "), "span", "input");
  }

  function pager(parent, n) {
    const footer = add(parent, "div", "pager");
    add(footer, "span", "", `Showing ${n ? 1 : 0} to ${n} of ${n} entries`);
    const pages = add(footer, "div", "pages");
    add(pages, "span", "", "Previous");
    if (n) add(pages, "span", "current", 1);
    add(pages, "span", "", "Next");
  }

  function nodeRow(table, node) {
    const dead = node.state === "Dead";
    const deviationText = node.volumes.length ? percent(deviation(node.volumes.map(v => v.percent))) : "";
    const values = ["", "", `${node.last_contact}s`, node.last_block_report, bytes(node.used),
      bytes(node.non_dfs), "", count(node.blocks), `${bytes(node.used)} (${percent(node.percent)})`,
      deviationText, node.version];
    const tr = row(table, dead ? values.map((v, i) => i === 2 ? v : "") : values, "node-row");
    tr.dataset.host = node.host;
    tr.dataset.state = node.state;
    const name = tr.cells[0];
    const state = {"In service": 0, Dead: 1, "Decommission in progress": 2, Decommissioned: 3, "In maintenance": 6};
    const [, glyph, color] = legend[state[node.state]];
    icon(name, glyph, color, node.state);
    name.title = node.state;
    if (node.rack) {
      name.append(`${node.rack.replace(/\/$/, "")}/`);
      add(name, "wbr");
    }
    name.append(address(node.host, node.transfer_port));
    if (node.ip) name.append(` (${address(node.ip, node.transfer_port)})`);
    if (dead) return;
    if (node.host) {
      const http = tr.cells[1];
      http.className = "link";
      http.append("http://");
      add(http, "wbr");
      http.append(address(node.host, node.http_port));
    }
    capacity(tr.cells[6], node);
  }

  function datanodes(main, {summary, nodes, frame}) {
    if (frame !== "none") heading(main, "Datanode Information");
    for (const items of [legend.slice(0, 5), legend.slice(5)]) {
      const list = add(main, "div", "legend");
      for (const [label, glyph, color] of items) {
        const entry = add(list, "span");
        icon(entry, glyph, color, label);
        entry.append(label);
      }
    }
    histogram(main, summary.histogram);
    const operation = add(main, "section", "operation");
    heading(operation, "In operation", true);
    const data = add(operation, "div", "small");
    controls(data, nodes.length, true);
    const table = grid(data, "nodes-table sortable adaptive", ["Node", "Http Address", "Last contact",
      "Last Block Report", "Used", "Non DFS Used", "Capacity", "Blocks", "Block pool used",
      "Block pool usage StdDev", "Version"]);
    for (const node of nodes) nodeRow(table, node);
    if (!nodes.length) empty(table, "No data available in table");
    pager(data, nodes.length);
    heading(main, "Entering Maintenance", true);
    add(main, "div", "small", "No nodes are entering maintenance.");
    heading(main, "Decommissioning", true);
    const pending = nodes.filter(node => node.state === "Decommission in progress");
    if (pending.length) {
      const table = grid(main, "small", ["Node", "Last contact", "Blocks"]);
      for (const n of pending) row(table, [address(n.host, n.transfer_port), `${n.last_contact}s`, count(n.blocks)]);
    } else {
      add(main, "div", "small", "No nodes are decommissioning.");
    }
  }

  function datanode(main, {node: dn, cluster, frame}) {
    const overview = add(main, "section", "overview");
    if (frame !== "none") {
      add(heading(overview, "DataNode on "), "small", "", address(dn.host, dn.transfer_port));
    }
    facts(overview, [["Cluster ID:", cluster.cluster_id], ["Started:", dn.started], ["Version:", dn.version]]);
    const pools = add(main, "section", "block-pools");
    heading(pools, "Block Pools");
    const actors = grid(pools, "adaptive", ["Namenode Address", "Namenode HA State", "Block Pool ID",
      "Actor State", "Last Heartbeat Sent", "Last Heartbeat Response", "Last Block Report",
      "Last Block Report Size (Max Size)"]);
    const report = [];
    if (dn.report_size != null) report.push(bytes(dn.report_size));
    if (dn.max_report_size != null) report.push(`(${bytes(dn.max_report_size)})`);
    const details = [dn.actor_state, seconds(dn.last_heartbeat), seconds(dn.heartbeat_response),
      dn.last_block_report, report.join(" ")];
    if (cluster.host || cluster.block_pool_id || details.some(Boolean)) {
      row(actors, [address(cluster.host, cluster.port), cluster.state, cluster.block_pool_id, ...details]);
    } else {
      empty(actors, "No block pool information available");
    }
    const volumes = add(main, "section", "volumes");
    heading(volumes, "Volume Information");
    const table = grid(volumes, "adaptive", ["Directory", "StorageType", "Capacity Used", "Capacity Left",
      "Capacity Reserved", "Reserved Space for Replicas", "Blocks"]);
    for (const v of dn.volumes) {
      const tr = row(table, [v.path, v.storage_type, bytes(v.used), bytes(v.remaining),
        bytes(v.reserved ?? 0), bytes(v.reserved_replicas ?? 0), count(v.blocks)]);
      if (v.storage_id) tr.cells[0].title = v.storage_id;
    }
    if (!dn.volumes.length) empty(table, "No volume information available");
    if (dn.failed_volumes) add(volumes, "div", "alert", `Failed Volumes: ${dn.failed_volumes}`);
  }

  function hdfs(config) {
    if (config.frame === "workspace") navigation(config.view);
    const main = add(root, "div", "container content");
    const views = {namenode, datanodes, datanode};
    views[config.view](main, config);
    if (config.frame === "workspace") add(main, "footer", "", "Hadoop, 2025.");
  }

  function sidebar(parent) {
    const nav = add(parent, "nav", "sidebar");
    add(nav, "div", "group", "Cluster");
    const menu = add(nav, "div", "menu");
    for (const label of ["About", "Nodes", "Node Labels", "Applications"]) add(menu, "div", "link", label);
    const states = add(menu, "div", "states");
    for (const state of ["NEW", "NEW_SAVING", "SUBMITTED", "ACCEPTED", "RUNNING", "FINISHED", "FAILED", "KILLED"]) {
      add(states, "div", "link", state);
    }
    add(menu, "div", "link", "Scheduler");
    add(nav, "div", "group collapsed", "Tools");
  }

  function metrics(main, y) {
    const section = add(main, "section", "metrics");
    heading(section, "Cluster Metrics", true);
    const apps = grid(section, "resources adaptive", ["Apps Submitted", "Apps Pending", "Apps Running",
      "Apps Completed", "Apps Failed", "Apps Killed", "Containers Running", "Memory Used", "Memory Total",
      "VCores Used", "VCores Total"]);
    for (const th of apps.tHead.rows[0].cells) {
      const [group, metric] = th.textContent.split(" ");
      th.textContent = group + " ";
      add(th, "span", "", metric);
    }
    row(apps, [y.submitted, y.pending, y.running, y.completed, y.failed, y.killed, y.containers,
      bytes(y.memory_used), bytes(y.memory_total), y.vcores_used, y.vcores_total]);
    heading(section, "Cluster Nodes Metrics", true);
    const nodes = grid(section, "node-metrics", ["Active Nodes", "Decommissioned Nodes", "Lost Nodes", "Unhealthy Nodes"]);
    row(nodes, [y.active_nodes, y.decommissioned_nodes, y.lost_nodes, y.unhealthy_nodes]);
    heading(section, "Scheduler Metrics", true);
    const scheduler = grid(section, "scheduler", ["Queue", "Scheduling Resource Type", "User"]);
    row(scheduler, [y.queue, "[memory-mb (unit=Mi), vcores]", y.user]);
  }

  function applications(main, apps) {
    const section = add(main, "section", "applications");
    heading(section, "Applications", true);
    controls(section, apps.length);
    const table = grid(section, "app-list adaptive sortable", ["ID", "User", "Name", "Application Type", "Queue",
      "StartTime", "FinishTime", "State", "FinalStatus", "Progress"]);
    for (const app of apps) {
      const tr = row(table, ["", app.user, app.name, app.type, app.queue, app.started, app.finished,
        app.state, app.final_status, ""]);
      const id = tr.cells[0];
      id.className = "link";
      const split = app.id.indexOf("_") + 1;
      id.append(app.id.slice(0, split));
      add(id, "wbr");
      id.append(app.id.slice(split));
      progress(tr.cells[9], app.progress);
      add(tr.cells[9], "div", "percent", `${app.progress.toFixed(1)}%`);
    }
    if (!apps.length) empty(table, "No data available in table");
    pager(section, apps.length);
  }

  function yarn({frame, yarn: y, cluster}) {
    if (frame !== "none") {
      const header = add(root, "header", frame === "workspace" ? "navbar" : "");
      if (frame === "workspace") {
        const logo = draw(header, "svg", {viewBox: "0 0 288 64", role: "img", "aria-label": "Hadoop"});
        draw(logo, "use", {href: "#yarn-brand"});
      }
      heading(header, "About the Cluster");
    }
    const layout = add(root, "div", "layout");
    if (frame === "workspace") sidebar(layout);
    const main = add(layout, "div", "content");
    metrics(main, y);
    const overview = add(main, "section", "overview");
    add(overview, "div", "caption", "Cluster overview");
    facts(overview, [["ResourceManager address:", address(y.host, y.port)], ["ResourceManager state:", y.state],
      ["ResourceManager started on:", y.started], ["ResourceManager version:", y.version], ["Hadoop version:", cluster.version]]);
    applications(main, y.apps);
  }

  window.renderHadoop = async config => {
    root.replaceChildren();
    root.className = config.view === "yarn" ? "yarn" : "hdfs";
    root.dataset.frame = config.frame;
    root.dataset.view = config.view;
    root.style.width = `${config.width}px`;
    root.style.fontSize = `${config.fontSize}px`;
    root.style.setProperty("--gap", `${config.lineGap}px`);
    root.style.fontFamily = await window.sessionFont(config.font, 'Arial, "Microsoft YaHei", sans-serif', "Hadoop");
    if (config.view === "yarn") yarn(config);
    else hdfs(config);
    await document.fonts.ready;
    return [];
  };
})();
