"""Compile structured device fields into IOS running-config lines."""
from __future__ import annotations

import ipaddress as ip
import re


IOS_KEYS = {
    'interfaces', 'vlans', 'ip_routing', 'ipv6_routing', 'default_gateway', 'dhcp',
    'routes', 'rip', 'ospf', 'eigrp', 'acls', 'nat', 'extra_ios',
}
_INTERFACE = {
    'description', 'ip', 'ipv6', 'access', 'portfast', 'trunk', 'native', 'routed',
    'dot1q', 'helper', 'acl_in', 'acl_out', 'nat', 'encapsulation', 'shutdown', 'extra_ios',
}


def fields(value, path, allowed, required=()):
    if not isinstance(value, dict):
        raise ValueError(f'{path}: 需要对象')
    for key in value:
        if key not in allowed:
            raise ValueError(f'{path}.{key}: 未知字段')
    for key in required:
        if key not in value:
            raise ValueError(f'{path}.{key}: 缺少必填字段')
    return value


def array(value, path, nonempty=False):
    if not isinstance(value, list) or (nonempty and not value):
        raise ValueError(f'{path}: 需要{"非空" if nonempty else ""}数组')
    return value


def integer(value, path, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{path}: 需要 {low} 至 {high} 的整数')
    return value


def flag(obj, key, path, default=False):
    value = obj.get(key, default)
    if type(value) is not bool:
        raise ValueError(f'{path}.{key}: 需要布尔值')
    return value


def choice(value, path, options):
    if not isinstance(value, str) or value not in options:
        raise ValueError(f'{path}: 需要 {", ".join(options)}')
    return value


def _line(value, path):
    if not isinstance(value, str) or not value.strip() or not value.isprintable():
        raise ValueError(f'{path}: 需要单行非空文字')
    return value.strip()


def _name(value, path):
    if not isinstance(value, str) or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]*', value):
        raise ValueError(f'{path}: 需要单个 IOS 名称')
    return value


def _parse(value, path, parser, version, kind):
    try:
        if not isinstance(value, str) or '%' in value:
            raise ValueError
        if parser != ip.ip_address and not re.search(r'/[0-9]{1,3}$', value):
            raise ValueError
        result = parser(value)
        if version and result.version != version:
            raise ValueError
        return result
    except ValueError:
        raise ValueError(f'{path}: 无效 IPv{version or "4/6"} {kind} {value!r}') from None


def network(value, path, version=4):
    return _parse(value, path, ip.ip_network, version, '网段 CIDR')


def address(value, path, version=4):
    return _parse(value, path, ip.ip_address, version, '地址')


def usable(addr, net, path):
    if addr not in net or (net.prefixlen < 31 and addr in (net.network_address, net.broadcast_address)):
        raise ValueError(f'{path}: {addr} 不是 {net} 内的主机地址')
    return addr


def interface_ip(value, path, version=4):
    iface = _parse(value, path, ip.ip_interface, version, '接口 CIDR')
    if version == 4:
        usable(iface.ip, iface.network, path)
    return iface


def _extra(obj, path, local=False):
    result = []
    for i, raw in enumerate(array(obj.get('extra_ios', []), path + '.extra_ios')):
        p = f'{path}.extra_ios[{i}]'
        line = _line(raw, p)
        command = ' '.join(line.lower().split())
        if command in ('end', 'exit'):
            raise ValueError(f'{p}: 配置块由编译器结束')
        verb = command.removeprefix('no ').removeprefix('default ')
        if verb.startswith(('int ', 'interface ', 'hostname ', 'clock rate')):
            raise ValueError(f'{p}: 接口块、主机名及 DCE 时钟由规划生成')
        if local and (verb in ('shutdown', 'shut', 'switchport') or verb.startswith((
                'ip address', 'ipv6 address', 'ip helper-address', 'ip access-group',
                'ip nat ', 'encapsulation ', 'switchport mode ', 'switchport access ', 'switchport trunk '))):
            raise ValueError(f'{p}: 请使用对应的结构化接口字段，避免覆盖规划')
        if local:
            result.append(' ' + line)
        else:
            result.append(raw.rstrip())
    return result


