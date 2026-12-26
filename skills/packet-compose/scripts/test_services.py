"""Server、无线和终端 IPv6 的离线回归。每次从原生模板重新生成临时工程。"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import xml.etree.ElementTree as ET

import pkt_core
from pkt_compose import build, catalog, native, plan, services, verify


_EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'
_TARGETS = {'8.2.0': '8.2.0.0162', '9.0.1': '9.0.1.0858'}
_KEYS = ('services', 'wireless', 'ipv6', 'gateway6')
_PAGES = ".//FILE[NAME='http:']/FILES/FILE[NAME='index.html']/FILE_CONTENT/TEXT"
_DHCP = 'DHCP_SERVERS/ASSOCIATED_PORTS/ASSOCIATED_PORT/DHCP_SERVER'


def _example(name, target):
    raw = plan.read_json(_EXAMPLES / name / 'plan.json')
    raw['target'] = target
    return plan.expand(raw)


def _roundtrip(tmp, case):
    path = Path(tmp) / f"{case['id']}-{case['target']}.pkt"
    expected = deepcopy(case)
    build.generate(case, path)
    assert case == expected
    report = verify.verify(expected, path)
    assert report['ok'], report
    assert not report['delivery_ready']
    root = ET.fromstring(pkt_core.decode(str(path)).xml)
    assert root.findtext('VERSION') == _TARGETS[case['target']]
    engines = {e.findtext('NAME'): e for e in root.findall('NETWORK/DEVICES/DEVICE/ENGINE')}
    imported = {row['name']: row for row in native.read_packet(path)['devices']}
    for device in expected['devices']:
        name = device['name']
        subset = {k: device[k] for k in _KEYS if k in device}
        assert services.read(engines[name]) == subset, name
        assert {k: imported[name][k] for k in _KEYS if k in imported[name]} == subset, name
    return engines


def _fails(path, action, *args):
    try:
        action(*args)
    except ValueError as exc:
        assert path in str(exc), str(exc)
    else:
        raise AssertionError(f'{path}: 预期报错')


def test_services_templates_and_roundtrip(tmp):
    lab = pkt_core.Lab()
    dns = ET.fromstring(lab.models['Meraki-MX65W']).find('ENGINE/DNS_SERVER/NAMESERVER-DATABASE/RESOURCE-RECORD')
    assert dns.findtext('TYPE') == 'A-REC'
    template = ET.fromstring(lab.models['Server-PT']).find('ENGINE')
    for target in _TARGETS:
        engines = _roundtrip(tmp, _example('services', target))
        server = engines['Server']
        pages = server.findall(_PAGES)
        assert len(pages) == len(template.findall(_PAGES)) > 0
        assert all('Lab 61' in p.text and '&amp;' in p.text for p in pages)
        record = server.find('DNS_SERVER/NAMESERVER-DATABASE/RESOURCE-RECORD')
        assert [n.tag for n in record] == [n.tag for n in dns]
        assert [n.text for n in record] == ['A-REC', 'www.lab.test', '3600', '192.168.61.10']
        assert len(server.findall(_DHCP)) == 1
        pool = server.find(_DHCP + '/POOLS/POOL')
        assert [pool.findtext(tag) for tag in ('NETWORK', 'MASK', 'START_IP', 'END_IP', 'MAX_USERS',
                'DEFAULT_ROUTER', 'DNS_SERVER')] == ['192.168.61.0', '255.255.255.0', '192.168.61.100',
                '192.168.61.119', '20', '192.168.61.1', '192.168.61.10']
        assert pool.findall('DHCP_POOL_LEASES/*') == []
        users = server.findall('FTP_SERVER/USER_ACCOUNT_MNGR/ACCOUNT')
        assert [(a.findtext('USERNAME'), a.findtext('PERMISSIONS')) for a in users] == [('cisco', 'L'), ('reader', 'RL')]
        closed = engines['Closed']
        for base in ('DNS_SERVER', 'HTTP_SERVER', 'FTP_SERVER', _DHCP):
            assert server.findtext(base + '/ENABLED') == '1'
            assert closed.findtext(base + '/ENABLED') == '0'
        assert not closed.findall('FTP_SERVER/USER_ACCOUNT_MNGR/ACCOUNT')
        assert not closed.findall(_DHCP + '/POOLS/POOL')
        assert not services.read(engines['Client'])


def test_services_wireless_modules_and_dhcp(tmp):
    for target in _TARGETS:
        engines = _roundtrip(tmp, _example('wireless', target))
        ap = engines['AP']
        assert ap.findtext('WIRELESS_SERVER/WIRELESS_COMMON/SSID') == 'Room71'
        assert ap.find('WIRELESS_SERVER/WIRELESS_COMMON/WEP_PROCESS') is None
        assert ap.findtext('WIRELESS_SERVER/SSID_BROADCAST_ENABLED') == '1'
        assert ap.findtext('WIRELESS_SERVER/MAC_FILTER_ENABLED') == '0'
        assert ap.findtext('INTERNET_CONNECTION_TYPE') == '0'
        assert ap.findtext('.//MODULE/PORT[IP]/PORT_DHCP_ENABLE') == 'true'
        assert ap.findtext('DHCP_SERVER/POOLS/POOL/MAX_USERS') == '20'
        assert b'172.16.' not in ET.tostring(ap)
        macs, bias = [], []
        for name, card, ssid in [('Mobile', 'PT-LAPTOP-NM-1W', 'Room71'),
                                 ('Desk', 'Linksys-WMP300N', 'Room71'),
                                 ('Other', 'Linksys-WMP300N', 'Room72')]:
            client = engines[name]
            slot = client.find('MODULE/SLOT')
            assert slot.findtext('TYPE') == slot.findtext('MODULE/TYPE')
            assert slot.findtext('MODULE/MODEL') == card
            assert len(client.findall('.//MODULE/PORT')) == 1
            port = slot.find('MODULE/PORT')
            assert port.findtext('TYPE').startswith('eHostWireless')
            macs.append(port.findtext('MACADDRESS'))
            bias.append(port.findtext('BIA'))
            assert client.findtext('WIRELESS_CLIENT/WIRELESS_COMMON/SSID') == ssid
            assert port.find('SSID') is None
            for profile in ('PROFILES', 'CURRENT_PROFILE'):
                p = client.find(f'WIRELESS_CLIENT/{profile}/WIRELESS_PROFILE')
                assert p.findtext('SSID') == ssid
                assert p.findtext('AUTHEN_TYPE') == p.findtext('ENCRYPT_TYPE') == '0'
                assert p.findtext('DHCP_ENABLED') == ('1' if name == 'Mobile' else '0')
                assert p.findtext('IP_ADDRESS') == port.findtext('IP')
                assert p.findtext('DEFAULT_GATEWAY') == client.findtext('GATEWAY')
        assert len(set(macs)) == len(set(bias)) == 3
        assert engines['Mobile'].findtext('DHCP_CLIENT/PORT_DATA_MAP/PORT_DATA_ENTRY/PORT') == 'Wireless0'
        assert engines['Mobile'].findtext('.//MODULE/PORT/IP') == ''
        assert 'wireless' not in services.read(engines['Wired'])


def test_services_ipv6_gateway_and_wireless_ipv6(tmp):
    row = ET.fromstring(pkt_core.Lab().modules['WIC-2T']).find('.//IPV6_ADDRESSES/IPV6_ADDRESS')
    assert row.findtext('TYPE') == '0'
    for target in _TARGETS:
        hosts = [{'id': 'Laptop', 'model': 'Laptop-PT', 'ipv6': '2001:DB8:0:1::1/64', 'gateway6': 'FE80::A'},
                 {'id': 'Host', 'model': 'PC-PT', 'ipv6': '2001:db8:0:1::2/64'},
                 {'id': 'WiFi', 'model': 'Laptop-PT', 'ip': 'dhcp', 'wireless': {'ssid': '测试 & Lab'},
                  'ipv6': '2001:db8:0:1::3/64', 'gateway6': '2001:db8:0:1::1'},
                 {'id': 'WiFi2', 'model': 'Laptop-PT', 'wireless': {'ssid': '测试 & Lab'},
                  'ipv6': '2001:db8:0:1::4/64'}]
        for i, device in enumerate(hosts):
            device.update(x=i * 200 + 200, y=200)
        case = plan.expand({'schema': 1, 'id': 'ipv6', 'target': target, 'devices': hosts})
        engines = _roundtrip(tmp, case)
        locals_ = set()
        for i, engine in enumerate(engines.values(), 1):
            port = engine.find('.//MODULE/PORT[IP]')
            address = port.find('IPV6_ADDRESSES/IPV6_ADDRESS')
            assert [n.tag for n in address] == [n.tag for n in row]
            assert [n.text for n in address] == [f'2001:DB8:0:1::{i}', '64', '0']
            assert port.findtext('IPV6_PORT_GATEWAY') == engine.findtext('GATEWAYV6')
            assert port.findtext('IPV6_ENABLED') == 'true'
            assert port.findtext('IPV6_ADDRESS_AUTOCONFIG') == port.findtext('IPV6_PORT_DHCP_ENABLED') == 'false'
            assert port.findtext('IPV6_LINK_LOCAL') == port.findtext('IPV6_DEFAULT_LINK_LOCAL')
            locals_.add(port.findtext('IPV6_LINK_LOCAL'))
        assert len(locals_) == len(hosts) and all(s.startswith('FE80::') for s in locals_)
        assert services.read(engines['Laptop']) == {'ipv6': '2001:db8:0:1::1/64', 'gateway6': 'fe80::a'}


def test_services_bluetooth_is_not_the_host_nic(tmp):
    # PT 8.2.0 回存采用 BLUETOOTH_PORT/PORT。另测蓝牙口位于 MODULE 的反例。
    bluetooth = ET.fromstring('<PORT><TYPE>eBluetooth</TYPE><IP/><SUBNET/>'
                              '<IPV6_ENABLED>false</IPV6_ENABLED><IPV6_ADDRESSES/></PORT>')
    for parent in ('BLUETOOTH_PORT', 'MODULE'):
        lab = catalog.new_lab('8.2.0')
        ref = lab.add_device('PC-PT', 'Radio')
        engine = lab.devs[-1].find('ENGINE')
        holder = ET.SubElement(engine, parent) if parent == 'BLUETOOTH_PORT' else engine.find('MODULE')
        holder.insert(0, deepcopy(bluetooth))
        expected = {'wireless': {'ssid': 'Room71'}, 'ipv6': '2001:db8:71::2/64', 'gateway6': 'fe80::1'}
        services.apply(lab, ref, {'model': 'PC-PT', **expected}, '8.2.0')
        assert services.read(engine) == expected
        assert ET.tostring(holder[0]) == ET.tostring(bluetooth)
        engine.find('MODULE').append(ET.fromstring('<PORT><TYPE>eCopperFastEthernet</TYPE><IP/></PORT>'))
        _fails('多网卡', services.read, engine)


def test_services_partial_defaults_static_wan_and_escaping(tmp):
    for target in _TARGETS:
        raw = {'schema': 1, 'id': 'small', 'target': target, 'devices': [
            {'id': 'S', 'name': 'Server1', 'model': 'Server-PT', 'x': 100, 'y': 200,
             'services': {'http': {'enabled': True, 'page': '<p>数据 & A</p>\r\n'},
                          'dns': {'enabled': True, 'records': [{'name': 'a.test', 'ip': '192.0.2.1'}]},
                          'ftp': {'enabled': True, 'accounts': [{'username': 'test', 'password': '<&>'}]}}},
            {'id': 'AP', 'model': 'Linksys-WRT300N', 'x': 400, 'y': 200,
             'wireless': {'ssid': 'Staff', 'lan': '192.168.5.65/26', 'wan': '192.0.2.2/30',
                          'gateway': '192.0.2.1', 'dns': '192.0.2.1',
                          'dhcp': {'enabled': True, 'start': '192.168.5.99', 'end': '192.168.5.99',
                                   'dns': '192.0.2.1'}}}]}
        case = plan.expand(raw)
        assert plan.expand(case) == case
        engines = _roundtrip(tmp, case)
        config = services.read(engines['Server1'])['services']
        assert config['http']['page'] == '<p>数据 & A</p>\n'
        assert config['dns']['records'][0]['ttl'] == 86400
        assert config['ftp']['accounts'][0]['permissions'] == 'RL'
        assert config['dhcp'] == {'enabled': False}
        ap = engines['AP']
        assert ap.findtext('INTERNET_IP_ADDRESS') == ap.findtext('.//MODULE/PORT[IP]/IP') == '192.0.2.2'
        assert ap.findtext('INTERNET_SUBNET_MASK') == '255.255.255.252'
        assert ap.findtext('LAN_SUBNET_MASK') == '255.255.255.192'
        assert ap.findtext('DHCP_SERVER/POOLS/POOL/MAX_USERS') == '1'
        ap.find('.//MODULE/PORT[IP]/IP').text = '192.0.2.1'
        _fails('wireless.wan', services.read, ap)


def test_services_validate_negative_cases(tmp):
    for target in _TARGETS:
        server = _example('services', target)['devices'][2]
        invalid = [
            ('http', 'enabled', 1), ('http', 'page', '坏字符\x00'), ('http', 'text', '无效字段'),
            ('dns', 'records', [{'name': 'bad..test', 'ip': '10.0.0.1'}]),
            ('dns', 'records', [{'name': 'a', 'ip': '::1'}]),
            ('dns', 'records', [{'name': 'a', 'ip': '10.0.0.1', 'ttl': True}]),
            ('dns', 'records', [{'name': x, 'ip': '10.0.0.1'} for x in ('Lab', 'lab')]),
            ('ftp', 'accounts', []), ('ftp', 'accounts', [{'username': 'x'}]),
            ('ftp', 'accounts', [{'username': 'test', 'password': 'demo', 'permissions': 'RX'}]),
            ('dhcp', 'pools', []), ('dhcp', 'pools', server['services']['dhcp']['pools'] * 2)]
        for key, attr, value in invalid:
            device = deepcopy(server)
            device['services'][key][attr] = value
            _fails(f'services.{key}.{attr}', services.validate, device, target)
        for key, value in [('end', '192.168.61.90'), ('start', '192.168.61.10'),
                           ('gateway', '192.168.61.100'), ('end', '192.168.62.111')]:
            device = deepcopy(server)
            device['services']['dhcp']['pools'][0][key] = value
            _fails('services.dhcp.pools[0]', services.validate, device, target)
        for field, row in [('ipv6', {'ipv6': '192.0.2.1/24'}), ('ipv6', {'ipv6': '2001:db8::1'}),
                           ('ipv6', {'ipv6': 'ff02::1/64'}), ('gateway6', {'gateway6': 'fe80::1'}),
                           ('gateway6', {'ipv6': '2001:db8::2/64', 'gateway6': '2001:db8:1::1'}),
                           ('services', {'services': {}}), ('wireless.ssid', {'wireless': {'ssid': '界'*11}}),
                           ('wireless.password', {'wireless': {'ssid': 'Lab', 'password': 'x'}})]:
            _fails(field, services.validate, dict(row, model='PC-PT'), target)
        for field, patch in [('ssid', {'ssid': ''}), ('wan', {'wan': '10.0.0.2/24'}),
                             ('gateway', {'gateway': '1.1.1.1'}), ('dhcp', {'dhcp': {'enabled': True}})]:
            w = {'ssid': 'Lab', 'lan': '10.0.0.1/24', **patch}
            _fails('wireless.' + field, services.validate, {'model': catalog.WRT, 'wireless': w}, target)
    _fails('target', services.validate, server, '7.1.0')


def test_services_detect_native_drift(tmp):
    servers = _roundtrip(tmp, _example('services', '9.0.1'))
    server = servers['Server']
    original = services.read(server)
    for path, value in [('DNS_SERVER/NAMESERVER-DATABASE/RESOURCE-RECORD/IPADDRESS', '192.168.61.90'),
                        ('HTTP_SERVER/ENABLED', '0'), ('FTP_SERVER/USER_ACCOUNT_MNGR/ACCOUNT/PERMISSIONS', 'W'),
                        (_DHCP + '/ENABLED', '0'), ('.//IPV6_ADDRESS/PREFIX', '48')]:
        wrong = deepcopy(server)
        wrong.find(path).text = value
        assert services.read(wrong) != original, path
    for path, value, expected in [('GATEWAYV6', 'fe80::2', 'gateway6'),
                                  (_DHCP + '/POOLS/POOL/MAX_USERS', '9', 'MAX_USERS'),
                                  ('DNS_SERVER/NAMESERVER-DATABASE/RESOURCE-RECORD/TYPE', 'X', 'dns.records'),
                                  ('.//IPV6_ADDRESS/TYPE', '7', 'ipv6')]:
        wrong = deepcopy(server)
        wrong.find(path).text = value
        _fails(expected, services.read, wrong)
    pages = server.findall(_PAGES)
    if len(pages) > 1:
        pages[0].text = '另一份首页'
        _fails('http.page', services.read, server)
    clients = _roundtrip(tmp, _example('wireless', '9.0.1'))
    clients['Desk'].find('WIRELESS_CLIENT/CURRENT_PROFILE/WIRELESS_PROFILE/SSID').text = 'Other'
    _fails('wireless.ssid', services.read, clients['Desk'])
    clients['Mobile'].find('WIRELESS_CLIENT/PROFILES/WIRELESS_PROFILE/DHCP_ENABLED').text = '0'
    _fails('DHCP_ENABLED', services.read, clients['Mobile'])
    clients['Other'].find('MODULE/SLOT/MODULE/MODEL').text = 'unknown'
    _fails('wireless', services.read, clients['Other'])
    clients['AP'].find('WIRELESS_SERVER/WIRELESS_COMMON/AUTHEN_TYPE').text = '99'
    _fails('wireless', services.read, clients['AP'])
