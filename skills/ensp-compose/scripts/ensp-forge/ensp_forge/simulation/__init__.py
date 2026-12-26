"""从规划只读推演通信，不读取运行回显或连接模拟器。"""

from dataclasses import asdict
from ipaddress import ip_address

from .fabric import Fabric, Stop
from .policy import Packet
from .routing import Routing


class Simulator:
    def __init__(self, plan, withdrawals=(), down=()):
        self.down = down
        self.fabric = Fabric(plan)
        self.routing = Routing(self.fabric, withdrawals)
        self.policy = self.fabric.policy

    def _host(self, name, family):
        f = self.fabric
        port = f.hosts[name]
        addr = f.addresses.get((name, port, family))
        lease = f.leases.get(name, {}) if family == 4 else {}
        if not port or not addr:
            kind = 'dhcp' if lease.get('status') in ('no_service', 'exhausted') else 'unknown'
            if 'blocker' in lease:
                b = lease['blocker']
                raise Stop(kind, b['device'], b['interface'], f"{name} DHCP 不通，{b['reason']}")
            raise Stop(kind, name, port, lease.get('reason', f'没有唯一的 IPv{family} 终端地址或接入点'))
        if lease.get('conflicts') or any(c['address'] == str(addr.ip) for c in f.conflicts):
            raise Stop('unknown', name, port, '静态地址与 DHCP 池存在冲突风险')
        if family == 6 and addr.ip.is_link_local:
            raise Stop('unknown', name, port, 'IPv6 链路本地地址需指定接口作用域')
        return addr

    def _destination(self, name, family):
        if name in self.fabric.hosts:
            return self._host(name, family).ip
        try:
            addr = ip_address(name)
        except ValueError:
            raise Stop('unknown', name, '', '目的需要终端名或单播 IP') from None
        if addr.version != family or addr.is_multicast or addr.is_unspecified:
            raise Stop('unknown', name, '', '目的 IP 与地址族不匹配或非单播')
        if family == 6 and (addr.is_link_local or addr.scope_id is not None):
            raise Stop('unknown', name, '', 'IPv6 链路本地地址或带作用域的地址需按接口核验')
        owner = self.fabric.owners.get(addr)
        if owner and owner[0] in self.fabric.hosts:
            self._host(owner[0], family)
        return addr

    def _source(self, name, dst):
        f = self.fabric
        if name not in f.devices or f.devices[name].spec.category == 'ap':
            raise Stop('unknown', name, '', '源设备未知或缺少三层信息')
        if name in f.hosts:
            return self._host(name, dst.version).ip
        route = self.routing.lookup(name, dst)
        return f.addresses[name, route.port, dst.version].ip

    def _forward(self, name, packet, trace, mappings, inbound_sessions, returning=False):
        f = self.fabric
        visited = set()
        ingress = None
        while True:
            if returning and mappings and mappings[-1][:3] == (name, ingress, packet.dst):
                _, _, translated, original = mappings.pop()
                packet.dst = original
                trace.append(dict(kind='reverse_nat', device=name, interface=ingress,
                                  destination=str(translated), translated_destination=str(original)))
            target = f.owners.get(packet.dst)
            if target and target[0] == name:
                trace.append(dict(kind='delivered', device=name, interface=target[1], address=str(packet.dst)))
                return name
            if (name, packet.dst) in visited:
                raise Stop('loop', name, ingress, f'到 {packet.dst} 的转发路径成环')
            visited.add((name, packet.dst))
            family = packet.dst.version
            if name in f.hosts:
                if ingress:
                    raise Stop('no_route', name, ingress, '终端不转发过境流量')
                port = f.hosts[name]
                addr = self._host(name, family)
                local = packet.dst in addr.network
                hop = packet.dst if local else f.gateways.get((name, family))
                if not hop:
                    raise Stop('no_route', name, port, '跨网段缺少默认网关')
                if family == 6 and hop.is_link_local:
                    raise Stop('unknown', name, port, 'IPv6 链路本地网关需按接口核验')
                route = dict(kind='connected' if local else 'gateway', prefix=str(addr.network) if local else None)
            else:
                selected = self.routing.lookup(name, packet.dst)
                port = selected.port
                hop = selected.via or packet.dst
                route = selected.report()
                addr = f.addresses[name, port, family]
            trace.append(dict(kind='route', device=name, incoming=ingress, outgoing=port,
                              next_hop=str(hop), selection=route))
            if not returning:
                if ingress:
                    inbound_sessions.add((name, ingress))
                self.policy.translate(name, port, addr.ip, packet, trace, mappings)
            elif self.policy.has_nat(name, port, family):
                # 同一会话的应答从原入接口返回，不再创建第二条源 NAT 映射。
                if (name, port) not in inbound_sessions:
                    raise Stop('unknown', name, port, '非对称回程经过另一 NAT 出口，需核对实际会话')
                trace.append(dict(kind='session_reply', device=name, interface=port, source=str(packet.src)))
            peer = f.owners.get(hop)
            if not peer:
                raise Stop('unknown', name, port, f'下一跳或目标 {hop} 不在规划中')
            f.transmit((name, port), peer, packet, trace)
            name, ingress = peer

    def trace(self, source, destination, family=4, protocol=None, source_port=None, destination_port=None):
        result = dict(source=source, destination=destination, family=family, protocol=protocol,
                      source_port=source_port, destination_port=destination_port, forward=[], reverse=[])
        direction = 'forward'
        try:
            for name in (source, destination):
                if name in self.down:
                    raise Stop('offline', name, '', '设备已离线')
            if source in self.fabric.hosts:
                self._host(source, family)
            dst = self._destination(destination, family)
            owner = self.fabric.owners.get(dst)
            if owner and owner[0] in self.down:
                raise Stop('offline', owner[0], '', '目的设备已离线')
            src = self._source(source, dst)
            result.update(source_ip=str(src), destination_ip=str(dst))
            target = getattr(dst, 'ipv4_mapped', None) or dst
            owner = self.fabric.owners.get(target)
            if src == target or target.is_loopback or (owner and owner[0] == source):
                raise Stop('self_probe', source, '', '本机地址不能证明网络转发')
            packet = Packet(src, dst, protocol, source_port, destination_port)
            mappings = []
            inbound_sessions = set()
            peer = self._forward(source, packet, result['forward'], mappings, inbound_sessions)
            direction = 'reverse'
            reply = packet.reply()
            received = self._forward(peer, reply, result['reverse'], mappings, inbound_sessions, returning=True)
            if received != source or mappings or reply.src != dst:
                raise Stop('nat_mismatch', received, '', '回程未恢复原始通信地址')
            result['outcome'] = 'allow'
        except Stop as exc:
            kind = exc.detail['kind']
            result['failure'] = dict(direction=direction, **exc.detail)
            result['outcome'] = kind if kind in ('deny', 'unknown') else 'unreachable'
        result['violations'] = [step for path in ('forward', 'reverse') for step in result[path] if 'violation' in step]
        return result

    def evaluate(self, source, destination, family=4, protocol=None, expect=None, control='',
                 source_port=None, destination_port=None):
        args = (destination, family, protocol, source_port, destination_port)
        flow = self.trace(source, *args)
        actual = flow['outcome']
        flow.update(expect=expect, status='pass')
        if flow['violations']:
            flow.update(status='fail', reason=flow['violations'][0]['violation'])
        elif actual == 'unknown':
            flow.update(status='pending', reason=flow['failure']['reason'])
        elif actual == 'unreachable' or (expect and actual != expect):
            flow.update(status='fail', reason=flow.get('failure', {}).get('reason', '预期阻断但双向可达'))
        elif actual == 'deny':
            if control and control != source:
                flow['control'] = self.trace(control, *args)
            check = flow.get('control', {})
            if check.get('outcome') != 'allow' or check.get('violations') or check.get('source_ip') == flow.get('destination_ip'):
                flow.update(status='pending', reason='已命中拒绝规则，缺少独立的目标可达对照')
        return flow


