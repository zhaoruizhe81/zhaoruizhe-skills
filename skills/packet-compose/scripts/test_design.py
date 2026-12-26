"""Targeted in-memory regression cases for P1 IOS and P3 planning."""
from copy import deepcopy
import json
from pathlib import Path

from pkt_compose.design import IOS_KEYS, compile_ios, design
from pkt_compose.plan import expand, read_json
from pkt_compose.simulation import simulate
from pkt_lint import parse_interfaces


def _example(name):
    return read_json(Path(__file__).resolve().parents[1] / 'examples' / name / 'plan.json')


def _devices(plan):
    return {d['id']: d for d in plan['devices']}


def _run(plan, name, status):
    flow = next(f for f in plan['flows'] if f['id'] == name)
    result = simulate(plan, flow)
    assert result['status'] == status, (name, result)
    return result


def _invalid(fn, path, *args):
    try:
        fn(*args)
    except ValueError as exc:
        assert path in str(exc), (path, exc)
    else:
        raise AssertionError(f'accepted invalid {path}')


def _router(**values):
    return dict(id='R1', kind='Router', model='2811',
                ports=['FastEthernet0/0', 'FastEthernet0/1', 'Serial0/0/0', 'Serial0/0/1'], **values)


def _high(*depts):
    return {'id': 'high', 'schema': 1, 'target': '8.2.0', 'design': {
        'sites': [{'id': 'HQ', 'network': '10.0.0.0/16', 'departments': list(depts)}]}}


def test_basic_structured_ios_and_idle_router_ports(tmp):
    assert isinstance(IOS_KEYS, set) and {'interfaces', 'dhcp', 'extra_ios'} <= IOS_KEYS
    lab = expand(_example('basic-lan'))
    r, sw = lab['devices'][:2]
    assert r['ios'][0] == 'hostname R1' and r['ios'][-1] == 'end'
    assert r['startup'] == r['ios'] and sw['startup'] == sw['ios']
    assert 'ip dhcp excluded-address 192.168.47.1 192.168.47.99' in r['ios']
    i = r['ios'].index('ip dhcp pool CLIENTS')
    assert r['ios'][i+1:i+4] == [' network 192.168.47.0 255.255.255.0', ' default-router 192.168.47.1', '!']
    ports = parse_interfaces(r['ios'])
    assert ports['fastethernet0/0']['ip'] == '192.168.47.1'
    assert not ports['fastethernet0/0']['shutdown']
    idle = ports['fastethernet0/1']
    assert idle['ip'] is None and idle['ip_explicit'] and idle['shutdown']
    assert sw['ios'].count(' spanning-tree portfast') == 3
    assert sw['ios'].count(' switchport mode access') == 3
    assert sw['ios'].count(' switchport access vlan 1') == 3
    assert not any(line.lstrip().startswith(('speed ', 'duplex ')) for line in sw['ios'] + r['ios'])
    r = _router(interfaces={'FastEthernet0/0.55': {'dot1q': 55, 'ip': '10.5.5.1/24'}})
    old = deepcopy(r)
    ports = parse_interfaces(compile_ios(r, ['Serial0/0/0']))
    assert r == old
    assert not ports['fastethernet0/0']['shutdown'] and not ports['serial0/0/0']['shutdown']
    assert ports['serial0/0/1']['shutdown'] and ports['serial0/0/1']['ip_explicit']


