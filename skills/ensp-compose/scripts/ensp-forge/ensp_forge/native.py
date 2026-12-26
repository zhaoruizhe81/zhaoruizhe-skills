"""从原生文件恢复可推演的 VRP 子集。遇到未知视图或命令时停止，不借用规划补配置。"""

import re
from ipaddress import IPv4Address, IPv4Interface, IPv4Network, IPv6Interface

from .compiler.startup import ROUTER_MODELS, SUPPORTED_MODELS, SWITCH_MODELS
from .lib.models import check_port
from .lib.settings import mac_issues
from .spec.lint import _interfaces, lint
from .spec.model import (AclApplySpec, AclSpec, DeviceSpec, LinkSpec, NatSpec, OspfAreaSpec,
                         OspfSpec, Planning, PortSpec, RouteSpec, SiteSpec, SubIfSpec,
                         SviSpec, TerminalSpec, VlanSpec, WlanSpec)
from .spec.model import valid_psk
from .spec.validate import _check_gateway, _reserved_host, errors, validate


def _require(condition, reason='命令不支持或所在视图错误'):
    if not condition:
        raise ValueError(reason)


def _prefix(mask):
    # VRP 的地址和静态路由用正掩码，只有 OSPF network 使用反掩码。
    network = IPv4Network(f'0.0.0.0/{mask}')
    _require(str(mask) in (str(network.netmask), str(network.prefixlen)), 'IPv4 子网掩码非法')
    return network.prefixlen


def _terminal(model, dev):
    opts = dev['settings']
    if model == 'STA':
        return TerminalSpec()  # 无线关联状态无法从文件确定
    if model == 'Server':
        card = dev['startup']
        _require(card['eth'] == opts['eth'], 'PC.xml 网卡 MAC 与拓扑不符')
        ip, mask, gateway = card['ipaddr'], card['ipmask'], card['gateway']
        v6, prefix, gw6 = card['ipv6addr'], opts.get('prefixlen'), card['ipv6gateway']
        dhcp = dhcp6 = False
    else:
        _require(model == 'PC', '终端类型未建模')
        ip, mask, gateway = (opts['simpc_' + k] for k in ('ip', 'mask', 'gateway'))
        v6, prefix, gw6 = (opts.get('simpc_' + k) for k in ('ipv6', 'prefix', 'gatewayv6'))
        flags = [opts['simpc_dhcp_state'], opts.get('simpc_dhcpv6_state', '0')]
        _require(all(x in ('0', '1') for x in flags), 'DHCP 模式未知')
        dhcp, dhcp6 = (x == '1' for x in flags)
        if dhcp:
            check_saved_lease(ip, mask, gateway)
    addr = None if dhcp else str(IPv4Interface(f'{ip}/{_prefix(mask)}'))
    ipv6 = None if not v6 or v6 == '::' or dhcp6 else str(IPv6Interface(f'{v6}/{prefix}'))
    return TerminalSpec(dhcp, addr, None if dhcp else gateway, ipv6=ipv6,
                        ipv6_gateway=gw6 if ipv6 else None, dhcpv6=dhcp6)


def check_saved_lease(ip, mask, gateway):
    if ip == mask == gateway == '0.0.0.0':
        return
    addr = IPv4Interface(f'{ip}/{mask}')
    _require(str(addr.netmask) == mask and addr.network.prefixlen and not addr.ip.is_unspecified
             and not addr.ip.is_loopback and not addr.ip.is_multicast and not _reserved_host(addr.ip, addr.network),
             'DHCP 保存的地址或掩码无效')
    _require(gateway and not _check_gateway('PC', gateway, addr), 'DHCP 保存的网关无效')


def _route(line):
    _, _, base, mask, *via = line.split()
    pref = None
    if via[-2:-1] == ['preference']:
        pref = int(via[-1])
        via = via[:-2]
    _require(1 <= len(via) <= 2)
    hop = via.pop() if re.fullmatch(r'[0-9.]+', via[-1]) else None
    _require(len(via) <= 1)
    return RouteSpec(str(IPv4Network(f'{base}/{_prefix(mask)}')), hop, via[0] if via else None, pref)


