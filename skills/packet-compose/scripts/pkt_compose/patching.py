"""按导入时的身份做局部编辑，回读一致后才发布独立副本。"""
from __future__ import annotations

from copy import deepcopy
from ipaddress import IPv4Address, IPv4Interface, IPv6Address, IPv6Interface
import os
from pathlib import Path
import re
import tempfile

from pkt_edit import Fragment, element, one
from pkt_lint import parse_interfaces
from pkt_surgery import save

from . import native, plan as schema, sim_ios


_IPV4 = {'ip', 'gateway', 'dns'}
_IPV6 = {'ipv6', 'gateway6'}
_DEVICE = _IPV4 | _IPV6 | {'name', 'power', 'x', 'y', 'ios', 'startup', 'locked', 'site', 'vlan'}
_LINK = {'a', 'b', 'type', 'dce', 'clock', 'down'}
_COPPER = {'straight': ('eStraightThrough', '#6ba72e'), 'cross': ('eCrossOver', '#f7990d')}
_PORT_TAGS = {'ip': 'IP', 'subnet': 'SUBNET', 'clock': 'CLOCKRATE', 'clock_flag': 'CLOCKRATEFLAG',
              'power': 'POWER'}


def _put(part, parent, tag, value):
    field = one(parent, tag, optional=True)
    if field is not None:
        part.set_text(field, value)
    elif value:
        part.append(parent, element(tag, value))


def _coord(part, parent, key, value, path):
    if type(value) not in (int, float) or not 0 <= native._number(value, path) <= 100000:
        raise ValueError(f'{path}: 需要 0–100000 范围内的数值')
    part.set_text(one(parent, key.upper()), str(value))


def _rename(part, node, engine, old, new):
    part.set_text(one(engine, 'NAME'), new)
    sys_name = one(engine, 'SYS_NAME', optional=True)
    if sys_name is not None:
        part.set_text(sys_name, new)
    path = one(node, 'WORKSPACE/PHYSICAL')
    leaf = path.text.rsplit(',', 1)[-1]
    nodes = part.root.findall('PHYSICALWORKSPACE//NODE')
    if leaf.startswith('{') and leaf.endswith('}'):
        matches = [n for n in nodes if n.findtext('UUID_STR') == leaf]
    else:
        if leaf != old or ',' in new:
            raise ValueError('WORKSPACE/PHYSICAL 旧版路径与设备名称冲突')
        matches = [n for n in nodes if n.findtext('NAME') == old and n.find('.//NODE') is None]
        part.set_text(path, path.text[:-len(old)] + new)
    if len(matches) != 1 or matches[0].findtext('NAME') != old:
        raise ValueError(f'PHYSICALWORKSPACE: 物理节点 {leaf!r} 与 {old!r} 无唯一对应')
    part.set_text(one(matches[0], 'NAME'), new)


def _config(part, engine, field, lines):
    if not isinstance(lines, list) or not all(isinstance(x, str) for x in lines):
        raise ValueError(f'{field}: 需要逐行文本数组')
    tag = 'RUNNINGCONFIG' if field == 'ios' else 'STARTUPCONFIG'
    config = one(engine, tag, optional=True)
    if config is None:
        if engine.find('RUNNINGCONFIG') is None and engine.find('STARTUPCONFIG') is None:
            raise ValueError(f'{field}: 原稿没有 IOS 配置块')
        raw = b''.join(element('LINE', line) for line in lines)
        part.append(engine, b'<' + tag.encode() + b'>' + raw + b'</' + tag.encode() + b'>')
        return
    old = config.findall('LINE')
    if (config.text or '').strip() or any(len(x) or (x.tail or '').strip() for x in old):
        raise ValueError(f'{field}: {tag} 混有未识别的结构')
    if len(lines) != len(old) and (len(config) != len(old) or any(x.attrib for x in old)):
        raise ValueError(f'{field}: {tag} 含扩展字段，无法确定增删行的位置')
    for child, line in zip(old, lines):
        part.set_text(child, line)
    for child in old[len(lines):]:
        part.replace(child, b'')
    if len(lines) > len(old):
        part.append(config, b''.join(element('LINE', line) for line in lines[len(old):]))


