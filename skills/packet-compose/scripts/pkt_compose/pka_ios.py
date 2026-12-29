"""从公开说明块提取按原文顺序排列的 IOS 操作，不折叠或推断最终状态。"""
from ipaddress import IPv4Address, IPv4Interface
import re


_NAME = r'[a-zA-Z](?:[a-zA-Z0-9_.-]{0,61}[a-zA-Z0-9])?'
_PROMPT = re.compile(rf'({_NAME})?\s*(?:\(([a-zA-Z0-9-]+)\))?\s*[#>]\s*(.*)')
_WIDTH = str.maketrans('（）＃＞？', '()#>?')
_PORTS = {
    'FastEthernet': ('f', 'fa'), 'GigabitEthernet': ('g', 'gi', 'gig'),
    'TenGigabitEthernet': ('te', 'ten'), 'Ethernet': ('e', 'eth'), 'Serial': ('s', 'se'),
    'Vlan': ('vl',), 'Loopback': ('lo',), 'Port-channel': ('po',),
}
_MAC = (r'(?:[0-9a-f]{12}|(?:[0-9a-f]{4}\.){2}[0-9a-f]{4}'
        r'|(?:[0-9a-f]{2}:){5}[0-9a-f]{2}|(?:[0-9a-f]{2}-){5}[0-9a-f]{2})')
_STATIC = re.compile(rf'mac-address-table static ({_MAC}) vlan ([0-9]{{1,4}}) interface (.+)')
_NAVIGATE = {
    'en': 'enable', 'enable': 'enable', 'disable': 'disable', 'end': 'end', 'exit': 'exit',
    'conf t': 'configure terminal', 'config t': 'configure terminal', 'configure terminal': 'configure terminal',
}
_ACTIONS = {
    'save': ('copy running-config startup-config', 'write memory'),
    'reset': ('erase startup-config', 'delete flash:vlan.dat', 'write erase', 'erase nvram:'),
    'clear': ('clear mac-address-table dynamic', 'clear counters'),
    'reload': ('reload',),
}
_SHOW = re.compile(r'(?:running-config|startup-config|version|flash:?|vlan(?: brief)?|mac-address-table(?: static| dynamic)?'
                   r'|(?:ip )?interfaces?(?: brief| status)?|port-security|ip route|clock)')
_GLOBAL_FIELDS = {'hostname': 'hostname', 'ip default-gateway': 'default_gateway',
                  'enable secret': 'enable_secret', 'enable password': 'password'}


def _interface(text):
    match = re.fullmatch(r'([a-z-]+) *([0-9]{1,5}(?:/[0-9]{1,5}){0,3}(?:\.[0-9]{1,5})?)', text)
    if not match:
        return None
    prefix, number = match.groups()
    for name, aliases in _PORTS.items():
        if prefix == name.lower() or prefix in aliases:
            if name == 'Vlan' and not (number.isdigit() and 1 <= int(number) <= 4094):
                return None
            return name + number
    return None


def _lines(blocks):
    for block in blocks:
        text = ' '.join(block['text'].translate(_WIDTH).split()).rstrip('。；')
        prompt = _PROMPT.fullmatch(text) if block['kind'] not in ('row', 'heading') else None
        yield block, prompt, prompt[3] if prompt else text


def _devices(lines, device):
    # 题面可能在改名之后继续使用原厂提示符，改名前的事件也应归属同一设备。
    names = {device.lower(): device} if device else {}
    renames = {}
    for _, prompt, text in lines:
        if not prompt or not prompt[1]:
            continue
        key = prompt[1].lower()
        names.setdefault(key, prompt[1])
        if key in ('switch', 'router') and (prompt[2] or '').lower() == 'config':
            match = re.fullmatch(rf'(?i:hostname) ({_NAME})', text)
            if match:
                renames.setdefault(key, {})[match[1].lower()] = match[1]
    for key, targets in renames.items():
        if len(targets) == 1:
            target, spelling = next(iter(targets.items()))
            names[key] = names.setdefault(target, spelling)
        else:
            names[key] = None
    return names


