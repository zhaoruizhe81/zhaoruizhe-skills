"""规划 → 有序 VRP 配置段。在线逐层进入、退出视图，离线按层级存档。"""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass

from ..lib.models import check_port, get_spec
from ..lib.settings import MAC_OUI_AP, stable_mac
from ..lib.vrp import Script, gateway_ip, net_and_wildcard, split_cidr
from ..spec.model import NAT_ACL_BASE, DeviceSpec, Planning, SpecError, SubIfSpec, TerminalSpec

TELNET_PASSWORD = 'Huawei@123'


def gateway_label(p: Planning, site: str, vid: int) -> str:
    if any(v.id == vid and v.transit for v in p.vlans):
        return '—'
    try:
        # 分栈时只从实际承担 IPv4 的接口取值，避免把站点默认值当成已配置的网关。
        if any(s.ipv6_only and s.vlan == vid and (s.site or d.site) == site
               for d in p.devices for s in d.subinterfaces):
            net = ipaddress.IPv4Network(p.subnet_of(site, vid), strict=False)
            for d in p.devices:
                for s in (*d.svis, *d.subinterfaces):
                    if s.vlan != vid or (isinstance(s, SubIfSpec) and s.ipv6_only):
                        continue
                    if s.ip:
                        addr = ipaddress.IPv4Interface(s.ip).ip
                        if addr in net:
                            return str(addr)
                    elif s.site == site:
                        return gateway_ip(str(net), p.site(site).gateway_host)
            return '—'
        return gateway_ip(p.subnet_of(site, vid), p.site(site).gateway_host)
    except ValueError:
        return '—'


def needs_nat_acl(d: DeviceSpec) -> bool:
    return (any(n.acl in (None, NAT_ACL_BASE) for n in d.nat)
            and not any(a.number == NAT_ACL_BASE for a in d.acls))


def _internal_nets(p: Planning) -> list[ipaddress.IPv4Network]:
    """仅合并完整相邻前缀，剔除互联 VLAN，不填补业务网段之间的空洞。"""
    transit = {v.id for v in p.vlans if v.transit}
    return list(ipaddress.collapse_addresses(
        ipaddress.IPv4Network(cidr, strict=False)
        for site in p.sites for vid, cidr in site.vlans.items() if int(vid) not in transit))


def nat_acl_rules(p: Planning) -> list[str]:
    # 只有业务源会命中 permit，先排除业务目的即可，无需枚举源和目的的组合。
    nets = _internal_nets(p)
    rules = []
    for match in ('deny ip destination', 'permit ip source'):
        for net in nets:
            rules.append(f'rule {5 * (len(rules) + 1)} {match} {net.network_address} {net.hostmask}')
    return rules


def _svi_cidr(p: Planning, site: str | None, vid: int) -> str:
    if not site:
        raise ValueError(f'VLAN {vid} 的网关既没写 ip 也没写 site')
    subnet = p.subnet_of(site, vid)
    net = ipaddress.ip_network(subnet, strict=False)
    gw = gateway_ip(subnet, p.site(site).gateway_host)
    return f'{gw}/{net.prefixlen}'


def _v6_gateway(p: Planning, site: str | None, vid: int) -> str | None:
    """站点 /48 的第 4 段为 VLAN 号，主机位取 1。"""
    if not site:
        return None
    try:
        prefix = p.site(site).ipv6_prefix
    except SpecError:
        return None
    if not prefix:
        return None
    net = ipaddress.IPv6Network(prefix, strict=False)
    if net.prefixlen != 48:
        raise ValueError(f'站点 {site} 的 ipv6_prefix={prefix!r} 必须是 /48（第 4 段留给 VLAN 号）')
    value = int(net.network_address) | (vid << 64) | 1
    return f'{ipaddress.IPv6Address(value)}/64'


@dataclass
class CfgFile:
    device: str
    model: str
    role: str
    text: str

    @property
    def filename(self) -> str:
        return f'{self.device}.cfg'


@dataclass
class ManualNote:
    device: str
    model: str
    lines: list[str]


@dataclass
class Section:
    """空 header 表示系统视图下的命令组，其余为可嵌套的 VRP 视图。"""
    header: str
    commands: list[str | Section]

    def __post_init__(self):
        for line in [self.header, *self.commands]:
            if isinstance(line, str) and not line.isprintable():
                raise SpecError('配置含控制字符或多行命令')

    def emit(self, script: Script) -> None:
        if self.header:
            script.open(self.header)
        for cmd in self.commands:
            if isinstance(cmd, Section):
                cmd.emit(script)
            else:
                script.cmd(cmd)
        if self.header:
            script.close()