def _power_updates(meta, current):
    previous = meta['interfaces']
    updates = {}
    for name in sorted(previous.keys() | current.keys()):
        old, new = previous.get(name, {}), current.get(name, {})
        if old.get('shutdown', 'implicit') == new.get('shutdown', 'implicit'):
            continue
        if re.fullmatch(r'(?:vlan|loopback|tunnel|port-channel|dialer|bvi)\d+|[a-z-]+\d+(?:/\d+)*\.\d+', name):
            continue  # 逻辑接口的 shutdown 不控制物理父口。
        if 'shutdown' not in new and old.get('shutdown') is not True:
            continue
        # PT 回存会省略 no shutdown。只有保留的接口块移除 shutdown 才能按启用处理。
        if name not in current or new.get('shutdown', False) is None:
            raise ValueError(f'ios[{name}]: 请明确指定 shutdown 或 no shutdown')
        matches = [p for p in meta['ports'] if p['name'] and sim_ios.key(p['name']) == name]
        if len(matches) != 1:
            raise ValueError(f'ios[{name}]: shutdown 未对应唯一物理端口')
        port = matches[0]
        if (port['power'] or '').strip().lower() not in ('true', 'false', '1', '0'):
            raise ValueError(f"ports[{port['name']}].power: 原稿缺少有效的 POWER")
        updates[port['index']] = 'false' if new.get('shutdown') else 'true'
    return updates


def _port_updates(meta, current):
    """仅同步本次更改的 IOS 接口命令，保留未涉及端口的原生运行状态。"""
    power = _power_updates(meta, current)
    for port in meta['ports']:
        if not port['name']:
            continue
        name = sim_ios.key(port['name'])
        old, new = meta['interfaces'].get(name, {}), current.get(name, {})
        updates = {}
        if port['index'] in power:
            updates['power'] = power[port['index']]
        if (old.get('ip'), old.get('subnet')) != (new.get('ip'), new.get('subnet')):
            updates.update(ip=new.get('ip', ''), subnet=new.get('subnet', ''))
        if name.startswith('serial') and old.get('clock') != new.get('clock'):
            updates['clock'] = new.get('clock', '0')
            if port['clock_flag'] is not None:
                updates['clock_flag'] = 'true' if updates['clock'] != '0' else 'false'
        yield port, updates


def _ipv4(part, engine, port, device, fields):
    value = device.get('ip')
    dhcp = value == 'dhcp'
    if dhcp and (device.get('gateway') or device.get('dns')):
        raise ValueError('ip: DHCP 与显式 gateway/dns 冲突')
    addr = IPv4Interface(value) if value and not dhcp else None
    values = {'IP': str(addr.ip) if addr else '', 'SUBNET': str(addr.netmask) if addr else '',
              'PORT_DHCP_ENABLE': str(dhcp).lower(), 'PORT_GATEWAY': device.get('gateway', ''),
              'PORT_DNS': device.get('dns', '')}
    for key, tag in [('gateway', 'PORT_GATEWAY'), ('dns', 'PORT_DNS')]:
        try:
            if not isinstance(values[tag], str) or (values[tag] and str(IPv4Address(values[tag])) != values[tag]):
                raise ValueError
        except ValueError:
            raise ValueError(f'{key}: 需要 IPv4 地址') from None
    if 'ip' in fields:
        for tag in ('IP', 'SUBNET', 'PORT_DHCP_ENABLE'):
            _put(part, port, tag, values[tag])
    if fields & {'ip', 'gateway'}:
        _put(part, engine, 'GATEWAY', values['PORT_GATEWAY'])
        _put(part, port, 'PORT_GATEWAY', values['PORT_GATEWAY'])
    if fields & {'ip', 'dns'}:
        dns = one(engine, 'DNS_CLIENT', optional=True)
        if dns is None and values['PORT_DNS']:
            raise ValueError('dns: 原稿缺少 DNS_CLIENT')
        if dns is not None:
            _put(part, dns, 'SERVER_IP', values['PORT_DNS'])
        _put(part, port, 'PORT_DNS', values['PORT_DNS'])
    if port.findtext('TYPE', '').startswith('eHostWireless'):
        current = one(engine, 'WIRELESS_CLIENT/CURRENT_PROFILE/WIRELESS_PROFILE')
        profiles = engine.findall('WIRELESS_CLIENT/PROFILES/WIRELESS_PROFILE')
        saved = [p for p in profiles if p.findtext('NAME') == current.findtext('NAME')]
        if len(saved) != 1:
            raise ValueError('wireless: 已存无线配置名称不唯一')
        for profile in (current, saved[0]):
            for tag, val in [('IP_ADDRESS', values['IP']), ('SUBNET_MASK', values['SUBNET']),
                             ('DEFAULT_GATEWAY', values['PORT_GATEWAY']), ('DNS', values['PORT_DNS']),
                             ('DHCP_ENABLED', '1' if dhcp else '0')]:
                part.set_text(one(profile, tag), val)


