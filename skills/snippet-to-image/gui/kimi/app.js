"use strict";

(() => {
  const paths = {
    wordmark: "M0 0h8.94v21.5L32.8 0h12v1L23 21l14 9.4q5.2 3.65 9.4 4.1V44q-5.8-.3-12-4.55L16.5 27.5 8.94 34.4V44H0ZM57.15 0h8.9v44h-8.9ZM78 0h17.4l9.9 37h.5l9.9-37H133v44h-8.9V7h-.8l-9.9 37H97.55L87.8 7H87v37h-9ZM145 0h8.94v44H145Z",
    panel: "M7 3h10q4 0 4 4v10q0 4-4 4H7q-4 0-4-4V7q0-4 4-4ZM9 3v18",
    plus: "M12 3v18M3 12h18",
    search: "M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0ZM16 16l5 5",
    chat: "M21 12a9 9 0 0 1-13 8.1L3 21l.9-5A9 9 0 1 1 21 12ZM8 12h8m-4-4v8",
    music: "M9 19V6l12-3v13M9 19a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0ZM21 16a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0ZM9 10l12-3M4 3v5M1.5 5.5h5",
    bulb: "M12 3a7 7 0 0 0-5 12q1.5 1.5 2 4h6q.5-2.5 2-4a7 7 0 0 0 2-5M10 22h4M12 19v-7l-2-2m2 2 2-2m3-8v5m-2.5-2.5h5",
    mic: "M7.5 7a4.5 4.5 0 1 1 9 0v4a4.5 4.5 0 0 1-9 0ZM4 11a8 8 0 1 0 16 0M12 19v3",
    send: "M12 20V4m-6 6 6-6 6 6",
    folder: "M2 17V6q0-2.5 3-2.5h4l3 2h7q3 0 3 3V17q0 3-3 3H5q-3 0-3-3ZM7 10h12",
    laptop: "M4 15V6q0-2 2-2h12q2 0 2 2v9ZM4 15l-2 4q0 1 2 1h16q2 0 2-1l-2-4",
    cube: "M10 3q2-1 4 0l5 3q2 1 2 3v6q0 2-2 3l-5 3q-2 1-4 0l-5-3q-2-1-2-3V9q0-2 2-3ZM7 9l5 3 5-3m-5 3v6",
    slides: "M2 4h20M4 4v9q0 3 3 3h10q3 0 3-3V4M6 21l6-5 6 5M10 7l4 3-4 3Z",
    research: "M4 22h16M5 21h6q10-1 8-9M8 14l-1-2q-1-2 .5-3.5l5-5q1.5-1.5 3 0l3 3q1.5 1.5 0 3l-5 5q-1.5 1.5-3 .5ZM3 13l6 6M16 4l2-2",
    file: "M14 2H7Q4 2 4 5v14q0 3 3 3h10q3 0 3-3V8L14 2v4q0 2 2 2h4M8 12h7M8 16h8",
    build: "m3 18 9-9 3 3-9 9q-1.5 1.5-3 0t0-3ZM8 4q4-3 8 1l6 6-4 4Z",
    grid: "M6 3h12q3 0 3 3v12q0 3-3 3H6q-3 0-3-3V6q0-3 3-3ZM3 9h18M3 15h18M10 9v12",
    brush: "M10 12 19 4q3-2 2 2l-7 9ZM10 12q-7 0-7 8 10 3 11-5ZM6 3v5M3.5 5.5h5",
    copy: "M6 16q-3 0-3-3V6q0-3 3-3h7q3 0 3 3M11 8h7q3 0 3 3v7q0 3-3 3h-7q-3 0-3-3v-7q0-3 3-3Z",
    share: "M12 15V3M7 8l5-5 5 5M7 11H6q-3 0-3 3v4q0 3 3 3h12q3 0 3-3v-4q0-3-3-3h-1",
    retry: "M20.5 4v6h-6M20 9a8.5 8.5 0 1 0 0 6",
    like: "M7 10q4-3 5-7c.5-2 4-1 3.5 3l-.6 3H19q3 0 2.5 3l-1.7 6Q19 21 16 21h-5l-4-1Zm0 0H4q-1.5 0-1.5 2v6q0 2 1.5 2h3",
    more: "M4 12h.1M12 12h.1M20 12h.1",
    wps: "M2 9h7l3 6 3-6h7l-5 11-2-4 2-4h-1l-4 8-4-8H7l2 4-2 4Z",
    feishu: "M2 6h7l7 8 6-5q-2 12-15 9Z",
    cloud: "M16 19a8 8 0 1 1 3-8M16 15l3 3 3-3",
  };

  function icon(name, label) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", name === "wordmark" ? "0 0 154 44" : "0 0 24 24");
    svg.setAttribute("class", name);
    if (label) svg.setAttribute("aria-label", label);
    const path = document.createElementNS(ns, "path");
    path.setAttribute("d", paths[name]);
    svg.append(path);
    return svg;
  }

  function box(className, ...children) {
    const el = document.createElement("div");
    el.className = className;
    el.append(...children);
    return el;
  }

  function sidebar(c) {
    const side = box("sidebar", box("side-head", icon("wordmark", "Kimi"), icon("panel", "收起侧边栏")),
      box("nav-item new", icon("chat"), "新建对话"), box("nav-item", icon("search"), "搜索对话"),
      box("nav-item", icon("folder"), "项目"));
    if (c.history?.length) {
      const history = box("history", box("side-label", "历史对话"));
      for (const title of c.history) {
        history.append(box(title === c.title ? "history-item active" : "history-item", title));
      }
      side.append(history);
    }
    side.append(box("nav-item download", icon("laptop"), "使用客户端"));
    return side;
  }

  function header(c, home) {
    const left = box("left");
    if (c.frame === "session") left.append(icon("panel", "展开侧边栏"));
    const center = home ? box("upgrade", icon("music"), "升级套餐") : box("title", c.title || "Kimi");
    const right = box("options");
    if (!home) right.append(icon("share", "分享"), icon("more", "更多"));
    return box("topbar", left, center, right);
  }

  function attachments(images, files) {
    const group = box("attachments");
    for (const src of images || []) {
      if (typeof src !== "string" ||
          !/^data:image\/(?:png;base64,iVBORw0KGgo|jpeg;base64,\/9j\/)[A-Za-z0-9+/]*={0,2}$/.test(src)) {
        throw new Error("Kimi: expected an embedded PNG or JPEG");
      }
      const img = document.createElement("img");
      img.alt = "";
      img.src = src;
      group.append(img);
    }
    for (const file of files || []) group.append(box("file-card", icon("file"), box("filename", file)));
    return group;
  }

  function message(m, framed) {
    const user = m.role === "user";
    const row = box(user ? "message user" : "message assistant");
    if (m.images?.length || m.files?.length) row.append(attachments(m.images, m.files));
    if (user) {
      if (m.text) row.append(box("bubble", m.text));
      return row;
    }
    if (m.thinking) row.append(box("thinking", m.thinking));
    if (m.nodes?.length) {
      const body = box("markdown");
      appendRich(body, m.nodes);
      row.append(body);
    } else if (m.text) {
      row.append(box("plain", m.text));
    }
    if (framed) {
      const dislike = icon("like", "踩");
      dislike.classList.add("dislike");
      row.append(box("actions", icon("copy", "复制"), icon("retry", "重新生成"), icon("share", "分享"),
        icon("like", "赞"), dislike, icon("more", "更多")));
    }
    return row;
  }

  function composer(c) {
    const input = box("composer");
    if (c.images?.length) input.append(attachments(c.images));
    input.append(c.prompt ? box("draft", c.prompt) : box("draft placeholder", "给 Kimi 发送消息"));
    const model = c.model || "快速";
    const modes = box("model");
    for (const name of model === "快速" || model === "进阶" ? ["快速", "进阶"] : [model]) {
      modes.append(box(name === model ? "mode selected" : "mode", name));
    }
    input.append(box("tools", icon("plus", "添加附件"), modes, icon("mic", "语音输入"),
      box("submit", icon("send", "发送"))));
    return input;
  }

  function welcome(c) {
    const plugins = box("plugins", icon("wps"), icon("feishu"), icon("cloud"));
    const tray = box("tray", box("tool", icon("folder"), "新建项目"), box("tool", plugins, "插件"),
      box("tool client", icon("laptop"), "使用客户端"));
    const shortcuts = box("shortcuts");
    for (const [name, text] of [["cube", "3D Make"], ["slides", "PPT"], ["research", "深度研究"],
      ["file", "文档"], ["build", "构建应用"], ["grid", "表格"], ["brush", "设计"]]) {
      shortcuts.append(box("shortcut", icon(name), text));
    }
    return box("welcome", icon("wordmark", "Kimi"), composer(c), tray, shortcuts);
  }

  function fitTables(thread) {
    for (const table of thread.querySelectorAll("table")) {
      const parent = table.parentElement;
      const style = getComputedStyle(parent);
      const width = parent.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
      // Chromium rounds individual column widths again after applying zoom.
      let zoom = 1;
      for (let pass = 0; pass < 4 && width > 2; pass++) {
        const actual = table.getBoundingClientRect().width;
        if (actual <= width) break;
        zoom *= (width - 2) / actual;
        table.style.zoom = zoom;
      }
    }
  }

  window.renderKimi = async c => {
    const root = document.getElementById("workspace");
    const frame = c.frame ?? "workspace";
    const framed = frame !== "none";
    const home = !c.messages?.length;
    const fallback = '"Segoe UI", "Microsoft YaHei UI", "PingFang SC", sans-serif';
    root.style.setProperty("--font", await window.sessionFont(c.font, fallback, "Kimi"));
    root.style.setProperty("--size", `${c.fontSize ?? 16}px`);
    root.style.setProperty("--gap", `${c.lineGap ?? 0}px`);
    root.style.width = `${Math.max(480, c.width ?? 1440)}px`;
    root.dataset.frame = frame;
    root.dataset.appearance = c.appearance ?? "dark";
    root.replaceChildren();
    if (frame === "workspace") root.append(sidebar(c));
    const main = box(home && framed ? "main new-chat" : "main");
    if (framed) main.append(header(c, home));
    const thread = box("thread");
    if (home && framed) thread.append(welcome(c));
    for (const m of c.messages || []) thread.append(message(m, framed));
    if (framed && c.suggestions?.length) {
      const list = box("suggestions");
      for (const item of c.suggestions) list.append(box("suggestion", item));
      thread.append(list);
    }
    main.append(thread);
    if (framed) {
      if (home) main.append(box("explore", icon("bulb"), "探索灵感"));
      else main.append(composer(c), box("notice", "内容由 AI 生成，请仔细甄别"));
    }
    root.append(main);
    await document.fonts.ready;
    await Promise.all([...root.querySelectorAll("img")].map(img => img.decode()));
    fitTables(thread);
    return [];
  };
})();
