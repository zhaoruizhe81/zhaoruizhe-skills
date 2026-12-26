"""将用户约束转换为唯一、可重放的工程输入。"""
from __future__ import annotations

import copy
import ipaddress as ip
import json
import math
from pathlib import Path
import re

import pkt_lint
from . import catalog

ID = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,62}')
ROOT = {'schema', 'id', 'target', 'devices', 'links', 'flows', 'decisions', 'layout', 'notes'}
DEVICE = {'id', 'name', 'model', 'x', 'y', 'locked', 'site', 'vlan', 'power', 'modules',
          'ip', 'gateway', 'dns', 'ipv6', 'gateway6', 'services', 'wireless', 'ios',
          'startup', 'ports', 'kind'}
LINK = {'id', 'a', 'b', 'type', 'clock', 'dce', 'down'}
FLOW = {'id', 'src', 'dst', 'protocol', 'family', 'port', 'expect', 'expect_code'}
DENIAL_CODES = ('acl', 'nat-miss', 'service', 'null-route')
STYLES = ('layered', 'star', 'sites', 'vlan')


def _unique(items):
    data = {}
    for key, value in items:
        if key in data:
            raise ValueError(f'JSON 重复字段 {key!r}')
        data[key] = value
    return data


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'), object_pairs_hook=_unique,
                      parse_constant=lambda value: _invalid('JSON', value))


def _invalid(where, message):
    raise ValueError(f'{where}: {message}')


def _fields(row, allowed, path):
    if not isinstance(row, dict):
        _invalid(path, '需要对象')
    extra = row.keys() - allowed
    if extra:
        _invalid(path, f'未知字段 {sorted(extra)}')


def _identifier(value, path):
    if (not isinstance(value, str) or not ID.fullmatch(value) or value.endswith('.')
            or re.fullmatch(r'(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?', value)):
        _invalid(path, f'无效 ID {value!r}，请使用字母数字、下划线、点或短横线')


def _rows(data, group, allowed):
    rows = data.setdefault(group, [])
    if not isinstance(rows, list):
        _invalid(group, '需要数组')
    ids = set()
    for i, row in enumerate(rows):
        path = f'{group}[{i}]'
        _fields(row, allowed, path)
        _identifier(row.get('id'), path + '.id')
        if row['id'].casefold() in ids:
            _invalid(path, f"重复 ID {row['id']}")
        ids.add(row['id'].casefold())
        yield row


def _position(row, path, required=False):
    if required or 'x' in row or 'y' in row:
        for key in ('x', 'y'):
            val = row.get(key)
            if type(val) not in (float, int) or not 0 <= val <= 100000 or not math.isfinite(val):
                _invalid(path + '.' + key, '坐标须成对提供，范围 0–100000')


def _ipv4(text):
    if not isinstance(text, str):
        raise ValueError(f'无效 IPv4 {text!r}')
    return ip.IPv4Address(text)


def _host(d):
    value = d.get('ip')
    if value == 'dhcp':
        if d.get('gateway') or d.get('dns'):
            raise ValueError('ip: DHCP 与显式 gateway/dns 冲突')
    elif value is not None:
        if not isinstance(value, str) or '/' not in value:
            raise ValueError('ip: 使用 IPv4/前缀长度 或 dhcp')
        addr = ip.IPv4Interface(value)
        if addr.network.prefixlen < 31 and addr.ip in (addr.network.network_address, addr.network.broadcast_address):
            raise ValueError(f'ip: {addr} 不是主机地址')
        d['ip'] = str(addr)
        if d.get('gateway'):
            gw = _ipv4(d['gateway'])
            if gw not in addr.network or gw == addr.ip or (addr.network.prefixlen < 31 and
                    gw in (addr.network.network_address, addr.network.broadcast_address)):
                raise ValueError(f'gateway: {gw} 与 {addr} 冲突或不在同一子网')
        if d.get('dns'):
            _ipv4(d['dns'])
    elif d.get('gateway') or d.get('dns'):
        raise ValueError('gateway/dns 需要静态 ip')


