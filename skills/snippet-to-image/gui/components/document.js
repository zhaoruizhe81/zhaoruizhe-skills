// Only data crosses the Playwright boundary. The document has no input handlers.
(() => {
  const root = document.getElementById('workspace');
  const rgb = value => Array.isArray(value) ? `rgb(${value.join(',')})` : value;
  let previousQuery;

  // Read back narrow bands so even a very tall transcript needs little scratch space.
  function includeInk(canvas, bounds, yOffset) {
    const ctx = canvas.getContext('2d');
    const {width, height} = canvas;
    const step = Math.max(1, Math.floor(512000 / width));
    const blank = new Uint32Array(ctx.getImageData(0, 0, 1, 1).data.buffer)[0];
    for (let y = 0; y < height; y += step) {
      const data = ctx.getImageData(0, y, width, Math.min(step, height - y)).data;
      const words = new Uint32Array(data.buffer);
      for (let i = 0; i < words.length; i += width) {
        let a = 0, b = width;
        while (a < width && words[i + a] === blank) ++a;
        if (a === width) continue;
        while (words[i + b - 1] === blank) --b;
        const row = yOffset + y + i / width;
        bounds.left = Math.min(bounds.left, a);
        bounds.right = Math.max(bounds.right, b);
        bounds.top = Math.min(bounds.top, row);
        bounds.bottom = Math.max(bounds.bottom, row + 1);
      }
    }
  }

  async function text(host, block, {crop, maxSide, maxPixels}) {
    const {width, height, padding, lineHeight, rows} = block;
    if (width * height > maxPixels) throw Error('image too large. Reduce --scale or paginate');
    if (width > 32767) throw Error('line too wide. Reduce --scale or use --max-columns');
    const count = Math.max(1, Math.floor((maxSide - 2 * padding) / lineHeight));
    const bounds = {left: width, top: height, right: 0, bottom: 0};
    const pieces = [];
    for (let i = 0; i < Math.max(1, rows.length); i += count) {
      const part = document.createElement('div');
      const slice = rows.slice(i, i + count);
      const h = height - (rows.length - slice.length) * lineHeight;
      if (h > 32767) throw Error('line too tall. Reduce --line-gap or --scale');
      await window.buildLines(part, {...block, height: h, rows: slice});
      const canvas = part.querySelector('canvas');
      const y = i * lineHeight;
      if (crop) includeInk(canvas, bounds, y);
      pieces.push({canvas, y});
    }
    if (!crop) Object.assign(bounds, {left: 0, top: 0, right: width, bottom: height});
    else if (!bounds.right) Object.assign(bounds, {left: 0, top: 0, right: 1, bottom: 1});
    host.style.width = `${bounds.right - bounds.left}px`;
    host.style.height = `${bounds.bottom - bounds.top}px`;
    for (const {canvas, y} of pieces) {
      // Overlapping padding must never paint over the previous piece's last line.
      Object.assign(canvas.style, {left: `${-bounds.left}px`, top: `${y - bounds.top}px`,
        clipPath: y ? `inset(${padding}px 0 0)` : 'none'});
      host.append(canvas);
    }
    return {host, bounds, block};
  }

  function targetsForLines({host, bounds, block}, names, targets) {
    for (const name of names) {
      if (!/^line-[1-9]\d*$/.test(name)) continue;
      const index = Number(name.slice(5)) - 1;
      targets[name] = `#${name}`;
      if (index >= block.rows.length) continue;
      const marker = document.createElement('div');
      marker.id = name;
      Object.assign(marker.style, {position: 'absolute', left: 0, right: 0,
        top: `${block.padding + index * block.lineHeight - bounds.top}px`, height: `${block.lineHeight}px`});
      host.append(marker);
    }
  }

  // Avoid a compositor round trip on each page of a result set. Serialize only
  // the built-in grid DOM (cell values are text nodes) and its local stylesheet.
  async function gridPNG(width, height) {
    const xml = new XMLSerializer();
    const style = xml.serializeToString(document.getElementById('grid-style'));
    const table = xml.serializeToString(root.querySelector('.datagrid'));
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}">` +
      `<foreignObject width="100%" height="100%">${style}${table}</foreignObject></svg>`;
    const image = new Image();
    image.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
    try {
      await image.decode();
    } catch (error) {
      // For example, a control character may be legal in a cell but invalid in XML.
      if (error.name === 'EncodingError') return null;
      throw error;
    }
    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    canvas.getContext('2d').drawImage(image, 0, 0);
    return canvas.toDataURL().split(',')[1];
  }

  window.buildDocument = async options => {
    const {block, names, reuse, maxPixels} = options;
    const paired = block.kind === 'query-result';
    const content = paired ? block.result : block;
    const targets = {workspace: '#workspace', query: '#query', grid: '#grid', messages: '#messages', text: '#text'};
    document.getElementById('snippet-capture')?.remove();
    root.replaceChildren();
    root.style.background = rgb(block.background) || 'transparent';
    const part = id => {
      const node = document.createElement('div');
      node.className = 'document-part';
      node.id = id;
      root.append(node);
      return node;
    };
    let minWidth = 0;
    if (paired) {
      if (!reuse) previousQuery = await text(part('query'), block.query, options);
      else {
        previousQuery.host.querySelectorAll('[id^="line-"]').forEach(n => n.remove());
        root.append(previousQuery.host);
      }
      minWidth = previousQuery.host.offsetWidth;
      const gap = document.createElement('div');
      gap.style.paddingTop = `${block.gap}px`;
      if (content.kind !== 'grid') {
        gap.style.borderBottom = `${block.thickness}px solid ${rgb(block.rule)}`;
        gap.style.marginBottom = `${block.gap}px`;
      }
      root.append(gap);
    } else previousQuery = null;

    let lines;
    if (content.kind === 'grid') {
      await window.buildDataGrid(part('grid'), {...content, minWidth: Math.max(minWidth, content.minWidth || 0)});
    } else {
      lines = await text(part(content.role || 'text'), content, options);
      if (content.role === 'messages') targets.text = '#messages';
    }
    const {x, y, width, height} = root.getBoundingClientRect();
    if (width * height > maxPixels) throw Error('image too large. Reduce --scale or paginate');
    if (paired || lines) targetsForLines(paired ? previousQuery : lines, names, targets);
    if (block.kind === 'grid' && block.widths && !names.length &&
        ![...document.fonts].some(face => face.family.replaceAll('"', '') === block.font) &&
        width <= 4096 && height <= 4096 && width * height <= 4000000) {
      const png = await gridPNG(width, height);
      if (png) return {png};
    }
    if (!paired && lines && !names.length && lines.host.childElementCount === 1) {
      // A single canvas is already rasterized. Skip compositing a second time.
      const src = lines.host.firstChild;
      const {left, top, right, bottom} = lines.bounds;
      let out = src;
      if (options.crop) {
        out = document.createElement('canvas');
        out.width = right - left;
        out.height = bottom - top;
        out.getContext('2d').drawImage(src, -left, -top);
      }
      return {png: out.toDataURL().split(',')[1]};
    }
    return {targets, bounds: {x, y, width, height}};
  };
})();
