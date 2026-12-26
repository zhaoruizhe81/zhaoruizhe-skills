"""Targeted P4 tests. Run from the project root with python3 -B scripts/test_simulation.py."""
from __future__ import annotations

import json
from pathlib import Path

from pkt_compose.simulation import matrix, simulate


def _lab(devices, *edges):
    links = [{'id': f'L{i}', 'a': a, 'b': b, 'type': 'straight'}
             for i, (a, b) in enumerate(edges, 1)]
    return {'schema': 1, 'id': 'path', 'target': '9.0.1', 'devices': devices, 'links': links}


def _pc(name, address, gateway=None):
    return dict(id=name, model='PC-PT', kind='Pc', ip=address, gateway=gateway, ports=['FastEthernet0'])


def _ios(name, *lines, kind='Router'):
    return {'id': name, 'kind': kind, 'ios': ['hostname ' + name, '!', *lines, 'end']}


def _flow(plan, status='ALLOW', src='A', dst='B', protocol='icmp', **kwargs):
    result = simulate(plan, dict(id='test', src=src, dst=dst, protocol=protocol, **kwargs))
    assert result['status'] == status, result
    assert result['reason'] and result['trace'] and result['evidence'], result
    if status == 'ALLOW':
        assert result['trace'][-1]['stage'] == 'deliver' and result['trace'][-1]['direction'] == 'return'
    else:
        assert result['fix'] and result['device'] and result['port'], result
        assert result['trace'][-1]['evidence'] == result['evidence']
    assert json.loads(json.dumps(result)) == result
    return result


def _access():
    switch = _ios('S', 'interface FastEthernet0/1', ' switchport mode access', ' switchport access vlan 10',
                  'interface FastEthernet0/2', ' switchport mode access', ' switchport access vlan 10',
                  'interface FastEthernet0/3', ' shutdown', ' ip policy route-map UNRELATED', kind='Switch')
    return _lab([_pc('A', '10.1.0.2/24'), _pc('B', '10.1.0.3/24'), switch],
                ('A:FastEthernet0', 'S:FastEthernet0/1'), ('S:FastEthernet0/2', 'B:FastEthernet0'))


def _routers(left=(), right=()):
    r1 = _ios('R1', 'interface FastEthernet0/0', ' ip address 10.1.0.1 255.255.255.0',
              'interface FastEthernet0/1', ' ip address 10.3.0.1 255.255.255.252', '!', *left)
    r2 = _ios('R2', 'interface FastEthernet0/0', ' ip address 10.2.0.1 255.255.255.0',
              'interface FastEthernet0/1', ' ip address 10.3.0.2 255.255.255.252', '!', *right)
    return _lab([_pc('A', '10.1.0.2/24', '10.1.0.1'), _pc('B', '10.2.0.2/24', '10.2.0.1'), r1, r2],
                ('A:FastEthernet0', 'R1:FastEthernet0/0'), ('R1:FastEthernet0/1', 'R2:FastEthernet0/1'),
                ('R2:FastEthernet0/0', 'B:FastEthernet0'))


def _edge(*commands):
    router = _ios('R', 'interface FastEthernet0/0', ' ip address 10.1.0.1 255.255.255.0', ' ip nat inside',
                  'interface FastEthernet0/1', ' ip address 192.0.2.1 255.255.255.0', ' ip nat outside', '!', *commands)
    return _lab([_pc('A', '10.1.0.2/24', '10.1.0.1'), _pc('B', '192.0.2.2/24'), router],
                ('A:FastEthernet0', 'R:FastEthernet0/0'), ('R:FastEthernet0/1', 'B:FastEthernet0'))


