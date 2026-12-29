"""从可见题面中的编址表和明确指令读取事实。不查询任何网络快照。"""
from __future__ import annotations

from collections import Counter, defaultdict
from ipaddress import IPv4Address, IPv4Interface
import re


_IP = r'(?<![.\d])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?!\d|\.\d)'
_PC = r'(?<![A-Za-z0-9_-])(?:pc|host|laptop|server)[-_ ]?\d+(?![A-Za-z0-9_-])'
_HOST_ADDRESS = re.compile(rf'({_PC})\s*(?:的\s*)?IP(?:v4)?\s*(?:地址|address)\s*'
                           rf'(?:设置为|设为|为|is|to|[:：=])\s*({_IP})(/\d+)?', re.I)
_NEGATED = re.compile(r'不要|请勿|禁止|不得|切勿|do not|never\b|must not', re.I)
_LIMIT = re.compile(r'(?:仅接受|最大\s*MAC\s*地址(?:计数|数)?\s*(?:更改为|改为|设为|为))\s*'
                    r'([一二两三四五六七八九]|[0-9]{1,5})(?![0-9一二两三四五六七八九十])')
_PORT_TYPE = r'(?:fast\s*ethernet|fa|gigabit\s*ethernet|gi|快速以太网(?:接口)?|千兆以太网(?:接口)?)'
_SLOT = r'[0-9]+(?:/[0-9]+){1,2}'
_PORT = re.compile(rf'(?<![a-z])({_PORT_TYPE})\s*({_SLOT})', re.I)
_TYPES = {'fa': 'FastEthernet', 'gi': 'GigabitEthernet', '快速': 'FastEthernet', '千兆': 'GigabitEthernet'}
_HEADINGS = {
    'device': ('设备', '设备名称', '设备名', '主机', '主机名', 'device', 'devicename', 'host', 'hostname'),
    'interface': ('端口', '接口', '网卡', 'interface', 'port'),
    'address': ('ip', 'ip地址', 'ipv4地址', 'ipaddress', 'ipv4address', 'address', 'ipv4'),
    'mask': ('子网掩码', '掩码', '前缀长度', 'subnetmask', 'mask', 'prefixlength'),
    'gateway': ('默认网关', '网关', '缺省网关', 'defaultgateway', 'gateway'),
}
_EMPTY = {'', '-', '—', 'n/a', 'none', '无', '不适用'}


def _interface(value):
    name = re.sub(r'\s+', '', value)
    if name.lower() in ('网卡', 'nic', '网卡接口'):
        return 'NIC'
    if re.fullmatch('vlan[0-9]+', name, re.I):
        return 'Vlan' + name[4:]
    port = _PORT.fullmatch(name)
    if port:
        return _TYPES[port[1][:2].lower()] + port[2]
    return name


def _address(ip, mask, gateway):
    if ip.lower() == 'dhcp':
        return 'dhcp', None
    if '/' not in ip and not mask:
        raise ValueError('missing mask')
    address = IPv4Interface(ip if '/' in ip else ip + '/' + mask.lstrip('/'))
    if mask and mask.lstrip('/') not in (str(address.network.prefixlen), str(address.netmask)):
        raise ValueError('inconsistent address and mask')
    gw = None if gateway.lower() in _EMPTY else str(IPv4Address(gateway))
    return str(address), gw


def address_table(blocks, review):
    addresses, columns, previous = [], {}, None
    for block in blocks:
        if block['kind'] != 'row':
            columns, previous = {}, None
            continue
        cells = [str(c).strip() for c in block['cells']]
        normalized = [re.sub(r'[\s:：]+', '', c.lower()) for c in cells]
        header = {key: i for i, c in enumerate(normalized) for key, names in _HEADINGS.items() if c in names}
        if {'device', 'address'} <= header.keys():
            columns, previous = header, None
            continue
        if not columns:
            if any(re.search(_IP, c) for c in cells):
                review.append(dict(code='unmapped-address-row', block=block['id']))
            continue
        row = {key: cells[i] if i < len(cells) else '' for key, i in columns.items()}
        device = row['device'] or previous
        previous = device
        interface = _interface(row.get('interface', 'NIC'))
        try:
            if not device or not interface or not row['address']:
                raise ValueError('incomplete row')
            ip, gateway = _address(row['address'], row.get('mask', ''), row.get('gateway', ''))
        except ValueError:
            review.append(dict(code='invalid-address-row', block=block['id']))
            continue
        addresses.append(dict(block=block['id'], device=device, interface=interface,
                              ipv4=ip, gateway=gateway))
    return addresses


def _only(values):
    unique = set(values)
    return next(iter(unique)) if len(unique) == 1 else None


