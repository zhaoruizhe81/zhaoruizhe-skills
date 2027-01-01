"use strict";

// All paths use the same 24 unit grid as the shared studio icons.
const Jianying = (() => {
  const {element: add, svg} = SnippetUI;
  const paths = {
    logo: 'M21.8 3.2 3.5 15.3q-.9.6-.9 1.6v1.3q0 1.1 1.2 1.1h16.4q1.2 0 1.2-1.1v-1.3q0-1-.9-1.6L3.5 8.7q-.9-.6-.9-1.6V5.8q0-1.1 1.2-1.1h16.4q1.2 0 1.2 1.1v1.3q0 1-.9 1.6l-17 6.6m0-6.6 18.3 12.1',
    sync: 'M6.5 18a4.5 4.5 0 0 1-.6-9 6.4 6.4 0 0 1 12.3.4A4.3 4.3 0 0 1 18 18Zm2-5 2.4 2.2 4.6-5',
    keyboard: 'M3 5h18q1 0 1 1v12q0 1-1 1H3q-1 0-1-1V6q0-1 1-1ZM5.5 9h.2m3 0h.2m3 0h.2m3 0h.2m3 0h.2m-13 3h.2m3 0h.2m3 0h.2m3 0h.2m3 0h.2M8 15h8',
    layout: 'M4 4h16q1 0 1 1v14q0 1-1 1H4q-1 0-1-1V5q0-1 1-1ZM3 14h18M9 4v10m6-10v10',
    share: 'M13 3v5C7 8 3 12 3 20c3-5 6-6 10-6v5l9-8Z',
    send: 'M12 15V3M6.5 8.5 12 3l5.5 5.5M4 13v6q0 1 1 1h14q1 0 1-1v-6',
    media: 'M4 4h16q1 0 1 1v14q0 1-1 1H4q-1 0-1-1V5q0-1 1-1Zm6 4.5 5.5 3.5-5.5 3.5Z',
    audio: 'M8.5 17V6l12-3v11M8.5 9.5l12-3M8.5 17a3.5 2.8-15 1 0-7 1 3.5 2.8-15 1 0 7-1Zm12-3a3.5 2.8-15 1 0-7 1 3.5 2.8-15 1 0 7-1Z',
    text: 'M3.5 8V4.5h17V8M12 5v15m-4 0h8',
    stickers: 'M20.5 13V6a3 3 0 0 0-3-3h-11a3 3 0 0 0-3 3v12a3 3 0 0 0 3 3h6ZM13 21v-5a3 3 0 0 1 3-3h4M8 9v1m7-1v1m-7 3q1 2 3.5 2',
    effects: 'm10 3 2.6 6.3L19 12l-6.4 2.6L10 21l-2.6-6.4L1 12l6.4-2.7ZM19 2v6m-3-3h6m-2 11v5m-2.5-2.5h5',
    transitions: 'M3 5h18v14H3ZM3 5l9 7-9 7m18 0-9-7 9-7',
    filters: 'M17.3 8a5.3 5.3 0 1 0-10.6 0 5.3 5.3 0 1 0 10.6 0ZM13 15.3a5.3 5.3 0 1 0-10.6 0 5.3 5.3 0 1 0 10.6 0Zm8.6 0a5.3 5.3 0 1 0-10.6 0 5.3 5.3 0 1 0 10.6 0Z',
    adjust: 'M5 3v3m0 5v10m7-18v10m0 5v3m7-18v5m0 5v8M2.5 6h5v5h-5Zm7 7h5v5h-5Zm7-5h5v5h-5Z',
    captions: 'M4 4h16q2 0 2 2v12q0 2-2 2H4q-2 0-2-2V6q0-2 2-2ZM6 11h4m4 0h4M6 15h12',
    record: 'M3 6h12v12H3Zm12 4 6-3v10l-6-3Z',
    newFolder: 'M20 11V8H11L9 5H3v14h9m6-6v8m-4-4h8',
    sort: 'M4 6h13M4 11h9m-9 5h5m8-6v10m-3-3 3 3 3-3',
    popout: 'M12 5H4v15h15v-8M15 4h5v5m0-5-9 9',
    zoom: 'M17 10a7 7 0 1 0-14 0 7 7 0 1 0 14 0Zm-2 5 6 6M7 10h6m-3-3v6',
    safe: 'M3 9V4h5m8 0h5v5M3 15v5h5m8 0h5v-5M7 8h10v8H7Z',
    diamond: 'M12 3 21 12 12 21 3 12Z',
    key: 'M12 2 22 12 12 22 2 12ZM9 12h6m-3-3v6',
    reset: 'M4 5v5h5m-5 0a8.1 8.1 0 1 1 1 7',
    check: 'm4 12 5 5L20 6',
    left: 'M4 3v18M8 7h12v3H8Zm0 7h7v3H8Z',
    center: 'M12 2v5m0 3v4m0 3v5M4 7h16v3H4Zm3 7h10v3H7Z',
    right: 'M20 3v18M4 7h12v3H4Zm5 7h7v3H9Z',
    pointer: 'M4 3 21 12 13 14 10 21Z',
    undo: 'M9 4 3 10l6 6M4 10h10q7 0 7 7v2',
    redoArrow: 'm15 4 6 6-6 6m5-6H10q-7 0-7 7v2',
    split: 'M12 2v20M8 6H3v12h5m8-12h5v12h-5',
    trim: 'M12 2v20M9 6H3v12h6m6-12h6v12h-6ZM3 10l4-4m-4 9 6-6m-4 9 4-4',
    crop: 'M6 2v16h16M2 6h16v16m-7-9L21 3',
    mirror: 'M12 2v20M2 18l6-12v12Zm20 0L16 6v12Z',
    rotate: 'M20 10V4l-3 3a8 8 0 0 0-13 3m16 0h-6M4 14a8 8 0 0 0 16 0M9 9h6v6H9Z',
    reverse: 'M4 4v6h6M4 10a8.2 8.2 0 1 1 .8 7m10-8-5 4 5 3Z',
    marker: 'M6 3h12v17l-6-4-6 4ZM9 9h6m-3-3v6',
    mic: 'M15.5 6a3.5 3.5 0 0 0-7 0v6a3.5 3.5 0 0 0 7 0ZM5 10v2a7 7 0 0 0 14 0v-2m-7 9v3m-3 0h6',
    magnet: 'M4 4h5v9a3 3 0 0 0 6 0V4h5v9a8 8 0 0 1-16 0ZM4 8h5m6 0h5',
    snap: 'M12 2v20M2 12h6m-3-3 3 3-3 3m17-3h-6m3-3-3 3 3 3',
    link: 'M9 14a4.5 4.5 0 0 1 .6-5.5l4-4a4.5 4.5 0 0 1 6.3 6.3L17 13.7m-2.1-3.6a4.5 4.5 0 0 1-.6 5.5l-4 4a4.5 4.5 0 0 1-6.3-6.3L7 10.4',
    fit: 'M6 4H3v16h3M18 4h3v16h-3M7 12h10m-7-3-3 3 3 3m4-6 3 3-3 3',
    minusCircle: 'M21 12a9 9 0 1 0-18 0 9 9 0 1 0 18 0ZM8 12h8',
    plusCircle: 'M21 12a9 9 0 1 0-18 0 9 9 0 1 0 18 0ZM8 12h8m-4-4v8',
    lock: 'M5 10h14v11H5ZM8 10V7a4 4 0 1 1 8 0v3m-4 4v3',
    unlock: 'M5 10h14v11H5ZM8 10V7a4 4 0 1 1 8 0m-4 7v3',
    eye: 'M1.5 12Q12-3 22.5 12 12 27 1.5 12Zm13.5 0a3 3 0 1 0-6 0 3 3 0 1 0 6 0Z',
    mute: 'M3 9h4l6-5v16l-6-5H3Zm13 0 6 6m0-6-6 6',
    waveform: 'M2 10v4m4-8v12m4-15v18m4-13v8m4-11v14m4-9v4'
  };

  function icon(parent, name, size = 16) {
    let node;
    if (Object.hasOwn(paths, name)) {
      node = svg(parent, 'svg', {viewBox: '0 0 24 24', 'aria-hidden': 'true'});
      svg(node, 'path', {d: paths[name]});
    } else {
      node = Studio.icon(name);
      parent.append(node);
    }
    node.setAttribute('class', `jy-icon jy-${name}`);
    node.setAttribute('width', size);
    node.setAttribute('height', size);
    return node;
  }

  function region(parent, id, className = '') {
    const panel = add(parent, className);
    panel.id = id;
    return panel;
  }

  function timecode(seconds, fps) {
    const rate = Math.round(fps || 30);
    const total = Math.round(seconds * rate);
    const fields = [Math.floor(total / rate / 3600), Math.floor(total / rate / 60) % 60,
                    Math.floor(total / rate) % 60, total % rate];
    return fields.map(n => String(n).padStart(2, '0')).join(':');
  }

  return {add, icon, region, timecode};
})();
