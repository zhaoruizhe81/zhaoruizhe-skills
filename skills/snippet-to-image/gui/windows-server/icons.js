"use strict";

// Every fragment here is a local drawing. Snapshot strings never enter SVG markup.
(() => {
  const metal = '<path fill="url(#metal)" stroke="#627587" d="M7 1h17v29H7z"/><path fill="#36404b" d="M9 4h13v3H9zm0 5h13v3H9z"/><path stroke="#fff" d="M10 15h11m-11 3h11m-11 3h11"/><circle fill="#42c500" cx="19" cy="26" r="2"/>';
  const globe = '<circle fill="url(#sea)" stroke="#335d88" cx="16" cy="16" r="14.5"/><path fill="#74b92d" stroke="#458e25" stroke-width=".6" d="M4 9l6-5 7-2-3 4-3 1 1 4-4 2 2 3-3-2-2-1zm6 8 4-2 6 4-3 4-1 4-3 1 1-5-3-2zM25 5l3 5-3 2-2-2-3 3 5 1 4 4-6 6-3-7-4-3 3-7z"/><ellipse fill="white" opacity=".35" cx="12" cy="7" rx="7" ry="3"/>';
  const folder = '<path fill="#e8ad37" stroke="#cc8b20" d="M1 6h13l3 3h13v17H1Z"/><path fill="#fff" stroke="#afaa92" d="M3 10h25v14H3Z"/><path fill="url(#gold)" stroke="#d39b3b" d="M1 12h30l-2 15H2Z"/>';
  const person = '<path fill="url(#blue)" stroke="#366599" d="M4 29v-6q1-7 12-7t12 7v6Z"/><path fill="white" d="M12 17h8l-4 9Z"/><ellipse cx="16" cy="10" rx="7" ry="8" fill="#ffd593" stroke="#a57140"/><path fill="#855032" d="M9 10Q7 1 16 1T23 10L18 6 13 7Z"/>';
  const page = '<path fill="#fff" stroke="#7e8d9e" d="M5 1h15l7 7v22H5Z"/><path d="M20 1v7h7M9 12h14M9 16h14M9 20h14M9 24h9" stroke="#719aba" fill="none"/>';
  const monitor = '<path fill="#c0cad4" stroke="#627482" d="M4 3h24v19H4ZM13 22h6v5h5v2H8v-2h5Z"/><path fill="url(#blue)" d="M6 5h20v15H6Z"/><path fill="white" opacity=".35" d="M6 5h20L6 14Z"/>';
  const badge = path => `<g transform="translate(15,15) scale(.53)">${path}</g>`;
  const pencil = '<path fill="url(#gold)" stroke="#925d26" d="M9 22 25 6l4 4-16 16-7 3z"/><path fill="#454545" d="m6 29 2-4 2 2Z"/><path stroke="#aa4545" stroke-width="2" d="m26 6 3 3"/>';
  const cog = '<circle cx="16" cy="16" r="10" stroke="#5a7181" stroke-width="8" stroke-dasharray="3.93 3.93" fill="none"/><circle cx="16" cy="16" r="9" stroke="#516779" fill="url(#metal)"/><circle cx="16" cy="16" r="4" fill="white" stroke="#455563"/>';
  const symbols = {
    server:metal, globe, folder, user:person, computer:monitor, document:page,
    network:monitor + badge(globe), site:globe + badge(metal), dns:metal + badge(globe),
    dhcp:metal + badge(monitor), ad:folder + badge(person), gpo:folder + badge(page),
    headers:page + '<path fill="#448fcc" d="M7 4h12v5H7z"/>' + badge(globe),
    mime:page + '<path fill="#f1ca48" stroke="#bd8923" d="M2 9h15v12H2z"/><path fill="#468c36" d="M3 20l5-6 3 3 2-2 4 5Z"/><path stroke="#255884" stroke-width="2" fill="none" d="M24 26V14l7-2v4l-7 2"/><ellipse cx="21" cy="26" rx="4" ry="3" fill="#255884"/>',
    modules:cog + badge(cog), config:page + badge(cog), log:page + pencil,
    compression:folder + '<path stroke="#846b43" stroke-width="5" d="M12 12v15"/><path stroke="#ebe8d4" stroke-width="4" stroke-dasharray="2 2" d="M12 12v15"/><rect x="9" y="18" width="6" height="6" rx="1" fill="#d3c9ac" stroke="#756550"/>',
    cache:metal + '<path fill="#ffd239" stroke="#b97705" d="M22 8h8l-7 10h6l-14 13 5-10h-6z"/>',
    stop:'<rect x="5" y="5" width="22" height="22" fill="#bc2826" stroke="#922626"/>',
    start:'<path d="M7 3 28 16 7 29Z" fill="#399242" stroke="#1e7127"/>',
    error:page + badge('<circle cx="16" cy="16" r="14" fill="#d34233"/><path stroke="#fff" stroke-width="4" d="M9 9l14 14m0-14L9 23"/>'),
    group:`<g transform="translate(0 2) scale(.77)">${person}</g><g transform="translate(9 6) scale(.8)">${person}</g>`,
    check:'<circle cx="16" cy="16" r="14" fill="#57a32c"/><path fill="none" stroke="#fff" stroke-width="3.5" d="m7 16 6 6 12-13"/>',
    warning:'<path fill="#ffdb47" stroke="#a47a05" d="M16 2 31 29H1Z"/><path stroke="#191919" stroke-width="3" d="M16 10v10m0 2v3"/>',
    shield:'<path d="M2 6 16 1 30 6Q30 24 16 31 2 24 2 6Z" fill="#3679bb" stroke="#295982"/><path d="M16 3 28 7l-1 9H16v13Q7 23 5 16h11Z" fill="#ffda49"/>',
    lock:'<path d="M9 15V9a7 7 0 0114 0v6" stroke="#968557" fill="none" stroke-width="3"/><rect x="5" y="13" width="22" height="16" fill="url(#gold)" stroke="#916c24"/><path stroke="#633e0d" stroke-width="3" d="M16 18v6"/>',
    arrow:'<path d="M2 13h15V5l13 11-13 11v-8H2Z" fill="#4088c8" stroke="#2e699e"/>',
    refresh:'<path d="M26 12A11 11 0 1 0 27 20" stroke="#369444" stroke-width="4" fill="none"/><path d="M29 3v12H17Z" fill="#369444"/>',
    help:'<circle fill="url(#blue)" stroke="#265693" cx="16" cy="16" r="14"/><path fill="none" stroke="white" stroke-width="3" d="M10 12c0-8 12-8 12-1 0 4-6 4-6 9m0 2v3"/>'
  };
  let serial = 0;
  window.wi = (parent, kind, size=16) => {
    const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
    svg.setAttribute('viewBox','0 0 32 32');
    svg.setAttribute('width',size);
    svg.setAttribute('height',size);
    svg.setAttribute('class','ws-icon');
    svg.dataset.icon = kind;
    const id = `ws${++serial}-`;
    let drawing = symbols[kind] || page;
    const shades = {metal:['#f7fbff','#8998a6'], sea:['#81dfff','#074492'],
                    gold:['#fff1a1','#efb13f'], blue:['#80d1ff','#1465b2']};
    let defs = '';
    for (const [name,[a,b]] of Object.entries(shades)) {
      if (!drawing.includes(`#${name}`)) continue;
      defs += `<linearGradient id="${id+name}" x2=".35" y2="1"><stop stop-color="${a}"/><stop offset="1" stop-color="${b}"/></linearGradient>`;
      drawing = drawing.replaceAll(`#${name}`,`#${id+name}`);
    }
    svg.innerHTML = `<defs>${defs}</defs>${drawing}`;
    parent.append(svg);
    return svg;
  };
})();
