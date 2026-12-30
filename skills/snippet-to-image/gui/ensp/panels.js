"use strict";

(() => {
  function add(parent, className, text) {
    const node = document.createElement("div");
    node.className = className;
    if (text != null) node.textContent = text;
    parent.append(node);
    return node;
  }

  function field(parent, name, value, className = "ensp-edit") {
    const node = add(parent, className, value);
    node.dataset.field = name;
    return node;
  }

  function config(root, {device, network: net = {}}, t) {
    function row(parent, label, name, value = net[name]) {
      const line = add(parent, "config-row");
      add(line, "config-label", label);
      const box = field(line, name, value);
      if (["ip", "mask", "gateway", "dns1", "dns2"].includes(name) && /^\d{1,3}(\.\d{1,3}){3}$/.test(value)) {
        // Keep the dotted address intact in textContent while centering each octet.
        box.classList.add("octets");
        box.replaceChildren();
        for (const part of value.split(/(\.)/)) add(box, part === "." ? "dot" : "octet", part);
      }
    }

    function group(version, automatic, method) {
      const block = add(root, `config-group ${version.toLowerCase()}`);
      add(block, "config-heading", version + t(" 配置", " Config"));
      const fields = add(block, "config-fields");
      const mode = add(fields, "config-mode");
      add(mode, automatic ? "config-radio" : "config-radio checked", t("静态", "Static"));
      add(mode, automatic ? "config-radio checked" : "config-radio", method);
      if (automatic) fields.classList.add("automatic");
      return fields;
    }

    const identity = add(root, "config-identity");
    row(identity, t("主机名：", "Host Name:"), "device", device);
    row(identity, t("MAC 地址：", "MAC Address:"), "mac");

    const ip = group("IPv4", net.dhcp, "DHCP");
    row(ip, t("IP 地址：", "IP Address:"), "ip");
    row(ip, t("子网掩码：", "Subnet Mask:"), "mask");
    row(ip, t("网关：", "Gateway:"), "gateway");
    const dns = add(ip.parentElement, "config-fields dns");
    const auto = add(dns, "config-check", t("自动获取 DNS 服务器地址", "Obtain DNS server address automatically"));
    if (!net.dhcp) auto.classList.add("disabled");
    if (net.dns_auto) {
      auto.classList.add("checked");
      dns.classList.add("automatic");
    }
    row(dns, "DNS1:", "dns1");
    row(dns, "DNS2:", "dns2");

    const ipv6 = group("IPv6", net.dhcpv6, "DHCPv6");
    row(ipv6, t("IPv6 地址：", "IPv6 Address:"), "ipv6");
    row(ipv6, t("前缀长度：", "Prefix Length:"), "prefix");
    row(ipv6, t("IPv6 网关：", "IPv6 Gateway:"), "gatewayv6");
    add(root, "ensp-button", t("应用", "Apply"));
  }

  function download(root, client, t) {
    const dialog = add(root, "download-dialog");
    add(dialog, "download-title", t("文件下载", "File download"));
    add(dialog, "download-question", t("您要保存此文件吗？", "Do you want to save this file ?"));
    const info = add(dialog, "download-info");
    for (const [key, label] of [["filename", t("文件名：", "Filename:")], ["type", t("类型：", "Type:")],
                                ["from", t("来源：", "From:")]]) {
      add(info, "download-label", label);
      field(info, key, client[key], "download-value");
    }
    const buttons = add(dialog, "download-buttons");
    add(buttons, "ensp-button", t("保存", "Save"));
    add(buttons, "ensp-button", t("取消", "Cancel"));
  }

  function http(root, {client = {}}, t) {
    const list = add(root, "client-list");
    add(list, "client-item", "FtpClient");
    add(list, "client-item selected", "HttpClient");
    const pane = add(root, "http-pane");
    const bar = add(pane, "http-bar");
    add(bar, "http-label", "URL:");
    field(bar, "url", client.url);
    add(bar, "ensp-button", t("转到", "Go"));
    const response = add(pane, "http-response");
    field(response, "response", client.response, "http-text");
    add(response, "http-scroll");
    add(pane, "http-progress");
    if (client.download) download(root, client, t);
  }

  window.buildEnspPanel = (host, c) => {
    const client = c.view === "client";
    const root = add(host, client ? "http-client" : "basic-config");
    root.lang = c.locale || "zh-CN";
    root.style.setProperty("--panel-font", `${c.fontSize ?? 13}px`);
    const t = (zh, en) => root.lang === "en-US" ? en : zh;
    if (client) http(root, c, t);
    else config(root, c, t);
  };
})();
