"use strict";

(() => {
  const icons = {
    scissors: "M6.6 14.3a3.2 3.2 0 1 0 0 6.4 3.2 3.2 0 1 0 0-6.4Zm10.8 0a3.2 3.2 0 1 0 0 6.4 3.2 3.2 0 1 0 0-6.4ZM8.8 15.2 18.4 3M15.2 15.2 5.6 3",
    template: "M3.5 4h17v16h-17zM9 4v7l3-2 3 2V4M8 16h8",
    cloud: "M6.7 19h11a4.8 4.8 0 0 0 .9-9.5A6.7 6.7 0 0 0 5.3 10.7 4.3 4.3 0 0 0 6.7 19Z",
    group: "M8 4H5q-2 0-2 2v12q0 2 2 2h14q2 0 2-2V6q0-2-2-2h-3M12 11a3.7 3.7 0 1 0 0-7.4 3.7 3.7 0 1 0 0 7.4Zm-5.5 5a5.8 3.6 0 0 1 11 0Z",
    flag: "M5 21V4m0 1c5-5 9 4 15-1v10c-6 5-10-4-15 1",
    lesson: "m2 9 10-5 10 5-10 5zM5 11v6q7 5 14 0v-6m3-2v6",
    feedback: "M9 18H5q-2 0-2-2V6q0-2 2-2h14q2 0 2 2v10q0 2-2 2h-4l-3 3zM8 11h.1m3.9 0h.1m3.9 0h.1",
    settings: "m12 2 9 5v10l-9 5-9-5V7zM12 16a4 4 0 1 0 0-8 4 4 0 1 0 0 8Z",
    book: "M12 6q-4-2-9-1v14q4-1 9 1 5-2 9-1v-8M12 6v14m6-18q.5 4 4 4-3.5.5-4 4-.5-3.5-4-4 3.5 0 4-4Z",
    photo: "M5 3h14q2 0 2 2v14q0 2-2 2H5q-2 0-2-2V5q0-2 2-2ZM3 16l5-5q1-1 2 0l9 10M16 9h.1",
    text: "M13 19H5q-2 0-2-2V6q0-2 2-2h14q2 0 2 2v7M8 10V8h8v2m-4-2v7m-2 0h4m5 0q0 3 3 3-3 0-3 3 0-3-3-3 3 0 3-3Z",
    bag: "M5 7h14l1.7 14H3.3ZM9 9V5a3 3 0 0 1 6 0v4m-5 2 5 3-5 3z",
    split: "M3 4h5v16H3ZM16 4h5v16h-5ZM3 9h5m-5 6h5m8-6h5m-5 6h5M12 3v3m0 5v2m0 5v3",
    translate: "M3 6h10M8 3v3M5 9l5 5m1-8q-2 7-8 9m8 5 5-12 5 12m-8-4h6M18 4h2m-1-1v2",
    film: "M2 4h20v16H2ZM6 4v16M18 4v16M2 9h4m-4 6h4m12-6h4m-4 6h4",
    close: "M5 5l14 14M5 19 19 5"
  };

  function add(parent, name, text, id) {
    const node = SnippetUI.element(parent, `jyd-${name}`, text);
    if (id) node.id = id;
    return node;
  }

  function icon(parent, name) {
    const node = icons[name] ? SnippetUI.svg(parent, "svg", {viewBox: "0 0 24 24", "aria-hidden": "true"})
                             : Jianying.icon(parent, name);
    if (icons[name]) SnippetUI.svg(node, "path", {d: icons[name]});
    node.setAttribute("class", `jyd-icon jyd-i-${name}`);
  }

  function action(parent, name, glyph, label) {
    const row = add(parent, name);
    icon(row, glyph);
    add(row, "label", label);
    return row;
  }

  function photo(parent, src) {
    if (src) parent.append(Studio.picture(src));
    else icon(parent, "video");
  }

  function ratio(value) {
    const [w, h] = String(value).split(":").map(Number);
    return w > 0 && h > 0 && Number.isFinite(w / h) ? w / h : 16 / 9;
  }

  function duration(seconds, full = false) {
    const n = Math.max(0, Math.floor(seconds || 0));
    const parts = [Math.floor(n / 60) % 60, n % 60];
    if (full || n >= 3600) parts.unshift(Math.floor(n / 3600));
    return parts.map(v => String(v).padStart(2, "0")).join(":");
  }

  function sidebar(home) {
    const rail = add(home, "rail");
    action(rail, "brand", "logo", "剪映专业版");
    const login = add(rail, "login");
    icon(add(login, "avatar"), "person");
    add(login, "label", "登录 / 注册");
    action(rail, "current", "scissors", "本地草稿");
    action(rail, "nav", "template", "模板");
    action(rail, "nav", "cloud", "我的云空间");
    action(rail, "nav", "group", "小组云空间");
    add(rail, "rule");
    action(rail, "nav", "flag", "热门活动");
  }

  function shortcuts(main) {
    const top = add(main, "top");
    action(top, "tutorial", "lesson", "教程");
    for (const name of ["help", "feedback", "settings"]) icon(top, name);
    const start = add(main, "create", null, "create");
    icon(add(start, "plus"), "plus");
    add(start, "label", "开始创作");
    const bar = add(main, "tools");
    for (const [name, label] of [["book", "AI文字成片"], ["photo", "图片设计"], ["text", "图文成片"],
      ["bag", "营销成片"], ["split", "AI切片"], ["translate", "视频翻译"], ["down", "展开"]]) {
      const tool = add(bar, "tool");
      icon(add(tool, "disc"), name);
      add(tool, "label", label);
    }
  }

  function draftsPanel(main, drafts) {
    const panel = add(main, "drafts", null, "drafts");
    const head = add(panel, "draft-head");
    add(head, "title", `本地草稿 (${drafts.length})`);
    icon(head, "search");
    for (const glyph of ["grid", "sort"]) {
      const tool = add(head, "toggle");
      icon(tool, glyph);
      icon(tool, "down");
    }
    action(head, "recent", "trash", "最近删除");
    action(head, "sync", "cloud", "草稿同步");
    if (!drafts.length) {
      const empty = add(panel, "empty");
      add(empty, "track");
      add(empty, "label", "剪辑草稿会自动保存，开始创作吧");
      return;
    }
    const grid = add(panel, "grid");
    for (const draft of drafts) {
      const item = add(grid, "draft");
      const thumb = add(item, "thumb");
      const picture = add(thumb, "picture");
      picture.style.setProperty("--jyd-ratio", ratio(draft.ratio));
      photo(picture, draft.image);
      if (draft.ratio) add(thumb, "ratio", draft.ratio);
      add(thumb, "duration", duration(draft.duration));
      const title = add(item, "draft-title");
      add(title, "label", draft.name);
      icon(title, "more");
      const meta = add(item, "meta");
      add(meta, "label", draft.updated);
      if (draft.size) add(meta, "size", draft.size);
    }
  }

  window.jyHome = (root, c) => {
    root.replaceChildren();
    root.style.width = `${Math.max(960, c.width || 1440)}px`;
    const home = add(root, "home", null, "home");
    sidebar(home);
    const main = add(home, "main");
    shortcuts(main);
    draftsPanel(main, c.drafts || []);
  };

  function cover(body, c) {
    const preview = add(body, "preview");
    const poster = add(add(preview, "stage"), "picture", null, "cover");
    poster.style.setProperty("--jyd-ratio", ratio(c.ratio));
    photo(poster, c.preview);
    if (c.subtitle) add(poster, "subtitle", c.subtitle);
    const row = add(preview, "cover-actions");
    action(row, "edit", "edit", "编辑封面");
    add(row, "check");
    add(row, "label", "封面添加至视频片头");
  }

  function field(parent, label, value, glyph = "down") {
    const row = add(parent, "field");
    add(row, "label", label);
    const control = add(row, glyph === "down" ? "select" : "input");
    add(control, "label", value);
    if (glyph === "folder") icon(add(row, "browse"), glyph);
    if (glyph === "down") icon(control, glyph);
  }

  function section(parent, title, enabled) {
    const row = add(parent, "section");
    const mark = add(row, "check");
    mark.setAttribute("role", "checkbox");
    mark.setAttribute("aria-checked", String(enabled));
    if (enabled) icon(mark, "check");
    add(row, "label", title);
    icon(row, "down");
  }

  function settings(body, c, out) {
    const panel = add(body, "settings", null, "export-settings");
    field(panel, "作品名称", out.name || c.project, null);
    field(panel, "导出至", out.path, "folder");
    section(panel, "视频导出", true);
    field(panel, "分辨率", out.resolution);
    field(panel, "码率", out.bitrate);
    field(panel, "编码", out.codec);
    field(panel, "格式", out.format);
    field(panel, "帧率", `${out.fps ?? c.fps}fps`);
    add(panel, "color", "色彩空间　标准 SDR - Rec.709");
    section(panel, "音频导出", !!out.audio);
    if (out.audio) field(panel, "格式", "MP3");
    section(panel, "字幕导出", false);
  }

  window.jyExport = (root, c) => {
    const solo = c.frame === "session" || c.frame === "none";
    root.style.width = `${Math.max(960, c.width || 1440)}px`;
    if (solo) root.replaceChildren();
    // The editor uses fractional track heights. Cover the final pixel of the rounded capture.
    else root.style.setProperty("--jyd-height", `${Math.ceil(root.getBoundingClientRect().height)}px`);
    const dialog = add(solo ? root : add(root, "shade"), "dialog", null, "export");
    const title = add(dialog, "heading", "导出");
    icon(title, "close");
    const body = add(dialog, "body");
    cover(body, c);
    const out = c.export;
    settings(body, c, out);
    const footer = add(dialog, "footer");
    icon(footer, "film");
    add(footer, "time", `时长 ${duration(c.duration, true)}`);
    if (out.size) add(footer, "estimate", `大小 ${out.size}`);
    add(footer, "confirm", "导出");
    add(footer, "cancel", "取消");
  };
})();