def _ipv6(part, engine, port, device):
    value = device.get('ipv6')
    if not isinstance(value, str) or '/' not in value:
        raise ValueError('ipv6: 需要单个静态 IPv6/前缀长度')
    host = IPv6Interface(value)
    gateway = device.get('gateway6', '')
    addresses = one(port, 'IPV6_ADDRESSES')
    record = one(addresses, 'IPV6_ADDRESS', optional=True)
    if ((record is not None and (record.findtext('TYPE') != '0' or any(port.findtext(tag) == 'true'
            for tag in ('IPV6_ADDRESS_AUTOCONFIG', 'IPV6_PORT_AUTO_CONFIG_ENABLED')))) or
            port.findtext('IPV6_PORT_DHCP_ENABLED') == 'true' or
            engine.find('DHCPV6_MAIN/ENABLED_PORTS/*') is not None):
        raise ValueError('ipv6: 原稿含动态或未知类型的 IPv6 地址')
    if record is None:
        raw = (element('ADDRESS', str(host.ip).upper()) + element('PREFIX', str(host.network.prefixlen))
               + element('TYPE', '0'))
        part.append(addresses, b'<IPV6_ADDRESS>' + raw + b'</IPV6_ADDRESS>')
    else:
        part.set_text(one(record, 'ADDRESS'), str(host.ip).upper())
        part.set_text(one(record, 'PREFIX'), str(host.network.prefixlen))
    _put(part, engine, 'GATEWAYV6', gateway.upper())
    _put(part, port, 'IPV6_PORT_GATEWAY', gateway.upper())
    _put(part, port, 'IPV6_ENABLED', 'true')
    for tag in ('IPV6_ADDRESS_AUTOCONFIG', 'IPV6_PORT_AUTO_CONFIG_ENABLED'):
        if port.find(tag) is not None:
            _put(part, port, tag, 'false')


def _fields(before, after, allowed, path):
    fields = {k for k in before.keys() | after.keys() if (k not in before or k not in after
              or before[k] != after[k] or isinstance(before[k], bool) != isinstance(after[k], bool))}
    if fields - allowed:
        key = sorted(fields - allowed)[0]
        raise ValueError(f'{path}.{key}: 原稿补丁不支持此字段')
    return fields


def _vlan_declarations(lines):
    declarations = {}
    for i, line in enumerate(lines):
        match = re.fullmatch(r'vlan\s+(\d+)', line.strip(), re.I)
        if match:
            name = lines[i + 1].strip() if i + 1 < len(lines) else ''
            declarations[match[1]] = name[5:].strip() if name.lower().startswith('name ') else None
    return declarations


def _check_vlans(table, old, device):
    # PT 8.2 回存可仅在 startup 中保留 VLAN 声明。表的扩展属性仍由原稿保护。
    running = _vlan_declarations(device['ios'])
    for vid, name in _vlan_declarations(old['ios']).items():
        if vid in table and (vid not in running or (name and not running[vid])):
            raise ValueError(f'vlan_table[{vid}]: 删除运行配置的 VLAN 声明会遗留原生表项')
    for vid, name in (_vlan_declarations(device['startup']) | running).items():
        if vid == '1' and name is None:
            continue
        if vid not in table or (name is not None and name != table[vid]):
            raise ValueError(f'vlan_table[{vid}]: VLAN 声明与原生表不一致')
    for line in device['ios']:
        remove = re.fullmatch(r'no\s+vlan\s+(\d+)', line.strip(), re.I)
        if remove and remove[1] in table:
            raise ValueError(f'vlan_table[{remove[1]}]: no vlan 会遗留原生表项')
    for port, config in parse_interfaces(device['ios']).items():
        vid = config['access_vlan']
        if vid and vid.isdecimal() and vid != '1' and vid not in table and not config['trunk']:
            raise ValueError(f'vlan_table[{vid}]: 原生表缺少接入口 {port} 使用的 VLAN')


