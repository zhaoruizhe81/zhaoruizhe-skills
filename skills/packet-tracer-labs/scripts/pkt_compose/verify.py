"""从磁盘重新解码，按规划中的业务名称与实际端口比对，不读取构建目录旁的文件。"""
from __future__ import annotations

import ipaddress
from pathlib import Path
import re
import xml.etree.ElementTree as ET

import pkt_lint
import pkt_surgery
from pkt_topology import parse_topology, device_references, parse_port_table
from . import catalog
from .build import digest


def _text(node, tag):
    return (node.findtext(tag) or '').strip()


def _running(lines, expected):
    """仅在指定 PT 回存模式时消除 PT 自动展开的缺省命令。"""
    defaults = re.compile(r'^(?:version [0-9.]+|no service timestamps .*|no service password-encryption|'
                          r'no ipv6 cef|ip classless|ip flow-export version 9|spanning-tree mode pvst|'
                          r'spanning-tree extend system-id|duplex auto|speed auto|mac-address [\da-fA-F.]+|'
                          r'exit|end)$')
    result = {'global': []}
    block = 'global'
    explicit_cef = any(s.strip() in ('ip cef', 'no ip cef') for s in expected)
    for line in lines or []:
        s = ' '.join(line.split())
        if not s or s.startswith('!') or s == 'exit':
            block = 'global'
            continue
        if s.startswith(('interface ', 'line ', 'ip dhcp pool ', 'router ', 'ip access-list ')):
            block = s
            continue
        if defaults.fullmatch(s) or (block.startswith('line ') and s == 'login'):
            continue
        if not explicit_cef and s in ('ip cef', 'no ip cef'):
            continue
        if block == 'interface Vlan1' and s == 'no ip address':
            continue
        if s.startswith(('ipv6 address ', 'ipv6 route ')):
            s = ' '.join(token.lower() if ':' in token and re.fullmatch(r'[0-9a-fA-F:/]+', token)
                         else token for token in s.split())
        result.setdefault(block, []).append(s)
    # 仅单独出现的缺省值可以省略。多条同属性命令时，最后一条可能覆盖之前的配置。
    for block, commands in result.items():
        if block.startswith('interface '):
            if 'shutdown' not in commands and commands.count('no shutdown') == 1:
                commands.remove('no shutdown')
            if ('switchport access vlan 1' in commands and
                    sum(s.startswith('switchport access vlan ') for s in commands) == 1):
                commands.remove('switchport access vlan 1')
    return result


def _ordered_groups(commands, prefixes):
    # PT 分组输出这些命令。同类语句维持原序，尤其是首条匹配生效的策略。
    selected = [(i, k, s) for i, s in enumerate(commands)
                for k, prefix in enumerate(prefixes) if s.startswith(prefix)]
    result = commands.copy()
    for (i, _, _), (_, _, s) in zip(selected, sorted(selected, key=lambda item: item[1])):
        result[i] = s
    return result


def _interface_commands(commands):
    # 只重排互相独立的接口属性。覆盖式命令、ACL 和策略仍按原序比较。
    priority = ('ip address ', 'ipv6 address ', 'encapsulation ', 'clock rate ',
                'switchport access vlan ', 'switchport mode ', 'switchport trunk allowed vlan ',
                'ip nat ', 'spanning-tree portfast', 'ip access-group ')
    indexes, entries = [], {}
    for i, s in enumerate(commands):
        key = next((p for p in priority if s.startswith(p)), None)
        if key is None:
            continue
        if key in entries or s.startswith('switchport trunk allowed vlan add '):
            return commands
        indexes.append(i)
        entries[key] = s
    result = commands.copy()
    for index, value in zip(indexes, sorted(entries.values())):
        result[index] = value
    return result


def _vlan_table(lines):
    names = {}
    for i, line in enumerate(lines):
        match = re.fullmatch(r'vlan\s+(\d+)', line.strip(), re.I)
        if match:
            vid = match[1]
            name = lines[i+1].strip() if i+1 < len(lines) else ''
            names[vid] = name[5:].strip() if name.lower().startswith('name ') else f'VLAN{int(vid):04}'
    return names


def _physical(node, d, compare, path, resaved, clocks):
    engine = node.find('ENGINE')
    ports = [p for p in engine.iter('PORT') if p.find('TYPE') is not None]
    interfaces = pkt_lint.parse_interfaces(d['ios'])
    for name, data in parse_port_table(node)[0]['ports'].items():
        p = ports[data['port_index']]
        rec = interfaces.get(name, {})
        prefix = f'{path}.ports.{name}'
        if rec and not rec['shutdown'] and p.find('POWER') is not None:
            compare(prefix + '.power', 'true', _text(p, 'POWER'))
        if p.find('IP') is not None or rec.get('subnet'):
            compare(prefix + '.ip', rec['ip'] if rec.get('subnet') else '', _text(p, 'IP'))
            compare(prefix + '.mask', rec.get('subnet') or '', _text(p, 'SUBNET'))
        if not resaved:
            compare(prefix + '.ipv6_template', 0, len(p.findall('IPV6_ADDRESSES/*')))
        if (d['id'], name) in clocks:
            compare(prefix + '.clock', str(clocks[d['id'], name]), _text(p, 'CLOCKRATE'))
            compare(prefix + '.clock_enabled', 'true', _text(p, 'CLOCKRATEFLAG'))
    if 'switch' in d['kind'].lower():
        table = [(v.get('number'), v.get('name')) for v in engine.findall('VLANS/VLAN')
                 if v.get('number') not in {'1','1002','1003','1004','1005'}]
        compare(path + '.vlans', sorted(_vlan_table(d['ios']).items()), sorted(table))


