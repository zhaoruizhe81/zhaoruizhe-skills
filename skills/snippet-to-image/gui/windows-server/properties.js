"use strict";

(() => {
  function button(parent, text, state = "", shield = false) {
    const control = ws(parent, state ? `property-button ${state}` : "property-button");
    if (shield) wi(control, "shield");
    ws(control, "", text, "span");
  }

  function tabs(parent, c, t) {
    const bar = ws(parent, "property-tabs");
    const labels = [t("常规", "General")];
    let active = 0;
    if (c.view === "ipv4") {
      if (c.adapter.automatic) labels.push(t("备用配置", "Alternate Configuration"));
    } else {
      labels.push(t("共享", "Sharing"), t("安全", "Security"), t("以前的版本", "Previous Versions"),
                  t("自定义", "Customize"));
      active = c.panel === "security" ? 2 : 1;
    }
    labels.forEach((label, i) => ws(bar, i === active ? "property-tab active" : "property-tab", label));
  }

  function radio(parent, label, selected, disabled = false) {
    const row = ws(parent, disabled ? "ip-choice disabled" : "ip-choice");
    ws(row, selected ? "ip-radio checked" : "ip-radio");
    ws(row, "", label);
  }

  function addresses(parent, name, automatic, autoLabel, manualLabel, fields, disableAuto = false) {
    const group = ws(parent, name);
    radio(group, autoLabel, automatic, disableAuto);
    const box = ws(group, "property-box", null, "fieldset");
    radio(ws(box, "", null, "legend"), manualLabel, !automatic);
    const grid = ws(box, automatic ? "ip-fields disabled" : "ip-fields");
    for (const [label, value] of fields) {
      ws(grid, "", label);
      const input = ws(grid, "ip-input");
      const octets = automatic ? [] : value.split(".");
      for (let i = 0; i < 4; i++) {
        if (i) ws(input, "ip-dot", ".", "span");
        ws(input, "ip-octet", octets[i] || "", "span");
      }
    }
  }

  function ipv4(body, a, t) {
    ws(body, "ip-instructions", t(
      "如果网络支持此功能，则可以获取自动指派的 IP 设置。否则，你需要从网络系统管理员处获得适当的 IP 设置。",
      "You can get IP settings assigned automatically if your network supports this capability. Otherwise, you need to ask your network administrator for the appropriate IP settings."));
    addresses(body, "ip-address", a.automatic, t("自动获得 IP 地址(O)", "Obtain an IP address automatically"),
              t("使用下面的 IP 地址(S):", "Use the following IP address:"), [
      [t("IP 地址(I):", "IP address:"), a.ip],
      [t("子网掩码(U):", "Subnet mask:"), a.mask],
      [t("默认网关(D):", "Default gateway:"), a.gateway],
    ]);
    addresses(body, "ip-dns", a.dnsAuto, t("自动获得 DNS 服务器地址(B)", "Obtain DNS server address automatically"),
              t("使用下面的 DNS 服务器地址(E):", "Use the following DNS server addresses:"), [
      [t("首选 DNS 服务器(P):", "Preferred DNS server:"), a.dns],
      [t("备用 DNS 服务器(A):", "Alternate DNS server:"), a.alternate],
    ], !a.automatic && !a.dnsAuto);
    const actions = ws(body, "property-actions ip-actions");
    const validate = ws(actions, a.automatic && a.dnsAuto ? "ip-choice disabled" : "ip-choice");
    ws(validate, a.validate ? "ip-checkbox checked" : "ip-checkbox");
    ws(validate, "", t("退出时验证设置(L)", "Validate settings upon exit"));
    button(actions, t("高级(V)...", "Advanced..."));
  }

  function sharing(body, folder, t) {
    function group(title) {
      const box = ws(body, "property-box", null, "fieldset");
      ws(box, "", title, "legend");
      return box;
    }
    const network = group(t("网络文件和文件夹共享", "Network File and Folder Sharing"));
    const info = ws(network, "share-info");
    ws(info, "share-folder-icon");
    const description = ws(info, "");
    const unshared = t("不共享", "Not Shared");
    ws(description, "", folder.path.split(/[\\/]/).filter(Boolean).pop() || folder.share);
    ws(description, "", folder.shared ? t("共享式", "Shared") : unshared);
    ws(network, "", t("网络路径(N):", "Network Path:"));
    ws(network, "share-path", folder.shared ? folder.unc : unshared);
    button(network, t("共享(S)...", "Share..."), folder.shared ? "" : "default");

    const advanced = group(t("高级共享", "Advanced Sharing"));
    ws(advanced, "share-note", t("设置自定义权限，创建多个共享，并设置其他高级共享选项。",
       "Set custom permissions, create multiple shares, and set other advanced sharing options."));
    button(advanced, t("高级共享(D)...", "Advanced Sharing..."), folder.shared ? "default" : "", true);

    const protection = group(t("密码保护", "Password Protection"));
    ws(protection, "share-note", t("用户必须具有此计算机的用户帐户和密码才能访问共享文件夹。",
       "People must have a user account and password for this computer to access shared folders."));
    const hint = ws(protection, "", t("若要更改此设置，请使用", "To change this setting, use the "));
    ws(hint, "share-link", t("网络和共享中心", "Network and Sharing Center"), "span");
    hint.append(t("。", "."));
  }

  function security(body, c, t) {
    const {path, principals} = c.folder;
    const selected = principals.find(p => p.name === c.selected) || principals[0];
    const object = ws(body, "security-object");
    ws(object, "", t("对象名称:", "Object name:"));
    ws(object, "", path);
    ws(body, "", t("组或用户名(G):", "Group or user names:"));
    const list = ws(body, "principal-list");
    for (const person of principals) {
      const row = ws(list, person === selected ? "principal selected" : "principal");
      wi(row, person.kind);
      ws(row, "principal-name", person.name);
    }
    const edit = ws(body, "property-actions");
    ws(edit, "", t("要更改权限，请单击“编辑”。", "To change permissions, click Edit."));
    button(edit, t("编辑(E)...", "Edit..."));

    const rights = ws(body, "permissions");
    const header = ws(rights, "permission-grid permission-header");
    ws(header, "", selected ? t(`${selected.name} 的权限(P)`, `Permissions for ${selected.name}`) : t("权限(P)", "Permissions"));
    ws(header, "", t("允许", "Allow"));
    ws(header, "", t("拒绝", "Deny"));
    const matrix = ws(rights, "permission-grid permission-table");
    if (selected?.inherited) matrix.classList.add("inherited");
    const rows = [
      ["full", t("完全控制", "Full control")], ["modify", t("修改", "Modify")],
      ["readExecute", t("读取和执行", "Read & execute")], ["list", t("列出文件夹内容", "List folder contents")],
      ["read", t("读取", "Read")], ["write", t("写入", "Write")], ["special", t("特殊权限", "Special permissions")],
    ];
    for (const [key, label] of rows) {
      ws(matrix, "", label);
      for (const mode of ["allow", "deny"]) {
        ws(matrix, selected?.[mode].includes(key) ? "permission-tick" : "");
      }
    }
    const advanced = ws(body, "property-actions");
    ws(advanced, "", t("有关特殊权限或高级设置，请单击“高级”。", "For special permissions or advanced settings, click Advanced."));
    button(advanced, t("高级(V)", "Advanced"));
  }

  window.buildProperties = (host, c) => {
    const t = (zh, en) => c.locale === "en-US" ? en : zh;
    const sheet = ws(host, "property-sheet");
    sheet.lang = c.locale || "zh-CN";
    if (c.frame !== "none") tabs(sheet, c, t);
    const ip = c.view === "ipv4";
    const permissions = c.panel === "security";
    if (ip) ipv4(ws(sheet, "property-body ip-properties"), c.adapter, t);
    else if (permissions) security(ws(sheet, "property-body folder-security"), c, t);
    else sharing(ws(sheet, "property-body folder-sharing"), c.folder, t);
    if (c.frame === "workspace") {
      const footer = ws(sheet, "property-footer");
      button(footer, t("确定", "OK"), ip || permissions ? "default" : "");
      button(footer, t("取消", "Cancel"));
      if (!ip) button(footer, t("应用(A)", "Apply"), "disabled");
    }
  };
})();
