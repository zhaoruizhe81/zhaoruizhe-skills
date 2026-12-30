"use strict";

(() => {
  // Server Manager uses its own flat, two-tone glyphs, including on red tiles.
  // Paths are in a 20-unit square, foreground first, lighter detail second.
  const glyphs = {
    dashboard: ["M0 1h20v4H0zM6 6h6v6H6zM13 13h7v6h-7z", "M0 6h5v13H0zM13 6h7v6h-7zM6 13h6v6H6z"],
    local: ["M5.5 0h9v4h-9zM5.5 5h9v15h-9z"],
    all: ["M0 0h10v4H0zM0 5h10v15H0z", "M11 5h9v4h-9zM11 10h9v10h-9z"],
    file: ["M11 9h6v3h3v8h-9zM18 9l2 2h-2z", "M0 1Q0 0 1 0h6v3L6 4H0zM0 5h7l1-2h10q2 0 2 2v5l-2-2h-8v8H0z"],
    ad: ["M5.5 3h9v3h-9zM5.5 7h9v13h-9z", "M0 0h8v2H4.5v2H0zM0 5h4.5v11H0zM12 0h8v4h-4.5V2H12zM15.5 5H20v11h-4.5z"],
    dns: ["M1 11h18v8H1zM3 13v3h6v-3zM10 13v3h7v-3z",
          "M10 0A6 6 0 0 0 5.5 10h9A6 6 0 0 0 10 0M6 3l2-1 1 2 2 1-1 2 1 2H9L8 6 6 5zM12 2l2 1 1 3-1 2-2-1 1-2-2-1zM4 14h4v1H4zM11 14h5v1h-5z"],
    dhcp: ["M3.3.5a4 4 0 0 1 2.8 7L6 18a1.6 1.6 0 0 1-3.2 0l.1-10.4A4 4 0 0 1 .7 4l2 1.8 2.4-2zM4 17v1.3h1V17z",
           "M10 1h8v3h-8zM10 5h8v10h-8zM13 15h2v2h3v2h-8v-2h3zM9 17v2H8v-2zM19 17h1v2h-1z"],
    iis: ["M0 1h9v3H0zM0 5h9v1a7.5 7.5 0 0 0 0 13H0z",
          "M13.5 6a6.5 6.5 0 1 1 0 13 6.5 6.5 0 1 1 0-13M9 10l2-2h2v1.5l2 1-1 2-1 1 1 3h-2l-1-4-2-1zM15 8l3 2v3l-2-1-1-1 1-1z"],
    up: ["M10 0a10 10 0 1 1 0 20 10 10 0 1 1 0-20M10 2a8 8 0 1 0 0 16 8 8 0 1 0 0-16M10 4l5 5h-3v6H8V9H5z"],
    back: ["M10 0a10 10 0 1 1 0 20 10 10 0 1 1 0-20M10 1a9 9 0 1 0 0 18 9 9 0 1 0 0-18M3.5 10L9 4.7h3.4L8.1 8.8h8.2v2.4H8.1l4.3 4.1H9z"],
    refresh: ["M10 0a10 10 0 1 1 0 20 10 10 0 1 1 0-20M10 1.2a8.8 8.8 0 1 0 0 17.6 8.8 8.8 0 1 0 0-17.6M5.6 8a4.8 4.8 0 0 1 7.8-1.5L15 5v4.5h-4.5l1.7-1.7A3 3 0 0 0 7.4 8zM14.4 12a4.8 4.8 0 0 1-7.8 1.5L5 15v-4.5h4.5l-1.7 1.7a3 3 0 0 0 4.8-.2z"],
    flag: ["M2 0h2.5v20H2zM5 1h11L5 11z"],
    more: ["M5 1l11 9-11 9zM7 5v10l6-5z"],
    checked: ["M1 10l3-3 4 5 8-11h4L9 19H7z"],
    partial: ["M2 2h16v16H2z"],
  };

  function glyph(parent, key, style = "") {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 20 20");
    svg.setAttribute("class", `sm-glyph ${style}`);
    svg.setAttribute("fill-rule", "evenodd");
    for (const d of glyphs[key]) {
      const path = document.createElementNS(ns, "path");
      path.setAttribute("d", d);
      svg.append(path);
    }
    parent.append(svg);
  }

  function toolbar(parent, zh) {
    const bar = ws(parent, "manager-bar");
    const history = ws(bar, "sm-history");
    glyph(history, "back", "sm-back");
    glyph(history, "back", "sm-forward");
    ws(history, "sm-down");
    const crumb = ws(bar, "sm-breadcrumb");
    ws(crumb, "sm-home", zh ? "服务器管理器" : "Server Manager");
    ws(crumb, "sm-crumb-arrow");
    ws(crumb, "sm-location", zh ? "仪表板" : "Dashboard");
    const tools = ws(bar, "sm-tools");
    ws(tools, "sm-down");
    glyph(tools, "refresh", "sm-refresh");
    ws(tools, "sm-divider");
    glyph(tools, "flag", "sm-flag");
    const menu = ws(bar, "sm-menu");
    const labels = zh ? ["管理(M)", "工具(T)", "视图(V)", "帮助(H)"] : ["Manage", "Tools", "View", "Help"];
    for (const label of labels) ws(menu, "sm-command", label);
  }

  function quickStart(parent, zh) {
    ws(parent, "sm-heading", zh ? "欢迎使用服务器管理器" : "WELCOME TO SERVER MANAGER");
    const quick = ws(parent, "quick-start");
    const tabs = ws(quick, "sm-tabs");
    const names = zh ? ["快速启动(Q)", "新增功能(W)", "了解详细信息(L)"] : ["QUICK START", "WHAT'S NEW", "LEARN MORE"];
    for (const name of names) ws(tabs, "sm-tab", name);
    const actions = ws(quick, "sm-actions");
    const links = zh ? ["配置此本地服务器", "添加角色和功能", "添加要管理的其他服务器", "创建服务器组", "将此服务器连接到云服务"]
                     : ["Configure this local server", "Add roles and features", "Add other servers to manage",
                        "Create a server group", "Connect this server to cloud services"];
    links.forEach((label, index) => {
      const action = ws(actions, "sm-action");
      ws(action, "sm-number", index + 1);
      ws(action, "sm-link", label);
    });
    ws(actions, "sm-hide", zh ? "隐藏" : "Hide");
  }

  function tile(parent, card, label, zh) {
    const metrics = zh ? {events: "事件", services: "服务", performance: "性能", bpa: "BPA 结果"}
                       : {events: "Events", services: "Services", performance: "Performance", bpa: "BPA results"};
    const alert = Object.keys(metrics).some(key => card[key] > 0);
    const panel = ws(parent, alert ? "role-card sm-alert" : "role-card");
    const head = ws(panel, "sm-card-head");
    glyph(head, card.key);
    ws(head, "sm-card-title", label);
    ws(head, "sm-count", card.count);
    const status = ws(panel, "sm-metric");
    glyph(status, "up", "sm-up");
    ws(status, "sm-caption", zh ? "可管理性" : "Manageability");
    for (const [key, name] of Object.entries(metrics)) {
      if (card.key === "file" && key === "services" && card.services == null) continue;
      const row = ws(panel, "sm-metric");
      if (card[key] > 0) ws(row, "sm-alert-count", card[key]);
      ws(row, "sm-caption", name);
    }
  }

  function dashboard(host, c, zh) {
    const root = ws(host, "sm-dashboard");
    if (c.frame === "workspace") toolbar(root, zh);
    const body = ws(root, "sm-body");
    const labels = {
      dashboard: zh ? "仪表板" : "Dashboard", local: zh ? "本地服务器" : "Local Server",
      all: zh ? "所有服务器" : "All Servers", ad: "AD DS", dhcp: "DHCP", dns: "DNS",
      file: zh ? "文件和存储服务" : "File and Storage Services", iis: "IIS",
    };
    const cards = new Map(c.cards.map(card => [card.key, card]));
    const roles = ["ad", "dhcp", "dns", "file", "iis"].filter(key => cards.has(key));
    const groups = ["local", "all"].filter(key => cards.has(key));
    // The navigation lists servers first. The tile pane lists roles first.
    if (c.frame !== "none") {
      const nav = ws(body, "manager-nav");
      for (const key of ["dashboard", ...groups, ...roles]) {
        const row = ws(nav, "sm-nav-row");
        glyph(row, key);
        ws(row, "sm-nav-label", labels[key]);
        if (key === "file") glyph(row, "more", "sm-more");
      }
    }
    const main = ws(body, "sm-main");
    quickStart(main, zh);
    const area = ws(main, "role-cards");
    ws(area, "sm-heading", zh ? "角色和服务器组" : "ROLES AND SERVER GROUPS");
    const totals = ws(area, "sm-totals");
    ws(totals, "sm-total", `${zh ? "角色" : "Roles"}: ${roles.length}`);
    ws(totals, "sm-total", `${zh ? "服务器组" : "Server groups"}: ${Number(cards.has("all"))}`);
    if (cards.has("all")) ws(totals, "sm-total", `${zh ? "服务器总数" : "Servers total"}: ${cards.get("all").count}`);
    const grid = ws(area, "sm-tiles");
    for (const key of [...roles, ...groups]) tile(grid, cards.get(key), labels[key], zh);
  }

  const roleNames = {
    ad: ["Active Directory 域服务", "Active Directory Domain Services"],
    dhcp: ["DHCP 服务器", "DHCP Server"], dns: ["DNS 服务器", "DNS Server"],
    iis: ["Web 服务器(IIS)", "Web Server (IIS)"], file: ["文件和存储服务", "File and Storage Services"],
    gpmc: ["组策略管理", "Group Policy Management"],
  };

  // The wizard sorts translated role names, so the two lists differ in order.
  const serverRoles = [
    ["Active Directory Rights Management Services", "Active Directory 联合身份验证服务", "Active Directory 轻型目录服务",
     "ad", "Active Directory 证书服务", "dhcp", "dns", "Hyper-V", "iis", "Windows Server 更新服务", "Windows 部署服务",
     "传真服务器", "打印和文件服务", "批量激活服务", "设备运行状况证明", "网络策略和访问服务", "网络控制器", "file", "远程访问",
     "远程桌面服务", "主机保护者服务"],
    ["Active Directory Certificate Services", "ad", "Active Directory Federation Services", "Active Directory Lightweight Directory Services",
     "Active Directory Rights Management Services", "Device Health Attestation", "dhcp", "dns", "Fax Server", "file", "Host Guardian Service",
     "Hyper-V", "Network Controller", "Network Policy and Access Services", "Print and Document Services", "Remote Access",
     "Remote Desktop Services", "Volume Activation Services", "iis", "Windows Deployment Services", "Windows Server Update Services"],
  ];

  // Group Policy Management is selected on the Features page of this wizard.
  const features = [
    ["Windows PowerShell", "Windows Server 备份", "Windows Server 迁移工具", "Windows 进程激活服务", "Windows 生物识别框架",
     "Windows 搜索服务", "WINS 服务器", "XPS 查看器", "故障转移群集", "后台智能传输服务(BITS)",
     "简单网络管理协议(SNMP)服务", "媒体基础", "网络负载平衡", "网络虚拟化", "无线 LAN 服务", "消息队列", "远程差分压缩",
     "远程服务器管理工具", "增强存储", "gpmc"],
    [".NET Framework 3.5 Features", ".NET Framework 4.7 Features", "Background Intelligent Transfer Service (BITS)",
     "BitLocker Drive Encryption", "BitLocker Network Unlock", "BranchCache", "Client for NFS", "Containers", "Data Center Bridging",
     "Direct Play", "Enhanced Storage", "Failover Clustering", "gpmc", "Host Guardian Hyper-V Support", "I/O Quality of Service (QoS)",
     "IIS Hostable Web Core", "Internet Printing Client", "IP Address Management (IPAM) Server", "iSNS Server service"],
  ];

  const descriptions = {
    ad: ["Active Directory 域服务(AD DS)存储有关网络上的对象的信息，并向用户和网络管理员提供这些信息。AD DS 使用域控制器，向网络用户授予通过单个登录进程访问网络上任意位置的允许资源的权限。",
         "Active Directory Domain Services (AD DS) stores information about objects on the network and makes this information available to users and network administrators. AD DS uses domain controllers to give network users access to permitted resources anywhere on the network through a single logon process."],
    dns: ["域名系统(DNS)服务器为 TCP/IP 网络提供名称解析。将 DNS 服务器和 Active Directory 域服务安装在同一台服务器上时，管理 DNS 服务器会更容易。如果选择 Active Directory 域服务角色，则可以安装和配置 DNS 服务器与 Active Directory 域服务，使它们协同工作。",
          "Domain Name System (DNS) Server provides name resolution for TCP/IP networks. DNS Server is easier to manage when it is installed on the same server as Active Directory Domain Services. If you select the Active Directory Domain Services role, you can install and configure DNS Server and Active Directory Domain Services to work together."],
    dhcp: ["动态主机配置协议(DHCP)服务器使你可以集中配置、管理和提供客户端计算机的临时 IP 地址和相关信息。",
           "Dynamic Host Configuration Protocol (DHCP) Server enables you to centrally configure, manage, and provide temporary IP addresses and related information for client computers."],
    iis: ["Web 服务器(IIS)提供可靠、易于管理和可伸缩的 Web 应用程序基础结构。",
          "Web Server (IIS) provides a reliable, manageable, and scalable Web application infrastructure."],
    file: ["文件和存储服务包括始终安装的服务，以及可安装的用于帮助管理文件服务器和存储的功能。",
           "File and Storage Services includes services that are always installed, as well as functionality that you can install to help manage file servers and storage."],
    gpmc: ["组策略管理使你可以通过组策略管理控制台(GPMC)管理整个企业中的组策略。",
           "Group Policy Management enables you to manage Group Policy throughout the enterprise by using the Group Policy Management Console (GPMC)."],
  };

  function steps(parent, c, zh, isFeature) {
    const nav = ws(parent, "wizard-steps");
    const pages = zh ? ["开始之前", "安装类型", "服务器选择", "服务器角色", "功能"]
                     : ["Before You Begin", "Installation Type", "Server Selection", "Server Roles", "Features"];
    pages.forEach((text, index) => ws(nav, index === (isFeature ? 4 : 3) ? "sm-step sm-selected" : "sm-step", text));
    for (const key of ["ad", "dhcp", "dns", "iis"]) {
      if (!c.install.includes(key)) continue;
      if (key === "iis") {
        ws(nav, "sm-step", zh ? "Web 服务器角色(IIS)" : "Web Server Role (IIS)");
        ws(nav, "sm-step sm-substep", zh ? "角色服务" : "Role Services");
      } else {
        ws(nav, "sm-step", key === "ad" ? "AD DS" : roleNames[key][zh ? 0 : 1]);
      }
    }
    ws(nav, c.install.length ? "sm-step" : "sm-step sm-disabled", zh ? "确认" : "Confirmation");
    ws(nav, "sm-step sm-disabled", zh ? "结果" : "Results");
  }

  function roleList(parent, c, zh, isFeature) {
    const lang = zh ? 0 : 1;
    const tree = ws(parent, "role-tree");
    ws(tree, "sm-column-head", isFeature ? (zh ? "功能" : "Features") : (zh ? "角色" : "Roles"));
    const box = ws(tree, isFeature ? "sm-list-box sm-features" : "sm-list-box");
    const rows = ws(box, "sm-role-rows");
    for (const key of (isFeature ? features : serverRoles)[lang]) {
      const installed = c.roles.includes(key);
      const checked = installed || c.install.includes(key);
      const row = ws(rows, installed ? "sm-option sm-installed" : "sm-option");
      if (key === "file" || key.startsWith(".NET") || key === "远程服务器管理工具" || key === "Windows PowerShell") glyph(row, "more", "sm-expand");
      const check = ws(row, "sm-box");
      if (checked) glyph(check, installed && key === "file" ? "partial" : "checked");
      const label = roleNames[key]?.[lang] ?? key;
      const suffix = installed ? (zh ? " (已安装)" : " (Installed)") : "";
      ws(row, key === c.focus ? "sm-option-name sm-selected" : "sm-option-name", label + suffix);
    }
    const scroll = ws(box, "sm-scroll");
    ws(scroll, "sm-thumb");
    const desc = ws(parent, "role-description");
    ws(desc, "sm-column-head", zh ? "描述" : "Description");
    ws(desc, "sm-explanation", descriptions[c.focus][lang]);
  }

  function wizard(host, c, zh) {
    const root = ws(host, "role-wizard");
    const isFeature = c.focus === "gpmc";
    if (c.frame === "workspace") {
      const header = ws(root, "sm-wizard-head");
      ws(header, "sm-wizard-title", isFeature ? (zh ? "选择功能" : "Select features") : (zh ? "选择服务器角色" : "Select server roles"));
      const dest = ws(header, "sm-target");
      ws(dest, "sm-target-label", zh ? "目标服务器" : "DESTINATION SERVER");
      ws(dest, "sm-hostname", c.fqdn || c.server);
    }
    const body = ws(root, "sm-wizard-body");
    if (c.frame !== "none") steps(body, c, zh, isFeature);
    const main = ws(body, "sm-wizard-main");
    const instructions = isFeature ? (zh ? "选择要安装在所选服务器上的一个或多个功能。" : "Select one or more features to install on the selected server.")
                                   : (zh ? "选择要安装在所选服务器上的一个或多个角色。" : "Select one or more roles to install on the selected server.");
    ws(main, "sm-instructions", instructions);
    roleList(ws(main, "sm-wizard-columns"), c, zh, isFeature);
    if (c.frame !== "none") {
      const footer = ws(root, "wizard-footer");
      ws(footer, "sm-button", zh ? "< 上一步(P)" : "< Previous");
      ws(footer, "sm-button sm-next", zh ? "下一步(N) >" : "Next >");
      ws(footer, "sm-button sm-install", zh ? "安装(I)" : "Install");
      ws(footer, "sm-button", zh ? "取消" : "Cancel");
    }
  }

  window.buildManager = (host, c) => {
    const render = c.view === "roles" ? wizard : dashboard;
    render(host, c, c.locale !== "en-US");
  };
})();
