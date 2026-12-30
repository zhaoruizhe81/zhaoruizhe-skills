"use strict";

function box(className, ...children) {
  const element = document.createElement("div");
  element.className = className;
  element.append(...children);
  return element;
}

function icon(name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  const use = document.createElementNS(ns, "use");
  use.setAttribute("href", `#${name}`);
  svg.setAttribute("class", `icon ${name}`);
  svg.setAttribute("aria-hidden", "true");
  svg.append(use);
  return svg;
}

function sidebar() {
  const rail = box("sidebar", icon("logo"));
  for (const [name, text] of [["home", "首页"], ["create", "创作"], ["canvas", "画布"], ["assets", "资产"]]) {
    rail.append(box(name === "create" ? "nav-item selected" : "nav-item", icon(name), text));
  }
  return rail;
}

function modelPicker(model) {
  return box("control model", icon("cube"), box("label", model), icon("down"));
}

function header(c) {
  const agent = c.view === "agent";
  return box("header",
    box("tabs", box(agent ? "tab selected" : "tab", "Agent 写歌"),
      box(agent ? "tab" : "tab selected", "自定义写歌")),
    agent ? box("control history", icon("clock"), "历史记录") : modelPicker(c.model));
}

function field(value, hint) {
  return box(value ? "value" : "value placeholder", value || hint);
}

function customForm(c) {
  const form = box("custom-form");
  if (c.frame !== "none") form.append(header(c));
  const references = box("references",
    box("reference", icon("plus"), "参考音频"),
    box("reference", icon("plus"), box("label", c.voice || "选音色")));
  const tools = box("tools",
    box("assist", icon("spark"), "帮我写词"),
    box(c.lyrics ? "polish" : "polish muted", "歌词润色"));
  if (c.instrumental) tools.append(box("instrumental", "纯音乐", box("switch on")));
  const lyrics = box("panel lyrics",
    field(c.lyrics, c.instrumental ? "" : "输入歌词（可选），按 '/' 添加歌曲结构 ~"), tools);
  const style = c.style || c.prompt;
  const tags = box("tags", box(style ? "optimize" : "optimize muted", icon("spark"), "优化提示词"));
  for (const tag of c.tags) tags.append(box("tag", tag));
  form.append(references, lyrics,
    box("panel style", field(style, "输入风格、情绪、乐器等来控制生成的音乐"), tags),
    box("panel title", field(c.title, "请输入歌名（可选）")),
    box("generate", "生成音乐"));
  return form;
}

function songCover(src) {
  if (!src) return box("cover placeholder-cover", icon("create"));
  if (typeof src !== "string" ||
      !/^data:image\/(?:png;base64,iVBORw0KGgo|jpeg;base64,\/9j\/)[A-Za-z0-9+/]*={0,2}$/.test(src)) {
    throw new Error("Haimian: expected an embedded PNG or JPEG cover");
  }
  const image = document.createElement("img");
  image.alt = "";
  image.src = src;
  return box("cover", image);
}

function songList(c) {
  const list = box("song-list");
  if (c.frame !== "none" && c.view === "custom") list.append(box("list-heading", "歌曲列表"));
  c.songs.forEach((song, index) => {
    const meta = box("song-meta");
    if (song.model) meta.append(box("model-tag", song.model));
    if (song.duration) meta.append(box("duration", song.duration));
    const details = box("song-details", box("song-title", song.title));
    if (meta.childElementCount) details.append(meta);
    const like = icon("like");
    if (song.liked) like.classList.add("liked");
    const row = box("song", songCover(song.cover), details, like, icon("more"));
    if (index + 1 === c.active) row.classList.add("active");
    list.append(row);
  });
  return list;
}

function agentView(c) {
  const agent = box("agent-view");
  if (c.frame !== "none") agent.append(header(c));
  const thread = box("thread");
  if (!c.messages.length && !c.songs.length) {
    thread.append(box("greeting", "早上好\n你今天想写什么歌？"));
    const ideas = c.suggestions.length ? c.suggestions : [
      "想要婉转柔美的相思国风", "给江南细雨写首歌吧", "“雨落花零”这句怎么写成歌"
    ];
    for (const text of ideas) thread.append(box("suggestion", box("label", text), icon("insert")));
  }
  for (const {role, text} of c.messages) {
    thread.append(box(role === "user" ? "message user" : "message assistant", text));
  }
  if (c.songs.length) thread.append(songList(c));
  const controls = box("controls", modelPicker(c.model),
    box("control", icon("plus"), "参考音频"),
    box("control", "纯音乐", box(c.instrumental ? "switch on" : "switch")),
    box("control", "个性化", box("switch")),
    box(c.prompt ? "send-button ready" : "send-button", icon("send")));
  agent.append(thread, box("composer", field(c.prompt, "描述你想写的歌，或输入一句灵感"), controls));
  return agent;
}

window.renderHaimian = async c => {
  const root = document.getElementById("workspace");
  root.replaceChildren();
  root.className = `${c.view} ${c.frame}`;
  root.style.width = `${Math.max(480, c.width || 1440)}px`;
  root.style.fontFamily = await window.sessionFont(c.font, 'Arial, "PingFang SC", "Microsoft YaHei", sans-serif', "Haimian");
  root.style.fontSize = `${c.fontSize}px`;
  root.style.setProperty("--gap", `${c.lineGap}px`);
  if (c.frame === "workspace") root.append(sidebar());
  if (c.frame === "none" && c.songs.length) {
    root.append(songList(c));
  } else if (c.view === "agent") {
    root.append(agentView(c));
  } else if (c.frame === "none") {
    root.append(customForm(c));
  } else {
    root.append(box("custom-view", customForm(c), songList(c)));
  }
  await Promise.all(Array.from(root.querySelectorAll("img"), image => image.decode()));
  await document.fonts.ready;
  return [];
};