def _dhcp(pools, path):
    lines, names, nets = [], set(), []
    for i, pool in enumerate(array(pools, path)):
        p = f'{path}[{i}]'
        fields(pool, p, {'name', 'network', 'gateway', 'exclude', 'dns'}, ('name', 'network', 'gateway'))
        name = _name(pool['name'], p + '.name')
        if name in names:
            raise ValueError(f'{p}.name: 重复地址池 {name}')
        names.add(name)
        net = network(pool['network'], p + '.network')
        if net.prefixlen > 30 or any(net.overlaps(other) for other in nets):
            raise ValueError(f'{p}.network: 地址池 {net} 太小或与已有地址池重叠')
        nets.append(net)
        gw = usable(address(pool['gateway'], p + '.gateway'), net, p + '.gateway')
        ranges = []
        for j, pair in enumerate(array(pool.get('exclude', []), p + '.exclude')):
            q = f'{p}.exclude[{j}]'
            if len(array(pair, q)) != 2:
                raise ValueError(f'{q}: 需要起止地址对')
            lo, hi = (usable(address(v, f'{q}[{k}]'), net, q) for k, v in enumerate(pair))
            if lo > hi or any(a <= hi and b >= lo for a, b in ranges):
                raise ValueError(f'{q}: 排除范围倒置或重叠')
            ranges.append((lo, hi))
        if not any(a <= gw <= b for a, b in ranges):
            ranges.append((gw, gw))
        if sum(int(b) - int(a) + 1 for a, b in ranges) >= net.num_addresses - 2:
            raise ValueError(f'{p}.exclude: 地址池无可用地址')
        for a, b in sorted(ranges):
            lines.append(f'ip dhcp excluded-address {a}' + (f' {b}' if b != a else ''))
        lines.extend(['!', f'ip dhcp pool {name}', f' network {net.network_address} {net.netmask}',
                      f' default-router {gw}'])
        if 'dns' in pool:
            lines.append(' dns-server ' + str(address(pool['dns'], p + '.dns')))
        lines.append('!')
    return lines


def _acl_match(value, path):
    if value == 'any':
        return value
    if isinstance(value, str) and '/' in value:
        net = network(value, path)
        if net.prefixlen != 32:
            return f'{net.network_address} {net.hostmask}'
        value = str(net.network_address)
    return f'host {address(value, path)}'


def _acls(acls, path):
    lines, names, folded = [], set(), set()
    for i, acl in enumerate(array(acls, path)):
        p = f'{path}[{i}]'
        fields(acl, p, {'name', 'type', 'rules'}, ('name', 'rules'))
        name = _name(acl['name'], p + '.name')
        if name.casefold() in folded:
            raise ValueError(f'{p}.name: ACL {name} 重复')
        folded.add(name.casefold())
        names.add(name)
        kind = choice(acl.get('type', 'extended'), p + '.type', ('standard', 'extended'))
        if name.isdigit():
            limits = ((1, 99), (1300, 1999)) if kind == 'standard' else ((100, 199), (2000, 2699))
            if len(name) > 4 or name.startswith('0') or not any(a <= int(name) <= b for a, b in limits):
                raise ValueError(f'{p}.name: 编号与 {kind} 类型不匹配')
            prefix = f'access-list {name} '
        else:
            if not name[0].isalpha():
                raise ValueError(f'{p}.name: 命名 ACL 须以字母开头')
            lines.append(f'ip access-list {kind} {name}')
            prefix = ' '
        for j, rule in enumerate(array(acl['rules'], p + '.rules', True)):
            q = f'{p}.rules[{j}]'
            standard = kind == 'standard'
            required = ('action', 'src') if standard else ('action', 'src', 'dst', 'protocol')
            fields(rule, q, required if standard else (*required, 'port'), required)
            action = choice(rule['action'], q + '.action', ('permit', 'deny'))
            src = _acl_match(rule['src'], q + '.src')
            if standard:
                lines.append(f'{prefix}{action} {src}')
                continue
            proto = choice(rule['protocol'], q + '.protocol', ('ip', 'icmp', 'tcp', 'udp'))
            dst = _acl_match(rule['dst'], q + '.dst')
            line = f'{prefix}{action} {proto} {src} {dst}'
            if 'port' in rule:
                if proto not in ('tcp', 'udp'):
                    raise ValueError(f'{q}.port: 仅 TCP/UDP 可指定目的端口')
                line += ' eq ' + str(integer(rule['port'], q + '.port', 1, 65535))
            lines.append(line)
        lines.append('!')
    return lines, names


