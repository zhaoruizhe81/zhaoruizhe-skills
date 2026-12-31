// Evaluated only when a region or an annotation was requested. All selectors are
// supplied by the built-in template metadata, never read from the scene itself.
({targets, region, marks, scale = 1}) => {
  const root = document.querySelector('#workspace');
  const intersection = (a, b, clipX = true, clipY = true) => {
    const left = clipX ? Math.max(a.left, b.left) : a.left;
    const top = clipY ? Math.max(a.top, b.top) : a.top;
    const right = clipX ? Math.min(a.right, b.right) : a.right;
    const bottom = clipY ? Math.min(a.bottom, b.bottom) : a.bottom;
    return new DOMRect(left, top, Math.max(0, right - left), Math.max(0, bottom - top));
  };
  function visible(name, bounds, pointAtLabel = false) {
    for (const node of document.querySelectorAll(targets[name])) {
      if (!root.contains(node) || !node.checkVisibility({checkOpacity: true, checkVisibilityCSS: true})) continue;
      let rect = intersection(node.getBoundingClientRect(), bounds);
      for (let p = node.parentElement; p && p !== document.body; p = p.parentElement) {
        const css = getComputedStyle(p);
        const box = p.getBoundingClientRect();
        const clip = new DOMRect(box.x + p.clientLeft, box.y + p.clientTop, p.clientWidth, p.clientHeight);
        rect = intersection(rect, clip, css.overflowX !== 'visible', css.overflowY !== 'visible');
      }
      if (rect.width < 1 || rect.height < 1) continue;
      // A toolbar action may occupy a full row while its icon and label sit on the left.
      if (pointAtLabel) {
        const range = document.createRange();
        range.selectNodeContents(node);
        const content = intersection(range.getBoundingClientRect(), rect);
        if (content.width >= 1 && content.height >= 1) return content;
      }
      return rect;
    }
    throw new Error(`target '${name}' is not visible in ${region} for this view and frame`);
  }
  const pixels = visible(region, root.getBoundingClientRect());
  const area = new DOMRect(0, 0, pixels.width / scale, pixels.height / scale);
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.id = 'snippet-capture';
  Object.assign(svg.style, {position: 'absolute', zIndex: '2147483647', overflow: 'hidden',
    pointerEvents: 'none', left: `${pixels.x + scrollX}px`, top: `${pixels.y + scrollY}px`,
    width: `${pixels.width}px`, height: `${pixels.height}px`, background: 'transparent'});
  if (scale !== 1) svg.setAttribute('viewBox', `0 0 ${area.width} ${area.height}`);
  document.body.append(svg);
  function draw(tag, attrs) {
    const node = document.createElementNS(ns, tag);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
    svg.append(node);
    return node;
  }
  const clamp = (value, max) => Math.max(0, Math.min(value, max));
  for (const mark of marks) {
    const box = visible(mark.target, pixels, mark.type === 'arrow' && mark.target.endsWith('-button'));
    const x = (box.x - pixels.x) / scale, y = (box.y - pixels.y) / scale;
    const w = box.width / scale, h = box.height / scale;
    const color = mark.color;
    let lx = x, ly = y >= 24 ? y - 24 : y + h + 2;
    if (mark.type === 'box') {
      const left = Math.max(1, x - 2), top = Math.max(1, y - 2);
      draw('rect', {x: left, y: top, width: Math.max(0, Math.min(area.width - 1, x + w + 2) - left),
        height: Math.max(0, Math.min(area.height - 1, y + h + 2) - top),
        stroke: color, 'stroke-width': 2, fill: 'none'});
    } else {
      // Point to the edge from the side with most space, keeping the control readable.
      const sides = [[area.width - x - w, x + w, y + h/2, 1, 0], [x, x, y + h/2, -1, 0],
        [area.height - y - h, x + w/2, y + h, 0, 1], [y, x + w/2, y, 0, -1]];
      let [room, px, py, dx, dy] = sides.sort((a, b) => b[0] - a[0])[0];
      if (room < 24) {
        px = x + w/2; py = y + h/2;
        dx = w >= h ? 1 : 0; dy = 1 - dx; room = Math.max(w, h)/2;
      }
      if (room < 12) throw new Error(`too little space for arrow on '${mark.target}'`);
      const length = Math.min(80, room - 2), head = Math.min(14, length/2);
      const point = (d, shift = 0) => `${px + dx*d - dy*shift},${py + dy*d + dx*shift}`;
      draw('path', {d: `M${point(1)} L${point(head, head*.45)} L${point(head, 1.75)} ` +
        `L${point(length, 1.75)} L${point(length, -1.75)} L${point(head, -1.75)} L${point(head, -head*.45)} Z`, fill: color});
      lx = px + dx*length; ly = py + dy*length - (dy > 0 ? -2 : 24);
    }
    if (mark.label) {
      const label = draw('text', {'font-size': 13, 'font-weight': 600, 'font-family': 'Arial, Microsoft YaHei, sans-serif'});
      label.textContent = mark.label;
      const width = Math.ceil(label.getComputedTextLength()) + 14;
      if (width > area.width || area.height < 22) throw new Error(`label too large for '${region}'`);
      lx = clamp(lx, area.width - width); ly = clamp(ly, area.height - 22);
      draw('rect', {x: lx, y: ly, width, height: 22, rx: 3, fill: color});
      const [r, g, b] = color.slice(1).match(/../g).map(v => parseInt(v, 16));
      label.setAttribute('fill', 299*r + 587*g + 114*b > 150000 ? '#111' : 'white');
      label.setAttribute('x', lx + 7); label.setAttribute('y', ly + 16);
      svg.append(label);
    }
  }
}
