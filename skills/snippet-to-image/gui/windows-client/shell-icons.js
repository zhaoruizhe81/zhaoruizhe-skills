"use strict";

// Local vector art. Only the fixed drawings below are parsed as SVG.
(() => {
  let serial = 0;
  function paint(parent, body, size, viewBox, cls) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', viewBox);
    svg.setAttribute('width', size);
    svg.setAttribute('height', size);
    svg.setAttribute('class', cls);
    svg.setAttribute('aria-hidden', 'true');
    const prefix = `sh${++serial}-`;
    svg.innerHTML = body.replaceAll('id="', `id="${prefix}`).replaceAll('url(#', `url(#${prefix}`);
    parent.append(svg);
    return svg;
  }

  function gradient(name, colors, attrs = 'x2="0" y2="1"', type = 'linearGradient') {
    const stops = colors.map((v,i) => {
      const [color, offset = i/(colors.length - 1), opacity = 1] = v.split(' ');
      return `<stop offset="${offset}" stop-color="${color}" stop-opacity="${opacity}"/>`;
    });
    return `<${type} id="${name}" ${attrs}>${stops.join('')}</${type}>`;
  }

  const lines = {
    search:'M16.5 16.5 22 22 M18.5 10.5a8 8 0 1 1-16 0 8 8 0 1 1 16 0',
    power:'M12 2v9M6.8 5.2a9 9 0 1 0 10.4 0',
    menu:'M2 5h20M2 12h20M2 19h20',
    access:'M14.3 4.2a2.3 2.3 0 1 1-4.6 0 2.3 2.3 0 0 1 4.6 0ZM2 7l8 2v5l-3 8m15-15-8 2v5l3 8',
    next:'M9 5l7 7-7 7', down:'M5 9l7 7 7-7', up:'M5 15l7-7 7 7',
    back:'M21 12H3m8-8-8 8 8 8', forward:'M3 12h18m-8-8 8 8-8 8',
    parent:'M12 21V3m-8 8 8-8 8 8', refresh:'M20 10a8.5 8.5 0 1 0-.4 6M20 4v6h-6',
    volume:'M2 9h4l5-5v16l-5-5H2ZM14 9q3 3 0 6m2-9q6 6 0 12m2.5-15q8 9 0 18',
    wifi:'M1 8q11-10 22 0M4 11.5q8-7.5 16 0M7 15q5-5 10 0M10 18.4q2-2.5 4 0l-2 2.2Z',
    lan:'M2 4h20v13H2ZM12 17v3m-5 0h10', notify:'M2 2h20v15h-4v5l-6-5H2Z',
    tasks:'M1 5v14m3 0V5h13v14Zm16-14h2v14h-2',
    user:'M18 8a6 6 0 1 1-12 0 6 6 0 1 1 12 0ZM2 22a10 8 0 0 1 20 0',
    options:'M10 2h4l.6 2.7 2.4 1.4 2.6-.8 2.1 3.5-2.1 1.9v2.6l2.1 1.9-2.1 3.5-2.6-.8-2.4 1.4L14 22h-4l-.6-2.7L7 17.9l-2.6.8-2.1-3.5 2.1-1.9v-2.6L2.3 8.8l2.1-3.5 2.6.8 2.4-1.4ZM15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0Z',
    doc:'M5 2h9l5 5v15H5ZM14 2v5h5', pic:'M2 4h20v16H2ZM2 17l6-6 5 5 3-3 6 6M17 8a1 1 0 1 1-2 0 1 1 0 1 1 2 0',
    check:'M3 12l6 6L21 5', add:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 7v10m-5-5h10',
    cut:'M6 2l10 14M18 2 8 16M9 18a3.3 3.3 0 1 1-6.6 0 3.3 3.3 0 1 1 6.6 0ZM21.5 18a3.3 3.3 0 1 1-6.6 0 3.3 3.3 0 1 1 6.6 0Z',
    copy:'M8 3h12v13H8ZM5 7H3v14h12v-2', paste:'M8 4H4v17h16V4h-4M8 2h8v4H8Z',
    rename:'M9 6H2v12h7m6 0h7V6h-7M10 2h4m-2 0v20m-2 0h4',
    share:'M4 9v11h15v-7M8 13q1-8 9-8V2l5 5-5 5V9q-6 0-9 4Z',
    delete:'M3 5h18M9 5V2h6v3M6 8l1 13h10l1-13m-8 1v8m4-8v8',
    sort:'M7 21V3M3 7l4-4 4 4m6-4v18m-4-4 4 4 4-4',
    list:'M3 5h3m4 0h11M3 12h3m4 0h11M3 19h3m4 0h11',
    panel:'M2 4h20v16H2Zm13 0v16m-9-12h5m-5 4h5m-5 4h5',
    more:'M4 12h.1m7.9 0h.1m7.9 0h.1',
  };

  const colors = {
    glass:['#91efff','#18bbfa','#0766c8'], metal:['#eff7fc','#cdd6df','#8c98a5'],
    sea:['#00bcf2','#0078d4','#073d93'], wave:['#2fe0eb','#00aea9','#75ef58'],
    gold:['#ffdd63','#ffc52d','#efaa1e'], amber:['#ffcc48','#ff9729'],
    slate:['#aeb8c1','#566776'], sky:['#75d2ff','#0874dc'],
    mint:['#12bc99','#027769'], coal:['#344150','#18212e'],
  };
  const windowMark = '<path fill="url(#sky)" d="M2 2h13v13H2zm15 0h13v13H17zM2 17h13v13H2zm15 0h13v13H17z"/>';
  const photo = '<rect x="1" y="3" width="30" height="26" rx="3" fill="url(#sky)"/><circle cx="22" cy="10" r="3.3" fill="#fff"/><path fill="#31488e" d="m10 29 11-13 10 9v1q0 3-3 3Z"/><path fill="#0751ab" d="m1 23 10-11 17 17H4q-3 0-3-3Z"/>';
  const folder = '<path fill="url(#amber)" d="M1 7q0-3 3-3h9l4 4h12q2 0 2 2v16H1Z"/><rect x="3" y="10" width="26" height="14" rx="1" fill="#fffce9"/><path fill="url(#gold)" d="M1 12h13l4-3h11q2 0 2 2v15q0 2-2 2H3q-2 0-2-2Z"/><path fill="#cb8009" opacity=".4" d="M2 27h28l-1 1H3Z"/>';
  const paper = '<path fill="white" stroke="#93a0af" stroke-width="1.3" d="M5 1h14l8 8v22H5Z"/><path fill="#e1e8ee" stroke="#93a0af" d="M19 1v8h8"/>';
  const pc = '<path fill="url(#metal)" stroke="#737983" stroke-width=".7" d="M13 22h6v5l5 1v1H8v-1l5-1Z"/><rect x="1" y="3" width="30" height="21" rx="1.5" fill="#394251"/><path fill="url(#glass)" d="M2.4 4.4h27.2v17H2.4Z"/><path fill="white" opacity=".18" d="M2.4 4.4H27L2.4 15Z"/><path stroke="#bec7cd" stroke-width="1.5" d="M1 23h30"/>';
  const disk = '<path fill="url(#metal)" stroke="#798593" stroke-width=".7" d="M5 10h22l4 11v6H1v-6Z"/><rect x="1" y="21" width="30" height="6" rx="1" fill="#57616e"/><rect x="3" y="23" width="5" height="2" rx="1" fill="#97ed58"/>';
  const office = (a,b,path) => `<rect x="9" y="2" width="22" height="28" rx="2" fill="${a}"/><path fill="#fff" opacity=".3" d="M9 3h21v7H9Z"/><path fill="#fff" opacity=".14" d="M9 10h22v7H9Z"/><path fill="#000" opacity=".17" d="M9 23h22v6H9Z"/><rect x="1" y="8" width="17" height="17" rx="2" fill="${b}"/><path d="${path}" stroke="white" stroke-width="2" fill="none"/>`;
  const icons = {
    pc, folder, disk, photos:photo, start11:windowMark,
    start10:'<path fill="currentColor" d="M1 5l12-1.7V15H1Zm14-2L31 1v14H15ZM1 17h12v11.7L1 27Zm14 0h16v14l-16-2Z"/>',
    taskview:'<rect x="8" y="3" width="23" height="20" rx="2" fill="url(#metal)"/><rect x="1" y="10" width="23" height="19" rx="2" fill="url(#coal)"/>',
    network:`<g transform="translate(11 0) scale(.67)">${pc}</g><g transform="translate(0 9) scale(.71)">${pc}</g><path stroke="#315877" stroke-width="1.4" fill="none" d="M15 27h10v-7"/>`,
    windowsDisk:disk + `<g transform="translate(2 1) scale(.46)">${windowMark}</g>`,
    shareDisk:disk + '<path stroke="#60829e" stroke-width="2" d="M16 26v4M3 30h26"/><rect x="12" y="27" width="8" height="5" rx="1" fill="url(#glass)"/>',
    folder10:'<path fill="#ffce59" stroke="#d6a13c" d="M3 3h11l3 3h12v22H3Z"/><path fill="#fff9ee" d="M5 7h22v12H5Z"/><path fill="url(#gold)" d="M3 10h26v18H3Z"/><path fill="#fff" opacity=".33" d="M4 11h24v16H4Z"/>',
    explorer:folder + '<path fill="#0056ae" d="M6 21h20v7H6Z"/><rect x="5" y="19" width="22" height="6" rx="2" fill="url(#sky)"/>',
    bin:'<path fill="#ecf8ff" fill-opacity=".8" stroke="#aab9c3" d="M3 5h26l-3 23q-10 5-20 0Z"/><ellipse cx="16" cy="5" rx="13" ry="3" fill="#bed0de" stroke="#edf6fc" stroke-width="2"/><path fill="#078cdf" d="m10 15 4-5h4l2 4 2-1-1 5-5-1 1-1-2-3-2 4Zm0 1 4 4h-2l2 3h-4l-2-4-1 1Zm7 4v2h4l-2-3 3-1 2 4-2 3h-5v2l-3-3Z"/>',
    edge:'<path fill="url(#sea)" d="M30 21A15 15 0 1 1 18 1c11 2 16 15 9 17-3 1-5 1-9 0 2-1 3-3 1-5-4-4-11 2-5 7 4 3 11 4 16 1Z"/><path fill="#054098" d="M30 21c-7 4-20 1-17-7-9 2-10 13 0 16 8 2 15-4 17-9Z"/><path fill="url(#wave)" d="M1 15C3-4 31-4 31 13q0 9-13 5c8-4-2-15-17-3Z"/>',
    browser:'<circle cx="16" cy="16" r="15" fill="url(#glass)"/><path stroke="white" stroke-width="1.6" fill="none" d="M2 16h28M5 8h22M5 24h22M16 2c-10 5-10 23 0 28 10-5 10-23 0-28Z"/>',
    settings:'<circle cx="16" cy="16" r="12" stroke="#647083" stroke-dasharray="5.1 4.32" stroke-width="7" fill="none"/><circle fill="url(#slate)" cx="16" cy="16" r="12"/><circle cx="16" cy="16" r="6.5" fill="url(#sea)" stroke="#e9f0fa" stroke-width="2"/>',
    terminal:'<rect x="1" y="3" width="30" height="26" rx="2.5" fill="url(#coal)"/><path fill="#8998aa" d="M1 5q0-2 2-2h26q2 0 2 2v3H1Z"/><path fill="none" stroke="white" stroke-width="2" d="m6 12 6 5-6 5m9 0h8"/>',
    store:'<path d="M10 10V7a6 6 0 0 1 12 0v3" fill="none" stroke="#075ead" stroke-width="2"/><rect x="2" y="8" width="28" height="23" rx="3" fill="url(#sea)"/><path fill="#f25022" d="M9 13h6.5v6H9Z"/><path fill="#7fbb00" d="M16.5 13H23v6h-6.5Z"/><path fill="#00afff" d="M9 20h6.5v6H9Z"/><path fill="#ffb900" d="M16.5 20H23v6h-6.5Z"/>',
    mail:'<path fill="#004b94" d="M1 11 16 2l15 9v17H1Z"/><path fill="url(#sky)" d="M4 9h24v17H4Z"/><path fill="#7ddeff" d="M1 11 16 20 31 11v17H1Z"/><path fill="url(#sea)" d="M1 28 31 11v17Z"/><path fill="#159df0" d="M1 11 31 28H1Z"/>',
    calendar:'<rect x="2" y="5" width="28" height="25" rx="3" fill="url(#sea)"/><path stroke="#243a5a" stroke-width="2.7" stroke-linecap="round" d="M9 3v5m7-5v5m7-5v5"/><path stroke="#fff" stroke-width="3.3" stroke-dasharray="3.3 2.4" d="M6 14h21M6 19h21M6 24h21"/>',
    notepad:'<rect x="5" y="2" width="23" height="29" rx="2" fill="url(#sea)"/><path fill="#baeffe" d="M5 8h22v20H5Z"/><path stroke="#185489" stroke-width="2" stroke-dasharray="2 2" d="M7 4h19"/><path stroke="#4091bb" stroke-width="1.4" d="M8 12h15M8 16h15M8 20h15M8 24h9"/>',
    calculator:'<rect x="5" y="1" width="22" height="30" rx="2" fill="url(#coal)"/><path fill="#a5dcf3" d="M8 4h16v6H8Z"/><path stroke="#b7c6d6" stroke-width="3.2" stroke-dasharray="3 1.45" d="M8 13h16M8 17.5h16M8 22h16M8 26.5h16"/><path stroke="#06aeff" stroke-width="3" d="M23 20v8"/>',
    clock:'<circle cx="16" cy="16" r="15" fill="url(#slate)"/><circle cx="16" cy="16" r="12" fill="white"/><path stroke="#1c314a" stroke-width="2" fill="none" d="m9 11 7 5 7-9"/><path stroke="#d63e32" stroke-width="1.5" d="M16 15v11"/>',
    paint:'<path fill="url(#glass)" d="M15 2C-2 4-2 26 11 29q7 2 5-5c-2-5 5-3 9-5C37 11 25 0 15 2Z"/><circle fill="#f34927" cx="8" cy="16" r="3"/><circle fill="#ffc920" cx="12" cy="9" r="3"/><circle fill="#87e126" cx="20" cy="8" r="3"/><path fill="#924216" d="M18 26 29 7q3-2 2 1L21 27Z"/><path fill="#f4a125" d="M21 23q5 8-8 8 4-2 4-5Z"/>',
    word:office('#117bd2','#114cac','m4 12 2.8 9 2.7-8.5 2.7 8.5 2.8-9'),
    excel:office('#12885e','#02663f','m6 12 7 9m0-9-7 9'),
    document:paper, text:paper + '<path stroke="#718599" stroke-width="1.4" d="M9 12h14M9 16h14M9 20h14M9 24h10"/>',
    pdf:paper + '<path stroke="#d72b24" stroke-width="2" fill="none" d="M11 26C16 22 20 9 15 10s3 16 8 12-17-2-12 4Z"/>',
    image:paper + `<g transform="translate(4 10) scale(.7)">${photo}</g>`,
    zip:folder + '<path stroke="#91621c" stroke-width="5" d="M18 9v12"/><path stroke="white" stroke-width="3" stroke-dasharray="1.8" d="M18 9v12"/><rect x="15" y="18" width="6" height="7" rx="1" fill="#eae9d3" stroke="#987645"/>',
    home:'<path fill="url(#amber)" d="M4 14 16 3l12 11v15H4Z"/><path d="M2 16 16 3l14 13" fill="none" stroke="#df4a21" stroke-width="4"/><path fill="#128ee5" d="M12 29V18h8v11Z"/>',
    star:'<path fill="url(#sky)" d="M16 1l4 11h11l-9 7 3 11-9-7-9 7 3-11-9-7h11Z"/>',
    cloud:'<path fill="url(#sea)" d="M8 26a7 7 0 0 1-1-14C11 2 25 4 26 15c7 1 7 11-1 11Z"/><path fill="#20affe" d="M4 21q0-9 12-4l13 6q-1 3-6 3H8Q4 26 4 21Z"/>',
    pin:'<path fill="currentColor" d="M17 3l12 12-3 1-7 6-1 6-6-6L2 30l8-11-6-6 6-1 6-6Z"/>',
    downloads:'<path fill="url(#mint)" d="M13 2h6v15l6-6 4 4-13 12L3 15l4-4 6 6ZM4 28h24v3H4Z"/>',
    music:'<circle cx="16" cy="16" r="15" fill="#eb7163"/><path fill="white" d="M13 7l12 2v6l-9-2v9a5 4 0 1 1-3-4Z"/>',
    video:'<rect x="1" y="4" width="30" height="24" rx="3" fill="#9460c9"/><path fill="white" d="m12 9 10 7-10 7Z"/><path stroke="white" stroke-width="2.5" stroke-dasharray="3 2" d="M4 7v18M28 7v18"/>',
    pasteColor:'<rect x="5" y="5" width="22" height="26" rx="2" fill="url(#gold)"/><path fill="url(#metal)" stroke="#7d8b97" d="M10 9V4h3a3 3 0 0 1 6 0h3v5Z"/><path fill="white" stroke="#9ca4ad" d="M14 14h15v17H14Z"/>',
    close:'<path stroke="#d73d31" stroke-width="5" d="M5 6l22 21M27 6 5 27"/>',
  };

  function icon(parent, kind, size = 16) {
    if (Object.hasOwn(lines, kind)) {
      const stroke = kind === 'more' ? 3 : 1.6;
      return paint(parent, `<path d="${lines[kind]}" stroke="currentColor" stroke-width="${stroke}" stroke-linejoin="round" stroke-linecap="round" fill="none"/>`, size, '0 0 24 24', 'sh-icon');
    }
    const art = Object.hasOwn(icons, kind) ? icons[kind] : paper;
    let defs = '';
    for (const [name, stops] of Object.entries(colors)) {
      if (art.includes(`url(#${name})`)) defs += gradient(name, stops, 'x2=".26" y2="1"');
    }
    return paint(parent, `<defs>${defs}</defs>${art}`, size, '0 0 32 32', 'sh-icon');
  }

  function lightWindow() {
    const defs = gradient('rays', ['#44d6ff 0 0','#6eeeff .78 .26','#e4fcff 1 .8'], 'x2="1" y2="0"') +
      gradient('glass', ['#f6ffff','#ccf9ff .26','#80e3ff .81','#cbf8ff'], 'x2=".95" y2=".35"') +
      gradient('glint', ['#ffffff','#bdffff .42 .44','#45dbff 1 0'], 'cx=".5" cy=".5" r=".5"', 'radialGradient') +
      '<filter id="haze" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="15"/></filter>';
    const panes = 'M859 257 946 245V356L859 357ZM952 244 1071 227V355L952 356ZM859 363 946 364V474L859 462ZM952 364 1071 365V492L952 475Z';
    const beam = 'M-5 -15 859 257V357L-5 348ZM-5 372 859 363V462L-5 735ZM32 -15 946 245V356L32 347ZM32 370 946 364V474L32 735Z';
    return `<defs>${defs}</defs>
      <path d="${beam}" fill="url(#rays)" opacity=".44" filter="url(#haze)"/>
      <path d="${beam}" fill="url(#rays)" opacity=".26"/>
      <path d="M859 257 0 -10 0 77ZM859 462 0 734 0 640ZM946 474 0 767 0 900ZM946 245 0 -30 0 -174Z" fill="url(#rays)" opacity=".39"/>
      <path d="M859 257 12 -6M859 462 12 730M946 245 94 0M946 474 121 727M859 357 144 351M859 363 144 369" fill="none" stroke="url(#rays)" stroke-width="1.2" opacity=".8"/>
      <ellipse cx="876" cy="346" rx="346" ry="363" fill="url(#glint)" opacity=".4"/>
      <path d="${panes}" fill="#b9ffff" filter="url(#haze)" opacity=".82"/>
      <path d="${panes}" fill="url(#glass)" stroke="#edffff" stroke-width="1.5"/>
      <path d="M859 357V257L946 245M952 356V244L1071 227M859 462V363H946M952 475V364L1071 365" stroke="#fff" stroke-width="2" fill="none"/>
      <ellipse cx="857" cy="258" rx="180" ry="2.2" fill="url(#glint)" transform="rotate(-8 857 258)"/>
      <ellipse cx="859" cy="462" rx="140" ry="2" fill="url(#glint)" transform="rotate(8 859 462)"/>`;
  }

  function bloom() {
    const radial = (id, cx, cy, shades) => gradient(id, shades, `cx="${cx}" cy="${cy}" r=".8"`, 'radialGradient');
    const defs = radial('deep','.41','.6',['#02061b','#031040 .46','#043bb2 .74','#338fff']) +
      radial('petal','.68','.65',['#000524','#020f7b .33','#0041e9 .52','#086dff .67','#39aaff .79','#72d8ff']) +
      radial('cup','.77','.75',['#000839','#00178b .32','#0054f8 .56','#1588fe .8','#55c8ff']) +
      radial('inner','.33','.55',['#020633','#011796 .4','#0058ee .62','#1695ff .8','#67d4ff']) +
      radial('curl','.22','.22',['#64d3ff','#128fff .34','#0245e8 .58','#001680 .78','#030729']) +
      radial('twist','.81','.53',['#00031c','#00084d .35','#003bca .55','#1387ff .69','#72dfff .77','#003ea5']) +
      radial('roll','.93','.43',['#030832','#0025a5 .38','#0057ee .75','#42bbff']) +
      radial('right','.36','.74',['#000214','#00104c .44','#062c8f .67','#1163e2']) +
      radial('fold','.43','.9',['#000316','#020d3b .4','#0027ab .61','#087aff .86','#5bd3ff']) +
      gradient('crest',['#69d2ff','#0b6bff .18','#0032bd .4','#000e48 .69','#00051c'], 'x2=".74" y2=".68"') +
      gradient('satin',['#4ec8ff','#0d81ff .22','#0242dc .39','#001983 .57','#020833 .75','#000414'], 'x2=".39" y2="1"') +
      gradient('edge',['#b2f5ff 0 .72','#5cd8ff .39 .5','#4ca2ff .7 .32','#14379c 1 .09'], 'x2=".62" y2=".84"') +
      gradient('lip',['#3faeff','#0055e1 .11','#041466 .25','#000930 .45','#0737bb .73','#0d7bff .92','#00074c'], 'x2=".24" y2="1"') +
      gradient('silk',['#2e96ff','#0335b8 .28','#000626 .47','#000a37 .58','#003bbb .83','#208bfa'], 'x2=".93" y2=".25"');
    const pieces = [];
    function layer(fill, path, rim = true) {
      const stroke = rim ? ' stroke="url(#edge)" stroke-width="1.35"' : '';
      pieces.push(`<path fill="url(#${fill})" d="${path}"${stroke}/>`);
    }
    // The back of the roll and its smaller, right-facing fan.
    layer('deep','M147 498C170 380 244 225 370 178L636 360C733 315 780 348 815 383 890 457 828 537 763 573L715 659H231Z',false);
    layer('right','M463 563C630 465 705 279 809 376 881 444 822 546 739 582L679 663H461Z');
    layer('right','M488 557C592 519 737 305 810 376 885 452 825 547 730 580 822 476 693 373 488 557Z');
    layer('fold','M474 552C591 540 679 338 787 455 739 422 701 424 634 473 577 516 517 564 474 552Z');
    layer('right','M463 543C559 568 686 369 793 463 849 512 762 557 710 609L673 656H456Z');
    layer('fold','M460 543C549 600 680 374 793 463 722 409 551 579 460 543Z');
    layer('lip','M487 548C566 590 682 389 740 466 779 517 735 534 722 566L647 647H472Z');
    layer('silk','M436 495C523 675 665 474 756 523 810 551 652 594 683 662H451Z');
    layer('lip','M437 494C506 661 690 459 756 523 714 501 656 579 682 647H449Z');
    layer('silk','M424 466C483 647 634 594 682 575 714 563 669 615 666 651H427Z');
    // Each smaller crown covers part of the preceding one, leaving a curved highlight.
    layer('petal','M146 377C185 252 227 234 337 186 478 124 518 36 627 96 809 196 672 447 460 526L287 534Z');
    layer('petal','M173 302C252 215 344 204 467 126 603 40 713 122 711 241 708 386 558 476 452 505L316 461Z');
    layer('petal','M187 292C260 225 382 192 482 136 616 60 718 151 701 252 683 360 559 460 450 490L265 435Z');
    layer('petal','M182 289C305 252 416 154 534 127 684 93 744 223 648 342 596 406 485 454 446 480L209 353Z');
    layer('petal','M183 281C267 252 352 215 467 159 596 97 700 141 658 252 627 338 486 405 443 480L206 372Z');
    layer('curl','M447 475C489 396 616 349 658 252 600 358 494 368 447 475Z');
    layer('inner','M177 291C200 240 257 296 389 206 518 119 671 124 595 264 560 330 466 388 438 466L238 388Z');
    layer('curl','M439 466C466 361 596 299 612 211 631 344 465 364 439 466Z');
    layer('inner','M178 287C216 259 282 318 405 215 524 114 640 179 554 302 516 356 456 391 431 482L214 408Z');
    layer('curl','M431 482C452 386 578 310 582 218 636 343 466 351 431 482Z');
    layer('inner','M141 373C187 309 313 287 389 265 498 231 600 204 504 352 472 402 438 435 429 497L183 451Z');
    layer('curl','M425 486C430 415 537 320 537 271 579 361 459 380 425 486Z');
    // The left curl turns towards the viewer, crossing the fan at its throat.
    layer('satin','M173 288C187 349 324 268 400 292 524 330 409 441 420 509L247 438C223 390 180 309 173 288Z');
    layer('cup','M139 376C189 410 289 299 381 312 464 323 427 410 416 501L210 478C165 435 154 399 139 376Z');
    layer('satin','M139 374C208 423 326 264 404 342 454 393 375 465 441 650H263C231 490 182 482 139 374Z');
    layer('inner','M428 441C454 605 665 401 769 480 672 420 559 621 439 549Z');
    layer('curl','M430 450C449 609 649 504 743 519 662 496 583 623 442 542Z');
    layer('silk','M438 412C363 569 538 599 682 576 572 627 482 561 435 651H339Z');
    layer('crest','M425 434C371 588 567 649 667 594 622 631 517 645 466 669H320Z');
    layer('cup','M416 415C354 475 430 598 551 631L576 650H190C170 585 63 544 141 463 215 387 350 335 416 415Z');
    layer('satin','M419 413C376 507 433 602 514 650H345C322 547 319 439 419 413Z');
    layer('roll','M425 414C345 480 404 604 443 661H238C208 578 56 525 195 432 255 391 370 348 425 414Z');
    layer('satin','M421 412C346 433 351 534 407 655H360C344 572 289 449 421 412Z');
    layer('roll','M420 412C298 423 337 552 364 660H287C248 585 112 506 242 431 310 392 373 383 420 412Z');
    layer('twist','M536 275C492 356 329 417 466 633L523 656C363 463 502 384 536 275Z');
    layer('curl','M563 295C495 401 333 475 537 620 396 504 487 428 563 295Z');
    layer('satin','M560 329C435 470 380 600 692 576 455 609 389 515 560 329Z');
    return `<defs>${defs}</defs>${pieces.join('')}`;
  }

  function wallpaper(parent, modern) {
    const art = modern ? bloom() : lightWindow();
    const svg = paint(parent, art, '100%', modern ? '0 0 960 640' : '0 0 1280 720', 'sh-wallpaper');
    svg.setAttribute('preserveAspectRatio', modern ? 'xMidYMax meet' : 'xMaxYMid slice');
  }

  window.clientShellArt = {icon, wallpaper};
})();
