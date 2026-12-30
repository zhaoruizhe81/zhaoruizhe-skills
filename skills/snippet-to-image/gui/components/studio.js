"use strict";

const Studio = (() => {
  const paths = {
    explore: "M22 12a10 10 0 1 0-20 0 10 10 0 1 0 20 0Zm-6.3-3.7-2.1 5.3-5.3 2.1 2.1-5.3Z",
    spark: "M10 3c1.2 6 2.8 8 9 9.5C12.8 14 11.2 16 10 22c-1.2-6-2.8-8-9-9.5C7.2 11 8.8 9 10 3ZM19 2v6m-3-3h6",
    canvas: "M2 6h15M6 2v15m16 1H7m11 4V7M10 10h4v4h-4Z",
    folder: "M2 7q0-3 3-3h5l2.5 3H19q3 0 3 3v7q0 3-3 3H5q-3 0-3-3ZM3 11h18",
    star: "m12 2 3 6.3 7 1-5 5 1.2 7L12 18l-6.2 3.3 1.2-7-5-5 7-1Z",
    grid: "M3 3h7v7H3Zm11 0h7v7h-7ZM3 14h7v7H3Zm11 0h7v7h-7Z",
    list: "M3 4h4v4H3Zm0 6h4v4H3Zm0 6h4v4H3Zm8-10h10m-10 6h10m-10 6h10",
    time: "M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 1 1 19 0ZM12 6.5V12l4 2.5",
    search: "M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0Zm-2.2 5.3 5.5 5.5",
    sliders: "M3 6h3m4 0h11M3 12h11m4 0h3M3 18h5m4 0h9M6 6a2 2 0 1 0 4 0 2 2 0 1 0-4 0Zm8 6a2 2 0 1 0 4 0 2 2 0 1 0-4 0Zm-6 6a2 2 0 1 0 4 0 2 2 0 1 0-4 0Z",
    image: "M3 7q0-4 4-4h10q4 0 4 4v10q0 4-4 4H7q-4 0-4-4Zm0 9 5-5 6 6 3-3 4 4M17 8.5a1.5 1.5 0 1 1-3 0 1.5 1.5 0 1 1 3 0Z",
    upload: "M11 21H7q-4 0-4-4V7q0-4 4-4h10q4 0 4 4v4M3 14l5-5 5.5 6M17 8a1.3 1.3 0 1 1-2.6 0A1.3 1.3 0 1 1 17 8Zm1 6v8m-4-4h8",
    video: "M3 7q0-3 3-3h12q3 0 3 3v10q0 3-3 3H6q-3 0-3-3Zm0 1.5h18M8 4l2 4m4-4 2 4m-5.5 3.5 4 2.5-4 2.5Z",
    play: "M7 4.5q0-1.7 1.5-.9l12 7.5q1.4.9 0 1.8l-12 7.5q-1.5.8-1.5-.9Z",
    expand: "M3 9V4h5m8 0h5v5M3 15v5h5m8 0h5v-5",
    down: "M5 9l7 7 7-7",
    plus: "M12 4v16M4 12h16",
    more: "M4.5 12h.1m7.4 0h.1m7.4 0h.1",
    edit: "m4 15 11-11q2-2 4 0l1 1q2 2 0 4L9 20l-6 1Zm9-9 5 5m-4 10h7",
    redo: "M4 9a8.5 8.5 0 1 1 1.5 9M4 4v5h5",
    download: "M12 3v12m-5-5 5 5 5-5M3 14v4q0 3 3 3h12q3 0 3-3v-4",
    copy: "M8 11q0-3 3-3h7q3 0 3 3v7q0 3-3 3h-7q-3 0-3-3ZM4 16q-1 0-1-2V6q0-3 3-3h8q2 0 2 1",
    bell: "M4 18q-2 0-.5-2 1.5-2 1.5-6a7 7 0 0 1 14 0q0 4 1.5 6 1.5 2-.5 2Zm6 3q2 2 4 0",
    help: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM9 9a3 3 0 1 1 4.5 2.6Q12 12.5 12 14m0 3v.3",
    layers: "m12 2 10 5-10 5L2 7Zm-10 10 10 5 10-5M2 17l10 5 10-5",
    at: "M16 8v6q0 4 3 2c5-4 2-13-7-13a9 9 0 1 0 4 17M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0Z",
    swap: "M21 9H3l5-5m-5 11h18l-5 5",
    trash: "M3 6h18m-12 0V3h6v3M5 6l1 13q0 2 2 2h8q2 0 2-2l1-13m-9 4v7m4-7v7",
    like: "M3 10h4v11H3Zm4 0q4-3 5-8 4 0 2 7h5q3 0 2 4l-2 6q-.5 2-3 2H7",
    sound: "M3 9h4l6-5v16l-6-5H3Zm13 0q3 3 0 6m3-9q6 6 0 12",
    person: "M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM5 21a7 6 0 1 1 14 0",
  };

  function element(tag, className, ...children) {
    const node = document.createElement(tag);
    node.className = className;
    node.append(...children);
    return node;
  }

  function box(name, ...children) {
    return element("div", name, ...children);
  }

  function text(value, name = "") {
    const node = element("span", name);
    node.textContent = value;
    return node;
  }

  function icon(name) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("class", `icon i-${name}`);
    const path = document.createElementNS(ns, "path");
    path.setAttribute("d", paths[name]);
    svg.append(path);
    return svg;
  }

  function picture(src) {
    if (typeof src !== "string" ||
        !/^data:image\/(?:png;base64,iVBORw0KGgo|jpeg;base64,\/9j\/)[A-Za-z0-9+/]*={0,2}$/.test(src)) {
      throw new Error("Studio: expected an embedded PNG or JPEG");
    }
    const img = document.createElement("img");
    img.alt = "";
    img.src = src;
    return img;
  }

  function gallery(record) {
    const video = record.kind === "video";
    const grid = box(video ? "gallery video-preview" : "gallery image-grid");
    const [w, h] = record.ratio.split(":").map(Number);
    grid.style.setProperty("--ratio", String(w / h));
    grid.style.setProperty("--columns", Math.min(4, record.images.length));
    for (const src of record.images) {
      const tile = box("preview", picture(src));
      if (video) {
        tile.append(box("play-button", icon("play")));
        if (record.duration) tile.append(text(record.duration, "duration"));
      }
      grid.append(tile);
    }
    return grid;
  }

  async function render(c, app, layout) {
    const root = document.getElementById("workspace");
    const fallback = '"PingFang SC", "Microsoft YaHei UI", "Noto Sans CJK SC", sans-serif';
    root.style.width = `${Math.max(480, c.width ?? 1440)}px`;
    root.style.setProperty("--font", await window.sessionFont(c.font, fallback, app));
    root.style.setProperty("--size", `${c.fontSize ?? 14}px`);
    root.style.setProperty("--gap", `${c.lineGap ?? 0}px`);
    root.dataset.frame = c.frame ?? "workspace";
    root.dataset.view = c.view;
    root.replaceChildren();
    layout(root, root.dataset.frame);
    await document.fonts.ready;
    for (const image of root.querySelectorAll("img")) await image.decode();
    return [];
  }

  return {element, box, text, icon, picture, gallery, render};
})();
