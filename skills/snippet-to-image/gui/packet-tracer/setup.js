"use strict";

window.buildPtSetup = (host, c) => {
  const add = ptElement, r = c.router, pool = r.pool;
  const zh = c.locale === 'zh-CN';
  const t = (en, cn) => zh ? cn : en;
  const screen = add(host, 'wrt-viewport');
  const page = add(screen, 'wrt-setup');
  page.style.fontSize = `${c.fontSize}px`;
  if (c.font) page.style.fontFamily = c.font;
  const product = t('Wireless-N Broadband Router', 'Wireless-N 宽带路由器');
  const banner = add(page, 'wrt-banner', product);
  add(banner, 'wrt-version', t('Firmware Version: v1.1_1.51.2', '固件版本: v1.1_1.51.2'));
  const header = add(page, 'wrt-header');
  add(header, 'wrt-heading', t('Setup', '设置'));
  const nav = add(header, 'wrt-nav');
  const name = add(nav, 'wrt-product');
  add(name, '', product);
  add(name, '', 'WRT300N');
  const tabs = add(nav, 'wrt-sections');
  for (const label of zh ? ['设置', '无线', '安全', '访问限制', '应用与游戏', '管理', '状态'] :
    ['Setup', 'Wireless', 'Security', 'Access\nRestrictions', 'Applications\n& Gaming', 'Administration', 'Status']) {
    add(tabs, '', label);
  }
  const sub = add(nav, 'wrt-sub');
  for (const text of zh ? ['基本设置', 'DDNS', 'MAC 地址克隆', '高级路由'] :
    ['Basic Setup', 'DDNS', 'MAC Address Clone', 'Advanced Routing']) add(sub, '', text);
  const main = add(page, 'wrt-main');
  add(main, 'wrt-help', t('Help...', '帮助...'));

  function section(cls, title, subtitle) {
    const part = add(main, cls);
    const side = add(part, 'wrt-side');
    if (title) add(side, 'wrt-title', title);
    add(side, 'wrt-subtitle', subtitle);
    return add(part, 'wrt-fields');
  }
  function row(part, label, cls = '') {
    const line = add(part, `wrt-row ${cls}`);
    add(line, 'wrt-label', label);
    return line;
  }
  function ip(part, label, value, cls = '') {
    const octets = add(row(part, label, cls), 'wrt-octets');
    for (const number of (value || '0.0.0.0').split('.')) add(octets, 'wrt-field', number);
  }
  const wan = section('wrt-wan', t('Internet Setup', 'Internet 设置'), t('Connection type', '连接类型'));
  const type = add(wan, 'wrt-type');
  add(type, 'wrt-field wrt-select', r.auto ? t('Automatic Configuration - DHCP', '自动配置 - DHCP') : t('Static IP', '静态 IP'));
  if (!r.auto) {
    ip(wan, t('Internet IP Address:', 'Internet IP 地址:'), r.wan);
    ip(wan, t('Subnet Mask:', '子网掩码:'), r.wanMask);
    ip(wan, t('Default Gateway:', '默认网关:'), r.gateway);
    ip(wan, 'DNS 1:', r.dns);
    for (const i of [2, 3]) ip(wan, `DNS ${i} ${t('(Optional):', '(可选):')}`, '', 'disabled');
  }
  const optional = section('wrt-optional', '', t('Optional Settings\n(required by some internet service providers)', '可选设置\n(部分互联网服务商要求)'));
  for (const label of [t('Host Name:', '主机名:'), t('Domain Name:', '域名:')]) {
    add(row(optional, label, 'disabled'), 'wrt-field');
  }
  const mtu = row(optional, 'MTU:', 'disabled');
  add(mtu, 'wrt-field wrt-select');
  add(mtu, '', t('Size:', '大小:'));
  add(mtu, 'wrt-field', '1500');
  const lan = section('wrt-lan', t('Network Setup', '网络设置'), t('Router IP', '路由器 IP'));
  ip(lan, t('IP Address:', 'IP 地址:'), r.lan);
  add(row(lan, t('Subnet Mask:', '子网掩码:')), 'wrt-field wrt-select', r.lanMask);
  const dhcp = section('wrt-pool', '', t('DHCP Server Settings', 'DHCP 服务器设置'));
  const server = row(dhcp, t('DHCP Server:', 'DHCP 服务器:'), 'wrt-dhcp');
  const radios = add(server, 'wrt-radios');
  add(radios, pool.enabled ? 'on' : '', t('Enabled', '启用'));
  add(radios, pool.enabled ? '' : 'on', t('Disabled', '禁用'));
  add(server, 'wrt-reserve', t('DHCP\nReservation', 'DHCP 保留'));
  const start = row(dhcp, t('Start IP Address:', '起始 IP 地址:'));
  const prefix = pool.start.slice(0, pool.start.lastIndexOf('.') + 1);
  add(start, '', prefix);
  add(start, 'wrt-field', pool.start.slice(prefix.length));
  add(row(dhcp, t('Maximum number of Users:', '最大用户数:')), 'wrt-field', pool.count);
  const range = row(dhcp, t('IP Address Range:', 'IP 地址范围:'));
  if (pool.start) add(range, 'wrt-range', `${pool.start} - ${pool.end.startsWith(prefix) ? pool.end.slice(prefix.length) : pool.end}`);
  const lease = row(dhcp, t('Client Lease Time:', '客户端租期:'), 'wrt-lease disabled');
  add(lease, 'wrt-field', '0');
  add(lease, '', t('minutes (0 means one day)', '分钟 (0 表示一天)'));
  for (const i of [1, 2, 3]) ip(dhcp, `${t('Static DNS', '静态 DNS')} ${i}:`, i === 1 ? pool.dns : '', 'disabled');
  ip(dhcp, 'WINS:', '', 'disabled');
};
