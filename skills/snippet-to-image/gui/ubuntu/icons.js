"use strict";

window.UbuntuIcons = (() => {
  const {svg} = SnippetUI;
  const paths = {
    back: 'M10 3 5 8l5 5', next: 'M6 3l5 5-5 5', down: 'M4 6l4 4 4-4',
    search: 'M11 6.5a4.5 4.5 0 1 1-9 0 4.5 4.5 0 0 1 9 0ZM10 10l4 4',
    menu: 'M2 3h12M2 8h12M2 13h12', plus: 'M8 2v12M2 8h12', close: 'M4 4l8 8M12 4l-8 8',
    list: 'M2 3h.5M2 8h.5M2 13h.5M6 3h8M6 8h8M6 13h8',
    grid: 'M2 2h4v4H2zM10 2h4v4h-4zM2 10h4v4H2zM10 10h4v4h-4z',
    recent: 'M14 8a6 6 0 1 1-12 0 6 6 0 0 1 12 0ZM8 4v4l3 1',
    star: 'M8 1l2 4.5 5 .5-3.7 3.4 1 5L8 12l-4.3 2.4 1-5L1 6l5-.5Z',
    home: 'M1 8l7-6 7 6M3 7v7h3v-4h4v4h3V7',
    screen: 'M1 2h14v10H1ZM6 14h4M8 12v2',
    folder: 'M1.5 4V2.5h5L8 4h6.5v9.5h-13zM2 6h12',
    doc: 'M3 1.5h6L13 5v9.5H3zM9 2v4h3M6 9h4M6 12h4',
    download: 'M8 1v9M4 7l4 4 4-4M2 12v2h12v-2',
    music: 'M6 11V4l8-2v8M6 11a2 2 0 1 1-4 0 2 2 0 1 1 4 0ZM14 10a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z',
    image: 'M1.5 2.5h13v11h-13zM2 12l4-5 3 3 2-2 3 4M11 5h.2',
    video: 'M1 3h9v10H1zM10 7l5-3v8l-5-3',
    trash: 'M2 4h12M6 2h4M4 4l.5 10h7l.5-10M8 7v4',
    other: 'M2 12l2-9h8l2 9v2H2zM3 10h10M11 12h.3',
    wifi: 'M1 5q7-6 14 0M3.5 8q4.5-4 9 0M6 11q2-2 4 0M8 14h.1',
    network: 'M6 1.5h4v4H6zM8 6v2M3 10V8h10v2M1 11h4v3H1zM11 11h4v3h-4z',
    bluetooth: 'M3 4l9 8-4 3V1l4 3-9 8',
    volume: 'M2 6h2l4-3v10l-4-3H2zM10.5 6q2 2 0 4M13 4q3 4 0 8',
    power: 'M8 1v6M4.5 3.5a6 6 0 1 0 7 0',
    battery: 'M2 5h11v7H2zM15 7v3M4 7h7M4 9h7',
    user: 'M11 5a3 3 0 1 1-6 0 3 3 0 1 1 6 0ZM2 14q1-5 6-5t6 5z',
    keyboard: 'M1 3h14v10H1zM4 6h.3M8 6h.3M12 6h.3M5 10h6',
    mouse: 'M3 6a5 5 0 0 1 10 0v4a5 5 0 0 1-10 0ZM8 2v4M3 6h10',
    printer: 'M4 5V1h8v4M4 12H1V5h14v7h-3M4 9h8v6H4z',
    about: 'M14 8a6 6 0 1 1-12 0 6 6 0 0 1 12 0ZM8 7v4M8 4.5h.1',
    gear: 'M7 1h2l.5 2 1.5.6 2-1 1.4 1.5-1 2 .6 1.2 1.5.3v1.7l-2 .5-.5 1.3.9 1.5-1.5 1.5-2-1-1 .5L9 15H7l-.6-1.6-1.4-.6-1.5 1-1.5-1.5.9-1.6-.6-1.3L1 9V7l1.7-.6.5-1.2-.9-1.7L4 2l1.6 1 1-.4ZM10 8a2 2 0 1 1-4 0 2 2 0 0 1 4 0Z',
    language: 'M14 8a6 6 0 1 1-12 0 6 6 0 0 1 12 0ZM2 8h12M8 2q-5 6 0 12 5-6 0-12Z',
    lock: 'M3 7h10v7H3zM5 7V4a3 3 0 0 1 6 0v3',
    access: 'M8 2h.1M2 5l6 1 6-1M8 6v3l-4 5M8 9l4 5',
    code: 'M5 4 1 8l4 4M11 4l4 4-4 4M9 2 7 14',
    terminal: 'M2 4l4 4-4 4M8 12h6',
  };

  function symbol(parent, name, size = 16) {
    const node = svg(parent, 'svg', {viewBox: '0 0 16 16', width: size, height: size, class: 'symbol'});
    svg(node, 'path', {d: paths[name], stroke: 'currentColor', fill: 'none', 'stroke-width': 1.65,
                       'stroke-linecap': 'round', 'stroke-linejoin': 'round'});
    return node;
  }

  function ubuntu(parent) {
    const icon = svg(parent, 'svg', {viewBox: '-32 -32 64 64', class: 'ubuntu-logo'});
    svg(icon, 'circle', {r: 32, fill: '#e95420'});
    for (const angle of [0, 120, 240]) {
      const g = svg(icon, 'g', {transform: `rotate(${angle})`, fill: 'white'});
      svg(g, 'path', {d: 'M-17.3-6.3A18.4 18.4 0 0 1-10.3-15.3L-6.8-10.3A12.4 12.4 0 0 0-11.9-3.2Z M-8-16.6A18.4 18.4 0 0 1 3.3-18.1L3.2-12A12.4 12.4 0 0 0-5.3-11.2Z'});
      svg(g, 'circle', {cx: -19.3, cy: 0, r: 4.7});
      svg(g, 'path', {d: 'M-12-3.6 -16.3-6.7A7.4 7.4 0 0 1-12 0ZM3-12 3-18A7.5 7.5 0 0 0 9.6-11.9Z'});
    }
    return icon;
  }

  function icon(parent, name, emblem = '') {
    const host = svg(parent, 'svg', {viewBox: '0 0 48 48', class: 'icon'});
    const path = (d, fill, attrs = {}) => svg(host, 'path', {d, fill, ...attrs});
    const rect = (x, y, width, height, rx, fill) => svg(host, 'rect', {x, y, width, height, rx, fill});
    const dot = (cx, cy, r, fill) => svg(host, 'circle', {cx, cy, r, fill});
    const stroke = (d, color, width) => path(d, 'none', {stroke: color, 'stroke-width': width,
                                                        'stroke-linejoin': 'round', 'stroke-linecap': 'round'});
    switch (name) {
      case 'firefox':
        dot(24, 25, 21, 'url(#globe)');
        path('M6 12Q2 22 12 27C22 35 37 29 32 18C29 11 21 10 25 1Q27 5 34 8L32 4C52 17 49 39 30 45Q14 49 6 36Q-1 24 6 12Z', 'url(#flame)');
        path('M10 6Q11 10 16 11L23 10L18 15L24 18L20 21Q14 19 14 25C19 36 38 31 37 17C48 34 21 47 10 33Q1 25 10 6Z', 'url(#flame)');
        path('M22 11Q29 6 35 17Q28 12 22 11', '#ffba27');
        break;
      case 'mail':
        dot(24, 24, 21, '#124bab');
        rect(7, 15, 34, 23, 2, 'url(#silver)');
        path('M7 15 24 31 41 15Z', '#859ebb');
        path('M7 15 24 28 41 15Z', 'white');
        path('M2 32Q-1 5 25 2Q39 1 45 12L38 10Q44 17 44 23Q36 12 25 14L19 18L16 15Q3 19 2 32', '#44b8fb');
        path('M8 18Q5 32 24 39Q11 40 6 32Q13 44 33 43Q7 50 3 31Z', '#2274d4');
        dot(21, 11, 1.6, '#12356a');
        break;
      case 'files': case 'folder': case 'home':
        path('M2 12Q2 7 7 7H19L24 11H41Q46 11 46 16V37Q46 42 41 42H7Q2 42 2 37Z', 'url(#orange)');
        rect(5, 13, 38, 20, 2, '#fff1df');
        rect(2, 16, 44, 26, 4, '#4b454d');
        rect(2, 15, 44, 26, 4, 'url(#folder)');
        if (name === 'files') rect(18, 20, 12, 2.5, 1, '#dedade');
        if (emblem || name === 'home') {
          const mark = symbol(host, emblem || 'home', 17);
          mark.setAttribute('x', '15.5'); mark.setAttribute('y', '20');
          mark.style.color = name === 'home' ? '#f0eded' : '#514951';
        }
        break;
      case 'store':
        stroke('M15 17V12a9 9 0 0 1 18 0v5', '#d7d3d6', 4);
        rect(4, 12, 40, 32, 5, 'url(#orange)');
        stroke('M15 36 24 19 33 36M17 31H31', 'white', 3.5);
        dot(15, 14, 2, '#b73d17'); dot(33, 14, 2, '#b73d17');
        break;
      case 'help':
        dot(24, 25, 21, '#808085'); dot(24, 24, 21, 'url(#silver)'); dot(24, 24, 16, '#2684d5');
        stroke('M17 19C17 10 33 10 31 20C30 24 24 23 24 28', 'white', 4); dot(24, 34, 2.2, 'white');
        break;
      case 'terminal':
        rect(2, 5, 44, 38, 5, '#8f8993'); rect(3, 6, 42, 36, 4, '#302e30');
        rect(4, 7, 40, 3, 1, '#625e62');
        stroke('M10 17 17 23 10 29M21 30H30', '#fff', 2.7);
        break;
      case 'settings':
        rect(4, 4, 40, 40, 9, 'url(#silver)');
        for (const [x, y] of [[14, 20], [24, 30], [34, 15]]) {
          stroke(`M${x} 11v26`, '#565056', 3);
          dot(x, y, 4.5, '#706a71'); dot(x, y - 1, 4, x === 24 ? '#ff6a17' : '#fff');
        }
        break;
      case 'trash':
        path('M8 12H40L36 41Q36 44 32 44H16Q12 44 12 41Z', 'url(#silver)');
        stroke('M16 19 18 37M24 19V37M32 19 30 37', '#aaa5af', 2.5);
        rect(17, 5, 14, 6, 3, '#ccc8cb'); rect(6, 9, 36, 5, 2, '#f9f9f9');
        break;
      case 'applications':
        for (const x of [12, 24, 36]) for (const y of [12, 24, 36]) dot(x, y, 3, 'white');
        break;
      default: {
        const color = ({pdf: '#db4241', code: '#7e4d9e', archive: '#ba8434', image: '#529357',
                        writer: '#1785c9'})[name] || '#aaa5ad';
        path('M7 5Q7 2 10 2H30L41 13V43Q41 46 38 46H10Q7 46 7 43Z', color);
        path('M9 5H28L39 16V43H9Z', '#fdfdfd');
        path('M29 3V14H40Z', color);
        if (name === 'archive') stroke('M24 5v3h-3v4h3v4h-3v4h3v4h-3v4h3v4h-3v4h3', color, 3);
        else if (name === 'code') stroke('M19 19 13 25 19 31M29 19 35 25 29 31M26 17 22 34', color, 2.6);
        else if (name === 'pdf') {
          rect(4, 21, 35, 16, 1, color);
          svg(host, 'text', {x: 9, y: 33, fill: 'white', 'font-size': 12, 'font-weight': 700}).textContent = 'PDF';
        } else if (name === 'image') {
          rect(12, 18, 24, 19, 1, '#abe0f6'); dot(30, 23, 3, '#ffaf29');
          path('M12 37 19 24 26 31 31 28 36 37Z', color);
        } else {
          stroke('M14 18H34M14 23H34M14 28H34M14 33H34M14 38H26', color, 1.7);
          if (name === 'writer') rect(24, 22, 11, 10, 1, '#55b9ef');
        }
      }
    }
  }

  return {symbol, icon, ubuntu};
})();