def compile_all(p: Planning) -> tuple[list[CfgFile], list[ManualNote]]:
    cfgs, notes = [], []
    for d in p.devices:
        category = get_spec(d.model).category
        if category == 'ap':
            continue
        if category == 'terminal':
            note = _manual_note(p, d)
            if note:
                notes.append(note)
        else:
            cfgs.append(compile_device(p, d))
    return cfgs, notes


def compile_device(p: Planning, d: DeviceSpec) -> CfgFile:
    s = Script(device=d.name, role=d.role)
    s.cmd('#')
    s.cmd(f'# {d.name} — {d.role or d.model}')
    s.cmd(f'# 场景：{p.name}（{p.scenario}）')
    s.cmd(f'# 机型：{d.model}    站点：{d.site or "—"}')
    s.cmd('# 由 ensp-forge 从规划文件生成，改规划后重新编译。')
    s.cmd('#')
    s.cmd('system-view')
    for i, section in enumerate(compile_sections(p, d, online=True)):
        if i:
            s.sep()
        section.emit(s)
    s.cmd('return')
    return CfgFile(d.name, d.model, d.role, s.text())


def _acl_blocks(p: Planning, d: DeviceSpec, online: bool) -> dict[int, list[str]]:
    blocks = {}
    address = r'(?:any|[0-9.]+ [0-9.]+)'
    for acl in d.acls:
        if acl.number in blocks:
            raise SpecError(f'{d.name} ACL {acl.number} 重复定义')
        rules = blocks[acl.number] = []
        # 仅支持示例所用的 IPv4 地址匹配，不透传任意 VRP 子命令。
        match = rf'(?: source {address})?'
        if acl.kind == 'advanced':
            match = rf' ip{match}(?: destination {address})?'
        for rule in acl.rules:
            if not online and not re.fullmatch(r'rule (?:[0-9]+ )?(?:permit|deny)' + match, rule, re.I):
                raise SpecError(f'{d.name} ACL {acl.number} 不支持规则 {rule!r}')
            rules.append(rule)
    if needs_nat_acl(d):
        rules = nat_acl_rules(p)
        if not rules:
            raise SpecError(f'{d.name} NAT 没有可生成 ACL 的业务网段')
        blocks[NAT_ACL_BASE] = rules
    return blocks


