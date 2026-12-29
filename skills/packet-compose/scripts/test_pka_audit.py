"""合成活动验证 PKA 快照选择、配置与持久化核对、三态判据和实机分组。"""
import json
from pathlib import Path

import pkt_core

from pkt_compose import pka
from pkt_compose.pka_audit import audit
from pkt_compose.pka_requirements import analyze


_PAGE = '''<table><tr><th>Device</th><th>Interface</th><th>IP Address</th><th>Default Gateway</th></tr>
<tr><td>PC7</td><td>NIC</td><td>192.0.2.7/24</td><td>192.0.2.1</td></tr>
<tr><td>SW9</td><td>VLAN 73</td><td>192.0.2.1/24</td><td>192.0.2.254</td></tr></table>
<h3>任务 1：配置</h3><h4>步骤 1. 保存管理设置</h4><pre>Switch(config)#hostname SW9
SW9(config)#enable secret PrivateSource1
SW9(config)#line console 0
SW9(config-line)#password PrivateSource2
SW9(config-line)#login
SW9(config)#line vty 0 15
SW9(config-line)#password PrivateSource3
SW9(config-line)#login
SW9(config)#vlan 73
SW9(config)#interface vlan73
SW9(config-if)#ip address 192.0.2.1 255.255.255.0
SW9(config-if)#no shutdown
SW9(config)#ip default-gateway 192.0.2.254
SW9(config)#int fa0/2
SW9(config-if)#switchport access vlan 73
SW9(config-if)#no speed
SW9(config-if)#no duplex
SW9(config)#no mac-address-table static 0001.0002.0003 vlan 73 interface fa0/2
SW9#copy run start</pre>
<h4>步骤 2. 启用端口安全</h4><pre>SW9(config)#interface fa0/2
SW9(config-if)#switchport mode access
SW9(config-if)#switchport port-security
SW9(config-if)#switchport port-security maximum 1
SW9(config-if)#switchport port-security violation shutdown
SW9(config-if)#switchport port-security mac-address sticky
SW9(config-if)#no shutdown
SW9#show port-security interface fa0/2</pre>
<h4>步骤 3. 检查连接</h4><p>暂将 PC8 连接到端口 Fa0/2。从新主机 ping 192.0.2.1。</p>
<p>此时不会有流量通过。重新连接 PC7 与 Fa0/2。</p><p>PC7 应能再次 ping 通 SW9。</p>
<p>检查 MAC 地址表。如果没有显示 MAC 地址，请从 PC7 ping SW9，然后再次检查。</p>'''

_IOS = '''hostname SW9
enable secret 5 PrivateEncoded
interface FastEthernet0/1
 speed 100
 duplex full
 shutdown
interface FastEthernet0/2
 switchport access vlan 73
 switchport mode access
 switchport port-security
 switchport port-security mac-address sticky
 switchport port-security mac-address sticky 0001.0002.0003
 duplex auto
 speed auto
!
interface Vlan73
 ip address 192.0.2.1 255.255.255.0
!
ip default-gateway 192.0.2.254
line con 0
 password 0 PrivateLine1
 login
line vty 0 4
 password PrivateLine2
 login
line vty 5 15
 password PrivateLine2
 login
end'''


def _config(tag, lines):
    return f'<{tag}>' + ''.join(f'<LINE>{s}</LINE>' for s in lines.splitlines()) + f'</{tag}>'


