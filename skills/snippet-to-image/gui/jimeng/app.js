"use strict";

function element(tag, className, ...children) {
  const node = document.createElement(tag);
  node.className = className;
  node.append(...children);
  return node;
}

function box(name, ...children) {
  return element("div", name, ...children);
}

function icon(name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  const use = document.createElementNS(ns, "use");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", `icon ${name}`);
  use.setAttribute("href", `#${name}`);
  svg.append(use);
  return svg;
}

function picture(src) {
  if (typeof src !== "string" ||
      !/^data:image\/(?:png;base64,iVBORw0KGgo|jpeg;base64,\/9j\/)[A-Za-z0-9+/]*={0,2}$/.test(src)) {
    throw new Error("Jimeng: expected an embedded PNG or JPEG");
  }
  const image = document.createElement("img");
  image.alt = "";
  image.src = src;
  return image;
}

function sidebar(view) {
  const nav = element("aside", "sidebar", icon("panel"), box("brand", box("mark", "米")));
  for (const group of [["star", "compass", "canvas", "tools", "folder"],
                       ["image", "video"], ["movie", "pen", "cart", "group", "more"]]) {
    const section = box("nav-group");
    for (const name of group) section.append(box(name === view ? "active" : "", icon(name)));
    nav.append(section);
  }
  nav.append(box("new", icon("add")));
  return nav;
}

function header(title) {
  return element("header", "topbar", box("title", title),
    box("toolbar", icon("search"), icon("filter"), icon("folder")));
}

function ratioValue(ratio) {
  const match = /^(\d+(?:\.\d+)?)\s*[:：/]\s*(\d+(?:\.\d+)?)$/.exec(ratio);
  const value = match && Number(match[1]) / Number(match[2]);
  return Number.isFinite(value) && value > 0 ? value : null;
}

function gallery(record) {
  const video = record.kind === "video";
  const images = video ? record.images.slice(0, 1) : record.images;
  const grid = box(video ? "gallery video-preview" : "gallery image-grid");
  grid.style.setProperty("--columns", Math.min(4, images.length));
  const ratio = ratioValue(record.ratio);
  for (const src of images) {
    const tile = box("preview", picture(src));
    if (ratio) tile.style.aspectRatio = String(ratio);
    if (video) {
      tile.append(box("play-button", icon("play")));
      if (record.duration) tile.append(box("duration", record.duration));
    }
    grid.append(tile);
  }
  return grid;
}

function historyItem(record) {
  const summary = box("summary");
  if (record.references.length) summary.append(box("references", ...record.references.map(picture)));
  const description = box("description", element("span", "prompt", record.prompt));
  const info = [record.model, record.ratio, record.resolution, record.duration, record.time].filter(Boolean);
  if (info.length) description.append(element("span", "parameters", info.join("  ·  ")));
  if (record.status) description.append(element("span", "status", record.status));
  summary.append(description);
  const item = element("article", "record", summary);
  item.dataset.kind = record.kind;
  if (record.images.length) item.append(gallery(record));
  item.append(box("actions", box("edit-action", icon("edit"), "重新编辑"),
    box("regenerate", icon("repeat"), "重新生成"), icon("more")));
  return item;
}

function placeholder(video) {
  const lead = video ? "上传最多 12 个参考素材、输入文字或 " : "上传参考图、输入文字或 ";
  const hint = video ? " 参考内容，自由组合图、文、音、视频多元素，定义精彩互动。例如：@图片1 模仿 @视频1 的动作，音色参考 @音频1。"
                     : " 主体，描述你想生成的图片。";
  return box("placeholder", lead, element("span", "mention", icon("at")), hint);
}

function controls(c, video) {
  const mode = box("mode", icon(c.view), video ? "视频生成" : "图片生成", icon("down"));
  const row = box("controls", mode);
  if (c.model) row.append(box("model", icon("cube"), element("span", "model-name", c.model), video ? icon("star") : ""));
  if (video && c.reference) row.append(box("reference-mode", icon("reference"), element("span", "", c.reference)));
  if (c.ratio || c.resolution) {
    const aspect = box("aspect");
    const ratio = ratioValue(c.ratio) ?? 1;
    aspect.style.width = `${Math.max(5, Math.min(14, 12 * ratio))}px`;
    aspect.style.height = `${Math.max(5, Math.min(14, 12 / ratio))}px`;
    const format = [c.ratio, c.resolution].filter(Boolean).join("  ·  ");
    row.append(box("format", aspect, element("span", "", format), video ? icon("star") : ""));
  }
  row.append(box("count", icon("count"), `${c.count}${video ? "个" : "张"}`));
  if (video && c.duration) row.append(box("length", icon("clock"), c.duration));
  if (!video) row.append(icon("text"));
  row.append(box("effects", box("lens"), "效果预设"), icon("at"));
  const ready = c.prompt.trim() || c.images.length;
  row.append(box(ready ? "submit ready" : "submit", icon("up")));
  return row;
}

function composer(c) {
  const video = c.view === "video";
  const uploads = box("uploads", ...c.images.map(picture), box("upload", icon("add")));
  const text = c.prompt ? box("draft", c.prompt) : placeholder(video);
  return element("section", "composer", box("input-area", uploads, text, icon("expand")), controls(c, video));
}

window.renderJimeng = async c => {
  const root = document.getElementById("workspace");
  const fallback = '"PingFang SC", "Microsoft YaHei UI", "Noto Sans CJK SC", sans-serif';
  const frame = c.frame ?? "workspace";
  const empty = !c.records.length;
  root.style.width = `${Math.max(480, c.width ?? 1440)}px`;
  root.style.setProperty("--font", await window.sessionFont(c.font, fallback, "Jimeng"));
  root.style.setProperty("--size", `${c.fontSize ?? 14}px`);
  root.style.setProperty("--gap", `${c.lineGap ?? 0}px`);
  root.dataset.frame = frame;
  root.dataset.view = c.view;
  root.replaceChildren();
  const stage = box("stage");
  if (frame === "workspace") {
    root.append(sidebar(c.view));
    stage.append(header(empty ? "" : c.title), box("support", icon("help")));
  }
  const content = box("content");
  if (empty && frame !== "none") {
    content.append(element("h1", "welcome", icon("star"), element("span", "title", c.title || "开始新创作")));
  }
  for (const record of c.records) content.append(historyItem(record));
  if (!empty && frame !== "none") content.classList.add("history");
  if (frame !== "none" || empty) content.append(composer(c));
  stage.append(content);
  root.append(stage);
  await document.fonts.ready;
  for (const image of root.querySelectorAll("img")) await image.decode();
  return [];
};
