"""Read forwarding state from running IOS and the observed endpoint fields only."""
from __future__ import annotations

from dataclasses import dataclass, field
from ipaddress import (IPv4Address, IPv6Address, IPv4Interface, IPv6Interface,
                       IPv4Network, IPv6Network, ip_address, ip_interface, ip_network)
import re


Address = IPv4Address | IPv6Address
Network = IPv4Network | IPv6Network
Interface = IPv4Interface | IPv6Interface


def key(name: str) -> str:
    """Normalize IOS abbreviations for lookup, keeping display names on Port."""
    s = name.replace(' ', '').lower()
    short = {'f': 'fastethernet', 'fa': 'fastethernet', 'g': 'gigabitethernet',
             'gi': 'gigabitethernet', 'e': 'ethernet', 'eth': 'ethernet',
             's': 'serial', 'se': 'serial', 'lo': 'loopback', 'vl': 'vlan',
             'te': 'tengigabitethernet'}
    return re.sub(r'^[a-z]+(?=\d)', lambda m: short.get(m[0], m[0]), s)


def wildcard_matches(ip: Address, base: str, wildcard: str) -> bool:
    return not ((int(ip) ^ int(IPv4Address(base))) & ~int(IPv4Address(wildcard)))


def _vlans(spec: str) -> set[int]:
    if spec == 'all':
        return set(range(1, 4095))
    if spec == 'none':
        return set()
    result = set()
    for item in spec.split(','):
        a, _, b = item.partition('-')
        lo, hi = int(a), int(b or a)
        if not 1 <= lo <= hi <= 4094:
            raise ValueError(spec)
        result.update(range(lo, hi + 1))
    return result


@dataclass(eq=False)
class Port:
    device: str
    name: str
    bridge: bool = False
    shutdown: bool = False
    access: int = 1
    trunk: bool = False
    native: int = 1
    allowed: set[int] | None = None
    dot1q: int | None = None
    untagged: bool = False
    encapsulation: str = 'hdlc'
    clock: int | None = None
    addresses: list[Interface] = field(default_factory=list)
    acl: dict[tuple[int, str], str] = field(default_factory=dict)
    nat: str = ''
    ospf: tuple[str, str] | None = None
    cost: int | None = None
    unknown: list[str] = field(default_factory=list)

    @property
    def svi(self) -> int | None:
        match = re.fullmatch(r'vlan(\d+)', key(self.name))
        return int(match[1]) if match else None

    def ips(self, family: int) -> list[Interface]:
        return [a for a in self.addresses if a.version == family]


@dataclass(frozen=True)
class Route:
    prefix: Network
    distance: int
    evidence: str
    via: Address | None = None
    out: str = ''
    metric: int = 0


@dataclass
class Process:
    proto: str
    number: str
    router_id: IPv4Address | None = None
    networks: list[tuple[str, str, str]] = field(default_factory=list)
    passive: dict[str, bool] = field(default_factory=dict)
    version: int = 1
    summary: bool = False
    unknown: list[str] = field(default_factory=list)

    def area(self, port: Port, address: Interface) -> str | None:
        if self.proto == 'ospf' and port.ospf:
            return port.ospf[1] if self.number == port.ospf[0] else None
        for base, wildcard, area in self.networks:
            if wildcard_matches(address.ip, base, wildcard):
                return area
        return None

    def active(self, port: Port) -> bool:
        return not self.passive.get(key(port.name), self.passive.get('default', False))


@dataclass
class Node:
    data: dict
    switch: bool
    host: bool
    routing: set[int]
    ports: dict[str, Port] = field(default_factory=dict)
    routes: list[Route] = field(default_factory=list)
    processes: dict[tuple[str, str], Process] = field(default_factory=dict)
    lists: dict[tuple[int, str], dict[int, tuple[bool, str]]] = field(default_factory=dict)
    nat: list[str] = field(default_factory=list)
    disabled: set[int] = field(default_factory=set)
    unknown: list[str] = field(default_factory=list)
    gateway: str = ''
    nic: Port | None = None

    @property
    def id(self) -> str:
        return self.data['id']

    def port(self, name: str) -> Port:
        ident = key(name)
        if ident not in self.ports:
            bridge = self.switch and not ident.startswith(('vlan', 'loopback'))
            self.ports[ident] = Port(self.id, name, bridge)
        return self.ports[ident]