def switch_name(addresses, blocks):
    names = {row['device'] for row in addresses if row['interface'].startswith('Vlan')}
    for block in blocks:
        if block['kind'] != 'pre':
            continue
        prompt = re.match(r'\s*([a-z][a-z0-9_.-]*)\s*\(config(?:-\w+)?\)#', block['text'], re.I)
        if prompt and prompt[1].lower() not in ('switch', 'router'):
            names.add(prompt[1])
        if match := re.search(r'#\s*hostname\s+([\w.-]+)\s*$', block['text'], re.I):
            names.add(match[1])
    return _only(names)


def _ports(text):
    """只扩展同一次列举里的省略前缀，端口号本身必须在题面出现。"""
    match = _PORT.search(text)
    if not match:
        return []
    prefix = _TYPES[match[1][:2].lower()]
    result = [prefix + match[2]]
    pos = match.end()
    while m := re.match(rf'\s*(?:、|,|，|和|及|与|and)\s*({_PORT_TYPE})?\s*({_SLOT})', text[pos:], re.I):
        if m[1]:
            prefix = _TYPES[m[1][:2].lower()]
        result.append(prefix + m[2])
        pos += m.end()
    return result


def _host(text, addresses):
    match = re.search(_PC, text, re.I)
    if match:
        name = match[0]
        return next((r['device'] for r in addresses if r['device'].casefold() == name.casefold()), name)
    return None


def _named_device(text, names, default):
    named = [name for name in names
             if re.search(rf'(?<![a-z0-9_-]){re.escape(name)}(?![a-z0-9_-])', text, re.I)]
    return _only(named) if named else default


def _terminal_address(match, text, addresses):
    host = _host(match[1], addresses)
    rows = [r for r in addresses if r['device'] == host]
    mask = re.search(rf'(?:子网掩码|subnet mask)\D{{0,8}}({_IP})', text, re.I)
    gateway = re.search(rf'(?:网关|gateway)\D{{0,8}}({_IP})', text, re.I)
    prefix = _only(r['ipv4'].partition('/')[2] for r in rows)
    ip, gw = _address(match[2] + (match[3] or ''), mask[1] if mask else ('' if match[3] else prefix),
                      gateway[1] if gateway else '')
    interface = _only(r['interface'] for r in rows) if rows else 'NIC'
    if not interface:
        raise ValueError('ambiguous interface')
    return host, interface, ip, gw


def _terminal_addresses(text, addresses, ref, review):
    hits = list(_HOST_ADDRESS.finditer(text))
    for i, match in enumerate(hits):
        lead = re.split(r'[。;；，,]', text[:match.start()])[-1]
        if _NEGATED.search(lead):
            review.append(dict(code='negated-instruction', block=ref))
            continue
        end = hits[i+1].start() if i+1 < len(hits) else len(text)
        try:
            yield _terminal_address(match, text[match.start():end], addresses)
        except ValueError:
            review.append(dict(code='invalid-host-address', block=ref))


def _observation(text):
    search = re.search(r'(?<![a-z])(?:show\s+(?:(?:ip\s+|port-security\s+)?interfaces?'
                       r'(?:\s+(?:status|brief|[a-z-]+\s*\d+(?:/\d+)*))?|(?:startup|running)-config|'
                       r'mac[- ]address-table(?:\s+(?:static|dynamic))?|flash:?|version|vlan(?:\s+brief)?)'
                       r'|dir\s+flash:|ipconfig(?:\s+/all)?)', text, re.I)
    return search[0].lower() if search else None


def _show_key(command):
    return re.sub(r'fastethernet|gigabitethernet|\s+',
                  lambda m: {'fastethernet': 'fa', 'gigabitethernet': 'gi'}.get(m[0], ''), command.lower())


def _port_instructions(text, port, commands, ref, add, review):
    """只在同一设备、同一步、同一接口内，将文字描述与对应命令配对。"""
    owner, scope = port
    if not owner or not scope or _NEGATED.search(text):
        return
    if re.search(r'(?:双工和速率|速率和双工)(?:设置|模式)', text):
        speed, duplex = commands.get((owner, scope, 'speed')), commands.get((owner, scope, 'duplex'))
        if speed and duplex:
            for event in (speed, duplex):
                event.setdefault('mentions', []).append(ref)
    limit = _LIMIT.search(text)
    if limit:
        raw = limit[1].replace('两', '二')
        value = int(raw) if raw.isdigit() else '一二三四五六七八九'.index(raw) + 1
        if value < 1:
            review.append(dict(code='unparsed-instruction', block=ref))
            return
        add('set', 'port_security.maximum', value, target=owner, scope=scope)
        if re.search('违规[^。]*关闭端口', text):
            add('set', 'port_security.violation', 'shutdown', target=owner, scope=scope)