def test_design_campus_repeatable_assignments_and_independent_flows(tmp):
    source = _example('campus')
    original = deepcopy(source)
    p = design(source)
    assert source == original and p == design(original) and 'design' not in p
    assert json.loads(json.dumps(p)) == p and p['flows'] == source['flows']
    source['flows'] = []
    assert design(source) == dict(p, flows=[])
    devs = _devices(p)
    assert len(devs) == 8 and len(p['links']) == 7
    assert [devs[k]['ip'] for k in ('StaffPC', 'GuestPC', 'OpsPC')] == ['dhcp'] * 3
    assert devs['StaffProbe']['ip'] == '10.47.0.2/26'
    assert devs['GuestProbe']['ip'] == '10.47.0.66/27'
    assert devs['Web']['gateway'] == '10.47.0.97' and devs['Web']['services']['http']['enabled']
    assert [pool['network'] for pool in devs['R1']['dhcp']] == [
        '10.47.0.0/26', '10.47.0.64/27', '10.47.0.96/28']
    assert devs['R1']['dhcp'][1]['exclude'] == [['10.47.0.65', '10.47.0.66']]
    assert ['10.47.0.100', '10.47.0.100'] in devs['R1']['dhcp'][2]['exclude']
    records = '\n'.join(p['decisions'])
    for link in p['links']:
        assert link['a'] in records and link['b'] in records and link['id'] in records
    for host in p['devices'][2:]:
        assert host['ip'] in records and host['id'] in records
    assert 'ISO-20' in records and '10.47.0.64/27' in records


def test_design_reserves_explicit_bindings_before_automatic_choices(tmp):
    source = _high({'id': 'Small', 'people': 10, 'sample': 2, 'dhcp': False,
                    'hosts': [{'id': 'Auto'}, {'id': 'Fixed', 'ip': '10.0.0.17/28',
                                              'model': 'Laptop-PT', 'port': 'FastEthernet0/1'}]},
                   {'id': 'Large', 'people': 50, 'sample': 1, 'dns': '10.0.0.17'},
                   {'id': 'Reserved', 'people': 4, 'sample': 1, 'network': '10.0.0.0/29', 'vlan': 10})
    site = source['design']['sites'][0]
    site['router'] = {'id': 'A', 'interfaces': {'FastEthernet0/0': {'ip': '192.0.2.1/30'}},
                      'extra_ios': ['no ip domain-lookup']}
    site['switch'] = {'id': 'SW', 'model': '2960-24TT'}
    source['design']['sites'].append({'id': 'Remote', 'network': '10.1.0.0/24',
                                       'departments': [{'id': 'B', 'people': 1, 'dhcp': False}]})
    source['design']['isolation'] = [{'src': 'B', 'dst': 'Large', 'protocol': 'tcp', 'port': 443}]
    source['links'] = [{'id': 'manual', 'a': 'A:FastEthernet0/0', 'b': 'Remote-R:FastEthernet0/0'}]
    p = design(source)
    devs = _devices(p)
    assert devs['Auto']['ip'] == '10.0.0.19/28' and devs['Auto']['gateway'] == '10.0.0.18'
    assert devs['Fixed']['model'] == 'Laptop-PT' and devs['Fixed']['vlan'] == 20
    assert devs['Large-1']['vlan'] == 30 and devs['Reserved-1']['vlan'] == 10
    assert devs['A']['dhcp'][0]['network'] == '10.0.0.64/26'
    assert devs['A']['dhcp'][0]['dns'] == '10.0.0.17'
    assert p['links'][0] == source['links'][0]
    assert p['links'][1] == {'id': 'trunk-SW', 'a': 'A:FastEthernet0/1', 'b': 'SW:FastEthernet0/2'}
    assert devs['SW']['interfaces']['FastEthernet0/1']['access'] == 20
    assert devs['B-1']['ip'] == '10.1.0.2/30'
    result = _devices(expand(p))
    assert 'no ip domain-lookup' in result['A']['ios']
    assert ' deny tcp 10.1.0.0 0.0.0.3 10.0.0.64 0.0.0.63 eq 443' in result['Remote-R']['ios']


