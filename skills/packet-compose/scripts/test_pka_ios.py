"""只用合成的公开说明块检查 IOS 事件。"""
import json

from pkt_compose.pka_ios import parse


def _blocks(*lines):
    blocks = []
    for i, line in enumerate(lines, 1):
        kind, text = line if isinstance(line, tuple) else ('pre', line)
        blocks.append(dict(id=f'p1-b{i}', page=1, task='t1', step='t1-s1', kind=kind, text=text))
    return blocks


def _changes(events):
    return [(e['op'], e['scope'], e['field'], e['value']) for e in events if e['op'] != 'navigate']


def test_pka_ios_alias_and_operations(tmp):
    blocks = _blocks('Switch>enable', 'Switch#', 'Switch#delete flash:vlan.dat',
                     'Delete filename [vlan.dat]? [Enter]', 'Switch#erase startup-config',
                     'Switch#show vlan', 'Switch#reload', 'Switch>', 'Switch#configure terminal',
                     'Switch(config)#hostname S1', 'S1(config)#exit', 'Switch#copy run start',
                     'S1#clear mac address-table dynamic', 'S1#write memory')
    events = parse(blocks)
    assert [e['block'] for e in events] == [f'p1-b{i}' for i in (1, 3, 5, 6, 7, 9, 10, 11, 12, 13, 14)]
    assert all(e['device'] == 'S1' and e['scope'] == 'global' for e in events)
    assert [(op, field, value) for op, _, field, value in _changes(events)] == [
        ('reset', 'reset', 'delete flash:vlan.dat'), ('reset', 'reset', 'erase startup-config'),
        ('show', 'show', 'show vlan'), ('reload', 'reload', 'reload'), ('set', 'hostname', 'S1'),
        ('save', 'save', 'copy running-config startup-config'),
        ('clear', 'clear', 'clear mac-address-table dynamic'), ('save', 'save', 'write memory')]


def test_pka_ios_login_and_redaction(tmp):
    events = parse(_blocks('Switch(config)#hostname S1', 'S1(config)#line con 0',
                           'S1(config-line)#password 7 NeverEcho1#', 'S1(config-line)#login',
                           'S1(config-line)#line vty 0 15', 'S1(config-line)#password NeverEcho2',
                           'S1(config-line)#no password', 'S1(config)#enable secret 5 NeverEcho3',
                           'S1(config)#username demo secret NeverEcho4',
                           'S1#show running-config | include NeverEcho5', 'S1#show NeverEcho6',
                           'S1(config)#no enable secret'))
    assert 'NeverEcho' not in json.dumps(events)
    assert all(set(e) == {'block', 'op', 'device', 'scope', 'field', 'value'} for e in events)
    assert _changes(events)[1:7] == [
        ('set', 'line:console 0', 'password', {'source_block': 'p1-b3', 'sensitive': True}),
        ('set', 'line:console 0', 'login', True),
        ('set', 'line:vty 0 15', 'password', {'source_block': 'p1-b6', 'sensitive': True}),
        ('remove', 'line:vty 0 15', 'password', None),
        ('set', 'global', 'enable_secret', {'source_block': 'p1-b8', 'sensitive': True}),
        ('unknown', 'global', 'unknown', None)]
    assert _changes(events)[-1] == ('remove', 'global', 'enable_secret', None)


def test_pka_ios_vlan_svi_and_access(tmp):
    events = parse(_blocks('S1(config)#vlan 99', 'S1(config-vlan)#exit',
                           'S1(config)#interface vlan99', 'S1(config-if)#ip address 192.0.2.11 255.255.255.0',
                           'S1(config-if)#shutdown', 'S1(config-if)#no shut', 'S1(config-if)#no ip address',
                           'S1(config)#int F0/1', 'S1(config-if)#switchport access vlan 99',
                           'S1(config-if)#no switchport access vlan', 'S1(config)#ip default-gateway 192.0.2.1',
                           'S1(config)#no vlan 99'))
    assert _changes(events) == [
        ('set', 'vlan:99', 'vlan', True), ('set', 'interface:Vlan99', 'ipv4', '192.0.2.11/24'),
        ('set', 'interface:Vlan99', 'enabled', False), ('set', 'interface:Vlan99', 'enabled', True),
        ('remove', 'interface:Vlan99', 'ipv4', None), ('set', 'interface:FastEthernet0/1', 'access_vlan', 99),
        ('remove', 'interface:FastEthernet0/1', 'access_vlan', None),
        ('set', 'global', 'default_gateway', '192.0.2.1'), ('remove', 'vlan:99', 'vlan', None)]


def test_pka_ios_port_history_and_save(tmp):
    blocks = _blocks('S1(config)#interface FastEthernet 0/18', 'S1(config-if)#speed 100',
                     'S1(config-if)#duplex full', 'S1(config-if)#no speed', 'S1(config-if)#no duplex full',
                     'S1#copy running-config startup-config', 'S1(config-if)#switchport mode access',
                     'S1(config-if)#switchport port-security', 'S1(config-if)#switchport port-security maximum 2',
                     'S1(config-if)#switchport port-security mac-address sticky',
                     'S1(config-if)#switchport port-security violation shutdown', 'S1(config-if)#exit',
                     'S1#show running-config', ('heading', '步骤 2　修改最大值'),
                     'S1(config-if)#switchport port-security maximum 1',
                     'S1(config-if)#no switchport port-security maximum')
    for block in blocks[-3:]:
        block['step'] = 't1-s2'
    events = parse(blocks, device='S1')
    assert [(op, field, value) for op, _, field, value in _changes(events)] == [
        ('set', 'speed', 100), ('set', 'duplex', 'full'), ('remove', 'speed', None), ('remove', 'duplex', None),
        ('save', 'save', 'copy running-config startup-config'), ('set', 'mode', 'access'),
        ('set', 'port_security', True), ('set', 'port_security.maximum', 2),
        ('set', 'port_security.sticky', True), ('set', 'port_security.violation', 'shutdown'),
        ('show', 'show', 'show running-config'), ('set', 'port_security.maximum', 1),
        ('remove', 'port_security.maximum', None)]
    assert all(e['scope'] == 'interface:FastEthernet0/18' for e in events if e['op'] in ('set', 'remove'))


