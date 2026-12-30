"use strict";

(() => {
  const lines = {
    back: 'M19 12H5m7-7-7 7 7 7', forward: 'M5 12h14m-7-7 7 7-7 7',
    refresh: 'M20 5v6h-6M20 11a8 8 0 1 0-1 5', home: 'M3 11l9-8 9 8v9h-6v-7H9v7H3z',
    plus: 'M4 12h16M12 4v16', down: 'M5 9l7 7 7-7', close: 'M5 5l14 14M19 5 5 19',
    info: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 11v6M12 7v.3',
    lock: 'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3',
    star: 'M12 2l3 7 7 .6-5.4 4.7L18 21l-6-3.5L6 21l1.4-6.7L2 9.6 9 9z',
    history: 'M3 5v5h5M3 10a9 9 0 1 1 1.5 7M12 7v6l4 2',
    sidebar: 'M2 5h20v14H2zM12 5v14', tabs: 'M3 4h18v16H3zM8 4v16M12 10l3 3 3-3'
  };

  function glyph(parent, key, size=20) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
    svg.setAttribute('width', size);
    svg.setAttribute('height', size);
    svg.setAttribute('viewBox', '0 0 24 24');
    const path = document.createElementNS(svg.namespaceURI,'path');
    path.setAttribute('d', lines[key]);
    path.setAttribute('fill', 'none');
    path.setAttribute('stroke', 'currentColor');
    path.setAttribute('stroke-width', size < 16 ? '1.9' : '1.5');
    path.setAttribute('stroke-linejoin','round');
    path.setAttribute('stroke-linecap','round');
    svg.append(path);
    parent.append(svg);
  }

  async function terminal(host,c) {
    const modern = c.version === '11';
    const ps = c.panel === 'powershell';
    const background = modern ? '#0c0c0c' : ps ? '#012456' : '#0c0c0c';
    const foreground = !modern && ps ? '#eeedf0' : '#cccccc';
    if (modern && c.frame === 'workspace') {
      const bar = ws(host,'wt-bar');
      const tab = ws(bar,'wt-tab');
      ws(tab, ps ? 'wt-ps' : 'wt-cmd', '>_');
      ws(tab,'wt-name', ps ? 'Windows PowerShell' : c.locale === 'en-US' ? 'Command Prompt' : '命令提示符');
      glyph(tab,'close',13);
      glyph(bar,'plus',17);
      ws(bar,'wt-separator');
      glyph(bar,'down',13);
    }
    const screen = ws(host,'wt-screen');
    screen.style.background = background;
    const pane = ws(screen,'client-tty');
    return renderTerminalPanes([pane], c, {
      app:'Windows', minRows:c.frame === 'none' ? 1 : 15, cursor:modern ? 'bar' : 'underline',
      fonts:(modern ? '"Cascadia Mono", "Cascadia Code", ' : '') + 'Consolas, "Sarasa Mono SC", "NSimSun", monospace',
      colors:{foreground,background,cursor:foreground,cursorAccent:background}
    });
  }

  function edgeBar(host,c) {
    const page = c.browser;
    if (c.frame === 'workspace') {
      const bar = ws(host,'edge-tabs');
      glyph(bar,'tabs');
      const tab = ws(bar,'edge-tab');
      wi(tab,'globe',16);
      ws(tab,'edge-title',page.title || page.url);
      glyph(tab,'close',13);
      glyph(bar,'plus',18);
    }
    if (c.frame === 'none') return;
    const tools = ws(host,'edge-tools');
    for (const key of ['back','forward','refresh','home']) glyph(tools,key);
    const address = ws(tools,'edge-address');
    glyph(address, /^https:\/\//i.test(page.url) ? 'lock' : 'info',16);
    if (/^http:\/\//i.test(page.url)) ws(address,'edge-insecure',c.locale === 'en-US' ? 'Not secure' : '不安全');
    ws(address,'edge-url',page.url);
    glyph(address,'star',18);
    glyph(tools,'sidebar');
    glyph(tools,'history');
    ws(tools,'edge-profile');
    ws(tools,'edge-more','•••');
  }

  async function browser(host,c) {
    edgeBar(host,c);
    const page = ws(host,'edge-page');
    if (c.screen) {
      const img = ws(page,'edge-screen',null,'img');
      img.src = c.screen;
      await img.decode();
      return;
    }
    const {brand,links,heading,body} = c.browser;
    if (brand || links.length) {
      const nav = ws(page,'edge-nav');
      if (brand) ws(nav,'edge-brand',brand);
      for (const name of links) ws(nav,'edge-link',name);
    }
    if (heading) ws(page,'edge-heading',heading);
    if (body) ws(page,'edge-body',body);
  }

  window.renderWindowsClient = async c => {
    const host = document.getElementById('workspace');
    document.documentElement.lang = c.locale;
    host.style.width = `${c.width}px`;
    host.style.fontFamily = await sessionFont(c.view === 'terminal' ? null : c.font,
        '"Segoe UI", "Microsoft YaHei", Arial, sans-serif', 'Windows');
    host.style.fontSize = `${c.fontSize}px`;
    host.style.lineHeight = `calc(1.35em + ${c.lineGap}px)`;
    Object.assign(host.dataset, {view:c.view, version:c.version, frame:c.frame, panel:c.panel || ''});
    if (c.view === 'terminal') return terminal(host,c);
    if (c.view === 'browser') await browser(host,c);
    else if (['desktop','login','explorer'].includes(c.view)) buildClientShell(host,c);
    else if (['tasks','control','settings'].includes(c.view)) buildClientSystem(host,c);
    else if (c.view === 'domain' || ['status','details'].includes(c.panel)) buildClientDialogs(host,c);
    else if (c.panel === 'connections') connections(host,c);
    else if (['ipv4','sharing'].includes(c.view)) buildProperties(host,c);
    else buildClientAdmin(host,c);
    await document.fonts.ready;
    return [];
  };
})();