def test_design_capacity_expands_switches_and_preserves_all_endpoints(tmp):
    for count, switches in ((23, 1), (24, 2), (45, 2), (46, 3)):
        p = design(_high({'id': 'D', 'people': count}))
        assert len(p['devices']) == count + switches + 1
        endpoints = [link[side] for link in p['links'] for side in ('a', 'b')]
        assert len(set(endpoints)) == len(endpoints) == 2 * (count + switches)
        for sw in p['devices'][1:1+switches]:
            assert sw['vlans'] == [{'id': 10, 'name': 'D'}]
            assert len(sw['interfaces']) <= 24
            assert any(c.get('trunk') == [10] for c in sw['interfaces'].values())
    _invalid(design, 'departments', _high({'id': 'D', 'people': 530}))
    p = design(_high({'id': 'D', 'people': 4095, 'sample': 1}))
    assert len(p['devices']) == 3 and p['devices'][0]['dhcp'][0]['network'] == '10.0.0.0/19'


def test_design_reserved_wan_and_fixed_gateway(tmp):
    raw = _high({'id': 'A', 'people': 4}, {'id': 'B', 'people': 1, 'gateway': '10.0.0.6'})
    site = raw['design']['sites'][0]
    site['router'] = {'interfaces': {'FastEthernet0/0': {'ip': '10.0.0.1/30'}}}
    r = design(raw)['devices'][0]
    assert r['interfaces']['FastEthernet0/1.10']['ip'] == '10.0.0.9/29'
    assert r['interfaces']['FastEthernet0/1.20']['ip'] == '10.0.0.6/30'
    site['departments'][0]['network'] = '10.0.0.0/29'
    _invalid(design, 'departments[0].network', raw)
    _invalid(design, '$.unexpected', dict(raw, unexpected=True))


def test_design_rejects_conflicting_and_unknown_inputs(tmp):
    for path, changes in (
        ('people', {'people': True}), ('people', {'people': 0}), ('sample', {'sample': 3}),
        ('network', {'network': '10.0.0.0/30'}), ('network', {'network': '10.1.0.0/24'}),
        ('network', {'network': '10.0.0.2/24'}), ('gateway', {'network': '10.0.0.0/29', 'gateway': '10.0.0.7'}),
        ('vlan', {'vlan': 1}), ('vlna', {'vlna': 10}), ('hosts[0].ipp', {'hosts': [{'ipp': 'auto'}]}),
        ('hosts[0].ip', {'dhcp': False, 'hosts': [{'ip': 'dhcp'}]}),
        ('hosts[0].port', {'hosts': [{'port': 'Fa0/1'}]}),
        ('hosts[0].nic', {'hosts': [{'nic': 'FastEthernet1'}]}),
        ('hosts[1].ip', {'hosts': [{'ip': '10.0.0.3/24'}] * 2}),
        ('hosts[1].ip', {'hosts': [{'ip': '10.0.0.3/24'}, {'ip': '10.0.0.4/25'}]}),
        ('gateway', {'hosts': [{'ip': '10.0.0.1/24'}], 'gateway': '10.0.0.1'}),
        ('hosts[1].port', {'hosts': [{'port': 'FastEthernet0/4'}] * 2}),
    ):
        _invalid(design, path, _high({'id': 'A', 'people': 2, **changes}))
    for key, value in (('vlan', 10), ('network', '10.0.0.0/29'), ('id', 'Same')):
        _invalid(design, f'departments[1].{key}', _high(*[
            {'id': name, 'people': 3, key: value} for name in ('A', 'B')]))
    for section, path, change in (
        ('design', 'design.sittes', {'sittes': []}),
        ('design', 'isolation[0].src', {'isolation': [{'src': 'Bad', 'dst': 'A'}]}),
        ('design', 'isolation[0].expect', {'isolation': [{'src': 'A', 'dst': 'B', 'expect': 'deny'}]}),
        ('site', 'router.port', {'router': {'port': 'GigabitEthernet0/0'}}),
        ('site', 'switch.model', {'switch': {'model': '2811'}}),
        ('site', 'switch.ports', {'switch': {'ports': []}}),
        ('site', 'switch.port', {'switch': {'port': 'FastEthernet0/1'}}),
    ):
        raw = _high({'id': 'A', 'people': 1, 'hosts': [{'port': 'FastEthernet0/1'}]})
        obj = raw['design'] if section == 'design' else raw['design']['sites'][0]
        obj.update(change)
        _invalid(design, path, raw)
    raw = _high({'id': 'A', 'people': 1})
    raw['design']['sites'].append({'id': 'New', 'network': '10.0.1.0/24', 'departments': []})
    _invalid(design, 'sites[1].network', raw)


