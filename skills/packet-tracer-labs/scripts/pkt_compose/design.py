"""Expand site and department requirements into a replayable device-level plan."""
from __future__ import annotations

from copy import deepcopy
import ipaddress as ip
import re

from . import catalog
from .ios import (IOS_KEYS, address, array, choice, compile_ios, fields, flag, integer,
                  interface_ip, network, usable)

__all__ = ['design', 'IOS_KEYS', 'compile_ios']

_DEVICE = {'id', 'name', 'model', 'x', 'y', 'locked', 'power', 'port'}
_HOST = _DEVICE | {'nic', 'ip', 'dns', 'services', 'ipv6', 'gateway6'}
_ROUTER = _DEVICE | {'modules', 'interfaces', 'extra_ios', 'routes', 'rip', 'ospf',
                     'eigrp', 'ipv6_routing', 'acls', 'nat'}
_SWITCH = _DEVICE | {'interfaces', 'extra_ios'}
_DEPT = {'id', 'people', 'sample', 'network', 'vlan', 'gateway', 'dhcp', 'dns', 'hosts'}


def _id(value, path):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,62}', value):
        raise ValueError(f'{path}: 需要稳定 ID')
    return value


def _reserve(used, value, path):
    if value in used:
        raise ValueError(f'{path}: {value} 已分配给 {used[value]}')
    used[value] = path


def _prepare(dept, path):
    fields(dept, path, _DEPT, ('id', 'people'))
    dept['_path'] = path
    _id(dept['id'], path + '.id')
    people = integer(dept['people'], path + '.people', 1, 2**32 - 3)
    sample = integer(dept.setdefault('sample', people), path + '.sample', 1, people)
    hosts = array(dept.setdefault('hosts', []), path + '.hosts')
    if len(hosts) > sample:
        raise ValueError(f'{path}.hosts: 显式主机数超过部署数 {sample}')
    if 'dns' in dept:
        address(dept['dns'], path + '.dns')
    net = network(dept['network'], path + '.network') if 'network' in dept else None
    fixed = {}
    for i, host in enumerate(hosts):
        p = f'{path}.hosts[{i}]'
        fields(host, p, _HOST)
        if 'ip' in host and host['ip'] not in ('dhcp', 'auto'):
            iface = interface_ip(host['ip'], p + '.ip')
            if net is not None and iface.network != net:
                raise ValueError(f'{p}.ip: {iface} 与部门网段 {net} 冲突')
            net = iface.network
            _reserve(fixed, iface.ip, p + '.ip')
    static = sum(h.get('ip', 'dhcp') != 'dhcp' for h in hosts)
    dhcp = flag(dept, 'dhcp', path, static < people)
    dept['dhcp'] = dhcp
    required = max(people, static + int(dhcp)) + 3  # 网关、网络号、广播地址
    prefix = 32 - (required - 1).bit_length()
    if 'gateway' in dept:
        gateway = address(dept['gateway'], path + '.gateway')
        _reserve(fixed, gateway, path + '.gateway')
        if net is None:
            net = ip.ip_network((gateway, prefix), strict=False)
        usable(gateway, net, path + '.gateway')
    if net is not None and net.num_addresses < required:
        raise ValueError(f'{path}.network: {net} 容纳不了 {people} 个终端、网关及所需租约')
    dept.update(_net=net, _fixed=fixed, _prefix=prefix)