def _interfaces(p: Planning, d: DeviceSpec, online: bool) -> dict[str, list[str]]:
    category = get_spec(d.model).category
    switch = category == 'switch'
    layer2 = switch or category == 'ac'
    blocks = {}
    for pt in d.ports:
        name = check_port(d.model, pt.port)
        lines = blocks[name] = []
        if pt.desc and pt.desc.isascii():
            lines.append(f'description {pt.desc}')
        elif pt.desc and not online:
            raise SpecError(f'{d.name} {name} 不支持非 ASCII description')
        if online and switch and pt.type in ('access', 'trunk', 'hybrid'):
            lines.append('portswitch')  # 恢复上一次调试留下的三层端口
        if pt.type == 'unused':
            lines.append('shutdown')
        elif pt.type == 'routed' and (not layer2 or (online and d.model != 'S3700')):
            if switch:
                lines.append('undo portswitch')
            lines.append('ip address ' + ' '.join(split_cidr(pt.ip)))
        elif (layer2 or online) and pt.type == 'access':
            lines.extend(['port link-type access', f'port default vlan {pt.vlan}'])
        elif (layer2 or online) and pt.type in ('trunk', 'hybrid'):
            lines.append(f'port link-type {pt.type}')
            if pt.pvid is not None:
                lines.append(f'port {pt.type} pvid vlan {pt.pvid}')
            if pt.allow:
                action = 'allow-pass' if pt.type == 'trunk' else 'tagged'
                ids = ' '.join(map(str, sorted(pt.allow)))
                lines.append(f'port {pt.type} {action} vlan {ids}')
        else:
            raise SpecError(f'{d.name}({d.model}) {name} 不支持 {pt.type} 端口')

    if d.loopback:
        blocks['LoopBack0'] = ['ip address ' + ' '.join(split_cidr(d.loopback))]
    for iface in (*d.svis, *d.subinterfaces):
        if isinstance(iface, SubIfSpec):
            parent = check_port(d.model, iface.port)
            parent_lines = blocks.setdefault(parent, [])
            if 'shutdown' in parent_lines:
                raise SpecError(f'{d.name} 子接口父端口 {parent} 已关闭')
            if online and 'undo shutdown' not in parent_lines:
                parent_lines.append('undo shutdown')
            name = f'{parent}.{iface.vlan}'
            lines = [f'dot1q termination vid {iface.vlan}']
        else:
            name = f'Vlanif{iface.vlan}'
            lines = []
        if name in blocks:
            raise SpecError(f'{d.name} 接口 {name} 重复定义')
        blocks[name] = lines
        only_v6 = isinstance(iface, SubIfSpec) and iface.ipv6_only
        if only_v6:
            iface.check_mode(f'{d.name} {name}')
        if d.ipv6:
            addr = iface.ipv6 or _v6_gateway(p, iface.site, iface.vlan)
            if only_v6 and not addr:
                raise SpecError(f'{d.name} {name} ipv6_only 缺少 IPv6 地址或站点 ipv6_prefix')
            if addr:
                lines.append('ipv6 enable')
                if not isinstance(iface, SubIfSpec) and iface.dhcp:
                    lines.append('ipv6 address auto link-local')
                lines.append(f'ipv6 address {addr}')
                if isinstance(iface, SubIfSpec) and d.model == 'AR2240':
                    lines.append('ipv6 nd ns multicast-enable')
        elif iface.ipv6 or only_v6:
            raise SpecError(f'{d.name} {name} 配置了 IPv6 地址但未开启 IPv6')
        if only_v6:
            continue
        cidr = iface.ip or _svi_cidr(p, iface.site, iface.vlan)
        lines.append('ip address ' + ' '.join(split_cidr(cidr)))
        if isinstance(iface, SubIfSpec):
            lines.append('arp broadcast enable')
        if iface.dhcp:
            if not d.dhcp_enable:
                raise SpecError(f'{d.name} {name} 未全局启用 DHCP')
            lines.append('dhcp select interface')
        if isinstance(iface, SubIfSpec):
            if iface.option43:
                if not iface.dhcp:
                    raise SpecError(f'{d.name} {name} option43 需要接口 DHCP')
                lines.append(f'dhcp server option 43 sub-option 3 ascii {iface.option43}')
        if iface.dhcp_exclude:
            if not iface.dhcp:
                raise SpecError(f'{d.name} {name} dhcp_exclude 需要接口 DHCP')
            lines.extend(f'dhcp server excluded-ip-address {ex}' for ex in iface.dhcp_exclude)
    return blocks


def _wlan(p: Planning, d: DeviceSpec) -> Section:
    w = d.wlan
    group = w.ap_group
    security = w.security.replace('-psk', ' psk')
    commands = [f'ap auth-mode {w.auth_mode}']
    src = w.capwap_source_vlan or w.vlan
    if any(s.vlan == src for s in d.svis):
        commands.append(f'capwap source interface vlanif {src}')
    commands.extend([
        Section(f'security-profile name {group}', [f'security {security} pass-phrase {w.password} aes']),
        Section(f'ssid-profile name {group}', [f'ssid {w.ssid}']),
        Section(f'vap-profile name {group}', [f'service-vlan vlan-id {w.vlan}',
                f'ssid-profile {group}', f'security-profile {group}']),
        Section(f'ap-group name {group}', [f'vap-profile {group} wlan 1 radio all']),
    ])
    if w.auth_mode == 'no-auth':
        names = w.aps if w.aps is not None else [
            x.name for x in p.devices if get_spec(x.model).category == 'ap' and x.site == d.site]
        for i, name in enumerate(names):
            # AP 登记与拓扑的 -apMac 同源，避免首次入线落入 default 组。
            mac = stable_mac(name, MAC_OUI_AP).replace('-', '').lower()
            commands.append(Section(f'ap-id {i}', [f'ap-mac {mac[:4]}-{mac[4:8]}-{mac[8:]}',
                            f'ap-name {name}', f'ap-group {group}']))
    return Section('wlan', commands)


