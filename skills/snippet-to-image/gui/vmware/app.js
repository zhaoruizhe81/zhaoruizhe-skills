"use strict";

(() => {
  const workspace = document.getElementById("workspace");
  const indicators = ["disk", "cdrom", "cdrom2", "floppy", "network", "usb", "sound"];
  const devices = new Set(["memory", "cpu", "display", ...indicators]);
  const states = {
    off: ["已关机", "开启此虚拟机"],
    suspended: ["已挂起", "恢复此虚拟机"],
    running: ["正在运行", "挂起此虚拟机"],
  };

  function add(parent, className, text) {
    const node = document.createElement("div");
    node.className = className;
    if (text != null) node.textContent = text;
    parent.append(node);
    return node;
  }

  function icon(name, className = "vm-icon", viewBox = "0 0 20 20") {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("class", className);
    svg.setAttribute("viewBox", viewBox);
    svg.setAttribute("aria-hidden", "true");
    const use = document.createElementNS(ns, "use");
    use.setAttribute("href", `#vm-${name}`);
    svg.append(use);
    return svg;
  }

  window.vmDeviceIcon = id => icon(devices.has(id) ? id : "display", "vm-icon device-icon");

  function machineIcon(state) {
    return icon(Object.hasOwn(states, state) ? state : "off");
  }

  function header({state, view, showLibrary}) {
    const row = add(workspace, "vm-header");
    const menu = add(row, "menubar");
    for (const label of ["文件(F)", "编辑(E)", "查看(V)", "虚拟机(M)", "选项卡(T)", "帮助(H)"]) {
      add(menu, "menu-item", label);
    }
    const bar = add(row, "toolbar");
    const running = state === "running";
    const power = running ? "pause" : "play";
    const tools = [power, "|", "send", "|", "snapshot", "revert", "snapshots", "|",
                   "sidebar", "footer", "fit", "|", "terminal", "|", "expand"];
    for (const name of tools) {
      if (name === "|") {
        add(bar, "vm-separator");
        continue;
      }
      const button = add(bar, `vm-tool ${name}`);
      button.append(icon(name));
      if (name === power || name === "expand") add(button, "vm-down");
      if ((name === "sidebar" && showLibrary !== false) || (name === "terminal" && view === "console")) {
        button.classList.add("pressed");
      }
      if (name === "revert" || (!running && ["send", "terminal", "expand"].includes(name))) {
        button.classList.add("disabled");
      }
    }
  }

  function library(parent, config) {
    const pane = add(parent, "library");
    add(add(pane, "library-title", "库"), "vm-close");
    const search = add(pane, "library-search");
    search.append(icon("search"));
    add(search, "vm-ellipsis", "在此处键入内容...");
    add(search, "vm-down");

    const tree = add(add(pane, "library-box"), "library-tree");
    const root = add(tree, "library-root");
    add(root, "vm-minus");
    root.append(icon("display"));
    add(root, "vm-ellipsis", "我的计算机");
    for (const item of config.library) {
      const selected = item.name === config.name;
      const row = add(tree, selected ? "machine selected" : "machine");
      row.append(machineIcon(selected ? config.state : item.state));
      add(row, "machine-name vm-ellipsis", item.name);
    }
  }

  function tabs(parent, config) {
    const bar = add(parent, "tabs");
    const home = add(bar, "tab home");
    home.append(icon("home"));
    add(home, "tab-name", "主页");
    add(home, "vm-close");
    for (const item of config.tabs) {
      const active = item.name === config.name;
      const tab = add(bar, active ? "tab active" : "tab");
      tab.append(machineIcon(active ? config.state : item.state));
      add(tab, "tab-name vm-ellipsis", item.name);
      add(tab, "vm-close");
    }
  }

  function statusBar({state, view, devices, connected}) {
    const bar = add(workspace, "status-bar");
    const running = state === "running";
    const captured = running && view === "console";
    add(bar, "vm-hint vm-ellipsis", captured ? "要返回到您的计算机，请按 Ctrl+Alt。" : "");
    if (running) {
      for (const {id} of devices) {
        if (!indicators.includes(id)) continue;
        const indicator = add(bar, "vm-indicator");
        if (id === "disk" || (id === "network" && connected !== false)) indicator.classList.add("connected");
        indicator.append(window.vmDeviceIcon(id));
      }
    }
    add(bar, running ? "vm-note lit" : "vm-note").append(icon("note"));
    add(bar, "vm-grip");
  }

  function section(parent, className, title) {
    const panel = add(parent, className);
    add(panel, "vm-section-title", title);
    return panel;
  }

  function summary(parent, config) {
    const {name, state, description, path, compatibility, ip, screen} = config;
    const [status, action] = states[state];
    const panel = add(parent, "summary");
    const title = add(panel, "vm-title");
    title.append(machineIcon(state));
    add(title, "vm-ellipsis", name);

    const body = add(panel, "summary-body");
    const sidebar = add(body, "summary-sidebar");
    const actions = add(sidebar, "vm-actions");
    const power = add(actions, "vm-action", action);
    power.prepend(icon(state === "running" ? "pause" : "play"));
    if (config.annotateStart === true && state === "off") add(power, "start-arrow");
    add(actions, "vm-action", "编辑虚拟机设置").prepend(icon("edit"));
    const list = section(sidebar, "devices", "设备");
    for (const {id, label, value} of config.devices) {
      const item = add(list, "vm-device");
      item.append(window.vmDeviceIcon(id));
      add(item, "device-label vm-ellipsis", label);
      add(item, "device-value vm-ellipsis", value);
    }
    const notes = section(sidebar, "description", "描述");
    add(notes, description ? "vm-description" : "vm-description placeholder",
        description || "在此处键入对该虚拟机的描述。");

    const right = add(body, "summary-main");
    const preview = add(add(right, "preview-area"), "preview");
    if (screen) {
      if (!/^data:image\//i.test(screen)) throw new Error("VMware 预览仅支持内嵌图片");
      const image = document.createElement("img");
      image.alt = "";
      image.src = screen;
      preview.append(image);
    } else {
      preview.append(icon("glass", "vm-glass", "0 0 1000 750"));
    }
    const details = section(right, "details", "虚拟机详细信息");
    const rows = [["状态", status], ["配置文件", path], ["硬件兼容性", compatibility],
                  ["主 IP 地址", ip || "网络信息不可用"]];
    for (const [label, value] of rows) {
      const row = add(details, "vm-detail");
      add(row, "detail-label", `${label}:`);
      add(row, "detail-value", value);
    }
  }

  // Scroll only the tab strip and the library, never the guest display.
  function showSelection() {
    const tab = workspace.querySelector(".tabs .tab.active");
    if (tab) tab.parentElement.scrollLeft = tab.offsetLeft + tab.offsetWidth - tab.parentElement.clientWidth;
    const tree = workspace.querySelector(".library-tree");
    if (!tree) return;
    if ([...tree.querySelectorAll(".machine-name")].some(el => el.scrollWidth > el.clientWidth)) {
      tree.parentElement.classList.add("has-overflow");
    }
    const selected = tree.querySelector(".machine.selected");
    if (selected) tree.scrollTop = selected.offsetTop + selected.offsetHeight - tree.clientHeight;
  }

  window.renderVMware = async config => {
    const {view, width = 1280, frame = "workspace"} = config;
    workspace.replaceChildren();
    workspace.style.width = `${width}px`;
    let warnings = [];
    if (view === "settings") {
      window.buildSettings(workspace, config);
    } else {
      if (frame === "workspace") header(config);
      const body = add(workspace, "vm-body");
      if (frame === "workspace" && config.showLibrary !== false) library(body, config);
      const session = add(body, frame === "none" ? "vm-session" : "vm-session framed");
      if (frame !== "none") tabs(session, config);
      if (view === "console") {
        warnings = await window.buildConsole(add(session, "console-host"), config);
      } else {
        summary(session, config);
      }
      if (frame !== "none") statusBar(config);
    }
    await Promise.all([document.fonts.ready, ...Array.from(workspace.querySelectorAll("img"), img => img.decode())]);
    if (view !== "settings" && frame !== "none") showSelection();
    return warnings;
  };
})();