def test_sim_access_vlan_fault_and_expect_independence(tmp):
    plan = _access()
    switch = plan['devices'][2]
    switch['interfaces'] = {'FastEthernet0/2': {'access': 44}}
    switch['startup'] = ['interface FastEthernet0/2', ' shutdown']
    snapshot = json.dumps(plan)
    assert _flow(plan, expect='deny') == _flow(plan, expect='allow')
    assert json.dumps(plan) == snapshot
    switch['ios'][7] = ' switchport access vlan 20'
    r = _flow(plan, 'DENY')
    assert (r['code'], r['device'], r['port']) == ('vlan', 'S', 'FastEthernet0/2')
    assert 'VLAN 10' in r['evidence'] and 'vlan 20' in r['evidence']
    switch['ios'][7] = ' switchport access vlan 10'
    _flow(plan)


def test_sim_native_vlan_table_scoped_to_forwarding(tmp):
    plan = _access()
    switch = plan['devices'][2]
    switch['ios'][:0] = ['vlan 10', ' name Staff', '!', 'vlan 20', ' name Guest', '!']
    _flow(plan)  # An ordinary expanded plan has no native VLAN database.
    table = {'10': 'Staff', '20': 'Guest'}
    plan['source'] = {'devices': {'S': {'vlan_table': table}}}
    _flow(plan)
    del table['20']
    _flow(plan)
    del table['10']
    r = _flow(plan, 'DENY')
    assert (r['code'], r['device'], r['port']) == ('vlan', 'S', 'FastEthernet0/1')
    assert 'VLAN 10' in r['evidence'] and 'vlan_table' in r['evidence']
    table['10'] = 'Renamed'
    _flow(plan)
    switch['ios'] = ['interface fa0/1', ' switchport mode access', 'interface fa0/2',
                     ' switchport mode access', '!']
    table.clear()
    _flow(plan)  # VLAN 1 is implicit unless explicitly disabled.
    switch['ios'].extend(['vlan 1', ' shutdown', '!'])
    assert 'VLAN 1 已停用' in _flow(plan, 'DENY')['evidence']
    switch['ios'][-2] = ' no shutdown'
    _flow(plan)


def test_sim_native_unconfirmed_ports(tmp):
    from pkt_compose.plan import expand, read_json
    root = Path(__file__).resolve().parents[1]
    plan = expand(read_json(root / 'examples/basic-lan/plan.json'))
    devices = {d['id']: d for d in plan['devices']}
    devices['Client'].update(lease='192.168.47.137/24', gateway='192.168.47.1')
    plan['source'] = {'devices': {'SW1': {'unconfirmed_ports': ['Fa0/99']}}}
    _flow(plan, src='Client', dst='Peer')
    link = next(l for l in plan['links'] if l['id'] == 'peer')
    link['a'] = 'SW1:FastEthernet0/99'
    r = _flow(plan, 'UNKNOWN', src='Client', dst='Peer')
    assert (r['code'], r['device'], r['port']) == ('unconfirmed-port', 'SW1', 'FastEthernet0/99')
    assert 'unconfirmed_ports' in r['evidence'] and 'FastEthernet0/99' in r['evidence']
    # Older imports also included cable-only names in device.ports.
    devices['SW1']['ports'].append('FastEthernet0/99')
    assert all(row['code'] == 'unconfirmed-port' for row in matrix(plan))
    _flow(plan, src='Client', dst='192.168.47.1')
    link['a'] = 'SW1:FastEthernet0/3'
    _flow(plan, src='Client', dst='Peer')


def test_sim_physical_and_first_fault(tmp):
    plan = _access()
    plan['links'][0]['down'] = True
    plan['devices'][2]['ios'][7] = ' shutdown'
    assert _flow(plan, 'DENY')['code'] == 'link-down'
    plan['links'][0]['down'] = False
    assert _flow(plan, 'DENY')['code'] == 'shutdown'
    plan['devices'][2]['ios'][7] = ' no shutdown'
    plan['devices'][2]['ios'].insert(8, ' switchport access vlan 10')
    plan['devices'][1]['power'] = False
    assert _flow(plan, 'DENY')['code'] == 'power'
    plan['devices'][1]['power'] = True
    plan['source'] = {'devices': {'B': {'ports': [{'name': 'FastEthernet0', 'power': 'false'}]}}}
    assert _flow(plan, 'DENY')['code'] == 'port-power'
    plan['source']['devices']['B']['ports'][0]['power'] = 'true'
    _flow(plan)
    plan['devices'][1]['ports'] = ['GigabitEthernet0']
    assert _flow(plan, 'DENY')['code'] == 'no-port'


