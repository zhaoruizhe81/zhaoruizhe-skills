"use strict";

// Keep syntax highlighting and ANSI styles on text nodes in both editors.
window.editorLine = (spans, className) => {
  const line = document.createElement("div");
  line.className = className;
  for (const span of spans) {
    const part = document.createElement("span");
    part.textContent = span.text;
    part.style.color = span.fg;
    if (span.bg) part.style.backgroundColor = span.bg;
    if (span.bold) part.style.fontWeight = "bold";
    if (span.italic) part.style.fontStyle = "italic";
    if (span.underline || span.strike) {
      part.style.textDecorationLine = [span.underline && "underline", span.strike && "line-through"]
        .filter(Boolean).join(" ");
    }
    line.append(part);
  }
  return line;
};