def _activity(*, legacy=False, page=_PAGE, running=_IOS, startup=_IOS, replacements=()):
    root, version = ('PACKETTRACER', '4.1') if legacy else ('PACKETTRACER5', '8.2.0.0162')
    ids = ('0', '1', '2') if legacy else ('save-ref-id:10', 'save-ref-id:11', 'save-ref-id:12')

    def ref(index):
        return '' if legacy else f'<SAVE_REF_ID>{ids[index]}</SAVE_REF_ID>'

    hosts = ''
    for i in (1, 2):
        host_fields = '' if legacy else ('<PORT_GATEWAY>192.0.2.1</PORT_GATEWAY>'
                                         '<PORT_DHCP_ENABLE>false</PORT_DHCP_ENABLE>')
        hosts += f'''<DEVICE><ENGINE><NAME>PC{i+6}</NAME><TYPE model="PC-PT">Pc</TYPE>{ref(i)}
            <POWER>true</POWER><GATEWAY>192.0.2.1</GATEWAY><MODULE><PORT><TYPE>eCopperFastEthernet</TYPE>
            <MACADDRESS>0001.0002.000{i+2}</MACADDRESS>
            <POWER>true</POWER><IP>192.0.2.{i+6}</IP><SUBNET>255.255.255.0</SUBNET>{host_fields}
            </PORT></MODULE></ENGINE></DEVICE>'''
    vlan = '<VLANS><VLAN number="73" name="staff"/></VLANS>'
    switch = f'''<DEVICE><ENGINE><NAME>SW9</NAME><TYPE model="2960-24TT">Switch</TYPE>{ref(0)}
        <POWER>true</POWER><MODULE><PORT><TYPE>eCopperFastEthernet</TYPE><POWER>false</POWER></PORT>
        <PORT><TYPE>eCopperFastEthernet</TYPE><POWER>true</POWER>
        <AUTONEGOTIATEBANDWIDTH>true</AUTONEGOTIATEBANDWIDTH></PORT></MODULE>
        {_config('RUNNINGCONFIG', running)}{_config('STARTUPCONFIG', startup) if startup is not None else ''}
        {vlan}<FILE_MANAGER><FILES><FILE><NAME>vlan.dat</NAME><FILE_CONTENT><VLAN_COUNT>1</VLAN_COUNT>{vlan}
        </FILE_CONTENT></FILE></FILES></FILE_MANAGER></ENGINE></DEVICE>'''
    host_port = 'FastEthernet' if legacy else 'FastEthernet0'
    selected = f'''<{root}><VERSION>{version}</VERSION><NETWORK><DEVICES>{switch}{hosts}</DEVICES>
        <LINKS><LINK><TYPE>eCopper</TYPE><CABLE><FROM>{ids[1]}</FROM><PORT>{host_port}</PORT>
        <TO>{ids[0]}</TO><PORT>FastEthernet0/2</PORT><FUNCTIONAL>true</FUNCTIONAL>
        <TYPE>eStraightThrough</TYPE></CABLE></LINK></LINKS></NETWORK></{root}>'''
    for old, new in replacements:
        assert old in selected
        selected = selected.replace(old, new, 1)
    other = f'<{root}><NETWORK><DEVICES/><LINKS/></NETWORK></{root}>'
    xml = f'''<{root}_ACTIVITY><VERSION>{version}</VERSION>{other}{selected}
        <ACTIVITY><INSTRUCTIONS><PAGE><![CDATA[{page}]]></PAGE></INSTRUCTIONS></ACTIVITY></{root}_ACTIVITY>'''
    return pka.Activity(pkt_core.encode_bytes(xml.encode() + (b'\0' if legacy else b''), 'legacy' if legacy else 'pkt'))


def _row(report, field, scope=None, device='SW9'):
    item, = [c for c in report['checks'] if c['device'] == device and c['field'] == field
             and (not scope or c['scope'] == scope)]
    return item