def _operation(cmd):
    cmd = cmd.removeprefix('do ')
    if cmd in _NAVIGATE:
        return 'navigate', 'global', 'navigate', _NAVIGATE[cmd]
    if re.fullmatch(r'copy (?:run|running-config) (?:start|startup-config)', cmd):
        cmd = 'copy running-config startup-config'
    if cmd in ('wr', 'wr mem', 'write', 'write mem'):
        cmd = 'write memory'
    if cmd == 'delete flash:/vlan.dat':
        cmd = 'delete flash:vlan.dat'
    for op, commands in _ACTIONS.items():
        if cmd in commands:
            return op, 'global', op, cmd
    if cmd.startswith(('show ', 'sh ')):
        # 不回显自由文本、管道过滤条件或无法识别的参数。
        query = cmd.split(' ', 1)[1].partition('|')[0].strip()
        query = {'run': 'running-config', 'start': 'startup-config'}.get(query, query)
        port = re.fullmatch(r'(?:ip |port-security )?(?:int|interfaces?) (.+)', query)
        safe = _SHOW.fullmatch(query) or (port and _interface(port[1]))
        return 'show', 'global', 'show', 'show ' + query if safe else 'show'


def _global(cmd, text, block):
    remove = cmd.startswith('no ')
    base = cmd.removeprefix('no ')
    op = 'remove' if remove else 'set'
    if match := re.fullmatch(r'vlan ([0-9]{1,4})', base):
        vlan = int(match[1])
        if 1 <= vlan <= 4094:
            return op, f'vlan:{vlan}', 'vlan', None if remove else True
    if match := _STATIC.fullmatch(base):
        addr, vlan, name = match.groups()
        port = _interface(name)
        if port and 1 <= int(vlan) <= 4094:
            digits = re.sub(r'[.:-]', '', addr)
            mac = '.'.join(digits[i:i+4] for i in (0, 4, 8))
            return op, f'vlan:{int(vlan)}', 'static_mac.' + mac, port
    if remove and base in _GLOBAL_FIELDS:
        return op, 'global', _GLOBAL_FIELDS[base], None
    if re.fullmatch(rf'hostname {_NAME}', cmd):
        return op, 'global', 'hostname', text.split()[1]
    if match := re.match(r'(enable secret|enable password) ', cmd):
        return op, 'global', _GLOBAL_FIELDS[match[1]], {'source_block': block, 'sensitive': True}
    if base.startswith('ip default-gateway '):
        ip = str(IPv4Address(base.split(' ', 2)[2]))
        return op, 'global', 'default_gateway', None if remove else ip


def _line(cmd, scope, block):
    if cmd.startswith('password '):
        return 'set', scope, 'password', {'source_block': block, 'sensitive': True}
    if cmd == 'no password':
        return 'remove', scope, 'password', None
    if cmd in ('login', 'no login'):
        return 'set', scope, 'login', cmd == 'login'


_PORT_FIELDS = {
    'speed': ('speed', r'[1-9][0-9]{0,6}'), 'duplex': ('duplex', r'full|half'),
    'switchport mode': ('mode', r'access|trunk'),
    'switchport access vlan': ('access_vlan', r'[1-9][0-9]{0,3}'),
    'switchport port-security maximum': ('port_security.maximum', r'[1-9][0-9]{0,4}'),
    'switchport port-security violation': ('port_security.violation', r'shutdown|restrict|protect'),
}