def _ping(text, host, attached, device, management_ip, events, mac_context):
    if not (host or attached) or re.search('如果 ping 不成功|发生了什么|what happened', text, re.I):
        return None
    ping = re.search(rf'(?<![a-z])ping(?:\s*通)?\s*(?:the\s+)?({_IP}|VLAN\s*\d+|[a-z][a-z0-9_.-]*|交换机)', text, re.I)
    if not ping:
        return None
    target = ping[1].strip(' .')
    if target.lower().startswith('vlan') or target == '交换机':
        target = device
    address = re.search(_IP, text[ping.start():])
    destination = address[0] if address else (management_ip if target == device else None)
    if destination == management_ip and destination:
        target = device
    source = host or attached
    via = next((e['scope'].partition(':')[2] for e in reversed(events)
                if e['field'] == 'peer' and e['value'] == source), None)
    probe = bool(re.search(r'新主机|new host', text, re.I))
    before = text[:ping.start()]
    conditional = bool(re.search(r'如果|\bif\b', before, re.I))
    negative = re.search(r'应失败|不通|(?:不应能?|不能|无法)\s*ping|should fail|(?:cannot|must not|should not)\s+ping', text, re.I)
    expectation = 'deny' if negative else ('observe' if probe else 'allow')
    result = dict(target=target, ip=destination, expect=expectation, conditional=conditional, via=via)
    if conditional:
        if re.search(r'如果(?:没有|未)显示\s*MAC\s*地址|如果\s*MAC\s*地址表为空', before, re.I):
            result['condition'] = 'mac_table_empty'
        elif mac_context and re.search(r'如果\s*(?:MAC\s*)?地址表(?:没有变化|未变化|无变化)', before, re.I):
            result['condition'] = 'mac_table_unchanged'
        if 'condition' in result and re.search(r'再次(?:检查|查看)', text[ping.end():]):
            result['recheck'] = 'mac_table'
    return result


def _host_references(blocks, steps, addresses):
    """按题面明确写出的任务内步骤编号关联终端，避免按设备出现顺序猜测。"""
    refs = defaultdict(list)
    for block in blocks:
        if block['kind'] in ('pre', 'row') or not block['task']:
            continue
        for link in re.finditer(rf'本任务步骤\s*(\d+)\s*中为\s*({_PC})\s*记录的地址', block['text'], re.I):
            refs[block['task'], link[1]].append((_host(link[2], addresses), block['id']))
    counts = Counter((step['task'], step['number']) for step in steps)
    return {s['id']: refs[s['task'], s['number']] for s in steps
            if counts[s['task'], s['number']] == 1 and (s['task'], s['number']) in refs}


