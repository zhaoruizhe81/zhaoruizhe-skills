"use strict";

(() => {
  const ns = 'http://www.w3.org/2000/svg';
  const top = '#90bacb', face = '#5197ac', side = '#006a83', rim = '#78afc1';
  let paint = 0;

  function shape(parent, tag, attrs) {
    const node = document.createElementNS(ns, tag);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
    parent?.append(node);
    return node;
  }

  window.ptIcon = kind => {
    const svg = shape(null, 'svg', {xmlns: ns, class: 'pt-icon', 'aria-hidden': true, stroke: 'none'});
    function size(width, height) {
      svg.setAttribute('width', width);
      svg.setAttribute('height', height);
      svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
    }
    const path = (d, fill, parent = svg) => shape(parent, 'path', {d, fill});
    const line = (d, stroke, width = 1) => shape(svg, 'path', {d, fill: 'none', stroke,
      'stroke-width': width, 'stroke-linecap': 'round', 'stroke-linejoin': 'round'});
    const rect = (x, y, width, height, fill, rx = 0) => shape(svg, 'rect', {x, y, width, height, fill, rx});
    function gradient(stops) {
      const id = `pt-paint-${++paint}`;
      const ramp = shape(shape(svg, 'defs', {}), 'linearGradient', {id});
      for (const [offset, color] of stops) shape(ramp, 'stop', {offset, 'stop-color': color});
      return `url(#${id})`;
    }
    function antenna(x, height) {
      rect(x, 0, 3, height, face);
      rect(x, 0, 2, height, '#a4c9d5');
      rect(x + 1, 0, .6, height - 2, '#d2e7ec');
    }

    switch (kind) {
      case 'wrt':
      case 'router':
      default: {
        const wireless = kind === 'wrt';
        size(wireless ? 50 : 44, wireless ? 42 : 30);
        if (wireless) {
          antenna(2, 19);
          antenna(45, 19);
        }
        const drum = shape(svg, 'g', {transform: wireless ? 'translate(0 9) scale(1.136 1.1)' : 'scale(1)'});
        const metal = gradient([[0, '#278198'], [.17, '#abced7'], [.31, '#fafcfc'], [.52, '#b9d5dc'],
          [.74, '#66a9b7'], [1, '#086d84']]);
        path('M0 8.6H44V21.4a22 8.6 0 0 1-44 0Z', metal, drum);
        shape(drum, 'ellipse', {cx: 22, cy: 8.6, rx: 22, ry: 8.6, fill: top});
        const arrows = 'M4 5.1l10 2.1 1.7-1.3 4.1 3-8.2.5 1.1-1L2 6.3Z' +
          'M23 6.5l4.2-3.2-2.4-.6 7.3-.8-1.3 3.4-1.4-.9-3.5 3.1Z' +
          'M40 13.1l-10.5-2.2-1.3 1.3-4.4-3.1 8.1-.5-1.2 1 11 2Z' +
          'M21 11l-4.4 3.3 2.3.5-7.3.9 1.2-3.6 1.5.9 3.6-3Z';
        path(arrows, '#105167', drum).setAttribute('transform', 'translate(-.6 -.9)');
        path(arrows, 'white', drum);
        break;
      }
      case 'switch':
      case 'hub': {
        size(50, 24);
        path('M0 12L15 0H50L38 12Z', top);
        path('M38 12L50 0V12L38 24Z', side);
        rect(0, 12, 38, 12, face);
        rect(0, 12, 38, 1, rim);
        if (kind === 'hub') {
          for (let x = 3; x < 36; x += 5) {
            rect(x, 16, 3.7, 4.6, '#c5dde5');
            rect(x + .5, 16.4, 3, 3, side);
          }
          path('M16 4h22l-2 1.6H14ZM13 7h22l-2 1.6H11Z', '#d9e9ee');
        } else {
          const arrows = 'M15 3.5l5-1.9-1.2 1.3H29l-1.2 1H17.6l-1.2 1.3Z' +
            'M31 2h9l1.1-1.1 2.1 1.5-5 2.1 1-1.4h-9.3Z' +
            'M10 8.5l5.1-2-1 1.3H24l-1.2 1.1H13l-1.3 1.3Z' +
            'M25 6h10l1-1.1 2.4 1.6-5.1 2 1-1.4H24Z';
          path(arrows, '#64a0b2').setAttribute('transform', 'translate(-.7 .5)');
          path(arrows, '#f8ffff');
        }
        break;
      }
      case 'multilayer': {
        size(42, 39);
        path('M0 9L10 0H42L32 9Z', top);
        path('M32 9L42 0V30L32 39Z', side);
        rect(0, 9, 32, 30, face);
        rect(0, 9, 32, 1, rim);
        const arrows = 'M0-2L5-7V-4H13V0H5V3Z';
        for (const angle of [0, 90, 180, 270]) {
          const g = shape(svg, 'g', {transform: `translate(16 24) rotate(${angle - 45}) translate(-13 2)`});
          path(arrows, side, g).setAttribute('transform', 'translate(-.5 .8)');
          path(arrows, 'white', g);
        }
        break;
      }
      case 'pc': {
        size(44, 36);
        // CRT, tilt stand, keyboard and wired mouse.
        line('M34 23C33 26 42 24 43 26S38 28 38 31', '#b8d8e3', .8);
        path('M8 21H36L30 31H8Z', side);
        rect(8, 21, 23, 9, face);
        path('M5 25L10 21H37L32 26H5Z', top);
        path('M5 25H32V27H5Z', face);
        path('M32 25L37 21V23L32 27Z', side);
        path('M5 1L10 0H37L34 1.5Z', top);
        path('M33 1L37 0V19L33 23Z', side);
        rect(5, 1, 29, 22, face, 1);
        rect(7, 3.3, 25, 16.8, '#d4e4ea', 1.7);
        path('M7 22H33L32 23H9Z', '#387f95');
        path('M0 34L4 29H35L31 34Z', top);
        rect(0, 34, 31, 2, face);
        path('M31 34L35 29V31L31 36Z', side);
        path('M35 34L38 30H42L40 34Z', top);
        path('M35 34H40V36H35Z', rim);
        path('M40 34L42 30V33L40 36Z', side);
        break;
      }
      case 'laptop': {
        size(54, 37);
        path('M14 21L19 0H53L49 21Z', top);
        path('M18 19L21 3H49L46 19Z', face);
        path('M49 21L53 0L54 1L50 23L47 26Z', side);
        path('M14 21H49V23H14Z', face);
        path('M0 34L14 22H49L37 34Z', top);
        path('M37 34L49 22V26L37 37Z', side);
        rect(0, 34, 37, 3, face);
        path('M8 28L14 23H47L42 28Z', face);
        for (let i = 0; i < 3; i++) {
          line(`M${14 - i * 1.8} ${23.5 + i * 1.6}h31`, '#38849a', 1).setAttribute('stroke-dasharray', '1.3 1.3');
        }
        path('M19 32L23 28H28L24 32ZM18 33l.8-.8h5l-.8.8Z', face);
        path('M21 31l2-2h3l-2 2Z', '#afced8');
        break;
      }
      case 'server':
        size(32, 51);
        path('M0 4L5 0H32L27 4Z', top);
        path('M27 4L32 0V46L27 51Z', side);
        rect(0, 4, 27, 47, face);
        rect(2, 7, 12, 5, top);
        rect(2, 7, 12, 1, rim);
        rect(0, 22, 27, .7, '#559aaf');
        rect(0, 47, 27, .8, '#438da4');
        break;
      case 'ap':
        size(44, 35);
        antenna(6, 23);
        antenna(40, 23);
        path('M0 13L7 8H44L38 13Z', top);
        path('M38 13L44 8V29L38 35Z', side);
        rect(0, 13, 38, 22, face);
        line('M8 17Q4 24 8 31M13 20Q10 24 13 28M30 17Q34 24 30 31M25 20Q28 24 25 28', 'white', 2.3);
        rect(17, 21, 4, 6, 'white', 2);
        break;
      case 'cloud':
        size(56, 35);
        path('M10 31C-4 30-3 12 9 11Q11 3 21 6C25-2 39-2 42 8C58 6 61 26 47 28Q44 36 32 32Q25 38 17 32Z',
          gradient([[0, face], [.52, '#77b1c4'], [1, '#458ba4']]));
        line('M7 27H39M14 24H48M20 21H39', '#448da4', 2);
        break;
      case 'firewall': {
        size(32, 48);
        path('M0 5L5 0H32L27 5Z', top);
        path('M27 5L32 0V43L27 48Z', side);
        rect(0, 5, 27, 26, face);
        shape(svg, 'circle', {cx: 13.5, cy: 18, r: 10.5, fill: '#eef9fb'});
        line('M4 18H23M13.5 8Q1 18 13.5 28Q26 18 13.5 8M6 12Q13 17 21 12M6 24Q13 19 21 24', rim, 1.1);
        line('M6 24L20 11M14 11H20V17', side, 2.4);
        path('M27 31L32 26V43L27 48Z', '#571515');
        rect(0, 31, 27, 17, '#a32a27');
        line('M.5 35H27M.5 39H27M.5 43H27M9 31V35M18 31V35M4 35V39M13 35V39M22 35V39M9 39V43M18 39V43M4 43V47M13 43V47M22 43V47', '#4d1516');
        break;
      }
      case 'phone':
        size(42, 36);
        path('M0 31L9 0H42L34 31Z', top);
        path('M34 31L42 0V5L34 36H0V31Z', side);
        rect(0, 31, 34, 5, face);
        path('M18 12L20 3H38L36 12Z', face);
        path('M20 10L21.5 4.5H36L34.5 10Z', '#d4e4ea');
        for (let i = 0; i < 4; i++) {
          line(`M${19 - i} ${15 + i * 4}h14`, side, 2).setAttribute('stroke-dasharray', '2.5 3.1');
        }
        path('M3 27L9 4Q10 1 16 2Q19 3 16 9L13 10L10 21Q14 22 11 28Q6 31 3 27Z', side);
        line('M5 24L10 6Q11 3 15 4', face, 2.6);
        break;
    }
    return svg;
  };
})();
