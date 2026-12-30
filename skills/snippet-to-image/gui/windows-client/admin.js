"use strict";

(() => {
  // The 16 px drawings are shared by the toolbar, tree and report controls.
  const sheet = '<path fill="white" stroke="#747c87" d="M2.5.5h9l2 2v13h-11z"/><path stroke="#a4b4c5" d="M4 4.5h7m-7 3h7m-7 3h6"/>';
  const folder = '<path fill="#ffda80" stroke="#ba8f38" d="M1.5 3.5h5l1 1h7v9h-13z"/><path fill="#fff1b1" stroke="#dbb24e" d="M1.5 5.5h6l1-2h6v10h-13z"/><path fill="#f8dc8d" d="M2 8h12v5H2z"/>';
  const pane = '<path stroke="#6a7984" fill="white" d="M.5 2.5h15v12H.5zM6.5 5v9"/><path stroke="#95b8d8" stroke-width="2" d="M1 4h14"/><path stroke="#97acc4" d="M8 7.5h6m-6 2h5m-5 2h6"/>';
  const arrow = '<path fill="#62b5ef" stroke="#165883" d="M1 8l6-6v4h8v4H7v4z"/><path fill="none" stroke="#c5efff" d="M3 8l3-3m1 2h7"/>';
  const screen = '<path fill="#b7c0c7" stroke="#75818d" d="M1.5 2.5h13v9h-13zM7 12v2H4h8-3v-2"/><path fill="#2f99de" d="M2 3h12v8H2z"/><path fill="#69cbfa" d="M2 3h12L2 9z"/>';
  const drive = '<path fill="#cad0d3" stroke="#8c9399" d="M1.5 9.5l2-4h9l2 4v3h-13z"/><path fill="#43484a" d="M2 10h12v2H2z"/><path fill="#8afb40" d="M11 10h2v1h-2z"/>';
  const log = '<path fill="white" stroke="#4f5663" d="M2.5.5h11v14h-11z"/><path stroke="#95b6df" d="M5 3.5h7m-7 2h7m-7 2h7m-7 2h7m-7 2h7"/><path stroke="#565656" stroke-dasharray="1 1" stroke-width="3" d="M2.5 2v12"/>';
  const glass = '<circle cx="10" cy="7" r="3.5" fill="#d4f7ff" fill-opacity=".72" stroke="#3a6291"/><path stroke="#2b4d70" stroke-width="2" d="M7 10l-4 4"/>';
  const filter = '<path fill="#90b4cf" stroke="#506984" d="M1 3h14v2L9 10v4l-2 1v-5L1 5z"/><path stroke="#f1f8ff" d="M2 4.5h12"/>';
  const warn = '<path fill="#ffdb20" stroke="#987933" d="M8 1l7.5 13H.5z"/><path stroke="#161611" stroke-width="1.6" d="M8 5v5m0 1v1.5"/>';
  const cog = '<circle cx="8" cy="8" r="5.8" stroke="#6796b2" stroke-dasharray="2.28 2.28" stroke-width="3" fill="none"/><circle cx="8" cy="8" r="5.5" fill="#afd4ed" stroke="#598ba9"/><circle cx="8" cy="8" r="3" fill="white" stroke="#6898b4"/>';
  const mini = shape => `<g transform="translate(7 7) scale(.56)">${shape}</g>`;
  const flip = shape => `<g transform="translate(16 0) scale(-1 1)">${shape}</g>`;
  const drawings = {
    folder, drive, screen, filter, sheet, log, warn, pane, back: arrow, next: flip(arrow), find: folder + glass,
    console: pane + '<path fill="#46a142" d="M2 10l3-3v6z"/>',
    actions: pane + '<path fill="#46a142" d="M5 10L2 7v6z"/>',
    up: folder + '<path fill="#32ac41" stroke="#268d33" d="M3 11q5-1 5-7H6l4-3 3 4-2-1q0 6-8 7"/>',
    properties: sheet + '<path fill="#edf6ff" stroke="#7f8c99" d="M6.5 9.5h8v6h-8z"/><path stroke="#799abd" d="M8 11.5h5m-5 2h4"/>',
    export: sheet + '<path fill="#62c052" stroke="#288d40" d="M7 10h5V8l4 4-4 4v-2H7z"/>',
    save: '<path fill="#656a76" stroke="#373e48" d="M1.5 1.5h11l2 2v11h-13z"/><path fill="white" d="M4 2h7v4H4zM4 8h8v6H4z"/><path stroke="#5e6673" d="M9 3v2m-4 5.5h6m-6 2h6"/>',
    refresh: sheet + '<path stroke="#329740" stroke-width="1.5" fill="white" d="M12 7a3.5 3.5 0 1 0 0 3"/><path fill="#329740" d="M13 4v4H9z"/>',
    help: '<path stroke="#365997" fill="#4f79c9" d="M2.5.5h11v15h-11z"/><path fill="none" stroke="white" stroke-width="1.7" d="M5.5 5C6 1 12 2 10.5 6L8 9v1m0 1.5v2"/>',
    remove: '<path stroke="#a01c16" stroke-width="4" d="M2 2l12 12M2 14L14 2"/><path stroke="#f6352c" stroke-width="2.5" d="M2 1.5l12 12M2 13.5l12-12"/>',
    scan: screen + glass, rescan: drive + glass,
    adapter: '<path fill="#628862" stroke="#395c3c" d="M1.5 3.5h13v8h-13z"/><path fill="#41484d" d="M4 5h6v5H4z"/><path stroke="#c99d4b" stroke-width="2" d="M4 13h8"/><path stroke="#96a0ab" stroke-width="2" d="M1 2v12"/>',
    cpu: '<path stroke="#3c6049" fill="#6e9c7a" d="M1.5 1.5h13v13h-13z"/><path stroke="#8f9294" fill="#d9dcde" d="M3.5 3.5h9v9h-9z"/><path fill="#eef2f3" d="M4 4h8L4 11z"/>',
    keyboard: '<path fill="#d4d9dd" stroke="#66717c" d="M.5 4.5h15v8H.5z"/><path stroke="#475057" stroke-dasharray="1 1" d="M2 6.5h13m-13 2h13"/><path stroke="#65696d" d="M5 10.5h6"/>',
    mouse: '<rect fill="#b9c2cc" stroke="#596573" x="3.5" y=".5" width="9" height="15" rx="4.5"/><path stroke="#596573" d="M8 1v6M4 7h8"/><path stroke="white" d="M5 5v5"/>',
    audio: '<path stroke="#596775" fill="#a9b3bc" d="M2.5 5.5h3l5-4v13l-5-4h-3z"/><path fill="none" stroke="#536b80" d="M12 4q3 4 0 8M5.5 6v4"/>',
    bluetooth: '<ellipse cx="8" cy="8" rx="5.5" ry="8" fill="#2277cf"/><path fill="none" stroke="white" d="M5 5l6 6-3 2V3l3 2-6 6"/>',
    usb: '<path fill="#b4bbc4" stroke="#5d646c" d="M5.5.5h5v5h-5z"/><path fill="#4c525b" d="M4 5h8v5l-3 2v4H7v-4l-3-2z"/><path stroke="#343a47" d="M7 2v2m2-2v2"/>',
    battery: '<path fill="#63aa49" stroke="#697362" d="M4.5 3.5h7v11h-7zM6 2h4"/><path fill="#e4e6e8" d="M5 4h6v3H5z"/><path stroke="#d9ff92" d="M6 8v6"/>',
    down: '<circle cx="8" cy="8" r="7.2" stroke="#51585a" fill="white"/><path fill="#26282a" d="M6.5 3h3v5H13l-5 5-5-5h3.5z"/>',
    service: `<g transform="translate(-.5 0) scale(.85)">${cog}</g>` + mini(cog),
    pause: '<path stroke="#3e4d62" stroke-width="3" d="M5 3v10m6-10v10"/>',
    restart: '<path fill="#3e4d62" d="M2 3h3v10H2z"/><path fill="#4abb2f" stroke="#398428" d="M8 3l6 5-6 5z"/>',
    string: sheet + '<path fill="white" d="M3 3h10v10H3z"/><path fill="none" stroke="#bd1519" d="M4 7q3-2 3 1v3m0-3q-4 0-3 2t3 0M9 4v7-4q3-2 3 2t-3 1"/>',
    binary: sheet + '<path fill="white" d="M3 3h10v10H3z"/><path fill="none" stroke="#1831b9" d="M4.5 4.5h3v3h-3zM10 4.5h1v3m-6 2h1v3m3-3h3v3H9z"/>',
    viewer: log + mini(warn), custom: folder + mini(filter), logs: folder + mini(log),
    info: '<circle cx="8" cy="8" r="7" stroke="#647999" fill="#e5effb"/><path stroke="#194dab" stroke-width="2.2" d="M8 3.5v2M8 7v5.5"/>',
    failure: '<circle cx="8" cy="8" r="7" fill="#d63323" stroke="#af180c"/><path stroke="white" stroke-width="2" d="M8 3v6m0 1.5v2"/>',
    critical: '<circle cx="8" cy="8" r="7" fill="#952124"/><path stroke="white" stroke-width="2" d="M5 5l6 6m-6 0 6-6"/>',
    policy: '<path fill="#f0deb0" stroke="#958455" d="M4.5 1.5h10v10h-10z"/>' + `<g transform="translate(0 3) scale(.8)">${sheet}</g>`,
    setting: sheet + '<path fill="#41464e" d="M5 3h3v3H5zm0 4h3v3H5z"/>',
  };

  function icon(parent, kind, size = 16, badge = "") {
    const box = ws(parent, "admin-icon", null, "span");
    box.style.width = box.style.height = `${size}px`;
    function draw(art) {
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.setAttribute("viewBox", "0 0 16 16");
      svg.innerHTML = art; // Only closed, local artwork. All scene text is passed to ws.
      box.append(svg);
    }
    if (Object.hasOwn(drawings, kind)) draw(drawings[kind]);
    else wi(box, kind, size);
    if (badge === "warning") draw(mini(drawings.warn));
    if (badge === "disabled") draw(mini(drawings.down));
    return box;
  }

  function toolbar(root, c, t) {
    const registry = c.view === "registry";
    const menu = ws(root, "admin-menu");
    const labels = [t("文件(F)", "File"), registry ? t("编辑(E)", "Edit") : t("操作(A)", "Action"), t("查看(V)", "View")];
    if (registry) labels.push(t("收藏夹(A)", "Favorites"));
    labels.push(t("帮助(H)", "Help"));
    for (const text of labels) ws(menu, "admin-command", text);
    if (registry) return;
    const toolsets = {
      devices: "console | properties | help actions | config | scan | adapter remove down",
      disks: "console | help actions | rescan remove properties up find pane",
      services: "console | properties refresh export | help actions | start stop pause restart",
      events: "up console | help actions",
      policy: "up console | export | help actions | filter",
    };
    const inactive = new Set(["next"]);
    if (["devices", "disks", "services"].includes(c.view)) inactive.add("back");
    if (c.view === "services") {
      const item = c.services.find(row => row.name === c.selected);
      if (!item || item.state === "running" || item.startup === "disabled") inactive.add("start");
      if (!item || item.state === "stopped") inactive.add("stop").add("restart");
      if (!item || item.state !== "running") inactive.add("pause");
    }
    const bar = ws(root, "admin-tools");
    for (const key of `back next | ${toolsets[c.view]}`.split(" ")) {
      if (key === "|") {
        ws(bar, "admin-separator");
        continue;
      }
      const button = ws(bar, "admin-tool");
      if (inactive.has(key)) button.classList.add("muted");
      if ((key === "console" && !["devices", "disks"].includes(c.view)) ||
          (key === "actions" && c.view === "events" && c.width >= 890)) button.classList.add("pressed");
      icon(button, key);
    }
  }

  function treeNode(tree, depth, label, kind, open, current = false, status = "") {
    const row = ws(tree, "admin-node");
    row.style.setProperty("--depth", depth);
    if (depth >= 0) ws(row, "admin-toggle" + (open == null ? "" : open ? " open" : " closed"));
    const entry = ws(row, current ? "admin-entry current" : "admin-entry");
    icon(entry, kind, 16, status);
    ws(entry, "admin-text", label);
    return entry;
  }

  function report(parent, className, headers, rows, t) {
    const pane = ws(parent, "admin-report");
    const table = ws(pane, `admin-table ${className}`);
    const head = ws(table, "admin-head");
    for (const title of headers) ws(head, "admin-column", title);
    for (const {kind, cells, selected} of rows) {
      const row = ws(table, selected ? "admin-row selected" : "admin-row");
      cells.forEach((value, i) => {
        const cell = ws(row, "admin-cell");
        if (i === 0 && kind) icon(cell, kind);
        ws(cell, "admin-text", value ?? "");
      });
    }
    if (!rows.length) ws(pane, "admin-empty", t("此视图中没有可显示的项目。", "There are no items to show in this view."));
    return pane;
  }

  function tabs(parent, labels) {
    const bar = ws(parent, "admin-tabs");
    labels.forEach((label, i) => ws(bar, i ? "admin-tab" : "admin-tab active", label));
  }

  function deviceIcon(category) {
    const classes = [
      [/蓝牙|bluetooth/i, "bluetooth"], [/网络|network/i, "network"], [/磁盘|disk|dvd/i, "drive"],
      [/显示适配|display adapter|控制器|controller/i, "adapter"], [/音频|声音|sound|audio/i, "audio"],
      [/监视器|显示器|monitor|计算机|computer/i, "screen"], [/键盘|keyboard/i, "keyboard"],
      [/鼠标|mice|mouse/i, "mouse"], [/处理器|processor|固件|firmware/i, "cpu"],
      [/电池|batter/i, "battery"], [/安全|security/i, "shield"], [/软件|software/i, "config"],
    ];
    if (/通用串行总线|usb|universal serial bus/i.test(category)) return "usb";
    return classes.find(([pattern]) => pattern.test(category))?.[1] || "adapter";
  }

  function deviceProperties(result, device, t) {
    const panel = ws(result, "device-properties");
    panel.setAttribute("aria-label", t(`${device.name} 属性`, `${device.name} Properties`));
    const labels = [t("常规", "General"), t("驱动程序", "Driver"), t("详细信息", "Details"), t("事件", "Events")];
    const kind = deviceIcon(device.category);
    if (kind === "drive") labels.splice(1, 0, t("策略", "Policies"), t("卷", "Volumes"));
    tabs(panel, labels);
    const page = ws(panel, "device-general");
    const title = ws(page, "device-name");
    icon(title, kind, 32);
    ws(title, "", device.name);
    const fields = ws(page, "device-fields");
    for (const [label, value] of [[t("设备类型:", "Device type:"), device.category],
      [t("制造商:", "Manufacturer:"), device.manufacturer || t("未知", "Unknown")],
      [t("位置:", "Location:"), device.location || t("未知", "Unknown")]]) {
      ws(fields, "", label);
      ws(fields, "", value);
    }
    const box = ws(page, "device-status", null, "fieldset");
    ws(box, "", t("设备状态", "Device status"), "legend");
    const statuses = {
      ok: t("这个设备运转正常。", "This device is working properly."),
      warning: t("此设备工作不正常。", "This device is not working properly."),
      disabled: t("这个设备已被禁用。", "This device is disabled."),
    };
    ws(box, "device-message", device.description || statuses[device.status]);
    const buttons = ws(panel, "device-buttons");
    ws(buttons, "device-button active", t("确定", "OK"));
    ws(buttons, "device-button", t("取消", "Cancel"));
  }

  function devices(body, c, t) {
    const result = ws(body, "admin-result");
    const selected = c.devices.find(item => item.name === c.selected && c.selected);
    const property = c.panel === "properties" && (selected || c.devices[0]);
    const groups = new Map();
    for (const d of c.devices) {
      if (!groups.has(d.category)) groups.set(d.category, []);
      groups.get(d.category).push(d);
    }
    if (!property || c.frame !== "none") {
      const tree = ws(result, "admin-tree device-tree");
      treeNode(tree, 0, c.computer || t("计算机", "Computer"), "computer", true, !selected && !property);
      for (const [category, items] of groups) {
        const kind = deviceIcon(category);
        const open = !selected || items.includes(selected) || items.some(d => d.status !== "ok");
        treeNode(tree, 1, category, kind, open);
        if (!open) continue;
        for (const d of items) {
          const current = d === (property || selected);
          const entry = treeNode(tree, 2, d.name, kind, null, current, d.status);
          entry.classList.add("admin-row");
          entry.classList.toggle("selected", current);
          entry.dataset.status = d.status;
        }
      }
    }
    if (property) {
      deviceProperties(result, property, t);
      if (c.frame === "none") result.querySelector(".device-name").classList.add("admin-row", "selected");
    }
  }

  function capacity(gb) {
    if (gb == null) return "";
    return gb > 0 && gb < 1 ? `${Math.round(gb * 1024)} MB` : `${gb.toFixed(2)} GB`;
  }

  function disks(body, c, t) {
    const result = ws(body, "admin-result");
    const headers = [t("卷", "Volume"), t("布局", "Layout"), t("类型", "Type"), t("文件系统", "File System"),
      t("状态", "Status"), t("容量", "Capacity"), t("可用空间", "Free Space"), t("可用 %", "% Free")];
    const basic = t("基本", "Basic");
    const unallocated = t("未分配", "Unallocated");
    const label = p => [p.name, p.letter && `(${p.letter})`].filter(Boolean).join(" ");
    const selected = p => !!p.letter && p.letter === c.selected;
    const status = p => p.status || {
      efi: t("正常 (EFI 系统分区)", "Healthy (EFI System Partition)"),
      primary: t("正常 (主分区)", "Healthy (Primary Partition)"),
      recovery: t("正常 (恢复分区)", "Healthy (Recovery Partition)"),
    }[p.kind];
    const rows = [];
    for (const d of c.disks) {
      d.partitions.forEach((p, i) => {
        if (p.kind === "unallocated") return;
        const volume = label(p) || t(`(磁盘 ${d.number} 分区 ${i + 1})`, `(Disk ${d.number} partition ${i + 1})`);
        const free = p.size && p.free != null ? `${Math.round(100 * p.free / p.size)} %` : "";
        rows.push({kind: "drive", selected: selected(p), cells: [volume, t("简单", "Simple"), basic,
          p.fs, status(p), capacity(p.size), capacity(p.free), free]});
      });
    }
    report(result, "volume-table", headers, rows, t);
    const map = ws(result, "disk-map");
    for (const d of c.disks) {
      const line = ws(map, "disk-line");
      const info = ws(line, "disk-info");
      const name = ws(info, "disk-name");
      icon(name, "drive", 16, d.online ? "" : "disabled");
      ws(name, "", t(`磁盘 ${d.number}`, `Disk ${d.number}`));
      ws(info, "", `${basic} (${d.style})`);
      ws(info, "", capacity(d.size));
      ws(info, "", d.online ? t("联机", "Online") : t("脱机", "Offline"));
      const track = ws(line, "disk-track");
      for (const p of d.partitions) {
        const block = ws(track, selected(p) ? "partition selected" : "partition");
        block.dataset.kind = p.kind;
        block.style.flexGrow = p.size / d.size * 100;
        const text = ws(block, "partition-text");
        const unused = p.kind === "unallocated";
        if (!unused && label(p)) ws(text, "partition-name admin-text", label(p));
        ws(text, "admin-text", [capacity(p.size), p.fs].filter(Boolean).join(" "));
        ws(text, "admin-text", unused ? unallocated : status(p));
      }
    }
    const legend = ws(map, "disk-legend");
    ws(legend, "disk-unused", unallocated);
    ws(legend, "disk-primary", t("主分区", "Primary partition"));
  }

  // Services and Local Group Policy use the same extended MMC report layout.
  function extended(body, c, t, title, kind, items, headers, rows) {
    const standard = c.panel === "standard";
    const result = ws(body, "admin-result");
    if (c.frame !== "none" && !standard) {
      const strip = ws(result, "admin-band");
      icon(strip, kind);
      ws(strip, "admin-text", title);
    }
    const page = ws(result, "admin-page");
    const services = c.view === "services";
    const info = !standard && ws(page, services ? "service-info" : "policy-info");
    report(page, services ? "service-table" : "policy-table", headers, rows, t);
    if (c.frame !== "none") {
      const bar = ws(result, "admin-bottom-tabs");
      ws(bar, standard ? "" : "active", t("扩展", "Extended"));
      ws(bar, standard ? "active" : "", t("标准", "Standard"));
    }
    if (!info) return;
    const item = items.find(row => row.name === c.selected && c.selected);
    if (!item) {
      ws(info, "", t("选择一个项目以查看其描述。", "Select an item to view its description."));
      return;
    }
    ws(info, "admin-subject", item.name);
    const link = (verb, rest) => {
      const line = ws(info, "admin-link");
      ws(line, "", verb, "span");
      ws(line, "", rest, "span");
    };
    if (services) {
      const suffix = t("此服务", " the service");
      if (item.state === "stopped") {
        if (item.startup !== "disabled") link(t("启动", "Start"), suffix);
      } else {
        link(t("停止", "Stop"), suffix);
        if (item.state === "paused") link(t("继续", "Resume"), suffix);
        link(t("重新启动", "Restart"), suffix);
      }
    } else {
      link(t("编辑", "Edit"), t("策略设置", " policy setting"));
    }
    if (item.description) {
      ws(info, "admin-info-label", t("描述:", "Description:"));
      ws(info, "admin-description", item.description);
    }
  }

  function services(body, c, t) {
    const title = t("服务(本地)", "Services (Local)");
    if (c.frame !== "none") treeNode(ws(body, "admin-tree"), -1, title, "service", null, true);
    const headers = [t("名称", "Name"), t("描述", "Description"), t("状态", "Status"),
      t("启动类型", "Startup Type"), t("登录为", "Log On As")];
    const state = {running: t("正在运行", "Running"), paused: t("已暂停", "Paused"), stopped: ""};
    const startup = {auto: t("自动", "Automatic"), manual: t("手动", "Manual"), disabled: t("禁用", "Disabled"),
      delayed: t("自动(延迟启动)", "Automatic (Delayed Start)")};
    const rows = c.services.map(s => ({kind: "service", selected: !!c.selected && s.name === c.selected,
      cells: [s.name, s.description, state[s.state], startup[s.startup], s.account]}));
    extended(body, c, t, title, "service", c.services, headers, rows);
  }

  function registry(body, c, t) {
    if (c.frame !== "none") {
      const computer = t("计算机", "Computer");
      const parts = c.key.split("\\").filter(Boolean);
      const prefix = /^(computer|计算机)$/i.test(parts[0]) ? parts.shift() : computer;
      const path = ws(body.parentElement, "admin-tools registry-path");
      ws(path, "admin-text", [prefix, ...parts.slice(0, -1)].join("\\"));
      if (parts.length) ws(path, "admin-text", `\\${parts.at(-1)}`);
      body.before(path);
      const tree = ws(body, "admin-tree");
      treeNode(tree, 0, prefix, "screen", true, !parts.length);
      const hives = {HKCR: "HKEY_CLASSES_ROOT", HKCU: "HKEY_CURRENT_USER", HKLM: "HKEY_LOCAL_MACHINE",
        HKU: "HKEY_USERS", HKCC: "HKEY_CURRENT_CONFIG"};
      const key = (parts.shift() || "").toUpperCase();
      const hive = Object.hasOwn(hives, key) ? hives[key] : key;
      const roots = new Set(Object.values(hives));
      if (hive) roots.add(hive);
      for (const name of roots) {
        const active = name === hive;
        treeNode(tree, 1, name, "folder", active && !!parts.length, active && !parts.length);
        if (active) parts.forEach((part, i) => {
          const last = i === parts.length - 1;
          treeNode(tree, i + 2, part, "folder", last ? null : true, last);
        });
      }
    }
    const headers = [t("名称", "Name"), t("类型", "Type"), t("数据", "Data")];
    const rows = c.values.map(value => ({
      kind: /_SZ$|_LINK$/i.test(value.type) ? "string" : "binary",
      selected: !!c.selected && value.name === c.selected,
      cells: [value.name || t("(默认)", "(Default)"), value.type,
        !value.name && !value.data ? t("(数值未设置)", "(value not set)") : value.data],
    }));
    report(ws(body, "admin-result"), "registry-table", headers, rows, t);
  }

  function templateFolders(user, t) {
    const names = [["控制面板", "Control Panel"], ["网络", "Network"], ["开始菜单和任务栏", "Start Menu and Taskbar"],
      ["系统", "System"], ["Windows 组件", "Windows Components"], ["所有设置", "All Settings"]];
    if (user) {
      names.splice(1, 0, ["桌面", "Desktop"]);
      names.splice(3, 0, ["共享文件夹", "Shared Folders"]);
    } else {
      names.splice(2, 0, ["打印机", "Printers"], ["服务器", "Server"]);
    }
    return names.map(pair => t(...pair));
  }

  function policyTree(tree, path, t) {
    const local = t("本地计算机 策略", "Local Computer Policy");
    const parts = path.split(/\s*(?:\\|\/|>|→)\s*/).filter(Boolean);
    if (/^(本地计算机\s*策略|local computer policy)$/i.test(parts[0])) parts.shift();
    const user = /^(用户配置|user configuration)$/i.test(parts[0]);
    const known = user || /^(计算机配置|computer configuration)$/i.test(parts[0]);
    const scope = known ? parts.shift() : null;
    const title = parts.at(-1) || scope || local;
    if (!tree) return title;
    treeNode(tree, -1, local, "policy", null, title === local);
    const branches = [
      [t("软件设置", "Software Settings"), /^(软件设置|software settings)$/i],
      [t("Windows 设置", "Windows Settings"), /^windows\s*(设置|settings)$/i],
      [t("管理模板", "Administrative Templates"), /^(管理模板|administrative templates)$/i],
    ];
    const match = branches.findIndex(([, pattern]) => pattern.test(parts[0]));
    for (const isUser of [false, true]) {
      const active = isUser === user && !!(scope || parts.length);
      const label = isUser ? t("用户配置", "User Configuration") : t("计算机配置", "Computer Configuration");
      treeNode(tree, 0, active && scope ? scope : label, isUser ? "user" : "computer", active, active && !parts.length);
      if (!active) continue;
      const branch = match < 0 ? 2 : match;
      branches.forEach(([name], i) => {
        const current = i === branch && !!parts.length;
        const children = current ? parts.slice(match < 0 ? 0 : 1) : [];
        treeNode(tree, 1, current && match >= 0 ? parts[0] : name, "folder", i ? !!children.length : null,
          current && !children.length);
        if (!children.length) return;
        const [first, ...rest] = children;
        const folders = i === 2 ? templateFolders(user, t) : [];
        for (const child of folders.includes(first) ? folders : [first]) {
          const activeChild = child === first;
          const expanded = activeChild ? rest.length > 0 : false;
          const leaf = (activeChild && !expanded) || child === t("所有设置", "All Settings");
          treeNode(tree, 2, child, "folder", leaf ? null : expanded, activeChild && !rest.length);
          if (activeChild) rest.forEach((part, j) => {
            const last = j === rest.length - 1;
            treeNode(tree, j + 3, part, "folder", last ? null : true, last);
          });
        }
      });
    }
    return title;
  }

  function policy(body, c, t) {
    const title = policyTree(c.frame !== "none" && ws(body, "admin-tree"), c.policyPath, t);
    const headers = [t("设置", "Setting"), t("状态", "State"), t("注释", "Comment")];
    const states = {enabled: t("已启用", "Enabled"), disabled: t("已禁用", "Disabled"),
      unset: t("未配置", "Not configured")};
    const rows = c.policies.map(p => ({kind: "setting", selected: !!c.selected && p.name === c.selected,
      cells: [p.name, states[p.state], p.comment || t("否", "No")]}));
    extended(body, c, t, title, "folder", c.policies, headers, rows);
  }

  function eventTree(tree, log, t) {
    const logs = [["应用程序", "Application"], ["安全", "Security"], ["安装", "Setup"],
      ["系统", "System"], ["转发事件", "Forwarded Events"]];
    const key = log.toLowerCase().replaceAll(" ", "");
    const index = logs.findIndex(pair => pair.some(label => label.toLowerCase().replaceAll(" ", "") === key));
    const custom = index < 0 && !!log;
    treeNode(tree, -1, t("事件查看器(本地)", "Event Viewer (Local)"), "viewer");
    treeNode(tree, 0, t("自定义视图", "Custom Views"), "custom", false);
    treeNode(tree, 0, t("Windows 日志", "Windows Logs"), "logs", !custom, !log);
    if (!custom) logs.forEach((pair, i) => treeNode(tree, 1, t(...pair), "log", null, i === index));
    treeNode(tree, 0, t("应用程序和服务日志", "Applications and Services Logs"), "folder", custom);
    if (custom) treeNode(tree, 1, log, "log", null, true);
    treeNode(tree, 0, t("订阅", "Subscriptions"), "logs");
  }

  function eventActions(body, title, selection, t) {
    const pane = ws(body, "admin-actions");
    ws(pane, "admin-actions-title", t("操作", "Actions"));
    const items = [
      ["folder", t("打开保存的日志...", "Open Saved Log...")], ["filter", t("创建自定义视图...", "Create Custom View...")],
      ["", t("导入自定义视图...", "Import Custom View...")], null, ["", t("清除日志...", "Clear Log...")],
      ["filter", t("筛选当前日志...", "Filter Current Log...")], ["properties", t("属性", "Properties")],
      ["find", t("查找...", "Find...")], ["save", t("将所有事件另存为...", "Save All Events As...")],
      ["", t("将任务附加到此日志...", "Attach a Task To this Log...")], null, ["", t("查看", "View"), true],
    ];
    const detail = [["properties", t("事件属性", "Event Properties")],
      ["config", t("将任务附加到此事件...", "Attach Task To This Event...")],
      ["sheet", t("复制", "Copy"), true], ["save", t("保存选定的事件...", "Save Selected Events...")]];
    for (const [label, commands] of [[title, items], [selection, detail]]) {
      ws(pane, "admin-topic admin-text", label);
      for (const command of [...commands, null, ["refresh", t("刷新", "Refresh")], null, ["help", t("帮助", "Help"), true]]) {
        if (!command) {
          ws(pane, "admin-rule");
          continue;
        }
        const [kind, name, more] = command;
        const line = ws(pane, more ? "admin-action more" : "admin-action");
        if (kind) icon(line, kind);
        else ws(line, "admin-icon");
        ws(line, "admin-text", name);
      }
    }
  }

  function levelIcon(level) {
    if (/^(1|critical|关键|严重)$/i.test(level)) return "critical";
    if (/^(2|error|错误)$/i.test(level)) return "failure";
    if (/^(3|warn(ing)?|警告)$/i.test(level)) return "warn";
    if (/^(4|5|info(rmation)?|verbose|信息|详细)$/i.test(level)) return "info";
    if (/审核|audit/i.test(level)) return "lock";
    return "log";
  }

  function events(body, c, t) {
    const event = c.events[c.current];
    const title = c.log || t("Windows 日志", "Windows Logs");
    const selection = t(`事件 ${event.id}，${event.source}`, `Event ${event.id}, ${event.source}`);
    if (c.frame !== "none") eventTree(ws(body, "admin-tree"), c.log, t);
    const result = ws(body, "admin-result");
    const bar = ws(result, "event-band");
    ws(bar, "admin-text", title);
    ws(bar, "", t(`事件数: ${c.events.length}`, `Number of events: ${c.events.length}`));
    const headers = [t("级别", "Level"), t("日期和时间", "Date and Time"), t("来源", "Source"),
      t("事件 ID", "Event ID"), t("任务类别", "Task Category")];
    const rows = c.events.map((e, i) => ({kind: levelIcon(e.level), selected: i === c.current,
      cells: [e.level, e.time, e.source, e.id, e.category]}));
    report(result, "event-table", headers, rows, t);
    const detail = ws(result, "event-detail");
    ws(detail, "event-selection admin-text", selection);
    tabs(detail, [t("常规", "General"), t("详细信息", "Details")]);
    const general = ws(detail, "event-general");
    ws(general, "admin-event-message", event.message);
    const fields = ws(general, "event-fields");
    for (const [label, value] of [[t("日志名称:", "Log Name:"), event.log || c.log], [t("记录时间:", "Logged:"), event.time],
      [t("来源:", "Source:"), event.source], [t("计算机:", "Computer:"), event.machine || c.computer],
      [t("事件 ID:", "Event ID:"), event.id], [t("级别:", "Level:"), event.level]]) {
      ws(fields, "", label);
      ws(fields, "", value);
    }
    if (c.frame !== "none" && c.width >= 890) eventActions(body, title, selection, t);
  }

  window.buildClientAdmin = (host, c) => {
    const t = (zh, en) => c.locale === "en-US" ? en : zh;
    const titles = {
      devices: t("设备管理器", "Device Manager"), disks: t("磁盘管理", "Disk Management"),
      services: t("服务", "Services"), registry: t("注册表编辑器", "Registry Editor"),
      events: t("事件查看器", "Event Viewer"), policy: t("本地组策略编辑器", "Local Group Policy Editor"),
    };
    const root = ws(host, `client-admin admin-${c.view}`);
    root.setAttribute("aria-label", titles[c.view]);
    root.lang = c.locale;
    root.dataset.version = c.version;
    root.dataset.frame = c.frame;
    if (c.frame === "workspace") toolbar(root, c, t);
    const body = ws(root, "admin-body");
    ({devices, disks, services, registry, events, policy})[c.view](body, c, t);
    if (c.frame !== "none" && c.view !== "registry") {
      const status = ws(root, "admin-status");
      const count = c.view === "policy" ? t(`${c.policies.length} 个设置`, `${c.policies.length} setting(s)`) : "";
      ws(status, "admin-text", count);
      ws(status, "");
      ws(status, "");
    }
  };
})();