def test_pka_audit_selected_snapshot_and_equivalent_defaults(tmp):
    path = Path(tmp) / 'fixture.pka'
    for legacy in (True, False):
        original = _activity(legacy=legacy).container.raw
        path.write_bytes(original)
        activity = pka.read_activity(path)
        model = analyze(activity)
        assert model['ok'], model['review']
        result = audit(activity, 2)
        assert result['status'] == 'PASS' and result['ok'] and not result['delivery_ready'], result['differences']
        assert path.read_bytes() == original and not result['differences']
        assert 'Private' not in json.dumps(result)
        assert [r['event'] for r in result['checks']] == [r['event'] for rows in model['final'].values() for r in rows]
        assert _row(result, 'peer')['running']['actual'] == 'PC7'
        assert _row(result, 'peer')['startup'] is None and _row(result, 'ipv4', device='PC7')['startup'] is None
        assert _row(result, 'vlan')['startup']['path'].startswith('vlan.dat')
        assert _row(result, 'port_security.sticky')['running']['stored_addresses'] == 1
        for field in ('port_security.maximum', 'port_security.violation'):
            assert all(_row(result, field)[phase]['default'] for phase in ('running', 'startup'))
        assert len(_row(result, 'password', 'line:vty 0 15')['running']['lines']) == 2
        saved, = result['persistence']
        assert saved['not_confirmed_saved'] and set(saved['not_confirmed_saved']) <= set(saved['verified'])
        assert not saved['restore'] and saved['status'] == 'PASS'
        assert audit(activity, 1)['status'] == 'FAIL'


def test_pka_audit_external_requirements_and_unknown(tmp):
    model = analyze(_activity(legacy=True))
    copy = json.dumps(model)
    changed = _activity(page='<pre>SW9(config)#hostname Other</pre>')
    assert audit(changed, 2)['status'] == 'FAIL'
    result = audit(changed, 2, requirements=model)
    assert result['ok'] and result['requirements']['external'] and result['requirements']['version'] == '4.1'
    assert result['source']['sha256'] != result['requirements']['sha256'] and copy == json.dumps(model)
    for page in ('', '<pre>SW9#show vlan</pre>', _PAGE + '<p>步骤 4. 待核实</p><p>请另按图示完成。</p>'):
        result = audit(_activity(page=page), 2)
        assert not result['ok'] and result['status'] == 'UNKNOWN' and result['review']
    partial = json.loads(copy)
    partial['final']['configuration'].pop()
    swapped = json.loads(copy)
    swapped['final']['configuration'][0]['event'] = swapped['final']['configuration'][1]['event']
    for index, bad in ((0, None), (-1, None), (True, None), (3, None), (2, {}), (2, partial), (2, swapped),
                       (2, {'kind': model['kind'], 'schema': 1})):
        try:
            audit(changed, index, requirements=bad)
        except ValueError:
            continue
        raise AssertionError('未拦截错误索引或不完整模型')


def test_pka_audit_startup_independent_and_restore(tmp):
    old = _IOS.replace('switchport port-security\n', 'switchport port-security\n switchport port-security maximum 2\n')
    result = audit(_activity(startup=old), 2)
    assert result['summary']['running']['status'] == 'PASS' and result['status'] == 'FAIL'
    diff, = result['differences']
    assert diff['phase'] == 'startup' and diff['actual'] == 2 and diff['expected'] == 1
    assert diff['field'] == 'port_security.maximum' and diff['source']['block'] and diff['lines']
    assert diff['suggestion'] and result['persistence'][0]['restore'] == [diff['event']]
    empty = audit(_activity(startup='!\nend'), 2)
    assert empty['status'] == 'FAIL' and _row(empty, 'hostname')['startup']['reason'] == '配置段为空'
    missing = audit(_activity(startup=None), 2)
    assert missing['status'] == 'UNKNOWN' and missing['persistence'][0]['unknown']
    assert _row(missing, 'vlan')['startup']['status'] == 'PASS'


def test_pka_audit_vlans_and_conflicting_evidence(tmp):
    for phase, token in [('running', '</STARTUPCONFIG>\n        <VLANS>'),
                         ('startup', '<VLAN_COUNT>1</VLAN_COUNT><VLANS>')]:
        result = audit(_activity(replacements=[(token + '<VLAN number="73"', token + '<VLAN number="74"')]), 2)
        diff, = result['differences']
        assert diff['field'] == 'vlan' and diff['phase'] == phase and diff['status'] == 'FAIL'
    for params in (dict(replacements=[('<VLAN_COUNT>1', '<VLAN_COUNT>0')]), dict(running='no vlan 73\n' + _IOS),
                   dict(replacements=[('vlan.dat', 'other.dat')])):
        result = audit(_activity(**params), 2)
        assert result['status'] == 'UNKNOWN' and result['differences'][0]['reason']