def compile_sections(p: Planning, d: DeviceSpec, *, online: bool) -> list[Section]:
    """全局使能与 ACL 先于接口，路由和 WLAN 引用已建好的接口。"""
    sections = [Section('', [f'sysname {d.name}', 'undo info-center enable'])]
    ids = sorted(set(d.vlans) - {1})
    if ids:
        sections.append(Section('', ['vlan batch ' + ' '.join(map(str, ids))]))
    for enabled, command in [(d.ipv6, 'ipv6'), (d.dhcp_enable, 'dhcp enable'),
                             (d.telnet, 'telnet server enable')]:
        if enabled:
            sections.append(Section('', [command]))

    if d.disable_switch_telnet:
        # VRP 5.110 的两个 Telnet 服务默认开启，需分别关闭。
        sections.append(Section('', ['undo telnet server enable', 'undo telnet ipv6 server enable']))

    acls = _acl_blocks(p, d, online)
    for number, rules in acls.items():
        sections.append(Section(f'acl number {number}', rules))
    interfaces = _interfaces(p, d, online)
    if d.ipv6_acls or d.ipv6_acl_applies:
        from .ipv6_acl import compile_ipv6_acls
        for header, rules in compile_ipv6_acls(d, interfaces, online):
            sections.append(Section(header, rules))
    for binding in (*d.acl_applies, *d.nat):
        if binding.interface not in interfaces:
            check_port(d.model, binding.interface)
            interfaces[binding.interface] = []
        if (binding.acl if binding.acl is not None else NAT_ACL_BASE) not in acls:
            raise SpecError(f'{d.name} 未定义 ACL {binding.acl}')
    for ap in d.acl_applies:
        if ap.direction not in ('inbound', 'outbound'):
            raise SpecError(f'{d.name} 不支持 ACL 方向 {ap.direction}')
        interfaces[ap.interface].append(f'traffic-filter {ap.direction} acl {ap.acl}')
    for nat in d.nat:
        interfaces[nat.interface].append(f'nat outbound {nat.acl or NAT_ACL_BASE}')
    for name, commands in interfaces.items():
        sections.append(Section(f'interface {name}', commands))

    if d.ospf:
        o = d.ospf
        header = f'ospf {o.process}' + (f' router-id {o.router_id}' if o.router_id else '')
        commands = ['default-route-advertise always'] if o.default_route_advertise else []
        for area in o.areas:
            networks = []
            for net in area.networks:
                base, wild = net_and_wildcard(net)
                networks.append(f'network {base} {wild}')
            commands.append(Section(f'area {area.area}', networks))
        sections.append(Section(header, commands))
    for route in d.routes:
        net = ipaddress.IPv4Network(route.dest, strict=False)
        via = ' '.join(x for x in (route.interface, route.next_hop) if x)
        cmd = f'ip route-static {net.network_address} {net.netmask} {via}'
        if route.preference is not None:
            cmd += f' preference {route.preference}'
        sections.append(Section('', [cmd]))
    if d.wlan:
        sections.append(_wlan(p, d))
    if d.telnet:
        sections.append(Section('user-interface vty 0 4', ['authentication-mode password',
                        f'set authentication password cipher {TELNET_PASSWORD}',
                        'user privilege level 15']))
    return sections


def _manual_note(p: Planning, d: DeviceSpec) -> ManualNote | None:
    t = d.terminal or TerminalSpec()
    lines = []
    for pt in d.ports:
        if pt.ip:
            cidr = ipaddress.ip_interface(pt.ip)
            gw = _gateway_for(p, d.site, cidr)
            lines.append(f"IP 地址 {cidr.ip}  子网掩码 {cidr.netmask}"
                         + (f"  网关 {gw}" if gw else ""))
        elif pt.vlan is not None:
            lines.append(f"接口 {pt.port} 接在 VLAN {pt.vlan} 上，IP 由 DHCP 自动获取")
    if t.ip and not t.dhcp:
        cidr = ipaddress.ip_interface(t.ip)
        gw = t.gateway or (None if d.model == 'Server' else _gateway_for(p, d.site, cidr))
        lines.append(f"IPv4 静态 {cidr.ip}/{cidr.network.prefixlen}"
                     + (f"  网关 {gw}" if gw else ""))
    elif t.dhcp:
        lines.append("IPv4 由 DHCP 自动获取（settings 已写入 .topo）")
    if t.ipv6:
        lines.append(f"IPv6 静态 {t.ipv6}" + (f"  网关 {t.ipv6_gateway}" if t.ipv6_gateway else ""))
    if not lines:
        return None
    return ManualNote(device=d.name, model=d.model, lines=lines)


def _gateway_for(p: Planning, site: str, iface: ipaddress.IPv4Interface) -> str:
    for s in p.sites:
        if s.code != site:
            continue
        for cidr in s.vlans.values():
            net = ipaddress.ip_network(cidr, strict=False)
            if iface.ip in net:
                return gateway_ip(cidr, s.gateway_host)
    return ""