def _edit_devices(part, before, devices):
    nodes = part.root.findall('NETWORK/DEVICES/DEVICE')
    names = set()
    for old in before['devices']:
        ident = old['id']
        path = f'devices[{ident}]'
        d = devices[ident]
        meta = before['source']['devices'][ident]
        node = nodes[meta['index']]
        engine = one(node, 'ENGINE')
        fields = _fields(old, d, _DEVICE, path)
        name = d.get('name')
        if not isinstance(name, str) or not name.strip() or name.casefold() in names:
            raise ValueError(f'{path}.name: 空或重复名称 {name!r}')
        names.add(name.casefold())
        try:
            if 'name' in fields:
                _rename(part, node, engine, old['name'], name)
            for axis in ('x', 'y'):
                if axis in fields:
                    _coord(part, one(node, 'WORKSPACE/LOGICAL'), axis, d.get(axis), axis)
            if 'power' in fields:
                if type(d.get('power')) is not bool:
                    raise ValueError('power: 需要布尔值')
                part.set_text(one(engine, 'POWER'), str(d['power']).lower())
            for key in ('ios', 'startup'):
                if key in fields:
                    _config(part, engine, key, d.get(key))
            if 'vlan_table' in meta and 'ios' in d:
                _check_vlans(meta['vlan_table'], old, d)
            if 'ios' in fields and 'interfaces' in meta:
                current = native._interface_config(d['ios'], native._commands(d, 'ios', []))
                ports = [p for p in engine.iter('PORT') if len(p)]
                for port, updates in _port_updates(meta, current):
                    for field, value in updates.items():
                        try:
                            part.set_text(one(ports[port['index']], _PORT_TAGS[field]), value)
                        except ValueError as exc:
                            raise ValueError(f"ports[{port['name']}].{field}: {exc}") from exc
            if fields & (_IPV4 | _IPV6):
                if 'nic' not in meta:
                    raise ValueError('ip: 未定位到唯一终端网卡')
                port = [p for p in engine.iter('PORT') if len(p)][meta['nic']]
                if fields & _IPV4:
                    _ipv4(part, engine, port, d, fields)
                if fields & _IPV6:
                    _ipv6(part, engine, port, d)
        except ValueError as exc:
            raise ValueError(f'{path}.{exc}') from exc


def _edit_notes(part, old, new):
    if not isinstance(new, list) or len(new) != len(old):
        raise ValueError('notes: 按原序号修改已有注释，请保留注释数量')
    for i, node in enumerate(part.root.findall('PHYSICALWORKSPACE/NOTES/NOTE')):
        note = new[i]
        if not isinstance(note, dict) or note.keys() != old[i].keys() or not isinstance(note['text'], str):
            raise ValueError(f'notes[{i}]: 需要 x、y 和 text')
        for key in ('x', 'y'):
            if note[key] != old[i][key]:
                _coord(part, node, key, note[key], f'notes[{i}].{key}')
        if note['text'] != old[i]['text']:
            part.set_text(one(node, 'TEXT'), note['text'])


def _reference(meta, original):
    if original.startswith('save-ref-id:'):
        if not meta['save_ref_id']:
            raise ValueError('source.devices: 缺少 SAVE_REF_ID')
        return meta['save_ref_id']
    return str(meta['index'])


