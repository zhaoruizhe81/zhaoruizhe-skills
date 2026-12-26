"""有向二层转发图。桥内节点按本地 VLAN 区分，链路上传递实际标签。"""

from collections import defaultdict, deque
from dataclasses import asdict, dataclass
from ipaddress import IPv4Address, ip_address, ip_interface

from ..compiler.config import _v6_gateway
from ..compiler.topo import _gateway_for
from ..spec.lint import _interfaces, _ipv4_gateways
from ..spec.model import TerminalSpec


class Stop(Exception):
    def __init__(self, kind, device, interface, reason):
        super().__init__(reason)
        self.detail = dict(kind=kind, device=device, interface=interface, reason=reason)
        self.path = []


@dataclass(frozen=True)
class Wire:
    device: str
    out_port: str
    peer: str
    in_port: str
    tag: int | None
    vlan: int | None
    peer_vlan: int | None


class Fabric:
    def __init__(self, plan):
        from .policy import Policy
        self.policy = Policy(plan)
        self.devices = {d.name: d for d in plan.devices}
        self.ports = {(d.name, pt.port): pt for d in plan.devices for pt in d.ports}
        self.links = defaultdict(list)
        self.edges = defaultdict(list)
        self.hosts = {}
        self.nodes = {}
        self.addresses = {}
        self.owners = {}
        self.gateways = {}
        self.leases = {}
        self.paths = {}
        self.pools = {}
        self.conflicts = []
        for link in plan.links:
            self.links[link.a].append((link.a_port, link.b, link.b_port))
            self.links[link.b].append((link.b_port, link.a, link.a_port))
        for d in plan.devices:
            name = d.name
            if d.spec.category == 'terminal':
                self.hosts[name] = self.links[name][0][0] if len(self.links[name]) == 1 else ''
                port = self.hosts[name]
                t = d.terminal or TerminalSpec()
                if not t.dhcp and t.ip:
                    addr = ip_interface(t.ip)
                    self.assign(name, port, addr)
                    gw = t.gateway or (d.model != 'Server' and _gateway_for(plan, d.site, addr))
                    if gw and gw != '0.0.0.0':
                        self.gateways[name, 4] = ip_address(gw)
                if t.ipv6 and not t.dhcpv6:
                    self.assign(name, port, ip_interface(t.ipv6))
                    if t.ipv6_gateway and t.ipv6_gateway != '::':
                        self.gateways[name, 6] = ip_address(t.ipv6_gateway)
                continue
            for port, addr in _interfaces(plan, d).items():
                self.assign(name, port, addr)
            for port, iface in _ipv4_gateways(d):
                if iface.dhcp and d.dhcp_enable:
                    self.pools[name, port] = iface.dhcp_exclude
            for iface in (*d.svis, *d.subinterfaces):
                port = (f'{iface.port}.{iface.vlan}' if hasattr(iface, 'port')
                        else f'Vlanif{iface.vlan}')
                if port.startswith('Vlanif'):
                    self.nodes[name, port] = (name, iface.vlan)
                if d.ipv6:
                    addr = iface.ipv6 or _v6_gateway(plan, iface.site, iface.vlan)
                    if addr:
                        self.assign(name, port, ip_interface(addr))
        self._wire()
        self._dhcp()

    def assign(self, name, port, addr):
        self.addresses[name, port, addr.version] = addr
        self.owners[addr.ip] = (name, port)
        self.nodes.setdefault((name, port), (name, port))

    def _port(self, name, port):
        """返回本地节点 → 出站标签、入站标签 → 本地节点。None 是无标签帧。"""
        d = self.devices[name]
        pt = self.ports.get((name, port))
        if pt and pt.type == 'unused':
            return {}, {}
        if d.spec.category in ('switch', 'ac') and (not pt or pt.type != 'routed'):
            if not pt or pt.type == 'access':
                vid = pt.vlan if pt else 1
                return {vid: None}, {None: vid, vid: vid}
            native = pt.pvid or 1
            tags = sorted(set(pt.allow) | {1})  # 配置未 undo 默认 VLAN 1
            outbound = {v: v for v in tags}
            inbound = outbound.copy()
            if native in tags:
                inbound[None] = native
                if pt.type == 'trunk':
                    outbound[native] = None
            if pt.type == 'hybrid':
                outbound[1] = None
            return outbound, inbound
        outbound = {f'{port}.{i.vlan}': i.vlan for i in d.subinterfaces if i.port == port}
        if (name, port) in self.nodes or name in self.hosts:
            outbound[port] = None
        return outbound, {tag: key for key, tag in outbound.items()}

    def active(self, name, port):
        if port == 'LoopBack0':
            return True
        local = self.nodes[name, port][1]
        for out, peer, other in self.links[name]:
            remote = self.ports.get((peer, other))
            if remote and remote.type == 'unused':
                continue
            if local in self._port(name, out)[0]:
                return True
        return False

    def _wire(self):
        for name, peers in self.links.items():
            for port, peer, other in peers:
                send, _ = self._port(name, port)
                _, recv = self._port(peer, other)
                for local, tag in send.items():
                    if tag not in recv:
                        continue
                    remote = recv[tag]
                    wire = Wire(name, port, peer, other, tag,
                                local if isinstance(local, int) else None,
                                remote if isinstance(remote, int) else None)
                    self.edges[name, local].append(((peer, remote), wire))

    @staticmethod
    def _walk(previous, node):
        path = []
        while previous[node] is not None:
            node, edge = previous[node]
            path.append(edge)
        return path[::-1]

    def _search(self, start, end, skip=None):
        queue = deque([start])
        previous = {start: None}
        while queue:
            node = queue.popleft()
            if node == end:
                return self._walk(previous, node), previous
            for peer, edge in self.edges.get(node, ()):
                if peer in previous or edge == skip:
                    continue
                if previous[node] and previous[node][1].in_port == edge.out_port:
                    continue
                previous[peer] = node, edge
                queue.append(peer)
        return None, previous

    def _blocked(self, reached, end):
        # 沿物理拓扑反查离目标最近的可达节点，定位被拒的出端或入端。
        queue = deque([(end[0], None)])
        seen = {end[0]}
        while queue:
            name, towards = queue.popleft()
            for dev, local in reached:
                if dev != name:
                    continue
                path = self._walk(reached, (dev, local))
                mismatch = next((w for w in path if w.tag is None and w.vlan is not None
                                 and w.peer_vlan is not None and w.vlan != w.peer_vlan), None)
                if mismatch:
                    error = Stop('l2', mismatch.peer, mismatch.in_port,
                                 f'无标签帧从 VLAN {mismatch.vlan} 被归入 VLAN {mismatch.peer_vlan}，检查 PVID')
                    error.path = path[:path.index(mismatch) + 1]
                    return error
                if not towards:
                    if isinstance(local, int):
                        error = Stop('l2', name, path[-1].in_port if path else str(local),
                                     f'到达 VLAN {local}，目标在 {end[1]}')
                        error.path = path
                        return error
                    continue
                out, peer, other = towards
                send, _ = self._port(name, out)
                if local not in send:
                    error = Stop('l2', name, out, f'出口未放通 {local} 或端口关闭')
                else:
                    error = Stop('l2', peer, other, f'入口拒绝标签 {send[local]} 或 PVID 不匹配')
                error.path = path
                return error
            for port, peer, other in self.links[name]:
                if peer not in seen:
                    seen.add(peer)
                    queue.append((peer, (other, name, port)))
        return Stop('l2', end[0], str(end[1]), '物理链路不连通')

    def path(self, left, right):
        start, end = self.nodes[left], self.nodes[right]
        key = start, end
        if key not in self.paths:
            path, reached = self._search(start, end)
            if path is None:
                raise self._blocked(reached, end)
            for edge in path:
                if self._search(start, end, edge)[0] is not None:
                    raise Stop('unknown', edge.device, edge.out_port, '多条二层路径，需确认 STP 或聚合状态')
            self.paths[key] = path
        return self.paths[key]

    def transmit(self, start, end, packet, trace):
        blocked = None
        try:
            path = self.path(start, end)
        except Stop as exc:
            if exc.detail['kind'] == 'unknown':
                raise
            path, blocked = exc.path, exc
        if start[1].startswith('Vlanif') or '.' in start[1]:
            self.policy.filter(*start, 'outbound', packet, trace)
        for edge in path:
            self.policy.filter(edge.device, edge.out_port, 'outbound', packet, trace)
            trace.append(dict(kind='link', **asdict(edge)))
            self.policy.filter(edge.peer, edge.in_port, 'inbound', packet, trace)
        if blocked:
            raise blocked
        if end[1].startswith('Vlanif') or '.' in end[1]:
            self.policy.filter(*end, 'inbound', packet, trace)

    def control(self, start, end, packet, label):
        try:
            self.transmit(start, end, packet, [])
        except Stop as exc:
            # 模拟器对本机控制报文的处理需要实测，命中拒绝时不推断业务流已阻断。
            raise Stop('unknown', exc.detail['device'], exc.detail['interface'],
                       f'{label} {packet.src} → {packet.dst} 需核实，{exc}') from exc

    def _dhcp(self):
        from .policy import Packet
        broadcast = IPv4Address('255.255.255.255')
        reserved = set(self.owners)
        ranges = {}
        for key, exclusions in self.pools.items():
            addr = self.addresses[key + (4,)]
            intervals = []
            for raw in exclusions:
                parts = raw.split()
                intervals.append((int(IPv4Address(parts[0])), int(IPv4Address(parts[-1]))))
            ranges[key] = intervals
            for ip in sorted((a for a in reserved if a.version == 4 and a in addr.network), key=int):
                if ip != addr.ip and not any(lo <= int(ip) <= hi for lo, hi in intervals):
                    self.conflicts.append(dict(server=key[0], interface=key[1], address=str(ip),
                                               owner=self.owners[ip][0], reason='静态地址未从池中排除'))
        for host, port in sorted(self.hosts.items()):
            if (host, port, 4) in self.addresses:
                continue
            result = self.leases[host] = {'simulated': True}
            if not port:
                result.update(status='unknown', reason='缺少唯一有线接入点，需确认无线关联或多网卡')
                continue
            self.nodes[host, port] = (host, port)
            candidates, uncertain, blocked = [], [], []
            for key in self.pools:
                try:
                    self.path((host, port), key)
                    self.path(key, (host, port))
                except Stop as exc:
                    if exc.detail['kind'] == 'unknown':
                        uncertain.append(key)
                    else:
                        blocked.append(exc)
                else:
                    candidates.append(key)
            if uncertain or len(candidates) > 1:
                result.update(status='unknown', reason='多个地址池或二层路径不确定', pools=candidates + uncertain)
                continue
            if not candidates:
                result.update(status='no_service', reason='广播域内无双向可达的 DHCP 服务')
                if blocked:
                    result['blocker'] = max(blocked, key=lambda e: len(e.path)).detail
                continue
            key = candidates[0]
            addr = self.addresses[key + (4,)]
            result.update(server=key[0], interface=key[1], gateway=str(addr.ip))
            result['conflicts'] = [c['address'] for c in self.conflicts
                                   if (c['server'], c['interface']) == key]
            # 从高地址开始，整段跳过排除区间，避免大网段逐地址扫描。
            value = int(addr.network.broadcast_address) - 1
            while value > int(addr.network.network_address):
                low = next((lo for lo, hi in ranges[key] if lo <= value <= hi), None)
                if low is not None:
                    value = low - 1
                elif IPv4Address(value) in self.owners:
                    value -= 1
                else:
                    lease = ip_interface(f'{IPv4Address(value)}/{addr.network.prefixlen}')
                    try:
                        request = Packet(IPv4Address(0), broadcast, 'udp', 68, 67)
                        self.control((host, port), key, request, 'DHCP 请求')
                        for dst in (broadcast, lease.ip):
                            reply = Packet(addr.ip, dst, 'udp', 67, 68)
                            self.control(key, (host, port), reply, 'DHCP 响应')
                    except Stop as exc:
                        result.update(status='unknown', reason=str(exc), blocker=exc.detail)
                        break
                    self.assign(host, port, lease)
                    self.gateways[host, 4] = addr.ip
                    result.update(status='allocated', address=str(lease))
                    break
            else:
                result.update(status='exhausted', reason='地址池耗尽')
