"use strict";

window.SnippetTopology = (() => {
  // Separating axes for a label's half extents and a line segment, including its normal.
  function crosses({a, b}, x, y, w, h) {
    const dx = b.x - a.x, dy = b.y - a.y;
    return Math.abs(x - (a.x + b.x) / 2) < w + Math.abs(dx) / 2 &&
      Math.abs(y - (a.y + b.y) / 2) < h + Math.abs(dy) / 2 &&
      Math.abs((x - a.x) * dy - (y - a.y) * dx) < w * Math.abs(dy) + h * Math.abs(dx);
  }

  // Opposite directions share a group for spacing, but drawing follows input order.
  function groupLinks(devices, links) {
    const pairs = new Map(), edges = [];
    for (const link of links) {
      const a = devices.get(link.source), b = devices.get(link.target);
      if (!a || !b) continue;
      const key = JSON.stringify([link.source, link.target].sort());
      if (!pairs.has(key)) pairs.set(key, []);
      const edge = {a, b, link};
      pairs.get(key).push(edge);
      edges.push(edge);
    }
    return {edges, groups: pairs.values()};
  }

  return Object.freeze({crosses, groupLinks});
})();
