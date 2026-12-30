"use strict";

(() => {
  const paths = {
    mark: "M6.6 5.5 8.9 1.7a3.2 3.2 0 0 1 5.9 1.5h5a3.1 3.1 0 1 1 0 6.2H8.9a2.6 2.6 0 0 1-2.3-3.9Z",
    wordmark: "M1 3 16 .9l.6 2.8-6.3.9v4.2h7.8v2.8h-7.8V21H7.4v-9.4H0V8.8h7.4V5L1.6 5.8ZM20 2l2.4-1.4 3.1 4.5-2.4 1.5ZM26 1.5h12V21h-5.4v-2.7h2.6v-14H26ZM20.5 7.4h2.8V21h-2.8ZM25.3 7h8.1v9.8h-8.1Zm2.5 2.4v5h3.1v-5Z",
    search: "M20 11a9 9 0 1 1-18 0 9 9 0 1 1 18 0Zm-2.5 6.5 4.8 4.8",
    collapse: "M5 2h14q3 0 3 3v14q0 3-3 3H5q-3 0-3-3V5q0-3 3-3ZM9 2v20m9-14-4 4 4 4",
    plus: "M12 3v18M3 12h18",
    temporary: "M7 2h10q5 0 5 5v5q0 5-5 5H9l-7 5V7q0-5 5-5Z",
    cloud: "M4 4h9q2 0 2 2v9q0 2-2 2H4q-2 0-2-2V6q0-2 2-2Zm12 2 4.5 1.4q2 .6 1.4 2.6l-3 10q-.5 2-2.4 1.4L7 18.6q-1.1-.3-1.3-1.6",
    create: "M12 4H5Q3 4 3 6v12q0 2 2 2h13q2 0 2-2v-6m-1-10q0 4 4 4-4 0-4 4 0-4-4-4 4 0 4-4ZM11 9q0 3 3 3-3 0-3 3 0-3-3-3 3 0 3-3Z",
    clock: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM12 6v6l4.5 2.5",
    down: "m6 9 6 6 6-6",
    think: "M9 6c.2-5.6 5.8-5.6 6 0 5-2.6 7.9 2.4 3 6 4.9 3.6 2 8.6-3 6-.2 5.6-5.8 5.6-6 0-5 2.6-7.9-2.4-3-6-4.9-3.6-2-8.6 3-6ZM9 6l2 4m7 2h-5m-4 6 2-4",
    video: "M4 4h16q2 0 2 2v12q0 2-2 2H4q-2 0-2-2V6q0-2 2-2Zm6 5 5 3-5 3Z",
    slides: "M4 4h16q2 0 2 2v9q0 2-2 2H4q-2 0-2-2V6q0-2 2-2Zm4 7h8m-5 6-4 5m6-5 4 5",
    menu: "M2 5h20M2 12h14M2 19h8",
    mic: "M16.5 7v5a4.5 4.5 0 0 1-9 0V7a4.5 4.5 0 0 1 9 0ZM4 12a8 8 0 0 0 16 0m-8 8v2m-4 0h8",
    send: "M12 20V4m-6 6 6-6 6 6",
  };

  function icon(name, label) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", {mark: "0 0 26 26", wordmark: "0 0 38 22"}[name] || "0 0 24 24");
    svg.setAttribute("class", `q-icon ${name}`);
    if (label) svg.setAttribute("aria-label", label);
    for (const angle of name === "mark" ? [0, 120, 240] : [0]) {
      const path = document.createElementNS(ns, "path");
      path.setAttribute("d", paths[name]);
      if (angle) path.setAttribute("transform", `rotate(${angle} 13 13)`);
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
    const side = box("sidebar",
      box("side-head", icon("wordmark", "千问"), icon("search", "搜索对话"), icon("collapse", "收起侧边栏")),
      box("tabs", box("selected", "对话"), box("go", "千问 Go!")),
      box("nav", icon("plus"), "新对话", icon("temporary", "临时对话")),
      box("nav", icon("cloud"), "云空间"), box("nav", icon("create"), "千问创作"),
      box("category", "对话分组"), box("nav", icon("plus"), "新分组"),
      box("category", "定时任务"), box("nav", icon("clock"), "新建任务"));
    if (c.history?.length) {
      side.append(box("category", "最近对话"));
      for (const title of c.history) side.append(box(title === c.title ? "history-item current" : "history-item", title));
    }
    return side;
  }

  function composer(c) {
    const input = box("composer");
    if (c.images?.length) {
      const previews = box("previews");
      for (const src of c.images) {
        if (!/^data:image\/(?:png;base64,iVBORw0KGgo|jpeg;base64,\/9j\/)[A-Za-z0-9+/]*={0,2}$/.test(src)) {
          throw new Error("Qwen: expected an embedded PNG or JPEG");
        }
        const img = document.createElement("img");
        img.alt = "";
        img.src = src;
        previews.append(img);
      }
      input.append(previews);
    }
    const think = box("tool think-tool", icon("think"), "深度思考");
    think.setAttribute("role", "switch");
    think.setAttribute("aria-checked", String(!!c.deep_think));
    const ready = c.prompt?.trim() || c.images?.length;
    input.append(box(c.prompt ? "draft" : "draft placeholder", c.prompt || "向千问提问"),
      box("tools", icon("plus", "上传附件"), think, box("tool work", "千问Go!", box("badge", "工作")),
        box("tool movie", icon("video"), "AI生视频"), box("tool presentation", icon("slides"), "PPT创作"),
        box("tool more", icon("menu"), "更多"), box("controls", box("voice", icon("mic", "语音输入")),
          box(ready ? "submit ready" : "submit", icon("send", "发送")))));
    return input;
  }

  window.renderQwen = async c => {
    const root = document.getElementById("workspace");
    const frame = c.frame ?? "workspace";
    const home = !c.messages?.length;
    const fallback = '"Segoe UI", "Microsoft YaHei UI", "PingFang SC", sans-serif';
    root.style.setProperty("--font", await window.sessionFont(c.font, fallback, "Qwen"));
    root.style.setProperty("--size", `${c.fontSize ?? 16}px`);
    root.style.setProperty("--gap", `${c.lineGap ?? 0}px`);
    root.style.width = `${Math.max(480, c.width ?? 1440)}px`;
    root.dataset.frame = frame;
    root.dataset.appearance = c.appearance ?? "light";
    root.replaceChildren();
    if (frame === "workspace") root.append(sidebar(c));
    const main = box(home ? "main home" : "main");
    if (frame !== "none") {
      const model = c.model || (c.deep_think ? "Qwen-深度思考" : "Qwen-快速");
      const bar = box("topbar", box("model", model, icon("down")));
      if (c.title) bar.append(box("title", c.title));
      main.append(bar);
    }
    if (home) {
      main.append(box("greeting", icon("mark"), "你好，我是千问"), composer(c));
    } else {
      const thread = box("thread");
      for (const message of c.messages) {
        const row = window.dialogueMessage(message);
        if (message.role === "assistant" && frame !== "none") row.prepend(icon("mark", "千问"));
        thread.append(row);
      }
      main.append(thread);
    }
    if ((home || frame !== "none") && c.suggestions?.length) {
      const list = box("suggestions");
      for (const text of c.suggestions) list.append(box("suggestion", text));
      main.append(list);
    }
    if (!home && frame !== "none") main.append(composer(c), box("notice", "内容由 AI 生成，请仔细甄别"));
    root.append(main);
    await document.fonts.ready;
    await Promise.all([...root.querySelectorAll("img")].map(img => img.decode()));
    return [];
  };
})();
