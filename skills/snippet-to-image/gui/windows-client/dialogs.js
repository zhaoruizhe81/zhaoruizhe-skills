"use strict";

(() => {
  function button(parent, text, state = "") {
    const control = ws(parent, state ? `cd-button ${state}` : "cd-button");
    if (state === "cd-admin") wi(control, "shield");
    ws(control, "", text, "span");
  }

  function tabs(parent, labels) {
    const strip = ws(parent, "cd-tabs");
    for (const label of labels) ws(strip, "cd-tab", label);
  }

  function fullName(c) {
    return c.member && c.domain && c.computer && !c.computer.includes(".")
      ? `${c.computer}.${c.domain}` : c.computer;
  }

  function computerName(sheet, c, t) {
    if (c.frame !== "none") {
      tabs(sheet, [t("计算机名", "Computer Name"), t("硬件", "Hardware"), t("高级", "Advanced"),
                   t("系统保护", "System Protection"), t("远程", "Remote")]);
    }
    const body = ws(sheet, "computer-name cd-page");
    const intro = ws(body, "cd-intro");
    if (c.version === "11") ws(intro, "cd-monitor");
    else wi(intro, "computer", 32);
    ws(intro, "", t("Windows 使用以下信息在网络中标识这台计算机。",
                    "Windows uses the following information to identify your computer on the network."));
    const description = ws(body, "cd-pair");
    ws(description, "", t("计算机描述(D):", "Computer description:"));
    const field = ws(description, "");
    ws(field, "cd-edit cd-description", c.description);
    ws(field, "cd-example", t("例如: “书房计算机”或“美玲的计算机”。",
                              'For example: "Kitchen Computer" or "Mary\'s Computer".'));
    const name = ws(body, "cd-pair");
    ws(name, "", t("计算机全名:", "Full computer name:"));
    ws(name, "", fullName(c));
    const member = ws(body, "cd-pair domain-member");
    ws(member, "", c.member ? t("域:", "Domain:") : t("工作组:", "Workgroup:"));
    ws(member, "", c.member ? c.domain : c.workgroup);

    const wizard = ws(body, "cd-action");
    ws(wizard, "", t("若要使用向导将计算机加入域或工作组，请单击“网络 ID”。",
                     "To use a wizard to join a domain or workgroup, click Network ID."));
    button(wizard, t("网络 ID(N)...", "Network ID..."));
    const change = ws(body, "cd-action");
    ws(change, "", t("要重命名这台计算机，或者更改其域或工作组，请单击“更改”。",
                     "To rename this computer or change its domain or workgroup, click Change."));
    button(change, t("更改(C)...", "Change..."));
  }

  function membership(group, label, value, selected) {
    const row = ws(group, "cd-option");
    ws(row, selected ? "cd-radio cd-checked" : "cd-radio");
    ws(row, "", label);
    ws(row, selected ? "cd-edit" : "cd-edit cd-disabled", value);
  }

  function join(sheet, c, t) {
    const body = ws(sheet, "domain-join");
    if (c.frame !== "none") {
      ws(body, "cd-note", t("你可以更改该计算机的名称和成员身份。更改可能会影响对网络资源的访问。",
                            "You can change the name and the membership of this computer. Changes might affect access to network resources."));
    }
    ws(body, "", t("计算机名(C):", "Computer name:"));
    ws(body, "cd-edit", c.computer);
    ws(body, "", t("计算机全名:", "Full computer name:"));
    ws(body, "cd-full-name", fullName(c));
    button(body, t("其他(M)...", "More..."));
    const group = ws(body, "domain-member", null, "fieldset");
    ws(group, "", t("隶属于", "Member of"), "legend");
    // The target domain can be entered before the current computer is a member.
    membership(group, t("域(D):", "Domain:"), c.domain, !!c.domain);
    membership(group, t("工作组(W):", "Workgroup:"), c.workgroup, !c.domain);
  }

  function welcome(sheet, c, t) {
    const message = ws(sheet, "domain-welcome");
    ws(message, "cd-info");
    ws(message, "", t(`欢迎加入 ${c.domain} 域。`, `Welcome to the ${c.domain} domain.`));
  }

  function networkRow(parent, label, value) {
    const row = ws(parent, "network-row");
    ws(row, "", label);
    ws(row, "", value);
  }

  function status(sheet, c, t) {
    const a = c.adapter;
    if (c.frame !== "none") tabs(sheet, [t("常规", "General")]);
    const body = ws(sheet, "network-status cd-page");
    ws(body, "cd-heading", t("连接", "Connection"));
    const connection = ws(body, "cd-connection");
    networkRow(connection, t("IPv4 连接:", "IPv4 Connectivity:"), a.connectivity);
    networkRow(connection, t("IPv6 连接:", "IPv6 Connectivity:"), a.connectivity6);
    networkRow(connection, t("媒体状态:", "Media State:"), a.media);
    networkRow(connection, t("持续时间:", "Duration:"), a.duration);
    networkRow(connection, t("速度:", "Speed:"), a.speed);
    if (c.frame !== "none") button(connection, t("详细信息(E)...", "Details..."));

    ws(body, "cd-heading", t("活动", "Activity"));
    const activity = ws(body, "cd-activity");
    ws(activity, "cd-sent", t("已发送", "Sent"));
    const icon = ws(activity, "cd-devices");
    wi(icon, "computer", 32);
    wi(icon, "computer", 32);
    ws(activity, "cd-received", t("已接收", "Received"));
    ws(activity, "", t("字节:", "Bytes:"));
    ws(activity, "cd-count", a.sent);
    ws(activity, "cd-separator");
    ws(activity, "cd-count", a.received);
    if (c.frame !== "none") {
      const actions = ws(body, "cd-tools");
      button(actions, t("属性(P)", "Properties"), "cd-admin");
      button(actions, t("禁用(D)", "Disable"), "cd-admin");
      button(actions, t("诊断(G)", "Diagnose"));
    }
  }

  function details(sheet, c, t) {
    const a = c.adapter;
    const body = ws(sheet, "network-details");
    if (c.frame !== "none") ws(body, "cd-caption", t("网络连接详细信息(D):", "Network Connection Details:"));
    const list = ws(body, "cd-list");
    const header = ws(list, "cd-columns");
    ws(header, "", t("属性", "Property"));
    ws(header, "", t("值", "Value"));
    networkRow(list, t("连接特定的 DNS 后缀", "Connection-specific DNS Suffix"), a.suffix);
    networkRow(list, t("描述", "Description"), a.description);
    networkRow(list, t("物理地址", "Physical Address"), a.mac);
    networkRow(list, t("已启用 DHCP", "DHCP Enabled"), a.automatic == null ? "" : a.automatic ? t("是", "Yes") : t("否", "No"));
    networkRow(list, t("IPv4 地址", "IPv4 Address"), a.ip);
    networkRow(list, t("IPv4 子网掩码", "IPv4 Subnet Mask"), a.mask);
    if (a.automatic || a.obtained || a.expires) {
      networkRow(list, t("获得租约的时间", "Lease Obtained"), a.obtained);
      networkRow(list, t("租约过期的时间", "Lease Expires"), a.expires);
    }
    networkRow(list, t("IPv4 默认网关", "IPv4 Default Gateway"), a.gateway);
    if (a.automatic || a.dhcp) networkRow(list, t("IPv4 DHCP 服务器", "IPv4 DHCP Server"), a.dhcp);
    networkRow(list, t("IPv4 DNS 服务器", "IPv4 DNS Server"), a.dns);
    if (a.alternate) networkRow(list, "", a.alternate);
    networkRow(list, t("IPv4 WINS 服务器", "IPv4 WINS Server"), "");
    networkRow(list, t("已启用 NetBIOS over Tcpip", "NetBIOS over Tcpip Enabled"), "");
    const local = /^fe[89ab][0-9a-f]:/i.test(a.ipv6);
    networkRow(list, local ? t("连接-本地 IPv6 地址", "Link-local IPv6 Address") : t("IPv6 地址", "IPv6 Address"), a.ipv6);
    networkRow(list, t("IPv6 默认网关", "IPv6 Default Gateway"), a.ipv6Gateway);
    networkRow(list, t("IPv6 DNS 服务器", "IPv6 DNS Server"), "");
  }

  window.buildClientDialogs = (host, c) => {
    const t = (zh, en) => c.locale === "en-US" ? en : zh;
    let panel;
    if (c.view === "domain") {
      panel = c.panel === "welcome" ? welcome : c.panel === "join" ? join : computerName;
    } else if (c.view === "ipv4" && c.panel === "status") panel = status;
    else if (c.view === "ipv4" && c.panel === "details") panel = details;
    else return;

    const sheet = ws(host, c.version === "11" ? "client-dialog cd-win11" : "client-dialog");
    sheet.lang = t("zh-CN", "en-US");
    panel(sheet, c, t);
    if (c.frame !== "workspace") return;
    const footer = ws(sheet, "cd-footer");
    if (c.view === "ipv4") {
      button(footer, t("关闭(C)", "Close"), "cd-default");
    } else {
      button(footer, t("确定", "OK"), "cd-default");
      if (panel !== welcome) button(footer, t("取消", "Cancel"));
      if (panel === computerName) button(footer, t("应用(A)", "Apply"), "cd-disabled");
    }
  };
})();
