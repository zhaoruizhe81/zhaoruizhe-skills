"""在 validate 通过后核对跨设备关系。静态信息不足时仅提示复核。"""

from __future__ import annotations

from ipaddress import IPv4Address, IPv4Interface, IPv4Network

from ..lib.vrp import gateway_ip
from .model import NAT_ACL_BASE, DeviceSpec, Planning
from .validate import Issue, _reserved_host


def check_plan(p, *, network=True):
    from .validate import validate, errors
    issues = validate(p)
    checked = network and not errors(issues)
    if checked:
        issues.extend(lint(p))
    return issues, checked


def _ipv4_gateways(d: DeviceSpec):
    for svi in d.svis:
        yield f'Vlanif{svi.vlan}', svi
    for sub in d.subinterfaces:
        if not sub.ipv6_only:
            yield f'{sub.port}.{sub.vlan}', sub


def _interfaces(p: Planning, d: DeviceSpec) -> dict[str, IPv4Interface]:
    result = {pt.port: IPv4Interface(pt.ip) for pt in d.ports if pt.type == 'routed'}
    if d.loopback:
        result['LoopBack0'] = IPv4Interface(d.loopback)
    for label, g in _ipv4_gateways(d):
        addr = g.ip
        if not addr:
            cidr = p.subnet_of(g.site, g.vlan)
            gw = gateway_ip(cidr, p.site(g.site).gateway_host)
            addr = f'{gw}/{IPv4Network(cidr, strict=False).prefixlen}'
        result[label] = IPv4Interface(addr)
    return result


def _routes(d, interfaces, owners):
    for r in d.routes:
        where = f'{d.name} 静态路由 {r.dest}'
        if r.interface == 'NULL0':
            if r.next_hop:
                yield Issue('error', where, 'NULL0 黑洞路由不能指定下一跳')
            continue
        if r.interface and (r.interface not in interfaces or r.interface == 'LoopBack0'):
            yield Issue('error', where, f'出接口 {r.interface} 不是已配置 IPv4 的转发接口')
            continue
        if not r.next_hop:
            continue
        try:
            hop = IPv4Address(str(r.next_hop))
        except ValueError:
            yield Issue('error', where, f'下一跳 {r.next_hop!r} 不是 IPv4 地址')
            continue
        direct = [a.network for name, a in interfaces.items() if hop in a.network and (not r.interface or name == r.interface)]
        if any(a.ip == hop for a in interfaces.values()):
            yield Issue('error', where, f'下一跳 {hop} 指向本机')
        elif hop.is_unspecified or hop.is_loopback or hop.is_multicast or hop == IPv4Address('255.255.255.255'):
            yield Issue('error', where, f'下一跳 {hop} 不是有效单播地址')
        elif direct and all(_reserved_host(hop, net) for net in direct):
            yield Issue('error', where, f'下一跳 {hop} 是网络地址或广播地址')
        elif not direct and r.interface:
            yield Issue('error', where, f'下一跳 {hop} 不在出接口 {r.interface} 的直连网段')
        elif not direct:
            yield Issue('warning', where, f'下一跳 {hop} 不在直连网段，需核对递归路由')
        elif hop not in owners:
            yield Issue('warning', where, f'规划中未找到下一跳 {hop}，请核对外部网关')


def _ospf(d, interfaces, ids, areas):
    ospf = d.ospf
    if not ospf:
        return
    where = f'{d.name} OSPF'
    if ospf.router_id:
        try:
            rid = IPv4Address(str(ospf.router_id))
            if rid.is_unspecified:
                raise ValueError
        except ValueError:
            yield Issue('error', where, f'router_id {ospf.router_id!r} 非法')
        else:
            if rid in ids:
                yield Issue('warning', where, f'router_id {rid} 与 {ids[rid]} 重复，请核对是否同一路由域')
            ids[rid] = d.name
    if not any(a.networks for a in ospf.areas):
        yield Issue('warning', where, '没有 network 声明')
    for area in ospf.areas:
        try:
            raw = str(area.area)
            key = IPv4Address(int(raw) if raw.isdecimal() else raw)
        except ValueError:
            yield Issue('error', where, f'area {area.area!r} 非法')
            continue
        for cidr in area.networks:
            try:
                net = IPv4Network(str(cidr), strict=False)
            except ValueError:
                yield Issue('error', where, f'network {cidr!r} 非法')
                continue
            matches = [port for port, addr in interfaces.items() if addr.ip in net]
            if not matches:
                yield Issue('warning', where, f'network {net} 未匹配本机接口地址')
            for port in matches:
                active = areas.setdefault((d.name, port), set())
                if active and key not in active:
                    yield Issue('warning', where, f'{port} 同时匹配多个区域')
                active.add(key)