def _ospf(d, header, body):
    m = re.fullmatch(r'ospf (\d+)(?: router-id ([0-9.]+))?', header)
    _require(m and not d.ospf and 1 <= int(m[1]) <= 65535, 'OSPF 进程无效或重复')
    d.ospf = o = OspfSpec(int(m[1]), m[2] or '')
    for line in body:
        if line == 'default-route-advertise always':
            o.default_route_advertise = True
        elif re.fullmatch(r'area [0-9.]+', line):
            o.areas.append(OspfAreaSpec(line.split()[1]))
        elif line.startswith('network ') and o.areas:
            _, base, wildcard = line.split()
            mask = IPv4Address(int(IPv4Address(wildcard)) ^ 0xffffffff)
            o.areas[-1].networks.append(str(IPv4Network(f'{base}/{_prefix(mask)}')))
        else:
            raise ValueError('OSPF 命令或区域不支持')


def _interface(d, name, body):
    router = d.model in ROUTER_MODELS
    parent, dot, tag = name.partition('.')
    _require(not dot or tag, '缺少子接口编号')
    svi = re.fullmatch(r'Vlanif([1-9][0-9]*)', name)
    loop = name == 'LoopBack0'
    if not svi and not loop:
        check_port(d.model, parent)
    if tag:
        _require(router and tag == str(int(tag)) and 1 <= int(tag) <= 4094, '非法子接口')
        _require(f'dot1q termination vid {tag}' in body, '子接口缺少对应 dot1q 终结')
    _require(not (router and svi), '路由器不支持 Vlanif')
    l2 = not (router or svi or loop)
    port = PortSpec(name, vlan=1)
    ip = ipv6 = option = None
    excluded = []
    dhcp = 'dhcp select interface' in body
    for line in body:
        if line.startswith('description ') or line == 'undo shutdown':
            continue
        if line == 'shutdown':
            _require(not (svi or tag or loop) and len(body) == 1, '关闭接口与其他配置组合未建模')
            port.type = 'unused'
        elif line.startswith('port ') and l2:
            if re.fullmatch(r'port link-type (access|trunk|hybrid)', line):
                port.type = line.split()[-1]
            elif re.fullmatch(r'port default vlan \d+', line) and port.type == 'access':
                port.vlan = int(line.split()[-1])
            elif port.type in ('trunk', 'hybrid') and line.startswith(f'port {port.type} pvid vlan '):
                port.pvid = int(line.split(' vlan ')[1])
            elif ((port.type == 'trunk' and line.startswith('port trunk allow-pass vlan ')) or
                  (port.type == 'hybrid' and line.startswith('port hybrid tagged vlan '))):
                port.allow.extend(map(int, line.split()[4:]))
            else:
                raise ValueError('二层口模式或 VLAN 命令非法')
        elif line.startswith('ip address ') and not l2:
            _require(not ip, '多 IPv4 地址未建模')
            _, _, addr, mask = line.split()
            ip = str(IPv4Interface(f'{addr}/{_prefix(mask)}'))
        elif line.startswith('ipv6 ') and (tag or svi):
            _require(d.ipv6 and 'ipv6 enable' in body, '缺少 IPv6 使能')
            if line in ('ipv6 enable', 'ipv6 address auto link-local'):
                continue
            if line == 'ipv6 nd ns multicast-enable' and tag and d.model == 'AR2240':
                continue
            _require(not ipv6 and line.startswith('ipv6 address '))
            address = line.removeprefix('ipv6 address ').replace(' ', '/')
            _require('/' in address, '缺少 IPv6 前缀长度')
            ipv6 = str(IPv6Interface(address))
        elif tag and line in (f'dot1q termination vid {tag}', 'arp broadcast enable'):
            continue
        elif line.startswith('dhcp ') and (tag or svi):
            _require(dhcp and d.dhcp_enable, '缺少 DHCP 使能或选池')
            if line == 'dhcp select interface':
                continue
            if line.startswith('dhcp server excluded-ip-address '):
                excluded.append(line.split(' ', 3)[3])
            elif tag and re.fullmatch(r'dhcp server option 43 sub-option 3 ascii [0-9.]+', line):
                option = str(IPv4Address(line.split()[-1]))
            else:
                raise ValueError('DHCP 命令不支持')
        elif line.startswith('traffic-filter '):
            m = re.fullmatch(r'traffic-filter (inbound|outbound) (acl|acl ipv6|ipv6 acl) (\d+)', line)
            _require(m and not loop)
            v6 = m[2] != 'acl'
            _require(not v6 or m[2] == ('ipv6 acl' if router else 'acl ipv6'))
            (d.ipv6_acl_applies if v6 else d.acl_applies).append(AclApplySpec(int(m[3]), name, m[1]))
        elif router and not tag and not loop and re.fullmatch(r'nat outbound \d+', line):
            d.nat.append(NatSpec(name, acl=int(line.split()[-1])))
        else:
            raise ValueError('接口命令不支持或与机型冲突')
    if loop:
        _require(ip, '缺少回环地址')
        d.loopback = ip
    elif svi:
        _require(ip, '缺少 Vlanif IPv4 地址')
        d.svis.append(SviSpec(int(svi[1]), ip, dhcp=dhcp, dhcp_exclude=excluded, ipv6=ipv6))
    elif tag:
        _require(ip or ipv6, '子接口没有地址')
        _require(not ip or 'arp broadcast enable' in body, '缺少子接口 ARP 广播')
        if ipv6 and d.model == 'AR2240':
            _require('ipv6 nd ns multicast-enable' in body, 'AR2240 子接口缺少 IPv6 邻居发现组播使能')
        d.subinterfaces.append(SubIfSpec(parent, int(tag), ip, dhcp=dhcp, ipv6=ipv6,
                                        option43=option, dhcp_exclude=excluded, ipv6_only=not ip))
    elif l2 or port.type == 'unused':
        d.ports.append(port)
    elif ip:
        d.ports.append(PortSpec(name, 'routed', ip=ip))