def _route(cmd: str) -> Route:
    w = cmd.split()
    v4 = w[0] == 'ip'
    prefix = ip_network(f'{w[2]}/{w[3]}' if v4 else w[2])
    rest = w[4 if v4 else 3:]
    out = ''
    via = None
    if rest[0][0].isalpha() and ':' not in rest[0]:
        out = key(rest.pop(0))
    if rest and (':' in rest[0] or '.' in rest[0]):
        via = ip_address(rest.pop(0))
    distance = int(rest.pop(0)) if rest and rest[0].isdigit() else 1
    if (rest or not (out or via) or not 1 <= distance <= 255 or
            prefix.version != (4 if v4 else 6) or via and via.version != prefix.version):
        raise ValueError(cmd)
    return Route(prefix, distance, cmd, via, out)


def _port_command(p: Port, cmd: str) -> None:
    w = cmd.split()
    if cmd in ('shutdown', 'shut', 'no shut', 'no shutdown'):
        p.shutdown = not cmd.startswith('no ')
    elif cmd in ('switchport', 'no switchport'):
        p.bridge = cmd == 'switchport'
    elif cmd in ('switchport mode trunk', 'switchport mode access'):
        p.bridge, p.trunk = True, w[-1] == 'trunk'
    elif cmd.startswith('switchport access vlan '):
        p.access = int(w[3])
    elif cmd.startswith('switchport trunk native vlan '):
        p.native = int(w[4])
    elif cmd.startswith('switchport trunk allowed vlan '):
        op = w[4] if w[4] in ('add', 'remove', 'except') else ''
        values = _vlans(''.join(w[5:] if op else w[4:]))
        if op in ('add', 'remove'):
            current = _vlans('all') if p.allowed is None else p.allowed
            p.allowed = current | values if op == 'add' else current - values
        else:
            p.allowed = _vlans('all') - values if op else values
    elif cmd.startswith('encapsulation dot1q ') and w[3:] in ([], ['native']):
        p.dot1q, p.untagged = int(w[2]), len(w) == 4
    elif cmd in ('encapsulation ppp', 'encapsulation hdlc'):
        p.encapsulation = w[1]
    elif cmd.startswith('clock rate '):
        p.clock = int(w[2])
    elif cmd == 'no clock rate':
        p.clock = 0
    elif cmd == 'no ip address':
        p.addresses = p.ips(6)
    elif cmd.startswith('ip address ') and (len(w) == 3 and '/' in w[2] or len(w) in (4, 5)):
        addr = IPv4Interface(w[2] if '/' in w[2] else f'{w[2]}/{w[3]}')
        if len(w) == 5 and w[4] != 'secondary':
            raise ValueError(cmd)
        p.addresses = (p.addresses + [addr] if w[-1] == 'secondary' else p.ips(6) + [addr])
    elif cmd == 'no ipv6 address':
        p.addresses = p.ips(4)
    elif cmd.startswith('ipv6 address ') and (len(w) == 3 and '/' in w[2] or w[3:] == ['link-local']):
        addr = IPv6Interface(w[2] + ('/64' if w[-1] == 'link-local' else ''))
        if addr not in p.addresses:
            p.addresses.append(addr)
    elif cmd.startswith(('ip access-group ', 'ipv6 traffic-filter ')) and w[3:] in (['in'], ['out']):
        p.acl[4 if w[0] == 'ip' else 6, w[3]] = w[2]
    elif cmd in ('ip nat inside', 'ip nat outside'):
        p.nat = w[2]
    elif cmd.startswith('ip ospf cost '):
        p.cost = int(w[3])
    elif cmd.startswith('ip ospf ') and len(w) == 5 and w[3] == 'area':
        p.ospf = (w[2], w[4])
    elif (cmd not in ('duplex auto', 'speed auto', 'spanning-tree portfast', 'ipv6 enable',
                      'switchport trunk encapsulation dot1q', 'switchport nonegotiate',
                      'no ip redirects', 'no ip directed-broadcast', 'no ip unreachables')
          and not cmd.startswith(('description ', 'mac-address ', 'ip helper-address '))):
        p.unknown.append(cmd)