def _device(d, target, ios_keys):
    from . import services
    model = d.get('model')
    if not isinstance(model, str) or model not in catalog.SUPPORTED:
        raise ValueError(f'model: {model!r} 无构建支持，请查 models')
    name = d.setdefault('name', d['id'])
    if not isinstance(name, str) or not re.fullmatch(r'[\w. -]{1,63}', name) or name != name.strip():
        raise ValueError('name: 设备名仅支持文字、数字、空格及 _.-')
    if type(d.setdefault('power', True)) is not bool or type(d.get('locked', False)) is not bool:
        raise ValueError('power/locked 需要布尔值')
    if 'site' in d and not isinstance(d['site'], str):
        raise ValueError('site 需要字符串')
    if 'vlan' in d and (type(d['vlan']) is not int or not 1 <= d['vlan'] <= 4094):
        raise ValueError('vlan 范围 1–4094')
    _position(d, d['id'], d.get('locked'))
    if not isinstance(d.get('modules', []), list):
        raise ValueError('modules 需要数组')
    specs = catalog.capabilities(model, target, d.get('modules', []))
    if 'kind' in d and d['kind'] != specs['kind']:
        raise ValueError('kind 与模板冲突')
    d['kind'] = specs['kind']
    ports = specs['ports']
    if model in catalog.HOSTS:
        _host(d)
        if d.get('wireless'):
            ports = ['Wireless0']
    elif model != catalog.WRT and d.keys() & {'ip', 'gateway', 'dns', 'ipv6', 'gateway6'}:
        raise ValueError('IOS 设备地址应写入 interfaces')
    if 'ports' in d and d['ports'] != ports:
        raise ValueError('ports 与型号和插槽不符')
    d['ports'] = ports
    if d['kind'].lower() not in pkt_lint.IOS_KINDS and d.keys() & (ios_keys | {'ios', 'startup'}):
        raise ValueError('终端不支持 IOS 配置')
    services.validate(d, target)


def _connections(plan, devs):
    used = {key: [] for key in devs}
    clocks = {}
    for link in _rows(plan, 'links', LINK):
        path = 'links.' + link['id']
        if type(link.get('down', False)) is not bool:
            _invalid(path + '.down', '需要布尔值')
        ends = []
        for side in ('a', 'b'):
            endpoint = link.get(side)
            if not isinstance(endpoint, str):
                _invalid(path + '.' + side, '需要 设备ID:端口')
            key, _, port = endpoint.partition(':')
            if key not in devs:
                _invalid(path + '.' + side, f'缺失设备 {key}')
            d = devs[key]
            if port not in d['ports'] or port.startswith('Wireless'):
                _invalid(path + '.' + side, f"无可接线端口 {endpoint}，模板端口 {d['ports']}")
            if port in used[key]:
                _invalid(path, f'端口复用 {endpoint}')
            used[key].append(port)
            ends.append((key, port))
        (a, pa), (b, pb) = ends
        if a == b:
            _invalid(path, '不支持自环')
        if pa.startswith('Serial') != pb.startswith('Serial'):
            _invalid(path, '串口与以太网端口不匹配')
        if pa.startswith('Serial'):
            kind = 'serial'
            key = link.setdefault('dce', a)
            rate = link.setdefault('clock', 64000)
            if key not in (a, b) or type(rate) is not int or not 0 < rate <= 8000000:
                _invalid(path, 'dce 必须是端点，clock 需要正整数时钟速率')
            clocks[key, dict(ends)[key]] = rate
        else:
            if 'dce' in link or 'clock' in link:
                _invalid(path, '仅串口支持 dce/clock')
            def is_switch(key, port):
                return 'switch' in devs[key]['kind'].lower() or port.startswith('Ethernet ')
            kind = 'cross' if is_switch(a, pa) == is_switch(b, pb) else 'straight'
        if 'type' not in link:
            plan['decisions'].append(f'{path}.type = {kind}，根据 {pa}、{pb} 的介质和端点类型选择')
        requested = link.setdefault('type', kind)
        if requested not in ('serial', 'straight', 'cross') or (requested == 'serial') != (kind == 'serial'):
            _invalid(path, f'线型 {requested} 与端口不匹配')
        if kind == 'cross' and requested == 'straight' and any(p.startswith('Ethernet0/') for _, p in ends):
            _invalid(path, '10BASE-T 卡接同类端口必须用交叉线')
    return used, clocks


def _clock(lines, name, rate):
    start = None
    found = False
    for i, line in enumerate(lines):
        cmd = line.strip().lower()
        if cmd.startswith('interface '):
            found = cmd == 'interface ' + name.lower()
            if found:
                start = i + 1
        elif found and cmd.startswith('clock rate '):
            if cmd.split()[-1] != str(rate):
                raise ValueError(f'{name} clock rate 与链路冲突')
            return
        elif cmd in ('!', 'end', 'exit'):
            found = False
    if start is None:
        raise ValueError(f'{name} 缺失串口配置')
    lines.insert(start, f' clock rate {rate}')


