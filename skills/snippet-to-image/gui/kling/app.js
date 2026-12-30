"use strict";

const {element, box, text, icon, picture, gallery} = Studio;

function sidebar() {
  const nav = element("aside", "sidebar", document.getElementById("mark").content.cloneNode(true));
  for (const [name, label] of [["explore", "创意圈"], ["folder", "资产"], ["spark", "Omni"],
    ["video", "生成"], ["canvas", "灵感画布"], ["grid", "全部工具"]]) {
    nav.append(box(name === "video" ? "nav-item active" : "nav-item", icon(name), label));
  }
  nav.append(box("utility", icon("bell"), icon("help"), box("avatar", icon("person")), icon("more")));
  return nav;
}

function keyframes(images) {
  const pair = box("keyframes");
  for (const [i, label] of ["首帧", "尾帧"].entries()) {
    const slot = box("slot");
    if (images[i]) {
      slot.append(picture(images[i]), text(label, "frame-label"));
    } else {
      slot.append(icon("upload"), i ? "添加尾帧图（可选）" : "添加首帧图", text("历史创作", "choose"));
    }
    pair.append(slot);
  }
  pair.append(box("swap", icon("swap")));
  return pair;
}

function editor(c, video) {
  const input = box("editor");
  if (video) input.append(keyframes(c.images));
  const references = video ? c.images.slice(2) : c.images;
  if (references.length || !video) {
    input.append(box("row wrap uploads", ...references.map(picture), box("add", icon("upload"), "参考图")));
  }
  const modes = box("row wrap modes", box("row mode", icon(c.view), text(c.mode), icon("down")));
  if (c.reference && c.reference !== c.mode) modes.append(box("row push", text(c.reference), icon("sliders")));
  input.append(modes);
  const hint = video ? "描述主体、动作、场景和镜头运动" : "描述你想生成的图片，可指定画面内容、风格和光线";
  input.append(c.prompt ? text(c.prompt, "draft") : text(hint, "draft hint"));
  const bar = box("row edit-tools", icon("trash"), box("row push", icon("spark"), "提示词优化"));
  if (video) bar.append(box("row", icon("video"), "智能分镜"));
  bar.append(icon("expand"));
  input.append(bar);
  return input;
}

function composer(c, frame) {
  const video = c.view === "video";
  const panel = element("section", "composer");
  if (frame === "workspace") {
    panel.append(element("header", "row tabs", text("图片生成", video ? "" : "selected"),
      text("视频生成", video ? "selected" : ""), text("动作控制"), text("数字人")));
  }
  if (c.model) {
    panel.append(box("model row", box("badge", document.getElementById("mark").content.cloneNode(true)),
      text(c.model), box("push", icon("down"))));
  }
  panel.append(editor(c, video));
  const options = [c.resolution, c.ratio, video && c.duration, `${c.count}${video ? "个" : "张"}`];
  const parameters = box("row params", icon("sliders"), text(options.filter(Boolean).join("  ·  ")), icon("down"));
  panel.append(box("row wrap controls", parameters, box("row push submit", icon("spark"), "生成")));
  return panel;
}

function historyItem(record) {
  const video = record.kind === "video";
  const meta = box("row wrap meta", box("row kind", icon(record.kind), video ? "视频生成" : "图片生成"));
  if (record.references.length) meta.append(box("row wrap references", ...record.references.map(picture)));
  for (const value of [record.mode, record.model, record.resolution, record.ratio, record.duration]) {
    if (value) meta.append(text(value, "tag"));
  }
  if (record.status) meta.append(text(record.status, "status"));
  if (record.time) meta.append(text(record.time, "time"));
  meta.append(box("row push edit", icon("edit"), icon("redo")));
  const item = element("article", "record", meta);
  item.dataset.kind = record.kind;
  if (record.prompt) item.append(box("row caption", text(record.prompt, "prompt"), icon("copy")));
  if (record.images.length) {
    const grid = gallery(record);
    if (video) grid.firstChild.append(box("row player", icon("sound"), icon("expand")));
    const actions = box("row actions", icon("like"), box("dislike", icon("like")), icon("download"), icon("more"), icon("star"));
    item.append(box("result", grid, actions));
  }
  return item;
}

function toolbar(title) {
  const filters = box("row filters", text("全部", "selected"), text("图片"), text("视频"), text("音频"));
  const bar = element("header", "row wrap toolbar");
  if (title) bar.append(text(title, "title"));
  bar.append(filters, box("row favorites", box("checkbox"), "我收藏的"),
    box("row push layout", icon("grid"), icon("list")), box("row assets", icon("folder"), "资产管理"));
  return bar;
}

function history(c, frame) {
  const pane = box("history");
  if (frame === "workspace") pane.append(toolbar(c.title));
  if (!c.records.length) {
    pane.append(box("empty", box("empty-art", icon(c.view)), "暂无生成记录"));
    return pane;
  }
  const records = box("records", ...c.records.map(historyItem));
  const body = box("body", records);
  if (frame !== "none") {
    const strip = box("strip");
    for (const record of c.records) {
      for (const src of record.images) {
        const tile = box("thumb", picture(src));
        if (record.kind === "video") tile.append(icon("play"));
        strip.append(tile);
      }
    }
    if (strip.childElementCount) body.append(strip);
  }
  pane.append(body);
  return pane;
}

window.renderKling = async c => Studio.render(c, "Kling", (root, frame) => {
  if (frame === "workspace") root.append(sidebar());
  const workbench = box("workbench");
  if (frame !== "none" || !c.records.length) workbench.append(composer(c, frame));
  if (frame !== "none" || c.records.length) workbench.append(history(c, frame));
  root.append(workbench);
});
