"use strict";

(() => {
  const paths = {
    whale: "M33.8 1.8c-.2 3.6-2.7 6.4-5.7 6.8-.1 3.8-1.8 7.7-4.6 10.2.8 1 2.2 1.4 3.6 1.5.5.1.5.6 0 .8-3.3 1.2-6.1.3-8.3-2.9C14 11.1 9.3 7.6 3.6 8.2c-.8.1-1 .4-.9 1.4.4 4.9 4.1 9.2 9.8 10.8-.6-.7-1-1.7-1.2-2.8-.1-.7.6-.9 1.1-.5 2.5 2.6 5.3 4 8.9 4.3-2.1 1.7-6.6 2.8-10.7 1.6C4.9 21.5.5 16.4.3 11.1.1 5.3 5.1.6 11.3 1.5c2.2.3 3.9-1.1 6.4-1.4.6-.1.7.2.3.6-1.2 1.1-1.3 2.3.3 3.8 2.4 2.4 4.9 4.5 7.1 4.7l.3-1.1c-2.3-1.4-3.6-4.2-3-7.6.1-.6.5-.7.8-.2 1.1 2.1 2.8 2 4.4 4.2 1.7-1.5 3.9-1 5.3-2.9.3-.4.6-.3.6.2ZM17.7 9.9c-.5 1.7 1.3 4.7 3.2 5 .9.1 1.1-.8.8-1.6-.5-1.9-3.3-4.7-4-3.4Zm.5.7a.9.9 0 1 1 0 1.8.9.9 0 1 1 0-1.8Z",
    panel: "M8 3h8q5.5 0 5.5 5.5v7q0 5.5-5.5 5.5H8q-5.5 0-5.5-5.5v-7Q2.5 3 8 3Zm.5 0v18",
    search: "M18 10a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0Zm-1.5 6.5 4.5 5",
    chat: "M4.4 17.2A9 9 0 1 1 9 20.4l-5 1 1-4ZM12 8v8m-4-4h8",
    think: "M20 4C15-1 0 14 4 20S25 9 20 4ZM4 4c-5 5 10 20 16 16S9-1 4 4Zm9.5 8a1.5 1.5 0 1 1-3 0 1.5 1.5 0 1 1 3 0Z",
    globe: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0Zm-6 0c0 13-8 13-8 0s8-13 8 0ZM2 12h20",
    clip: "M19 8v6.5a7 7 0 0 1-14 0V7a4.5 4.5 0 0 1 9 0v7a2 2 0 1 1-4 0V8",
    send: "M12 19V5M5 11.5 12 4.5l7 7",
    down: "m6 9 6 6 6-6",
    file: "M14 2H7Q4 2 4 5v14q0 3 3 3h10q3 0 3-3V8ZM14 2v4q0 2 2 2h4M8 13h8m-8 4h5",
    copy: "M6 16q-3 0-3-3V6q0-3 3-3h7q3 0 3 3M11 8h7q3 0 3 3v7q0 3-3 3h-7q-3 0-3-3v-7q0-3 3-3Z",
    retry: "M21 4v6h-6M3 20v-6h6m11.5-4A8.7 8.7 0 0 0 4 8m-.5 6A8.7 8.7 0 0 0 20 16",
    like: "M7 10c3-2 4.5-5 5-7 1-2.5 4 0 3.5 3l-.6 3H19q3 0 2.5 3l-1.7 6Q19 21 16 21h-5l-4-1Zm0 0H4q-1.5 0-1.5 2v6q0 2 1.5 2h3",
    share: "M12 15V2.5M7 7.5l5-5 5 5M7 10H6q-3 0-3 3v5q0 3 3 3h12q3 0 3-3v-5q0-3-3-3h-1",
    phone: "M9 2h6q4 0 4 4v12q0 4-4 4H9q-4 0-4-4V6q0-4 4-4Zm2 16h2",
  };

  function icon(name, label) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", name === "whale" ? "0 0 34 24" : "0 0 24 24");
    svg.setAttribute("class", name);
    if (label) svg.setAttribute("aria-label", label);
    const path = document.createElementNS(ns, "path");
    path.setAttribute("d", paths[name]);
    svg.append(path);
    return svg;
  }

  function box(className, ...items) {
    const element = document.createElement("div");
    element.className = className;
    element.append(...items);
    return element;
  }

  function sidebar(c) {
    const head = box("side-head", box("brand", icon("whale"), "deepseek"), icon("panel", "收起侧边栏"));
    const side = box("sidebar", head, box("new-button", icon("chat"), "开启新对话"),
      box("search-row", icon("search"), "搜索对话"));
    if (c.history?.length) {
      const history = box("history", box("side-label", "最近对话"));
      for (const title of c.history) {
        history.append(box(title === c.title ? "history-item active" : "history-item", title));
      }
      side.append(history);
    }
    side.append(box("download", icon("phone"), "下载 App"));
    return side;
  }

  function topbar(frame, title) {
    const bar = box("topbar");
    if (frame === "session") {
      bar.append(box("collapsed", icon("whale"), box("quick-tools", icon("panel", "展开侧边栏"),
        icon("search", "搜索对话"), icon("chat", "开启新对话"))));
    }
    if (title) bar.append(box("title", title));
    return bar;
  }

  function attachments(images, files) {
    const group = box("attachments");
    for (const src of images || []) {
      if (typeof src !== "string" ||
          !/^data:image\/(?:png;base64,iVBORw0KGgo|jpeg;base64,\/9j\/)[A-Za-z0-9+/]*={0,2}$/.test(src)) {
        throw new Error("DeepSeek: expected an embedded PNG or JPEG");
      }
      const image = document.createElement("img");
      image.alt = "";
      image.src = src;
      group.append(image);
    }
    for (const file of files || []) group.append(box("file-card", icon("file"), box("filename", file)));
    return group;
  }

  function message(m, framed) {
    const user = m.role === "user";
    const row = box(user ? "message user" : "message assistant");
    if (!user && framed) row.append(box("avatar", icon("whale")));
    if (m.images?.length || m.files?.length) row.append(attachments(m.images, m.files));
    if (user) {
      if (m.text) row.append(box("bubble", m.text));
      return row;
    }
    if (m.thinking) {
      row.append(box("thinking", box("thinking-head", icon("think"), "已深度思考", icon("down")),
        box("summary", m.thinking)));
    }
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
      row.append(box("actions", icon("copy", "复制"), icon("retry", "重新生成"),
        icon("like", "赞"), dislike, icon("share", "分享")));
    }
    return row;
  }

  function composer(c) {
    const input = box("composer");
    if (c.images?.length) input.append(attachments(c.images));
    input.append(c.prompt ? box("draft", c.prompt) : box("draft placeholder", "给 DeepSeek 发送消息"));
    const tools = box("tools");
    for (const [name, label, active] of [["think", "深度思考", c.deep_think], ["globe", "智能搜索", c.search ?? true]]) {
      tools.append(box(`tool ${name}-tool${active ? " active" : ""}`, icon(name), label));
    }
    if (c.model) tools.append(box("model", box("model-name", c.model), icon("down")));
    const enabled = c.prompt?.trim() || c.images?.length;
    tools.append(box("submit-tools", icon("clip", "上传附件"),
      box(enabled ? "submit active" : "submit", icon("send", "发送"))));
    input.append(tools);
    return input;
  }

  function fitTables(thread) {
    for (const table of thread.querySelectorAll("table")) {
      const parent = table.parentElement;
      const style = getComputedStyle(parent);
      const width = parent.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
      // Chromium rounds each column independently when zoom changes.
      let zoom = 1;
      for (let pass = 0; pass < 4 && width > 2; pass++) {
        const actual = table.getBoundingClientRect().width;
        if (actual <= width + .5) break;
        zoom *= (width - 2) / actual;
        table.style.zoom = zoom;
      }
    }
  }

  window.renderDeepseek = async c => {
    const root = document.getElementById("workspace");
    const frame = c.frame ?? "workspace";
    const framed = frame !== "none";
    const empty = !c.messages?.length;
    const fallback = '"Segoe UI", "Microsoft YaHei UI", "PingFang SC", sans-serif';
    root.style.setProperty("--font", await window.sessionFont(c.font, fallback, "DeepSeek"));
    root.style.setProperty("--size", `${c.fontSize ?? 16}px`);
    root.style.setProperty("--gap", `${c.lineGap ?? 0}px`);
    root.style.width = `${Math.max(480, c.width ?? 1440)}px`;
    root.dataset.frame = frame;
    root.dataset.appearance = c.appearance ?? "dark";
    root.replaceChildren();
    if (frame === "workspace") root.append(sidebar(c));
    const main = box(empty ? "main new-chat" : "main");
    if (framed) main.append(topbar(frame, c.title));
    const thread = box("thread");
    if (empty) {
      thread.append(box("greeting", icon("whale"), box("welcome", "嗨！今天想聊些什么？")));
    } else {
      for (const m of c.messages) thread.append(message(m, framed));
    }
    main.append(thread);
    if (framed) {
      const input = composer(c);
      main.append(input);
      if (c.suggestions?.length) {
        const suggestions = box("suggestions");
        for (const text of c.suggestions) suggestions.append(box("suggestion", text));
        if (empty) input.after(suggestions);
        else input.before(suggestions);
      }
      if (!empty) main.append(box("notice", "内容由 AI 生成，请仔细甄别"));
    }
    root.append(main);
    await document.fonts.ready;
    await Promise.all([...root.querySelectorAll("img")].map(image => image.decode()));
    fitTables(thread);
    return [];
  };
})();