def _edit_links(part, before, links):
    nodes = part.root.findall('NETWORK/LINKS/LINK')
    meta = before['source']['devices']
    used = {}
    for old in before['links']:
        key = old['id']
        path = f'links[{key}]'
        link = links[key]
        info = before['source']['links'][key]
        cable = one(nodes[info['index']], 'CABLE')
        changed = _fields(old, link, _LINK, path)
        if 'type' in changed:
            if old['type'] not in _COPPER or link.get('type') not in ('straight', 'cross'):
                raise ValueError(f'{path}.type: 仅支持直通线和交叉线互换')
            kind, color = _COPPER[link['type']]
            part.set_text(one(cable, 'TYPE'), kind)
            if cable.findtext('GEO_VIEW_COLOR'):
                part.set_text(one(cable, 'GEO_VIEW_COLOR'), color)
        if 'down' in changed:
            if not cable.findtext('FUNCTIONAL') or type(link.get('down', False)) is not bool:
                raise ValueError(f'{path}.down: 需要原稿存在 FUNCTIONAL 和布尔值')
            part.set_text(one(cable, 'FUNCTIONAL'), 'false' if link.get('down') else 'true')
        ends = {}
        for side, field in (('a', 'from'), ('b', 'to')):
            value = link.get(side)
            ident, _, port = value.partition(':') if isinstance(value, str) else ('', '', '')
            if ident not in meta or not port:
                raise ValueError(f'{path}.{side}: 未知端点 {value!r}')
            if changed and port in meta[ident]['unconfirmed_ports']:
                raise ValueError(f'{path}.{side}: {value} 未由模块确认，请更换为已确认的端口')
            location = ident, sim_ios.key(port)
            if location in used:
                raise ValueError(f'{path}.{side}: {value} 与 {used[location]} 端口复用')
            used[location] = key
            ends[ident] = port
            if side in changed:
                physical = [p for p in meta[ident]['ports'] if p['name'] == port]
                prefix = 'eCopper' if old['type'] in _COPPER else 'eSerial'
                if (old['type'] not in (*_COPPER, 'serial') or len(physical) != 1 or
                        not physical[0]['type'].replace('eSmartSerial', 'eSerial').startswith(prefix)):
                    raise ValueError(f'{path}.{side}: 端口不存在或介质不符 {value!r}')
                part.set_text(one(cable, field.upper()), _reference(meta[ident], info[field]))
                part.set_text(cable.findall('PORT')[0 if side == 'a' else 1], port)
        if len(ends) != 2 and changed & {'a', 'b', 'dce'}:
            raise ValueError(f'{path}: 同设备回环的端点有歧义')
        if old['type'] != 'serial':
            if changed & {'dce', 'clock'}:
                raise ValueError(f'{path}.dce: 非串口链路')
            continue
        dce = link.get('dce')
        if not isinstance(dce, str) or dce not in ends:
            raise ValueError(f'{path}.dce: 需要串口链路的一个设备 id')
        if changed & {'a', 'b', 'dce'}:
            # 整体调换 FROM/TO 时钟端仍跟随明确指定的设备，而非原来的左右位置。
            part.set_text(one(cable, 'DCEDEV'), _reference(meta[dce], info['dce_dev']))
            part.set_text(one(cable, 'DCEPORT'), ends[dce])


def _derive_clock(link, devices, source):
    info = source['links'][link['id']]
    if 'dce_port' not in info:
        return
    key = link.get('dce')
    path = f"links[{link['id']}]"
    if not isinstance(key, str) or key not in devices:
        raise ValueError(f'{path}.dce: 缺少时钟端设备')
    ports = [v.partition(':')[2] for v in (link.get('a'), link.get('b'))
             if isinstance(v, str) and v.startswith(key + ':')]
    if len(ports) != 1:
        raise ValueError(f'{path}.dce: {key} 未对应唯一端点')
    lines = devices[key].get('ios', [])
    if not isinstance(lines, list) or not all(isinstance(x, str) for x in lines):
        raise ValueError(f'devices[{key}].ios: 需要逐行文本数组')
    clocks = native._commands({'id': key, 'kind': 'Router', 'ios': lines}, 'ios', []) if lines else {}
    rate = native._clock(source['devices'][key], clocks, ports[0])
    if 'clock' in link and (type(link['clock']) is not int or link['clock'] not in (info.get('clock'), rate)):
        raise ValueError(f'{path}.clock: 请同步修改 {key}:{ports[0]} 对应接口的 ios 时钟命令')
    if rate is None:
        link.pop('clock', None)
    else:
        link['clock'] = rate


