"use strict";

(() => {
  let paintId = 0;

  function element(tag, attrs, parent) {
    const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
    if (parent) parent.append(node);
    return node;
  }

  window.enspIcon = (kind, palette) => {
    const svg = element('svg', {class: 'ensp-icon', viewBox: '0 0 54 54', width: 54, height: 54,
      'aria-hidden': true, 'stroke-linejoin': 'round'});
    const path = (d, fill, attrs) => element('path', {d, fill, ...attrs}, svg);
    const line = (d, stroke, width = 1, attrs) =>
      path(d, 'none', {stroke, 'stroke-width': width, ...attrs});
    const oval = (cx, cy, rx, ry, fill) => element('ellipse', {cx, cy, rx, ry, fill}, svg);
    function gradient(start, end, horizontal = false, stops = []) {
      // The toolbar and the topology can contain many copies of the same device.
      const id = `ensp-paint-${++paintId}`;
      const ramp = element('linearGradient', {id, x2: +horizontal, y2: +!horizontal}, svg);
      element('stop', {offset: 0, 'stop-color': start}, ramp);
      for (const [offset, color] of stops) element('stop', {offset, 'stop-color': color}, ramp);
      element('stop', {offset: 1, 'stop-color': end}, ramp);
      return `url(#${id})`;
    }

    const color = (orange, blue) => palette === 'blue' ? blue : orange;
    const light = color('#fff9e6', '#eaffff'), edge = color('#ffc593', '#95e1ff');
    const top = color('#ffad77', '#73c6ff'), face = color('#e28e58', '#65a9f7');
    const side = color('#c26c22', '#5189ef'), dark = color('#994808', '#305fbc');
    const white = color('#fff', '#f6ffff');

    function embossed(d, width, transform = '') {
      line(d, face, width + .5, {transform: `translate(.8 1) ${transform}`});
      line(d, white, width, {transform});
    }

    function radio(x, y, scale) {
      const arcs = 'M-10 -9Q0 -18 10 -9M-7 -5.7Q0 -12 7 -5.7M-4 -2.4Q0 -6 4 -2.4';
      line(arcs, white, 2.1, {transform: `translate(${x} ${y}) scale(${scale})`});
      oval(x, y, 1.6 * scale, 1.6 * scale, white);
    }

    function ports(count, x, y, step) {
      for (let i = 0; i < count; i++) {
        const transform = `translate(${x + i * step} ${y + i * step * .16}) skewY(9)`;
        path('M0 0h4.3v4.8H0z', light, {transform});
        path('M.4 .5h3.5V3H3v1H1.3V3H.4z', dark, {transform});
      }
    }

    switch (kind) {
      case 'pc': {
        // Separate tower, pedestal and bevels around the tilted CRT.
        path('M20 11L43 6 53 8 52 46 41 50 19 44Z', color('#ffffed', '#d2ffff'));
        path('M20 11L43 6 41 49.5 19 44Z', color('#e28e58', '#78beff'));
        path('M23 11L42.5 6 41.8 18 22 20Z', gradient(edge, face));
        line('M44 9.5L53 11M44 12L53 13.5M43.5 18.4L54 19.4M43.5 28.5L52 28.5', top, 1.5);
        line('M41 49.5L52 46', edge, .9);
        path('M6 44L13 41 32 47 25 51.5Z', side);
        path('M6 44L13 41 30 46.4 24 50.5Z', gradient(top, side, true));
        path('M13 36L24 37 24 46 20 48 13 45Z', dark);
        path('M13 36L20 37V48L13 45Z', face);
        path('M9 7L34.6 1.5 36 3.7 26.5 40.5 4 35Z', dark);
        path('M9 7L34.5 1 25 40Q11 39 1 35Z', gradient(edge, color('#ffebcf', '#d9f6ff'), true));
        path('M9 7L34.5 1 25 40Q11 39 1 35Z', gradient(light, edge), {opacity: .65});
        path('M11 10L30 6 24 34Q14 35 5 32Z', top);
        path('M11.5 10L30 6 23.4 33Q14 33.5 6.2 31Z', color('#fff', '#e0ffff'));
        path('M7 27L26.5 21 23.4 33Q14 33.5 6.2 31Z', color('#ffffed', '#d7ffff'));
        line('M8 35.2L13 36.5M16 37L18 37.3', top, 1.6);
        break;
      }
      case 'switch': {
        path('M5 10L15 5 49 10.6 40 16Z', top);
        path('M40 16L49 11 49 40 40 47Z', side);
        path('M5 10L40 15.5V47L5 41Z', gradient(light, color('#ffca9f', '#8adaff')));
        line('M5.5 41V10.5L40 16V46', edge, 1.3);
        line('M6 10L40 15.5 48 11', light);
        const arrows = 'M10.5 15.5L18.5 23.5M10 22.5L18.5 23.5V16M35 20L27 26.5M27 18V26.5L36 28' +
          'M11 38L18 32M10 30.5L18 32V40M35 42L27 34M27 42V34L36 35.5';
        embossed(arrows, 2.35);
        oval(23.5, 30.5, 3.7, 3.7, face);
        oval(22.5, 29.3, 3.4, 3.4, white);
        break;
      }
      case 'server': {
        path('M7 6.5L13 3 47 10 41 15Z', color('#d48c64', '#77b3f8'));
        path('M41 14L47 10 47 44 41 50Z', color('#a8642c', '#5a90fc'));
        path('M7 6.5L41 14V50L7 42Z', gradient(color('#f9a479', '#8bd5ff'), color('#faa87c', '#8ed8ff')));
        line('M7.5 7V41.5L41 49.5M40.5 14V49', edge);
        // Outline the .COM lettering on the sloped face, independent of local fonts.
        const letters = 'M10 6.7H12.6M19.1 2.5C19 -1 14 -1 14 3.8S19 8.3 19.2 5.2' +
          'M25 .8C20.7 .8 21 7.5 25 7.5S29.2 .8 25 .8ZM31 8V1L34 5 37 1V8';
        embossed(letters, 2.2, 'matrix(1 .215 0 1 0 10)');
        let vents = 'M10 22L38 28';
        for (const x of [11, 14, 17, 20, 25, 28, 31, 34, 37]) vents += `M${x} ${25 + (x - 10) * .22}v11`;
        line(vents, color('#ce8c6c', '#7ebbff'), 2.7);
        line(vents, color('#ffd3bf', '#c0ffff'), 1, {transform: 'translate(-.5 .6)'});
        break;
      }
      case 'client':
      case 'sta': {
        const laptop = kind === 'sta';
        if (!laptop) {
          path('M15 43L24 39 38 42 31 47Z', side);
          path('M22 30L30 33 29 44 22 42Z', face);
        }
        const transform = laptop ? 'translate(3 -1) skewX(-7)' : '';
        path('M5 6L49 12V40L46 42 5 34Z', side, {transform});
        path('M5 6L46 12V42L5 35Z', gradient(edge, top), {transform});
        path('M8 9L43 14V37L8 31Z', gradient(white, light), {transform});
        path('M8 9L43 14 8 26Z', white, {transform});
        if (laptop) {
          path('M4 34L44 41 52 47 52 49 13 52 2 44Z', side);
          path('M4 34L44 41 52 47 13 50 2 43Z', edge);
          line('M7 37L39 42M8 39L42 44M10 41L39 45', face);
          path('M11 12L39 16V33L11 28Z', top);
          radio(25, 28, .92);
        } else {
          path('M2 45L14 42 46 48 35 52 2 47Z', face);
          path('M2 45L14 41 46 47 35 50Z', edge);
          line('M13 43L40 47M9 44L36 48', white);
          path('M21 16L33 24 27 24 30 29 27 30 24 25 21 28Z', face);
        }
        break;
      }
      case 'cloud': {
        const d = 'M12 40C-1 40 -2 23 10 21C9 6 29 3 34 15C41 11 48 17 46 24C56 27 54 40 44 40Z';
        path(d, side, {transform: 'translate(0 4)'});
        path(d, gradient(light, top), {stroke: top});
        line('M8 27Q9 23 14 24C11 11 27 8 31 17', white, 2);
        break;
      }
      case 'firewall':
        path('M4 10L14 5 50 12 40 18Z', top);
        path('M40 18L50 12V42L40 49Z', side);
        path('M4 10L40 18V49L4 41Z', gradient(edge, face));
        for (let i = 0; i < 4; i++) {
          const y = 10 + i * 7.75;
          line(`M4 ${y}l36 8 10 -6M${i % 2 ? 10 : 16} ${y + (i % 2 ? 1.33 : 2.67)}v7.75m12 -5.08v7.75`, light, 1.2);
          if (i % 2) line(`M45 ${y + 5}v7.75`, edge);
        }
        break;
      case 'ap':
        for (const x of [9, 45]) {
          line(`M${x} 6v23`, side, 3.8, {'stroke-linecap': 'round'});
          line(`M${x - .8} 6v23`, edge, 1.5);
        }
        path('M3 28L16 21 51 27V38L39 46 3 40Z', side);
        path('M3 28L16 21 51 27 39 35Z', gradient(light, edge));
        path('M3 28L39 35V46L3 40Z', gradient(top, face));
        line('M7 34L18 36M31 38L35 39', white, 2);
        oval(27, 28, 9, 4, face);
        radio(27, 30, .45);
        break;
      case 'ac':
      case 'hub': {
        const ac = kind === 'ac';
        path('M2 21L14 12 52 18V36L40 45 2 39Z', side);
        path('M2 21L14 12 52 18 40 27Z', gradient(edge, top));
        path('M2 21L40 27V45L2 39Z', gradient(light, top));
        line('M2 21L40 27 52 18', light);
        line('M42 30L50 24M42 33L50 27M42 36L50 30', face, 1.5);
        ports(ac ? 3 : 6, 5, 30, 5.6);
        if (ac) {
          oval(29, 35.7, 7.5, 6.5, face);
          radio(29, 39, .58);
        } else {
          embossed('M12 18L40 22M21 15L12 18 20 22M32 18L40 22 31 24', 1.6);
        }
        break;
      }
      case 'router':
      default: {
        if (palette === 'blue') {
          const shell = gradient('#a0efff', '#a0efff', true,
            [[.2, '#6ab6fd'], [.5, '#87dcff'], [.8, '#6ab6fd']]);
          path('M2 17H52V37A25 11 0 0 1 2 37Z', shell, {class: 'router-body'});
          oval(27, 17, 25, 11, gradient('#aaffff', '#93efff'));
          line('M2 17A25 11 0 0 0 52 17', '#c4ffff', 1.2);
          const arrows = 'M10 20L23 17M12 16L10 20 18 21M44 14L31 17M36 13L44 14 42 18' +
            'M17 10L25 15M25 11V15L18 15M37 24L29 19M29 23V19L36 19';
          line(arrows, '#78d6fb', 2.5, {transform: 'translate(.7 1)'});
          line(arrows, '#fff', 2.2);
          // Keep the face mark legible even in the small device palette.
          const mark = 'M19 45V30H28C36 30 36.8 38 30.3 39.2L36 45H31L26 39.6H22.6V45Z' +
            'M22.6 33V36.8H28C31.7 36.8 31.7 33 28 33Z';
          path(mark, '#498ccf', {transform: 'translate(.8 .8)', 'fill-rule': 'evenodd'});
          path(mark, '#fff', {'fill-rule': 'evenodd'});
          break;
        }
        path('M3 17H51V36A24 11 0 0 1 3 36Z', gradient(edge, side, true));
        path('M4 22Q16 34 40 29V44Q15 51 4 39Z', gradient(light, top), {opacity: .5});
        oval(27, 17, 24, 11, top);
        line('M3.5 17A23.5 11 0 0 0 50.5 17', light, 1.3);
        embossed('M6 17H22M16 14L22 17 16 20M48 17H32M38 14L32 17 38 20' +
          'M27 15V8M21 11L27 8 33 11M27 19V26M21 23L27 26 33 23', 2);
        break;
      }
    }
    return svg;
  };
})();