def test_sim_dhcp_observation_and_matrix(tmp):
    from pkt_compose.plan import expand, read_json
    root = Path(__file__).resolve().parents[1]
    plan = expand(read_json(root / 'examples/basic-lan/plan.json'))
    assert [simulate(plan, f)['status'] for f in plan['flows']] == ['UNKNOWN', 'UNKNOWN']
    rows = matrix(plan)
    assert [(r['src'], r['dst'], r['status']) for r in rows] == [
        ('Client', 'Peer', 'UNKNOWN'), ('Peer', 'Client', 'UNKNOWN')]
    client = next(d for d in plan['devices'] if d['id'] == 'Client')
    client.update(lease='192.168.47.137/24', gateway='192.168.47.1')
    for f in plan['flows']:
        r = simulate(plan, f)
        assert r['status'] == 'ALLOW' and '192.168.47.137' in r['trace'][0]['evidence'], r
    assert [r['status'] for r in matrix(plan)] == ['ALLOW', 'ALLOW']
    client['lease'] = '192.168.47.12/24'
    assert all(r['status'] == 'UNKNOWN' and '冲突' in r['evidence'] for r in matrix(plan))
    client['lease'] = '192.168.47.100'
    try:
        matrix(plan)
    except ValueError as exc:
        assert '.lease' in str(exc)
    else:
        raise AssertionError('缺失租约前缀长度')


def test_sim_return_route_and_longest_prefix(tmp):
    specific = 'ip route 10.2.0.0 255.255.255.0 10.3.0.2'
    plan = _routers(['ip route 0.0.0.0 0.0.0.0 Null0', specific])
    r = _flow(plan, 'DENY')
    assert (r['code'], r['direction'], r['device'], r['port']) == ('no-route', 'return', 'R2', 'FastEthernet0/0')
    assert '10.1.0.2' in r['evidence'] and '回程' in r['reason']
    plan['devices'][3]['ios'].insert(-1, 'ip route 10.1.0.0 255.255.255.0 10.3.0.1')
    assert any(specific in s['evidence'] for s in _flow(plan)['trace'])
    plan['devices'][2]['ios'].remove(specific)
    assert _flow(plan, 'DENY')['code'] == 'null-route'


def test_sim_recursive_routes_and_ambiguity(tmp):
    plan = _routers(['ip route 10.2.0.0 255.255.255.0 192.0.2.1',
                     'ip route 192.0.2.1 255.255.255.255 10.3.0.2'],
                    ['ip route 0.0.0.0 0.0.0.0 10.3.0.1'])
    _flow(plan)
    ios = plan['devices'][2]['ios']
    ios[-2] = 'ip route 192.0.2.1 255.255.255.255 10.2.0.2'
    assert _flow(plan, 'DENY')['code'] == 'route-loop'
    ios[-3:] = ['ip route 10.2.0.0 255.255.255.0 10.3.0.2',
                'ip route 10.2.0.0 255.255.255.0 10.1.0.4', 'end']
    assert '多条' in _flow(plan, 'UNKNOWN')['evidence']
    ios[-2] += ' 200'
    _flow(plan)