def test_pka_audit_password_scope_and_redaction(tmp):
    for before, after, field, status in [
        ('PrivateLine2', 'PrivateLineNEW', 'password', 'FAIL'),
        ('password 0 PrivateLine1', 'no password', 'password', 'FAIL'),
        ('password 0 PrivateLine1', 'password 7 ******', 'password', 'UNKNOWN'),
        ('line vty 5 15', 'line vty 6 15', 'login', 'FAIL'),
        (' login\nend', ' login local\nend', 'login', 'UNKNOWN'),
        ('PrivateEncoded', 'PrivateEncodedNEW', 'enable_secret', 'UNKNOWN'),
        ('enable secret 5 PrivateEncoded', 'enable password PrivateOther', 'enable_secret', 'FAIL')]:
        startup = _IOS.replace(before, after)
        report = audit(_activity(startup=startup), 2)
        assert report['status'] == status and field in {d['field'] for d in report['differences']}
        assert 'Private' not in json.dumps(report) and report['pending']['authentication']
    split = _IOS.replace('PrivateLine2', 'PrivateDifferent', 1)
    report = audit(_activity(running=split, startup=split), 2)
    assert report['status'] == 'FAIL' and 'Private' not in json.dumps(report)
    assert {r['scope'] for r in report['differences']} == {'line:vty 0 15'}


def test_pka_audit_withdrawals_and_port_state(tmp):
    for extra, field in [('speed 100', 'speed'), ('duplex full', 'duplex'), ('shutdown', 'enabled'),
                         ('switchport port-security violation restrict', 'port_security.violation'),
                         ('switchport mode trunk', 'access_vlan'), ('no switchport port-security', 'port_security'),
                         ('mac address-table static 00:01:00:02:00:03 vlan 73 interface fa0/2',
                          'static_mac.0001.0002.0003')]:
        running = _IOS.replace(' speed auto', ' speed auto\n ' + extra)
        report = audit(_activity(running=running), 2)
        assert report['status'] == 'FAIL' and field in {c['field'] for c in report['differences']}
        assert all(c['phase'] == 'running' for c in report['differences'])
    restored = _IOS.replace(' speed auto', ' speed auto\n shutdown\n no shutdown\n speed 10\n no speed')
    assert audit(_activity(running=restored), 2)['ok']
    broken = _IOS.replace(' speed auto', ' speed unsupported')
    assert audit(_activity(running=broken), 2)['status'] == 'UNKNOWN'


def test_pka_audit_ambiguous_ios_and_override_order(tmp):
    for before, after in [('<LINE>hostname SW9</LINE>', '<LINE>hostname SW9\nno hostname</LINE>'),
                          ('<LINE>hostname SW9</LINE>', '<EXTRA/><LINE>hostname SW9</LINE>'),
                          ('<RUNNINGCONFIG>', '<RUNNINGCONFIG/><RUNNINGCONFIG>'),
                          ('<LINE>interface FastEthernet0/2</LINE>', '<LINE>interface range Fa0/1 - 2</LINE>')]:
        report = audit(_activity(replacements=[(before, after)]), 2)
        assert report['status'] == 'UNKNOWN' and report['differences'][0]['reason']
    reset = _IOS.replace('line con 0', 'default interface fa0/2\nline con 0')
    result = audit(_activity(running=reset), 2)
    assert _row(result, 'access_vlan')['running']['status'] == 'FAIL'
    assert _row(result, 'access_vlan')['startup']['status'] == 'PASS'