def _allocate(departments, site_net, router, path):
    """Reserve explicit CIDRs and VLANs first. Pack the largest remaining subnets first."""
    free, vlans = [site_net], {}

    def reserve(net, key):
        block = next((n for n in free if net.subnet_of(n)), None)
        if block is None:
            raise ValueError(f'{key}: {net} 超出 {site_net} 或与已保留网段重叠')
        free.remove(block)
        free.extend(block.address_exclude(net))

    for port, conf in router['interfaces'].items():
        key = f'{path}.router.interfaces.{port}'
        if not isinstance(conf, dict):
            raise ValueError(f'{key}: 需要接口对象')
        if 'ip' in conf:
            net = interface_ip(conf['ip'], key + '.ip').network
            if net.overlaps(site_net):
                reserve(net, key + '.ip')
    for d in departments:
        if 'vlan' in d:
            key = d['_path'] + '.vlan'
            _reserve(vlans, integer(d['vlan'], key, 2, 1001), key)
        if d['_net'] is not None:
            reserve(d['_net'], d['_path'] + '.network')
    for d in sorted(departments, key=lambda row: row['_prefix']):
        if d['_net'] is not None:
            continue
        prefix = d['_prefix']
        block = min((n for n in free if n.prefixlen <= prefix), default=None)
        if block is None:
            raise ValueError(f"{d['_path']}.network: {site_net} 没有足够的连续地址分配 /{prefix}")
        d['_net'] = ip.ip_network((block.network_address, prefix))
        reserve(d['_net'], d['_path'] + '.network')
    candidates = [*range(10, 1001, 10), *(n for n in range(2, 1002) if n % 10)]
    available = (n for n in candidates if n not in vlans)
    for d in departments:
        if 'vlan' not in d:
            d['vlan'] = next(available, None)
            if d['vlan'] is None:
                raise ValueError(f"{d['_path']}.vlan: 站点可用 VLAN 已耗尽")
        if 'gateway' not in d:
            gw = next(a for a in d['_net'].hosts() if a not in d['_fixed'])
            d['gateway'] = str(gw)
            d['_fixed'][gw] = d['_path'] + '.gateway'


def _exclusions(fixed):
    pairs = []
    for addr in sorted(fixed):
        if pairs and pairs[-1][1] + 1 == addr:
            pairs[-1][1] = addr
        else:
            pairs.append([addr, addr])
    return [[str(a), str(b)] for a, b in pairs]


def _equipment(obj, path, site, default_id, default_model, target, kinds):
    obj['site'] = site
    _id(obj.setdefault('id', default_id), path + '.id')
    model = obj.setdefault('model', default_model)
    if not isinstance(model, str) or model not in catalog.SUPPORTED:
        raise ValueError(f'{path}.model: 未支持的型号 {model!r}')
    modules = array(obj.get('modules', []), path + '.modules')
    try:
        spec = catalog.capabilities(model, target, modules)
    except ValueError as exc:
        raise ValueError(f'{path}.modules: {exc}') from exc
    if spec['kind'].lower() not in kinds:
        raise ValueError(f'{path}.model: {model} 与设备用途冲突')
    # 3650 的 1/1/* 是 SFP 插槽。高层设计只自动连接铜缆网口。
    return [n for n in spec['ports'] if 'Ethernet' in n and not (
        model == '3650-24PS' and '1/1/' in n)]


def _available(device, ports, plan, path):
    extra = device.setdefault('interfaces', {})
    if not isinstance(extra, dict) or not all(isinstance(n, str) for n in extra):
        raise ValueError(f'{path}.interfaces: 需要对象')
    reserved = {name.partition('.')[0] for name in extra}
    for link in plan['links']:
        for side in ('a', 'b'):
            endpoint = link.get(side) if isinstance(link, dict) else None
            if isinstance(endpoint, str) and endpoint.startswith(device['id'] + ':'):
                reserved.add(endpoint.partition(':')[2])
    return [name for name in ports if name not in reserved]


def _take(ports, device, path):
    if not ports:
        raise ValueError(f'{path}.port: 没有空闲的铜缆网口')
    port = choice(device.pop('port', ports[0]), path + '.port', ports)
    ports.remove(port)
    return port


def _link(plan, a, pa, b, pb, trunk=False):
    left, right = f"{a['id']}:{pa}", f"{b['id']}:{pb}"
    link_id = ('trunk-' if trunk else 'access-') + b['id']
    plan['links'].append({'id': link_id, 'a': left, 'b': right})
    plan['decisions'].append(f'{link_id} 接线 {left} ↔ {right}')