def _nat(nat, path, interfaces, acls):
    fields(nat, path, {'overload', 'static', 'forwards'})
    roles = {name: cfg.get('nat') for name, cfg in interfaces.items()}
    if not {'inside', 'outside'}.issubset(roles.values()):
        raise ValueError(f'{path}: interfaces 须指定 nat inside 与 outside')
    lines, bindings = [], {'inside': {}, 'outside': {}}
    for key in ('static', 'forwards'):
        forward = key == 'forwards'
        required = ('inside', 'outside')
        if forward:
            required += ('protocol', 'inside_port', 'outside_port')
        for i, item in enumerate(array(nat.get(key, []), f'{path}.{key}')):
            p = f'{path}.{key}[{i}]'
            fields(item, p, required, required)
            proto = choice(item['protocol'], p + '.protocol', ('tcp', 'udp')) if forward else ''
            line = 'ip nat inside source static' + (' ' + proto if forward else '')
            for side in ('inside', 'outside'):
                addr = address(item[side], f'{p}.{side}')
                line += f' {addr}'
                port = None
                if forward:
                    port = integer(item[side + '_port'], f'{p}.{side}_port', 1, 65535)
                    line += f' {port}'
                seen = bindings[side].setdefault(addr, set())
                if (not forward and seen) or ('', None) in seen or (proto, port) in seen:
                    raise ValueError(f'{p}.{side}: NAT 映射冲突 {addr}')
                seen.add((proto, port))
            lines.append(line)
    if 'overload' in nat:
        p = path + '.overload'
        rule = fields(nat['overload'], p, ('acl', 'interface'), ('acl', 'interface'))
        acl = _name(rule['acl'], p + '.acl')
        if acl not in acls:
            raise ValueError(f'{p}.acl: 未定义 ACL {acl}')
        port = _line(rule['interface'], p + '.interface')
        if roles.get(port) != 'outside':
            raise ValueError(f'{p}.interface: {port} 不是 NAT 外部接口')
        lines.append(f'ip nat inside source list {acl} interface {port} overload')
    if not lines:
        raise ValueError(f'{path}: 缺少 NAT 规则')
    return lines + ['!']


def _routes(routes, ports, enabled):
    lines = []
    for i, route in enumerate(array(routes, 'routes')):
        p = f'routes[{i}]'
        fields(route, p, {'network', 'via', 'interface', 'distance'}, ('network',))
        net = network(route['network'], p + '.network', None)
        if not enabled[net.version]:
            raise ValueError(f'{p}.network: 未开启 IPv{net.version} 路由')
        line = f'ip route {net.network_address} {net.netmask}' if net.version == 4 else f'ipv6 route {net}'
        if 'interface' in route:
            line += ' ' + choice(route['interface'], p + '.interface', ports)
        if 'via' in route:
            via = address(route['via'], p + '.via', net.version)
            if via.version == 6 and via.is_link_local and 'interface' not in route:
                raise ValueError(f'{p}.interface: IPv6 链路本地下一跳须指定出接口')
            line += f' {via}'
        elif 'interface' not in route:
            raise ValueError(f'{p}: 需要 via 或 interface')
        if 'distance' in route:
            line += ' ' + str(integer(route['distance'], p + '.distance', 1, 254))
        if line in lines:
            raise ValueError(f'{p}: 静态路由重复')
        lines.append(line)
    return lines + (['!'] if lines else [])