def _compile(d, used, clocks):
    from . import design
    if 'ios' in d and d.keys() & design.IOS_KEYS:
        raise ValueError('完整 ios 与结构化配置不能混用，补充命令使用 extra_ios')
    if 'ios' not in d:
        d['ios'] = design.compile_ios(d, used)
        for key in design.IOS_KEYS:
            d.pop(key, None)
    for key in ('ios', 'startup'):
        if key not in d:
            d[key] = d['ios'].copy()
        lines = d[key]
        if not isinstance(lines, list) or not lines or not all(isinstance(x, str) and
                not re.search(r'[\x00-\x08\x0a-\x1f]', x) for x in lines):
            raise ValueError(f'{key} 需要非空的逐行命令数组')
        for (device, port), rate in clocks.items():
            if device == d['id']:
                _clock(lines, port, rate)


def address_rows(plan):
    for d in plan['devices']:
        if d['model'] == catalog.WRT:
            wireless = d['wireless']
            yield {'device': d['id'], 'port': 'LAN', 'ip': wireless['lan']}
            yield {'device': d['id'], 'port': 'Internet', 'ip': wireless['wan'],
                   'gateway': wireless.get('gateway', ''), 'dns': wireless.get('dns', '')}
        if d['model'] in catalog.HOSTS:
            yield {'device': d['id'], 'port': d['ports'][0], 'ip': d.get('ip', ''),
                   'gateway': d.get('gateway', ''), 'dns': d.get('dns', ''),
                   'ipv6': d.get('ipv6', ''), 'gateway6': d.get('gateway6', '')}
        for port, rec in pkt_lint.parse_interfaces(d.get('ios', [])).items():
            if rec.get('subnet') and rec['ip']:
                yield {'device': d['id'], 'port': port,
                       'ip': str(ip.IPv4Interface(rec['ip'] + '/' + rec['subnet']))}
        interface = None
        for line in d.get('ios', []):
            if line.strip().lower().startswith('interface '):
                interface = line.strip().split()[1]
            elif line.strip().lower().startswith('ipv6 address ') and '/' in line:
                if not interface:
                    _invalid(d['id'], 'ipv6 address 缺少接口')
                yield {'device': d['id'], 'port': interface, 'ipv6': line.strip().split()[2]}


def _addresses(plan):
    seen = {}
    for row in address_rows(plan):
        for key in ('ip', 'ipv6'):
            addr = row.get(key)
            if not addr or addr == 'dhcp':
                continue
            value = ip.ip_interface(addr).ip
            label = f"{row['device']}:{row['port']}"
            if value in seen:
                _invalid(label, f'地址冲突 {value} 已用于 {seen[value]}')
            seen[value] = label


def _router_ids(devices, field):
    # 进程号仅在设备内有效。按配置阶段分别检查显式 OSPF 标识，兼容原始 IOS 输入。
    seen = {}
    for device in devices:
        process = None
        for line in device.get(field, []):
            cmd = ' '.join(line.lower().split())
            if cmd.startswith(('router ', 'interface ', '!', 'line ', 'exit', 'end')):
                process = cmd if cmd.startswith('router ospf ') else None
            elif process and cmd.startswith('router-id '):
                label = f"devices.{device['id']}.{field}.{process}.router_id"
                try:
                    value = ip.IPv4Address(cmd.split(' ', 1)[1])
                except ValueError:
                    _invalid(label, 'OSPF router-id 须为点分十进制地址')
                if value.is_unspecified:
                    _invalid(label, 'OSPF router-id 不能为 0.0.0.0')
                if seen.setdefault(value, label) != label:
                    _invalid(label, f'OSPF router-id {value} 已用于 {seen[value]}')


