"use strict";

(() => {
  function add(parent, className, text, tag = "div") {
    const node = document.createElement(tag);
    node.className = className;
    if (text != null) node.textContent = text;
    parent.append(node);
    return node;
  }

  function group(panel, title) {
    const box = add(panel, "vm-group", null, "fieldset");
    add(box, "vm-legend", title, "legend");
    return box;
  }

  function label(parent, text) {
    const [before, key, after] = text.split(/\(([A-Z])\)/);
    const caption = add(parent, "vm-caption", before, "span");
    if (key) {
      caption.append("(");
      add(caption, "vm-key", key, "u");
      caption.append(")", after);
    }
  }

  function button(parent, text, disabled = false) {
    const node = add(parent, "vm-button");
    if (disabled) node.classList.add("disabled");
    label(node, text);
    return node;
  }

  function choice(parent, type, text, checked, disabled = false) {
    const node = add(parent, `vm-choice ${type}`);
    if (checked) node.classList.add("checked");
    if (disabled) node.classList.add("disabled");
    label(node, text);
  }

  function combo(parent, value, disabled = false) {
    const field = add(parent, disabled ? "vm-combo disabled" : "vm-combo");
    add(field, "vm-value", value);
  }

  function status(panel, config) {
    const box = group(panel, "设备状态");
    const active = config.state === "running";
    choice(box, "check", "已连接(C)", active && config.connected, !active);
    choice(box, "check", "启动时连接(O)", config.connectAtPowerOn);
  }

  function cdrom(panel, config) {
    status(panel, config);
    const box = group(panel, "连接");
    const iso = Boolean(config.iso);
    choice(box, "radio", "使用物理驱动器(P):", !iso);
    combo(add(box, "vm-indent"), "自动检测", iso);
    choice(box, "radio", "使用 ISO 映像文件(M):", iso);
    const file = add(box, "vm-indent vm-file");
    combo(file, config.iso, !iso);
    const browse = button(file, "浏览(B)...", !iso);
    if (iso) browse.classList.add("focused");
    button(add(panel, "vm-buttons"), "高级(V)...");
  }

  function network(panel, config) {
    status(panel, config);
    const box = group(panel, "网络连接");
    const mode = config.network;
    choice(box, "radio", "桥接模式(B): 直接连接物理网络", mode === "bridged");
    choice(add(box, "vm-indent"), "check", "复制物理网络连接状态(P)", false, mode !== "bridged");
    choice(box, "radio", "NAT 模式(N): 用于共享主机的 IP 地址", mode === "nat");
    choice(box, "radio", "仅主机模式(H): 与主机共享的专用网络", mode === "host-only");
    choice(box, "radio", "自定义(U): 特定虚拟网络", mode === "custom");
    combo(add(box, "vm-indent"), config.vmnet, mode !== "custom");
    choice(box, "radio", "LAN 区段(L):", false);
    combo(add(box, "vm-indent"), "", true);
    const buttons = add(panel, "vm-buttons");
    button(buttons, "LAN 区段(S)...");
    button(buttons, "高级(V)...");
  }

  function disk(panel, config) {
    add(group(panel, "磁盘文件"), "vm-value vm-disk-path", config.diskPath);
    const capacity = group(panel, "容量");
    add(capacity, "vm-space", "当前大小: —");
    add(capacity, "vm-space", "系统可用空间: —");
    add(capacity, "vm-space", `最大大小: ${config.disk} GB`);
    const tools = group(panel, "磁盘实用工具");
    const locked = config.state !== "off";
    for (const [hint, action] of [
      ["将该虚拟机磁盘映射到本地卷。", "映射(M)..."],
      ["整理文件碎片并整合可用空间。", "碎片整理(D)"],
      ["扩展磁盘容量。", "扩展(E)..."],
      ["压缩磁盘以回收未使用的空间。", "压缩(C)"],
    ]) {
      const row = add(tools, "vm-utility");
      add(row, "vm-utility-text", hint);
      button(row, action, locked);
    }
    button(add(panel, "vm-buttons"), "高级(V)...", locked);
  }

  function cpu(panel, config) {
    const locked = config.state !== "off";
    const box = group(panel, "处理器");
    const fields = add(box, locked ? "vm-processors disabled" : "vm-processors");
    label(fields, "处理器数量(P):");
    combo(fields, config.processors, locked);
    label(fields, "每个处理器的内核数量(C):");
    combo(fields, config.cores, locked);
    label(fields, "处理器内核总数:");
    add(fields, "vm-total", config.processors * config.cores);
    const engine = group(panel, "虚拟化引擎");
    choice(engine, "check", "虚拟化 Intel VT-x/EPT 或 AMD-V/RVI(V)", config.virtualize, locked);
    choice(engine, "check", "虚拟化 CPU 性能计数器(U)", false, locked);
    choice(engine, "check", "虚拟化 IOMMU (IO 内存管理单元)(I)", false, locked);
  }

  function memory(panel, config) {
    const box = group(panel, "内存");
    if (config.state !== "off") box.classList.add("disabled");
    add(box, "vm-memory-note", "指定分配给此虚拟机的内存量。内存大小必须为 4 MB 的倍数。");
    const amount = add(box, "vm-amount");
    label(amount, "此虚拟机的内存(M):");
    const spin = add(amount, "vm-spin", config.memory);
    add(spin, "vm-arrows");
    amount.append("MB");

    // Each interval doubles the allocation, including the step from 512 MB to 1 GB.
    const allocation = Math.log2(config.memory);
    const high = Math.max(17, Math.ceil(allocation));
    const low = Math.min(2, Math.floor(allocation));
    const chart = add(box, "vm-memory-chart");
    const scale = add(chart, "vm-memory-scale");
    for (let i = high; i >= low; i--) {
      add(scale, "vm-tick", i >= 10 ? `${2 ** (i - 10)} GB` : `${2 ** i} MB`);
    }
    const track = add(scale, "vm-track");
    const thumb = add(track, "vm-thumb");
    thumb.style.top = `${100 * (high - allocation) / (high - low)}%`;
    const legend = add(chart, "vm-memory-key");
    const max = add(legend, "vm-max", "最大建议内存");
    add(max, "vm-warning", "(超出此大小可能发生内存交换。)");
    add(legend, "vm-recommended", "建议内存");
    add(legend, "vm-min", "建议的最小客户机操作系统内存");
  }

  function devices(sheet, config, panelFocus) {
    const left = add(sheet, "vm-device-list");
    const table = add(left, "vm-device-table");
    const heading = add(table, "vm-device-heading");
    add(heading, "vm-column", "设备");
    add(heading, "vm-column", "摘要");
    for (const {id, label, value} of config.devices) {
      const row = add(table, "device-row");
      row.dataset.device = id;
      if (id === config.device) {
        row.classList.add("selected");
        if (!panelFocus) row.classList.add("focused");
      }
      const cell = add(row, "vm-device-name");
      add(cell, "vm-device-icon").append(window.vmDeviceIcon(id));
      add(cell, "vm-value", label);
      add(row, "vm-value", value);
    }
    const buttons = add(left, "vm-buttons");
    button(buttons, "添加(A)...", config.state === "suspended");
    const fixed = ["memory", "cpu", "display"].includes(config.device);
    button(buttons, "移除(R)", fixed || config.state === "suspended" ||
      (config.state === "running" && config.device === "network"));
  }

  const views = {memory, cpu, disk, cdrom, network};
  window.buildSettings = (workspace, config) => {
    const root = add(workspace, "vm-settings");
    let sheet = root;
    if (config.frame !== "none") {
      const dialog = add(root, "vm-dialog");
      const tabs = add(dialog, "vm-tabs");
      add(tabs, "vm-tab selected", "硬件");
      add(tabs, "vm-tab", "选项");
      sheet = add(dialog, "vm-sheet");
      const browse = config.device === "cdrom" && config.iso;
      devices(sheet, config, browse || (config.device === "memory" && config.state === "off"));
      const actions = add(dialog, "vm-buttons vm-dialog-actions");
      const ok = button(actions, "确定");
      if (!browse) ok.classList.add("default");
      button(actions, "取消");
      button(actions, "帮助");
    }
    const panel = add(sheet, "device-panel");
    panel.dataset.device = config.device;
    views[config.device](panel, config);
  };
})();