def _process(proto, obj, ports):
    keys = {'rip': set(), 'ospf': {'process', 'router_id'}, 'eigrp': {'asn', 'router_id'}}
    fields(obj, proto, {'networks', 'passive'} | keys[proto], ('networks',))
    if proto == 'rip':
        lines = ['router rip', ' version 2']
    else:
        key = 'process' if proto == 'ospf' else 'asn'
        number = integer(obj.get(key), proto + '.' + key, 1, 65535)
        lines = [f'router {proto} {number}']
        if 'router_id' in obj:
            cmd = 'router-id' if proto == 'ospf' else 'eigrp router-id'
            lines.append(f' {cmd} ' + str(address(obj['router_id'], proto + '.router_id')))
    areas = {}
    for i, item in enumerate(array(obj['networks'], proto + '.networks', True)):
        p = f'{proto}.networks[{i}]'
        if proto == 'ospf':
            fields(item, p, ('network', 'area'), ('network', 'area'))
            net = network(item['network'], p + '.network')
            area = integer(item['area'], p + '.area', 0, 4294967295)
            if areas.setdefault(net, area) != area:
                raise ValueError(f'{p}.area: {net} 指定了多个区域')
            cmd = f' network {net.network_address} {net.hostmask} area {area}'
        elif proto == 'eigrp':
            net = network(item, p)
            cmd = f' network {net.network_address} {net.hostmask}'
        else:
            # IOS RIP network statements select the classful major network.
            net = network(item, p)
            first = int(net.network_address) >> 24
            major = 8 if first < 128 else 16 if first < 192 else 24
            if not 0 < first < 224 or first == 127 or net.prefixlen < major:
                raise ValueError(f'{p}: {net} 不属于单一可用主类网络')
            cmd = f' network {net.supernet(new_prefix=major).network_address}'
        if cmd not in lines:
            lines.append(cmd)
    if proto != 'ospf':
        lines.append(' no auto-summary')
    for j, name in enumerate(array(obj.get('passive', []), proto + '.passive')):
        lines.append(' passive-interface ' + choice(name, f'{proto}.passive[{j}]', ports))
    return lines + ['!']


def _vlan(value, path):
    vid = integer(value, path, 1, 4094)
    if 1002 <= vid <= 1005:
        raise ValueError(f'{path}: 保留 VLAN {vid}')
    return vid


def _vlans(device, needed):
    declared, names, lines = {}, set(), []
    for i, item in enumerate(array(device.get('vlans', []), 'vlans')):
        p = f'vlans[{i}]'
        fields(item, p, {'id', 'name'}, ('id',))
        vid = _vlan(item['id'], p + '.id')
        if vid in declared:
            raise ValueError(f'{p}.id: VLAN {vid} 重复')
        declared[vid] = None
        if 'name' in item:
            name = _name(item['name'], p + '.name')
            if vid == 1 or name in names or len(name) > 32:
                raise ValueError(f'{p}.name: 默认 VLAN 不允许改名，其他名称须唯一且最多 32 个字符')
            names.add(name)
            declared[vid] = name
    for vid, path in needed.items():
        if vid != 1 and 'vlans' in device and vid not in declared:
            raise ValueError(f'{path}: 未声明 VLAN {vid}')
        declared.setdefault(vid, None)
    for vid, name in sorted(declared.items()):
        if vid == 1:
            continue
        lines.append(f'vlan {vid}')
        if name:
            lines.append(f' name {name}')
        lines.append('!')
    return lines


def _switchport(conf, path, model, needed):
    lines = []
    bad = conf.keys() & {'ip', 'ipv6', 'acl_in', 'acl_out', 'nat', 'helper'}
    if bad:
        raise ValueError(f'{path}.{min(bad)}: 二层端口与三层配置冲突')
    if 'access' in conf and 'trunk' in conf:
        raise ValueError(f'{path}: access 与 trunk 冲突')
    if 'access' in conf:
        vid = _vlan(conf['access'], path + '.access')
        needed[vid] = path + '.access'
        lines.extend([' switchport mode access', f' switchport access vlan {vid}'])
    if 'trunk' in conf:
        allowed = array(conf['trunk'], path + '.trunk', True)
        for i, v in enumerate(allowed):
            key = f'{path}.trunk[{i}]'
            needed[_vlan(v, key)] = key
        if len(set(allowed)) != len(allowed):
            raise ValueError(f'{path}.trunk: VLAN 重复')
        if model == '3560-24PS':
            lines.append(' switchport trunk encapsulation dot1q')
        lines.append(' switchport mode trunk')
        if 'native' in conf:
            vid = _vlan(conf['native'], path + '.native')
            if vid not in allowed:
                raise ValueError(f'{path}.native: 不在 trunk 放行列表')
            lines.append(f' switchport trunk native vlan {vid}')
        lines.append(' switchport trunk allowed vlan ' + ','.join(map(str, sorted(allowed))))
    elif 'native' in conf:
        raise ValueError(f'{path}.native: 需要 trunk')
    if flag(conf, 'portfast', path):
        if 'access' not in conf:
            raise ValueError(f'{path}.portfast: 需要 access')
        lines.append(' spanning-tree portfast')
    return lines


