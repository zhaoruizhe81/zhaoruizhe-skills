"""只读选定快照。先从设备、配置及线缆读取事实，不从题面填补缺失值。"""
from __future__ import annotations

from collections import Counter, defaultdict
from ipaddress import IPv4Interface
import re

from pkt_lint import norm_port
from pkt_topology import (PORT_TYPE_PREFIX, Topology, TopologyError, device_references,
                          has_ios_commands, parse_cables, parse_devices, parse_port_table)

from . import pka_ios


AUTH = {'password', 'enable_secret'}
_DEFAULTS = {'enabled': True, 'port_security': False, 'port_security.sticky': False,
             'port_security.maximum': 1, 'port_security.violation': 'shutdown', 'access_vlan': 1}
_LINE = re.compile(r'line[: ](con(?:sole)?|vty|aux) (\d{1,4})(?: (\d{1,4}))?')
_STICKY = 'switchport port-security mac-address sticky '


def _mac(value):
    if not re.fullmatch(pka_ios._MAC, value or '', re.I):
        return None
    digits = re.sub(r'[.:-]', '', value).lower()
    if not int(digits, 16) or int(digits[:2], 16) & 1:
        return None
    return digits


def _lines(text):
    match = _LINE.fullmatch(text)
    if not match:
        return []
    name = 'console' if match[1] == 'con' else match[1]
    return [f'line:{name} {n}' for n in range(int(match[2]), int(match[3] or match[2]) + 1)]


def _fact(path, actual=None, *, status=None, reason=None, **info):
    result = dict(path=path, actual=actual, **info)
    if status:
        result['status'] = status
    if reason:
        result['reason'] = reason
    return result


def _unknown(path, reason):
    return _fact(path, status='UNKNOWN', reason=reason)


def _bool(node, tag):
    if node is None or node.find(tag) is None:
        return None
    return {'true': True, 'false': False, '1': True, '0': False}.get(node.findtext(tag).strip().lower())


def _invalid_fields(node, *tags):
    for tag in tags:
        fields = node.findall(tag)
        if len(fields) > 1 or (fields and len(fields[0])):
            return True
    return False


def _auth_difference(values):
    # 加密记录不同仍可能来自同一口令。仅在内存中检查表示，不做摘要或解密。
    if any(re.match(r'^(?:[1-9]\d* |\$\d+\$)', value) for value in values if value):
        return dict(status='UNKNOWN', reason='认证记录表示不同，需在 PT 核验')
    return dict(status='FAIL', reason='同一认证要求对应的设置不一致')