def _process_command(proc: Process, cmd: str) -> None:
    w = cmd.split()
    if w[0] == 'network':
        base = str(IPv4Address(w[1]))
        if proc.proto == 'ospf':
            if len(w) != 5 or w[3] != 'area':
                raise ValueError(cmd)
            wildcard, area = str(IPv4Address(w[2])), w[4]
        elif len(w) == 3 and proc.proto == 'eigrp':
            wildcard, area = str(IPv4Address(w[2])), ''
        elif len(w) == 2:
            first = int(base.split('.')[0])
            wildcard = '0.255.255.255' if first < 128 else '0.0.255.255' if first < 192 else '0.0.0.255'
            area = ''
        else:
            raise ValueError(cmd)
        proc.networks.append((base, wildcard, area))
    elif cmd.startswith(('passive-interface ', 'no passive-interface ')):
        proc.passive[key(w[-1])] = w[0] != 'no'
    elif cmd in ('version 1', 'version 2'):
        proc.version = int(w[1])
    elif cmd in ('auto-summary', 'no auto-summary'):
        proc.summary = w[0] != 'no'
    elif proc.proto == 'ospf' and w[0] == 'router-id' and len(w) == 2:
        proc.router_id = IPv4Address(w[1])
    elif proc.proto == 'ospf' and cmd == 'no router-id':
        proc.router_id = None
    elif cmd != 'log-adjacency-changes' and not cmd.startswith('eigrp router-id '):
        proc.unknown.append(cmd)


def _acl(node: Node, family: int, name: str, standard: bool, rule: str) -> None:
    entries = node.lists.setdefault((family, name), {})
    first, _, text = rule.partition(' ')
    sequence = int(first) if first.isdigit() else max(entries, default=0) + 10
    entries[sequence] = (standard, text if first.isdigit() else rule)