def _interfaces(device, used, kind, acls):
    physical = array(device.get('ports'), 'ports')
    if not all(isinstance(p, str) for p in physical):
        raise ValueError('ports: 需要完整接口名数组')
    for i, port in enumerate(array(used, 'used')):
        choice(port, f'used[{i}]', physical)
    configs = device.get('interfaces', {})
    if not isinstance(configs, dict):
        raise ValueError('interfaces: 需要以完整端口名为键的对象')
    router = kind == 'router'
    needed, tags, parents, nets, addresses = {}, set(), set(), {}, {}
    for name, conf in configs.items():
        path = f'interfaces.{name}'
        fields(conf, path, _INTERFACE)
        if not isinstance(name, str):
            raise ValueError(f'{path}: 接口名需要字符串')
        svi = re.fullmatch(r'Vlan([1-9][0-9]{0,3})', name)
        loop = re.fullmatch(r'Loopback(0|[1-9][0-9]{0,8})', name)
        base, dot, suffix = name.partition('.')
        if router and dot and base in physical and 'Ethernet' in base and re.fullmatch(r'[1-9][0-9]{0,8}', suffix):
            tag = _vlan(conf.get('dot1q'), path + '.dot1q')
            if (base, tag) in tags:
                raise ValueError(f'{path}.dot1q: {base} 上标签 {tag} 重复')
            tags.add((base, tag))
            parents.add(base)
        elif 'dot1q' in conf:
            raise ValueError(f'{path}.dot1q: 需要路由器以太网子接口')
        elif svi and not router:
            needed[_vlan(int(svi[1]), path)] = path
        elif name not in physical and not (loop and kind != 'switch'):
            raise ValueError(f'{path}: 无此接口，请核对型号、模块和完整端口名')
        for key, version in (('ip', 4), ('ipv6', 6)):
            if key not in conf:
                continue
            iface = interface_ip(conf[key], f'{path}.{key}', version)
            if iface.ip.is_unspecified or iface.ip.is_multicast or iface.ip.is_loopback:
                raise ValueError(f'{path}.{key}: 需要单播地址')
            addresses[name, key] = iface
            net = iface.network
            for other, other_path in nets.items():
                if net.version == other.version and net.overlaps(other):
                    raise ValueError(f'{path}.{key}: {net} 与 {other_path} 的 {other} 重叠')
            nets[net] = path + '.' + key

    lines, routed_ports = [], []
    ports = [n for n in physical if router or n in used or n in configs]
    ports.extend(sorted(n for n in configs if n not in physical))
    for name in ports:
        conf = configs.get(name, {})
        path = f'interfaces.{name}'
        lines.append('interface ' + name)
        if 'description' in conf:
            lines.append(' description ' + _line(conf['description'], path + '.description'))
        routed = flag(conf, 'routed', path)
        if 'routed' in conf and (kind != 'multilayerswitch' or name not in physical):
            raise ValueError(f'{path}.routed: 仅限三层交换机物理口')
        if routed:
            lines.append(' no switchport')
        bridge = not router and name in physical and not routed
        if bridge:
            lines.extend(_switchport(conf, path, device.get('model'), needed))
        else:
            routed_ports.append(name)
            bad = conf.keys() & {'access', 'trunk', 'native', 'portfast'}
            if bad:
                raise ValueError(f'{path}.{min(bad)}: 需要二层交换机端口')
        if 'dot1q' in conf:
            lines.append(f" encapsulation dot1Q {conf['dot1q']}")
        if 'encapsulation' in conf:
            if not name.startswith('Serial'):
                raise ValueError(f'{path}.encapsulation: 需要串口')
            lines.append(' encapsulation ' + choice(conf['encapsulation'], path + '.encapsulation', ('ppp', 'hdlc')))
        if 'ip' in conf:
            iface = addresses[name, 'ip']
            lines.append(f' ip address {iface.ip} {iface.netmask}')
        elif router and name in physical:
            lines.append(' no ip address')
        if 'ipv6' in conf:
            lines.append(' ipv6 address ' + str(addresses[name, 'ipv6']))
        if 'helper' in conf:
            if 'ip' not in conf or kind == 'switch' or not device.get('ip_routing', router):
                raise ValueError(f'{path}.helper: DHCP 中继需要开启路由并配置 IPv4 地址')
            lines.append(' ip helper-address ' + str(address(conf['helper'], path + '.helper')))
        for direction in ('in', 'out'):
            key = 'acl_' + direction
            if key in conf:
                acl = _name(conf[key], path + '.' + key)
                if acl not in acls:
                    raise ValueError(f'{path}.{key}: 未定义 ACL {acl}')
                lines.append(f' ip access-group {acl} {direction}')
        if 'nat' in conf:
            if not router or 'nat' not in device or 'ip' not in conf:
                raise ValueError(f'{path}.nat: 需要路由器 NAT 规则及接口 IPv4 地址')
            lines.append(' ip nat ' + choice(conf['nat'], path + '.nat', ('inside', 'outside')))
        lines.extend(_extra(conf, path, True))
        idle = router and name not in used and not conf and name not in parents
        lines.extend([' shutdown' if flag(conf, 'shutdown', path, idle) else ' no shutdown', '!'])
    return lines, needed, routed_ports