def test_design_acl_order_direction_scope_and_http_controls(tmp):
    p = design(_example('campus'))
    result = expand(p)
    r = _devices(result)['R1']['ios']
    i = r.index('ip access-list extended ISO-20')
    assert r[i+1:i+4] == [' deny ip 10.47.0.64 0.0.0.31 10.47.0.96 0.0.0.15', ' permit ip any any', '!']
    assert r.count(' ip access-group ISO-20 in') == 1
    j = r.index('interface FastEthernet0/0.20')
    assert r[j+1:j+4] == [' encapsulation dot1Q 20', ' ip address 10.47.0.65 255.255.255.224',
                         ' ip access-group ISO-20 in']
    _run(result, 'staff-web', 'UNKNOWN')
    _run(result, 'probe-route', 'ALLOW')
    _run(result, 'probe-web-allow', 'ALLOW')
    deny = _run(result, 'probe-web-deny', 'DENY')
    assert deny['device'] == 'R1' and deny['port'] == 'FastEthernet0/0.20'
    for variant in ('order', 'direction', 'interface'):
        wrong = deepcopy(p)
        router = _devices(wrong)['R1']
        guest = router['interfaces']['FastEthernet0/0.20']
        if variant == 'order':
            router['acls'][0]['rules'].reverse()
        elif variant == 'direction':
            guest['acl_out'] = guest.pop('acl_in')
        else:
            router['interfaces']['FastEthernet0/0.10']['acl_in'] = guest.pop('acl_in')
        _run(expand(wrong), 'probe-web-deny', 'ALLOW')
    wrong = deepcopy(p)
    _devices(wrong)['SW1']['interfaces']['FastEthernet0/5']['access'] = 10
    _run(expand(wrong), 'probe-route', 'DENY')


def test_design_wan_serial_ospf_ipv6_pat_and_forwarding(tmp):
    p = _example('wan')
    result = expand(p)
    a, b = result['devices'][:2]
    assert a['ios'].count(' clock rate 64000') == 1 and ' clock rate 64000' not in b['ios']
    for d in (a, b):
        assert ' interface Serial0/0/0' not in d['ios'] and 'interface Serial0/0/0' in d['ios']
        assert ' encapsulation ppp' in d['ios'] and ' network 192.0.2.0 0.0.0.7 area 0' in d['ios']
        assert 'ipv6 unicast-routing' in d['ios'] and d['startup'] == d['ios']
        assert parse_interfaces(d['ios'])['serial0/0/1']['shutdown']
    assert 'ipv6 route 2001:db8:2::/64 2001:db8:12::2' in a['ios']
    assert 'access-list 1 permit 172.16.47.0 0.0.0.255' in a['ios']
    assert 'ip nat inside source list 1 interface Serial0/0/0 overload' in a['ios']
    assert 'ip nat inside source static tcp 172.16.47.10 80 192.0.2.3 8080' in a['ios']
    for name in ('ospf-ping', 'ipv6-ping', 'overload', 'published-web'):
        _run(result, name, 'ALLOW')
    _run(result, 'unpublished-port', 'DENY')
    for fault, flow in (('ppp', 'ospf-ping'), ('area', 'ospf-ping'), ('ipv6', 'ipv6-ping'),
                        ('forward', 'published-web')):
        wrong = deepcopy(p)
        r1, r2 = wrong['devices'][:2]
        if fault == 'ppp':
            r2['interfaces']['Serial0/0/0']['encapsulation'] = 'hdlc'
        elif fault == 'area':
            r2['ospf']['networks'][1]['area'] = 1
        elif fault == 'ipv6':
            r1['routes'].clear()
        else:
            r1['nat']['forwards'][0]['outside_port'] = 9080
        _run(expand(wrong), flow, 'DENY')


