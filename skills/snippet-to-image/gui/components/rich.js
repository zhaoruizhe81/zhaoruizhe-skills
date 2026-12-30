"use strict";

const richTags = new Set([
  "p", "h1", "h2", "h3", "h4", "h5", "h6", "em", "strong", "s", "del", "code", "pre",
  "blockquote", "ul", "ol", "li", "br", "hr", "table", "thead", "tbody", "tfoot", "tr",
  "th", "td", "a", "span", "sub", "sup", "b", "i"
]);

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