def _wlan(d, body):
    _require(d.model == 'AC6005' and not d.wlan)
    allowed = (r'ap auth-mode no-auth|capwap source interface vlanif \d+|security (?:wpa2?|wpa-wpa2) psk pass-phrase .+ aes|'
               r'(?:security-profile|ssid-profile|vap-profile|ap-group) (?:name )?\S+|ssid .+|service-vlan vlan-id \d+|'
               r'vap-profile \S+ wlan 1 radio all|ap-id \d+|ap-mac [0-9a-fA-F-]+|ap-name \S+')
    _require(all(re.fullmatch(allowed, s) for s in body), '未知 WLAN 命令')
    def one(prefix):
        values = [s[len(prefix):] for s in body if s.startswith(prefix)]
        _require(len(values) == 1, '缺少或重复 WLAN 参数')
        return values[0]
    _require(one('ap auth-mode ') == 'no-auth')
    security = re.fullmatch(r'wpa2 psk pass-phrase (.+) aes', one('security '))
    _require(security and valid_psk(security[1]), '无线认证参数无效')
    src = int(one('capwap source interface vlanif '))
    _require(src in {s.vlan for s in d.svis}, '缺少 CAPWAP 源接口')
    d.wlan = WlanSpec(one('ssid '), int(one('service-vlan vlan-id ')), password='',
                      capwap_source_vlan=src, aps=[s[8:] for s in body if s.startswith('ap-name ')])