def test_design_l3_svi_relay_static_rip_eigrp_and_faults(tmp):
    p = _example('ios-routing')
    result = expand(p)
    core, branch, hub = [d['ios'] for d in result['devices'][:3]]
    assert 'ip routing' in core and ' no switchport' in core
    assert 'interface Vlan10' in core and ' ip helper-address 192.168.30.1' in core
    assert 'ip route 0.0.0.0 0.0.0.0 172.16.0.2' in core
    assert 'router rip' in core and ' version 2' in core and ' network 172.16.0.0' in core
    assert 'router eigrp 47' in branch and ' network 172.17.0.0 0.0.0.3' in hub
    assert ' passive-interface FastEthernet0/1' in hub and ' no auto-summary' in hub
    _run(result, 'dynamic-route', 'ALLOW')
    _run(result, 'relay-gateway', 'UNKNOWN')
    for proto in ('rip', 'eigrp'):
        wrong = deepcopy(p)
        del wrong['devices'][1][proto]
        _run(expand(wrong), 'dynamic-route', 'DENY')


def test_design_routing_and_switch_options(tmp):
    r = _router(interfaces={
        'FastEthernet0/0': {'ip': '10.2.0.1/24', 'ipv6': '2001:db8::1/64', 'description': 'LAN uplink',
                            'extra_ios': [' no ip redirects']},
        'Loopback0': {'ip': '10.42.0.1/32'}},
        routes=[{'network': '::/0', 'interface': 'FastEthernet0/0', 'via': 'fe80::2', 'distance': 9},
                {'network': '192.0.2.0/24', 'interface': 'Serial0/0/0'}],
        rip={'networks': ['10.2.0.0/24', '10.42.0.1/32']},
        eigrp={'asn': 120, 'router_id': '10.42.0.1', 'networks': ['10.42.0.1/32']},
        extra_ios=['line vty 0 4', ' login local'])
    lines = compile_ios(r, ['Serial0/0/0'])
    assert lines.count(' network 10.0.0.0') == 1 and ' eigrp router-id 10.42.0.1' in lines
    assert ' ipv6 address 2001:db8::1/64' in lines and 'ipv6 unicast-routing' in lines
    assert 'ipv6 route ::/0 FastEthernet0/0 fe80::2 9' in lines
    assert 'ip route 192.0.2.0 255.255.255.0 Serial0/0/0' in lines
    assert lines[-4:] == ['line vty 0 4', ' login local', '!', 'end']
    assert ' no ip redirects' in lines and ' description LAN uplink' in lines
    sw = {'id': 'SW', 'kind': 'MultiLayerSwitch', 'model': '3560-24PS', 'ports': ['GigabitEthernet0/1'],
          'interfaces': {'GigabitEthernet0/1': {'trunk': [20, 1, 10], 'native': 1},
                         'Vlan10': {'ip': '10.0.0.2/24'}}, 'default_gateway': '10.0.0.1'}
    lines = compile_ios(sw, ['GigabitEthernet0/1'])
    assert ' switchport trunk encapsulation dot1q' in lines and ' switchport trunk native vlan 1' in lines
    assert ' switchport trunk allowed vlan 1,10,20' in lines and 'ip default-gateway 10.0.0.1' in lines
    assert 'vlan 10' in lines and 'vlan 20' in lines and 'vlan 1' not in lines
    sw.pop('default_gateway')
    sw['ip_routing'] = True
    route = {'network': '10.2.0.0/24', 'via': '10.0.0.9', 'interface': 'Vlan10'}
    assert 'ip route 10.2.0.0 255.255.255.0 Vlan10 10.0.0.9' in compile_ios(dict(sw, routes=[route]), [])
    route['interface'] = 'GigabitEthernet0/1'
    _invalid(compile_ios, 'routes[0].interface', dict(sw, routes=[route]), [])
    _invalid(compile_ios, 'rip.passive[0]', dict(sw, rip={'networks': ['10.0.0.0/24'],
                                                         'passive': ['GigabitEthernet0/1']}), [])


