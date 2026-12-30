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
    svg.setAttribute("class", `xh-icon xh-${name}`);
    if (label) svg.setAttribute("aria-label", label);
    const use = document.createElementNS(ns, "use");
    use.setAttribute("href", `#xh-${name}`);
    svg.append(use);
    return svg;
  }

  function picture(src) {
    if (typeof src !== "string" ||
        !/^data:image\/(?:png;base64,iVBORw0KGgo|jpeg;base64,\/9j\/)[A-Za-z0-9+/]*={0,2}$/.test(src)) {
      throw new Error("Xinghuo: expected an embedded PNG or JPEG");
    }
    const img = document.createElement("img");
    img.alt = "";
    img.src = src;
    return img;
  }

  function brand() {
    return box("brand", icon("logo"), "讯飞星火");
  }

  function sidebar(c) {
    const side = box("sidebar", box("side-head", brand(), icon("panel", "收起侧边栏")));
    const library = c.view === "knowledge";
    const links = [["job", "新工作任务"], ["chat", "新对话"], ["date", "定时任务"], ["blocks", "技能连接器"],
      ["agent", "智能体广场"], ["cube", "讯飞开放平台"], ["history", "历史对话"]];
    if (library) links.push(["book", "知识库"]);
    for (const [name, text] of links) {
      const selected = name === "agent" && c.view === "agent" || name === "book" && library;
      side.append(box(selected ? "nav active" : "nav", icon(name), text));
    }
    side.append(box("caption", library ? "我的知识库" : "最近对话"));
    const items = library ? c.collections : c.history;
    for (const item of items || []) {
      const row = box(item === c.title ? "recent active" : "recent");
      if (library) row.append(icon("folder"));
      row.append(box("", item));
      side.append(row);
    }
    return side;
  }

  function avatar(c) {
    return box("avatar", c.view === "agent" && c.avatar ? picture(c.avatar) : icon("logo"));
  }

  function agent(c) {
    const details = box("details", box("agent-name", c.name || c.title || "星火智能体"));
    if (c.description) details.append(box("description", c.description));
    if (c.knowledge?.length) {
      const books = box("books");
      for (const item of c.knowledge) books.append(box("book", icon("book"), box("", item)));
      details.append(books);
    }
    return box("agent-info", avatar(c), details);
  }

  function composer(c) {
    const input = box("composer");
    if (c.images?.length) input.append(box("uploads", ...c.images.map(picture)));
    input.append(box(c.prompt ? "draft" : "draft placeholder", c.prompt || "发消息或语音说话"));
    const tools = box("tools", icon("plus", "上传附件"),
      box("tool", icon("spark"), box("", c.model || "发现"), icon("down")));
    for (const [name, text] of [["mic", "AI录音笔"], ["book", "解题答疑"], ["translate", "文本翻译"],
      ["image", "图像生成"], ["more", "更多"]]) {
      tools.append(box(`tool shortcut ${name}`, icon(name), text));
    }
    const active = c.prompt?.trim() || c.images?.length;
    tools.append(box("send-tools", box("voice", icon("mic", "语音输入")),
      box(active ? "send ready" : "send", icon("send", "发送"))));
    input.append(tools);
    return input;
  }

  function dialogue(main, c, framed) {
    const home = c.view !== "agent" && !c.messages?.length;
    const thread = box("thread");
    if (home) {
      main.classList.add("home");
      if (framed) thread.append(box("switch", box("chosen", "对话"), box("", "工作")));
      thread.append(box("welcome", "今天有什么可以帮你？"));
    }
    if (c.view === "agent") {
      thread.append(agent(c));
      if (c.opening) thread.append(box("opening", c.opening));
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
    if (!home && framed) main.append(composer(c), box("notice", "内容由 AI 生成，请仔细甄别"));
  }

  function fileRow(file, framed) {
    const ext = (file.type || file.name.match(/\.([a-z0-9]{1,5})$/i)?.[1] || "文件").replace(/^\./, "").toUpperCase();
    const kind = /^(XLSX?|CSV)$/.test(ext) ? "sheet" : /^(PDF|PPTX?)$/.test(ext) ? "slide" : "doc";
    const label = box("filename", box(`file-icon ${kind}`, ext.slice(0, 3)), box("", file.name));
    const row = box("file-row");
    if (framed) row.append(box("checkbox"));
    let state = "";
    if (/失败|异常|错误/.test(file.status)) state = "error";
    else if (/正在|中$|等待|排队/.test(file.status)) state = "pending";
    else if (/成功|完成|可用|已解析|已入库/.test(file.status)) state = "success";
    row.append(label, box("type", ext), box("size", file.size || ""), box("time", file.time || ""),
      box(`status ${state}`, file.status || ""));
    if (framed) row.append(icon("dots", "文件操作"));
    return row;
  }

  function knowledge(main, c, framed) {
    const docs = c.documents || [];
    const library = box("library", box("library-name", icon("folder"), box("", c.title || "我的知识库")));
    if (c.description) library.append(box("description", c.description));
    if (framed) {
      const tools = box("library-tools", box("file-tab", `文件管理（${docs.length}）`),
        box("search", icon("search"), "搜索文件"), box("upload", icon("upload"), "上传文件"));
      library.append(tools);
    }
    const header = box("file-row table-head");
    if (framed) header.append(box("checkbox"));
    header.append(box("filename", "文件名称"), box("type", "类型"), box("size", "大小"),
      box("time", "上传时间"), box("state-label", "状态"));
    if (framed) header.append(box("operations", "操作"));
    library.append(header);
    for (const file of docs) library.append(fileRow(file, framed));
    if (!docs.length) library.append(box("empty", icon("folder"), "暂无文件"));
    main.append(library);
  }

  window.renderXinghuo = async c => {
    const root = document.getElementById("workspace");
    const frame = c.frame ?? "workspace";
    const framed = frame !== "none";
    const fallback = '"Segoe UI", "Microsoft YaHei UI", "PingFang SC", sans-serif';
    root.style.setProperty("--font", await window.sessionFont(c.font, fallback, "Xinghuo"));
    root.style.setProperty("--size", `${c.fontSize ?? 16}px`);
    root.style.setProperty("--gap", `${c.lineGap ?? 0}px`);
    root.style.width = `${Math.max(480, c.width ?? 1440)}px`;
    root.dataset.frame = frame;
    root.dataset.view = c.view ?? "chat";
    root.replaceChildren();
    if (frame === "workspace") root.append(sidebar(c));
    const main = box("main");
    if (framed) {
      const bar = box("topbar");
      if (frame === "session") bar.append(icon("panel", "侧边栏"), brand());
      if (c.view === "knowledge") bar.append(box("crumb", "知识库"), box("separator", "/"), box("", c.title || "我的知识库"));
      else if (c.title) bar.append(box("title", c.title));
      main.append(bar);
    }
    if (c.view === "knowledge") knowledge(main, c, framed);
    else dialogue(main, c, framed);
    root.append(main);
    await document.fonts.ready;
    await Promise.all([...root.querySelectorAll("img")].map(img => img.decode()));
    return [];
  };
})();