def test_pka_ios_static_mac_and_remove(tmp):
    events = parse(_blocks('S1(config)#mac-address-table static 00AA.BBcc.0123 vlan 99 interface fa0/18',
                           'S1(config)#no mac address-table static 00:aa:bb:cc:01:23 vlan 99 interface FastEthernet 0/18',
                           'S1(config)#mac-address-table static bad vlan 99 interface fa0/2'))
    key = 'vlan:99', 'static_mac.00aa.bbcc.0123', 'FastEthernet0/18'
    assert _changes(events) == [('set', *key), ('remove', *key), ('unknown', 'global', 'unknown', None)]


def test_pka_ios_code_and_transcript_boundaries(tmp):
    blocks = _blocks(('paragraph', '使用 show running-config 命令。'), ('row', 'S1 | Vlan99 | 192.0.2.11'),
                     ('item', 'For example, S1(config)#hostname Example'), 'S1#show running-config',
                     'Building configuration...', 'hostname Example', 'interface FastEthernet0/5',
                     ' shutdown', 'end', 'S1#', 'S1(config-if)#switchport port-security ?',
                     'maximum Maximum secure addresses', 'shutdown', '<cr>', ('heading', '配置接口'),
                     'interface Gi0/0/2', 'ip address 198.51.100.2/28', 'no shutdown', '!',
                     ('paragraph', 'S1（config-if）＃ duplex HALF'), 'S1(config-if)#switchport ？',
                     'S1#show interface fa0/1', 'Full-duplex, 100Mb/s', 'VLAN Name Status Ports')
    events = parse(blocks, device='S1')
    assert [e['block'] for e in events] == [f'p1-b{i}' for i in (4, 16, 17, 18, 20, 22)]
    assert _changes(events)[1:4] == [('set', 'interface:GigabitEthernet0/0/2', 'ipv4', '198.51.100.2/28'),
                                    ('set', 'interface:GigabitEthernet0/0/2', 'enabled', True),
                                    ('set', 'interface:GigabitEthernet0/0/2', 'duplex', 'half')]


def test_pka_ios_ambiguous_scope_and_distinct_devices(tmp):
    events = parse(_blocks('S1(config)#int fa0/1', 'S2(config-if)#shutdown', 'S2(config)#int gi0/2',
                           'S1#show interface gi0/2', 'S1(config-if)#no shut', 'S2(config-if)#speed 1000',
                           'S1(config)#interface range fa0/2 - 8', 'S1(config-if)#speed 10',
                           'S2(config-if)#ip address 192.0.2.1 255.0.255.0', 'S2#reload',
                           'S2(config-if)#speed 10', 'S2(config-line)#password NeverEcho'), device='S1')
    assert [(e['device'], e['scope']) for e in events if e['op'] == 'set'] == [
        ('S1', 'interface:FastEthernet0/1'), ('S2', 'interface:GigabitEthernet0/2')]
    assert [e['block'] for e in events if e['op'] == 'unknown'] == [f'p1-b{i}' for i in (2, 7, 8, 9, 11, 12)]
    assert 'NeverEcho' not in json.dumps(events)


def test_pka_ios_conflicting_default_names(tmp):
    events = parse(_blocks('Switch(config)#hostname S1', 'S1(config)#int fa0/1',
                           'Switch(config)#hostname S2', 'S2(config)#int fa0/2',
                           'Switch(config-if)#shutdown', 'S1(config-if)#no shut',
                           'S2(config-if)#shut'), device='S1')
    assert [e['op'] for e in events] == ['unknown', 'navigate', 'unknown', 'navigate', 'unknown', 'set', 'set']
    assert [(e['device'], e['scope'], e['value']) for e in events[-2:]] == [
        ('S1', 'interface:FastEthernet0/1', True), ('S2', 'interface:FastEthernet0/2', False)]
    assert [e['op'] for e in parse(_blocks('show run', 'hostname BadExample', 'end'))] == ['unknown']


def test_pka_ios_unprompted_code_and_toggles(tmp):
    blocks = _blocks(('paragraph', 'PC1->Desktop'), '# example', 'show running-config',
                     'interface Fa0/9', 'shutdown', 'interface Gi0/1', 'switchport port-security',
                     'no switchport port-security mac-address sticky', 'no switchport port-security', '!',
                     'enable password 7 NeverEcho', '(config)#line console 0', '(config-line)#no login')
    for block in blocks[5:]:
        block['step'] = 't1-s2'
    events = parse(blocks, device='Edge-1')
    assert all(e['device'] == 'Edge-1' for e in events)
    assert _changes(events) == [
        ('show', 'global', 'show', 'show running-config'),
        ('set', 'interface:GigabitEthernet0/1', 'port_security', True),
        ('set', 'interface:GigabitEthernet0/1', 'port_security.sticky', False),
        ('set', 'interface:GigabitEthernet0/1', 'port_security', False),
        ('set', 'global', 'password', {'source_block': 'p1-b11', 'sensitive': True}),
        ('set', 'line:console 0', 'login', False)]
