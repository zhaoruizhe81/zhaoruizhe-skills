"""First-match IOS ACLs and per-conversation inside source NAT."""
from __future__ import annotations

from dataclasses import dataclass, replace
from ipaddress import IPv4Address, ip_address, ip_network

from .sim_fabric import Step, fail, unknown
from .sim_ios import Address, Node, Port, key, wildcard_matches


SERVICES = {'http': ('tcp', 80), 'dns': ('udp', 53), 'ftp': ('tcp', 21)}
PORTS = {'ftp-data': 20, 'ftp': 21, 'ssh': 22, 'telnet': 23, 'smtp': 25, 'domain': 53,
         'dns': 53, 'bootps': 67, 'bootpc': 68, 'www': 80, 'http': 80, 'https': 443, 'ntp': 123}


@dataclass(frozen=True)
class Packet:
    src: Address
    dst: Address
    protocol: str
    sport: int | None
    dport: int | None
    reply: bool = False

    def reverse(self):
        return Packet(self.dst, self.src, self.protocol, self.dport, self.sport, not self.reply)

    def describe(self):
        ports = ''
        if self.protocol in ('tcp', 'udp'):
            ports = f'，端口 {self.sport or "待定"} → {self.dport or "待定"}'
        return f'{self.protocol} {self.src} → {self.dst}{ports}'


def _address(w: list, addr: Address) -> bool:
    value = w.pop(0)
    if value in ('any', f'any{addr.version}'):
        return True
    if value == 'host':
        return addr == ip_address(w.pop(0))
    if '/' in value:
        return addr in ip_network(value, strict=False)
    if addr.version == 4 and w and '.' in w[0]:
        return wildcard_matches(addr, value, w.pop(0))
    return addr == ip_address(value)


def _number(value: str) -> int:
    n = int(value) if value.isdigit() else PORTS.get(value, 0)
    if not 0 < n < 65536:
        raise ValueError(value)
    return n


def _port(w: list, port: int | None) -> bool | None:
    if not w or w[0] not in ('eq', 'neq', 'lt', 'gt', 'range'):
        return True
    op = w.pop(0)
    low = _number(w.pop(0))
    high = _number(w.pop(0)) if op == 'range' else low
    if port is None:
        return None
    return {'eq': port == low, 'neq': port != low, 'lt': port < low,
            'gt': port > low, 'range': low <= port <= high}[op]


def _matches(standard: bool, rule: str, pkt: Packet) -> bool | None:
    w = rule.split()
    action = w.pop(0)
    if action == 'remark':
        return False
    if action not in ('permit', 'deny'):
        return None
    if w and w[-1] in ('log', 'log-input'):
        w.pop()
    if standard:
        match = _address(w, pkt.src)
        return None if match and w else match
    proto = w.pop(0)
    if proto not in ('ip', 'ipv6', 'icmp', 'icmp6', 'icmpv6', 'tcp', 'udp'):
        return None
    if proto in ('icmp6', 'icmpv6') or proto == 'icmp' and pkt.src.version == 6:
        proto = 'icmp6'
    if proto not in ('ip', 'ipv6', pkt.protocol) or not _address(w, pkt.src):
        return False
    src_port = _port(w, pkt.sport)
    if src_port is False or not _address(w, pkt.dst):
        return False
    dst_port = _port(w, pkt.dport)
    if dst_port is False:
        return False
    if proto in ('icmp', 'icmp6') and w in (['echo'], ['echo-request'], ['echo-reply']):
        if (w.pop() == 'echo-reply') != pkt.reply:
            return False
    if proto == 'tcp' and w == ['established']:
        w.pop()
        if not pkt.reply:
            return False
    return None if w or src_port is None or dst_port is None else True


def _lookup(node: Node, name: str, pkt: Packet) -> tuple[bool | None, str]:
    rules = node.lists.get((pkt.src.version, name))
    if not rules:
        return None, f'ACL {name} 缺失或为空'
    for sequence, (standard, text) in sorted(rules.items()):
        try:
            matched = _matches(standard, text, pkt)
        except (IndexError, ValueError):
            matched = None
        if matched is False:
            continue
        return (None if matched is None else text.startswith('permit ')), f'ACL {name} 序号 {sequence} {text}'
    return False, f'ACL {name} 未命中，隐式 deny'


def check_acl(node: Node, port: Port, side: str, pkt: Packet) -> Step | None:
    name = port.acl.get((pkt.src.version, side))
    if not name:
        return None
    permitted, rule = _lookup(node, name, pkt)
    evidence = f'{side} {rule}，{pkt.describe()}'
    if permitted is None:
        return unknown(port, f'ACL 条件或端口未确定，{evidence}', '核对端口、show access-lists 及接口绑定方向')
    if not permitted:
        return fail(port, 'acl', evidence, '核对 ACL 首条匹配规则、绑定方向和规则顺序，按需求调整后复测同目标对照')
    return Step(port, 'acl', evidence)