def test_sim_redundant_switch_paths(tmp):
    def switch(name):
        return _ios(name, 'interface fa0/1', ' switchport access vlan 10',
                    'interface fa0/2', ' switchport mode trunk', 'interface fa0/3',
                    ' switchport mode trunk', kind='Switch')
    plan = _lab([_pc('A', '10.1.0.2/24'), _pc('B', '10.1.0.3/24'), switch('S1'), switch('S2')],
                ('A:FastEthernet0', 'S1:FastEthernet0/1'), ('S1:FastEthernet0/2', 'S2:FastEthernet0/2'),
                ('S1:FastEthernet0/3', 'S2:FastEthernet0/3'), ('S2:FastEthernet0/1', 'B:FastEthernet0'))
    assert 'STP' in _flow(plan, 'UNKNOWN')['evidence']
    plan['links'][1]['down'] = True
    _flow(plan)
    plan['links'][2]['down'] = True
    assert _flow(plan, 'DENY')['code'] == 'link-down'


def test_sim_acl_first_match_direction_and_protocol(tmp):
    plan = _routers(['ip route 10.2.0.0 255.255.255.0 10.3.0.2', 'ip access-list extended USERS',
                     ' 20 permit tcp host 10.1.0.2 host 10.2.0.2 eq www',
                     ' 10 deny tcp 10.1.0.0 0.0.0.255 any eq 80', ' 30 permit ip any any', '!',
                     'interface fa0/0', ' ip access-group USERS in'],
                    ['ip route 10.1.0.0 255.255.255.0 10.3.0.1'])
    r = _flow(plan, 'DENY', protocol='http')
    assert (r['code'], r['device'], r['port']) == ('acl', 'R1', 'FastEthernet0/0')
    assert 'in ACL' in r['evidence'] and '10 deny tcp' in r['evidence']
    _flow(plan, protocol='tcp', port=443)
    _flow(plan, protocol='udp', port=80)
    _flow(plan, 'UNKNOWN', protocol='tcp')
    ios = plan['devices'][2]['ios']
    # On B's request the return destination is an unobserved client port.
    assert [row['status'] for row in matrix(plan, 'http')] == ['DENY', 'UNKNOWN']
    ios.insert(ios.index('ip access-list extended USERS') + 1, ' 1 permit tcp any any established')
    assert [row['status'] for row in matrix(plan, 'http')] == ['DENY', 'ALLOW']
    i = ios.index(' 20 permit tcp host 10.1.0.2 host 10.2.0.2 eq www')
    ios[i] = ios[i].replace('20 permit', '5 permit')
    _flow(plan, protocol='http')
    ios[-2:-1] = [' ip access-group 101 out', '!', 'access-list 101 deny tcp host 10.2.0.2 eq 80 any established']
    r = _flow(plan, 'DENY', protocol='http')
    assert r['direction'] == 'return' and 'out ACL' in r['evidence'] and 'established' in r['evidence']
    assert '隐式' in _flow(plan, 'DENY', protocol='dns')['evidence']


def test_sim_unknown_ios_scope(tmp):
    plan = _access()
    ios = plan['devices'][2]['ios']
    _flow(plan)
    ios.insert(5, ' ip policy route-map PBR')
    r = _flow(plan, 'UNKNOWN')
    assert 'ip policy route-map pbr' in r['evidence'] and r['port'] == 'FastEthernet0/1'
    ios.pop(5)
    ios.extend(['!', 'unsupported forwarding command'])
    assert 'unsupported forwarding command' in _flow(plan, 'UNKNOWN')['evidence']
    ios.pop()
    _flow(plan)