class IOS:
    """复用题面解析器的单条命令语法，独立按 LINE 顺序重建每个范围的最终值。"""

    def __init__(self, engine, tag, lines):
        self.tag = tag
        self.values, self.positions, self._auth = {}, {}, {}
        self.sections, self.uncertain = set(), set()
        # 每个有效地址保留所有尚未撤销的行，重复命令与不同地址超限分开诊断。
        self.sticky = defaultdict(dict)
        self.problem = None
        elements = engine.findall(tag)
        if not elements:
            self.problem = '缺少配置段'
        elif (len(elements) != 1 or (elements[0].text or '').strip() or
              any(c.tag != 'LINE' or len(c) or (c.tail or '').strip() or '\n' in (c.text or '') for c in elements[0])):
            self.problem = '配置段重复或包含未识别的结构'
        self.empty = not has_ios_commands(lines)
        if not self.problem:
            self._parse(lines or [])

    def _parse(self, lines):
        scopes = []
        for number, raw in enumerate(lines, 1):
            text = ' '.join(raw.split())
            cmd = text.lower().replace('mac address-table', 'mac-address-table')
            if not cmd:
                continue
            if cmd.startswith('!') or cmd in ('end', 'exit'):
                scopes = []
                continue
            if cmd.startswith(('no interface ', 'default interface ')):
                scopes = []
                port = pka_ios._interface(cmd.split(' ', 2)[2])
                if not port:
                    self.uncertain.add('interface')
                    continue
                scope = 'interface:' + port
                self.sections.discard(scope)
                self.sticky.pop(scope, None)
                for key in [k for k in self.values if k[0] == scope]:
                    del self.values[key], self.positions[key]
                continue
            if cmd.startswith(('int ', 'interface ')):
                port = pka_ios._interface(cmd.partition(' ')[2])
                scopes = ['interface:' + port] if port else []
                self.sections.update(scopes)
                if not port:
                    self.uncertain.add('interface')
                continue
            if cmd.startswith('line '):
                scopes = _lines(cmd)
                if not scopes:
                    self.uncertain.add('line')
                self.sections.update(scopes)
                continue
            if cmd.startswith(('router ', 'ip dhcp pool ', 'ip access-list ', 'class-map ', 'policy-map ')):
                scopes = []
                continue
            if cmd.startswith('banner '):
                # 不把横幅正文里的命令片段当作生效配置。
                self.problem = '存在未解析的 IOS 横幅，需核对正文边界'
                return
            try:
                global_cmd = pka_ios._global(cmd, text, number)
            except ValueError:
                global_cmd = None
            if global_cmd:
                scopes = []
                self._store(global_cmd, text, number)
            elif cmd.startswith(('mac-address-table static ', 'no mac-address-table static ')):
                self.uncertain.add('static_mac')
            elif cmd.startswith(('vlan ', 'no vlan ')):
                self.uncertain.add('vlan')
                scopes = []
            elif cmd.startswith(('ip default-gateway ', 'no ip default-gateway ')):
                self.uncertain.add('default_gateway')
            elif cmd in ('enable secret', 'enable password'):
                self.uncertain.add('enable_secret' if cmd.endswith('secret') else 'password')
            else:
                for scope in scopes:
                    self._local(scope, cmd, text, number)

    def _local(self, scope, cmd, text, number):
        if scope.startswith('line:'):
            action = pka_ios._line(cmd, scope, number)
            if not action and cmd.startswith(('login ', 'no login ', 'password')):
                self.uncertain.add((scope, 'password' if cmd.startswith('password') else 'login'))
        else:
            if cmd == 'ip address dhcp':
                action = ('set', scope, 'ipv4', 'dhcp')
            elif cmd in ('no switchport', 'switchport'):
                action = ('set', scope, 'routed', cmd == 'no switchport')
            else:
                try:
                    action = pka_ios._port(cmd, scope)
                except ValueError:
                    action = None
            if not action:
                base = cmd.removeprefix('no ')
                if base.startswith(_STICKY):
                    address = _mac(base.removeprefix(_STICKY))
                    entries = self.sticky[scope]
                    if address is None:
                        self.uncertain.add((scope, 'port_security.sticky'))
                    elif cmd.startswith('no '):
                        entries.pop(address, None)
                    else:
                        entries.setdefault(address, []).append(number)
                elif base.startswith('ip addr'):
                    self.uncertain.add((scope, 'ipv4'))
                elif base.startswith(('shutdown ', 'shut ')):
                    self.uncertain.add((scope, 'enabled'))
                else:
                    for keyword, (field, _) in pka_ios._PORT_FIELDS.items():
                        if base == keyword or base.startswith(keyword + ' '):
                            self.uncertain.add((scope, field))
        if action:
            self._store(action, text, number)

    def _store(self, action, text, number):
        op, scope, field, value = action
        key = scope, field
        if op == 'remove':
            if field.startswith('static_mac.') and self.values.get(key) not in (None, value):
                self.uncertain.add(key)
            value = None
        if field == 'port_security.sticky' and not value:
            self.sticky.pop(scope, None)
        if field in AUTH:
            self._auth.pop(key, None)
            if value is not None:
                token = text.split(' ', 2 if scope == 'global' else 1)[-1]
                if token in ('0', '5', '7', '8', '9') or re.fullmatch(r'(?:\d+ )?\*+', token):
                    self.uncertain.add(key)
                else:
                    self._auth[key] = token.removeprefix('0 ')
            value = key in self._auth
        self.values[key] = value
        self.positions[key] = number

    def _ambiguous(self, scope, field):
        return (scope.partition(':')[0] in self.uncertain or field.partition('.')[0] in self.uncertain
                or (scope, field) in self.uncertain)

    def _sticky_info(self, scope):
        entries = self.sticky.get(scope, {})
        info = dict(stored_addresses=len(entries))
        if not entries:
            return info
        lines = sorted(n for numbers in entries.values() for n in numbers)
        info['stored_lines'] = lines
        field = 'port_security.maximum'
        if not self._ambiguous(scope, field):
            limit = self.values.get((scope, field))
            info['maximum'] = limit if limit is not None else _DEFAULTS[field]
        if len(lines) > len(entries):
            info.update(status='FAIL', reason='同一 Sticky 地址在接口配置中重复出现')
        elif 'maximum' not in info:
            info.update(status='UNKNOWN', reason='该接口的安全地址上限未能确定')
        elif len(entries) > info['maximum']:
            info.update(status='FAIL', reason='已存 Sticky 地址数量超过该接口的安全地址上限')
        return info

    def compare_auth(self, other, scope, field):
        keys = [(s, field) for s in _lines(scope) or [scope]]
        if all(self._auth.get(k) == other._auth.get(k) for k in keys):
            return dict(same_representation=True)
        values = [config._auth.get(k) for config in (self, other) for k in keys]
        return dict(same_representation=False, **_auth_difference(values))

    def read(self, scope, field, absent):
        if self.problem:
            return _unknown(self.tag, self.problem)
        if self.empty and not absent:
            return _fact(self.tag, status='FAIL', reason='配置段为空')
        scopes = _lines(scope) if scope.startswith('line:') else [scope]
        if not scopes or any(self._ambiguous(s, field) for s in scopes):
            return _unknown(self.tag, '命令格式、配置范围或认证方式未能确定')
        keys = [(s, field) for s in scopes]
        lines = sorted({self.positions[k] for k in keys if k in self.positions})
        if scope.startswith('line:'):
            values = {s: self.values.get((s, field), False) for s in scopes}
            if len(set(values.values())) != 1:
                return _fact(self.tag, values, lines=lines, status='FAIL', reason='线路范围内的设置不一致')
            if field in AUTH:
                records = {self._auth.get(k) for k in keys}
                if len(records) > 1:
                    return _fact(self.tag, True, lines=lines, **_auth_difference(records))
            return _fact(self.tag, next(iter(values.values())), lines=lines)
        value = self.values.get((scope, field))
        info = {}
        if scope.startswith('interface:'):
            if scope not in self.sections and not absent:
                return _fact(self.tag, status='FAIL', reason='未找到对应的接口配置段')
            if field == 'access_vlan' and not absent and (self.values.get((scope, 'mode')) == 'trunk'
                                                          or self.values.get((scope, 'routed'))):
                return _fact(self.tag, value, lines=lines, status='FAIL', reason='该接口是 Trunk 或三层口')
            if field.startswith('port_security.') and not absent:
                if (field != 'port_security.sticky' or value) and not self.values.get((scope, 'port_security')):
                    return _fact(self.tag, value, lines=lines, status='FAIL', reason='该接口未启用端口安全')
                if field == 'port_security.sticky':
                    info.update(self._sticky_info(scope))
            if value is None and field in _DEFAULTS and not absent:
                value = _DEFAULTS[field]
                info['default'] = True
        if field in AUTH:
            value = bool(value)
        return _fact(self.tag, value, lines=lines, **info)