def test_pka_audit_physical_ports_and_references(tmp):
    for before, after, field, status in [
        ('192.0.2.7</IP>', '192.0.2.8</IP>', 'ipv4', 'FAIL'),
        ('<SUBNET>255.255.255.0', '<SUBNET>255.255.255.128', 'ipv4', 'FAIL'),
        ('<PORT_GATEWAY>192.0.2.1', '<PORT_GATEWAY>192.0.2.9', 'default_gateway', 'FAIL'),
        ('<PORT_DHCP_ENABLE>false', '<PORT_DHCP_ENABLE>true', 'ipv4', 'FAIL'),
        ('<AUTONEGOTIATEBANDWIDTH>true', '<AUTONEGOTIATEBANDWIDTH>false', 'speed', 'FAIL'),
        ('<POWER>true</POWER>\n        <AUTONEGOTIATE', '<POWER>false</POWER>\n        <AUTONEGOTIATE',
         'enabled', 'FAIL'),
        ('<FROM>save-ref-id:11', '<FROM>save-ref-id:12', 'peer', 'FAIL'),
        ('<FROM>save-ref-id:11', '<FROM>1', 'peer', 'UNKNOWN'),
        ('<PORT>FastEthernet0/2', '<PORT>FastEthernet0/1', 'peer', 'FAIL'),
        ('<PORT>FastEthernet0<', '<PORT>FastEthernet7<', 'peer', 'FAIL'),
        ('<FUNCTIONAL>true', '<FUNCTIONAL>false', 'peer', 'FAIL'),
        ('<NAME>PC8</NAME>', '<NAME>PC7</NAME>', 'ipv4', 'UNKNOWN')]:
        report = audit(_activity(replacements=[(before, after)]), 2)
        assert report['status'] == status and field in {c['field'] for c in report['differences']}, before


def test_pka_audit_bluetooth_dhcp_and_ambiguous_nic(tmp):
    anchor = '<GATEWAY>192.0.2.1</GATEWAY><MODULE>'
    bluetooth = ('<PORT><TYPE>eBluetooth</TYPE><MACADDRESS>0001.0002.0003</MACADDRESS>'
                 '<POWER>false</POWER><IP>192.0.2.86</IP><SUBNET/></PORT>')
    result = audit(_activity(replacements=[(anchor, anchor + bluetooth)]), 2)
    assert result['ok'] and _row(result, 'ipv4', device='PC7')['running']['actual'] == '192.0.2.7/24'
    second_nic = '<PORT><TYPE>eCopperGigabitEthernet</TYPE><POWER>true</POWER><IP/><SUBNET/></PORT>'
    for before, after in ((anchor, anchor + second_nic),
                          ('<IP>192.0.2.7', '<IP/><IP>192.0.2.7'),
                          ('<PORT_GATEWAY>', '<PORT_GATEWAY/><PORT_GATEWAY>')):
        result = audit(_activity(replacements=[(before, after)]), 2)
        assert result['status'] == 'UNKNOWN' and result['differences'][0]['reason']
    dynamic = _activity(page=_PAGE.replace('192.0.2.7/24', 'DHCP'), replacements=[
        ('<PORT_DHCP_ENABLE>false', '<PORT_DHCP_ENABLE>true')])
    report = audit(dynamic, 2)
    assert report['ok'] and _row(report, 'ipv4', device='PC7')['running']['actual'] == 'dhcp'
    assert any('DHCP' in p['action'] for p in report['pending']['connectivity'])