def compile_ios(device: dict, used: list[str]) -> list[str]:
    """Emit all interface blocks needed by PT. The link planner owns the DCE clock."""
    from .plan import DEVICE
    fields(device, 'device', (DEVICE - {'ios'}) | IOS_KEYS, ('kind', 'ports'))
    kind = choice(str(device.get('kind')).lower(), 'kind', ('router', 'switch', 'multilayerswitch'))
    hostname = device.get('name', device.get('id'))
    if not isinstance(hostname, str) or not re.fullmatch(r'[A-Za-z0-9_.-]+', hostname):
        hostname = device.get('id')
    lines = ['hostname ' + _name(hostname, 'id'), '!']
    acls, names = _acls(device.get('acls', []), 'acls')
    blocks, needed, ports = _interfaces(device, used, kind, names)
    if kind == 'router' and 'vlans' in device:
        raise ValueError('vlans: VLAN 数据库需要交换机')
    lines.extend(_vlans(device, needed))
    v4 = flag(device, 'ip_routing', 'device', kind == 'router')
    v6 = flag(device, 'ipv6_routing', 'device', kind != 'switch' and any(
        'ipv6' in c for c in device.get('interfaces', {}).values()))
    if kind == 'switch' and (v4 or v6 or 'dhcp' in device):
        raise ValueError('ip_routing/ipv6_routing/dhcp: 二层交换机不支持路由和 DHCP 池')
    if not v4 and any(k in device for k in ('rip', 'ospf', 'eigrp', 'nat')):
        raise ValueError('ip_routing: IPv4 路由协议及 NAT 需要开启路由')
    if 'ip_routing' in device:
        lines.append('ip routing' if v4 else 'no ip routing')
    if v6 or 'ipv6_routing' in device:
        lines.append('ipv6 unicast-routing' if v6 else 'no ipv6 unicast-routing')
    if 'default_gateway' in device:
        if v4:
            raise ValueError('default_gateway: 路由开启时请配置默认路由')
        lines.append('ip default-gateway ' + str(address(device['default_gateway'], 'default_gateway')))
    if lines[-1] != '!':
        lines.append('!')
    lines.extend(_dhcp(device.get('dhcp', []), 'dhcp'))
    lines.extend(acls)
    lines.extend(blocks)
    lines.extend(_routes(device.get('routes', []), ports, {4: v4, 6: v6}))
    for proto in ('rip', 'ospf', 'eigrp'):
        if proto in device:
            lines.extend(_process(proto, device[proto], ports))
    if 'nat' in device:
        lines.extend(_nat(device['nat'], 'nat', device.get('interfaces', {}), names))
    lines.extend(_extra(device, 'device'))
    if lines[-1] != '!':
        lines.append('!')
    return lines + ['end']