def validate_flow(flow, ids, require_expect=True):
    _fields(flow, FLOW, 'flow')
    name = f"flows.{flow.get('id', '?')}"
    if not isinstance(flow.get('src'), str) or flow['src'] not in ids:
        _invalid(name + '.src', '缺失源设备')
    if not isinstance(flow.get('dst'), str):
        _invalid(name + '.dst', '需要目的设备或 IP')
    if flow.get('protocol') not in ('icmp', 'icmp6', 'tcp', 'udp', 'dns', 'http', 'ftp'):
        _invalid(name + '.protocol', '未知协议')
    family = flow.get('family', 6 if flow['protocol'] == 'icmp6' else 4)
    if type(family) is not int or family not in (4, 6) or (flow['protocol'] == 'icmp6' and family != 6):
        _invalid(name + '.family', '地址族冲突')
    if 'port' in flow and flow['protocol'] in ('icmp', 'icmp6'):
        _invalid(name + '.port', 'ICMP 不使用传输层端口')
    if flow['dst'] not in ids:
        try:
            dst = ip.ip_address(flow['dst'])
        except ValueError:
            _invalid(name + '.dst', f"缺失设备或 IP 无效 {flow['dst']}")
        if family != dst.version:
            _invalid(name + '.dst', '地址族冲突')
    if require_expect or 'expect' in flow:
        if flow.get('expect') not in ('allow', 'deny'):
            _invalid(name + '.expect', '需要 allow 或 deny')
    if 'expect_code' in flow and (flow.get('expect') != 'deny' or flow['expect_code'] not in DENIAL_CODES):
        _invalid(name + '.expect_code', f'仅用于 deny，可选 {DENIAL_CODES}')
    if 'port' in flow and (type(flow['port']) is not int or not 1 <= flow['port'] <= 65535):
        _invalid(name + '.port', '端口须在 1–65535')


def expand(raw):
    from . import design
    plan = copy.deepcopy(raw)
    _fields(plan, ROOT | {'design'}, '$')
    if type(plan.get('schema')) is not int or plan['schema'] != 1:
        _invalid('schema', '需要版本号 1')
    _identifier(plan.get('id'), 'id')
    catalog.require_target(plan.get('target'))
    if 'design' in plan:
        plan = design.design(plan)
        _fields(plan, ROOT, '$')
    decisions = plan.setdefault('decisions', [])
    if not isinstance(decisions, list) or not all(isinstance(x, str) for x in decisions):
        _invalid('decisions', '需要文本数组')
    if plan.get('layout', 'layered') not in STYLES:
        _invalid('layout', f'可选 {STYLES}')
    if not isinstance(plan.setdefault('notes', []), list):
        _invalid('notes', '需要数组')
    for n, note in enumerate(plan['notes']):
        path = f'notes[{n}]'
        _fields(note, {'text', 'x', 'y'}, path)
        _position(note, path, True)
        if not isinstance(note.get('text'), str) or not note['text'].strip():
            _invalid(path, '需要非空注释')
    devs, names = {}, set()
    for d in _rows(plan, 'devices', DEVICE | design.IOS_KEYS):
        try:
            _device(d, plan['target'], design.IOS_KEYS)
        except ValueError as exc:
            _invalid('devices.' + d['id'], str(exc))
        if d['name'].casefold() in names:
            _invalid('devices.' + d['id'], '设备名重复')
        names.add(d['name'].casefold())
        devs[d['id']] = d
        ftp = d.get('services', {}).get('ftp', {})
        if (plan['target'] == '8.2.0' and ftp.get('enabled')
                and not any(a['username'] == 'cisco' for a in ftp.get('accounts', []))):
            warning = (f"{d['id']} 启用 FTP。PT 8.2.0 回存时可能补入全权 cisco 账号，"
                       "请显式限制该账号权限并在保存后使用 verify --resaved 核对。")
            if warning not in decisions:
                decisions.append(warning)
    if not devs:
        _invalid('devices', '工程缺少设备')
    used, clocks = _connections(plan, devs)
    filenames = set()
    for d in devs.values():
        if d['kind'].lower() in pkt_lint.IOS_KINDS:
            for suffix in ('.cfg', '.startup.cfg'):
                filename = d['id'].casefold() + suffix
                if filename in filenames:
                    _invalid('devices.' + d['id'], f'配置文件名冲突 {filename}')
                filenames.add(filename)
            try:
                _compile(d, used[d['id']], clocks)
            except ValueError as exc:
                _invalid('devices.' + d['id'], str(exc))
    _addresses(plan)
    for field in ('ios', 'startup'):
        _router_ids(devs.values(), field)
    for flow in _rows(plan, 'flows', FLOW):
        validate_flow(flow, devs)
    if any('x' not in d for d in devs.values()):
        from .layout import arrange
        pinned = {d['id']: d.get('locked') for d in devs.values() if 'x' in d}
        for key in pinned:
            devs[key]['locked'] = True
        plan = arrange(plan, plan.get('layout', 'layered'))
        for d in plan['devices']:
            if d['id'] in pinned:
                d['locked'] = bool(pinned[d['id']])
            else:
                decisions.append(f"{d['id']} 坐标由布局设置为 ({d['x']}, {d['y']})")
        plan['decisions'] = decisions
    return plan
