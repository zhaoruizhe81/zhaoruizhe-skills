"use strict";

(() => {
  const paths = {
    back: "M10 5l-7 7 7 7M3 12h18",
    down: "M5 9l7 7 7-7",
    right: "M9 5l7 7-7 7",
    panel: "M6 3h12q3 0 3 3v12q0 3-3 3H6q-3 0-3-3V6q0-3 3-3ZM9 3v18",
    search: "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0Zm-2 5 6 6",
    new: "M11 3H7q-4 0-4 4v10q0 4 4 4h10q4 0 4-4v-4M9 15l1-4 8-8q1.5-1.5 3 0t0 3l-8 8Z",
    calendar: "M5 4h14q2 0 2 2v14q0 2-2 2H5q-2 0-2-2V6q0-2 2-2ZM3 9h18M8 2v4m8-4v4",
    plug: "M17 4H9a8 8 0 0 0 0 16h8ZM17 8h5m-5 8h5M6 10v4",
    cloud: "M8 19a7 7 0 1 1 6.9-8A4.4 4.4 0 1 1 18 19Z",
    plus: "M12 3v18M3 12h18",
    add: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM12 7v10M7 12h10",
    mic: "M9 6a3 3 0 1 1 6 0v6a3 3 0 1 1-6 0ZM5.5 11a6.5 6.5 0 0 0 13 0M12 18v3",
    send: "M12 19V5M5 12l7-7 7 7",
    user: "M17 8a5 5 0 1 1-10 0 5 5 0 0 1 10 0ZM4 21a8 8 0 0 1 16 0",
    blocks: "M3 6h8v8H3Zm12-4h7v9h-7ZM3 14v8h15v-6h-7v6",
    stars: "M10 3q1 8 9 8-8 1-9 9-1-8-8-9 7 0 8-8ZM19 2v6m-3-3h6M6 20a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z",
    file: "M14 2H5v20h14V7ZM14 2v5h5M8 12h8m-8 4h6",
    copy: "M4 16V3h12v3M8 8h12v13H8Z",
    retry: "M21 4v6h-6m6 0a9 9 0 1 0-.8 6",
    like: "M7 10c4-2 5-5 5-7 1-2 4-1 4 2l-1 4h4q3 0 2 4l-2 6q-.5 2-3 2H3V10Zm0 0v11",
    more: "M4 12v.1m8-.1v.1m8-.1v.1",
    edit: "M3 16 16 3q1-1 2 0l3 3q1 1 0 2L8 21H3Zm11-11 5 5",
    ai: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM8.5 16l3.5-8 3.5 8M10 13h4",
    info: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM11 11h1v6m0-10v.5",
    remove: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM8 12h8",
    detail: "M2 4h20v16H2ZM8 11a1.5 1.5 0 1 1 0-.1ZM5 16q2-4 5 0m3-7h6m-6 4h4",
    tune: "M3 7h3m5 0h10M6 7a2.5 2.5 0 1 1 0 .1ZM3 17h10m5 0h3m-8 0a2.5 2.5 0 1 1 0 .1Z",
    expand: "M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6",
    clean: "M4 19 2 14 14 2l8 8-10 10H5Zm4-11 8 8m-5 4h11",
    plane: "M2 10 22 3l-7 19-4-8Zm9 4 11-11",
    flow: "M3 9h5v6H3Zm12-6h6v5h-6Zm0 13h6v5h-6ZM8 12h4V5.5h3m-3 6.5v6.5h3",
    book: "M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1Zm0 0v14",
    bot: "M5 7h14q3 0 3 3v7q0 3-3 3H5q-3 0-3-3v-7q0-3 3-3ZM12 7V3H9m-1 9v3m8-3v3",
  };

  function icon(name, label) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("class", `cz-icon cz-i-${name}`);
    if (label) svg.setAttribute("aria-label", label);
    const path = document.createElementNS(ns, "path");
    path.setAttribute("d", paths[name]);
    svg.append(path);
    return svg;
  }

  function box(name, ...children) {
    const el = document.createElement("div");
    el.className = `cz-${name}`;
    el.append(...children);
    return el;
  }

  function image(src) {
    if (typeof src !== "string" || !/^data:image\/(?:png;base64,iVBORw0KGgo|jpeg;base64,\/9j\/)[A-Za-z0-9+/]*={0,2}$/.test(src)) {
      throw new Error("Coze: expected an embedded PNG or JPEG");
    }
    const img = document.createElement("img");
    img.alt = "";
    img.src = src;
    return img;
  }

  function avatar(c) {
    if (c.view === "agent") return box("avatar", c.avatar ? image(c.avatar) : icon("bot"));
    return box("pink", box("eye"), box("eye"));
  }

  function attachments({images = [], files = []}) {
    const items = box("attachments", ...images.map(image));
    for (const file of files) items.append(box("file", icon("file"), box("filename", file)));
    return items;
  }

  function message(m, c) {
    const user = m.role === "user";
    const agent = c.view === "agent";
    const row = box("message");
    row.classList.add(user ? "user" : "assistant");
    const body = box("body");
    if (!user && c.frame !== "none") row.append(avatar(c));
    if (m.images?.length || m.files?.length) body.append(attachments(m));
    if (m.thinking) body.append(box("thinking", m.thinking));
    if (!user && m.nodes?.length) {
      const rich = box("markdown");
      appendRich(rich, m.nodes);
      body.append(rich);
    } else if (m.text) body.append(box("plain", m.text));
    if (!user && c.frame !== "none") {
      const actions = box("actions", icon("copy", "复制"), icon("retry", "重新生成"));
      if (!agent) actions.append(icon("like", "赞"), icon("like", "踩"), icon("more", "更多"));
      body.append(actions);
    }
    row.append(body);
    return row;
  }

  function sidebar(c) {
    const nav = box("sidebar", box("brand", avatar(c), "扣子", box("spacer"), icon("search"), icon("panel")));
    for (const [name, title] of [["new", "新任务"], ["calendar", "日程"], ["plug", "扩展"], ["cloud", "云盘"]]) {
      nav.append(box("nav", icon(name), title));
    }
    nav.append(box("label", "置顶"), box("pinned", avatar(c), box("name", c.name)),
      box("label", "AGENTS", icon("add")));
    if (c.history?.length) {
      nav.append(box("label", "最近"));
      for (const title of c.history) {
        const item = box("history", title);
        if (title === c.title) item.classList.add("active");
        nav.append(item);
      }
    }
    return nav;
  }

  function chatInput(c) {
    const input = box("composer");
    if (c.images?.length) input.append(attachments(c));
    input.append(c.prompt ? box("draft", c.prompt) : box("placeholder", `告诉${c.name}，你想先从哪件事开始...`));
    const submit = box("submit", icon("send", "发送"));
    if (c.prompt?.trim() || c.images?.length) submit.classList.add("ready");
    input.append(box("tools", icon("plus", "添加"), box("cloud", icon("cloud"), "云端"),
      box("model", box("name", c.model || "Auto"), icon("down")), icon("mic", "语音"), submit));
    return box("input", input, box("switch", avatar(c), box("name", c.name), icon("down")));
  }

  function chat(c) {
    const page = box("chat");
    const main = box("main");
    const empty = !c.messages?.length;
    if (c.frame === "workspace") page.append(sidebar(c));
    if (empty) main.classList.add("home");
    if (c.frame !== "none" && (!empty || c.title)) {
      main.append(box("top", icon("panel"), box("title", c.title || c.name), icon("more")));
    }
    const thread = box("thread");
    if (empty) {
      thread.append(box("greeting", "今天想和", box("identity", avatar(c), box("name", c.name)), "聊点什么？"));
    } else {
      for (const m of c.messages) thread.append(message(m, c));
    }
    main.append(thread);
    if (c.frame !== "none") {
      if (empty) main.append(chatInput(c));
      const prompts = c.suggestions?.length ? c.suggestions : empty ? ["介绍一下你自己", "拆解热门赛道", "制作产品对比表"] : [];
      if (prompts.length) {
        const list = box("suggestions");
        prompts.forEach((text, i) => list.append(box("suggestion", icon(["user", "blocks", "stars"][i % 3]), box("text", text))));
        main.append(list);
      }
      if (!empty) main.append(chatInput(c));
    }
    page.append(main);
    return page;
  }

  function skill(label, items, type) {
    const expanded = Boolean(items?.length);
    const head = box("skill-head", icon(expanded ? "down" : "right"), label, box("spacer"));
    if (type === "plug") head.append(icon("ai"));
    head.append(icon("plus"));
    const group = box("skill", head);
    if (expanded) {
      group.append(box("columns", label, box("ops", "操作")));
      for (const item of items) {
        const itemName = box("item-name", icon(type), box("name", item));
        group.append(box("resource", itemName, icon("info"), box("ops", icon("copy"), icon("detail"), icon("remove"))));
      }
    }
    return group;
  }

  function settings(c) {
    const panel = box("settings", box("panel-head", "编排", box("mode", "单 Agent 模式", icon("down"))),
      box("section", "模型"), box("model-select", icon("stars"), box("name", c.model || "豆包·1.5·Pro"), icon("down"), icon("tune")),
      box("section", "技能"), skill("插件", c.plugins, "plug"), skill("工作流", c.workflows, "flow"),
      box("section", "知识"), skill("知识库", c.knowledge, "book"), box("section", "记忆"), skill("变量"), skill("数据库"),
      box("section", "对话体验"));
    for (const [title, value] of [["开场白", c.opening], ["用户问题建议", c.suggestions?.join("\n")]]) {
      const group = box("skill", box("skill-head", icon(value ? "down" : "right"), title));
      if (value) group.append(box("setting-value", value));
      panel.append(group);
    }
    return panel;
  }

  function preview(c) {
    const framed = c.frame !== "none";
    const panel = box("preview");
    if (framed) panel.append(box("panel-head", "预览与调试", box("ops", icon("clean", "清空对话"), icon("expand", "全屏"))));
    const thread = box("thread");
    if (!c.messages?.length) {
      const intro = box("intro");
      if (framed) intro.append(avatar(c));
      if (framed || !c.opening) intro.append(box("agent-name", c.title));
      if (c.opening) intro.append(box("opening", c.opening));
      thread.append(intro);
    } else {
      for (const m of c.messages) thread.append(message(m, c));
    }
    if (framed && c.suggestions?.length) {
      for (const text of c.suggestions) thread.append(box("question", text, icon("right")));
    }
    panel.append(thread);
    if (framed) {
      const input = box("composer", c.prompt ? box("draft", c.prompt) : box("placeholder", "输入消息，按 Enter 发送"),
        box("tools", icon("add"), box("spacer"), box("submit", icon("plane", "发送"))));
      if (c.prompt?.trim()) input.classList.add("ready");
      panel.append(input);
    }
    return panel;
  }

  function agent(c) {
    const page = box("agent");
    if (c.frame === "workspace") {
      const header = box("header", icon("back"), avatar(c), box("title", c.title), icon("edit"), box("spacer"),
        box("save", "已自动保存"), icon("more"), box("publish", "发布"));
      const persona = box("persona", box("panel-head", "人设与回复逻辑", box("optimize", icon("ai"), "优化")),
        c.persona ? box("persona-text", c.persona) : box("placeholder", "描述智能体的角色定位、技能和回复要求"));
      page.append(header, box("panels", persona, settings(c), preview(c)));
    } else page.append(preview(c));
    return page;
  }

  window.renderCoze = async config => {
    const root = document.querySelector("#workspace");
    const fallback = '"Segoe UI", "Microsoft YaHei UI", "PingFang SC", sans-serif';
    root.replaceChildren();
    root.style.width = `${Math.max(480, config.width ?? 1440)}px`;
    root.style.fontFamily = await window.sessionFont(config.font, fallback, "Coze");
    if (config.view === "workflow") {
      await window.renderWorkflow(root, config);
    } else {
      const c = {frame: "workspace", name: "扣子", ...config};
      const isAgent = c.view === "agent";
      if (isAgent && !c.title) c.title = "未命名智能体";
      const page = isAgent ? agent(c) : chat(c);
      page.dataset.frame = c.frame;
      page.style.setProperty("--size", `${c.fontSize ?? (isAgent ? 14 : 16)}px`);
      page.style.setProperty("--gap", `${c.lineGap ?? 0}px`);
      root.append(page);
    }
    await document.fonts.ready;
    await Promise.all([...root.querySelectorAll("img")].map(img => img.decode()));
    // A table may exceed the message even at one character per column.
    for (const table of root.querySelectorAll(".cz-markdown table")) {
      const width = table.parentElement.clientWidth;
      let zoom = 1;
      for (let pass = 0; pass < 4 && width > 2; pass++) {
        const actual = table.getBoundingClientRect().width;
        if (actual <= width + .5) break;
        zoom *= (width - 2) / actual;
        table.style.zoom = zoom;
      }
    }
    return [];
  };
})();
