"use strict";

function ptElement(parent, cls, text) {
  const el = document.createElement('div');
  el.className = cls;
  if (text !== undefined) el.textContent = text;
  parent.append(el);
  return el;
}

function deviceWindow(root, c, zh) {
  if (c.frame === 'workspace') {
    const tabs = ptElement(root, 'pt-tabs');
    const labels = zh ? ['物理', '配置'] : ['Physical', 'Config'];
    if (c.view === 'console') labels.push('CLI');
    else if (c.view === 'setup') labels.push('GUI');
    else labels.push(...(zh ? ['桌面', '编程'] : ['Desktop', 'Programming']));
    labels.push(zh ? '属性' : 'Attributes');
    labels.forEach((text, i) => ptElement(tabs, i === 2 ? 'pt-tab active' : 'pt-tab', text));
  }
  const body = ptElement(root, 'pt-body');
  if (c.frame === 'workspace') ptElement(root, 'pt-top', zh ? '置顶' : 'Top');
  if (c.frame !== 'none') {
    const titles = {config: zh ? 'IP 配置' : 'IP Configuration', terminal: zh ? '命令提示符' : 'Command Prompt',
                    browser: zh ? '网页浏览器' : 'Web Browser'};
    if (titles[c.view]) ptElement(body, 'pt-banner', titles[c.view]);
    if (c.view === 'console') ptElement(body, 'pt-ios-title', zh ? 'IOS 命令行界面' : 'IOS Command Line Interface');
  }
  const content = ptElement(body, 'pt-content');
  if (c.view === 'console' && c.frame !== 'none') {
    const bar = ptElement(body, 'pt-ios-buttons');
    ptElement(bar, 'pt-button', zh ? '复制' : 'Copy');
    ptElement(bar, 'pt-button', zh ? '粘贴' : 'Paste');
  }
  return content;
}

async function ptConsole(host, c) {
  const pc = c.view === 'terminal';
  const background = pc ? '#000000' : '#ffffff';
  const foreground = pc ? '#ffffff' : '#000000';
  if (c.rows && c.frame !== 'none') host.classList.add('pt-tail');
  const pane = ptElement(host, 'pt-tty');
  const warnings = await renderTerminalPanes([pane], c, {
    app: 'Packet Tracer', minRows: c.frame === 'none' ? 1 : 24, cursor: 'bar',
    fonts: '"Courier New", Courier, "Sarasa Mono SC", NSimSun, monospace',
    colors: {foreground, background, cursor: foreground, cursorAccent: background}
  });
  if (warnings.length && c.frame !== 'none') ptElement(host, 'pt-tty-scroll');
  return warnings;
}

window.renderPacketTracer = async c => {
  const root = document.getElementById('workspace');
  document.documentElement.lang = c.locale;
  root.replaceChildren();
  root.style.width = `${c.width}px`;
  root.className = `view-${c.view} frame-${c.frame}`;
  if (c.view === 'topology') {
    await document.fonts.ready;
    buildPtWorkbench(root, c);
  } else {
    const host = deviceWindow(root, c, c.locale === 'zh-CN');
    if (c.view === 'terminal' || c.view === 'console') return ptConsole(host, c);
    if (c.view === 'setup') buildPtSetup(host, c);
    else buildPtDesktop(host, c);
  }
  await document.fonts.ready;
  return [];
};