def _prepare(plan):
    if not isinstance(plan, dict) or type(plan.get('schema')) is not int or plan['schema'] != 1:
        raise ValueError('schema: 需要版本 1 的完整导入规划')
    source = plan.get('source')
    if not isinstance(source, dict) or not source.get('binding'):
        raise ValueError('source: 缺少导入时的原稿标识')
    extra = plan.keys() - schema.ROOT - {'source', 'warnings'}
    if extra:
        raise ValueError(f'plan: 未知字段 {sorted(extra)}')
    if source['binding'] != native._digest({k: v for k, v in source.items() if k != 'binding'}):
        raise ValueError('source.binding: 原稿元数据被修改，请重新导入')
    devices, links = [native._index(plan.get(group), group) for group in ('devices', 'links')]
    for group, rows in [('devices', devices), ('links', links)]:
        if rows.keys() != source[group].keys():
            raise ValueError(f'{group}.id: 与原稿不符 {sorted(rows.keys() ^ source[group].keys())}')
    for key, d in devices.items():
        extra = d.keys() - schema.DEVICE
        if extra:
            raise ValueError(f'devices[{key}]: 未知字段 {sorted(extra)}')
        meta = source['devices'][key]
        if 'nic' not in meta:
            continue
        nic = meta['ports'][meta['nic']]
        for field in _IPV4 | _IPV6:
            if field in d and d[field] in ('', None):
                del d[field]
        for field, parser in [('ip', IPv4Interface), ('ipv6', IPv6Interface), ('gateway6', IPv6Address)]:
            if field not in d or (field == 'ip' and d[field] == 'dhcp'):
                continue
            try:
                if not isinstance(d[field], str) or (field != 'gateway6' and '/' not in d[field]):
                    raise ValueError
                d[field] = str(parser(d[field]))
            except ValueError:
                raise ValueError(f'devices[{key}].{field}: 地址或前缀无效 {d[field]!r}') from None
        if d.get('ip') in ('dhcp', None) and d.get('ip') != meta['ip']:
            for field, tag in [('gateway', 'port_gateway'), ('dns', 'dns')]:
                if d.get(field) == (meta[field] or nic[tag]):
                    d.pop(field, None)
    for link in links.values():
        extra = link.keys() - schema.LINK
        if extra:
            raise ValueError(f"links[{link['id']}]: 未知字段 {sorted(extra)}")
        if type(link.get('down', False)) is not bool:
            raise ValueError(f"links[{link['id']}].down: 需要布尔值")
        if link.get('down') is False:
            del link['down']
        _derive_clock(link, devices, source)
    return devices, links


def _verify_device(device, old, new):
    """核对业务视图中被合并的原生字段，未改动时允许原稿已有的两份值不一致。"""
    path = f"devices[{device['id']}]"
    if old['sys_name'] is not None:
        expected = old['sys_name'] if device['name'] == old['name'] else device['name']
        if new['sys_name'] != expected:
            raise ValueError(f'{path}.name: SYS_NAME 与预期不一致')
    for key in ('ios', 'startup'):
        if new['has_' + key] != (old['has_' + key] or bool(device.get(key))):
            raise ValueError(f'{path}.{key}: 配置块缺失或意外新增')
    if 'interfaces' in old:
        for port, updates in _port_updates(old, new['interfaces']):
            current = new['ports'][port['index']]
            for field in _PORT_TAGS:
                if current[field] != updates.get(field, port[field]):
                    raise ValueError(f"{path}.ports[{port['name']}].{field}: 物理端口与预期不一致")
    if old.get('nic') != new.get('nic'):
        raise ValueError(f'{path}.ip: 主网卡已变化')
    if 'nic' not in old:
        return
    a, b = old['ports'][old['nic']], new['ports'][new['nic']]
    ip_changed = device.get('ip') != old['ip']
    if not ip_changed and any(a[k] != b[k] for k in ('ip', 'subnet', 'dhcp')):
        raise ValueError(f'{path}.ip: 网卡原始地址、掩码或取址方式已变化')
    if ip_changed and device.get('ip') in (None, 'dhcp') and (b['ip'] or b['subnet']):
        raise ValueError(f'{path}.ip: 网卡残留静态地址或掩码')
    for field, port_key in [('gateway', 'port_gateway'), ('dns', 'dns')]:
        pair = old[field] or '', a[port_key] or ''
        value = device.get(field, '')
        expected = (value, value) if ip_changed or value != (pair[0] or pair[1]) else pair
        if (new[field] or '', b[port_key] or '') != expected:
            raise ValueError(f'{path}.{field}: 设备或网卡字段与预期不一致')
    if 'ipv6' not in device and (old['gateway6'] != new['gateway6'] or any(
            a[k] != b[k] for k in ('ipv6', 'ipv6_enabled', 'ipv6_auto', 'port_auto6', 'gateway6'))):
        raise ValueError(f'{path}.ipv6: 未指定的 IPv6 字段已变化')