def test_design_strict_ios_fields_and_conflicts(tmp):
    for path, config in (
        ('device.interfces', {'interfces': {}}), ('interfaces', {'interfaces': []}),
        ('interfaces.Fa0/0', {'interfaces': {'Fa0/0': {}}}),
        ('interfaces.FastEthernet0/0.10.dot1q', {'interfaces': {'FastEthernet0/0.10': {}}}),
        ('interfaces.FastEthernet0/0.20.dot1q', {'interfaces': {
            'FastEthernet0/0.10': {'dot1q': 10}, 'FastEthernet0/0.20': {'dot1q': 10}}}),
        ('interfaces.FastEthernet0/1.ip', {'interfaces': {
            'FastEthernet0/0': {'ip': '10.0.0.1/24'}, 'FastEthernet0/1': {'ip': '10.0.0.2/25'}}}),
        ('device.extra_ios[0]', {'extra_ios': ['interface FastEthernet0/1']}),
        ('device.extra_ios[0]', {'extra_ios': ['abc\nend']}),
        ('ip_routing', {'ip_routing': 1}), ('routes[0].via', {'routes': [{'network': '::/0', 'via': '10.0.0.1'}], 'ipv6_routing': True}),
        ('routes[0].interface', {'routes': [{'network': '::/0', 'via': 'fe80::1'}], 'ipv6_routing': True}),
        ('routes[0].next', {'routes': [{'network': '10.0.0.0/8', 'next': '10.0.0.1'}]}),
        ('rip.passive[0]', {'rip': {'networks': ['192.0.2.0/24'], 'passive': ['Fa0/0']}}),
        ('rip.networks[0]', {'rip': {'networks': ['192.0.0.0/16']}}),
        ('ospf.networks[0].area', {'ospf': {'process': 1, 'networks': [{'network': '10.0.0.0/24'}]}}),
        ('ospf.networks[1].area', {'ospf': {'process': 1, 'networks': [
            {'network': '10.0.0.0/24', 'area': n} for n in (1, 2)]}}),
        ('eigrp.asn', {'eigrp': {'asn': False, 'networks': ['172.16.0.0/24']}}),
        ('eigrp.region', {'eigrp': {'region': 1, 'networks': []}}),
    ):
        _invalid(compile_ios, path, _router(**config), [])
    for key, value in (('clock', 64000), ('ip', '10.0.0.0/24'), ('ipv6', '10.0.0.1/24'),
                       ('shutdown', 0), ('trunk', [10]), ('encapsulation', 'ppp'), ('acl_in', 'bad'),
                       ('extra_ios', ['ip address 10.0.0.1 255.255.255.0'])):
        _invalid(compile_ios, f'interfaces.FastEthernet0/0.{key}',
                 _router(interfaces={'FastEthernet0/0': {key: value}}), [])
    for cfg in ({'trunk': [1, 2], 'access': 1}, {'trunk': [1], 'routed': True}, {'trunk': [2], 'native': 1},
                {'trunk': [1, 1]}, {'access': False}, {'access': 1002}, {'access': 22, 'ip': '10.0.0.1/24'}):
        sw = {'id': 'SW', 'kind': 'MultiLayerSwitch', 'ports': ['FastEthernet0/1'],
              'interfaces': {'FastEthernet0/1': cfg}}
        _invalid(compile_ios, 'interfaces.FastEthernet0/1', sw, [])