def _check_host(engine, device, compare, path, resaved):
    ports = [p for p in engine.iter('PORT') if p.find('TYPE') is not None and
             p.findtext('TYPE') != 'eBluetooth' and (p.find('IP') is not None or
                                                      p.find('PORT_DHCP_ENABLE') is not None)]
    compare(path + '.nic_count', 1, len(ports))
    if len(ports) != 1:
        return
    port = ports[0]
    compare(path + '.nic_power', 'true', _text(port, 'POWER'))
    dhcp = device.get('ip') == 'dhcp'
    compare(path + '.dhcp', str(dhcp).lower(), _text(port, 'PORT_DHCP_ENABLE'))
    if dhcp and resaved:
        return
    addr = ipaddress.IPv4Interface(device['ip']) if device.get('ip') and not dhcp else None
    compare(path + '.ip', str(addr.ip) if addr else '', _text(port, 'IP'))
    compare(path + '.mask', str(addr.netmask) if addr else '', _text(port, 'SUBNET'))
    for field, tag, second in [('gateway', 'GATEWAY', 'PORT_GATEWAY'),
                               ('dns', 'DNS_CLIENT/SERVER_IP', 'PORT_DNS')]:
        compare(path + '.' + field, device.get(field, ''), _text(engine, tag))
        compare(path + '.' + second, device.get(field, ''), _text(port, second))


def _configs(d, actual, compare, path, resaved, normalized, clocks):
    if 'ios' not in d:
        return
    for key, observed in [('ios', actual['config']), ('startup', actual['startup'])]:
        expected = d[key]
        if resaved and key == 'ios':
            left, right = _running(expected, expected), _running(observed, expected)
            if 'switch' in d['kind'].lower() and not _vlan_table(observed or []):
                # PT 把这两条命令移到 VLANS 表，_physical 已逐条核对该表。
                left['global'] = [s for s in left['global'] if not s.startswith(('vlan ', 'name '))]
            for section in sorted(left.keys() | right.keys()):
                a, b = left.get(section, []), right.get(section, [])
                if section.startswith('interface '):
                    # 8.2 有时也会给 DTE 回填 2 Mbps。DCE 则要核对物理字段和 IOS 两处。
                    if (section.startswith('interface Serial')
                            and (d['id'], section.split()[1].lower()) not in clocks
                            and not any(s.startswith('clock rate ') for s in a)):
                        b = [s for s in b if s != 'clock rate 2000000']
                    a, b = _interface_commands(a), _interface_commands(b)
                elif section.startswith('router ospf '):
                    if 'log-adjacency-changes' not in a:
                        b = [s for s in b if s != 'log-adjacency-changes']
                    a, b = (_ordered_groups(x, ('network ', 'passive-interface ')) for x in (a, b))
                elif section == 'global':
                    groups = ('access-list ', 'ipv6 route ', 'ip nat inside source static ',
                              'ip nat inside source list ')
                    a, b = (_ordered_groups(x, groups) for x in (a, b))
                compare(f'{path}.{key}.{section}', a, b)
            if expected != observed:
                normalized.append(path + '.ios')
        elif expected != observed:
            observed = observed or []
            idx = next((i for i, pair in enumerate(zip(expected, observed)) if pair[0] != pair[1]),
                       min(len(expected), len(observed)))
            compare(f'{path}.{key}[{idx}]', expected[idx] if idx < len(expected) else None,
                    observed[idx] if idx < len(observed) else None)