def _verify(wanted, actual):
    changes = native.diff(wanted, actual)
    if changes:
        raise ValueError(f"{changes[0]['path']}: 回读结果与补丁不一致")
    for key in ('version', 'format', 'protected'):
        if actual['source'][key] != wanted['source'][key]:
            raise ValueError(f'source.{key}: 受保护的原稿结构发生变化')
    by_index = {m['index']: m for m in actual['source']['devices'].values()}
    for device in wanted['devices']:
        old = wanted['source']['devices'][device['id']]
        _verify_device(device, old, by_index[old['index']])


def _publish(src, dst, xml, container, data, wanted):
    if dst.resolve() == src.resolve() or (dst.exists() and src.samefile(dst)):
        raise ValueError('dst: 输出与原稿指向同一文件')
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.pkt-', dir=dst.parent) as tmp:
        staged = Path(tmp) / dst.name
        if xml == container.xml:
            staged.write_bytes(data)
        else:
            save(xml, staged, container)
        actual, saved, packed = native._read(staged)
        if saved.xml != xml:
            raise ValueError('dst.xml: 保存后 XML 与预览不一致')
        _verify(wanted, actual)
        if src.read_bytes() != data:
            raise ValueError('source.sha256: 写入期间原稿已变化')
        try:
            os.link(staged, dst)
        except FileExistsError:
            if dst.is_symlink() or not dst.is_file() or dst.read_bytes() != packed:
                raise ValueError(f'dst: 输出已存在 {dst}') from None
            return actual, False
    return actual, True


def apply_patch(src, plan, dst):
    wanted = deepcopy(plan)
    devices, links = _prepare(wanted)
    before, container, data = native._read(src)
    preview = before
    source = wanted['source']
    if source['sha256'] != before['source']['sha256']:
        # 只允许重放已完全满足的补丁。任何仍需写入的差异都要基于当前原稿重新导入。
        if source['view'] == before['source']['view']:
            raise ValueError('source.sha256: 原稿文件已变化，请重新导入')
        try:
            _verify(wanted, before)
        except ValueError as exc:
            raise ValueError(f'source.sha256: 原稿不匹配，{exc}') from exc
        xml, changes = container.xml, []
    else:
        if source != before['source']:
            raise ValueError('source: 原稿身份记录不一致')
        if wanted.get('target') != before['target']:
            raise ValueError('target: 返修须保留原版本')
        xml = container.xml
        changes = native.diff(before, wanted)
        if changes:
            part = Fragment(xml)
            _edit_devices(part, before, devices)
            _edit_notes(part, before['notes'], wanted.get('notes'))
            if links != native._index(before['links'], 'links'):
                _edit_links(part, before, links)
            xml = part.finish()
            preview = native._extract(xml, container.format_name, '', before['id'])
            _verify(wanted, preview)
    report = {'ok': True, 'changed': bool(changes), 'changes': changes, 'dry_run': dst is None,
              'written': False, 'verified': False, 'source_sha256': before['source']['sha256'],
              'target': before['target'], 'warnings': preview['warnings']}
    if dst is not None:
        actual, written = _publish(Path(src), Path(dst), xml, container, data, wanted)
        report.update(output=str(dst), written=written, verified=True,
                      sha256=actual['source']['sha256'], warnings=actual['warnings'])
    return report