def _ip(port):
    ip, mask = (port.findtext(tag, '').strip() for tag in ('IP', 'SUBNET'))
    if not ip and not mask:
        return None
    try:
        addr = IPv4Interface((ip, mask))
        if str(addr.netmask) == mask:
            return str(addr)
    except ValueError:
        pass
    return '无效地址或掩码'


class Device:
    def __init__(self, node, record):
        self.engine = node.find('ENGINE')
        self.name = record['name']
        self.host = record['kind'].lower() in ('pc', 'server', 'laptop', 'printer', 'host')
        self.power = _bool(self.engine, 'POWER')
        self.running = IOS(self.engine, 'RUNNINGCONFIG', record['config'])
        self.startup = IOS(self.engine, 'STARTUPCONFIG', record['startup'])
        self.ports = {}
        ports = [p for p in self.engine.iter('PORT') if len(p)]
        if self.host:
            counts = Counter()
            for port in ports:
                kind = port.findtext('TYPE', '')
                if kind == 'eBluetooth':
                    continue
                prefix = PORT_TYPE_PREFIX.get(kind.replace('eFiber', 'eCopper'))
                if kind.startswith('eHostWireless'):
                    prefix = 'wireless'
                if prefix:
                    self.ports[prefix + str(counts[prefix])] = port
                    counts[prefix] += 1
        else:
            try:
                table = parse_port_table(node)[0]
            except TopologyError:
                return
            self.ports = {k: ports[p['port_index']] for k, p in table['ports'].items() if 'port_index' in p}

    def terminal(self, scope, field):
        name = norm_port(scope.partition(':')[2])
        if name in ('', 'nic'):
            if len(self.ports) != 1:
                return _unknown('PORT', '缺少可识别的唯一网卡，需明确设备和端口')
            name = next(iter(self.ports))
        port = self.ports.get(name)
        if port is None:
            return _unknown('PORT', '未匹配到题面网卡')
        path = 'PORT/' + name
        if self.power is False or _bool(port, 'POWER') is False:
            return _fact(path + '/POWER', False, status='FAIL', reason='终端或网卡电源关闭')
        if field == 'ipv4':
            if _invalid_fields(port, 'IP', 'SUBNET', 'PORT_DHCP_ENABLE'):
                return _unknown(path, '网卡地址字段重复或结构不明')
            dhcp = _bool(port, 'PORT_DHCP_ENABLE')
            if dhcp is None and port.find('PORT_DHCP_ENABLE') is not None:
                return _unknown(path, '网卡 DHCP 开关值不明')
            return _fact(path, 'dhcp' if dhcp else _ip(port))
        if field == 'default_gateway':
            if _invalid_fields(self.engine, 'GATEWAY') or _invalid_fields(port, 'PORT_GATEWAY'):
                return _unknown(path, '网关字段重复或结构不明')
            gateway = self.engine.findtext('GATEWAY')
            secondary = port.findtext('PORT_GATEWAY')
            if gateway is not None and secondary is not None and gateway != secondary:
                return _fact(path, {'GATEWAY': gateway, 'PORT_GATEWAY': secondary}, status='FAIL',
                             reason='网卡和设备的默认网关不一致')
            return _fact(path + '/PORT_GATEWAY' if secondary is not None else 'GATEWAY', gateway or secondary or None)
        return _unknown(path, '未支持的终端字段')

    def vlan(self, config, scope):
        number = scope.partition(':')[2]
        path = 'VLANS'
        root = self.engine
        if config is self.startup:
            path = 'vlan.dat/FILE_CONTENT/VLANS'
            files = [f for f in root.findall('FILE_MANAGER//FILE') if f.findtext('NAME') == 'vlan.dat']
            if len(files) > 1:
                return _unknown(path, '存在多份 vlan.dat')
            root = files[0].find('FILE_CONTENT') if files else None
        tables = root.findall('VLANS') if root is not None else []
        key = scope, 'vlan'
        if not tables:
            if not config.problem and key in config.values and 'vlan' not in config.uncertain:
                return _fact(config.tag, bool(config.values[key]), lines=[config.positions[key]])
            return _unknown(path, '缺少可核对的 VLAN 表和显式 VLAN 命令')
        ids = [v.get('number') for v in tables[0].findall('VLAN')]
        if (len(tables) != 1 or any(not re.fullmatch('[0-9]{1,4}', v or '') for v in ids)
                or len({int(v) for v in ids}) != len(ids)
                or root.findtext('VLAN_COUNT', str(len(ids))) != str(len(ids))):
            return _unknown(path, 'VLAN 编号重复、缺失或表项数与记录不符')
        found = int(number) in {int(v) for v in ids}
        if key in config.values and bool(config.values[key]) != found:
            return _unknown(path, 'VLAN 表与同阶段的 IOS 命令冲突')
        return _fact(path, found)

    def read(self, config, scope, field, absent):
        if self.host:
            return self.terminal(scope, field)
        if field == 'vlan':
            return self.vlan(config, scope)
        result = config.read(scope, field, absent)
        if config is self.startup or result.get('status'):
            return result
        if self.power is False:
            return _fact('POWER', False, status='FAIL', reason='设备电源关闭')
        if not scope.startswith('interface:'):
            return result
        name = norm_port(scope.partition(':')[2])
        if name.startswith(('vlan', 'loopback', 'port-channel')) or '.' in name:
            return result
        port = self.ports.get(name)
        if port is None:
            if not self.ports:
                return _unknown('PORT', '槽位与物理端口的对应关系不明')
            return _fact('PORT', status='FAIL', reason='未找到对应的物理端口')
        if field == 'enabled' and result['actual'] and _bool(port, 'POWER') is False:
            return _fact('PORT/POWER', False, status='FAIL', reason='物理端口电源关闭')
        if field == 'ipv4' and port.find('IP') is not None and result['actual'] != 'dhcp':
            if _invalid_fields(port, 'IP', 'SUBNET'):
                return _unknown('PORT', '物理口地址字段重复或结构不明')
            result['physical'] = _ip(port)
            if result['physical'] != result['actual']:
                result.update(status='FAIL', reason='物理口地址与运行配置不一致')
        if field in ('speed', 'duplex') and absent:
            tag = 'AUTONEGOTIATEBANDWIDTH' if field == 'speed' else 'AUTONEGOTIATEDUPLEX'
            if _bool(port, tag) is False:
                return _fact('PORT/' + tag, False, status='FAIL', reason='物理端口仍关闭自动协商')
        return result