@dataclass(frozen=True)
class Binding:
    inside: Address
    outside: Address
    protocol: str = ''
    local: int | None = None
    public: int | None = None


def _static(command: str) -> Binding:
    w = command.split()[5:]
    if w[-1:] == ['extendable']:
        w.pop()
    if len(w) == 2:
        return Binding(IPv4Address(w[0]), IPv4Address(w[1]))
    if len(w) == 5 and w[0] in ('tcp', 'udp'):
        return Binding(IPv4Address(w[1]), IPv4Address(w[3]), w[0], _number(w[2]), _number(w[4]))
    raise ValueError(command)


class NAT:
    """Each call to simulate owns its state. No pre-existing PAT sessions."""

    def __init__(self, nodes: dict[str, Node]):
        self.aliases = {}
        self.bindings = {}
        self.overload = {}
        self.unsupported = {}
        self.sessions = {}
        for node in nodes.values():
            for cmd in node.nat:
                if cmd.startswith('ip nat inside source static '):
                    try:
                        entry = _static(cmd)
                    except ValueError:
                        self.unsupported[node.id] = cmd
                        continue
                    self.bindings.setdefault(node.id, []).append((entry, cmd))
                    for port in node.ports.values():
                        if port.nat == 'outside' and any(entry.outside in a.network for a in port.ips(4)):
                            self.aliases.setdefault(entry.outside, set()).add(port)
                elif cmd.startswith('ip nat inside source list ') and len(cmd.split()) == 9 and cmd.endswith(' overload'):
                    self.overload.setdefault(node.id, []).append(cmd)
                else:
                    self.unsupported[node.id] = cmd

    def translate(self, node: Node, port: Port, pkt: Packet, inbound: bool) -> tuple[Packet, Step | None]:
        if pkt.src.version != 4 or port.nat != 'outside' or not node.nat:
            return pkt, None
        if node.id in self.unsupported:
            return pkt, unknown(port, f'NAT 规则未支持 {self.unsupported[node.id]}', '核对 show ip nat translations')
        session = self.sessions.get(node.id)
        if pkt.reply and session:
            was_inbound, before, after = session
            if inbound == was_inbound:
                return pkt, None
            if pkt != after.reverse():
                return pkt, unknown(port, '回程与先前 NAT 会话不匹配', '核对回程路径和 show ip nat translations')
            result = before.reverse()
            return result, Step(port, 'nat', f'逆向 NAT {pkt.describe()} 转为 {result.describe()}')

        matches = []
        address = pkt.dst if inbound else pkt.src
        number = pkt.dport if inbound else pkt.sport
        for entry, cmd in self.bindings.get(node.id, []):
            if (entry.outside if inbound else entry.inside) != address:
                continue
            if entry.protocol:
                if pkt.protocol != entry.protocol:
                    continue
                if number is None:
                    return pkt, unknown(port, f'NAT 端口待定 {cmd}', '指定业务端口或核对实际会话端口')
                if (entry.public if inbound else entry.local) != number:
                    continue
            result = (replace(pkt, dst=entry.inside, dport=entry.local or pkt.dport) if inbound else
                      replace(pkt, src=entry.outside, sport=entry.public or pkt.sport))
            matches.append((result, cmd))
        if len(matches) > 1:
            return pkt, unknown(port, f'NAT 映射冲突 {address}')
        if not inbound and not matches:
            for cmd in self.overload.get(node.id, []):
                w = cmd.split()
                permit, evidence = _lookup(node, w[5], pkt)
                if permit is None:
                    return pkt, unknown(port, f'NAT 选择条件未知 {evidence}')
                if permit:
                    outside = node.ports.get(key(w[7]))
                    if not outside or not outside.ips(4) or w[6] != 'interface':
                        return pkt, unknown(port, f'NAT 外部地址未知 {cmd}')
                    matches.append((replace(pkt, src=outside.ips(4)[0].ip, sport=None), f'{cmd}，{evidence}'))
                    break
        if matches:
            result, cmd = matches[0]
            self.sessions[node.id] = inbound, pkt, result
            return result, Step(port, 'nat', f'{cmd}，{pkt.describe()} 转为 {result.describe()}')
        if (inbound and address in self.aliases and
                (pkt.protocol in ('tcp', 'udp') or not any(a.ip == address for a in port.ips(4)))):
            return pkt, fail(port, 'nat-miss', f'NAT 未映射 {pkt.protocol} {address} 端口 {number}',
                             '核对外部地址、协议和静态端口映射')
        return pkt, None
