"use strict";

// These paths are local artwork. Only internal icon keys reach the drawing code.
(() => {
  const strokes = {
    menu:'M3 5h18M3 12h18M3 19h18',
    processes:'M3 3h8v8H3zM13 3h8v8h-8zM3 13h8v8H3z',
    performance:'M6 2.5h12q3.5 0 3.5 3.5v12q0 3.5-3.5 3.5H6q-3.5 0-3.5-3.5V6Q2.5 2.5 6 2.5ZM5 12h3l2-5 4 10 2-5h3',
    history:'M2 3v6h6M2.5 9a10 10 0 1 1 0 6M12 6v6l4 2',
    startup:'M1 12a12 12 0 0 1 22 0M4 8l2 2m6-6v3m8 1-2 2M10 16l8-10-4 12a2.3 2.3 0 1 1-4-2Z',
    users:'M13 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0Zm3-3a3.5 3.5 0 1 1 0 7M2 16q0-2 2-2h10q2 0 2 2c0 7-14 7-14 0Zm16-2h2q3 0 2 3-1 3-5 3',
    details:'M3 5h1m-1 7h1m-1 7h1M8 5h13M8 12h13M8 19h13',
    services:'M4 7h4V5a3 3 0 1 1 6 0v2h6v4a3 3 0 1 0 0 6v4H4v-5a3 3 0 1 1 0-6Z',
    settings:'M10 2h4l1 3 2 1 3-.4 2 3.4-2 2v2l2 2-2 3.4-3-.4-2 1-1 3h-4l-1-3-2-1-3 .4L2 15l2-2v-2L2 9l2-3.4L7 6l2-1ZM16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0Z',
    run:'M10 20H4q-2 0-2-2V5q0-2 2-2h13q2 0 2 2v4M2 8h17M9 3v5m13 8a6 6 0 1 1-12 0 6 6 0 1 1 12 0Zm-6-3v6m-3-3h6',
    stop:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM5 19 19 5',
    leaf:'M10 14Q0 14 2 3q9-1 11 5M10 20 6 9m4 12 8-9m-7 6Q8 6 22 7q1 15-11 11Z',
    more:'M4 12h.3m7.7 0h.3m7.7 0h.3', check:'m3 12 6 6L21 5',
    search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0ZM15 15l6 6',
    back:'M21 12H3m8-8-8 8 8 8',forward:'M3 12h18M13 4l8 8-8 8',up:'M12 21V3m-8 8 8-8 8 8',
    reload:'M21 4v6h-6m6-1a9 9 0 1 0 0 6',down:'m4 8 8 8 8-8',expand:'m4 16 8-8 8 8',next:'m8 4 8 8-8 8',
    home:'M2 11 12 2l10 9M5 9v12h5v-7h4v7h5V9', display:'M2 3h20v14H2ZM8 21h8m-4-4v4',
    sound:'M2 9h5l5-5v16l-5-5H2ZM16 8q4 4 0 8m3-11q7 7 0 14',
    alerts:'M2 3h20v14h-6l-4 5-4-5H2Z',focus:'M10 3a9 9 0 1 0 11 11A9 9 0 0 1 10 3Z',
    power:'M12 2v10m-4-8a9 9 0 1 0 8 0',storage:'M2 9h20v6H2Zm16 3h1',
    tablet:'M3 2h13v17H3ZM8 16h3M20 7v15H7', multiple:'M2 3h13v15H2ZM15 6h7v15H7v-3M6 3v15',
    project:'M2 19a3 3 0 0 1 3 3m-3-7a7 7 0 0 1 7 7M2 11a11 11 0 0 1 11 11M2 7V3h20v16h-5',
    desktop:'M2 4h20v14H2Zm5 17h10M6 11h12m-9-3-3 3 3 3m6-6 3 3-3 3',
    info:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM12 10v7m0-11v.75',
    status:'M2 3h13v12H2ZM6 19h4m-2-4v4m14-3a6 6 0 1 1-12 0 6 6 0 1 1 12 0Zm-12 0h12m-6-6q-5 6 0 12 5-6 0-12Z',
    wifi:'M1 7q11-10 22 0M4 11q8-8 16 0M7 15q5-5 10 0m-6 4q1-1 2 0l-1 1Z',
    ethernet:'M6 18H2V6h4m12 0h4v12h-4M5 15h3m2-3h3m2-3h3',
    dial:'M5 2h4v6H5Zm10 0h4v6h-4ZM5 15h4v6H5Zm10 0h4v6h-4ZM5 10h14v3H5Z',
    vpn:'M12 2 3 5q0 13 9 17 9-4 9-17Z', plane:'m2 11 8-4 1-5h2l1 5 8 4v3l-8-2v6l2 2v2l-4-1-4 1v-2l2-2v-6l-8 2Z',
    hotspot:'M6 6q-6 6 0 12M3 3q-8 9 0 18M18 6q6 6 0 12m3-15q8 9 0 18M14 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z',
    proxy:'M2 4h7v7H2Zm13 9h7v7h-7Zm-6-6h9v6m-3 4H6v-6',
    avatar:'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM4 21a8 7 0 1 1 16 0'
  };

  const screen = '<path fill="#747d85" d="M12 22h8v6h5v2H7v-2h5Z"/><rect x="1" y="4" width="30" height="21" rx="1.5" fill="#3e5363"/><path fill="url(#ocean)" d="M2.5 5.5h27v17h-27Z"/><path fill="#fff" opacity=".18" d="M3 6h25L3 18Z"/>';
  const earth = '<circle cx="16" cy="16" r="15" fill="url(#ocean)"/><path fill="#fff" opacity=".9" d="m3 9 4-5 6-2-2 3 4 3-6 4 1 6-5-4Zm9 9 3-3 6 4-5 9-2-6ZM23 4l6 6-3 2 2 5-6 6-3-8 2-3-4-2Z"/>';
  const clock = '<circle cx="16" cy="16" r="14" fill="url(#silver)" stroke="#8a969b" stroke-width="2"/><path fill="none" stroke="#46515c" stroke-width="2" d="M16 6v10h7"/>';
  const windowBox = '<rect x="1" y="4" width="30" height="24" rx="1" fill="white" stroke="#939ca7"/><path fill="url(#ocean)" d="M10 7h14v18H10Z"/><path stroke="#aeb7c0" stroke-width="4" stroke-dasharray="1.5 1.5" d="M6 7v18m22-18v18"/>';
  const disc = '<circle cx="16" cy="16" r="15" fill="url(#silver)" stroke="#969da8"/><path fill="#fff" opacity=".6" d="m16 16 6-14 6 5-12 9-6 14-6-5Z"/><circle cx="16" cy="16" r="4" fill="#eee" stroke="#9ba1a8"/>';
  const box = '<path fill="#606b71" d="M2 13h28v13H2Z"/><path fill="url(#silver)" d="M2 13 8 5h16l6 8Z"/><path fill="#23292f" d="M5 17h22v6H5Z"/><path fill="#72de57" d="M24 19h2v2h-2Z"/>';
  const checked = '<rect x="1" y="4" width="30" height="23" rx="2" fill="white" stroke="#657b8e"/><path stroke="#2684c1" stroke-width="3" fill="none" d="m7 15 6 6L25 9"/>';
  const folder = '<path fill="#eea730" d="M3 4h12l3 3h11v18H3Z"/><path fill="#fff9e3" d="M5 9h23v15H5Z"/><path fill="url(#gold)" d="M2 12h28l-2 15H3Z"/>';
  const figure = '<circle fill="url(#mint)" cx="16" cy="8" r="7"/><path fill="url(#mint)" d="M6 17h20q6 0 3 7c-3 9-23 9-26 0q-3-7 3-7Z"/>';
  const shield = '<path fill="url(#ocean)" d="M3 6q8 0 13-5 5 5 13 5 0 18-13 25Q3 24 3 6Z"/>';
  const badge = (drawing,x=15,y=15,k=.53) => `<g transform="translate(${x} ${y}) scale(${k})">${drawing}</g>`;
  const refresh = '<circle cx="16" cy="16" r="15" fill="#54b936"/><path d="M5 13q11-14 20 1m0-6v6h-6m7 5q-11 14-20 0m0 6v-6h6" fill="none" stroke="#fffba8" stroke-width="2.6"/>';
  const glyphs = {
    windows:'<path fill="currentColor" d="M2 2h13v13H2Zm15 0h13v13H17ZM2 17h13v13H2Zm15 0h13v13H17Z"/>',
    panel:'<path fill="url(#ocean)" d="M1 5h30v22H1Z"/><path stroke="white" stroke-width="2" d="M5 12h7m-7 4h9m-9 4h16"/>'+badge(disc,15,3,.5),
    task:'<path fill="white" stroke="#9299a4" d="M1 5h30v22H1Z"/><path fill="#a8defb" stroke="#328dd1" d="M2 23h4l3-12 5 10 3-4 5 4 2-8 3 10h3v3H2Z"/>',
    terminal:'<rect x="1" y="4" width="30" height="24" rx="3" fill="#212326"/><path fill="none" stroke="white" stroke-width="2" d="m6 10 6 6-6 6m9 0h9"/>',
    notes:'<path stroke="#396e9d" fill="#eefaff" d="M5 3h22v27H5Z"/><path fill="#278ee1" d="M5 3h22v6H5Z"/><path stroke="#6d8b9d" d="M9 13h14M9 17h14M9 21h14M9 25h9"/>',
    cloud:'<path fill="url(#ocean)" d="M6 25a6 6 0 0 1-1-12Q12-2 24 10a8 8 0 0 1 1 15Z"/><path fill="#4cc8fc" d="M5 13q8 1 20 12H6q-6 0-5-6Z"/>',
    browser:'<circle cx="16" cy="16" r="15" fill="url(#ocean)"/><path fill="#0cbe96" d="M1 17C3-4 30-3 31 13q0 10-12 6 9-9-5-10Q5 9 1 17Z"/><path fill="#fff" d="M30 19Q15 27 12 16q0-5 6-6-6 5 3 9Z"/>',
    folder,screen,windowBox,shield,figure,clock,box,earth,refresh,
    security:badge(shield,0,0,.9)+'<circle cx="22" cy="22" r="9" fill="url(#mint)"/><path fill="#78f6e4" d="M22 13a9 9 0 0 0-9 9h9Z"/>',
    net:badge(screen,3,1,.91)+badge(earth,0,0,.53)+'<path fill="#4eb851" d="M8 23h20v4H8Z"/>',
    printer:'<path fill="url(#silver)" stroke="#858d93" d="M7 3h18v11H7Z"/><path fill="#343a3d" d="M1 11 6 6h20l5 5v13H1Z"/><path fill="url(#silver)" d="M1 11h30v9H1Z"/><path fill="#242c2f" d="M5 14h22v9H5Z"/><path fill="#fff" stroke="#979eab" d="M7 18h18l2 9H5Z"/><path fill="#5ac2c5" d="M8 7h16v2H8Z"/>'+badge('<rect x="2" y="3" width="29" height="25" fill="#464849"/><circle cx="16" cy="16" r="10" fill="#252733" stroke="#a4a9ab" stroke-width="2"/><circle cx="14" cy="14" r="4" fill="#818594"/>'),
    programs:badge(windowBox,0,0,.89)+badge(disc,14,14,.56),
    appearance:badge(screen,0,1,.9)+'<path fill="#fff" stroke="#a3a5a8" d="M15 2h16v12H15Z"/><path fill="#bd56ba" d="M16 3h5v5h-5Z"/><path fill="#ed8921" d="M21 3h9v5h-9Z"/><path fill="#68bb4a" d="M16 8h7v5h-7Z"/><path fill="#0276b6" d="M23 8h7v5h-7Z"/>',
    region:earth+badge(clock,0,11,.66),
    access:'<circle cx="16" cy="16" r="15" fill="url(#ocean)"/><circle fill="white" cx="16" cy="8" r="3"/><path stroke="white" fill="none" stroke-linecap="round" stroke-width="3.4" d="m7 11 9 4 9-4m-9 3v5m-4 7 4-8 4 8"/>',
    system:screen+badge(checked,16,0,.5),defaultApp:windowBox+badge(checked),folderOptions:folder+badge(checked,14,2,.55),
    calendar:'<path fill="#bce6f6" stroke="#6d8fa3" d="M1 9h23v21H1Z"/><path stroke="#fff" stroke-width="16" stroke-dasharray="1 3" d="M4 21h17"/><path fill="#129ac2" d="M1 9h23v4H1Z"/>'+badge(clock,12,0,.61),
    firewall:badge(earth,11,0,.65)+'<path fill="#b55635" stroke="#8c3f27" d="M1 10h21v20H1Z"/><path stroke="#ffd7aa" d="M1 15h21M1 20h21M1 25h21M6 10v5m10-5v5m-5 0v5m-5 0v5m10-5v5m-5 0v5"/>',
    mouse:'<path fill="url(#silver)" stroke="#6e7d8c" d="M3 25C-6 19 16 3 24 6s10 14-5 18q-9 4-16 1Z"/><path fill="#535c6b" d="M3 21Q13 7 21 10q3 4-9 10Z"/><path stroke="#f5faff" d="M8 20 20 11"/>',
    keyboard:'<path fill="url(#silver)" stroke="#747e84" d="m1 16 8-7 22 7-7 7Z"/><path stroke="#6a7880" stroke-width="5" stroke-dasharray="1 1" d="m7 13 19 6"/><path stroke="#69757e" d="m10 17 8 2"/>',
    speaker:'<path fill="url(#silver)" stroke="#526276" d="M2 11h6L19 3v26L8 21H2Z"/><path fill="none" stroke="#389ed1" stroke-width="2" d="M22 10q6 6 0 12m4-16q9 10 0 20"/>',
    battery:'<rect x="4" y="5" width="17" height="24" rx="2" fill="url(#mint)" stroke="#54876a"/><path fill="#88929c" d="M8 1h9v4H8Z"/><path fill="#ffdb42" stroke="#b68618" d="M21 6h9l-8 10h6L14 31l4-11h-5Z"/>',
    stack:badge(box,0,11,.9)+badge(box,0,4,.9)+badge(box,0,-3,.9),
    autoplay:windowBox+badge('<circle cx="16" cy="16" r="14" fill="#459a27"/><path fill="white" d="M11 7 25 16 11 25Z"/>',17,17,.46),
    bitlocker:box+badge('<path fill="none" stroke="#686a75" stroke-width="4" d="M9 17V9a7 7 0 1 1 14 0v8Z"/><rect x="5" y="12" width="22" height="18" rx="2" fill="url(#gold)" stroke="#a7702d"/><path stroke="#65491c" stroke-width="3" d="M16 17v8"/>',9,0,.72),
    indexing:box+'<circle cx="17" cy="11" r="8" fill="#ddf2fcd9" stroke="#9eaab1" stroke-width="2"/><path stroke="#454856" stroke-width="4" d="m11 17-9 10"/>',
    flag:'<path stroke="#5d6c7a" stroke-width="2" d="M3 5 12 31"/><path fill="url(#ocean)" d="M3 6Q11 1 17 5T27 2l3 12q-6 6-12 3T7 19Z"/>',
    mic:'<rect x="10" y="1" width="12" height="19" rx="6" fill="url(#silver)" stroke="#767e84"/><path stroke="#7b858b" stroke-width="2" fill="none" d="M6 12v2a10 10 0 1 0 20 0v-2M16 24v6m-6 0h12"/><path stroke="#899098" stroke-width="5" stroke-dasharray="1 2" d="M16 4v12"/>',
    phone:'<path fill="url(#silver)" stroke="#616c7c" d="M2 22 12 4l18 3-5 20Z"/><path stroke="#7a8592" stroke-width="8" stroke-dasharray="2 2" d="m17 11 7 1m-9 8 7 1"/><path stroke="#627b94" stroke-linecap="round" stroke-width="5" d="M13 6 5 21"/>',
    taskbar:'<path fill="white" stroke="#adb7be" d="M9 1h14v25H9Z"/><path stroke="#268dcc" stroke-width="5" stroke-dasharray="3 4" d="M13 4v19"/><path stroke="#a1aab6" stroke-width="4" stroke-dasharray="1 6" d="M19 5v19"/><path fill="#393e48" d="M2 26h28v4H2Z"/>',
    device:badge(box,2,0,.9)+badge(box,0,12,.8)+'<path stroke="#17855a" stroke-width="3" d="M13 11h4"/>',
    troubleshoot:windowBox+badge(screen),mobility:checked+badge(screen,12,12,.62),
    share:badge(screen,2,0,.55)+badge(screen,14,5,.55)+badge(screen,0,13,.55),
    backup:box+badge(refresh,9,0,.61),fileHistory:folder+badge(clock),recovery:screen+badge(refresh,0,15),
    internet:earth+badge(windowBox),remote:screen+badge(refresh),work:folder+badge(box),
    fonts:folder+'<path fill="#2879ab" fill-rule="evenodd" d="M12 30 19 13h4l8 17h-5l-1-4h-8l-1 4Zm7-8h4l-2-6Z"/>',
    home11:'<path fill="url(#silver)" d="M5 13h22v17H5Z"/><path fill="#925934" d="M12 20h8v10h-8Z"/><path fill="#e89d64" d="M1 14 16 1l15 13-3 4L16 8 4 18Z"/>',
    bluetooth:'<rect x="6" y="1" width="20" height="30" rx="10" fill="url(#ocean)"/><path fill="none" stroke="white" stroke-width="1.8" d="m11 11 10 10-5 5V6l5 5-10 10"/>',
    wifi11:'<path fill="url(#ocean)" d="M0 11Q16-2 32 11L16 28Z"/><path fill="#0c7fac" d="M5 16q11-9 22 0L16 28Z"/><path fill="#134c77" d="M10 22q6-6 12 0l-6 6Z"/>',
    brush:'<path fill="url(#silver)" d="M6 22 24 2q6-4 4 3L12 26Z"/><path fill="#a85918" d="M4 25q5-12 10-3-3 10-13 7Z"/><path fill="#f7b844" d="m7 20 5-4 5 4-4 5Z"/>',
    apps:'<path fill="url(#silver)" d="M2 3h13v13H2ZM2 18h13v12H2Zm15 0h13v12H17Z"/><path fill="url(#ocean)" d="m24 0 8 8-8 8-8-8Z"/>',
    gaming:'<path fill="url(#silver)" stroke="#95a3b1" d="M2 18Q2 5 10 8h12q7-2 8 10 1 10-8 3H10q-9 7-8-3Z"/><path stroke="#364654" stroke-width="2.4" d="M6 15h7m-3.5-3.5v7m11-3h2m2-3h2"/>'
  };
  const colors = {ocean:['#58d9ec','#0064b6'],mint:['#36d6be','#008d83'],silver:['#fff','#919eaa'],gold:['#fff19a','#efb438']};
  let serial = 0;
  window.clientSystemIcon = (host, key, size=16) => {
    if (!strokes[key] && !glyphs[key]) return wi(host,key,size);
    const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
    svg.setAttribute('width',size);
    svg.setAttribute('height',size);
    svg.setAttribute('viewBox',strokes[key] ? '0 0 24 24' : '0 0 32 32');
    svg.setAttribute('aria-hidden','true');
    svg.dataset.icon = key;
    if (strokes[key]) {
      svg.innerHTML = `<path d="${strokes[key]}" stroke="currentColor" fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width="${key === 'more' ? 3.5 : 1.45}"/>`;
    } else {
      let drawing = glyphs[key], defs = '';
      for (const [name,[start,end]] of Object.entries(colors)) {
        if (!drawing.includes(`url(#${name})`)) continue;
        const id = `wc-sys-${++serial}`;
        defs += `<linearGradient id="${id}" x2=".25" y2="1"><stop stop-color="${start}"/><stop stop-color="${end}" offset="1"/></linearGradient>`;
        drawing = drawing.replaceAll(`url(#${name})`,`url(#${id})`);
      }
      svg.innerHTML = `<defs>${defs}</defs>${drawing}`;
    }
    host.append(svg);
    return svg;
  };
})();
