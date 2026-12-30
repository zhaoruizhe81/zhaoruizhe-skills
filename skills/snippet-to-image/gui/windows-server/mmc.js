"use strict";

(() => {
  const folder = '<path fill="#f9dc93" stroke="#af8641" d="M1.5 3.5h5l1 1h7v9h-13z"/><path fill="#fff0b4" stroke="#dfb95d" d="M1.5 5.5h6l1-2h6v10h-13z"/><path fill="#f8da85" d="M2 8h12v5H2z"/><path stroke="#fffbe2" d="M2 6.5h6l1-2h5"/>';
  const sheet = '<path fill="white" stroke="#787f87" d="M2.5.5h9l2 2v13h-11z"/><path stroke="#9babbe" d="M4 4.5h7m-7 2h7m-7 2h5m-5 2h7m-7 2h5"/>';
  const pane = '<path stroke="#657a94" fill="#fff" d="M.5 2.5h15v12H.5z"/><path stroke="#92b5db" stroke-width="2" d="M1 4h14"/><path stroke="#67788a" d="M6.5 6v8"/><path stroke="#a3b4ca" d="M8 7.5h6m-6 2h5m-5 2h6"/>';
  const arrow = '<path fill="#5eb7f0" stroke="#1062a0" d="M1 8l6-6v4h8v4H7v4z"/><path fill="none" stroke="#bceeff" d="M3 8l3-3m1 2h7"/>';
  const record = '<path fill="#fff" stroke="#202735" d="M.5.5h15v15H.5z"/><path stroke="#8db0dd" d="M4 3.5h9m-9 2h9m-9 2h9m-9 2h9m-9 2h9m-9 2h9"/><path stroke="#565e6d" stroke-width="2" d="M3 1v14m11-14v14"/><path stroke="#fff" d="M1 2.5h2m-2 3h2m-2 3h2m-2 3h2m-2 2h2"/>';
  const filter = '<path fill="#a4bfd2" stroke="#46627e" d="M1 3h14v2L9 10v4l-2 1v-5L1 5z"/><path stroke="#f1f8ff" d="M2 4.5h12"/>';
  const book = '<path stroke="#957732" fill="#f5e37f" d="M2.5 1.5h11v13h-11z"/><path fill="#fffef2" d="M4 3h8v4H4z"/><path stroke="#967a2f" d="M3 12.5h10M5.5 2v4"/>';
  const shapes = {
    folder, record, filter, back: arrow, ad: book,
    dns: '<path fill="#dce6ee" stroke="#667286" d="M8.5 4v5h-4v3h-2v3h4v-3h-2m4-3h4v3h-2v3h4v-3h-2M6 7.5h5v3H6z"/><circle cx="8.5" cy="3.5" r="2.8" fill="#379cd4" stroke="#215183"/><path fill="#8fce54" d="M6 3l2-2 1 1v2l-2 1z"/>',
    dhcp: '<path fill="#fee35c" stroke="#80661b" d="M4.5 2.5h8v8h-8zm4 8v4-1h5-10"/><path stroke="#968136" d="M6 5h5M6 7h5m-9 6.5h2m8 0h2"/><circle cx="5" cy="5" r="4" fill="#fff" stroke="#546a84"/><path fill="none" stroke="#546a84" d="M5.5 2v3.5H3"/>',
    refresh: sheet + '<path fill="white" d="M5 4h8v9H5z"/><path stroke="#329740" stroke-width="1.5" fill="none" d="M12 7a3.5 3.5 0 1 0 0 3"/><path fill="#329740" d="M13 4v4H9z"/>',
    next: `<g transform="translate(16 0) scale(-1 1)">${arrow}</g>`,
    up: folder + '<path fill="#32ac41" stroke="#268d33" d="M3 11q5-1 5-7H6l4-3 3 4-2-1q0 6-8 7"/>',
    console: pane + '<path fill="#46a142" d="M2 10l3-3v6z"/>',
    actions: pane + '<path fill="#46a142" d="M5 10L2 7v6z"/>',
    delete: '<path stroke="#ab1a16" stroke-width="4" d="M2 2l12 12M2 14L14 2"/><path stroke="#ff4540" stroke-width="2.5" d="M2 1.5l12 12M2 13.5l12-12"/>',
    properties: sheet + '<path fill="#e3eef8" stroke="#738297" d="M6.5 9.5h8v6h-8z"/><path stroke="#7390ad" d="M8 11.5h5m-5 2h4"/>',
    export: sheet + '<path fill="#62c052" stroke="#288d40" d="M7 10h5V8l4 4-4 4v-2H7z"/>',
    paste: '<path stroke="#565656" stroke-width="2" fill="white" d="M3 3h10v11H3z"/><path stroke="#bdbdbd" d="M4 6.5h8m-8 2h8m-8 2h8"/><path fill="#555" d="M5 1h6v3H5z"/>',
    cut: '<path stroke="#4c7da0" d="M4 12L13 1m-4 10L7 0"/><path fill="none" stroke-width="1.5" stroke="#005897" d="M6 12a2 2 0 1 1-4 0 2 2 0 0 1 4 0m6 1a2 2 0 1 1-4 0 2 2 0 0 1 4 0"/>',
    find: folder + '<circle cx="9" cy="7" r="3.5" stroke="#356186" fill="#d2f5ff"/><path stroke="#2d4c7f" stroke-width="2" d="M6 10l-4 4"/>',
    help: '<path stroke="#3559a6" fill="#507cca" d="M2.5.5h11v15h-11z"/><path fill="none" stroke="white" stroke-width="1.7" d="M5.5 5C6 1 12 2 10.5 6L8 9v1m0 1.5v2"/>',
    ou: folder + '<path fill="#f9e493" stroke="#896528" d="M4.5 6.5h5v5h-5z"/><path fill="white" d="M5 7h4v2H5z"/>',
    zone: folder + `<g transform="translate(6 6) scale(.63)">${sheet}</g>`,
    pool: folder + '<path fill="#ffd267" stroke="#986a1b" d="M7.5 4.5h7v10h-7zM6 7.5h10m-10 2h10m-10 2h10m-10 2h10"/>',
    leases: folder + '<circle cx="11" cy="11" r="4" fill="#fff" stroke="#536c86"/><path stroke="#43597a" fill="none" d="M11.5 8v3h2"/>',
    reservation: folder + '<path fill="#ebf4fb" stroke="#697477" d="M4.5 6.5h8v5h-8zm4 0v5m-4-2h8"/>',
    filters: folder + `<g transform="translate(3 3) scale(.73)">${filter}</g>`,
    range: '<path fill="#faf5e7" stroke="#a99a71" d="M5.5 4.5h10v8h-10zM10 5v7"/><path fill="#81b359" d="M2 1l3 4H0zM2 15l3-4H0z"/><path stroke="#3d8927" d="M2 5v6"/>',
    option: sheet + '<path stroke="#3a404a" stroke-width="2" d="M4 5h2m-2 4h2m-2 4h2"/>',
    forest: '<path fill="#e5e5e5" stroke="#666" d="M8 1L1 14h14zM4.5 8h7L8 14z"/>',
    domain: '<path fill="#b6ccd9" stroke="#647280" d="M1.5 4.5h5v10h-5zm8 0h5v10h-5zm-5-3h7v8h-7z"/><path stroke="#fff" d="M2 6.5h2m8 0h2m-12 2h2m8 0h2m-8-6h4m-4 2h4"/><path stroke="#458741" stroke-width="2" d="M3 12h2m6 0h2M7 8h2"/>',
    policy: '<path fill="#f0deb0" stroke="#958455" d="M4.5 1.5h10v10h-10z"/>' + `<g transform="translate(0 3) scale(.8)">${sheet}</g>`,
    create: '<path stroke="#b28005" stroke-width="1.5" d="M8 0v16M0 8h16M2 2l12 12M2 14L14 2"/><circle cx="8" cy="8" r="3" fill="#ffe794"/>',
  };
  const badges = {
    disabled: '<circle cx="11.5" cy="11.5" r="4" fill="white" stroke="#686868"/><path fill="#333" d="M11 9h1.5v3H14l-2.3 2.5L9 12h2z"/>',
    stopped: '<circle cx="11.5" cy="11.5" r="4" fill="#cf201b" stroke="#951a1a"/><path stroke="white" stroke-width="1.5" d="M9 11.5h5"/>',
    ok: '<circle cx="11.5" cy="11.5" r="4" fill="#40a232" stroke="#15641f"/><path stroke="white" fill="none" d="M9 11l2 2 3-4"/>',
    link: '<path stroke="#8890a2" fill="white" d="M.5 8.5h7v7h-7z"/><path fill="#365394" d="M1 15l3-4H2l4-1v4l-1-2z"/>',
    lock: '<path stroke="#966212" fill="#ffcc43" d="M8.5 10.5h7v5h-7zm2 0v-2a1.5 1.5 0 0 1 3 0v2"/>',
    new: `<g transform="scale(.54)">${shapes.create}</g>`,
    excluded: `<g transform="translate(8 4) scale(.48)">${shapes.delete}</g>`,
  };

  // Only fixed artwork goes into SVG. All scene strings go through ws as text.
  function icon(parent, kind, badge = "") {
    const box = ws(parent, "mmc-icon", null, "span");
    if (Object.hasOwn(shapes, kind)) {
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.setAttribute("viewBox", "0 0 16 16");
      svg.innerHTML = shapes[kind];
      box.append(svg);
    } else {
      wi(box, kind);
    }
    if (badge) {
      const overlay = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      overlay.setAttribute("viewBox", "0 0 16 16");
      overlay.innerHTML = badges[badge];
      box.append(overlay);
    }
  }

  function tools(root, view, t, actions) {
    const menu = ws(root, "mmc-menu");
    const gpo = view === "gpo";
    if (gpo) icon(menu, "policy");
    const labels = [t("文件(F)", "File"), t("操作(A)", "Action"), t("查看(V)", "View")];
    if (gpo) labels.push(t("窗口(W)", "Window"));
    labels.push(t("帮助(H)", "Help"));
    for (const text of labels) ws(menu, "mmc-command", text);
    if (gpo) ws(menu, "mmc-mdi", "−  ❐  ×");

    const bar = ws(root, "mmc-toolbar");
    const extra = {
      dns: "delete properties refresh export | help actions | server | record properties",
      dhcp: "properties refresh export | help actions | create network",
      ad: "cut paste | delete properties refresh export | help actions | user group ou filter find group",
      gpo: "paste | delete properties refresh | help actions",
    };
    for (const key of `back next | up console | ${extra[view]}`.split(" ")) {
      if (key === "|") {
        ws(bar, "mmc-separator");
        continue;
      }
      const button = ws(bar, "mmc-tool");
      if (key === "console" || (key === "actions" && actions)) button.classList.add("pressed");
      if (key === "next" || key === "paste") button.classList.add("muted");
      icon(button, key, ["user", "group", "ou"].includes(key) ? "new" : "");
    }
  }

  function treeBuilder(tree) {
    return (level, label, kind, open = null, current = false, badge = "") => {
      if (!tree) return;
      const row = ws(tree, "mmc-node");
      if (level >= 0) {
        row.style.paddingLeft = `calc(${level} * var(--mmc-step))`;
        const toggle = ws(row, "mmc-toggle");
        if (open !== null) toggle.classList.add(open ? "open" : "closed");
      }
      const entry = ws(row, current ? "mmc-entry mmc-current" : "mmc-entry");
      icon(entry, kind, badge);
      ws(entry, "mmc-label", label);
    };
  }

  function dns(c, t, node) {
    const reverse = c.panel === "reverse";
    node(-1, "DNS", "dns");
    node(0, c.server, "server", true);
    node(1, t("正向查找区域", "Forward Lookup Zones"), "folder", !reverse);
    if (!reverse) node(2, c.zone, "zone", null, true);
    node(1, t("反向查找区域", "Reverse Lookup Zones"), "folder", reverse);
    if (reverse) node(2, c.zone, "zone", null, true);
    node(1, t("信任点", "Trust Points"), "folder", false);
    node(1, t("条件转发器", "Conditional Forwarders"), "folder", false);
    const types = {
      A: t("主机", "Host"), AAAA: t("IPv6 主机", "IPv6 Host"), CNAME: t("别名", "Alias"),
      SOA: t("起始授权机构", "Start of Authority"), NS: t("名称服务器", "Name Server"),
      MX: t("邮件交换器", "Mail Exchanger"), PTR: t("指针", "Pointer"),
      TXT: t("文本", "Text"), SRV: t("服务位置", "Service Location"),
    };
    const headers = [t("名称", "Name"), t("类型", "Type"), t("数据", "Data"), t("时间戳", "Timestamp")];
    const rows = c.records.map(({name, type, data, timestamp}) => {
      const label = name === "@" ? t("(与父文件夹相同)", "(same as parent folder)") : name;
      const title = Object.hasOwn(types, type) ? `${types[type]} (${type})` : type;
      return {key: name, kind: "record", cells: [label, title, data, timestamp || t("静态", "static")], type};
    });
    return {headers, rows};
  }

  function dhcp(c, t, node) {
    const {scope, panel} = c;
    const titles = {leases: t("地址租用", "Address Leases"), pool: t("地址池", "Address Pool"),
                    options: t("作用域选项", "Scope Options")};
    const title = titles[panel];
    node(-1, "DHCP", "dhcp");
    node(0, c.fqdn, "server", true);
    node(1, "IPv4", "server", true, false, "ok");
    node(2, `${t("作用域", "Scope")} [${scope.network}] ${scope.name}`, "folder", true, false,
         scope.active === false ? "stopped" : "");
    node(3, titles.pool, "pool", null, panel === "pool");
    node(3, titles.leases, "leases", null, panel === "leases");
    node(3, t("保留", "Reservations"), "reservation", false);
    node(3, titles.options, "zone", null, panel === "options");
    node(3, t("策略", "Policies"), "ou");
    node(2, t("服务器选项", "Server Options"), "zone");
    node(2, t("策略", "Policies"), "ou");
    node(2, t("筛选器", "Filters"), "filters", false);
    node(1, "IPv6", "server", false, false, "ok");

    if (panel === "pool") {
      const headers = [t("起始 IP 地址", "Start IP Address"), t("结束 IP 地址", "End IP Address"), t("描述", "Description")];
      const rows = [];
      if (scope.start || scope.end) rows.push({key: scope.start, kind: "range", cells: [scope.start, scope.end,
        t("用于分发的地址范围", "Address range for distribution")]});
      for (const {start, end} of c.exclusions) {
        rows.push({key: start, kind: "range", badge: "excluded", cells: [start, end,
          t("从分发中排除的 IP 地址", "IP Addresses excluded from distribution")]});
      }
      return {headers, rows, title};
    }
    if (panel === "options") {
      const headers = [t("选项名", "Option Name"), t("供应商", "Vendor"), t("值", "Value"), t("策略名称", "Policy Name")];
      const rows = c.options.map(({code, name, value}) => ({key: code, kind: "option", cells: [
        `${code === "" ? "" : String(code).padStart(3, "0")} ${name}`.trim(), t("标准", "Standard"), value, t("无", "None"),
      ]}));
      return {headers, rows, title};
    }
    const headers = [t("客户端 IP 地址", "Client IP Address"), t("名称", "Name"), t("租约截止日期", "Lease Expiration"),
                     t("类型", "Type"), t("唯一 ID", "Unique ID"), t("描述", "Description")];
    const rows = c.leases.map(lease => ({key: lease.ip, kind: "computer", cells: [
      lease.ip, lease.name, lease.expires, lease.type, lease.mac, lease.description,
    ]}));
    return {headers, rows, title};
  }

  function ad(c, t, node) {
    node(-1, t("Active Directory 用户和计算机", "Active Directory Users and Computers"), "ad");
    node(0, t("保存的查询", "Saved Queries"), "folder", false);
    node(0, c.domain, "domain", true, !c.ou);
    const containers = ["Builtin", "Computers", "Domain Controllers", "ForeignSecurityPrincipals",
                        "Managed Service Accounts", "Users"];
    const children = c.objects.filter(item => item.kind === "ou");
    const names = new Set([...containers, ...c.ous, c.ou].filter(Boolean));
    if (!c.ou) for (const child of children) names.add(child.name);
    for (const name of names) {
      const current = name === c.ou;
      const ou = name === "Domain Controllers" || !containers.includes(name);
      node(1, name, ou ? "ou" : "folder", current ? (children.length ? true : null) : false, current);
      if (current) for (const child of children) node(2, child.name, "ou", false);
    }
    const types = {user: t("用户", "User"), group: t("组", "Group"), computer: t("计算机", "Computer"),
                   ou: t("组织单位", "Organizational Unit")};
    const headers = [t("名称", "Name"), t("类型", "Type"), t("描述", "Description")];
    const rows = c.objects.map(({name, kind, description, disabled}) => ({key: name, kind,
      badge: disabled ? "disabled" : "", cells: [name, types[kind], description]}));
    return {headers, rows};
  }

  function gpo(c, t, node) {
    const policies = [...c.policies].sort((a, b) => a.order - b.order);
    node(-1, t("组策略管理", "Group Policy Management"), "policy");
    node(0, t("林: ", "Forest: ") + c.domain, "forest", true);
    node(1, t("域", "Domains"), "folder", true);
    node(2, c.domain, "domain", true, !c.ou);
    const badge = p => p.enforced ? "lock" : p.enabled ? "link" : "disabled";
    const links = level => {
      for (const p of policies) node(level, p.name, "policy", null, false, badge(p));
    };
    if (!c.ou) links(3);
    for (const name of new Set([...c.ous, c.ou, "Domain Controllers"].filter(Boolean))) {
      const current = c.ou === name;
      node(3, name, "ou", current && policies.length > 0, current);
      if (current) links(4);
    }
    node(3, t("组策略对象", "Group Policy Objects"), "zone", false);
    node(3, t("WMI 筛选器", "WMI Filters"), "filters", false);
    node(3, t("Starter GPO", "Starter GPOs"), "zone");
    node(1, t("站点", "Sites"), "site", false);
    node(1, t("组策略建模", "Group Policy Modeling"), "network");
    node(1, t("组策略结果", "Group Policy Results"), "zone", false);
    const yesNo = value => value ? t("是", "Yes") : t("否", "No");
    const headers = [t("链接顺序", "Link Order"), "GPO", t("强制", "Enforced"), t("链接已启用", "Link Enabled"),
                     t("GPO 状态", "GPO Status"), t("WMI 筛选器", "WMI Filter"), t("域", "Domain")];
    const rows = policies.map(p => ({key: p.name, kind: "policy", badge: badge(p), cells: [
      p.order, p.name, yesNo(p.enforced), yesNo(p.enabled), p.status || t("已启用", "Enabled"), p.filter || t("无", "None"), c.domain,
    ]}));
    return {headers, rows};
  }

  function policyPanel(result, c, t, selected, count) {
    ws(result, "gpo-name", c.ou || c.domain);
    const tabs = ws(result, "gpo-tabs");
    ws(tabs, "gpo-tab active", t("链接的组策略对象", "Linked Group Policy Objects"));
    ws(tabs, "gpo-tab", t("组策略继承", "Group Policy Inheritance"));
    ws(tabs, "gpo-tab", t("委派", "Delegation"));
    const page = ws(result, "gpo-page");
    const arrows = ws(page, "gpo-order");
    for (const direction of ["first", "up", "down", "last"]) {
      const up = direction === "first" || direction === "up";
      const active = selected >= 0 && (up ? selected > 0 : selected < count - 1);
      ws(arrows, `gpo-move ${direction}${active ? " active" : ""}`);
    }
    return ws(page, "gpo-list");
  }

  function list(result, c, t, {headers, rows}) {
    const policy = c.view === "gpo";
    const layout = c.view === "dhcp" ? c.panel : c.view;
    const value = String(c.selected ?? "");
    const selected = !value ? -1 : rows.findIndex(({key}) => String(key) === value);
    const parent = policy ? policyPanel(result, c, t, selected, rows.length) : result;
    const table = ws(parent, `mmc-table mmc-${layout}-list`);
    const head = ws(table, "mmc-head");
    for (const text of headers) ws(head, "mmc-column", text);
    rows.forEach(({kind, badge, cells, type}, index) => {
      const row = ws(table, index === selected ? "mmc-row selected" : "mmc-row");
      cells.forEach((text, i) => {
        const cell = ws(row, "mmc-cell");
        if (i === (policy ? 1 : 0)) icon(cell, kind, badge);
        ws(cell, "mmc-text", text);
        if (i === 1 && type) ws(cell, "mmc-type", type);
      });
    });
    if (!rows.length) ws(table, "mmc-empty", t("此视图中没有可显示的项目。", "There are no items to show in this view."));
    return selected !== -1;
  }

  function scrollbar(pane, content) {
    if (content.scrollWidth <= pane.clientWidth) return;
    const track = ws(pane, "mmc-scroll");
    ws(track, "mmc-thumb").style.width = `${Math.floor(100 * pane.clientWidth / content.scrollWidth)}%`;
  }

  window.buildMmc = (host, c) => {
    const t = (zh, en) => c.locale === "en-US" ? en : zh;
    const framed = c.frame !== "none";
    const actions = framed && c.view === "dhcp" && c.width >= 1030;
    const root = ws(host, `mmc mmc-${c.view}${framed ? "" : " mmc-bare"}`);
    if (c.frame === "workspace") tools(root, c.view, t, actions);
    const body = ws(root, "mmc-body");
    const tree = framed ? ws(body, "mmc-tree") : null;
    const nodes = tree && ws(tree, "mmc-nodes");
    const build = {dns, dhcp, ad, gpo}[c.view];
    const data = build(c, t, treeBuilder(nodes));
    const result = ws(body, "mmc-result");
    if (list(result, c, t, data)) root.classList.add("mmc-focus-list");
    if (actions) {
      const pane = ws(body, "mmc-actions");
      ws(pane, "mmc-actions-title", t("操作", "Actions"));
      ws(pane, "mmc-actions-topic", data.title);
      ws(pane, "mmc-actions-more", t("更多操作", "More Actions"));
    }
    if (framed) {
      const status = ws(root, "mmc-status");
      ws(status, "mmc-status-main");
      ws(status, "mmc-status-part");
      ws(status, "mmc-status-end");
      scrollbar(tree, nodes);
    }
    const table = result.querySelector(".mmc-table");
    scrollbar(table.parentElement, table);
  };
})();