def test_sim_dot1q_trunk_and_subinterface(tmp):
    plan = _access()
    a, b, sw = plan['devices']
    a['gateway'] = '10.1.0.1'
    b.update(ip='10.2.0.2/24', gateway='10.2.0.1')
    sw['ios'][7:] = [' switchport access vlan 20', 'interface FastEthernet0/3',
                     ' switchport mode trunk', ' switchport trunk allowed vlan 10,20', 'end']
    plan['devices'].append(_ios('R', 'interface FastEthernet0/0', ' no ip address', ' no shutdown',
                                'interface FastEthernet0/0.10', ' encapsulation dot1Q 10',
                                ' ip address 10.1.0.1 255.255.255.0',
                                'interface FastEthernet0/0.20', ' encapsulation dot1Q 20',
                                ' ip address 10.2.0.1 255.255.255.0'))
    plan['links'].append(dict(id='T', a='S:FastEthernet0/3', b='R:FastEthernet0/0'))
    assert any('dot1Q 20' in s['evidence'] for s in _flow(plan)['trace'])
    sw['ios'][-2] = ' switchport trunk allowed vlan 10'
    r = _flow(plan, 'DENY')
    assert r['device'] == 'S' and 'VLAN 20' in r['evidence'] and r['port'] == 'FastEthernet0/3'
    sw['ios'].insert(-1, ' switchport trunk allowed vlan add 20')
    _flow(plan)
    plan['devices'][-1]['ios'][4] = ' shutdown'
    assert _flow(plan, 'DENY')['code'] == 'shutdown'


def test_sim_svi_and_switch_trunks(tmp):
    plan = _access()
    a, b, sw = plan['devices']
    a['gateway'] = '10.1.0.1'
    b.update(ip='10.2.0.2/24', gateway='10.2.0.1')
    sw['ios'][7:] = [' switchport access vlan 20', 'interface FastEthernet0/3', ' switchport mode trunk',
                     ' switchport trunk native vlan 10', ' switchport trunk allowed vlan 10-20', 'end']
    core = _ios('Core', 'ip routing', 'interface GigabitEthernet0/1', ' switchport mode trunk',
                ' switchport trunk native vlan 10', ' switchport trunk allowed vlan 10,20',
                'interface Vlan10', ' ip address 10.1.0.1 255.255.255.0',
                'interface Vlan20', ' ip address 10.2.0.1 255.255.255.0', kind='MultilayerSwitch')
    plan['devices'].append(core)
    plan['links'].append(dict(id='T', a='S:FastEthernet0/3', b='Core:GigabitEthernet0/1'))
    assert any(s['port'] == 'Vlan20' and s['stage'] == 'route' for s in _flow(plan)['trace'])
    plan['source'] = {'devices': {'Core': {'vlan_table': {'10': 'Office'}}}}
    r = _flow(plan, 'DENY')
    assert r['device'] == 'Core' and r['port'] == 'Vlan20' and 'VLAN 20' in r['evidence']
    plan['source']['devices']['Core']['vlan_table']['20'] = 'Lab'
    _flow(plan)
    core['ios'][2] = 'no ip routing'
    assert _flow(plan, 'DENY')['code'] == 'forwarding'
    core['ios'][2] = 'ip routing'
    core['ios'][5] = ' switchport trunk native vlan 1'
    assert _flow(plan, 'DENY')['code'] == 'vlan'


def test_sim_nat_overload_static_and_forward(tmp):
    # Without translation B has no gateway for replies to A.
    r = _flow(_edge(), 'DENY')
    assert r['code'] == 'gateway' and r['direction'] == 'return'
    plan = _edge('access-list 1 permit 10.1.0.0 0.0.0.255',
                 'ip nat inside source list 1 interface FastEthernet0/1 overload',
                 'access-list 101 permit tcp host 192.0.2.1 any eq 80',
                 'interface FastEthernet0/1', ' ip access-group 101 out')
    r = _flow(plan, protocol='http')
    assert [s['direction'] for s in r['trace'] if s['stage'] == 'nat'] == ['forward', 'return']
    _flow(plan, 'DENY', protocol='dns')
    plan = _edge('ip nat inside source static 10.1.0.2 192.0.2.9')
    _flow(plan)
    _flow(plan, src='B', dst='192.0.2.9')
    plan = _edge('ip nat inside source static tcp 10.1.0.2 80 192.0.2.9 8080',
                 'access-list 110 permit tcp any host 192.0.2.9 eq 8080',
                 'access-list 111 permit tcp any host 10.1.0.2 eq www',
                 'interface fa0/1', ' ip access-group 110 in', 'interface fa0/0', ' ip access-group 111 out')
    r = _flow(plan, src='B', dst='192.0.2.9', protocol='tcp', port=8080)
    assert [s['stage'] for s in r['trace'] if s['stage'] in ('acl', 'nat')] == ['acl', 'nat', 'acl', 'nat']
    assert _flow(plan, 'DENY', src='B', dst='192.0.2.9', protocol='tcp', port=80)['code'] == 'acl'
    plan['devices'][2]['ios'].remove(' ip access-group 110 in')
    assert _flow(plan, 'DENY', src='B', dst='192.0.2.9', protocol='udp', port=8080)['code'] == 'nat-miss'


