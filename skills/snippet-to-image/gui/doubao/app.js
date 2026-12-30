"use strict";

(() => {
  const paths = {
    next: "M9.5 5.5 14 12l-4.5 6.5",
    search: "M17 10.5a7 7 0 1 1-14 0 7 7 0 0 1 14 0ZM15.5 15.5 21 21",
    panel: "M8 3h8q5 0 5 5v8q0 5-5 5H8q-5 0-5-5V8q0-5 5-5ZM9 3v18",
    edit: "M11 3H8Q3 3 3 8v8q0 5 5 5h8q5 0 5-5v-4M9 15l1-4 8-8q1.4-1.4 3 0t0 3l-8 8-4 1Z",
    chat: "M22 11c0 5-4.4 8.5-10 8.5h-1.3L5 22l.9-4.2A8.2 8.2 0 0 1 2 11C2 6 6.4 2.5 12 2.5S22 6 22 11Z",
    palette: "M13 2C7 1.4 2 6 2 12a10 10 0 0 0 8 9.8c3 .6 3-1 3.4-2.8.4-1.9 1.6-2.5 4-2.5 3 0 5-2.4 4.5-5.8A10 10 0 0 0 13 2ZM7 12h.8M10 7.6h.8M15 8.2h.8M17.6 12h.8",
    desk: "M7 3a3.5 3.5 0 1 1 0 7 3.5 3.5 0 1 1 0-7ZM7 14a3.5 3.5 0 1 1 0 7 3.5 3.5 0 1 1 0-7ZM17 14a3.5 3.5 0 1 1 0 7 3.5 3.5 0 1 1 0-7ZM17 2l1.2 3.3L21.5 7l-3.3 1.2L17 12l-1.4-3.8L12.5 7l3.1-1.7Z",
    layers: "m2.5 8 9.5-5.5L21.5 8 12 13.5ZM8 11l-5.5 4.5L12 21l9.5-5.5L16 11",
    library: "M8 6V5q.5-3 4-2.7l6 1q4 .6 3.5 4.4l-1 7q-.4 3-4 3M6 6l6-1q3-.4 3.7 3l1.3 8q.5 4-3 4.5l-6.5 1q-3.4.5-4-3L2.5 10Q2 6.5 6 6ZM9 5.5l.6 4q.2 2 2.4 1.5l4-.6",
    clock: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM12 6v6h4.5",
    mute: "M3 3l18 18M4.8 9H4a2 2 0 0 0-2 2v2q0 2 2 2h2l4.5 4Q13 21 13 18v-1.5M8.8 5.8l2-1.6Q13 2.8 13 6v3m3.2-.6q1.7 2 1 4.6m2-8q4.2 4.4 1.9 11",
    more: "M4 11.9v.2M12 11.9v.2M20 11.9v.2",
    plus: "M12 3v18M3 12h18",
    folder: "M3 10V7q0-4 4-4h2l3 2.5h5q4 0 4 4V16q0 5-5 5H8q-5 0-5-5v-6Zm0 0h18",
    video: "M9 3h6q6 0 6 6v6q0 6-6 6H9q-6 0-6-6V9q0-6 6-6Zm1 5 6 4-6 4Z",
    music: "M9 17V5l11-2v12M9 17a3 2.5 0 1 1-6 0 3 2.5 0 1 1 6 0ZM20 15a3 2.5 0 1 1-6 0 3 2.5 0 1 1 6 0Z",
    photo: "M9 3h6q6 0 6 6v6q0 6-6 6H9q-6 0-6-6V9q0-6 6-6ZM3 14q7-8 18 2M15.5 8h1",
    write: "M9 3h6q6 0 6 6v6q0 6-6 6H9q-6 0-6-6V9q0-6 6-6ZM8 9h6m-6 5h9",
    record: "M6 6a3 3 0 0 1 6 0v5a3 3 0 0 1-6 0ZM2 11a7 7 0 0 0 14 0m-7 7v4m8-16h5m-3 5h3m-4 5h4",
    grid: "M5 3h3q2 0 2 2v3q0 2-2 2H5q-2 0-2-2V5q0-2 2-2Zm11 0h3q2 0 2 2v3q0 2-2 2h-3q-2 0-2-2V5q0-2 2-2ZM5 14h3q2 0 2 2v3q0 2-2 2H5q-2 0-2-2v-3q0-2 2-2Zm11 0h3q2 0 2 2v3q0 2-2 2h-3q-2 0-2-2v-3q0-2 2-2Z",
    mic: "M8.5 6a3.5 3.5 0 1 1 7 0v5a3.5 3.5 0 1 1-7 0ZM4 10.5a8 8 0 0 0 16 0M12 19v3",
    send: "M12 20V4M5 11l7-7 7 7",
    copy: "M6 16q-3 0-3-3V6q0-3 3-3h7q3 0 3 3M11 8h7q3 0 3 3v7q0 3-3 3h-7q-3 0-3-3v-7q0-3 3-3Z",
    read: "M3 9h3l5-4q2-1.5 2 1v12q0 2.5-2 1l-5-4H3q-1 0-1-1v-4q0-1 1-1Zm13.5-.5q3 3.5 0 7M19 5.5q6 6.5 0 13",
    share: "M12 15V2.5M7 7.5l5-5 5 5M7 10H6q-3 0-3 3v5q0 3 3 3h12q3 0 3-3v-5q0-3-3-3h-1",
    retry: "M20.5 4v6h-6M20 9a8.5 8.5 0 1 0 0 6",
    like: "M7 10c3-2 4.5-5 5-7 1-2.5 4 0 3.5 3l-.6 3H19q3 0 2.5 3l-1.7 6Q19 21 16 21h-5l-4-1Zm0 0H4q-1.5 0-1.5 2v6q0 2 1.5 2h3",
    file: "M14 2H7Q4 2 4 5v14q0 3 3 3h10q3 0 3-3V8ZM14 2v4q0 2 2 2h4M8 13h8m-8 4h5",
  };

  function icon(name, label) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("class", name);
    if (label) svg.setAttribute("aria-label", label);
    const path = document.createElementNS(ns, "path");
    path.setAttribute("d", paths[name]);
    svg.append(path);
    return svg;
  }

  function box(className, ...children) {
    const element = document.createElement("div");
    element.className = className;
    element.append(...children);
    return element;
  }

  function sidebar(c) {
    const brand = box("brand", "豆包", icon("next"));
    const side = box("sidebar", box("side-head", brand, icon("search", "搜索")));
    for (const [name, text] of [
      ["edit", "新工作任务"], ["chat", "新对话"], ["palette", "创作"], ["desk", "工作台"],
      ["layers", "插件 · 技能"], ["library", "资料库"], ["clock", "定时任务"],
    ]) {
      const row = box("nav-item", icon(name), text);
      if (name === "palette") row.append(box("badge", "新"));
      side.append(row);
    }
    side.append(box("side-label", "项目", icon("next")));
    if (c.history?.length) {
      const history = box("history", box("side-label", "最近"));
      for (const title of c.history) {
        const item = box("history-item", title);
        if (title === c.title) item.classList.add("active");
        history.append(item);
      }
      side.append(history);
    }
    return side;
  }

  function attachments(images, files) {
    const group = box("attachments");
    for (const src of images || []) {
      if (typeof src !== "string" ||
          !/^data:image\/(?:png;base64,iVBORw0KGgo|jpeg;base64,\/9j\/)[A-Za-z0-9+/]*={0,2}$/.test(src)) {
        throw new Error("Doubao: expected an embedded PNG or JPEG");
      }
      const image = document.createElement("img");
      image.alt = "";
      image.src = src;
      group.append(image);
    }
    for (const file of files || []) group.append(box("file-card", icon("file"), box("filename", file)));
    return group;
  }

  function message(m, actions) {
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
    if (actions) {
      const dislike = icon("like", "踩");
      dislike.classList.add("dislike");
      const buttons = [icon("copy", "复制"), icon("read", "朗读"), icon("like", "赞"), dislike,
        icon("share", "分享"), icon("retry", "重试"), icon("more", "更多")];
      row.append(box("actions", ...buttons.map(button => box("action", button))));
    }
    return row;
  }

  function composer(c) {
    const input = box("composer");
    if (c.images?.length) input.append(attachments(c.images));
    input.append(c.prompt ? box("draft", c.prompt) : box("draft placeholder", "发消息或按住空格说话..."));
    const tools = box("tools", icon("plus", "添加"), box("separator"));
    for (const [name, label] of [
      ["chat", "对话"], ["folder", "项目"], ["video", "视频生成"], ["music", "音乐生成"],
      ["photo", "图片生成"], ["write", "帮我写作"], ["record", "录音转写"], ["grid", "更多技能"],
    ]) {
      const tool = box(`tool tool-${name}`, icon(name), label);
      if (["chat", "folder", "grid"].includes(name)) tool.append(icon("next"));
      tools.append(tool);
    }
    const submit = c.prompt?.trim() || c.images?.length;
    tools.append(box("model", box("model-name", c.model ?? "快速"), icon("next")),
      submit ? box("submit", icon("send", "发送")) : box("voice", icon("mic", "语音输入")));
    input.append(tools);
    return input;
  }

  window.renderDoubao = async c => {
    const root = document.getElementById("workspace");
    const frame = c.frame ?? "workspace";
    const framed = frame !== "none";
    const empty = !c.messages?.length;
    const fallback = '"Segoe UI", "Microsoft YaHei UI", "PingFang SC", sans-serif';
    root.style.setProperty("--font", await window.sessionFont(c.font, fallback, "Doubao"));
    root.style.setProperty("--size", `${c.fontSize ?? 16}px`);
    root.style.setProperty("--gap", `${c.lineGap ?? 0}px`);
    root.style.width = `${Math.max(480, c.width ?? 1440)}px`;
    root.dataset.frame = frame;
    root.replaceChildren();
    if (frame === "workspace") root.append(sidebar(c));
    const main = box(empty ? "main new-chat" : "main");
    if (framed) {
      const header = box("topbar", icon("panel", "侧边栏"), box("title", empty ? "" : c.title ?? ""),
        box("options", icon("mute", "静音"), icon("more", "更多")));
      main.append(header);
    }
    const thread = box("thread");
    if (empty) {
      const tabs = box("tabs", box("selected", "对话"), box("tab", "工作"));
      thread.append(box("welcome", box("greeting", "有什么我能帮你的吗？"), tabs));
      if (c.suggestions?.length) {
        const list = box("suggestions", box("suggestion-label", "为你推荐"));
        for (const text of c.suggestions) list.append(box("suggestion", text));
        thread.append(list);
      }
    } else {
      for (const m of c.messages) thread.append(message(m, framed));
    }
    main.append(thread);
    if (framed) main.append(composer(c));
    root.append(main);
    await document.fonts.ready;
    await Promise.all([...root.querySelectorAll("img")].map(image => image.decode()));
    // Check again after zooming because Chromium rounds each column separately.
    for (const table of thread.querySelectorAll("table")) {
      const parent = table.parentElement;
      const style = getComputedStyle(parent);
      const width = parseFloat(style.width) - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight)
        - parseFloat(style.borderLeftWidth) - parseFloat(style.borderRightWidth);
      let zoom = 1;
      for (let pass = 0; pass < 4 && width > 2; pass++) {
        const actual = table.getBoundingClientRect().width;
        if (actual <= width) break;
        zoom *= (width - 2) / actual;
        table.style.zoom = zoom;
      }
    }
    return [];
  };
})();
