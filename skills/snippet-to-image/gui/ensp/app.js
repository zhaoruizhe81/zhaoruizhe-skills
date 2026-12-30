"use strict";

function add(parent, cls, text) {
  const element = document.createElement('div');
  element.className = cls;
  if (text !== undefined) element.textContent = text;
  parent.append(element);
  return element;
}

function deviceTabs(host, c) {
  const en = c.locale === 'en-US';
  const pc = en ? ['Basic Config', 'Command', 'MCPacket', 'UdpPacket', 'Console']
                : ['基础配置', '命令行', '组播', 'UDP发包工具', '串口'];
  const client = en ? ['Basic Config', 'Client Info', 'Log Info'] : ['基础配置', '客户端信息', '日志信息'];
  const names = c.view === 'client' ? client : pc;
  const tabs = add(host, 'tabs');
  names.forEach((label, index) => add(tabs, index === (c.view === 'config' ? 0 : 1) ? 'tab active' : 'tab', label));
}

async function deviceConsole(host, c) {
  const pc = c.view === 'terminal';
  const color = pc ? '#ffffff' : '#ffff00';
  const pane = add(host, 'ensp-tty');
  // xterm measures the usable columns once, before replay and box placement.
  if (c.rows && c.frame !== 'none') host.classList.add('with-scroll');
  const warnings = await renderTerminalPanes([pane], c, {
    app: 'eNSP', minRows: c.frame === 'none' ? 1 : pc ? 25 : 26, cursor: 'bar',
    fonts: '"Courier New", Courier, "Sarasa Mono SC", NSimSun, monospace',
    colors: {foreground: color, cursor: color}
  });
  if (warnings.length && c.frame !== 'none') add(host, 'tty-scroll');
  return warnings;
}

window.renderEnsp = async c => {
  const workspace = document.getElementById('workspace');
  document.documentElement.lang = c.locale;
  workspace.replaceChildren();
  workspace.className = `view-${c.view} frame-${c.frame}`;
  workspace.style.width = `${c.width}px`;
  if (c.view === 'topology') {
    await document.fonts.ready;
    buildWorkbench(workspace, c);
  } else {
    if (c.view !== 'console' && c.frame !== 'none') deviceTabs(workspace, c);
    if (c.view === 'terminal' || c.view === 'console') return deviceConsole(add(workspace, 'screen-frame'), c);
    buildEnspPanel(add(workspace, 'panel-body'), c);
  }
  await document.fonts.ready;
  return [];
};
