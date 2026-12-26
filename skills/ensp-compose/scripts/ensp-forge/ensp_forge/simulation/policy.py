"""按报文方向和接口调用规则。过滤 ACL 与 NAT 选择 ACL 的 deny 含义不同。"""

from dataclasses import dataclass
from ipaddress import IPv4Address
import re

from ..compiler.config import _acl_blocks, _internal_nets
from ..compiler.ipv6_acl import _parse_rule
from ..spec.model import NAT_ACL_BASE
from .fabric import Stop


@dataclass
class Packet:
    src: object
    dst: object
    protocol: str | None
    sport: int | None = None
    dport: int | None = None

    def reply(self):
        return Packet(self.dst, self.src, self.protocol, self.dport, self.sport)


def canonical(port):
    name = ''.join(port.lower().split())
    name = re.sub(r'^ge(?=\d)', 'gigabitethernet', name)
    return re.sub(r'^eth(?=\d)', 'ethernet', name)


def _matches(terms, advanced, packet):
    pending = False
    if advanced:
        proto, *terms = terms
        number = {'icmp': '1', 'tcp': '6', 'udp': '17', 'ospf': '89'}.get(packet.protocol)
        if packet.protocol is None:
            pending = proto != 'ip'
        elif proto not in ('ip', packet.protocol, number):
            if proto in ('icmp', 'udp', 'tcp', 'gre', 'ospf', 'igmp') or proto.isdecimal():
                return False
            return None
    while terms:
        key, *terms = terms
        if key in ('source', 'destination') and terms:
            addr, *terms = terms
            if addr == 'any':
                continue
            if addr == 'address-set' or not terms:
                return None
            wildcard, *terms = terms
            value = packet.src if key == 'source' else packet.dst
            mask = 0 if wildcard == '0' else int(IPv4Address(wildcard))
            if (int(value) ^ int(IPv4Address(addr))) & ~mask:
                return False
        elif key in ('source-port', 'destination-port') and len(terms) >= 2:
            port = packet.sport if key == 'source-port' else packet.dport
            op, arg, *terms = terms
            if not arg.isdecimal():
                return None
            n = int(arg)
            if op == 'range' and terms and terms[0].isdecimal():
                upper, *terms = terms
                if port is not None and not n <= port <= int(upper):
                    return False
            elif op in ('eq', 'lt', 'gt', 'neq'):
                if port is not None and not {'eq': port == n, 'lt': port < n, 'gt': port > n, 'neq': port != n}[op]:
                    return False
            else:
                return None
            pending |= port is None
        else:
            return None
    return None if pending else True


def _match(rules, number, packet):
    if packet.src.version == 6:
        for index, action, src, dst in sorted(_parse_rule(line) for line in rules):
            if (src is None or packet.src in src) and (dst is None or packet.dst in dst):
                return index, action
    else:
        ordered = []
        for line in rules:
            words = line.lower().split()[1:]
            index = int(words.pop(0)) if words[0].isdecimal() else None
            ordered.append((index, words))
        if all(i is not None for i, _ in ordered):
            ordered.sort()
        elif any(i is not None for i, _ in ordered):
            return None, 'unknown'
        for pos, (index, words) in enumerate(ordered, 1):
            matched = _matches(words[1:], number >= 3000, packet)
            rule = index if index is not None else f'auto-{pos}'
            if matched is None:
                return rule, 'unknown'
            if matched:
                return rule, words[0]
    return None, 'unmatched'


class Policy:
    def __init__(self, plan):
        self.internal = _internal_nets(plan)
        self.models = {d.name: d.model for d in plan.devices}
        self.rules = {}
        self.filters = {}
        self.exits = {}
        for d in plan.devices:
            for number, rules in _acl_blocks(plan, d, online=True).items():
                self.rules[d.name, 4, number] = rules
            for acl in d.ipv6_acls:
                self.rules[d.name, 6, acl.number] = acl.rules
            for version, bindings in [(4, d.acl_applies), (6, d.ipv6_acl_applies)]:
                for ap in bindings:
                    key = d.name, canonical(ap.interface), ap.direction, version
                    self.filters.setdefault(key, []).append(ap.acl)
            for nat in d.nat:
                self.exits.setdefault((d.name, canonical(nat.interface)), []).append(nat.acl or NAT_ACL_BASE)

    def _event(self, kind, name, port, direction, packet, bindings, trace):
        if len(bindings) != 1:
            raise Stop('unknown', name, port, '同一接口存在多个策略绑定')
        number = bindings[0]
        rule, action = _match(self.rules[name, packet.src.version, number], number, packet)
        event = dict(kind=kind, device=name, interface=port, direction=direction, acl=number,
                     rule=rule, action=action, source=str(packet.src), destination=str(packet.dst))
        trace.append(event)
        if action == 'unknown':
            raise Stop('unknown', name, port, f'ACL {number} 规则 {rule} 匹配信息不足或语法未建模')
        return event

    def filter(self, name, port, direction, packet, trace):
        bindings = self.filters.get((name, canonical(port), direction, packet.src.version))
        if bindings:
            event = self._event('acl', name, port, direction, packet, bindings, trace)
            if event['action'] == 'deny':
                if packet.src.version == 6 and self.models[name] == 'S5700':
                    raise Stop('unknown', name, port, 'S5700 IPv6 ACL 命中规划拒绝规则，实测曾放行，需验证转发')
                raise Stop('deny', name, port, f"ACL {event['acl']} rule {event['rule']} 拒绝")

    def has_nat(self, name, port, family):
        return family == 4 and (name, canonical(port)) in self.exits

    def translate(self, name, port, address, packet, trace, mappings):
        bindings = self.exits.get((name, canonical(port)))
        if packet.src.version != 4 or not bindings:
            return
        event = self._event('nat', name, port, 'outbound', packet, bindings, trace)
        if event['action'] == 'permit' and packet.src != address:
            if any(packet.dst in net for net in self.internal):
                event['violation'] = '内网目的地址发生源地址转换'
            mappings.append((name, port, address, packet.src))
            packet.src = address
        event['translated_source'] = str(packet.src)
