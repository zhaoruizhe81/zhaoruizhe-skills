"use strict";

const richTags = new Set([
  "p", "h1", "h2", "h3", "h4", "h5", "h6", "em", "strong", "s", "del", "code", "pre",
  "blockquote", "ul", "ol", "li", "br", "hr", "table", "thead", "tbody", "tfoot", "tr",
  "th", "td", "a", "span", "sub", "sup", "b", "i"
]);

function box(className, ...children) {
  const element = document.createElement("div");
  element.className = className;
  element.append(...children);
  return element;
}

function appendRich(parent, nodes) {
  for (const node of nodes) {
    if (typeof node === "string") {
      parent.append(document.createTextNode(node));
      continue;
    }
    const {tag, attrs = {}, children = []} = node;
    if (!richTags.has(tag)) {
      appendRich(parent, children);
      continue;
    }
    const element = document.createElement(tag);
    if (tag === "td" || tag === "th") {
      if (Number.isInteger(attrs.colspan) && attrs.colspan > 0) element.colSpan = attrs.colspan;
      if (Number.isInteger(attrs.rowspan) && attrs.rowspan >= 0) element.rowSpan = attrs.rowspan;
    }
    if (tag === "ol" && Number.isInteger(attrs.start)) element.start = attrs.start;
    appendRich(element, children);
    parent.append(element);
  }
}

function content(kind, data) {
  if (kind === "markdown" || kind === "rich") {
    const rich = box("rich-text");
    appendRich(rich, data.nodes || []);
    return rich;
  }
  if (kind === "image") {
    // Check the encoded signature as well as the declared media type before assigning src.
    if (typeof data.src !== "string" ||
        !/^data:image\/(?:png;base64,iVBORw0KGgo|jpeg;base64,\/9j\/)[A-Za-z0-9+/]*={0,2}$/.test(data.src)) {
      throw new Error("Jupyter: expected an embedded PNG or JPEG");
    }
    const image = document.createElement("img");
    image.alt = "";
    if (Number.isFinite(data.width) && data.width > 0) image.width = data.width;
    if (Number.isFinite(data.height) && data.height > 0) image.height = data.height;
    if (image.hasAttribute("width") && image.hasAttribute("height")) {
      image.style.aspectRatio = `${data.width} / ${data.height}`;
    }
    image.src = data.src;
    return box("figure", image);
  }
  const lines = box("lines");
  for (const spans of data.lines || []) lines.append(window.editorLine(spans, "line"));
  return lines;
}

function notebookCell(cell) {
  const element = box("cell");
  element.dataset.index = cell.index;
  element.classList.add(cell.type);
  if (cell.active) element.classList.add("active");
  const prompt = cell.type === "code" ? `[${cell.count ?? " "}]:` : "";
  element.append(box("input", box("prompt", prompt), content(cell.type, cell)));
  for (const output of cell.outputs || []) {
    const label = output.count == null ? "" : `[${output.count}]:`;
    const row = box("output", box("prompt", label), content(output.kind, output));
    row.classList.add(output.kind);
    element.append(row);
  }
  return element;
}

function chromeForNotebook(root, config) {
  if (config.frame === "none") return;
  if (config.frame !== "session") {
    const header = document.getElementById("header").content.cloneNode(true);
    header.querySelector(".notebook-title").textContent = config.title ?? "Untitled";
    root.append(header);
  }
  const toolbar = document.getElementById("tools").content.cloneNode(true);
  const selected = config.cells.find(cell => cell.active) || config.cells[0];
  const types = {markdown: "Markdown", raw: "Raw", code: "Code"};
  toolbar.querySelector(".cell-type span").textContent = types[selected?.type] || "Code";
  toolbar.querySelector(".kernel").textContent = config.kernel ?? "Python 3 (ipykernel)";
  root.append(toolbar);
}

window.renderJupyter = async config => {
  const root = document.getElementById("workspace");
  const fallback = 'Consolas, Menlo, "Sarasa Mono SC", "Microsoft YaHei UI", monospace';
  const size = config.fontSize ?? 14;
  root.style.setProperty("--font", await window.sessionFont(config.font, fallback, "Jupyter"));
  root.style.setProperty("--size", `${size}px`);
  root.style.setProperty("--line", `${Math.round(size * 1.4) + (config.lineGap ?? 0)}px`);
  root.style.width = `${config.width ?? 1120}px`;
  root.style.tabSize = config.tabSize ?? 4;
  root.dataset.frame = config.frame ?? "workspace";
  root.replaceChildren();
  chromeForNotebook(root, config);
  const notebook = box("notebook");
  for (const cell of config.cells) notebook.append(notebookCell(cell));
  let characters = 0;
  for (const prompt of notebook.querySelectorAll(".prompt")) {
    characters = Math.max(characters, prompt.textContent.length);
  }
  notebook.style.setProperty("--characters", characters);
  root.append(box("canvas", notebook));
  await document.fonts.ready;
  for (const image of notebook.querySelectorAll("img")) {
    await image.decode();
    if (!image.hasAttribute("width") && image.hasAttribute("height")) {
      image.width = image.naturalWidth * Number(image.getAttribute("height")) / image.naturalHeight;
    }
  }
  // Even a table with one glyph per column can exceed a narrow notebook.
  for (const table of notebook.querySelectorAll("table")) {
    const parent = table.parentElement;
    const style = getComputedStyle(parent);
    const available = parent.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
    if (available > 0 && table.offsetWidth > available) table.style.zoom = available / table.offsetWidth;
  }
  return [];
};