def _startup(d, lines):
    disabled = set()
    interfaces = set()
    for i, section in enumerate(re.split(r'(?m)^#$', '\n'.join(lines[:-1])), 1):
        block = section.strip().splitlines()
        if not block:
            continue
        header, *body = block
        try:
            if header.startswith('interface '):
                name = header[10:]
                _require(name not in interfaces, '接口重复')
                interfaces.add(name)
                _interface(d, name, body)
            elif header.startswith('ospf '):
                _ospf(d, header, body)
            elif header.startswith('acl '):
                m = re.fullmatch(r'acl (ipv6 )?number ([23]\d{3})', header)
                _require(m and body, 'ACL 编号或规则缺失')
                if m[1]:
                    _require(all(s.startswith('rule ') and not re.search(r'password|secret|cipher|psk|pass-phrase', s, re.I)
                                 for s in body), '未知 IPv6 ACL 规则')
                    d.ipv6_acls.append(AclSpec(int(m[2]), [s.replace('/', ' ') for s in body]))
                else:
                    _require(all(re.fullmatch(r'rule (?:\d+ )?(?:deny|permit)(?: (?:ip|icmp|tcp|udp|ospf|\d+))?'
                                              r'(?: (?:source|destination) (?:any|[0-9.]+ [0-9.]+)| (?:source|destination)-port eq \d+)*', s)
                                 for s in body), '未知 ACL 规则')
                    d.acls.append(AclSpec(int(m[2]), body))
            elif header == 'wlan':
                _wlan(d, body)
            elif header == 'user-interface vty 0 4':
                _require(d.model != 'AC6005' and all(re.fullmatch(
                    r'authentication-mode password|set authentication password cipher .+|user privilege level 15', s) for s in body))
            else:
                for line in block:
                    if line in (f'sysname {d.name}', 'undo info-center enable'):
                        continue
                    if line == 'ipv6':
                        d.ipv6 = True
                    elif line == 'dhcp enable':
                        d.dhcp_enable = True
                    elif line == 'telnet server enable' and d.model != 'AC6005':
                        _require(not disabled, 'Telnet 启停配置冲突')
                        d.telnet = True
                    elif line in ('undo telnet server enable', 'undo telnet ipv6 server enable') and d.model in SWITCH_MODELS:
                        _require(not d.telnet, 'Telnet 启停配置冲突')
                        disabled.add(line)
                        if len(disabled) == 2:
                            d.telnet = False
                    elif line.startswith('vlan batch ') and d.model not in ROUTER_MODELS:
                        d.vlans.extend(map(int, line.split()[2:]))
                    elif line.startswith('ip route-static '):
                        d.routes.append(_route(line))
                    else:
                        raise ValueError('未知全局命令、设备名不符或机型不支持')
        except ValueError as exc:
            view = header if re.fullmatch(r'interface [A-Za-z0-9/.]+', header) else f'配置段 {i}'
            reason = str(exc) if not re.search(r'password|cipher|psk|pass-phrase|secret', section, re.I) else '敏感配置段不支持'
            raise ValueError(f'{view} 解析失败，{reason}') from None
    _require(all(n.acl in {a.number for a in d.acls} for n in d.nat), 'NAT 缺少实际 ACL')
    _require(not {p.port for p in d.ports if p.type == 'unused'} & {s.port for s in d.subinterfaces}, '子接口父口已关闭')


def recover(snapshot, endpoints):
    for name, key, issue in mac_issues(snapshot['devices']):
        raise ValueError(f'{name} {key} {issue}')
    plan = Planning('Native', static_exit=True, links=[LinkSpec(*edge) for edge in endpoints])
    vlans, networks = set(), {}
    for name, dev in snapshot['devices'].items():
        d = DeviceSpec(name, dev['model'])
        plan.devices.append(d)
        try:
            _require(not dev.get('missing') and not dev.get('error'), '启动文件缺失或损坏')
            if d.model in SUPPORTED_MODELS:
                _require(dev['bootmode'] in (None, '0'), '不支持该启动模式')
                _startup(d, dev['startup'])
            elif d.spec.category == 'terminal':
                d.terminal = _terminal(d.model, dev)
            else:
                _require(d.spec.category == 'ap', '设备未建模')
            vlans.update(d.vlans)
            for iface in (*d.svis, *d.subinterfaces):
                vlans.add(iface.vlan)
                if iface.ip:
                    net = IPv4Interface(iface.ip).network
                    if net.prefixlen <= 30:
                        networks[net] = iface.vlan
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f'{name} ({d.model}) {exc}') from None
    plan.vlans = [VlanSpec(v, str(v)) for v in sorted(vlans)]
    # 原生工程没有站点标签。排除 NAT 出口直连的公网 VLAN，避免将 ISP 网关误判为内网。
    external = set()
    for d in plan.devices:
        if d.nat:
            addresses = _interfaces(plan, d)
            for nat in d.nat:
                _require(nat.interface in addresses, f'{d.name} NAT 缺少出口地址')
                external.add(addresses[nat.interface].network)
    plan.sites = [SiteSpec(str(i), vlans={str(vid): str(net)})
                  for i, (net, vid) in enumerate(networks.items()) if net not in external]
    issues = errors(validate(plan, native=True))
    if not issues:
        issues = errors(lint(plan))
    if issues:
        raise ValueError('；'.join(map(str, issues[:5])))
    return plan
