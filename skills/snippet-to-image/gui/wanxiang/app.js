"use strict";

const {element, box, text, icon, picture, gallery} = Studio;

function sidebar() {
  const rail = element("aside", "sidebar", document.getElementById("brand").content.cloneNode(true));
  for (const [name, label] of [["explore", "探索发现"], ["spark", "生成"], ["canvas", "万能画布"],
    ["layers", "技能"], ["grid", "创意工坊"], ["time", "时间线"], ["folder", "资产"], ["star", "收藏"]]) {
    if (name === "folder") rail.append(box("divider"));
    rail.append(box(name === "spark" ? "nav-item active" : "nav-item", icon(name), label));
  }
  rail.append(box("support", icon("help"), icon("more")));
  return rail;
}

function historyItem(record) {
  const meta = box("row wrap meta", box("row kind", icon(record.kind), text(record.mode)));
  for (const field of [record.model, record.resolution, record.ratio, record.duration]) {
    if (field) meta.append(text(field, "parameter"));
  }
  if (record.status) meta.append(text(record.status, "status"));
  if (record.time) meta.append(text(record.time, "push time"));
  const item = element("article", "record", meta);
  item.dataset.kind = record.kind;
  if (record.references.length) item.append(box("references row wrap", ...record.references.map(picture)));
  if (record.prompt) item.append(text(record.prompt, "prompt"));
  if (record.images.length) item.append(gallery(record));
  const actions = box("actions row", box("row", icon("edit"), "再次编辑"), box("row", icon("redo"), "重新生成"));
  if (record.images.length) actions.append(icon("download"), icon("star"));
  item.append(actions);
  return item;
}

function composer(c) {
  const video = c.view === "video";
  const tools = box("tools");
  for (const type of ["video", "image", "spark"]) tools.append(box(type === c.view ? "selected" : "", icon(type)));
  const settings = box("row wrap controls", box("row mode", text(c.mode), icon("down")));
  if (c.reference && c.reference !== c.mode) settings.append(box("row reference", text(c.reference), icon("down")));
  const params = box("row wrap params push");
  if (c.model) params.append(box("row model", icon("layers"), text(c.model)));
  const format = box("row format wrap");
  for (const value of [c.resolution, c.ratio, video && c.duration, `${c.count}${video ? "个" : "张"}`]) {
    if (value) format.append(text(value));
  }
  format.append(icon("sliders"));
  params.append(format);
  settings.append(params);
  const input = box("input", settings);
  if (c.images.length) input.append(box("uploads row wrap", ...c.images.map(picture)));
  const placeholder = video ? "描述视频内容、镜头运动和画面细节，可用 @ 添加参考" : "描述你想生成的画面，可用 @ 添加参考";
  input.append(c.prompt ? text(c.prompt, "draft") : text(placeholder, "draft hint"));
  const send = box("submit row", icon("spark"), "生成");
  if (c.prompt.trim() || c.images.length) send.classList.add("ready");
  input.append(box("footer row", box("media row", icon("plus"), "媒体"), box("effect", icon("canvas")),
    box("row push", icon("at"), send)));
  return element("section", "composer", tools, input);
}

window.renderWanxiang = async c => Studio.render(c, "Wanxiang", (root, frame) => {
  const stage = box("stage");
  const empty = !c.records.length;
  if (frame === "workspace") {
    root.append(sidebar());
    stage.append(element("header", "row topbar", text(empty ? "" : c.title || "我的作品", "title"),
      box("row push toolbar", icon("search"), icon("sliders"), icon("grid"))));
  }
  const content = box("content");
  if (empty && frame !== "none") {
    content.append(element("h1", "welcome", text(c.title || (c.view === "video" ? "视频创作" : "AI 绘画"))));
  }
  for (const record of c.records) content.append(historyItem(record));
  if (frame !== "none" || empty) content.append(composer(c));
  stage.append(content);
  root.append(stage);
});
