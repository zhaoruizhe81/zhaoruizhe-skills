"use strict";

(() => {
  function box(cls, ...children) {
    const el = document.createElement("div");
    el.className = cls;
    if (children.length === 1 && typeof children[0] === "string") el.textContent = children[0];
    else el.append(...children);
    return el;
  }

  function icon(name, label) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("class", `wx-icon wx-${name}`);
    if (label) svg.setAttribute("aria-label", label);
    const use = document.createElementNS(ns, "use");
    use.setAttribute("href", `#wx-${name}`);
    svg.append(use);
    return svg;
  }

  function picture(src) {
    if (typeof src !== "string" ||
        !/^data:image\/(?:png;base64,iVBORw0KGgo|jpeg;base64,\/9j\/)[A-Za-z0-9+/]*={0,2}$/.test(src)) {
      throw new Error("Wenxin: expected an embedded PNG or JPEG");
    }
    const img = document.createElement("img");
    img.alt = "";
    img.src = src;
    return img;
  }

  function brand() {
    return box("brand", icon("logo"), box("wordmark", "文心"));
  }

  function sidebar(c) {
    const side = box("sidebar", box("side-head", brand(), icon("search", "搜索")));
    const links = [["new", "新对话"], ["task", "新任务"], ["clock", "定时任务"],
      ["skills", "技能广场"], ["books", "知识库"], ["star", "收藏夹"]];
    if (c.view === "image") links.push(["image", "图片生成"]);
    const active = c.view === "agent" ? "skills" : c.view === "image" ? "image" : !c.messages?.length && "new";
    for (const [name, text] of links) {
      const row = box(name === active ? "side-row active" : "side-row", icon(name), text);
      if (name === "new") row.append(icon("chat", "临时对话"));
      side.append(row);
    }
    if (c.history?.length) {
      side.append(box("side-caption", "最近对话"));
      for (const text of c.history) side.append(box(text === c.title ? "history active" : "history", text));
    }
    return side;
  }

  function avatar(c) {
    return box("avatar", c.view === "agent" && c.avatar ? picture(c.avatar) : icon("logo"));
  }

  function agent(c) {
    const intro = box("intro", avatar(c), box("agent-name", c.name || c.title || "文心智能体"));
    if (c.description) intro.append(box("description", c.description));
    if (c.knowledge?.length) {
      const list = box("knowledge");
      for (const name of c.knowledge) list.append(box("source-tag", icon("books"), box("", name)));
      intro.append(list);
    }
    return intro;
  }

  function composer(c) {
    const studio = c.view === "image";
    const input = box("composer");
    if (c.images?.length) input.append(box("thumbnails", ...c.images.map(picture)));
    const hint = studio ? "描述你想生成的画面" : "有问题，随时问我";
    input.append(box(c.prompt ? "draft" : "draft placeholder", c.prompt || hint));
    const tools = box("tools");
    if (studio) {
      tools.append(box("tool selected", icon("image"), "图片生成"));
      for (const param of [c.model, c.reference, c.ratio, c.resolution, c.count && `${c.count}张`]) {
        if (param) tools.append(box("tool parameter", box("", param), icon("down")));
      }
    } else {
      tools.append(box("tool", icon("chat"), box("", c.model || "对话"), icon("down")));
      for (const [name, text] of [["image", "图片生成"], ["write", "帮我写作"], ["slides", "PPT生成"], ["more", "更多"]]) {
        tools.append(box(`tool shortcut ${name}`, icon(name), text));
      }
    }
    tools.append(box("send-tools", icon("mic", "语音输入"), icon("add", "添加附件"), box("send", icon("up", "发送"))));
    input.append(tools);
    return input;
  }

  function chat(main, c, framed) {
    const home = c.view !== "agent" && !c.messages?.length;
    const thread = box("thread");
    if (home) {
      main.classList.add("home");
      thread.append(box("welcome", "我已准备好，你随时问我～"));
      if (framed) thread.append(box("switch", box("chosen", "对话"), box("", "任务")));
    }
    if (c.view === "agent") {
      thread.append(agent(c));
      if (c.opening) thread.append(box("answer", avatar(c), box("opening", c.opening)));
    }
    for (const m of c.messages || []) {
      const message = window.dialogueMessage(m);
      thread.append(m.role === "assistant" && framed ? box("answer", avatar(c), message) : message);
    }
    main.append(thread);
    if (home && framed) main.append(composer(c));
    if (c.suggestions?.length && (framed || !c.messages?.length)) {
      main.append(box("suggestions", ...c.suggestions.map(text => box("suggestion", text))));
    }
    if (!home && framed) main.append(composer(c));
  }

  function record(row, framed) {
    const item = box("record");
    if (row.references?.length) item.append(box("thumbnails", ...row.references.map(picture)));
    if (row.prompt) item.append(box("record-prompt", row.prompt));
    const info = box("record-info");
    for (const value of [row.model, row.ratio, row.resolution, row.reference, row.count && `${row.count}张`]) {
      if (value) info.append(box("setting", value));
    }
    if (row.time) info.append(box("timestamp", row.time));
    if (row.status) info.append(box("status", row.status));
    if (info.childElementCount) item.append(info);
    if (row.images?.length) {
      const gallery = box("gallery", ...row.images.map(picture));
      gallery.style.setProperty("--columns", Math.min(4, row.images.length));
      if (/^[1-9]\d{0,3}:[1-9]\d{0,3}$/.test(row.ratio)) {
        gallery.style.setProperty("--ratio", row.ratio.replace(":", "/"));
      }
      item.append(gallery);
    }
    if (framed) item.append(box("record-actions", box("tool", icon("write"), "重新编辑"), box("tool", icon("retry"), "重新生成")));
    return item;
  }

  function studio(main, c, framed) {
    const thread = box("thread studio");
    for (const row of c.records || []) thread.append(record(row, framed));
    if (!c.records?.length) {
      if (framed) thread.append(box("welcome", icon("image"), "图片生成"));
      else thread.append(record({...c, images: [], references: c.images}, false));
    }
    main.append(thread);
    if (framed) main.append(composer(c));
  }

  window.renderWenxin = async c => {
    const root = document.getElementById("workspace");
    const frame = c.frame ?? "workspace";
    const framed = frame !== "none";
    const fallback = '"Segoe UI", "Microsoft YaHei UI", "PingFang SC", sans-serif';
    root.style.setProperty("--font", await window.sessionFont(c.font, fallback, "Wenxin"));
    root.style.setProperty("--size", `${c.fontSize ?? 16}px`);
    root.style.setProperty("--gap", `${c.lineGap ?? 0}px`);
    root.style.width = `${Math.max(480, c.width ?? 1440)}px`;
    root.dataset.frame = frame;
    root.dataset.view = c.view ?? "chat";
    root.replaceChildren();
    if (frame === "workspace") root.append(sidebar(c));
    const main = box("main");
    if (framed) {
      const bar = box("topbar", icon("panel", "侧边栏"));
      if (frame === "session") bar.append(brand());
      if (c.title) bar.append(box("title", c.title));
      main.append(bar);
    }
    if (c.view === "image") studio(main, c, framed);
    else chat(main, c, framed);
    if (framed) main.append(box("notice", "内容由AI生成，仅供参考"));
    root.append(main);
    await document.fonts.ready;
    await Promise.all([...root.querySelectorAll("img")].map(img => img.decode()));
    return [];
  };
})();