def _port(cmd, scope):
    remove = cmd.startswith('no ')
    base = cmd.removeprefix('no ')
    if base in ('shutdown', 'shut'):
        return 'set', scope, 'enabled', remove
    if base in ('switchport port-security', 'switchport port-security mac-address sticky'):
        field = 'port_security.sticky' if base.endswith(' sticky') else 'port_security'
        return 'set', scope, field, not remove
    if match := re.fullmatch(r'ip addr(?:ess)? ([0-9.]+)[ /]([0-9.]+)', base):
        ip = IPv4Interface(match.groups())
        if '.' in match[2] and str(ip.netmask) != match[2]:  # IOS 此处使用子网掩码
            return None
        return ('remove', scope, 'ipv4', None) if remove else ('set', scope, 'ipv4', str(ip))
    if cmd in ('no ip address', 'no ip addr'):
        return 'remove', scope, 'ipv4', None
    if base in ('speed auto', 'duplex auto'):
        return 'remove', scope, base.split()[0], None
    for keyword, (field, pattern) in _PORT_FIELDS.items():
        if remove and base == keyword:
            return 'remove', scope, field, None
        if base.startswith(keyword + ' '):
            value = base[len(keyword) + 1:]
            if re.fullmatch(pattern, value):
                if value.isdigit():
                    value = int(value)
                if field == 'access_vlan' and value > 4094:
                    return None
                return ('remove', scope, field, None) if remove else ('set', scope, field, value)


def _command(text, block, mode, last):
    cmd = text.lower().replace('mac address-table', 'mac-address-table')
    if mode == 'config-if-range' or cmd.startswith(('no interface ', 'no int ')):
        last.pop('config-if', None)
    if action := _operation(cmd):
        return action
    if mode == 'exec':
        return None
    if re.match(r'(?:int|interface)(?: |$)', cmd):
        last.pop('config-if', None)
        if name := _interface(cmd.partition(' ')[2]):
            last['config-if'] = 'interface:' + name
            return 'navigate', last['config-if'], 'interface', name
        return None
    if cmd == 'line' or cmd.startswith('line '):
        last.pop('config-line', None)
        match = re.fullmatch(r'line (con(?:sole)?|vty|aux) ([0-9]{1,4})(?: ([0-9]{1,4}))?', cmd)
        if match and (not match[3] or int(match[3]) >= int(match[2])):
            line = cmd[5:].replace('con ', 'console ')
            last['config-line'] = 'line:' + line
            return 'navigate', last['config-line'], 'line', line
        return None
    if mode == 'config':
        return _global(cmd, text, block)
    if mode == 'config-if' and mode in last:
        return _port(cmd, last[mode])
    if mode == 'config-line' and mode in last:
        return _line(cmd, last[mode], block)


def parse(blocks, device=None) -> list[dict]:
    """显式提示符决定设备和模式。无提示符时只接受独立代码块中的已知命令。"""
    lines = list(_lines(blocks))
    names = _devices(lines, device)
    history = {}
    events = []
    name, mode, output = device, 'config', False
    group = None
    for block, prompt, text in lines:
        position = block.get('page'), block.get('step')
        if block['kind'] != 'pre' or position != group:
            name, mode, output = device, 'config', False
        group = position
        if prompt:
            name = names[prompt[1].lower()] if prompt[1] else device
            mode = (prompt[2] or 'exec').lower()
            output = False
        elif block['kind'] != 'pre' or output:
            continue
        if not text or '?' in text:
            output = True
            continue
        if not prompt and text.lower().startswith(('building configuration', 'current configuration')):
            output = True
            continue
        if not prompt and text == '!':
            mode = 'config'
            continue
        last = history.setdefault(name, {}) if name else {}
        try:
            event = _command(text, block['id'], mode, last)
        except ValueError:  # 无效 IP 或掩码
            event = None
        if event is None and (not prompt or not (prompt[1] or prompt[2])):
            continue
        # show 的回显可能是整份可执行配置。只在新的提示符或独立代码块处恢复。
        output = event is not None and event[0] in ('show', 'save', 'reset', 'reload', 'clear')
        if not name or event is None:
            event = 'unknown', last.get(mode, 'global'), 'unknown', None
        op, scope, field, value = event
        events.append(dict(block=block['id'], op=op, device=name, scope=scope, field=field, value=value))
        if op == 'reload':
            last.clear()
        if op == 'navigate':
            if field == 'interface':
                mode = 'config-if'
            elif field == 'line':
                mode = 'config-line'
            elif value == 'configure terminal' or (value == 'exit' and mode.startswith('config-')):
                mode = 'config'
            else:
                mode = 'exec'
        if field == 'vlan' and op == 'set':
            mode = 'config-vlan'
            last[mode] = scope
    return events