def matrix(plan, family=None):
    """按源、目的分别推演，不假定策略对称。矩阵中的拒绝只描述命中结果。"""
    engine = Simulator(plan)
    hosts = sorted(engine.fabric.hosts)
    rows = []
    counts = dict(allow=0, deny=0, abnormal=0, pending=0)
    for version in ([family] if family else [4, 6]):
        for src in hosts:
            for dst in hosts:
                if src == dst:
                    continue
                trace = engine.trace(src, dst, version, 'icmp')
                failure = trace.get('failure', {})
                outcome = trace['outcome']
                status = {'unreachable': 'abnormal', 'unknown': 'pending'}.get(outcome, outcome)
                reason = failure.get('reason', '')
                if trace['violations']:
                    status = 'abnormal'
                    reason = trace['violations'][0]['violation']
                counts[status] += 1
                rows.append(dict(source=src, destination=dst, family=version, status=status,
                                 reason=reason, failure=failure or None))
    return dict(terminals=hosts, matrix=rows, summary=counts, conflicts=engine.fabric.conflicts,
                ok=bool(rows) and not (counts['abnormal'] or counts['pending'] or engine.fabric.conflicts))


def simulate(plan, *, failures=(), **query):
    """输入已通过 check_plan 的规划。空 flows 时仍可查看路由、租约和邻接信息。"""
    if failures:
        from .failure import scenario
        return scenario(plan, failures, query)
    return _evaluate(plan, Simulator(plan), query)


def _evaluate(plan, engine, query):
    f, r = engine.fabric, engine.routing
    flows = ([engine.evaluate(**query)] if query else [engine.evaluate(**asdict(flow)) for flow in plan.flows])
    summary = {status: sum(item['status'] == status for item in flows) for status in ('pass', 'fail', 'pending')}
    return dict(evidence='simulation', ok=bool(flows) and summary['pass'] == len(flows) and not f.conflicts,
                inactive=r.inactive,
                summary=summary, leases=f.leases, conflicts=f.conflicts, ospf=dict(adjacencies=r.adjacencies, notes=r.notes),
                routes={name: [route.report() for route in routes] for name, routes in r.tables.items() if name not in f.hosts},
                flows=flows)