def test_sim_ospf_duplicate_router_id(tmp):
    network = ' network 10.0.0.0 0.255.255.255 area 0'
    plan = _routers(['router ospf 2', ' router-id 1.1.1.1', network],
                    ['router ospf 9', ' router-id 2.2.2.2', ' log-adjacency-changes', network])
    _flow(plan)
    right = plan['devices'][3]['ios']
    index = right.index(' router-id 2.2.2.2')
    right[index] = '  Router-ID   1.1.1.1'
    r = _flow(plan, 'DENY')
    assert (r['code'], r['device'], r['port']) == ('ospf-router-id', 'R1', 'FastEthernet0/1')
    assert all(text in r['evidence'] for text in ('R1', 'R2', 'router-id 1.1.1.1'))
    assert [row['device'] for row in matrix(plan)] == ['R1', 'R2']
    _flow(plan, src='R1', dst='10.3.0.2')  # Directly connected even without OSPF.
    plan['links'][1]['down'] = True
    assert _flow(plan, 'DENY')['code'] == 'link-down'
    plan['links'][1]['down'] = False
    right[index] = ' router-id 2.2.2.2'
    _flow(plan)


def test_sim_dynamic_routing_and_neighbor_constraints(tmp):
    for proto, commands in [('ospf', ['router ospf 2', ' network 10.0.0.0 0.255.255.255 area 0']),
                            ('eigrp', ['router eigrp 10', ' network 10.0.0.0 0.255.255.255', ' no auto-summary']),
                            ('rip', ['router rip', ' version 2', ' network 10.0.0.0', ' no auto-summary'])]:
        plan = _routers(commands, commands)
        right = plan['devices'][3]['ios']
        if proto == 'ospf':
            right[right.index('router ospf 2')] = 'router ospf 9'
        right.insert(-1, ' passive-interface FastEthernet0/0')
        r = _flow(plan)
        assert sum(proto.upper() in s['evidence'] for s in r['trace']) == 2
        right[-2] = ' passive-interface FastEthernet0/1'
        assert _flow(plan, 'DENY')['code'] == 'no-route'
        right.pop(-2)
        plan['links'][1]['down'] = True
        assert _flow(plan, 'DENY')['code'] == 'link-down'
        # The failed IGP neighbor advertises no 203.0.113.0/24 route.
        assert _flow(plan, 'DENY', dst='203.0.113.1')['code'] == 'no-route'
        plan['links'][1]['down'] = False
        if proto == 'eigrp':
            right[right.index('router eigrp 10')] = 'router eigrp 11'
            _flow(plan, 'DENY')
        elif proto == 'ospf':
            right[-2] = ' network 10.0.0.0 0.255.255.255 area 1'
            _flow(plan, 'DENY')
        else:
            right[right.index(' version 2')] = ' version 1'
            _flow(plan, 'UNKNOWN')