def test_pka_audit_ios_physical_ip_and_role_of_svi(tmp):
    page = '<pre>SW9(config)#int fa0/2\nSW9(config-if)#ip address 198.51.100.4 255.255.255.0</pre>'
    ios = 'interface FastEthernet0/2\n ip address 198.51.100.4 255.255.255.0'
    for ip in ('198.51.100.4', '198.51.100.5'):
        xml = f'<IP>{ip}</IP><SUBNET>255.255.255.0</SUBNET><AUTONEGOTIATEBANDWIDTH>'
        source = _activity(page=page, running=ios, startup=ios, replacements=[('<AUTONEGOTIATEBANDWIDTH>', xml)])
        report = audit(source, 2)
        assert report['ok'] == (ip == '198.51.100.4')
        assert _row(report, 'ipv4')['running']['physical'] == ip + '/24'
    result = audit(_activity(running=_IOS.replace('interface Vlan73', 'interface Vlan73\n shutdown')), 2)
    assert _row(result, 'enabled', 'interface:Vlan73')['running']['status'] == 'FAIL'
    assert _row(result, 'enabled', 'interface:FastEthernet0/2')['status'] == 'PASS'


def test_pka_audit_runtime_has_no_inferred_success(tmp):
    report = audit(_activity(), 2)
    groups = report['pending']
    assert report['ok'] and groups['scoring'] and groups['learning'] and groups['restore']
    assert all(row['status'] == 'UNKNOWN' for items in groups.values() for row in items)
    denied, allowed, conditional = groups['connectivity']
    assert denied['device'] == 'PC8' and denied['expect'] == 'deny' and denied['via'] == 'FastEthernet0/2'
    assert allowed['device'] == 'PC7' and allowed['expect'] == 'allow'
    assert conditional['condition'] == 'mac_table_empty' and conditional['recheck'] == 'mac_table'
    sparse = _IOS.replace(' switchport port-security mac-address sticky 0001.0002.0003\n', '')
    report = audit(_activity(startup=sparse), 2)
    sticky = _row(report, 'port_security.sticky')
    assert report['ok'] and sticky['running']['stored_addresses'] == 1 and sticky['startup']['stored_addresses'] == 0
    assert any(row.get('event') == sticky['event'] for row in report['pending']['restore'])


_STICKY = ' switchport port-security mac-address sticky '
_LEARNED = _STICKY + '0001.0002.0003'
_OTHER = _STICKY + '0001.0002.0004'


def test_pka_audit_sticky_final_peer_and_phase(tmp):
    for legacy in (True, False):
        for phase in ('running', 'startup'):
            source = _activity(legacy=legacy, **{phase: _IOS.replace(_LEARNED, _OTHER)})
            result = audit(source, 2)
            assert result['status'] == 'FAIL' and 'Private' not in json.dumps(result)
            diff, = result['differences']
            assert diff['phase'] == phase and diff['field'] == 'port_security.sticky'
            assert diff['peer'] == 'PC7' and diff['peer_event'] == _row(result, 'peer')['event']
            assert diff['stored_addresses'] == 1 and diff['stored_lines'] == [12]
            assert '网卡' in diff['reason'] and diff['source']['block'] and diff['suggestion']
            saved, = result['persistence']
            assert saved['restore'] == ([diff['event']] if phase == 'startup' else [])
    # 后续移除不同写法的旧记录，以实际网卡地址为准，不从撤销过的静态绑定取值。
    changed = _OTHER + '\n no' + _STICKY + '00:01:00:02:00:04\n' + _STICKY + '02-00-00-00-00-07'
    ios = _IOS.replace(_LEARNED, changed)
    source = _activity(running=ios, startup=ios, replacements=[
        ('<MACADDRESS>0001.0002.0003</MACADDRESS>',
         '<MACADDRESS>0200.0000.0007</MACADDRESS><BIA>0001.0002.0003</BIA>')])
    assert audit(source, 2)['ok']


def test_pka_audit_sticky_uses_connected_nic(tmp):
    anchor = '<GATEWAY>192.0.2.1</GATEWAY><MODULE>'
    extra = '<PORT><TYPE>eCopperFastEthernet</TYPE><MACADDRESS>0200.0000.0007</MACADDRESS></PORT>'
    # 题面只写 NIC 的 IP 项仍有歧义，接线明确指向的物理口可以独立核实。
    for index, status in ((0, 'FAIL'), (1, 'PASS')):
        source = _activity(replacements=[(anchor, anchor + extra),
                                         ('<PORT>FastEthernet0</PORT>', f'<PORT>FastEthernet{index}</PORT>')])
        report = audit(source, 2)
        assert _row(report, 'ipv4', device='PC7')['status'] == 'UNKNOWN'
        sticky = _row(report, 'port_security.sticky')
        assert sticky['running']['status'] == sticky['startup']['status'] == status