def _dhcp(d, interfaces, owners):
    for label, g in _ipv4_gateways(d):
        if not g.dhcp:
            continue
        where = f'{d.name} {label} DHCP'
        if not d.dhcp_enable:
            if hasattr(g, 'port'):  # SVI 已在 validate 提示
                yield Issue('warning', where, '未开启 dhcp_enable')
            continue
        addr = interfaces[label]
        excluded = []
        for raw in getattr(g, 'dhcp_exclude', []):
            try:
                parts = str(raw).split()
                if len(parts) not in (1, 2):
                    raise ValueError
                lo, hi = IPv4Address(parts[0]), IPv4Address(parts[-1])
                if lo > hi or lo not in addr.network or hi not in addr.network:
                    raise ValueError
                excluded.append((lo, hi))
            except ValueError:
                yield Issue('error', where, f'dhcp_exclude {raw!r} 非法或超出 {addr.network}')
        for ip, owner in owners.items():
            if ip != addr.ip and ip in addr.network and not _reserved_host(ip, addr.network):
                if not any(lo <= ip <= hi for lo, hi in excluded):
                    yield Issue('warning', where, f'地址池未排除 {owner} 的静态地址 {ip}，可能冲突')


def _policies(p, d, interfaces, linked):
    acls = {a.number: a for a in d.acls}
    for acl in d.acls:
        if not acl.rules:
            yield Issue('warning', d.name, f'ACL {acl.number} 没有规则')
        # 仅显式编号、无条件匹配时才能确定后续规则被遮蔽。
        numbered = {}
        for rule in acl.rules:
            words = rule.lower().split()
            if words[1].isascii() and words[1].isdigit():
                numbered[int(words[1].lstrip('0') or '0')] = words[3:]
        for number in sorted(numbered)[:-1]:
            if numbered[number] == (['ip'] if acl.kind == 'advanced' else []):
                yield Issue('warning', d.name, f'ACL {acl.number} 规则 {number} 匹配全部流量，后续规则不会命中')
                break
    bindings = {}
    for ap in d.acl_applies:
        port = ''.join(ap.interface.lower().split())
        if port.startswith('ge0'):
            port = 'gigabitethernet' + port[2:]
        elif port.startswith('eth0'):
            port = 'ethernet' + port[3:]
        key = (port, ap.direction)
        if key in bindings:
            yield Issue('warning', d.name, f'{ap.interface} {ap.direction} 重复绑定 ACL {bindings[key]} 和 {ap.acl}')
        bindings[key] = ap.acl
        if port.startswith('vlanif') and port not in {x.lower() for x in interfaces}:
            yield Issue('warning', d.name, f'ACL {ap.acl} 引用的 {ap.interface} 未配置')
        if port.startswith(('ethernet', 'gigabitethernet', 'serial')) and port.split('.')[0] not in linked:
            yield Issue('warning', d.name, f'ACL {ap.acl} 绑定的 {ap.interface} 未见链路')
    for nat in d.nat:
        where = f'{d.name} NAT {nat.interface}'
        if nat.interface not in interfaces:
            yield Issue('warning', where, '出口未见三层 IPv4 地址')
        if not nat.interface.startswith('Vlanif') and nat.interface.lower() not in linked:
            yield Issue('warning', where, '出口未见链路')
        number = nat.acl or NAT_ACL_BASE
        if number in acls:
            if not any('permit' in rule.lower().split() for rule in acls[number].rules):
                yield Issue('warning', where, f'ACL {number} 没有 permit 规则')
        else:
            transit = {str(v.id) for v in p.vlans if v.transit}
            if not any(set(site.vlans) - transit for site in p.sites):
                yield Issue('warning', where, '没有业务网段，自动 NAT ACL 将为空')


