"""直连、静态路由和 OSPFv2 区域内稳定态路由。"""

from collections import defaultdict, deque
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network, ip_network
from itertools import combinations

from .fabric import Stop
from .policy import Packet


@dataclass(frozen=True)
class Route:
    prefix: object
    port: str
    via: object = None
    kind: str = 'connected'
    preference: int = 0
    cost: int = 0

    def rank(self):
        return -self.prefix.prefixlen, self.preference, self.cost

    def report(self):
        return dict(prefix=str(self.prefix), interface=self.port, next_hop=str(self.via) if self.via else None,
                    kind=self.kind, preference=self.preference, cost=self.cost)


class Routing:
    def __init__(self, fabric, withdrawals=()):
        self.fabric = fabric
        self.tables = defaultdict(list)
        self.adjacencies = []
        self.notes = []
        self.inactive = []
        self.uncertain = set()
        active = defaultdict(list)
        announced = defaultdict(set)
        for (name, port, family), addr in fabric.addresses.items():
            if name in fabric.hosts:
                continue
            if not fabric.active(name, port):
                self.inactive.append(dict(device=name, interface=port, prefix=str(addr.network)))
                continue
            self.tables[name].append(Route(addr.network, port))
            ospf = fabric.devices[name].ospf
            if family != 4 or not ospf:
                continue
            areas = {str(IPv4Address(int(a.area) if a.area.isdecimal() else a.area))
                     for a in ospf.areas if any(addr.ip in IPv4Network(n, strict=False) for n in a.networks)}
            if len(areas) > 1:
                self._unknown(name, f'{port} 同时匹配多个区域')
                continue
            if not areas:
                self.notes.append(dict(device=name, interface=port, reason=f'{addr.network} 未纳入 OSPF 宣告'))
            for area in areas:
                if port != 'LoopBack0':
                    active[addr.network].append((name, port, area, addr.ip))
                prefix = IPv4Network(f'{addr.ip}/32') if port == 'LoopBack0' else addr.network
                announced[name, area].add(prefix)
                if ospf.default_route_advertise:
                    announced[name, area].add(IPv4Network('0.0.0.0/0'))
        for d in fabric.devices.values():
            for static in d.routes:
                via = IPv4Address(static.next_hop) if static.next_hop else None
                ports = [r.port for r in self.tables[d.name] if r.kind == 'connected' and via in r.prefix] if via else []
                port = static.interface or (ports[0] if len(ports) == 1 else '')
                if any(row['device'] == d.name and (row['interface'] == port or
                       (not port and via and via in ip_network(row['prefix']))) for row in self.inactive):
                    continue
                pref = int(static.preference) if static.preference is not None else 60
                self.tables[d.name].append(Route(ip_network(static.dest, strict=False), port, via, 'static', pref))
        self._learn(active, announced, withdrawals)

    def _unknown(self, name, reason):
        self.uncertain.add(name)
        self.notes.append(dict(device=name, reason=reason))

    def _learn(self, active, announced, withdrawals):
        graph = defaultdict(list)
        for net, endpoints in active.items():
            for left, right in combinations(endpoints, 2):
                a, b = left[0], right[0]
                if a == b:
                    continue
                try:
                    self.fabric.path(left[:2], right[:2])
                    self.fabric.path(right[:2], left[:2])
                except Stop as exc:
                    if exc.detail['kind'] == 'unknown':
                        for name in (a, b):
                            self._unknown(name, str(exc))
                    else:
                        self.notes.append(exc.detail)
                    continue
                if left[2] != right[2]:
                    self.notes.append(dict(device=a, peer=b, reason=f'{net} OSPF 区域不一致'))
                    continue
                rid = self.fabric.devices[a].ospf.router_id
                if rid and rid == self.fabric.devices[b].ospf.router_id:
                    self.notes.append(dict(device=a, peer=b, reason='OSPF router-id 重复'))
                    continue
                try:
                    for src, dst in ((left, right), (right, left)):
                        for address in (IPv4Address('224.0.0.5'), IPv4Address('224.0.0.6'), dst[3]):
                            packet = Packet(src[3], address, 'ospf')
                            self.fabric.control(src[:2], dst[:2], packet, 'OSPF')
                except Stop as exc:
                    self.uncertain.update((a, b))
                    self.notes.append(exc.detail)
                    continue
                area = left[2]
                self.adjacencies.append(dict(device=a, interface=left[1], peer=b, peer_interface=right[1],
                                             area=area, network=str(net)))
                graph[a, area].append((b, left[1], right[3]))
                graph[b, area].append((a, right[1], left[3]))

        # 规划未提供接口 cost。按单位开销遍历，保留等价的不同首跳。
        for (source, area), neighbors in graph.items():
            queue = deque((peer, port, via, 1) for peer, port, via in neighbors)
            seen = set()
            best = {}
            while queue:
                name, port, via, cost = queue.popleft()
                key = name, port, via
                if name == source or key in seen or cost > best.get(name, cost):
                    continue
                seen.add(key)
                best[name] = cost
                if name in self.uncertain:
                    self.uncertain.add(source)
                if any(dev == name and other != area for dev, other in announced):
                    self._unknown(source, f'{name} 涉及跨区域路由')
                for prefix in sorted(announced[name, area]):
                    if prefix in announced[source, area]:
                        continue
                    default = prefix.prefixlen == 0
                    self.tables[source].append(Route(prefix, port, via, 'ospf-default' if default else 'ospf',
                                                     150 if default else 10, cost + int(not default)))
                for peer, _, _ in graph[name, area]:
                    queue.append((peer, port, via, cost + 1))
        for device, prefix, hop in withdrawals:
            routes = self.tables[device]
            matches = [r for r in routes if r.prefix == prefix and r.kind != 'connected'
                       and (hop is None or r.via == hop)]
            if not matches:
                raise ValueError(f'{device} 没有匹配的非直连路由 {prefix}')
            rank = min(r.rank() for r in matches)
            routes[:] = [r for r in routes if r not in matches or r.rank() != rank]
        for name, routes in self.tables.items():
            best = {}
            for r in sorted(dict.fromkeys(routes), key=Route.rank):
                group = best.setdefault(r.prefix, [])
                if not group or group[0].rank() == r.rank():
                    group.append(r)
            self.tables[name] = [r for group in best.values() for r in group]

    def lookup(self, name, target):
        candidates = [r for r in self.tables[name] if target in r.prefix]
        if target.version == 4 and name in self.uncertain and (not candidates or candidates[0].kind != 'connected'):
            raise Stop('unknown', name, '', 'OSPF 拓扑存在不确定性，需核对路由表')
        if not candidates:
            for row in self.inactive:
                if row['device'] == name and target in ip_network(row['prefix']):
                    raise Stop('no_route', name, row['interface'], f'直连接口未接通，无法到达 {target}')
            raise Stop('no_route', name, '', f'无到 {target} 的路由')
        selected = candidates[0]
        if any(r.rank() == selected.rank() and (r.port, r.via) != (selected.port, selected.via)
               for r in candidates[1:]):
            raise Stop('unknown', name, '', f'{target} 有等价路径，实际选路待验')
        if selected.port == 'NULL0':
            raise Stop('no_route', name, selected.port, f'{target} 命中黑洞路由')
        if not selected.port or (name, selected.port, target.version) not in self.fabric.addresses:
            raise Stop('unknown', name, selected.port, '递归下一跳或出接口未解析')
        if selected.via and selected.via not in self.fabric.addresses[name, selected.port, target.version].network:
            raise Stop('unknown', name, selected.port, '下一跳不在出接口直连网段')
        return selected
