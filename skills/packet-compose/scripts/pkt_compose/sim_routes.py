"""Connected, static and converged IGP routes. Never consult intended flows."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, replace

from .sim_fabric import Fabric, Step, fail, unknown
from .sim_ios import Address, Interface, Node, Port, Process, Route, key


@dataclass
class Member:
    port: Port
    address: Interface
    process: Process
    area: str

    @property
    def instance(self):
        return self.port.device, self.process.proto, self.process.number

    @property
    def cost(self):
        if self.process.proto != 'ospf':
            return 1
        return self.port.cost or (64 if key(self.port.name).startswith('serial') else 1)


def _neighbors(a: Member, b: Member) -> bool:
    return (a.port.device != b.port.device and a.address.ip != b.address.ip
            and a.process.proto == b.process.proto and a.area == b.area
            and (a.process.proto != 'eigrp' or a.process.number == b.process.number)
            and a.process.active(a.port) and b.process.active(b.port))


class Routes:
    def __init__(self, fabric: Fabric):
        self.fabric = fabric
        self.table = {n.id: list(n.routes) for n in fabric.nodes.values()}
        self.unavailable: dict[str, list[tuple[Route, Step]]] = {ident: [] for ident in fabric.nodes}
        members, segments = {}, {}
        for n in fabric.nodes.values():
            if n.host:
                continue
            for port in n.ports.values():
                for a in port.addresses:
                    if a.version == 6 and a.ip.is_link_local:
                        continue
                    self.table[n.id].append(Route(a.network, 0, f'直连 {a}，前缀 {a.network}', out=key(port.name)))
                    if a.version != 4 or 4 not in n.routing:
                        continue
                    for process in n.processes.values():
                        area = process.area(port, a)
                        if area is None:
                            continue
                        member = Member(port, a, process, area)
                        members.setdefault(member.instance, []).append(member)
                        segments.setdefault(a.network, []).append(member)
        self._learn(members, segments)

    def _learn(self, members, segments):
        # The router process ID is local for OSPF. Neighbors still need a
        # common area, live common subnet, and bidirectional L2 reachability.
        edges = {instance: [] for instance in members}
        for segment in segments.values():
            for a in segment:
                for b in segment:
                    if not _neighbors(a, b):
                        continue
                    issue = None
                    for p, q in ((a.port, b.port), (b.port, a.port)):
                        last = self.fabric.path(p, q, 4)[-1]
                        if last.status:
                            issue = last
                            break
                    # Keep a failed edge only to diagnose prefixes that depended
                    # on it. Direct, static and alternate paths remain eligible.
                    rid = a.process.router_id
                    if not issue and a.process.proto == 'ospf' and rid is not None and rid == b.process.router_id:
                        issue = fail(a.port, 'ospf-router-id',
                                     f'{a.port.device}:{a.port.name} 与 {b.port.device}:{b.port.name} '
                                     f'的 OSPF router-id {rid} 冲突，无法建立邻接',
                                     '为两个进程设置不同的 router-id，核对 show ip ospf 和 show ip ospf neighbor')
                    if not issue and any(family == 4 for p in (a.port, b.port) for family, _ in p.acl):
                        issue = unknown(a.port, '邻接接口绑定 ACL，需确认路由更新报文双向通过')
                    edges[a.instance].append((a, b, issue))

        for origin, local in members.items():
            ident, proto, _ = origin
            for first, peer, initial in edges[origin]:
                # A broken adjacency is evidence only for prefixes that would
                # cross it. Do not attribute unrelated missing routes to it.
                queue = deque([(peer, first.cost, [ident], initial)])
                best = {}
                while queue:
                    current, cost, chain, issue = queue.popleft()
                    here = current.instance
                    state = here, issue.status if issue else ''
                    if (here == origin or best.get(state, float('inf')) <= cost or
                            proto == 'rip' and cost > 15):
                        continue
                    best[state] = cost
                    chain = chain + [current.port.device]
                    for m in (first, current):
                        proc = m.process
                        if proc.unknown or proc.summary or proto == 'rip' and proc.version != 2:
                            why = (proc.unknown or ['自动汇总或非 RIPv2'])[0]
                            issue = issue or unknown(m.port, f'{proto.upper()} 进程未支持 {why}', '核对实际路由表和 show ip protocols')
                    if any(m.area != current.area for m in members[here] + local):
                        issue = issue or unknown(current.port, 'OSPF 多区域路径需要核对实际路由表')
                    for m in members[here]:
                        blocked = issue or self.fabric.inactive(m.port, 4)
                        prefix = m.address.network
                        metric = cost + (m.cost if proto == 'ospf' else 0)
                        info = f'{proto.upper()} 稳态 {prefix}，{" → ".join(chain)}，下一跳 {peer.address.ip}'
                        route = Route(prefix, {'eigrp': 90, 'ospf': 110, 'rip': 120}[proto],
                                      info, peer.address.ip, key(first.port.name), metric)
                        if blocked:
                            self.unavailable[ident].append((route, blocked))
                        else:
                            self.table[ident].append(route)
                    for out, neighbor, fault in edges[here]:
                        if neighbor.port.device not in chain:
                            queue.append((neighbor, cost + out.cost, chain, issue or fault))

    def select(self, node: Node, dest: Address, ingress: Port, seen=()) -> Route | Step:
        if dest in seen or len(seen) > 24:
            return fail(ingress, 'route-loop', f'递归下一跳循环 {dest}', '修正静态路由下一跳')
        candidates = [r for r in self.table[node.id] if dest in r.prefix and r.distance < 255]
        # Reject unavailable connected interfaces before choosing a floating
        # route. Preserve the underlying fault for diagnosis if no route works.
        candidates.sort(key=lambda r: (-r.prefix.prefixlen, r.distance, r.metric))
        choice = None
        rejected = []
        for route in candidates:
            if choice and (choice.prefix != route.prefix or choice.distance != route.distance or
                           choice.metric != route.metric and choice.distance != 90):
                break
            if not route.out:
                result = self.select(node, route.via, ingress, seen + (dest,))
                if isinstance(result, Step):
                    if result.status == 'UNKNOWN':
                        return result
                    rejected.append(result)
                    continue
                route = replace(route, via=result.via or route.via, out=result.out,
                                evidence=f'{route.evidence}，解析下一跳依据 {result.evidence}')
            if route.out == 'null0':
                return fail(ingress, 'null-route', f'路由指向 Null0，{route.evidence}', '核对丢弃路由和目标前缀')
            out = node.ports.get(route.out)
            if not out:
                return unknown(ingress, f'出口接口未知，{route.evidence}')
            issue = self.fabric.inactive(out, dest.version)
            if issue:
                if issue.status == 'UNKNOWN':
                    return issue
                rejected.append(issue)
                continue
            if choice and (choice.out, choice.via) != (route.out, route.via):
                return unknown(out, f'多条候选路径 {choice.evidence} / {route.evidence}', '核对路由度量值、等价路径及实际出口')
            choice = route
        if dest.version == 4:
            for route, issue in self.unavailable[node.id]:
                if dest not in route.prefix:
                    continue
                if choice and (-choice.prefix.prefixlen, choice.distance) < (-route.prefix.prefixlen, route.distance):
                    continue
                if issue.status == 'UNKNOWN':
                    return issue
                rejected.append(issue)
        if dest.version == 4 and (not choice or choice.distance >= 90):
            for proc in node.processes.values():
                if proc.unknown:
                    return unknown(ingress, f'{proc.proto.upper()} 未支持的命令 {proc.unknown[0]}')
        if choice:
            return choice
        if rejected:
            return rejected[0]
        table = [str(r.prefix) for r in self.table[node.id] if r.prefix.version == dest.version]
        return fail(ingress, 'no-route', f'无匹配路由到 {dest}，已知前缀 {", ".join(dict.fromkeys(table)) or "无"}',
                    f'核对 IPv{dest.version} 路由表，补充到 {dest} 的有效路由或检查动态邻居与网络宣告')