def test_sim_ipv6_routes_acl_and_matrix(tmp):
    plan = _routers(['ipv6 unicast-routing', 'interface fa0/0', ' ipv6 address 2001:db8:1::1/64',
                     ' ipv6 address fe80::1 link-local', 'interface fa0/1', ' ipv6 address 2001:db8:3::1/64',
                     'ipv6 route 2001:db8:2::/64 2001:db8:3::2'],
                    ['ipv6 unicast-routing', 'interface fa0/0', ' ipv6 address 2001:db8:2::1/64',
                     'interface fa0/1', ' ipv6 address 2001:db8:3::2/64',
                     'ipv6 route 2001:db8:1::/64 2001:db8:3::1'])
    plan['devices'][0].update(ipv6='2001:db8:1::2/64', gateway6='fe80::1')
    plan['devices'][1].update(ipv6='2001:db8:2::2/64', gateway6='2001:db8:2::1')
    _flow(plan, protocol='icmp6')
    assert [r['status'] for r in matrix(plan, family=6)] == ['ALLOW', 'ALLOW']
    plan['devices'][2]['ios'][-1:] = ['ipv6 access-list V6', ' deny icmp any any echo-request',
                                     ' permit ipv6 any any', '!', 'interface fa0/0', ' ipv6 traffic-filter V6 in', 'end']
    assert [r['status'] for r in matrix(plan, 'icmp6', 6)] == ['DENY', 'ALLOW']
    _flow(plan, protocol='http', family=6)
    plan['devices'][2]['ios'].remove('ipv6 unicast-routing')
    assert _flow(plan, 'DENY', protocol='http', family=6)['code'] == 'forwarding'


def test_sim_serial_clock_encapsulation_and_ethernet(tmp):
    left = _ios('A', 'interface Serial0/0/0', ' ip address 10.0.0.1 255.255.255.252',
                ' encapsulation ppp', ' clock rate 64000')
    right = _ios('B', 'interface Serial0/0/0', ' ip address 10.0.0.2 255.255.255.252', ' encapsulation ppp')
    plan = _lab([left, right], ('A:Serial0/0/0', 'B:Serial0/0/0'))
    plan['links'][0].update(type='serial', dce='A')
    _flow(plan)
    left['ios'].remove(' clock rate 64000')
    _flow(plan, 'UNKNOWN')
    right['ios'].remove(' encapsulation ppp')
    assert _flow(plan, 'DENY')['code'] == 'serial'
    plan = _lab([_pc('A', '10.0.0.2/24'), _ios('B', 'interface Ethernet0/0/0',
                                               ' ip address 10.0.0.1 255.255.255.0')],
                ('A:FastEthernet0', 'B:Ethernet0/0/0'))
    assert _flow(plan, 'DENY')['code'] == 'mdix-straight'
    plan['links'][0]['type'] = 'cross'
    _flow(plan)


def test_sim_services_and_unknown_runtime(tmp):
    plan = _access()
    b = plan['devices'][1]
    b['services'] = {'http': {'enabled': False}, 'ftp': {'enabled': True}, 'dns': {'enabled': True}}
    assert _flow(plan, 'DENY', protocol='http')['code'] == 'service'
    assert _flow(plan, protocol='dns')['dst_port'] == 53
    assert _flow(plan, protocol='ftp')['dst_port'] == 21
    _flow(plan, 'UNKNOWN', protocol='ftp', port=2121)
    plan['source'] = {'devices': {'B': {'service_error': '缺少原生状态'}}}
    _flow(plan, 'UNKNOWN', protocol='dns')
    _flow(plan, protocol='tcp', port=80)
    plan['links'].pop()
    b.update(wireless={'ssid': 'Room'}, ports=['Wireless0'])
    _flow(plan, 'UNKNOWN')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('测试须启用 assert')
    tests = sorted((k, v) for k, v in globals().items() if k.startswith('test_'))
    for name, test in tests:
        test('')
        print('ok', name)
    print(f'{len(tests)} tests passed')
