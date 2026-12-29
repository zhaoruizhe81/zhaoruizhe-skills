"""把可见题面的最终事件编成局部 IOS 变更。规划中只保留认证命令的出处。"""
from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
from ipaddress import IPv4Interface
import re

from . import pka_ios, pka_pages, pka_requirements


class Unsupported(ValueError):
    """可定位但没有可靠写法的目标。消息不包含原始 IOS 或题面正文。"""


def describe(activity, index):
    if type(index) is not int or not 1 <= index <= len(activity.snapshots):
        raise ValueError('作答快照索引须为从 1 开始的有效整数')
    node = activity.snapshots[index - 1]
    snapshot = dict(index=index, tag=node.tag, version=node.findtext('VERSION') or activity.version,
                    sha256=sha256(activity.raw(node)).hexdigest())
    model = pka_requirements.analyze(activity)
    provenance, deleted, resets = {}, {}, {}
    for event in model['events']:
        key, device = event['id'], event['device']
        provenance[key] = {k: event[k] for k in ('page', 'task', 'step', 'block', 'source', 'op', 'mentions')
                           if k in event}
        if event['op'] == 'reset' and event['value'] == 'delete flash:vlan.dat':
            deleted[device] = key
        if event['op'] == 'reload' and device in deleted:
            resets[device] = [deleted.pop(device), key]
    return dict(schema=1, kind='activity-edit-plan', source=model['source'], snapshot=snapshot,
                final=model['final'], temporary=model['temporary'], provenance=provenance,
                saves=model['saves'], persistence=model['persistence'], vlan_resets=resets,
                runtime=[], review=model['review'], summary=model['summary'])


def credentials(activity, plan):
    """按已重新提取的事件取回单条可见命令，调用方仅在编译配置时使用。"""
    needed = {r['event']: r for r in plan['final']['configuration']
              if r['field'] in ('password', 'enable_secret')}
    if not needed:
        return {}
    blocks = pka_pages.extract(activity)['blocks']
    text = {block['id']: cmd for block, _, cmd in pka_ios._lines(blocks)}
    commands = {}
    for key, row in needed.items():
        origin = plan['provenance'][key]
        prefix = 'enable secret' if row['field'] == 'enable_secret' else (
            'enable password' if row['scope'] == 'global' else 'password')
        command = text.get(origin['block'], '')
        if (origin['source'] != 'ios' or origin['op'] != 'set'
                or row['value'] != dict(sensitive=True, source_block=origin['block'])
                or not re.fullmatch(prefix + r' (?:0 )?[!-~]+', command, re.I)):
            raise Unsupported(f'{key} 认证命令需从唯一可见来源块确认')
        commands[key] = command
    return commands


_PORT = {
    'access_vlan': 'switchport access vlan {}', 'mode': 'switchport mode {}',
    'port_security': 'switchport port-security',
    'port_security.maximum': 'switchport port-security maximum {}',
    'port_security.violation': 'switchport port-security violation {}',
    'port_security.sticky': 'switchport port-security mac-address sticky',
    'enabled': 'shutdown',
}
_ORDER = ('hostname', 'enable_secret', 'default_gateway', 'password', 'login', 'ipv4', *_PORT)
_SCOPES = ('global', 'vlan', 'interface', 'line')


def _command(row, auth, remove):
    scope, field, value = (row[k] for k in ('scope', 'field', 'value'))
    if remove:
        if ((scope.startswith('interface:') and field in ('speed', 'duplex'))
                or (scope.startswith('vlan:') and field.startswith('static_mac.'))):
            return None
    elif field in ('password', 'enable_secret'):
        return auth[row['event']]
    elif scope == 'global' and field in ('hostname', 'default_gateway'):
        return ('hostname ' if field == 'hostname' else 'ip default-gateway ') + value
    elif scope.startswith('line:') and field == 'login':
        return 'login' if value else 'no login'
    elif scope.startswith('interface:Vlan') and field == 'ipv4' and value != 'dhcp':
        address = IPv4Interface(value)
        return f'ip address {address.ip} {address.netmask}'
    elif scope.startswith('interface:') and field in _PORT:
        if field == 'enabled':
            return 'no shutdown' if value else 'shutdown'
        if field in ('port_security', 'port_security.sticky'):
            return ('' if value else 'no ') + _PORT[field]
        return _PORT[field].format(value)
    raise Unsupported(f"{row['event']} 暂不支持该 IOS 配置或撤销操作")


def targets(rows, auth, absent):
    goals = defaultdict(dict)
    for row in rows:
        scope, field = row['scope'], row['field']
        if scope.startswith('interface:Vlan'):
            interface = scope.partition(':')[2]
            if pka_ios._interface(interface.lower()) != interface or field not in ('ipv4', 'enabled'):
                raise Unsupported(f"{row['event']} 管理 VLAN 接口或目标不明确")
        if field == 'vlan' and row['value'] is True:
            goals[scope]['vlan'] = 'vlan ' + scope.split(':')[1]
        else:
            goals[scope][field] = _command(row, auth, row['event'] in absent)
    return goals