def _check_devices(plan, topo, root, compare, resaved, normalized):
    from . import services
    nodes = root.findall('NETWORK/DEVICES/DEVICE')
    clocks = {}
    for link in plan['links']:
        if link['type'] == 'serial':
            end = next(x for x in (link['a'],link['b']) if x.startswith(link['dce'] + ':'))
            clocks[link['dce'], end.split(':')[1].lower()] = link['clock']
    names = {d['name']: d for d in topo.devices if not (resaved and d['model'] == 'Power Distribution Device')}
    compare('devices.names', sorted(d['name'] for d in plan['devices']), sorted(names))
    for d in plan['devices']:
        path = 'devices.' + d['id']
        actual = names.get(d['name'])
        if actual is None:
            compare(path + '.name', d['name'], None)
            continue
        node = nodes[actual['index']]
        engine = node.find('ENGINE')
        compare(path + '.model', d['model'], actual['model'])
        compare(path + '.power', d['power'], actual['powered'])
        for key in ('x', 'y'):
            val = _text(node, 'WORKSPACE/LOGICAL/' + key.upper())
            try:
                val = float(val)
            except ValueError:
                pass
            if resaved and isinstance(val, float) and abs(val - d[key]) <= 2:
                if val != d[key]:
                    normalized.append(f'{path}.{key} ({val-d[key]:+g}px)')
            else:
                compare(path + '.' + key, d[key], val)
        slots = catalog.capabilities(d['model'], plan['target'], d.get('modules', []))['slots']
        compare(path + '.slots', [s['installed'] for s in slots], catalog._slots(node))
        if d['model'] in catalog.HOSTS:
            _check_host(engine, d, compare, path, resaved)
        if 'ios' in d:
            _physical(node, d, compare, path, resaved, clocks)
        if d['model'] in catalog.HOSTS | {catalog.WRT}:
            try:
                observed = services.read(engine)
            except ValueError as e:
                compare(path + '.services', '可解析', str(e))
            else:
                ftp = observed.get('services', {}).get('ftp', {})
                desired = d.get('services', {}).get('ftp', {})
                if (resaved and ftp.get('enabled') is False and desired.get('enabled') is False
                        and not desired.get('accounts') and ftp.get('accounts') == [
                            {'username':'cisco','password':'cisco','permissions':'RWDNL'}]):
                    ftp.pop('accounts')
                    normalized.append(path + '.services.ftp (PT 默认账户，服务已关闭)')
                if (resaved and ftp.get('accounts') and desired.get('accounts')
                        and ftp['accounts'] != desired['accounts']
                        and sorted(ftp['accounts'], key=lambda a: a['username']) ==
                            sorted(desired['accounts'], key=lambda a: a['username'])):
                    ftp['accounts'] = desired['accounts']
                    normalized.append(path + '.services.ftp (PT 重排账号，权限与凭据一致)')
                for key in ('services', 'wireless', 'ipv6', 'gateway6'):
                    compare(path + '.' + key, d.get(key), observed.get(key))
        _configs(d, actual, compare, path, resaved, normalized, clocks)


def _check_links(plan, topo, root, compare):
    refs = device_references(topo, [])
    keys = {d['name']: d['id'] for d in plan['devices']}
    def identify(ref):
        name = refs.get(ref, {}).get('name', '?'+ref)
        return keys.get(name, name)
    remaining = []
    for index, (link, node) in enumerate(zip(topo.cables, root.findall('NETWORK/LINKS/LINK'))):
        a = identify(link['from']) + ':' + link['from_port']
        b = identify(link['to']) + ':' + link['to_port']
        kind = {'eStraightThrough':'straight', 'eCrossOver':'cross'}.get(link['cable'], link['cable'])
        row = {'ends': sorted([a,b]), 'type': kind,
               'down': _text(node, 'CABLE/FUNCTIONAL').lower() == 'false'}
        if index in topo.dce:
            ref, port = topo.dce[index]
            row.update(type='serial', dce=identify(ref) + ':' + port)
        remaining.append(row)
    compare('links.count', len(plan['links']), len(remaining))
    for link in plan['links']:
        expected = {'ends': sorted([link['a'], link['b']]), 'type': link['type'],
                    'down': bool(link.get('down'))}
        if 'dce' in link:
            expected['dce'] = next(e for e in expected['ends'] if e.startswith(link['dce'] + ':'))
        match = next((x for x in remaining if x['ends'] == expected['ends']), None)
        if match is None:
            match = next((x for x in remaining if set(x['ends']) & set(expected['ends'])), None)
        compare('links.' + link['id'], expected, match)
        if match is not None:
            remaining.remove(match)


def verify(plan, packet, resaved=False):
    packet = Path(packet)
    xml = pkt_surgery.load(packet).xml
    gate = pkt_lint.check(xml, strict=True, target=plan['target'])
    changes, normalized = [], []

    def compare(path, expected, actual):
        if isinstance(expected, dict) and isinstance(actual, dict):
            for k in sorted(expected.keys() | actual.keys()):
                compare(path + '.' + k, expected.get(k), actual.get(k))
        elif expected != actual:
            if 'password' in path or '.accounts' in path:
                expected, actual = '***', '*** (不同)'
            changes.append({'path': path, 'expected': expected, 'actual': actual})

    if gate['devices']:
        root = ET.fromstring(xml)
        topo = parse_topology(xml)
        _check_devices(plan, topo, root, compare, resaved, normalized)
        _check_links(plan, topo, root, compare)
        notes = root.findall('PHYSICALWORKSPACE/NOTES/NOTE')
        compare('notes', plan['notes'], [{'text': n.findtext('TEXT'), 'x': float(n.findtext('X')),
                                           'y': float(n.findtext('Y'))} for n in notes])
    return {'ok': gate['ok'] and not changes and bool(gate['devices']), 'strict_gate': gate,
            'target': plan['target'], 'sha256': digest(packet), 'differences': changes,
            'mode': 'pt-resaved' if resaved else 'exact', 'normalized': normalized, 'delivery_ready': False}
