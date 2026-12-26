"""Wired paths between two L3 interfaces, including subinterfaces and SVIs."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from ipaddress import IPv6Interface
import re

from .sim_ios import Node, Port, key, read_node


@dataclass(frozen=True)
class Step:
    port: Port
    stage: str
    evidence: str
    fix: str = ''
    status: str = ''


def fail(p: Port, code: str, evidence: str, fix: str, status: str = 'DENY') -> Step:
    return Step(p, code, evidence, fix, status)


def unknown(p: Port, evidence: str, fix: str = '在 PT 核对 show running-config、show interfaces 和实测报文路径') -> Step:
    # Avoid echoing credentials embedded in unsupported IOS lines.
    evidence = re.sub(r'(?i)\b(password|secret|key|community)\s+.*', r'\1 ***', evidence)
    return fail(p, 'unknown', evidence, fix, 'UNKNOWN')


def unsupported(p: Port, commands: list[str], family: int) -> Step | None:
    for line in commands:
        if family == 4 and line.startswith(('ipv6 ', 'no ipv6 ')):
            continue
        if family == 6 and line.startswith(('ip ', 'no ip ', 'router rip', 'router eigrp', 'router ospf')):
            continue
        return unknown(p, f'未支持的命令或状态 {line}')
    return None


def _vlan(p: Port, number: int, source: str) -> Step | None:
    if p.trunk:
        if p.allowed is None or number in p.allowed:
            return None
        value = ','.join(map(str, sorted(p.allowed)[:12])) or 'none'
        if len(p.allowed) > 12:
            value += '…'
        reason = f'trunk allowed vlan {value} 未放行 VLAN {number}'
    elif p.access == number:
        return None
    else:
        reason = f'switchport access vlan {p.access} 与 VLAN {number} 不符'
    return fail(p, 'vlan', f'{source}，{reason}', '核对两端 access VLAN、trunk 允许列表、native VLAN 和子接口封装')


class Fabric:
    def __init__(self, plan: dict):
        devs = plan.get('devices')
        if not isinstance(devs, list):
            raise ValueError('devices 需要设备列表')
        names = {}
        for i, d in enumerate(devs):
            if not isinstance(d, dict) or not d.get('id') or d['id'] in names:
                raise ValueError(f'devices[{i}].id 缺失或重复')
            names[d['id']] = []
        edges = []
        for i, link in enumerate(plan.get('links', [])):
            pair = []
            for side in ('a', 'b'):
                device, _, name = str(link.get(side, '')).partition(':')
                if device not in names or not name:
                    raise ValueError(f'links[{i}].{side} 需要存在的设备和端口')
                names[device].append(name)
                pair.append((device, name))
            edges.append((link, pair))

        self.nodes = {d['id']: read_node(d, i, names[d['id']]) for i, d in enumerate(devs)}
        self.physical = {}
        self.unconfirmed = set()
        self.vlan_tables = {}
        self.service_errors = set()
        for ident, meta in plan.get('source', {}).get('devices', {}).items():
            if ident not in self.nodes:
                continue
            self.unconfirmed.update((ident, key(name)) for name in meta.get('unconfirmed_ports', []))
            if self.nodes[ident].switch and meta.get('vlan_table') is not None:
                self.vlan_tables[ident] = meta['vlan_table']
            if meta.get('service_error'):
                self.service_errors.add(ident)
            for row in meta.get('ports', []):
                if not row.get('name'):
                    continue
                port = self.nodes[ident].ports.get(key(row['name']))
                if not port:
                    continue
                self.physical[port] = row
                if row.get('link_local') and not any(a.ip.is_link_local for a in port.ips(6)):
                    try:
                        addr = IPv6Interface(row['link_local'].split('/')[0] + '/64')
                        if addr.ip.is_link_local:
                            port.addresses.append(addr)
                    except ValueError:
                        pass
        self.links: dict[Port, tuple[Port, dict]] = {}
        self.bridge: dict[str, list[Port]] = {d: [] for d in names}
        self.paths: dict[tuple, list[Step]] = {}
        self.owners = {}
        for i, (link, pair) in enumerate(edges):
            a, b = (self.nodes[ident].port(name) for ident, name in pair)
            for p, peer in ((a, b), (b, a)):
                if p in self.links:
                    raise ValueError(f'links[{i}] 重复占用 {p.device}:{p.name}')
                self.links[p] = peer, link
                if p.bridge:
                    self.bridge[p.device].append(p)
        for node in self.nodes.values():
            for p in node.ports.values():
                for addr in p.addresses:
                    self.owners.setdefault(addr.ip, []).append(p)

    def parent(self, port: Port) -> Port:
        return self.nodes[port.device].ports.get(key(port.name).split('.')[0], port)

    def _vlan_state(self, p: Port, number: int) -> Step | None:
        if number in self.nodes[p.device].disabled:
            return fail(p, 'vlan', f'VLAN {number} 已停用', '检查 VLAN 状态和端口归属')
        # An absent native table leaves IOS as the only evidence. An empty
        # table still has the default VLAN but no user-created VLANs.
        table = self.vlan_tables.get(p.device)
        if table is not None and number != 1 and str(number) not in table:
            return fail(p, 'vlan', f'原生 VLAN 表 source.devices[{p.device}].vlan_table 缺少 VLAN {number}',
                        f'核对 show vlan brief，恢复 VLAN {number} 并检查成员口和 trunk')
        return None

    def check(self, p: Port, family: int) -> Step | None:
        node = self.nodes[p.device]
        if node.data.get('power') is False:
            return fail(p, 'power', '整机断电 power=false', '核实设备电源，恢复后等待端口收敛')
        if (p.device, key(p.name)) in self.unconfirmed:
            return fail(p, 'unconfirmed-port',
                        f'{p.name} 仅见于接线，source.devices[{p.device}].unconfirmed_ports 标记为未确认的物理口',
                        '核对设备型号、模块插槽和实际端口名，修正接线后重新导入', 'UNKNOWN')
        if p in self.links and 'ports' in node.data and key(p.name) not in {key(s) for s in node.data['ports']}:
            return fail(p, 'no-port', f'实体端口表中没有 {p.name}', '核对插槽、模块和接线端口名称')
        if p.shutdown:
            return fail(p, 'shutdown', f'interface {p.name} shutdown', '在对应接口核实并执行 no shutdown')
        if str(self.physical.get(p, {}).get('power')).lower() in ('false', '0'):
            return fail(p, 'port-power', f'{p.name} 物理端口 POWER=false', '检查网卡电源及接口状态')
        if p.svi is not None:
            issue = self._vlan_state(p, p.svi)
            if issue:
                return issue
        if '.' in p.name and p.dot1q is None:
            return unknown(p, f'子接口 {p.name} 缺少明确的 encapsulation dot1Q')
        return unsupported(p, node.unknown + p.unknown, family)

    def wire(self, p: Port, family: int) -> Step | None:
        if p not in self.links:
            return fail(p, 'unplugged', f'{p.name} 未接线', '按端口表补接数据线并核对两端三角')
        q, link = self.links[p]
        if link.get('down'):
            return fail(p, 'link-down', f'链路 {link.get("id", "")} down=true，至 {q.device}:{q.name}',
                        '恢复该链路，核对两端 up/up')
        for port in (p, q):
            issue = self.check(port, family)
            if issue:
                return issue
            if port.bridge and (port.addresses or port.acl):
                return unknown(port, '二层口带有地址或端口 ACL，需检查实际转发模式')
        medium = link.get('type', '')
        if medium not in ('', 'straight', 'cross', 'serial'):
            return unknown(p, f'链路介质 {medium} 未建模')
        serial = [key(port.name).startswith('serial') for port in (p, q)]
        if medium == 'serial' or any(serial):
            if not all(serial) or medium not in ('', 'serial') or p.encapsulation != q.encapsulation:
                return fail(p, 'serial', f'串口介质或封装不符 {p.encapsulation} / {q.encapsulation}',
                            '核对串口接线及两端 PPP 或 HDLC 封装')
            dce = next((port for port in (p, q) if port.device == link.get('dce')), None)
            if not dce:
                return unknown(p, '串口 DCE 端未知', '核对 show controllers serial 和 DCE 端 clock rate')
            rate = dce.clock if dce.clock is not None else link.get('clock')
            if not rate:
                return unknown(dce, 'DCE 端时钟未知', '核对 clock rate 和 show interfaces serial')
        if medium == 'straight':
            for end, other in ((p, q), (q, p)):
                if (key(end.name).startswith('ethernet') and not self.nodes[end.device].host and
                        not end.bridge and (self.nodes[other.device].host or
                                            key(other.name).startswith('ethernet') and not other.bridge)):
                    return fail(end, 'mdix-straight', '10BASE-T 扩展口直通线接同类 MDI 口', '换用交叉线并核对 line protocol')
        return None

    def inactive(self, p: Port, family: int) -> Step | None:
        issue = self.check(p, family)
        if issue or key(p.name).startswith('loopback'):
            return issue
        if p.svi is None:
            return self.wire(self.parent(p), family)
        problems = []
        for out in self.bridge[p.device]:
            issue = _vlan(out, p.svi, p.name) or self.wire(out, family)
            if not issue:
                return None
            problems.append(issue)
        return next((s for s in problems if s.status == 'UNKNOWN'),
                    fail(p, 'vlan', f'VLAN {p.svi} 没有活动成员口', '检查 access VLAN、trunk 允许列表及端口状态'))

    def _paths(self, src: Port, dst: Port):
        # Enumerate only physical switch paths ending on the desired NIC. An
        # unrelated broken branch must never become the reported first fault.
        start = self.bridge[src.device] if src.svi else [self.parent(src)]
        queue = deque(([p], {src.device} if src.svi else set()) for p in start)
        budget = max(256, 8 * len(self.links))
        while queue:
            if budget <= 0:
                yield None
                return
            budget -= 1
            path, seen = queue.popleft()
            out = path[-1]
            if out not in self.links:
                continue
            peer, _ = self.links[out]
            if peer is self.parent(dst) or (dst.svi and peer.device == dst.device and peer.bridge):
                yield path
            elif peer.bridge and peer.device not in seen:
                for nxt in self.bridge[peer.device]:
                    if nxt is not peer:
                        queue.append((path + [nxt], seen | {peer.device}))

    def _walk(self, src: Port, dst: Port, path: list[Port], family: int):
        number = src.svi
        tag = None if src.untagged else src.dot1q
        source = src.name
        for out in path:
            peer, link = self.links[out]
            problem = self.wire(out, family)
            if problem:
                yield problem
                return
            if out.bridge and number is not None:
                problem = _vlan(out, number, source)
                if problem:
                    yield problem
                    return
                tag = number if out.trunk and number != out.native else None
                yield Step(out, 'vlan', f'{source} → {out.name} VLAN {number}，' +
                           ('trunk' if out.trunk else 'access'))
            label = f'dot1Q {tag}' if tag is not None else '无标签'
            if key(out.name).startswith('serial'):
                label = f'{out.encapsulation.upper()} DCE {link.get("dce")}'
            yield Step(out, 'link', f'{link.get("id", out.name)} → {peer.device}:{peer.name}，{label}')
            if peer.bridge:
                number = tag if tag is not None else peer.native if peer.trunk else peer.access
                source = f'{peer.name} 收到 {label}，归入 VLAN {number}'
                if not peer.trunk and tag is not None:
                    yield fail(peer, 'vlan', f'access 口收到 dot1Q {tag}', '核对对端封装并配置对应 trunk')
                    return
                problem = _vlan(peer, number, source) or self._vlan_state(peer, number)
                if problem:
                    yield problem
                    return
                yield Step(peer, 'vlan', source)
        if dst.svi:
            if number != dst.svi:
                yield fail(peer, 'vlan', f'{source}，到达 {dst.name} 需要 VLAN {dst.svi}', '核对成员端口和 SVI 编号')
        elif tag != (None if dst.untagged else dst.dot1q):
            yield fail(out, 'vlan', f'发出 {label}，{dst.device}:{dst.name} 需要 ' +
                       (f'dot1Q {dst.dot1q}' if dst.dot1q and not dst.untagged else '无标签'),
                       '核对 trunk、native VLAN 和子接口 encapsulation dot1Q')
        elif dst is not self.parent(dst):
            problem = self.check(dst, family)
            if problem:
                yield problem

    def path(self, src: Port, dst: Port, family: int) -> list[Step]:
        cache = (src, dst, family)
        if cache not in self.paths:
            self.paths[cache] = self._path(src, dst, family)
        return self.paths[cache]

    def _path(self, src: Port, dst: Port, family: int) -> list[Step]:
        issue = self.check(src, family)
        if issue:
            return [issue]
        valid, rejected = [], []
        for path in self._paths(src, dst):
            if path is None:
                return [unknown(src, '二层候选路径过多，需要核对 STP 转发端口')]
            steps = list(self._walk(src, dst, path, family))
            if not steps[-1].status and dst.svi:
                issue = self.check(dst, family)
                if issue:
                    steps.append(issue)
            if steps[-1].status:
                rejected.append(steps)
            elif valid:
                return [unknown(src, '存在多条二层路径，STP 当前转发端口未知', '核对 show spanning-tree vlan 和实际路径')]
            else:
                valid = steps
        uncertain = next((r for r in rejected if r[-1].status == 'UNKNOWN'), None)
        if uncertain:
            return uncertain
        if valid or rejected:
            return valid or rejected[0]
        for p in (src, dst):
            issue = self.inactive(p, family)
            if issue:
                return [issue]
        return [fail(src, 'layer2', f'没有到 {dst.device}:{dst.name} 的有线二层路径', '核对接线、路由口与二层口、子接口和网关')]