def test_design_dhcp_addresses_and_bad_exclusions(tmp):
    pool = {'name': 'NET', 'network': '10.10.0.0/29', 'gateway': '10.10.0.1', 'dns': '10.20.0.10'}
    lines = compile_ios(_router(dhcp=[pool]), [])
    assert 'ip dhcp excluded-address 10.10.0.1' in lines and ' dns-server 10.20.0.10' in lines
    for path, changes in (
        ('gateway', {'gateway': '10.10.0.7'}), ('exclude', {'exclude': [['10.10.0.2', '10.10.0.6']]}),
        ('exclude[0]', {'exclude': [['10.10.0.5', '10.10.0.4']]}),
        ('exclude[0]', {'exclude': [['10.10.0.1', '10.11.0.1']]}),
        ('exclude[1]', {'exclude': [['10.10.0.1', '10.10.0.4'], ['10.10.0.4', '10.10.0.5']]}),
        ('exclude[0]', {'exclude': [['10.10.0.4']]}), ('gateway4', {'gateway4': '10.10.0.1'}),
    ):
        _invalid(compile_ios, 'dhcp[0].' + path, _router(dhcp=[dict(pool, **changes)]), [])
    _invalid(compile_ios, 'dhcp[1].network', _router(dhcp=[pool, dict(pool, name='NET2')]), [])


def test_design_acl_and_nat_bindings(tmp):
    port = 'Serial0/0/0'
    interfaces = {'FastEthernet0/0': {'ip': '10.0.0.1/24', 'nat': 'inside'},
                  port: {'ip': '192.0.2.1/24', 'nat': 'outside', 'acl_out': '101'}}
    rule = {'action': 'permit', 'src': '10.0.0.2/32', 'dst': 'any', 'protocol': 'udp', 'port': 53}
    acl = {'name': '101', 'rules': [rule]}
    mapping = {'inside': '10.0.0.10', 'outside': '192.0.2.10'}
    udp = {'inside': '10.0.0.11', 'outside': '192.0.2.11', 'protocol': 'udp', 'inside_port': 53, 'outside_port': 5353}
    nat = {'static': [mapping], 'forwards': [udp]}
    r = _router(interfaces=interfaces, acls=[acl], nat=nat)
    lines = compile_ios(r, [port, 'FastEthernet0/0'])
    assert 'access-list 101 permit udp host 10.0.0.2 any eq 53' in lines
    assert ' ip access-group 101 out' in lines
    assert 'ip nat inside source static 10.0.0.10 192.0.2.10' in lines
    assert 'ip nat inside source static udp 10.0.0.11 53 192.0.2.11 5353' in lines
    for path, changes in (
        ('forwards[1].outside', {'forwards': [udp, dict(udp, inside='10.0.0.12')]}),
        ('forwards[0].inside', {'forwards': [dict(udp, inside='10.0.0.10')]}),
        ('forwards[0].outside_port', {'forwards': [dict(udp, outside_port=65536)]}),
        ('forwards[0].protcol', {'forwards': [dict(udp, protcol='udp')]}),
        ('overload.acl', {'overload': {'acl': 'BAD', 'interface': port}}),
        ('overload.interface', {'overload': {'acl': '101', 'interface': 'FastEthernet0/0'}}),
        ('static[0].public', {'static': [dict(mapping, public='192.0.2.99')]}),
    ):
        _invalid(compile_ios, 'nat.' + path, dict(r, nat=dict(nat, **changes)), [])
    _invalid(compile_ios, 'acls[0].rules[0].port', _router(acls=[dict(acl, rules=[dict(rule, protocol='ip')])]), [])
    _invalid(compile_ios, 'acls[0].rules[0].direction', _router(acls=[dict(acl, rules=[dict(rule, direction='in')])]), [])
    _invalid(compile_ios, 'acls[0].name', _router(acls=[dict(acl, name='1')]), [])
