"use strict";

(() => {
  const paths = {
    logo: "M12 .7A11.3 11.3 0 1 0 12 23.3 11.3 11.3 0 1 0 12 .7Z",
    face: "M4 9.1c.1-.9.8-1 1.5-.4l2.3 1.9c2.1-2.9 5.4-4.5 9.5-4 2.2.2 3.7 1.7 3.5 4.1-.3 4.6-3.7 7.2-9.2 7.2C6.9 17.9 3.6 14.6 4 9.1Z",
    eyes: "M11.5 11.7v1.5m4.9-2.3v1.5",
    panel: "M7 3h10q5 0 5 5v8q0 5-5 5H7q-5 0-5-5V8q0-5 5-5Zm3 0v18M6 9h.2M6 13h.2",
    chat: "M5 18.4a9.7 9.7 0 1 1 5 3.1l-6.5 1.1Z",
    plus: "M12 4v16M4 12h16",
    fast: "M13.5 2.5 3.6 13.1q-.9 1.1.5 1.1h6l-.5 6.7q-.1 1.7 1.2.5L21 10.3q.9-1.2-.6-1.2h-6l.5-6.1q.1-1.9-1.4-.5Z",
    down: "m6 9 6 6 6-6",
    globe: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM2 12h20M12 2c-5.6 4-5.6 16 0 20 5.6-4 5.6-16 0-20Z",
    art: "M12 2c6 0 10 4 10 9.6 0 3.2-2.7 4.5-5.3 3.8-3.3-.8-4.6 1.4-3 4.6.7 1.5-.7 2-2 2A10 10 0 0 1 12 2ZM6.4 12h.5m1.5-4 1-.7m3.5-.6 1.2.4m2.6 2.3.5 1",
    video: "M13 3H7Q3 3 3 7v10q0 4 4 4h10q4 0 4-4v-5M19 2c0 3-1 4-4 4 3 0 4 1 4 4 0-3 1-4 4-4-3 0-4-1-4-4ZM10 9l5 3-5 3Z",
    research: "M7 9 3 10q-1.5.5-1 2l1 3q.5 1.5 2 1l4-1m-3-8 10-4 4 10-10 4Zm10-4q3-2 4.2 1l2 5q1.2 3-2.2 4m-8 4-4 5m7-6 5 6",
    slides: "M8 3h8q5 0 5 5v8q0 5-5 5H8q-5 0-5-5V8q0-5 5-5Zm0 0v18m4-5V8h2a2.7 2.7 0 0 1 0 5.4h-2",
    pen: "m3 18 13-13q2.2-2.1 4.3 0t0 4.3L7.6 22H3Zm9.5-9.5 4.2 4.2M5.5 3q0 3.5 3.5 3.5-3.5 0-3.5 3.5 0-3.5-3.5-3.5 3.5 0 3.5-3.5Z",
    more: "M9.5 6.3a3.3 3.3 0 1 1-6.6 0 3.3 3.3 0 1 1 6.6 0Zm0 11.4a3.3 3.3 0 1 1-6.6 0 3.3 3.3 0 1 1 6.6 0Zm11.6 0a3.3 3.3 0 1 1-6.6 0 3.3 3.3 0 1 1 6.6 0ZM17.8 3v6.6m-3.3-3.3h6.6",
    send: "M12 21V3m-7.5 7.5L12 3l7.5 7.5",
  };

  function icon(name, label) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("class", `yb-icon ${name}`);
    if (label) svg.setAttribute("aria-label", label);
    for (const part of name === "logo" ? ["logo", "face", "eyes"] : [name]) {
      const path = document.createElementNS(ns, "path");
      path.setAttribute("d", paths[part]);
      svg.append(path);
    }
    return svg;
  }

  function box(className, ...items) {
    const element = document.createElement("div");
    element.className = className;
    if (items.length === 1 && typeof items[0] === "string") {
      element.textContent = items[0];
      return element;
    }
    for (const item of items) {
      if (typeof item !== "string") element.append(item);
      else {
        const span = document.createElement("span");
        span.textContent = item;
        element.append(span);
      }
    }
    return element;
  }

  function sidebar(c) {
    const side = box("sidebar", box("brand", icon("logo"), "腾讯元宝", icon("panel", "收起侧边栏")),
      box("new-chat", icon("plus"), "新对话"), box("category", "最近对话"));
    for (const title of c.history) side.append(box(title === c.title ? "history-item current" : "history-item", title));
    return side;
  }

  function suggestions(items) {
    const list = box("suggestions");
    for (const text of items) list.append(box("suggestion", text));
    return list;
  }

  function welcome(c) {
    const examples = ["怎么写会议记录能抓住重点？", "故宫地下为何会有暗沟，有什么秘密？", "香蕉一生只开一次花吗？",
      "彗星的“尾巴”从何而来？", "为什么雨后有时会出现两道彩虹？"];
    return box("welcome", box("greeting", "Hi，我是元宝"), box("subtitle", "聊天、写作、搜索都在行，助你灵感无限"),
      suggestions(c.suggestions?.length ? c.suggestions : examples));
  }

  function composer(c) {
    const input = box("composer");
    if (c.images?.length) {
      const previews = box("previews");
      for (const src of c.images) {
        if (!/^data:image\/(?:png;base64,iVBORw0KGgo|jpeg;base64,\/9j\/)[A-Za-z0-9+/]*={0,2}$/.test(src)) {
          throw new Error("Yuanbao: expected an embedded PNG or JPEG");
        }
        const img = document.createElement("img");
        img.alt = "";
        img.src = src;
        previews.append(img);
      }
      input.append(previews);
    }
    const search = box("tool search-tool", icon("globe"), "联网搜索");
    search.setAttribute("role", "switch");
    search.setAttribute("aria-checked", String(c.search ?? true));
    const model = c.model || (c.deep_think ? "深度思考" : "快速回答");
    const tools = box("tools", box("upload", icon("plus", "上传附件")),
      box("tool model", icon(c.deep_think ? "research" : "fast"), model, icon("down")), search);
    for (const [name, label] of [["art", "AI 生图"], ["video", "AI 生视频"], ["research", "深度研究"],
      ["slides", "PPT 生成"], ["pen", "写作"], ["more", "更多"]]) {
      tools.append(box(`tool ${name}-tool`, icon(name), label));
    }
    const ready = c.prompt?.trim() || c.images?.length;
    tools.append(box(ready ? "submit ready" : "submit", icon("send", "发送")));
    input.append(box(c.prompt ? "draft" : "draft placeholder", c.prompt || "发送消息"), tools);
    return input;
  }

  function thread(c, framed) {
    const list = box("thread");
    for (const message of c.messages) {
      const row = window.dialogueMessage(message);
      if (framed && message.role === "assistant") {
        const byline = box("byline", icon("logo"), "元宝");
        if (message.sources?.length) {
          byline.append(box("reference-count", icon("globe"), `已参考 ${message.sources.length} 个来源`));
        }
        row.prepend(byline);
      }
      list.append(row);
    }
    return list;
  }

  window.renderYuanbao = async c => {
    const root = document.getElementById("workspace");
    const frame = c.frame ?? "workspace";
    const home = !c.messages?.length;
    const expanded = frame === "workspace" && c.history?.length;
    const fallback = '"Segoe UI", "Microsoft YaHei UI", "PingFang SC", sans-serif';
    root.style.setProperty("--font", await window.sessionFont(c.font, fallback, "Yuanbao"));
    root.style.setProperty("--size", `${c.fontSize ?? 16}px`);
    root.style.setProperty("--gap", `${c.lineGap ?? 0}px`);
    root.style.width = `${Math.max(480, c.width ?? 1440)}px`;
    root.dataset.frame = frame;
    root.dataset.appearance = c.appearance ?? "dark";
    root.replaceChildren();
    if (expanded) root.append(sidebar(c));
    const main = box(home ? "main home" : "main");
    if (frame !== "none") {
      const bar = box("topbar");
      if (!expanded) bar.append(icon("panel", "展开侧边栏"), icon("chat", "临时对话"));
      if (c.title) bar.append(box("title", c.title));
      main.append(bar);
    }
    main.append(home ? welcome(c) : thread(c, frame !== "none"));
    if (frame !== "none" || home) {
      if (frame !== "none" && !home && c.suggestions?.length) main.append(suggestions(c.suggestions));
      main.append(composer(c));
      if (frame !== "none") main.append(box("notice", "内容由AI生成，仅供参考"));
    }
    root.append(main);
    await document.fonts.ready;
    await Promise.all([...root.querySelectorAll("img")].map(img => img.decode()));
    return [];
  };
})();