def test_pka_audit_sticky_limits_and_duplicates(tmp):
    bare = _PAGE.replace('SW9(config-if)#switchport port-security maximum 1\n', '')
    no_peer = bare.split('<h4>步骤 3.')[0]
    extra = _IOS.replace(_LEARNED, _LEARNED + '\n' + _OTHER)
    higher = ' switchport port-security maximum 2\n'
    for page, prefix, status in [(_PAGE, '', 'FAIL'), (no_peer, '', 'FAIL'),
                                 (no_peer, ' switchport port-security maximum 1\n', 'FAIL'),
                                 (bare, higher + ' no switchport port-security maximum\n', 'FAIL'),
                                 (bare, higher, 'UNKNOWN'), (no_peer, higher, 'UNKNOWN')]:
        ios = extra.replace(_LEARNED, prefix + _LEARNED)
        result = audit(_activity(page=page, running=ios, startup=ios), 2)
        assert result['status'] == status
        for phase in ('running', 'startup'):
            fact = _row(result, 'port_security.sticky')[phase]
            assert fact['status'] == status and fact['stored_addresses'] == 2
            assert fact['maximum'] == (1 if status == 'FAIL' else 2)
            assert ('上限' if status == 'FAIL' else '对端') in fact['reason']
    for same in ('0001.0002.0003', '00:01:00:02:00:03', '000100020003'):
        duplicate = _IOS.replace(_LEARNED, _LEARNED + '\n' + _STICKY + same)
        result = audit(_activity(startup=duplicate), 2)
        diff, = result['differences']
        assert result['status'] == 'FAIL' and '重复' in diff['reason']
        assert diff['stored_addresses'] == diff['maximum'] == 1 and diff['stored_lines'] == [12, 13]


def test_pka_audit_sticky_insufficient_evidence(tmp):
    no_peer = _PAGE.split('<h4>步骤 3.')[0]
    no_limit = _PAGE.replace('SW9(config-if)#switchport port-security maximum 1\n', '')
    unknown = _IOS.replace(_LEARNED, ' switchport port-security maximum unsupported\n' + _LEARNED)
    for source in (_activity(page=no_peer), _activity(page=no_limit, startup=unknown),
                   _activity(replacements=[('<MACADDRESS>0001.0002.0003',
                                            '<TYPE>eBluetooth</TYPE><MACADDRESS>0001.0002.0003')]),
                   _activity(replacements=[('<MACADDRESS>0001.0002.0003</MACADDRESS>', '<BIA>0001.0002.0003</BIA>')]),
                   _activity(replacements=[('<MACADDRESS>0001.0002.0004', '<MACADDRESS>00:01:00:02:00:03')]),
                   _activity(replacements=[('<MACADDRESS>0001.0002.0003', '<MACADDRESS>0000.0000.0000')]),
                   _activity(startup=_IOS.replace(_LEARNED, _STICKY + 'PrivateInvalid'))):
        result = audit(source, 2)
        assert result['status'] == 'UNKNOWN' and not result['ok'] and 'Private' not in json.dumps(result)
        assert _row(result, 'port_security.sticky')['status'] == 'UNKNOWN'
    wrong = audit(_activity(page=no_limit, startup=unknown.replace(_LEARNED, _OTHER)), 2)
    assert wrong['status'] == 'FAIL' and '网卡' in wrong['differences'][0]['reason']
    sparse = _IOS.replace(_LEARNED + '\n', '')
    report = audit(_activity(page=no_peer, running=sparse, startup=sparse), 2)
    assert report['ok'] and report['pending']['learning'] and report['pending']['restore']