def _header(cmd):
    if cmd.startswith(('interface ', 'int ')):
        port = pka_ios._interface(cmd.partition(' ')[2])
        if not port:
            raise Unsupported('接口范围或名称不明确')
        return 'interface:' + port
    if cmd.startswith('line '):
        return 'line:' + cmd[5:].replace('con ', 'console ')
    if re.fullmatch(r'vlan [0-9]+', cmd):
        return 'vlan:' + cmd[5:]


def _line_range(scope):
    match = re.fullmatch(r'line:(vty|console|aux) (\d+)(?: (\d+))?', scope)
    if not match:
        raise Unsupported('线路编号不明确')
    return match[1], int(match[2]), int(match[3] or match[2])


def _bind_lines(goals, headers):
    """题面可合写多个 VTY 段，保留原稿的分段及各段其他命令。"""
    bound = {}
    for scope, commands in goals.items():
        if not scope.startswith('line:'):
            bound[scope] = commands
            continue
        kind, start, end = _line_range(scope)
        parts = []
        for key in headers:
            if key.startswith('line:'):
                name, a, b = _line_range(key)
                if kind == name and a <= end and b >= start:
                    parts.append((a, b, key))
        if not parts:
            parts = [(start, end, scope)]
        for a, b, key in sorted(parts):
            if key in bound or a != start or b < a or b > end:
                raise Unsupported('目标线路与已有线路部分重合')
            bound[key] = commands
            start = b + 1
        if start != end + 1:
            raise Unsupported('已有线路未完整覆盖目标范围')
    return bound


def _existing(cmd, scope):
    # 沿用题面解析器的接口别名和撤销语义。只使用返回的字段名来匹配。
    item = pka_ios._global(cmd.replace('mac address-table', 'mac-address-table'), cmd, None)
    if item:
        return item[1], item[2]
    if scope.startswith('interface:'):
        item = pka_ios._port(cmd, scope)
        if cmd == 'ip address dhcp':
            return scope, 'ipv4'
    elif scope.startswith('line:'):
        item = pka_ios._line(cmd, scope, None)
        if cmd == 'login local':
            return scope, 'login'
    return (item[1], item[2]) if item else (scope, None)


def merge(lines, goals):
    """只替换目标范围内同一字段的命令，保留无关接口、注释和其他原有行。"""
    headers, slots = {}, {}
    scope, end = 'global', len(lines)
    for i, line in enumerate(lines):
        cmd = ' '.join(line.lower().split())
        if cmd.startswith(('banner ', 'no interface ', 'default interface ')):
            raise Unsupported('原有配置中存在边界不明确的横幅或接口重置命令')
        if cmd == 'end':
            end = i
            if any(s.strip() and not s.strip().startswith('!') for s in lines[i + 1:]):
                raise Unsupported('配置结束行之后仍有命令')
            break
        if not cmd:
            continue
        if cmd.startswith('!') or cmd == 'exit':
            scope = 'global'
        elif header := _header(cmd):
            if header in headers:
                raise Unsupported('已有 IOS 配置段重复')
            headers[header] = i
            scope = header
        else:
            try:
                slots[i] = _existing(cmd, scope)
            except ValueError:
                raise Unsupported('原有 IOS 命令参数待确认') from None
            if slots[i][0] == 'global':
                scope = 'global'
            fields = goals.get(scope, {})
            if 'port_security.sticky' in fields and cmd.startswith('switchport port-security mac-address sticky '):
                raise Unsupported('端口存在已存 Sticky 地址，请先实测核对学习状态')
            if 'access_vlan' in fields and (cmd == 'no switchport' or
                    (cmd == 'switchport mode trunk' and 'mode' not in fields)):
                raise Unsupported('原端口状态与接入 VLAN 目标冲突')

    goals = _bind_lines(goals, headers)
    skip = {i for i, (scope, field) in slots.items() if field in goals.get(scope, {})}
    insert = defaultdict(list)
    first = min(headers.values(), default=end)
    first_line = min((i for key, i in headers.items() if key.startswith('line:')), default=end)
    for scope, fields in sorted(goals.items(), key=lambda pair: _SCOPES.index(pair[0].partition(':')[0])):
        commands = [fields[k] for k in _ORDER if fields.get(k)]
        if scope == 'global':
            insert[first].extend(commands)
        elif scope.startswith('vlan:'):
            if 'vlan' in fields and scope not in headers:
                insert[first].extend([fields['vlan'], '!'])
        elif commands:
            body = [' ' + cmd for cmd in commands]
            if scope in headers:
                insert[headers[scope] + 1].extend(body)
            else:
                kind, name = scope.split(':')
                head = kind + ' ' + name.replace('console ', 'con ')
                insert[first_line if kind == 'interface' else end].extend([head, *body, '!'])
    result = []
    for i in range(len(lines) + 1):
        result.extend(insert.get(i, ()))
        if i < len(lines) and i not in skip:
            result.append(lines[i])
    if end == len(lines):
        result.append('end')
    return result
