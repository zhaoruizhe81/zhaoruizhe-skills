"""Offline, bidirectional packet walks over expanded plans or native.read_packet output."""
from __future__ import annotations

from ipaddress import ip_address

from .sim_fabric import Fabric, Step, fail, unknown
from .sim_ios import Address, Node, Port, key
from .sim_policy import NAT, SERVICES, Packet, check_acl
from .sim_routes import Routes


def _protocol(protocol, family, port=None):
    if type(family) is not int or family not in (4, 6) or protocol == 'icmp6' and family != 6:
        raise ValueError('flow.family 需要与协议匹配的 4 或 6')
    if protocol not in ('icmp', 'icmp6', 'udp', 'tcp', *SERVICES):
        raise ValueError('flow.protocol 未知协议')
    if port is not None and (type(port) is not int or not 1 <= port <= 65535):
        raise ValueError('flow.port 需要 1 至 65535 的整数')
    if protocol in ('icmp', 'icmp6'):
        if port is not None:
            raise ValueError('flow.port 与 ICMP 冲突')
        return ('icmp6' if family == 6 else 'icmp'), None
    transport, default = SERVICES.get(protocol, (protocol, None))
    return transport, port or default


class _Stop(Exception):
    """The last recorded step carries the first blocking observation."""


class _Walk:
    def __init__(self, fabric: Fabric, routes: Routes, flow: dict):
        self.fabric = fabric
        self.nodes = fabric.nodes
        self.routes = routes
        self.nat = NAT(self.nodes)
        self.protocol = flow.get('protocol', 'icmp')
        self.family = flow.get('family', 6 if self.protocol == 'icmp6' else 4)
        self.transport, self.dport = _protocol(self.protocol, self.family, flow.get('port'))
        self.trace = []
        self.direction = 'forward'
        self.src, self.dst = flow.get('src'), flow.get('dst')
        if not isinstance(self.src, str) or self.src not in self.nodes:
            raise ValueError('flow.src 需要已存在的设备 ID')
        if not isinstance(self.dst, str) or not self.dst:
            raise ValueError('flow.dst 需要设备 ID 或 IP 地址')
        self.id = flow.get('id', '')

    def record(self, step: Step | None) -> None:
        if not step:
            return
        self.trace.append({'direction': self.direction, 'stage': step.stage, 'device': step.port.device,
                           'port': step.port.name, 'evidence': step.evidence})
        if step.status:
            raise _Stop(step)

    def _endpoint(self, node: Node, dest: Address | None = None) -> Address:
        if node.host:
            p = node.nic
            addresses = p.ips(self.family)
            if not addresses:
                self.record(self.fabric.inactive(p, self.family))
                if self.family == 4 and node.data.get('ip') == 'dhcp':
                    self.record(unknown(p, 'DHCP 实际租约未知，地址池仅说明可分配范围',
                                        '在 PT 读取 ipconfig，独立补入 device.lease（CIDR）和 gateway 后复算'))
                self.record(unknown(p, f'缺少可确定的 IPv{self.family} 终端地址', '核对网卡、ipconfig 和地址获取状态'))
            addr = addresses[0]
            if len(self.fabric.owners[addr.ip]) > 1:
                for other in self.fabric.owners[addr.ip]:
                    if other is not p and self.fabric.path(p, other, self.family)[-1].status != 'DENY':
                        self.record(unknown(p, f'地址 {addr.ip} 与 {other.device}:{other.name} 冲突',
                                            '检查实际租约和重复地址，再核对 ARP 或 IPv6 邻居表'))
            evidence = '实测 lease' if self.family == 4 and node.data.get('ip') == 'dhcp' else '网卡'
            if dest is not None:
                self.record(Step(p, 'address', f'{evidence} {addr}'))
            return addr.ip
        marker = next(iter(node.ports.values()), Port(node.id, ''))
        if dest is not None and self.family in node.routing:
            route = self.routes.select(node, dest, marker)
            if isinstance(route, Step):
                self.record(route)
            ports = [node.ports[route.out]]
        else:
            ports = [p for p in node.ports.values() if not p.shutdown]
        addrs = [(p, a) for p in ports for a in p.ips(self.family) if not a.ip.is_link_local]
        if len(addrs) != 1:
            self.record(unknown(marker, f'{node.id} 的 IPv{self.family} 地址不唯一或缺失',
                                '检查运行配置及出接口，多地址目标请用具体目的 IP'))
        p, addr = addrs[0]
        if dest is not None:
            self.record(self.fabric.check(p, self.family))
            self.record(Step(p, 'address', f'本机发起，选择出接口地址 {addr}'))
        return addr.ip

    def _host_next(self, node: Node, out: Port, dest: Address) -> Address:
        for addr in out.ips(self.family):
            if dest in addr.network or self.family == 6 and dest.is_link_local:
                self.record(Step(out, 'direct', f'{dest} 在链路上，本地地址 {addr}'))
                return dest
        attr = 'gateway6' if self.family == 6 else 'gateway'
        raw = node.data.get(attr) if node.host else node.gateway
        actual = self.fabric.physical.get(out, {}).get('port_gateway')
        if self.family == 4 and actual and raw and actual != raw and node.data.get('ip') != 'dhcp':
            self.record(unknown(out, f'端口网关 {actual} 与设备网关 {raw} 冲突', '核对 ipconfig 和端口网关字段'))
        if not raw and (self.family == 4 and node.data.get('ip') == 'dhcp' or self.family == 6):
            self.record(unknown(out, f'跨网段所需的 {attr} 未实测', '读取 ipconfig 和默认路由，补充实际网关'))
        if not raw:
            self.record(fail(out, 'gateway', f'目标 {dest} 跨网段，缺少默认网关', '设置同网段、可达的默认网关'))
        try:
            gateway = ip_address(raw)
        except ValueError:
            raise ValueError(f'devices[{node.id}].{attr} 无效地址') from None
        local = out.ips(self.family)
        if (gateway.version != self.family or any(a.ip == gateway for a in local) or
                not (self.family == 6 and gateway.is_link_local or any(gateway in a.network for a in local))):
            self.record(fail(out, 'gateway', f'{attr} {gateway} 不是有效的同链路网关', '核对地址前缀和网关地址'))
        self.record(Step(out, 'gateway', f'{dest} 跨网段，经 {attr} {gateway}'))
        return gateway

    def _peer(self, out: Port, hop: Address) -> Port:
        peers = list(self.fabric.owners.get(hop, []))
        peers.extend(p for p in self.nat.aliases.get(hop, ()) if p not in peers)
        if key(out.name).startswith('serial'):
            # A point-to-point interface-only route sends to the physical peer.
            peers = [self.fabric.links[out][0]]
        if len(peers) > 1:
            peers = [p for p in peers if not self.fabric.path(out, p, self.family)[-1].status]
            if len(peers) != 1:
                self.record(unknown(out, f'下一跳 {hop} 的地址归属有歧义', '检查重复地址、邻居表与 NAT 映射'))
        if not peers:
            if self.family == 6 and hop.is_link_local:
                self.record(unknown(out, f'缺少 IPv6 链路本地邻居 {hop}', '核对 show ipv6 neighbors 和接口链路本地地址'))
            for node in self.nodes.values():
                if (self.family == 4 and node.host and node.data.get('ip') == 'dhcp' and not node.nic.ips(4)
                        and not self.fabric.path(out, node.nic, 4)[-1].status):
                    self.record(unknown(node.nic, f'{hop} 可能由未实测的 DHCP 租约使用', '读取实际租约后检查邻居表'))
            self.record(fail(out, 'next-hop', f'下一跳 {hop} 无可解析的地址或 NAT 映射', '核对网关、下一跳地址和直连网段'))
        peer = peers[0]
        for step in self.fabric.path(out, peer, self.family):
            self.record(step)
        self.record(Step(peer, 'receive', f'经 {out.device}:{out.name} 到达下一跳 {hop}'))
        return peer

    def _leg(self, start: Node, pkt: Packet) -> tuple[Node, Port, Packet]:
        node, incoming, seen = start, None, set()
        while True:
            entry = incoming or next(p for p in self.fabric.owners[pkt.src] if p.device == node.id)
            state = (node.id, incoming, pkt)
            if state in seen or len(seen) >= 255:
                self.record(fail(entry, 'route-loop', f'转发循环或超出跳数 {pkt.describe()}', '核对逐跳下一跳和返回路由'))
            seen.add(state)
            translated = False
            if incoming:
                self.record(check_acl(node, incoming, 'in', pkt))
                pkt, event = self.nat.translate(node, incoming, pkt, True)
                self.record(event)
                translated = event is not None
            target = next((p for p in node.ports.values() if any(a.ip == pkt.dst for a in p.addresses)), None)
            if target:
                self.record(self.fabric.check(target, self.family))
                if target is not entry and not node.host:
                    self.record(self.fabric.inactive(target, self.family))
                self.record(Step(target, 'deliver', f'本机接收 {pkt.describe()}'))
                return node, target, pkt

            if node.host or self.family not in node.routing:
                if incoming:
                    enable = 'ip routing' if self.family == 4 else 'ipv6 unicast-routing'
                    self.record(fail(entry, 'forwarding', f'{node.id} 未启用 IPv{self.family} 转发，目标 {pkt.dst}',
                                     f'核对网关设备及 {enable}'))
                out = entry
                hop = self._host_next(node, out, pkt.dst)
            else:
                route = self.routes.select(node, pkt.dst, entry)
                if isinstance(route, Step):
                    self.record(route)
                out = node.ports[route.out]
                hop = route.via or pkt.dst
                self.record(Step(out, 'route', f'{route.evidence}，最长匹配 {route.prefix}，下一跳 {hop}'))
                if (route.distance and not route.via and not key(out.name).startswith('serial') and
                        not any(hop in a.network for a in out.ips(self.family))):
                    self.record(unknown(out, '以太网静态路由仅指定出口，远端地址依赖代理 ARP 或邻居发现',
                                        '核对邻居表或配置明确的下一跳地址'))
                if translated and out.nat != 'inside':
                    self.record(fail(out, 'nat-role', f'NAT 转换后出口 {out.name} 未标记 inside', '核对 ip nat inside 和路由表'))
                if incoming and incoming.nat == 'inside':
                    pkt, event = self.nat.translate(node, out, pkt, False)
                    self.record(event)
                if incoming:
                    self.record(check_acl(node, out, 'out', pkt))
            incoming = self._peer(out, hop)
            node = self.nodes[incoming.device]

    def run(self) -> dict:
        result = {'id': self.id, 'src': self.src, 'dst': self.dst, 'protocol': self.protocol,
                  'family': self.family, 'dst_port': self.dport, 'trace': self.trace}
        try:
            source = self.nodes[self.src]
            if source.host:
                self.record(self.fabric.inactive(source.nic, self.family))
            if self.dst in self.nodes:
                dest = self._endpoint(self.nodes[self.dst])
            else:
                try:
                    dest = ip_address(self.dst)
                except ValueError:
                    raise ValueError('flow.dst 未找到设备或地址无效') from None
                if dest.version != self.family:
                    raise ValueError('flow.dst 与 flow.family 地址族冲突')
            src = self._endpoint(source, dest)
            request = Packet(src, dest, self.transport, None, self.dport)
            remote, port, received = self._leg(source, request)
            if self.dst in self.nodes and remote.id != self.dst:
                self.record(fail(port, 'wrong-target', f'目标设备应为 {self.dst}，实际到达 {remote.id}', '核对地址和 NAT 映射'))
            if self.protocol in SERVICES:
                if remote.id in self.fabric.service_errors:
                    self.record(unknown(port, f'原稿的 {self.protocol} 服务状态读取异常', '核对原生工程中的服务开关和监听端口'))
                service = remote.data.get('services', {}).get(self.protocol)
                if service is False or isinstance(service, dict) and service.get('enabled') is False:
                    self.record(fail(port, 'service', f'目标 {self.protocol} 服务已关闭', '核对服务器服务开关和监听端口'))
                if service is not None and received.dport != SERVICES[self.protocol][1]:
                    self.record(unknown(port, f'目标 {self.protocol} 在端口 {received.dport} 的监听状态未知',
                                        '核对外部映射和目标服务监听端口'))
                if service is not None:
                    self.record(Step(port, 'service', f'{self.protocol} 服务已启用，端口 {received.dport}'))
            self.direction = 'return'
            reply = received.reverse()
            self.record(Step(port, 'reply', f'回程 {reply.describe()}'))
            receiver, port, answer = self._leg(remote, reply)
            if receiver is not source or answer != request.reverse():
                self.record(fail(port, 'wrong-return', f'回程地址或端口不符 {answer.describe()}', '核对 NAT 回程转换和路由对称性'))
        except _Stop as exc:
            issue = exc.args[0]
            direction = '去程' if self.direction == 'forward' else '回程'
            return {**result, 'status': issue.status, 'code': issue.stage, 'direction': self.direction,
                    'device': issue.port.device, 'port': issue.port.name, 'evidence': issue.evidence,
                    'reason': f'{direction} {issue.port.device} {issue.port.name} {issue.evidence}', 'fix': issue.fix}
        return {**result, 'status': 'ALLOW', 'code': 'reachable', 'direction': 'return', 'device': source.id,
                'port': port.name, 'reason': '去程与回程均可转发', 'evidence': answer.describe(), 'fix': ''}


def simulate(plan: dict, flow: dict) -> dict:
    """Trace one request and its reply, with no dependence on flow.expect."""
    fabric = Fabric(plan)
    return _Walk(fabric, Routes(fabric), flow).run()


def matrix(plan: dict, protocol: str = 'icmp', family: int = 4) -> list[dict]:
    """Ordered terminal pairs. Share topology/routes, never dynamic NAT state."""
    _protocol(protocol, family)
    fabric = Fabric(plan)
    routes = Routes(fabric)
    endpoints = [n.id for n in fabric.nodes.values() if n.host and n.data.get('ip' if family == 4 else 'ipv6')]
    return [_Walk(fabric, routes, {'src': src, 'dst': dst, 'protocol': protocol, 'family': family}).run()
            for src in endpoints for dst in endpoints if src != dst]
