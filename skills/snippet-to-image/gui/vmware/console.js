(() => {
  'use strict';

  function part(parent, name, text) {
    const el = document.createElement('div');
    el.className = name;
    if (text !== undefined) el.textContent = text;
    parent.append(el);
    return el;
  }

  // Static shell icons only. All strings from the scene are text nodes.
  const icons = {
    firefox: '<circle cx="20" cy="22" r="16" fill="#8339dc"/><path fill="#ff8e23" d="M6 7q1 5 4 5l6-1-3 5 4 3-5 2q-1 8 8 8c7 0 12-7 8-14q-7-7-4-14 1 4 8 9c14 15 1 32-16 28C3 35-3 19 6 7"/><path fill="#ffcb47" d="M19 37C3 35-1 19 6 10q-3 21 13 27"/>',
    folder: '<path fill="#99918e" d="M2 9q0-3 3-3h10l5 5h15q3 0 3 3v18H2Z"/><rect x="3" y="13" width="34" height="18" fill="white"/><rect x="2" y="15" width="36" height="20" rx="3" fill="#e6a358"/><path stroke="#9a662e" stroke-width="2" d="M16 19h8"/>',
    store: '<rect x="5" y="9" width="30" height="28" rx="4" fill="#eb652d"/><path d="M13 12V9a7 7 0 0 1 14 0v3" fill="none" stroke="#f29755" stroke-width="3"/><path d="M13 31l7-15 7 15m-12-5h10" stroke="white" stroke-width="3" fill="none"/>',
    help: '<circle cx="20" cy="20" r="17" fill="#459bd6"/><circle cx="20" cy="20" r="13" stroke="#fff" fill="none" stroke-width="6" stroke-dasharray="10.2 10.2"/><path d="M16 17q0-7 7-4 5 4-2 8l-1 3m0 2v2" fill="none" stroke="white" stroke-width="2.4"/>',
    terminal: '<rect x="2" y="5" width="36" height="30" rx="3" fill="#aaa"/><rect x="3.5" y="7" width="33" height="26" rx="2" fill="#272528"/><path fill="none" stroke="white" stroke-width="2.5" d="M9 13l7 6-7 6m9 0h10"/>',
    trash: '<path fill="#e6e6e6" d="M6 8h28l-3 26q-11 4-22 0Z"/><ellipse cx="20" cy="8" rx="14" ry="4" fill="#bcbcbc"/><ellipse cx="20" cy="8" rx="11" ry="2.5" fill="#fafafa"/><path fill="none" stroke="#999" stroke-width="2" d="M15 29l5-9 5 9Z"/>'
  };

  function ubuntu(host, config) {
    const desktop = part(host, 'vm-ubuntu');
    const bar = part(desktop, 'gnome-bar');
    part(bar, 'gnome-app', '活动');
    part(bar, 'gnome-name', '终端');
    part(bar, 'gnome-time', config.time);
    part(bar, 'gnome-indicators').innerHTML = `<svg width="74" height="16" viewBox="0 0 74 16" fill="currentColor">
      <path d="M5 1h6v5H5zM0 10h6v5H0zm10 0h6v5h-6zM7 5h2v4H7zM2 8h12v1H2zm0 1h2v2H2zm10 0h2v2h-2zM26 6h3l5-4v12l-5-4h-3Z"/>
      <path d="M36 5q3 3 0 6m2-8q5 5 0 10M56 2a6 6 0 1 0 6 0m-3-1v6" fill="none" stroke="currentColor" stroke-width="1.5"/>
      <path d="M68 6h6l-3 4Z"/></svg>`;
    const dock = part(desktop, 'gnome-dock');
    for (const [key, path] of Object.entries(icons)) {
      part(dock, `dock-item dock-${key}`).innerHTML = `<svg viewBox="0 0 40 40">${path}</svg>`;
    }
    part(dock, 'dock-grid');
    const title = part(desktop, 'gnome-title');
    part(title, 'gnome-new', '+');
    part(title, 'gnome-caption', config.terminalTitle || '终端');
    part(title, 'gnome-actions').innerHTML = '<span class="gnome-find"></span><span>☰</span><i>−</i><i>❐</i><i>×</i>';
    return part(desktop, 'vm-tty');
  }

  window.buildConsole = async (host, config) => {
    if (config.screen) {
      const image = new Image();
      image.className = 'guest-screen';
      image.src = config.screen;
      host.append(image);
      await image.decode();
      return [];
    }
    const graphical = config.desktop === 'ubuntu';
    const terminal = graphical ? ubuntu(host, config) : part(host, 'vm-tty');
    if (config.boxes.length) terminal.classList.add('annotated');
    const colors = graphical ? {
      background: '#300a24', foreground: '#ffffff', cursor: '#ffffff', cursorAccent: '#300a24',
      red: '#cc0000', green: '#4e9a06', yellow: '#c4a000', blue: '#3465a4', magenta: '#75507b',
      cyan: '#06989a', brightBlue: '#729fcf', brightGreen: '#8ae234', brightYellow: '#fce94f'
    } : {foreground: '#c0c0c0', cursor: '#eeeeee'};
    return renderTerminalPanes([terminal], {...config, panes: [config], focus: 0}, {
      app: 'VMware', minRows: 24, colors, cursor: graphical ? 'block' : 'underline',
      fonts: '"Ubuntu Mono", Consolas, Menlo, "DejaVu Sans Mono", "Sarasa Mono SC", monospace'
    });
  };
})();