def _untagged(port):
    if port is None:
        return 1
    if port.type == 'access':
        return port.vlan
    if port.type == 'trunk':
        return port.pvid or 1
    return None


def _terminal(p, terminal, peer, port, interfaces, segments, root):
    t = terminal.terminal
    if not t or t.dhcp or not t.ip:
        return
    addr = IPv4Interface(t.ip)
    nets = set()
    if port and port.type == 'routed':
        nets.add(interfaces[port.port].network)
    elif (vid := _untagged(port)) is not None:
        nets.update(segments.get(root((peer.name, vid)), ()))
        for site in p.sites:
            if site.code == (peer.site or terminal.site) and str(vid) in site.vlans:
                nets.add(IPv4Network(site.vlans[str(vid)], strict=False))
    if not nets:
        yield Issue('warning', terminal.name, f'{peer.name} 缺少接入网段信息，无法核对静态地址 {addr}')
    elif addr.network not in nets:
        yield Issue('warning', terminal.name, f'{addr} 与 {peer.name} 接入网段 {", ".join(map(str, sorted(nets)))} 不符')


def _links(p, interfaces, areas):
    ports = {(d.name, pt.port): pt for d in p.devices for pt in d.ports}
    # 每个 VLAN 独立合并连通分量。并行链路也可能成环，实际转发取决于 STP 或聚合。
    parent = {}
    terminals = []
    gateways = [((d.name, s.vlan), interfaces[d.name][f'Vlanif{s.vlan}'].network)
                for d in p.devices for s in d.svis]

    def root(node):
        while node != parent.setdefault(node, node):
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    for i, link in enumerate(p.links):
        a, b = p.device(link.a), p.device(link.b)
        left, right = (a.name, link.a_port), (b.name, link.b_port)
        x, y = ports.get(left), ports.get(right)
        where = f'links[{i}] {a.name} {link.a_port} / {b.name} {link.b_port}'
        if left in areas and right in areas and areas[left].isdisjoint(areas[right]):
            yield Issue('warning', where, 'OSPF 直连接口区域不一致')
        if a.ospf and b.ospf and x and y and x.type == y.type == 'routed':
            if (left in areas) != (right in areas):
                yield Issue('warning', where, 'OSPF network 只匹配直连链路一端，请核对邻接规划')
            elif left in areas and interfaces[a.name][link.a_port].network != interfaces[b.name][link.b_port].network:
                yield Issue('warning', where, 'OSPF 直连接口网段或掩码不一致')
        for dev, name, peer, pt in ((a, link.a_port, b, y), (b, link.b_port, a, x)):
            if dev.spec.category == 'terminal':
                terminals.append((dev, peer, pt))
            vid = _untagged(pt)
            if peer.spec.category == 'switch' and vid is not None and name in interfaces[dev.name]:
                gateways.append(((peer.name, vid), interfaces[dev.name][name].network))
            tags = {s.vlan for s in dev.subinterfaces if s.port == name}
            if tags and pt and pt.type == 'trunk':
                missing = tags - set(pt.allow)
                for tag in tags - missing - {pt.pvid or 1}:
                    addr = interfaces[dev.name].get(f'{name}.{tag}')
                    if addr is not None:
                        gateways.append(((peer.name, tag), addr.network))
                if missing:
                    yield Issue('warning', where, f'Trunk 未放通子接口 VLAN {sorted(missing)}')
                if (pt.pvid or 1) in tags:
                    yield Issue('warning', where, f'PVID {pt.pvid or 1} 出口去标签，与 dot1q 子接口不符')
            elif tags and pt and pt.type == 'access':
                yield Issue('warning', where, 'Access 口不携带 dot1q 子接口所需标签')
        if a.spec.category != 'switch' or b.spec.category != 'switch':
            if not (x and y and x.type == y.type == 'trunk'):
                continue
        if any(pt and pt.type not in ('access', 'trunk', 'hybrid') for pt in (x, y)):
            continue
        if x and y and x.type == y.type == 'trunk':
            if (x.pvid or 1) != (y.pvid or 1):
                yield Issue('warning', where, f'Trunk PVID 不一致：{x.pvid or 1} / {y.pvid or 1}')
            diff = set(x.allow) ^ set(y.allow)
            if diff:
                yield Issue('warning', where, f'Trunk 两端放通的 VLAN 不一致：{sorted(diff)}')
        elif x and y and {x.type, y.type} == {'access', 'trunk'}:
            yield Issue('warning', where, 'Access 与 Trunk 混接，请核对未标记流量')
        elif x and y and x.type == y.type == 'access' and x.vlan != y.vlan:
            yield Issue('warning', where, f'Access 两端 VLAN 不同：{x.vlan} / {y.vlan}，请核对是否有意互通')
        common = _vlans(x) & _vlans(y)
        cycles = []
        for vid in sorted(common):
            u, v = root((a.name, vid)), root((b.name, vid))
            if u == v:
                cycles.append(vid)
            else:
                parent[u] = v
        if cycles:
            yield Issue('warning', where, f'VLAN {cycles} 有潜在二层环路，请核对 STP 或链路聚合')

    segments = {}
    for node, net in gateways:
        segments.setdefault(root(node), set()).add(net)
    for dev, peer, pt in terminals:
        yield from _terminal(p, dev, peer, pt, interfaces[peer.name], segments, root)