def _switches(plan, site, path, router, uplink):
    """Reserve all pinned access ports, then add one tier of access switches if needed."""
    sw = fields(site.get('switch', {}), path + '.switch', _SWITCH)
    ports = _equipment(sw, path + '.switch', site['id'], site['id'] + '-SW', '2950-24',
                       plan['target'], ('switch', 'multilayerswitch'))
    free = _available(sw, ports, plan, path + '.switch')
    departments = site['departments']
    pinned = {}
    for d in departments:
        for i, host in enumerate(d['hosts']):
            if 'port' in host:
                key = f"{d['_path']}.hosts[{i}].port"
                _reserve(pinned, choice(host['port'], key, free), key)
    free = [v for v in free if v not in pinned]
    trunk_port = _take(free, sw, path + '.switch')
    allowed = sorted(d['vlan'] for d in departments)
    sw['vlans'] = [{'id': d['vlan'], 'name': d['id']} for d in departments]
    sw['interfaces'][trunk_port] = {'trunk': allowed}
    plan['devices'].append(sw)
    plan['decisions'].append(f"{site['id']} 汇聚交换机 {sw['id']} 型号 {sw['model']}，Trunk 放行 {allowed}")
    _link(plan, router, uplink, sw, trunk_port, True)

    count = sum(d['sample'] for d in departments) - len(pinned)
    # 每台接入交换机占用两端各一个上联口，其余端口可接终端。
    growth = len(ports) - 2
    needed = max(0, count - len(free))
    if growth <= 0 or needed > len(free) * growth:
        raise ValueError(f'{path}.departments: 单层接入端口不足，可指定 sample 部署代表终端')
    access = []
    for i in range((needed + growth - 1) // growth):
        leaf = {'id': f"{sw['id']}-{i + 2}", 'site': site['id'], 'model': sw['model'],
                'vlans': deepcopy(sw['vlans']), 'interfaces': {ports[0]: {'trunk': allowed.copy()}}}
        plan['devices'].append(leaf)
        plan['decisions'].append(f"{site['id']} 接入交换机 {leaf['id']} 型号 {leaf['model']}，增加 {growth} 个净接入口")
        port = free.pop()
        sw['interfaces'][port] = {'trunk': allowed.copy()}
        _link(plan, sw, port, leaf, ports[0], True)
        access.extend((leaf, n) for n in ports[1:])
    return sw, iter([(sw, n) for n in free] + access)


def _department(plan, d, router, uplink, sw, free):
    net, gw, vlan, dept = d['_net'], d['gateway'], d['vlan'], d['id']
    gateway_port = f'{uplink}.{vlan}'
    router['interfaces'][gateway_port] = {'ip': f'{gw}/{net.prefixlen}', 'dot1q': vlan}
    d['_router'], d['_port'] = router, gateway_port
    plan['decisions'].append(
        f"{router['site']}/{dept} 按 {d['people']} 个终端规划，部署 {d['sample']} 台，VLAN {vlan}，"
        f"网段 {net}，网关 {gw} 位于 {router['id']}:{gateway_port}")
    available = (a for a in net.hosts() if a not in d['_fixed'])
    for i in range(d['sample']):
        host = d['hosts'][i] if i < len(d['hosts']) else {}
        p = f"{d['_path']}.hosts[{i}]"
        ports = _equipment(host, p, router['site'], f'{dept}-{i + 1}', 'PC-PT', plan['target'],
                           ('pc', 'server', 'laptop'))
        nic = choice(host.pop('nic', ports[0] if ports else None), p + '.nic', ports)
        switch, port = (sw, host.pop('port')) if 'port' in host else next(free)
        switch['interfaces'][port] = {'access': vlan, 'portfast': True}
        host['vlan'] = vlan
        mode = host.setdefault('ip', 'dhcp' if d['dhcp'] else 'auto')
        if mode == 'dhcp':
            if not d['dhcp'] or 'dns' in host:
                raise ValueError(f'{p}.ip: 动态终端需要启用部门 DHCP，DNS 由地址池指定')
        else:
            if mode == 'auto':
                addr = next(available)
                d['_fixed'][addr] = p + '.ip'
                host['ip'] = f'{addr}/{net.prefixlen}'
            host['gateway'] = gw
            if 'dns' in d:
                host.setdefault('dns', d['dns'])
            if 'dns' in host:
                address(host['dns'], p + '.dns')
        plan['devices'].append(host)
        plan['decisions'].append(f"{dept} 终端 {host['id']} 型号 {host['model']}，VLAN {vlan}，地址 {host['ip']}")
        _link(plan, switch, port, host, nic)
    if d['dhcp']:
        pool = {'name': f'VLAN{vlan}', 'network': str(net), 'gateway': gw,
                'exclude': _exclusions(d['_fixed'])}
        if 'dns' in d:
            pool['dns'] = d['dns']
        router.setdefault('dhcp', []).append(pool)
        plan['decisions'].append(f"{dept} DHCP 池 {pool['name']}，排除网关及静态地址 {pool['exclude']}")


def _isolate(plan, policies, departments):
    groups = {}
    for i, policy in enumerate(array(policies, 'design.isolation')):
        path = f'design.isolation[{i}]'
        fields(policy, path, {'src', 'dst', 'protocol', 'port'}, ('src', 'dst'))
        src, dst = (choice(policy[key], path + '.' + key, departments) for key in ('src', 'dst'))
        if src == dst:
            raise ValueError(f'{path}.dst: 需要不同的部门')
        proto = choice(policy.get('protocol', 'ip'), path + '.protocol', ('ip', 'icmp', 'tcp', 'udp'))
        rule = {'action': 'deny', 'protocol': proto, 'src': str(departments[src]['_net']),
                'dst': str(departments[dst]['_net'])}
        if 'port' in policy:
            if proto not in ('tcp', 'udp'):
                raise ValueError(f'{path}.port: 仅 TCP/UDP 可指定目的端口')
            rule['port'] = integer(policy['port'], path + '.port', 1, 65535)
        rules = groups.setdefault(src, [])
        if rule in rules:
            raise ValueError(f'{path}: 重复隔离规则')
        rules.append(rule)
        plan['decisions'].append(f"{path} 阻止 {src} 到 {dst} 的 {proto} 流量，目的端口 {rule.get('port', '任意')}")
    for src, rules in groups.items():
        d = departments[src]
        router, port = d['_router'], d['_port']
        name = f"ISO-{d['vlan']}"
        rules.append({'action': 'permit', 'protocol': 'ip', 'src': 'any', 'dst': 'any'})
        acls = array(router.setdefault('acls', []), f"{router['id']}.acls")
        if any(isinstance(acl, dict) and acl.get('name') == name for acl in acls):
            raise ValueError(f"{router['id']}.acls: 隔离策略与 ACL {name} 重名")
        acls.append({'name': name, 'type': 'extended', 'rules': rules})
        router['interfaces'][port]['acl_in'] = name
        plan['decisions'].append(f"{src} 入站 ACL {name} 绑定 {router['id']}:{port}，其余 IPv4 流量放行")


def design(raw: dict) -> dict:
    """Return P1 input, retaining independent flows and explicit additional devices/links."""
    from .plan import ROOT
    fields(raw, '$', ROOT | {'design'}, ('design',))
    plan = deepcopy(raw)
    config = fields(plan.pop('design', None), 'design', {'sites', 'isolation'}, ('sites',))
    for key in ('devices', 'links', 'decisions'):
        array(plan.setdefault(key, []), key)
    catalog.require_target(plan.get('target'))
    sites, networks, departments, dept_ids = {}, {}, {}, {}
    for i, site in enumerate(array(config['sites'], 'design.sites', True)):
        p = f'design.sites[{i}]'
        fields(site, p, {'id', 'network', 'router', 'switch', 'departments'}, ('id', 'network', 'departments'))
        sid = _id(site['id'], p + '.id')
        _reserve(sites, sid.casefold(), p + '.id')
        net = network(site['network'], p + '.network')
        for other, other_path in networks.items():
            if net.overlaps(other):
                raise ValueError(f'{p}.network: {net} 与 {other_path} 的 {other} 重叠')
        networks[net] = p + '.network'
        for j, d in enumerate(array(site['departments'], p + '.departments', True)):
            q = f'{p}.departments[{j}]'
            _prepare(d, q)
            _reserve(dept_ids, d['id'].casefold(), q + '.id')
            departments[d['id']] = d
        router = fields(site.get('router', {}), p + '.router', _ROUTER)
        ports = _equipment(router, p + '.router', sid, sid + '-R', '2811', plan['target'], ('router',))
        uplink = _take(_available(router, ports, plan, p + '.router'), router, p + '.router')
        _allocate(site['departments'], net, router, p)
        router['interfaces'][uplink] = {}
        plan['devices'].append(router)
        plan['decisions'].append(f"{sid} 地址空间 {net}，单臂路由器 {router['id']} 型号 {router['model']}")
        sw, free = _switches(plan, site, p, router, uplink)
        for d in site['departments']:
            _department(plan, d, router, uplink, sw, free)
    _isolate(plan, config.get('isolation', []), departments)
    for key in ('devices', 'links'):
        ids = {}
        for i, row in enumerate(plan[key]):
            path = f'{key}[{i}].id'
            ident = _id(row.get('id') if isinstance(row, dict) else None, path)
            _reserve(ids, ident.casefold(), path)
    return plan