def _parse(node: Node, lines: list[str]) -> None:
    context = None
    for line in lines:
        cmd = ' '.join(line.lower().split())
        if not cmd:
            continue
        w = cmd.split()
        try:
            if cmd.startswith('!') or cmd in ('exit', 'end'):
                context = None
            elif cmd.startswith(('interface range ', 'int range ')):
                context = None
                node.unknown.append(cmd)
            elif cmd.startswith(('interface ', 'int ')):
                context = node.port(line.split(None, 1)[1].strip())
            elif cmd in ('ip routing', 'no ip routing', 'ipv6 unicast-routing', 'no ipv6 unicast-routing'):
                context = None
                family = 6 if 'ipv6' in w else 4
                if w[0] == 'no':
                    node.routing.discard(family)
                else:
                    node.routing.add(family)
            elif cmd.startswith('ip default-gateway '):
                context = None
                node.gateway = str(IPv4Address(w[2]))
            elif cmd.startswith(('ip route ', 'ipv6 route ')):
                context = None
                node.routes.append(_route(cmd))
            elif cmd.startswith('router '):
                context = None
                if w[1] not in ('ospf', 'rip', 'eigrp'):
                    raise ValueError(cmd)
                pair = (w[1], '' if w[1] == 'rip' else w[2])
                context = node.processes.setdefault(pair, Process(*pair))
            elif cmd.startswith('ip nat inside source '):
                context = None
                node.nat.append(cmd)
            elif cmd.startswith('access-list '):
                context = None
                num = int(w[1])
                _acl(node, 4, w[1], num < 100 or 1300 <= num <= 1999, ' '.join(w[2:]))
            elif cmd.startswith(('ip access-list standard ', 'ip access-list extended ', 'ipv6 access-list ')):
                context = (4 if w[0] == 'ip' else 6, w[-1], w[2] == 'standard')
                node.lists.setdefault(context[:2], {})
            elif cmd.startswith('vlan '):
                context = _vlans(''.join(w[1:]))
                node.disabled.difference_update(context)
            elif cmd.startswith(('line ', 'ip dhcp pool ')):
                context = w[0]
            elif isinstance(context, Process) and cmd in ('version 1', 'version 2'):
                _process_command(context, cmd)
            elif (cmd.startswith(('hostname ', 'version ', 'ip dhcp excluded-address ', 'ip flow-export ',
                                  'service timestamps ', 'no service timestamps ', 'enable secret ',
                                  'username ', 'ip domain-name ', 'spanning-tree mode '))
                  or cmd in ('ip cef', 'no ip cef', 'ipv6 cef', 'no ipv6 cef', 'ip classless',
                             'service password-encryption', 'no service password-encryption',
                             'spanning-tree extend system-id', 'no ip domain-lookup')):
                context = None
            elif isinstance(context, Port):
                _port_command(context, cmd)
            elif isinstance(context, Process):
                _process_command(context, cmd)
            elif isinstance(context, tuple):
                _acl(node, *context, cmd)
            elif isinstance(context, set) and cmd in ('shutdown', 'state suspend'):
                node.disabled.update(context)
            elif isinstance(context, set) and (cmd.startswith('name ') or cmd in ('state active', 'no shutdown')):
                if not cmd.startswith('name '):
                    node.disabled.difference_update(context)
            elif context == 'line' and cmd.startswith(('login', 'transport ', 'password ', 'exec-timeout ',
                                                       'logging synchronous', 'access-class ')):
                continue
            elif context == 'ip' and cmd.startswith(('network ', 'default-router ', 'dns-server ',
                                                     'domain-name ', 'lease ', 'option ')):
                continue
            else:
                node.unknown.append(cmd)
        except (IndexError, ValueError):
            (context if isinstance(context, (Port, Process)) else node).unknown.append(cmd)


def read_node(device: dict, index: int, connected: list[str]) -> Node:
    kind, model = device.get('kind', '').lower(), device.get('model', '').lower()
    switch = 'switch' in kind or model.startswith(('295', '296', '356', '365', 'switch-'))
    host = (not switch and kind != 'router' and
            (kind in ('pc', 'server', 'laptop', 'printer', 'host') or
             model.startswith(('pc-', 'server-', 'laptop-', 'printer-')) or
             not device.get('ios') and ('ip' in device or 'ipv6' in device)))
    node = Node(device, switch, host, set() if host or switch else {4})
    for name in device.get('ports', []) + connected:
        node.port(name)
    if not host:
        if not device.get('ios'):
            node.unknown.append('缺少运行配置 ios')
        _parse(node, device.get('ios') or [])
        return node

    wired = [n for n in connected if 'ethernet' in key(n)] or connected
    node.nic = node.port((wired or device.get('ports') or ['FastEthernet0'])[0])
    if len(wired) > 1:
        node.unknown.append('多网卡终端缺少地址与端口的对应关系')
    if device.get('wireless') and not wired:
        node.unknown.append('无线关联状态未知')
    for family, attr in ((4, 'lease' if device.get('ip') == 'dhcp' else 'ip'), (6, 'ipv6')):
        value = device.get(attr)
        if not value or value in ('dhcp', 'auto', 'slaac'):
            continue
        try:
            if not isinstance(value, str) or '/' not in value:
                raise ValueError
            addr = ip_interface(value)
            if (addr.version != family or addr.ip.is_unspecified or addr.ip.is_multicast or
                    family == 4 and addr.network.prefixlen < 31 and
                    addr.ip in (addr.network.network_address, addr.network.broadcast_address)):
                raise ValueError
        except ValueError:
            raise ValueError(f'devices[{index}].{attr} 需要 IPv{family} 单播地址和前缀长度') from None
        node.nic.addresses.append(addr)
    return node