def _vlans(port):
    if port is None:
        return {1}
    return {port.vlan} if port.type == 'access' else set(port.allow)


def _wireless(p):
    aps = {d.name: d.site for d in p.devices if d.spec.category == 'ap'}
    controllers = [d for d in p.devices if d.wlan]
    assigned = set()
    for ac in controllers:
        names = ac.wlan.aps
        if names is None:
            names = [name for name, site in aps.items() if site == ac.site]
        for name in names:
            if name not in aps:
                yield Issue('error', ac.name, f'wlan.aps 中的 {name!r} 不是规划中的 AP')
            elif name in assigned:
                yield Issue('error', ac.name, f'wlan.aps 重复分配 AP {name}')
            assigned.add(name)
    if controllers:
        for name in sorted(aps.keys() - assigned):
            yield Issue('warning', name, '未列入任何 AC 的 AP 名单，需核对 wlan.aps 和 SSID 广播')


def lint(p: Planning) -> list[Issue]:
    """仅返回增量诊断，调用方负责先排除 validate 的错误。"""
    out = list(_wireless(p))
    interfaces = {d.name: _interfaces(p, d) for d in p.devices}
    owners = {addr.ip: f'{dev} {port}' for dev, ports in interfaces.items() for port, addr in ports.items()}
    linked = {d.name: set() for d in p.devices}
    for link in p.links:
        linked[link.a].add(link.a_port.lower())
        linked[link.b].add(link.b_port.lower())
    for d in p.devices:
        t = d.terminal
        if d.spec.category == 'terminal' and t and not t.dhcp and t.ip:
            owners[IPv4Interface(t.ip).ip] = d.name
    ids, areas = {}, {}
    for d in p.devices:
        for pt in d.ports:
            if pt.type == 'trunk' and pt.pvid not in (None, 1) and pt.pvid not in pt.allow:
                out.append(Issue('warning', d.name, f'{pt.port} Trunk 未放通 PVID {pt.pvid}'))
        local = interfaces[d.name]
        out.extend(_routes(d, local, owners))
        out.extend(_ospf(d, local, ids, areas))
        out.extend(_dhcp(d, local, owners))
        out.extend(_policies(p, d, local, linked[d.name]))
    out.extend(_links(p, interfaces, areas))
    return out
