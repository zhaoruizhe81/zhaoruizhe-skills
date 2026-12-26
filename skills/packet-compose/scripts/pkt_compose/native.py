"""从原生工程提取可编辑字段，保留原稿身份和只读证据。"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from ipaddress import IPv4Interface
import json
import math
from pathlib import Path
import re

from pkt_core.errors import PacketTracerError
from pkt_edit import Fragment, one
from pkt_lint import IOS_KINDS, norm_port, parse_interfaces
from pkt_surgery import load
from pkt_topology import (PORT_TYPE_PREFIX, TopologyError, device_references,
                          has_ios_commands, parse_topology)

from . import catalog, plan as schema, services, sim_ios


_PREFIX = {**catalog.PREFIX, 'async': 'Async'}
_MEDIA = {'eStraightThrough': 'straight', 'eCrossOver': 'cross', 'eSerial': 'serial'}
_HOSTS = {'pc', 'laptop', 'server', 'printer', 'networkcontroller', 'smartphone', 'tabletpc'}
_CARDS = {'eInterfaceCard', 'eNetworkModule', 'ePtRouterModule', 'ePtSwitchModule'}


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _number(value, path):
    try:
        if isinstance(value, bool) or not math.isfinite(float(value)):
            raise ValueError
        return float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f'{path}: 需要有限数值，实际为 {value!r}') from None


def _safe_id(name):
    try:
        schema._identifier(name, 'id')
        return True
    except ValueError:
        return False


def _identifier(name, reserved, number):
    if _safe_id(name):
        return name
    fallback = f'D{number}'
    while fallback.casefold() in reserved:
        fallback += '_'
    reserved.add(fallback.casefold())
    return fallback


def _slots(engine):
    counts = Counter()
    result = []
    for slot in engine.iter('SLOT'):
        kind = slot.findtext('TYPE', '')
        index = counts[kind]
        counts[kind] += 1  # 空槽也占据绝对槽号。
        module = one(slot, 'MODULE', optional=True)
        if module is not None:
            result.append({'type': kind, 'slot': index, 'model': module.findtext('MODEL', '')})
    return result


def _port_table(device, engine, table, record, connected):
    """返回逻辑口和 XML 物理口序号。命令中的逻辑接口不能证明物理口存在。"""
    ports = [p for p in engine.iter('PORT') if len(p)]
    mapping = {}
    for key, info in table['ports'].items():
        name = re.sub(r'^[a-z]+', lambda m: _PREFIX.get(m[0], m[0]), key)
        mapping[name] = info.get('port_index')
    model = device['model']
    if model in ('Router-PT', 'Switch-PT'):
        indices = {port: index for index, port in enumerate(ports)}
        slots = [s for s in engine.iter('SLOT') if s.findtext('TYPE') in
                 ('ePtRouterModule', 'ePtSwitchModule')]
        for slot, node in enumerate(slots):
            for n, port in enumerate(node.findall('MODULE/PORT'), int(model == 'Switch-PT')):
                kind = port.findtext('TYPE', '').replace('eFiber', 'eCopper')
                if kind in PORT_TYPE_PREFIX:
                    mapping[f'{_PREFIX[PORT_TYPE_PREFIX[kind]]}{slot}/{n}'] = indices[port]
    elif model in ('PT8200', 'IR1101'):
        for n, port in enumerate(ports):
            kind = PORT_TYPE_PREFIX.get(port.findtext('TYPE'))
            if kind:
                mapping[f'{_PREFIX[kind]}0/0/{n}'] = n
    elif model in (catalog.WRT, 'HomeRouter-PT-AC'):
        prefix = 'Ethernet' if model == catalog.WRT else 'GigabitEthernet'
        mapping = {f'{prefix} {i}' if i else 'Internet': i for i, port in enumerate(ports[:5])
                   if port.findtext('TYPE', '').startswith('eCopper')}
    elif device['kind'].lower() == 'ipphone':
        mapping = {name: i for i, name in enumerate(('Switch', 'PC')[:len(ports)])}
    elif device['kind'].lower() in _HOSTS:
        counts = Counter()
        for i, port in enumerate(ports):
            kind = port.findtext('TYPE', '')
            prefix = _PREFIX.get(PORT_TYPE_PREFIX.get(kind.replace('eFiber', 'eCopper')))
            if kind.startswith('eHostWireless'):
                prefix = 'Wireless'
            if prefix:
                # 5.2 的单网卡实际接线名为 FastEthernet，未附加 0。
                name = prefix if prefix in connected and not counts[prefix] else prefix + str(counts[prefix])
                mapping[name] = i
                counts[prefix] += 1

    names = {i: name for name, i in mapping.items() if i is not None}
    rows = []
    for i, (node, port) in enumerate(zip(ports, record['ports'])):
        rows.append({**port, 'index': i, 'name': names.get(i), 'power': node.findtext('POWER'),
                     'dhcp': node.findtext('PORT_DHCP_ENABLE'), 'dns': node.findtext('PORT_DNS'),
                     'dhcp_server': node.findtext('DHCP_SERVER_IP'),
                     'clock': node.findtext('CLOCKRATE'), 'clock_flag': node.findtext('CLOCKRATEFLAG'),
                     'gateway6': node.findtext('IPV6_PORT_GATEWAY'), 'dns6': node.findtext('IPV6_PORT_DNS'),
                     'dhcp6': node.findtext('IPV6_PORT_DHCP_ENABLED'),
                     'ipv6_enabled': node.findtext('IPV6_ENABLED'),
                     'ipv6_auto': node.findtext('IPV6_ADDRESS_AUTOCONFIG'),
                     'port_auto6': node.findtext('IPV6_PORT_AUTO_CONFIG_ENABLED'),
                     'link_local': node.findtext('IPV6_LINK_LOCAL'),
                     'ipv6': [{k.lower(): a.findtext(k) for k in ('ADDRESS', 'PREFIX', 'TYPE')}
                              for a in node.findall('IPV6_ADDRESSES/IPV6_ADDRESS')]})
    return mapping, rows


def _terminal(device, meta, warnings):
    if device['kind'].lower() not in _HOSTS:
        return
    candidates = [p for p in meta['ports'] if p['type'] and p['type'] != 'eBluetooth'
                  and (p['name'] or p['ip'] or p['dhcp'] is not None)]
    path = f"devices[{device['id']}]"
    if len(candidates) != 1:
        warnings.append(f'{path}.ip: 有 {len(candidates)} 个候选网卡，详见 source.devices，未指定主网卡')
        return
    nic = candidates[0]
    meta['nic'] = nic['index']
    if (nic['dhcp'] or '').lower() in ('true', '1'):
        device['ip'] = 'dhcp'
    elif nic['ip'] or nic['subnet']:
        try:
            interface = IPv4Interface((nic['ip'], nic['subnet']))
            if str(interface.netmask) != nic['subnet']:
                raise ValueError
            device['ip'] = str(interface)
        except ValueError:
            warnings.append(f"{path}.ip: 原稿地址或掩码无效 {nic['ip']}/{nic['subnet']}")
    for field, tag in [('gateway', 'port_gateway'), ('dns', 'dns')]:
        engine_value, port_value = meta[field], nic[tag]
        if engine_value and port_value and engine_value != port_value:
            warnings.append(f'{path}.{field}: 设备值 {engine_value} 与端口值 {port_value} 冲突')
        if engine_value or port_value:
            device[field] = engine_value or port_value


def _commands(device, field, unparsed):
    """与推演器共用 IOS 识别逻辑。保留原行、缩进和从 1 开始的行号。"""
    lines = device[field]
    if not lines:
        return {}
    node = sim_ios.read_node({**device, 'ios': lines}, 0, [])
    unknown = set(node.unknown)
    for item in (*node.ports.values(), *node.processes.values()):
        unknown.update(item.unknown)
    for i, line in enumerate(lines, 1):
        if ' '.join(line.lower().split()) in unknown and has_ios_commands([line]):
            unparsed.append({'device': device['id'], 'field': field, 'line': i, 'command': line})
    return {k: p.clock for k, p in node.ports.items() if p.clock is not None}


def _interface_config(lines, clocks):
    """可与硬件口逐字段对应的运行配置。保留原值供补丁识别哪些命令被修改。"""
    result = {}
    for name, record in parse_interfaces(lines).items():
        name = sim_ios.key(name)
        interface = result.setdefault(name, {})
        if record.get('ip_explicit'):
            interface.update(ip=record['ip'] if record['subnet'] else '', subnet=record['subnet'] or '')
    # parse_interfaces 把未指定和显式 no shutdown 都折叠为 False。保留这一区别，
    # 以免改一条无关命令就给原本断电的接口上电。
    active = None
    for line in lines:
        cmd = ' '.join(line.lower().split())
        if cmd.startswith(('interface ', 'int ')):
            active = sim_ios.key(norm_port(cmd.split(' ', 1)[1]))
        elif cmd.startswith(('!', 'line ', 'router ', 'vlan ', 'ip dhcp pool ', 'ip access-list ', 'ipv6 access-list ',
                             'class-map ', 'policy-map ', 'route-map ', 'controller ', 'no interface ',
                             'default interface ')) or cmd in ('exit', 'end'):
            if cmd.startswith(('no interface ', 'default interface ')):
                key = sim_ios.key(norm_port(cmd.split(' ', 2)[2]))
                result.get(key, {}).pop('shutdown', None)
            active = None
        elif active and cmd in ('shut', 'shutdown', 'no shut', 'no shutdown', 'default shutdown'):
            result.setdefault(active, {})['shutdown'] = None if cmd == 'default shutdown' else cmd.startswith('shut')
    for name, rate in clocks.items():
        result.setdefault(name, {})['clock'] = str(rate)
    return result


def _clock(meta, clocks, port):
    name = sim_ios.key(port)
    if name in clocks:
        return clocks[name]
    if 'clock' in meta.get('interfaces', {}).get(name, {}):
        return 0  # 补丁已移除原运行命令，旧 CLOCKRATE 不应重新生效。
    raw = next((p['clock'] for p in meta['ports'] if p['name'] == port), None)
    return int(raw) if raw and raw.isdecimal() else None


def _opaque(root):
    """记录解释范围之外的 XML 分支。按路径去重，不复制二进制资源或正文。"""
    fields = {
        'PACKETTRACER5': 'VERSION NETWORK PHYSICALWORKSPACE', 'NETWORK': 'DEVICES LINKS',
        'DEVICES': 'DEVICE', 'DEVICE': 'ENGINE WORKSPACE', 'WORKSPACE': 'PHYSICAL LOGICAL',
        'LOGICAL': 'X Y DEV_ADDR', 'PHYSICALWORKSPACE': 'NOTES', 'NOTES': 'NOTE',
        'NOTE': 'X Y TEXT', 'LINKS': 'LINK', 'LINK': 'TYPE CABLE',
        'CABLE': 'TYPE FROM TO PORT DCEDEV DCEPORT FUNCTIONAL',
        'ENGINE': ('TYPE NAME POWER SAVE_REF_ID SYS_NAME RUNNINGCONFIG STARTUPCONFIG MODULE '
                   'GATEWAY DNS_CLIENT GATEWAYV6 VLANS'),
        'VLANS': 'VLAN',
        'RUNNINGCONFIG': 'LINE', 'STARTUPCONFIG': 'LINE', 'DNS_CLIENT': 'SERVER_IP SERVER_IPV6',
        'SLOT': 'TYPE MODULE', 'MODULE': 'TYPE MODEL SLOT PORT',
        'PORT': ('TYPE POWER IP SUBNET PORT_GATEWAY PORT_DNS PORT_DHCP_ENABLE DHCP_SERVER_IP MACADDRESS BIA '
                 'CLOCKRATE CLOCKRATEFLAG IPV6_PORT_GATEWAY IPV6_PORT_DNS IPV6_PORT_DHCP_ENABLED '
                 'IPV6_LINK_LOCAL IPV6_ENABLED IPV6_ADDRESS_AUTOCONFIG IPV6_PORT_AUTO_CONFIG_ENABLED IPV6_ADDRESSES'),
        'IPV6_ADDRESSES': 'IPV6_ADDRESS', 'IPV6_ADDRESS': 'ADDRESS PREFIX TYPE',
    }
    paths = set()

    def visit(node, path):
        known = fields.get(node.tag, '').split()
        for key in node.attrib:
            if key not in {'model', 'customModel', 'translate', 'uuid'} and not (
                    node.tag == 'VLAN' and key in ('number', 'name')):
                paths.add(path + '/@' + key)
        for child in node:
            sub = path + '/' + child.tag
            if child.tag in known:
                visit(child, sub)
            else:
                paths.add(sub)

    visit(root, root.tag)
    return sorted(paths)


def _links(root, topology, ids, source, warnings):
    issues = []
    refs = device_references(topology, issues)
    if issues:
        issue = issues[0]
        raise ValueError(f"devices[{issue['subject']}]: {issue['code']} {issue['detail']}")
    links, connected, used = [], {i: [] for i in ids}, {}
    for n, link in enumerate(root.findall('NETWORK/LINKS/LINK')):
        key = f'L{n + 1}'
        cable, raw = link.find('CABLE'), topology.cables[n]
        medium = link.findtext('TYPE')
        kind = raw['cable'] if medium == 'eCopper' else medium
        row = {'id': key, 'type': _MEDIA.get(kind, kind)}
        info = {'index': n, 'medium': medium, **raw}
        if kind not in _MEDIA:
            warnings.append(f'links[{key}].type: 保留原稿线型 {kind}')
        for side, field in [('a', 'from'), ('b', 'to')]:
            ref, port = raw[field], raw[field + '_port']
            if ref not in refs:
                raise ValueError(f'links[{key}].{side}: 无法解析设备引用 {ref!r}')
            ident = ids[refs[ref]['index']]
            endpoint = ident, sim_ios.key(port)
            if endpoint in used:
                raise ValueError(f'links[{key}].{side}: {ident}:{port} 已由 {used[endpoint]} 占用')
            used[endpoint] = key
            connected[ident].append(port)
            row[side] = f'{ident}:{port}'
        if n in topology.dce:
            ref, port = topology.dce[n]
            ident = ids[refs[ref]['index']] if ref in refs else None
            if not ident or f'{ident}:{port}' not in (row['a'], row['b']):
                raise ValueError(f'links[{key}].dce: {ref}:{port} 未对应唯一端点')
            row['dce'] = ident
            info.update(dce_dev=ref, dce_port=port)
        functional = one(cable, 'FUNCTIONAL', optional=True)
        if functional is not None and (functional.text or '').strip().lower() in ('false', '0'):
            row['down'] = True
        source['links'][key] = info
        links.append(row)
    return links, connected


def _protected(part, metadata):
    """按编辑器的字节范围遮去可写字段，保留 XML 注释、未知分支和物理引用。"""
    def mask(field, optional=False):
        if len(field):
            return
        if optional and not field.attrib:
            part.replace(field, b'')
        else:
            part.set_text(field, '#')

    root = part.root
    uuids, legacy = {}, set()
    for node, meta in zip(root.findall('NETWORK/DEVICES/DEVICE'), metadata.values()):
        engine = node.find('ENGINE')
        for path in ('WORKSPACE/LOGICAL/X', 'WORKSPACE/LOGICAL/Y', 'ENGINE/NAME', 'ENGINE/SYS_NAME', 'ENGINE/POWER'):
            for field in node.findall(path):
                mask(field)
        path = one(node, 'WORKSPACE/PHYSICAL')
        prefix, sep, leaf = path.text.rpartition(',')
        if leaf.startswith('{') and leaf.endswith('}'):
            uuids[leaf] = meta['name']
        elif leaf == meta['name']:
            legacy.add(leaf)
            part.set_text(path, prefix + sep + '#')
        for tag in ('RUNNINGCONFIG', 'STARTUPCONFIG'):
            for config in engine.findall(tag):
                # 缺块时补丁可新增一个仅含 LINE 的块。含扩展属性或子节点时保留外壳。
                if (not config.attrib and not (config.text or '').strip() and
                        all(n.tag == 'LINE' and not n.attrib and not len(n) and not (n.tail or '').strip()
                            for n in config) and b'<!--' not in part.raw(config)):
                    part.replace(config, b'')
                else:
                    for line in config.findall('LINE'):
                        mask(line, optional=True)
        if 'interfaces' in meta:
            ports = (p for p in engine.iter('PORT') if len(p))
            for port, info in zip(ports, meta['ports']):
                if info['name']:
                    for field in port:
                        if field.tag in ('IP', 'SUBNET', 'CLOCKRATE', 'CLOCKRATEFLAG') or (
                                field.tag == 'POWER' and len(port.findall('POWER')) == 1):
                            mask(field)
        if 'nic' in meta:
            for profile in engine.findall('WIRELESS_CLIENT/*/WIRELESS_PROFILE'):
                for field in profile:
                    if field.tag in ('DHCP_ENABLED', 'IP_ADDRESS', 'SUBNET_MASK', 'DEFAULT_GATEWAY', 'DNS'):
                        mask(field)
            for parent, tags in [(engine, ('GATEWAY', 'GATEWAYV6')),
                                 (engine.find('DNS_CLIENT'), ('SERVER_IP',))]:
                if parent is not None:
                    for field in parent:
                        if field.tag in tags:
                            mask(field, optional=True)
            port = [p for p in engine.iter('PORT') if len(p)][meta['nic']]
            for field in port:
                if field.tag in ('IP', 'SUBNET', 'PORT_GATEWAY', 'PORT_DNS', 'PORT_DHCP_ENABLE',
                                 'IPV6_ENABLED', 'IPV6_ADDRESS_AUTOCONFIG', 'IPV6_PORT_AUTO_CONFIG_ENABLED',
                                 'IPV6_PORT_GATEWAY'):
                    mask(field, optional=True)
                elif field.tag == 'IPV6_ADDRESSES':
                    # 只有从空表新增的单条静态地址允许与空表等价。
                    if (len(field) <= 1 and all(a.tag == 'IPV6_ADDRESS' and not a.attrib and
                            [v.tag for v in a] == ['ADDRESS', 'PREFIX', 'TYPE'] and a.findtext('TYPE') == '0'
                            and all(not v.attrib and not len(v) for v in a) for a in field)):
                        part.set_inner(field, b'#')
                    else:
                        for record in field.findall('IPV6_ADDRESS'):
                            for child in record:
                                if child.tag in ('ADDRESS', 'PREFIX'):
                                    mask(child)
    for cable in root.findall('NETWORK/LINKS/LINK/CABLE'):
        for field in cable:
            if field.tag in {'FROM', 'TO', 'PORT', 'DCEDEV', 'DCEPORT', 'FUNCTIONAL', 'TYPE', 'GEO_VIEW_COLOR'}:
                mask(field)
    for node in root.findall('PHYSICALWORKSPACE//NODE'):
        name = node.findtext('NAME')
        if name and (name == uuids.get(node.findtext('UUID_STR')) or
                     (name in legacy and node.find('.//NODE') is None)):
            mask(one(node, 'NAME'))
    for note in root.findall('PHYSICALWORKSPACE/NOTES/NOTE'):
        for field in note:
            if field.tag in ('X', 'Y', 'TEXT'):
                mask(field)
    return sha256(part.finish()).hexdigest()


def _extract(xml, fmt, digest, project):
    try:
        part = Fragment(xml)
        root = part.root
        topology = parse_topology(root)
    except TopologyError as exc:
        raise ValueError(f'source.{exc.subject}: {exc.code} {exc}') from exc
    except (ValueError, LookupError) as exc:
        raise ValueError(f'source.xml: {exc}') from exc
    source = {'sha256': digest, 'format': fmt, 'version': topology.version, 'requires_original': True,
              'devices': {}, 'links': {}, 'unknown': _opaque(root), 'unparsed': []}
    reserved = {rec['name'].casefold() for rec in topology.devices}
    if len(reserved) != len(topology.devices):
        names = Counter(rec['name'].casefold() for rec in topology.devices)
        raise ValueError(f'devices.name: 重复设备名 {next(k for k, n in names.items() if n > 1)!r}')
    ids = [_identifier(rec['name'], reserved, i) for i, rec in enumerate(topology.devices, 1)]
    warnings, devices, clocks = [], [], {}
    links, connected = _links(root, topology, ids, source, warnings)
    for i, node in enumerate(root.findall('NETWORK/DEVICES/DEVICE')):
        ident, rec = ids[i], topology.devices[i]
        path = f'devices[{ident}]'
        engine = node.find('ENGINE')
        hardware = engine.find('TYPE')
        slots = _slots(engine)
        device = {'id': ident, 'name': rec['name'], 'kind': rec['kind'], 'power': rec['powered'],
                  'model': (hardware.get('model') or '').strip() or rec['model'],
                  'modules': [{'model': s['model'], 'slot': s['slot']} for s in slots
                              if s['model'] and s['type'] in _CARDS]}
        for axis in ('x', 'y'):
            coord = one(node, 'WORKSPACE/LOGICAL/' + axis.upper())
            device[axis] = _number(coord.text, f'{path}.{axis}')
        names, rows = _port_table(device, engine, topology.tables[i], rec, connected[ident])
        device['ports'] = list(names)
        unconfirmed = [port for port in connected[ident] if port not in names]
        for port in unconfirmed:
            warnings.append(f'{path}.ports: {port} 仅见于接线，未由模块确认')
        meta = {'index': i, 'name': rec['name'], 'save_ref_id': rec['save_ref_id'],
                'sys_name': engine.findtext('SYS_NAME'), 'unconfirmed_ports': unconfirmed,
                'custom_model': hardware.get('customModel', ''), 'slots': slots, 'ports': rows,
                'physical': node.findtext('WORKSPACE/PHYSICAL'), 'dev_addr': rec['dev_addr'],
                'gateway': engine.findtext('GATEWAY'), 'dns': engine.findtext('DNS_CLIENT/SERVER_IP'),
                'gateway6': engine.findtext('GATEWAYV6'), 'dns6': engine.findtext('DNS_CLIENT/SERVER_IPV6'),
                'has_ios': engine.find('RUNNINGCONFIG') is not None, 'has_startup': rec['startup'] is not None}
        source['devices'][ident] = meta
        if 'switch' in rec['kind'].lower():
            table = one(engine, 'VLANS', optional=True)
            if table is not None:
                entries = meta['vlan_table'] = {}
                for vlan in table.findall('VLAN'):
                    number = vlan.get('number', '')
                    if not number.isdecimal() or number in entries:
                        raise ValueError(f'{path}.vlan_table: VLAN 编号缺失、无效或重复 {number!r}')
                    entries[number] = vlan.get('name', '')
        _terminal(device, meta, warnings)
        meta['ip'] = device.get('ip')
        if rec['config'] or rec['startup'] or rec['kind'].lower() in IOS_KINDS:
            device.update(ios=rec['config'], startup=rec['startup'] or [])
            clocks[ident] = _commands(device, 'ios', source['unparsed'])
            _commands(device, 'startup', source['unparsed'])
            if rec['kind'].lower() in IOS_KINDS:
                meta['interfaces'] = _interface_config(device['ios'], clocks[ident])
        try:
            device.update(services.read(engine))
        except ValueError as exc:
            meta['service_error'] = str(exc)
            warnings.append(f'{path}.services: {exc}，保留原稿字段')
        devices.append(device)
    for link in links:
        if 'dce' in link:
            ident = link['dce']
            info = source['links'][link['id']]
            port = info['dce_port']
            clock = _clock(source['devices'][ident], clocks.get(ident, {}), port)
            if clock is not None:
                link['clock'] = clock
                info['clock'] = clock
    notes = []
    for i, note in enumerate(root.findall('PHYSICALWORKSPACE/NOTES/NOTE')):
        item = {a: _number(one(note, a.upper()).text, f'notes[{i}].{a}') for a in ('x', 'y')}
        item['text'] = one(note, 'TEXT').text or ''
        notes.append(item)
    if source['unparsed']:
        warnings.append(f"有 {len(source['unparsed'])} 行命令尚未解析，详见 source.unparsed")
    source['view'] = _digest([devices, links, notes])
    source['protected'] = _protected(part, source['devices'])
    source['binding'] = _digest(source)
    return {'schema': 1, 'id': project, 'target': '.'.join(topology.version.split('.')[:3]),
            'devices': devices, 'links': links, 'flows': [], 'notes': notes, 'decisions': [],
            'source': source, 'warnings': warnings}


def _read(path):
    path = Path(path)
    data = path.read_bytes()
    try:
        container = load(path)
    except PacketTracerError as exc:
        raise ValueError(f'source: {path} {exc}') from exc
    if path.read_bytes() != data:
        raise ValueError(f'source: {path} 读取期间已变化')
    project = path.stem if _safe_id(path.stem) else 'imported'
    plan = _extract(container.xml, container.format_name, sha256(data).hexdigest(), project)
    return plan, container, data


def read_packet(path):
    """独立回读磁盘文件。通信预期不属于原稿，flows 始终为空。"""
    return _read(path)[0]


def _index(rows, path):
    if not isinstance(rows, list):
        raise ValueError(f'{path}: 需要数组')
    result = {}
    for i, row in enumerate(rows):
        key = row.get('id') if isinstance(row, dict) else None
        if not isinstance(key, str) or not key or key in result:
            raise ValueError(f'{path}[{i}].id: 缺失或重复的标识 {key!r}')
        result[key] = row
    return result


def _identity(meta):
    return meta['save_ref_id'] or meta['index']


def _physical_id(meta):
    leaf = meta['physical'].rsplit(',', 1)[-1]
    return leaf if leaf.startswith('{') and leaf.endswith('}') else None


def _remap(after, ids):
    if len(set(ids.values())) != len(ids):
        raise ValueError('source.devices: 原生引用与规划 id 的对应关系有歧义')
    devices = [dict(d, id=ids.get(d['id'], d['id'])) for d in after['devices']]
    links = []
    for row in after['links']:
        link = row.copy()
        for field in ('a', 'b'):
            ident, _, port = link[field].partition(':')
            link[field] = f'{ids.get(ident, ident)}:{port}'
        if 'dce' in link:
            link['dce'] = ids.get(link['dce'], link['dce'])
        links.append(link)
    source = after['source']
    aligned = {ids.get(key, key): meta for key, meta in source['devices'].items()}
    return dict(after, devices=devices, links=links, source=dict(source, devices=aligned))


def _match_design(design, imported):
    """新建规划的设备 id 和链路 id 不写入 PT。跨格式时只认唯一名称及唯一接线。"""
    names, devices = {}, []
    for d in design['devices']:
        name = d.get('name', d['id'])
        if name in names:
            raise ValueError(f'devices.name: 多个设备使用 {name!r}')
        names[name] = d['id']
        slots = catalog.capabilities(d['model'], design['target'], d.get('modules', []))['slots']
        modules = [{'slot': s['slot'], 'model': s['installed']} for s in slots if s['installed']]
        devices.append(dict(d, name=name, modules=modules))
    observed = _remap(imported, {d['id']: names.get(d['name'], d['id']) for d in imported['devices']})
    owners = {}
    for link in design['links']:
        for side in ('a', 'b'):
            if link[side] in owners:
                raise ValueError(f"links[{link['id']}].{side}: 端口复用 {link[side]}")
            owners[link[side]] = link['id']
    for link in observed['links']:
        candidates = {owners[link[k]] for k in ('a', 'b') if link[k] in owners}
        if len(candidates) == 1:
            link['id'] = candidates.pop()
    return dict(design, devices=devices), observed


def _align(before, after):
    """原稿之间优先用原生引用对齐已改名的设备及接线。"""
    left = before.get('source', {}).get('devices', {})
    right = after.get('source', {}).get('devices', {})
    if left == right:
        return before, after
    if not left:
        return _match_design(before, after)
    if not right:
        design, observed = _match_design(after, before)
        return observed, design
    by_ref = {_identity(m): k for k, m in left.items()}
    # PT 8.2.0 回存样本会重新分配 SAVE_REF_ID，物理叶节点 UUID 保持不变。
    counts = Counter(_physical_id(m) for m in left.values())
    by_uuid = {uid: k for k, m in left.items() if (uid := _physical_id(m)) and counts[uid] == 1}
    ids = {}
    for key, meta in right.items():
        physical, reference = by_uuid.get(_physical_id(meta)), by_ref.get(_identity(meta))
        if physical and reference and physical != reference:
            raise ValueError(f'source.devices[{key}]: 物理 UUID 与原生引用指向不同设备')
        ids[key] = physical or reference or key
    return before, _remap(after, ids)


def diff(before, after):
    """比较可从原稿回读的业务字段，忽略文件名、诊断信息和布局参数。"""
    before, after = _align(before, after)
    changes = []

    def compare(path, a, b):
        if a != b or isinstance(a, bool) != isinstance(b, bool):
            changes.append({'path': path, 'before': a, 'after': b})

    for key in ('target', 'notes'):
        compare(key, before.get(key), after.get(key))
    for group in ('devices', 'links'):
        left, right = (_index(plan.get(group), group) for plan in (before, after))
        for ident in sorted(left.keys() | right.keys()):
            path = f'{group}[{ident}]'
            if ident not in left or ident not in right:
                compare(path, left.get(ident), right.get(ident))
                continue
            a, b = left[ident], right[ident]
            if group == 'devices' and 'source' in before and 'source' in after:
                va, vb = (doc['source']['devices'][ident].get('vlan_table') for doc in (before, after))
                if va is None or vb is None:
                    compare(f'{path}.vlan_table', va, vb)
                else:
                    for vid in sorted(va.keys() | vb.keys(), key=int):
                        compare(f'{path}.vlan_table[{vid}]', va.get(vid), vb.get(vid))
            for key in sorted(a.keys() | b.keys()):
                if key not in ('locked', 'site', 'vlan'):
                    default = False if key == 'down' else None
                    compare(f'{path}.{key}', a.get(key, default), b.get(key, default))
    return changes


def patch(src, plan, dst=None):
    """预览或向独立文件写入基于原稿的补丁。"""
    from .patching import apply_patch
    return apply_patch(src, plan, dst)