def instructions(blocks, addresses, device, commands, review, steps=()):
    """把题面文字与命令放在同一块序列中。声明不会充当保存前实际执行的命令。"""
    grouped = defaultdict(list)
    settings = defaultdict(dict)
    shown = {}
    step_for = {b['id']: b['step'] for b in blocks}
    for entry in commands:
        item = dict(entry, source='ios')
        grouped[entry['block']].append(item)
        step = step_for[entry['block']]
        if step and entry['op'] == 'show':
            shown[step, entry['device'], _show_key(entry['value'])] = item
        if step and entry['op'] == 'set':
            settings[step][entry['device'], entry['scope'], entry['field']] = item
    rows = {r['block']: r for r in addresses}
    host_refs = _host_references(blocks, steps, addresses)
    management_ip = _only(r['ipv4'].split('/')[0] for r in addresses if r['device'] == device
                          and r['interface'].startswith('Vlan') and r['ipv4'] != 'dhcp')
    names = {e['device'] for e in commands if e['device']}
    if device:
        names.add(device)
    last_port = defaultdict(dict)
    attached = None
    checks = []
    events = []
    for block in blocks:
        ref, text, step = block['id'], block['text'], block['step']

        def add(op, field, value=None, *, target=device, scope='global', source='prose', **info):
            event = dict(block=ref, op=op, device=target, scope=scope, field=field,
                         value=value, source=source, **info)
            events.append(event)
            return event

        if ref in rows:
            row = rows[ref]
            add('declare', 'ipv4', row['ipv4'], target=row['device'],
                scope='interface:' + row['interface'], source='table')
            if row['gateway']:
                add('declare', 'default_gateway', row['gateway'], target=row['device'], source='table')
        if ref in grouped:
            for event in grouped[ref]:
                if event['scope'].startswith('interface:'):
                    last_port[step][event['device']] = event['scope']
                events.append(event)
            continue
        if block['kind'] == 'pre' and re.fullmatch(r'[\w.-]+\(config-if\)#\s*switchport port-security\s*\?', text.strip(), re.I):
            add('show', 'help', 'switchport port-security ?', target=text.split('(')[0].strip())
        if block['kind'] in ('pre', 'row'):
            continue
        # 标题供步骤归类和回溯。正文中无明确指令时不假定一条配置。
        if block['kind'] == 'heading':
            continue
        ports = _ports(text)
        for host, nic, address, gw in _terminal_addresses(text, addresses, ref, review):
            add('set', 'ipv4', address, target=host, scope='interface:' + nic)
            if gw:
                add('set', 'default_gateway', gw, target=host)

        assign = re.search(r'(?:分配给|划入|加入|assign\b.*?\bto)\s*VLAN\s*([0-9]{1,4})(?!\d)', text, re.I)
        if assign:
            vlan = int(assign[1])
            owner = _named_device(text, names, device)
            if (not ports or not owner or not 1 <= vlan <= 4094 or _NEGATED.search(text)
                    or re.search(r'\d\s*[-–至]\s*\d', text) or len(re.findall(r'VLAN\s*\d+', text, re.I)) > 1):
                review.append(dict(code='ambiguous-port-membership', block=ref))
            else:
                for port in ports:
                    add('set', 'access_vlan', vlan, target=owner, scope='interface:' + port)

        # 同一句中的设备限定优先于前一条命令。多设备时不把 S1 的撤销套到 S2。
        last_host = None
        mac_context = re.search(r'MAC\s*地址表|mac[- ]address-table', text, re.I)
        for sentence in re.split(r'[。；;]|(?<=\.)\s+', text):
            owner = _named_device(sentence, names, device or _only(last_port[step]))
            local_ports = _ports(sentence)
            if local_ports and owner:
                last_port[step][owner] = 'interface:' + local_ports[0] if len(local_ports) == 1 else None
                _port_instructions(sentence, (owner, last_port[step][owner]), settings[step], ref, add, review)
            if re.search(r'(?:删除|移除|撤销|\bremove\b|\bundo\b)', sentence, re.I):
                for m in re.finditer(r'(?<![a-z])(speed|duplex)\s+(\d+|full|half|auto)(?![a-z0-9])', sentence, re.I):
                    scope = last_port[step].get(owner)
                    if not scope or not owner or _NEGATED.search(sentence):
                        review.append(dict(code='ambiguous-removal', block=ref))
                    else:
                        add('remove', m[1].lower(), target=owner, scope=scope,
                            removed_value=int(m[2]) if m[2].isdigit() else m[2].lower())

            host = _host(sentence, addresses)
            if _NEGATED.search(sentence) and re.search(r'连接|\bconnect\b', sentence, re.I):
                if host or last_host:
                    add('stage', 'defer_connection', host or last_host, target=owner)
                else:
                    review.append(dict(code='ambiguous-connection', block=ref))
            elif local_ports and re.search(r'连接到(?:端口|\s*(?:FastEthernet|Fa|Gi))|重新连接|\b(?:re)?connect\s+', sentence, re.I):
                if host and owner and len(local_ports) == 1:
                    attached = host
                    add('set', 'peer', host, target=owner, scope='interface:' + local_ports[0],
                        temporary_hint=bool(re.search(r'临时|暂时|暂将|temporar(?:ily|y)', sentence, re.I)))
                else:
                    review.append(dict(code='ambiguous-connection', block=ref))
            if re.search(r'不会有流量通过|no traffic (?:will )?pass', sentence, re.I) and checks:
                pending = checks[-1]
                if pending['value']['expect'] == 'observe' and pending['value']['via'] in ports:
                    pending['value']['expect'] = 'deny'
                    pending['support'] = ref
            if ping := _ping(sentence, host, attached, device, management_ip, events, mac_context):
                if not (ping['target'] or ping['ip']):
                    review.append(dict(code='missing-context', block=ref))
                else:
                    checks.append(add('check', 'ping', ping, target=host or attached))
            last_host = host or last_host

        if name := _observation(text):
            target = last_host if name.startswith('ipconfig') else device
            refs = []
            if name.startswith('ipconfig') and not target:
                refs = host_refs.get(step, [])
                target = _only(host for host, _ in refs)
                if not target:
                    review.append(dict(code='missing-context', block=ref))
            same = shown.get((step, target, _show_key(name)))
            if same:
                same.setdefault('mentions', []).append(ref)
            else:
                event = add('show', 'command', name, target=target)
                if refs:
                    event['mentions'] = [key for _, key in refs]
    return events