class Snapshot:
    def __init__(self, snapshot, version):
        self.version = snapshot.findtext('VERSION', version).strip()
        topology = Topology(self.version, parse_devices(snapshot), parse_cables(snapshot), [])
        refs = device_references(topology, [])
        nodes = snapshot.findall('NETWORK/DEVICES/DEVICE')
        self.devices = [Device(node, d) for node, d in zip(nodes, topology.devices)]
        self.links = defaultdict(list)
        self.invalid_refs = False
        for n, (link, cable) in enumerate(zip(snapshot.findall('NETWORK/LINKS/LINK'), topology.cables), 1):
            body = link.find('CABLE')
            if body is None:
                body = link
            fields = [item.tag for item in body if item.tag in ('FROM', 'TO', 'PORT')]
            if fields != ['FROM', 'PORT', 'TO', 'PORT'] or len(link.findall('CABLE')) > 1:
                self.invalid_refs = True
                continue
            ends = []
            for side in ('from', 'to'):
                record = refs.get(cable[side])
                if not record:
                    self.invalid_refs = True
                    break
                device = self.devices[record['index']]
                port = norm_port(cable[side + '_port'])
                if device.host and topology.release < (6, 0) and port in PORT_TYPE_PREFIX.values():
                    port += '0'
                ends.append((device, port))
            if len(ends) == 2:
                enabled = _bool(body, 'FUNCTIONAL') is not False
                for i in (0, 1):
                    self.links[ends[i]].append((n, ends[1-i], enabled))

    def find(self, name):
        matches = [d for d in self.devices if d.name.casefold() == name.casefold()]
        if not matches:
            matches = [d for d in self.devices if
                       (d.running.values.get(('global', 'hostname')) or '').casefold() == name.casefold()]
        return matches

    def sticky_peer(self, device, scope, config, targets):
        """只根据同一接口的最终接线和实接网卡核实归属，不猜学习历史。"""
        if len(targets) != 1:
            return dict(status='UNKNOWN', reason='题面未明确该接口的唯一最终对端')
        target, = targets
        info = dict(peer=target['value'], peer_event=target['event'])
        link = self.connection(device, scope)
        peers = self.find(target['value'])
        if link.get('status') or link['actual'] != target['value'] or len(peers) != 1 or not peers[0].host:
            return dict(info, status='UNKNOWN', reason='实际接线未能确认题面最终对端及其网卡')
        nic = peers[0].ports[link['peer_port']]
        address = _mac(nic.findtext('MACADDRESS'))
        if address is None or _invalid_fields(nic, 'TYPE', 'MACADDRESS'):
            return dict(info, status='UNKNOWN', reason='最终对端网卡类型或 MAC 地址缺失、重复或无效')
        owners = [p for d in self.devices for p in d.engine.iter('PORT') if p.findtext('TYPE') != 'eBluetooth'
                  for field in p.findall('MACADDRESS') if _mac(field.text) == address]
        if owners != [nic]:
            return dict(info, status='UNKNOWN', reason='最终对端的 MAC 地址对应多张网卡')
        entries = config.sticky[scope]
        if address not in entries:
            return dict(info, status='FAIL', reason='已存 Sticky 地址与最终接线对端的网卡不符')
        if len(entries) > 1:
            return dict(info, status='UNKNOWN', reason='除最终对端外还有其他 Sticky 地址，需核对学习范围')
        return info

    def connection(self, device, scope):
        port = norm_port(scope.partition(':')[2])
        links = self.links[device, port]
        if self.invalid_refs:
            return _unknown('LINKS', '存在悬空或不唯一的设备引用')
        if not links:
            return _fact('LINKS', status='FAIL', reason='目标端口没有接线')
        if len(links) > 1 or len(self.links[links[0][1]]) > 1:
            return _fact('LINKS', status='FAIL', reason='同一端口被多条线占用')
        index, (peer, remote), enabled = links[0]
        path = f'LINKS/LINK[{index}]'
        result = _fact(path, peer.name, peer_port=remote)
        for endpoint, name in ((device, port), (peer, remote)):
            if not endpoint.ports:
                return _unknown(path, '接线端点的物理接口未能识别')
            if name not in endpoint.ports:
                return _fact(path, peer.name, status='FAIL', reason='接线引用的物理接口不存在', peer_port=remote)
            if endpoint.power is False or _bool(endpoint.ports[name], 'POWER') is False:
                result.update(status='FAIL', reason='接线端点的设备或网卡电源关闭')
        if not enabled:
            result.update(status='FAIL', reason='线缆 FUNCTIONAL 为关闭状态')
        return result
