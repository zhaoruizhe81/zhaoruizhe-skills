"use strict";

(() => {
  const tools = [
    ["ip", "IP Configuration", "IP 配置"],
    ["dial-up", "Dial-up", "拨号"],
    ["terminal", "Terminal", "终端"],
    ["command", "Command Prompt", "命令提示符"],
    ["browser", "Web Browser", "Web 浏览器"],
    ["wireless", "PC Wireless", "PC 无线"],
    ["vpn", "VPN", "VPN"],
    ["traffic", "Traffic Generator", "流量生成器"],
    ["mib", "MIB Browser", "MIB 浏览器"],
    ["communicator", "Cisco IP Communicator", "Cisco IP Communicator"],
    ["email", "Email", "电子邮件"],
    ["pppoe", "PPPoE Dialer", "PPPoE 拨号器"],
    ["editor", "Text Editor", "文本编辑器"],
    ["firewall", "Firewall", "防火墙"],
    ["firewall6", "IPv6 Firewall", "IPv6 防火墙"],
    ["netflow", "Netflow Collector", "Netflow 收集器"],
    ["iox", "IoX IDE", "IoX IDE"],
    ["tftp", "TFTP Service", "TFTP 服务"],
    ["telnet", "Telnet / SSH Client", "Telnet / SSH 客户端"],
    ["bluetooth", "Bluetooth", "蓝牙"],
    ["iot-monitor", "IoT Monitor", "IoT 监视器"],
    ["iot-ide", "IoT IDE", "IoT IDE"],
    ["supervisory", "Supervisory Workstation", "监控工作站"],
    ["user-apps", "User Apps Manager", "用户应用管理器"],
  ];

  function add(parent, className, text) {
    const node = document.createElement("div");
    node.className = className;
    if (text != null) node.textContent = text;
    parent.append(node);
    return node;
  }

  function desktop(grid, t) {
    for (const [id, en, zh] of tools) {
      const item = add(grid, "desktop-icon");
      item.dataset.tool = id;
      item.append(window.ptDesktopIcon(id));
      add(item, "pt-tool-label", t(en, zh));
    }
  }

  function configure(root, net, t) {
    function field(parent, name, value = net[name]) {
      const box = add(parent, "pt-ip-value", value);
      box.dataset.field = name;
      return box;
    }

    function row(parent, label, name, value) {
      const line = add(parent, "pt-ip-row");
      add(line, "pt-ip-label", label);
      return field(line, name, value);
    }

    function group(name, title, disabled) {
      const section = add(root, `pt-ip-group ${name}`);
      if (disabled) section.classList.add("automatic");
      add(section, "pt-ip-legend", title);
      return section;
    }

    function mode(parent, label, automatic) {
      const line = add(parent, "pt-ip-row pt-ip-mode");
      add(line, automatic ? "pt-radio checked" : "pt-radio", label);
      add(line, automatic ? "pt-radio" : "pt-radio checked", t("Static", "静态"));
    }

    const gateway = t("Default Gateway", "默认网关");
    const dns = t("DNS Server", "DNS 服务器");
    row(root, t("Interface", "接口"), "interface").classList.add("pt-ip-select");
    const v4 = group("ipv4", t("IP Configuration", "IP 配置"), net.dhcp);
    mode(v4, "DHCP", net.dhcp);
    row(v4, t("IPv4 Address", "IPv4 地址"), "ip");
    row(v4, t("Subnet Mask", "子网掩码"), "mask");
    row(v4, gateway, "gateway");
    row(v4, dns, "dns");

    const v6 = group("ipv6", t("IPv6 Configuration", "IPv6 配置"), net.automatic);
    mode(v6, t("Automatic", "自动"), net.automatic);
    const address = add(v6, "pt-ip-row");
    add(address, "pt-ip-label", t("IPv6 Address", "IPv6 地址"));
    const subnet = add(address, "pt-ip-subnet");
    field(subnet, "ipv6");
    add(subnet, "pt-prefix-separator", "/");
    field(subnet, "prefix");
    row(v6, t("Link Local Address", "链路本地地址"), "linkLocal");
    row(v6, gateway, "gateway6");
    row(v6, dns, "dns6");

    const security = group("dot1x", "802.1X", true);
    add(security, "pt-ip-check", t("Use 802.1X Security", "使用 802.1X 安全性"));
    row(security, t("Authentication", "身份验证"), "authentication", "MD5").classList.add("pt-ip-select");
    row(security, t("Username", "用户名"), "username", "");
    row(security, t("Password", "密码"), "password", "");
  }

  function browser(root, {url, title, text}, t) {
    const bar = add(root, "address-bar");
    add(bar, "pt-web-button", "<");
    add(bar, "pt-web-button", ">");
    add(bar, "pt-url-label", "URL");
    add(bar, "pt-url", url).dataset.field = "url";
    add(bar, "pt-web-button", t("Go", "转到"));
    add(bar, "pt-web-button", t("Stop", "停止"));
    const page = add(root, "web-page");
    if (title) add(page, "pt-web-title", title);
    add(page, "pt-web-text", text);
    return page;
  }

  window.buildPtDesktop = (host, c) => {
    const classes = {desktop: "desktop-grid", config: "ip-config", browser: "web-browser"};
    const root = add(host, classes[c.view]);
    root.lang = c.locale || "en-US";
    const t = (en, zh) => root.lang === "zh-CN" ? zh : en;
    let content = root;
    if (c.view === "desktop") desktop(root, t);
    if (c.view === "config") configure(root, c.network, t);
    if (c.view === "browser") content = browser(root, c.browser, t);
    if (c.font) content.style.fontFamily = c.font;
    content.style.fontSize = `${c.fontSize ?? (c.view === "browser" ? 20 : 11)}px`;
  };
})();
