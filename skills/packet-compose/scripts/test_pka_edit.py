"""仅在现场构造的活动中测试快照隔离、可见题面编译和发布条件。"""
from copy import deepcopy
import json
from pathlib import Path
from unittest.mock import patch

import pkt_core
from pkt_compose import pka, pka_edit


_PAGE = '''<p>将 PC7 的 IP 地址设置为 192.0.2.18/26，默认网关为 192.0.2.1。
将 PC8 的 IP 地址设置为 192.0.2.19/26，默认网关为 192.0.2.1。</p>
<pre>SW7#delete flash:vlan.dat
SW7#erase startup-config
SW7#reload
SW7(config)#hostname SW7
SW7(config)#line con 0
SW7(config-line)#password VisibleA
SW7(config-line)#login
SW7(config)#line vty 0 9
SW7(config-line)#password VisibleB
SW7(config-line)#login
SW7(config)#enable secret VisibleC
SW7(config)#vlan 73
SW7(config)#interface vlan 73
SW7(config-if)#ip address 192.0.2.1 255.255.255.192
SW7(config-if)#no shutdown
SW7(config)#ip default-gateway 192.0.2.62
SW7(config)#interface fa0/1
SW7(config-if)#switchport access vlan 73
SW7(config)#interface fa0/2
SW7(config-if)#switchport access vlan 73
SW7(config-if)#speed 10
SW7(config-if)#duplex half
SW7(config-if)#no speed
SW7(config-if)#no duplex
SW7(config)#mac-address-table static 0011.2233.4455 vlan 73 interface fa0/2
SW7(config)#no mac-address-table static 0011.2233.4455 vlan 73 interface fa0/2
SW7#copy run start
SW7(config)#interface fa0/2
SW7(config-if)#switchport mode access
SW7(config-if)#switchport port-security
SW7(config-if)#switchport port-security maximum 3
SW7(config-if)#switchport port-security violation shutdown
SW7(config-if)#switchport port-security mac-address sticky
SW7(config-if)#switchport port-security maximum 1
SW7(config-if)#no shutdown</pre>
<p>临时将 PC8 连接到端口 Fa0/2。重新连接 PC7 与 Fa0/2。</p>
<pre hidden>SW7(config)#enable secret HiddenValue</pre>'''


def _xml(modern=False, page=_PAGE):
    root, version = ('PACKETTRACER5', '8.2.0.0162') if modern else ('PACKETTRACER', '4.1')

    def ref(index):
        return 'save-ref-id:' + str(index + 20) if modern else str(index)

    def device(index, name, body):
        kind = '<TYPE model="PC-PT">Pc</TYPE>' if index else '<TYPE model="2960-24TT">Switch</TYPE>'
        identity = f'<SAVE_REF_ID>{ref(index)}</SAVE_REF_ID>' if modern else ''
        return (f'<DEVICE><ENGINE>{kind}<NAME>{name}</NAME>{identity}<POWER>true</POWER>{body}'
                '<UNTOUCHED id="中文">保留 &amp; 原文</UNTOUCHED></ENGINE><WORKSPACE/></DEVICE>')

    table = ('<VLANS><VLAN name="default" number="1"/><VLAN name="old" number="31"/>'
             '<VLAN name="reserved" number="1002"/></VLANS>')
    if modern:
        table = table.replace('<VLAN name', '<VLAN rspan="0" name')
    lines = ['version 12.2', 'hostname Switch', '!', 'interface FastEthernet0/1', ' description keep', '!',
             'interface FastEthernet0/2', ' shutdown', ' speed 10', ' duplex half', ' switchport access vlan 31',
             ' switchport port-security maximum 3', '!', 'interface Vlan1', ' no ip address', ' shutdown', '!',
             'mac address-table static 0011.2233.4455 vlan 73 interface FastEthernet0/2', '!',
             'line con 0', ' password Previous', '!', 'line vty 0 4', ' login', 'line vty 5 9', ' login', '!', 'end']
    running = ''.join(f'<LINE>{line}</LINE>' for line in lines)
    switch = device(0, 'SW7', f'''<MODULE><PORT><TYPE>eCopperFastEthernet</TYPE></PORT>
        <PORT><TYPE>eCopperFastEthernet</TYPE><POWER>false</POWER>
        <AUTONEGOTIATEDUPLEX>false</AUTONEGOTIATEDUPLEX><AUTONEGOTIATEBANDWIDTH>false</AUTONEGOTIATEBANDWIDTH>
        </PORT></MODULE><SYS_NAME>Switch</SYS_NAME><RUNNINGCONFIG>{running}</RUNNINGCONFIG><STARTUPCONFIG/>
        <FILE_MANAGER><FILE><FILES><FILE><NAME>vlan.dat</NAME><FILE_CONTENT><VLAN_COUNT>3</VLAN_COUNT>
        {table}<VTP untouched="yes"/></FILE_CONTENT></FILE></FILES></FILE></FILE_MANAGER>{table}''')
    secondary = '<PORT_DHCP_ENABLE>true</PORT_DHCP_ENABLE><PORT_GATEWAY/>' if modern else ''
    nic = 'FastEthernet0' if modern else 'FastEthernet'
    pc = f'''<MODULE><PORT><TYPE>eCopperFastEthernet</TYPE><POWER>true</POWER>
             <IP/><SUBNET/>{secondary}</PORT></MODULE><GATEWAY/><DNS_CLIENT><SERVER_IP>192.0.2.17</SERVER_IP></DNS_CLIENT>
             <DHCP_CLIENT><PORT_DATA_MAP><PORT_DATA_ENTRY><PORT>{nic}</PORT></PORT_DATA_ENTRY></PORT_DATA_MAP></DHCP_CLIENT>'''
    a, b = '<PORT>FastEthernet0/2</PORT>', f'<PORT>{nic}</PORT>'
    ends = (f'<FROM>{ref(0)}</FROM>{a}<TO>{ref(2)}</TO>{b}' if modern else
            f'<FROM>{ref(2)}</FROM>{b}<TO>{ref(0)}</TO>{a}')
    net = f'''<{root}><VERSION>{version}</VERSION><NETWORK><DEVICES>{switch}
        {device(1, 'PC8', pc)}{device(2, 'PC7', pc)}</DEVICES><LINKS><LINK><TYPE>eCopper</TYPE>
        <CABLE>{ends}<TYPE>eStraightThrough</TYPE></CABLE></LINK></LINKS></NETWORK><OPTIONS/></{root}>'''
    xml = f'''<?xml version="1.0" encoding="UTF-8"?><{root}_ACTIVITY><VERSION>{version}</VERSION>
        {net}<!--独立样本--><LOCKINGTREE><NODE/></LOCKINGTREE>{net}<COMPARISONS><NODE>NotVisible</NODE></COMPARISONS>
        <ACTIVITY><INSTRUCTIONS><PAGE><![CDATA[{page}]]></PAGE></INSTRUCTIONS></ACTIVITY>
        <PRESERVED foo=">"/></{root}_ACTIVITY><!--尾部-->\n'''
    return xml.encode() + (b'' if modern else b'\0')


def _source(tmp, xml=None, modern=False):
    src = Path(tmp) / '原稿.pka'
    src.write_bytes(pkt_core.encode_bytes(_xml(modern) if xml is None else xml, 'pkt' if modern else 'legacy'))
    return src, pka.read_activity(src)


def _reject(call, *args, **kwargs):
    try:
        call(*args, **kwargs)
    except (ValueError, FileExistsError, pkt_core.PacketTracerError) as exc:
        assert not any(token in str(exc) for token in ('Visible', 'Previous', 'HiddenValue'))
        return
    raise AssertionError('应拒绝不匹配的规划或输出路径')


def _outside(activity, index):
    start, _, _, end = activity.bounds(activity.snapshots[index - 1].find('NETWORK/DEVICES'))
    return activity.xml[:start], activity.xml[end:]


def test_pka_edit_preview_redaction_and_json_roundtrip(tmp):
    src, doc = _source(tmp)
    with patch.object(pkt_core, 'encode_bytes', side_effect=AssertionError('预览不应写出容器')):
        spec = pka_edit.plan(doc, 2)
        assert spec['ok'] and spec['changed'] and spec['summary']['changed_devices'] == 3
        assert spec['snapshot']['index'] == 2 and spec['source'] == doc.identity()
        assert {r['field'].split('.')[0] for r in spec['final']['absent']} == {'speed', 'duplex', 'static_mac'}
        assert spec['runtime'][0]['peer'] == 'PC7' and spec['runtime'][0]['status'] == 'UNKNOWN'
        assert spec['persistence'][0]['not_confirmed_saved'] and spec['temporary']
        for kind in spec['final'].values():
            for row in kind:
                assert spec['provenance'][row['event']]['block']
        decoded = json.loads(json.dumps(spec, sort_keys=True))
        report = pka_edit.apply(src, 2, decoded)
        assert report == pka_edit.apply(doc, 2, decoded)
        assert report['dry_run'] and not report['verified'] and report['changes'] == spec['changes']
        assert set(Path(tmp).iterdir()) == {src} and src.read_bytes() == doc.container.raw
        for token in ('Visible', 'HiddenValue', 'Previous', 'NotVisible', '<LINE>'):
            assert token not in json.dumps([spec, report])


def test_pka_edit_selected_devices_only_and_idempotence(tmp):
    for modern, index in ((False, 2), (True, 1)):
        src, doc = _source(tmp, modern=modern)
        spec = pka_edit.plan(doc, index)
        dest = Path(tmp) / 'work' / f'{index}.PKA'
        report = pka_edit.apply(src, index, spec, dest)
        saved = pka.read_activity(dest)
        assert report['verified'] and report['outside_unchanged'] and report['result'] == saved.identity()
        assert _outside(doc, index) == _outside(saved, index) and src.read_bytes() == doc.container.raw
        assert saved.container.format_name == doc.container.format_name and saved.xml.endswith(b'\0') != modern
        assert not saved.xml.endswith(b'\0\0') and saved.xml.count('保留 &amp; 原文'.encode()) == 6
        sw, other, pc = saved.snapshots[index - 1].findall('NETWORK/DEVICES/DEVICE/ENGINE')
        for host, last in ((other, 19), (pc, 18)):
            port = host.find('MODULE/PORT')
            assert (port.findtext('IP'), port.findtext('SUBNET')) == (f'192.0.2.{last}', '255.255.255.192')
            assert host.findtext('GATEWAY') == '192.0.2.1' and host.findtext('DNS_CLIENT/SERVER_IP') == '192.0.2.17'
            assert port.findtext('PORT_GATEWAY') == ('192.0.2.1' if modern else None)
            assert port.findtext('PORT_DHCP_ENABLE') == ('false' if modern else None)
            assert not host.findall('DHCP_CLIENT/PORT_DATA_MAP/PORT_DATA_ENTRY')
        assert sw.findtext('SYS_NAME') == 'SW7'
        saved_spec = pka_edit.plan(saved, index)
        assert saved_spec['ok'] and not saved_spec['changed'] and not saved_spec['changes']
        second = dest.with_name(f'copy-{index}.pka')
        assert pka_edit.apply(dest, index, saved_spec, second)['verified']
        assert dest.read_bytes() == second.read_bytes()


def test_pka_edit_native_vlan_ios_and_withdrawals(tmp):
    src, doc = _source(tmp, modern=True)
    dest = Path(tmp) / 'edited.pka'
    assert pka_edit.apply(src, 1, pka_edit.plan(doc, 1), dest)['ok']
    saved = pka.read_activity(dest)
    switch = saved.snapshots[0].find('NETWORK/DEVICES/DEVICE/ENGINE')
    flash = switch.find('FILE_MANAGER//FILE/FILE_CONTENT')
    assert flash.findtext('VLAN_COUNT') == '3' and flash.find('VTP').get('untouched') == 'yes'
    assert [v.attrib for v in flash.find('VLANS')] == [v.attrib for v in switch.find('VLANS')]
    assert {v.get('number') for v in switch.find('VLANS')} == {'1', '73', '1002'}
    assert switch.find("VLANS/VLAN[@number='73']").get('rspan') == '0'
    port = switch.findall('MODULE/PORT')[1]
    assert all(port.findtext(k) == 'true' for k in ('POWER', 'AUTONEGOTIATEDUPLEX', 'AUTONEGOTIATEBANDWIDTH'))
    lines = [n.text for n in switch.find('RUNNINGCONFIG')]
    assert lines == [n.text for n in switch.find('STARTUPCONFIG')]
    assert lines.count(' password VisibleB') == 2 and lines.count(' password VisibleA') == 1
    assert lines.count(' login') == 3 and 'enable secret VisibleC' in lines and ' description keep' in lines
    assert lines.count(' switchport access vlan 73') == 2 and ' switchport access vlan 31' not in lines
    assert ' ip address 192.0.2.1 255.255.255.192' in lines and 'ip default-gateway 192.0.2.62' in lines
    assert ' switchport port-security maximum 1' in lines and ' switchport port-security mac-address sticky' in lines
    assert lines.index(' switchport mode access') < lines.index(' switchport port-security')
    assert not any(x in '\n'.join(lines) for x in (' speed ', ' duplex ', 'static ', 'maximum 3', 'Previous',
                                                 'HiddenValue', 'mac-address sticky ', 'reload', 'erase '))


def test_pka_edit_persist_choice_and_missing_startup(tmp):
    src, doc = _source(tmp, _xml().replace(b'<STARTUPCONFIG/>', b''))
    spec = pka_edit.plan(doc, 2)
    for persist in (False, True):
        dest = Path(tmp) / f'{persist}.pka'
        report = pka_edit.apply(src, 2, spec, dest, persist=persist)
        assert report['persist'] is persist and report['verified']
        saved = pka.read_activity(dest)
        switch = saved.snapshots[1].find('NETWORK/DEVICES/DEVICE/ENGINE')
        assert (switch.find('STARTUPCONFIG') is not None) is persist
        assert (switch.find("FILE_MANAGER//VLANS/VLAN[@number='73']") is not None) is persist
        assert switch.find("VLANS/VLAN[@number='73']") is not None
        if not persist:
            old = doc.snapshots[1].find('NETWORK/DEVICES/DEVICE/ENGINE/FILE_MANAGER')
            assert saved.raw(switch.find('FILE_MANAGER')) == doc.raw(old)


def test_pka_edit_no_inferred_gateway_or_vlan_reset(tmp):
    body = _PAGE.replace('，默认网关为 192.0.2.1', '').replace('SW7#delete flash:vlan.dat', '')
    src, doc = _source(tmp, _xml(page=body).replace(b'<GATEWAY/>', b'<GATEWAY>192.0.2.8</GATEWAY>'))
    dest = Path(tmp) / 'kept.pka'
    assert pka_edit.apply(src, 1, pka_edit.plan(doc, 1), dest)['verified']
    sw, pc, _ = pka.read_activity(dest).snapshots[0].findall('NETWORK/DEVICES/DEVICE/ENGINE')
    assert sw.find("VLANS/VLAN[@number='31']") is not None
    assert sw.findtext('FILE_MANAGER//VLAN_COUNT') == '4' and pc.findtext('GATEWAY') == '192.0.2.8'


def test_pka_edit_rejects_stale_or_changed_plan(tmp):
    src, doc = _source(tmp)
    dest = Path(tmp) / 'untouched.pka'
    spec = pka_edit.plan(doc, 1)
    for bad in (0, -1, 3, True, '1', None):
        _reject(pka_edit.plan, doc, bad)
    assert spec['snapshot']['sha256'] == pka_edit.plan(doc, 2)['snapshot']['sha256']
    _reject(pka_edit.apply, src, 2, spec, dest)
    for key in ('snapshot', 'final', 'origin', 'schema', 'provenance'):
        bad = deepcopy(spec)
        if key == 'snapshot':
            bad[key]['sha256'] = '0' * 64
        elif key == 'final':
            bad[key]['configuration'][0]['value'] = '192.0.2.99/24'
        elif key == 'provenance':
            row = next(r for r in bad['final']['configuration'] if r['field'] == 'password')
            bad[key][row['event']]['block'] = 'p1-b99'
        else:
            bad[key] = True
        _reject(pka_edit.apply, src, 1, bad, dest)
    src.write_bytes(pkt_core.encode_bytes(doc.xml.replace(b'NotVisible', b'Changed'), 'legacy'))
    _reject(pka_edit.apply, src, 1, spec, dest)
    assert not dest.exists()


def test_pka_edit_unknown_conflict_wires_and_structures(tmp):
    xml = _xml()
    dest = Path(tmp) / 'untouched.pka'
    for before, after in ((b'<FROM>2', b'<FROM>1'), (b'<FROM>2', b'<FROM>8'),
                          (b'<PORT>FastEthernet</PORT>', b'<PORT>FastEthernet4</PORT>'),
                          (b'<TYPE>eStraightThrough', b'<FUNCTIONAL>false</FUNCTIONAL><TYPE>eStraightThrough'),
                          (b'<NAME>PC8', b'<NAME>PC7'), (b'<NAME>PC8', b'<NAME>PC9'),
                          (b'<RUNNINGCONFIG>', b'<RUNNINGCONFIG><EXTRA/>'),
                          (b'<IP/>', b'<IP/><IP/>'), (b'<TYPE>eCopperFastEthernet</TYPE>', b'<TYPE>unknown</TYPE>'),
                          (b'#line vty 0 9', b'#line vty 0 6'), (b'#password VisibleA', b'#password 7 VisibleA'),
                          (b'#hostname SW7', b'#unsupported test'), (b'#vlan 73', b'#vlan 71')):
        assert before in xml
        src, doc = _source(tmp, xml.replace(before, after))
        spec = pka_edit.plan(doc, 1)
        assert spec['status'] == 'UNKNOWN' and spec['review'] and not spec['changed']
        assert 'Visible' not in json.dumps(spec)
        assert not pka_edit.apply(src, 1, spec, dest)['ok']
        assert src.read_bytes() == doc.container.raw and not dest.exists()


def test_pka_edit_incompatible_existing_config_is_not_erased(tmp):
    xml = _xml()
    for before, after in ((b'<RUNNINGCONFIG>', b'<RUNNINGCONFIG><!--extension-->'),
                          (b'<RUNNINGCONFIG>', b'<RUNNINGCONFIG><LINE>banner motd #</LINE>'),
                          (b'<LINE> shutdown', b'<LINE> switchport port-security mac-address sticky 0000.1111.2222'),
                          (b'<LINE> description keep', b'<LINE> switchport mode trunk'),
                          (b'<FILE_MANAGER>', b'<FILE_MANAGER><FILE><NAME>vlan.dat</NAME></FILE>'),
                          (b'<VLAN name="default"', b'<VLAN name="different"')):
        src, doc = _source(tmp, xml.replace(before, after, 1))
        spec = pka_edit.plan(doc, 1)
        assert spec['status'] == 'UNKNOWN' and spec['review'][0]['code'] == 'unsupported-edit'
        assert '0000.1111.2222' not in json.dumps(spec)
        assert src.read_bytes() == doc.container.raw


def test_pka_edit_visible_special_characters_and_missing_fields(tmp):
    page = _PAGE.replace('VisibleC', 'Visible&amp;&lt;C')
    xml = _xml(page=page).replace(b'<GATEWAY/>', b'')
    src, doc = _source(tmp, xml)
    spec = pka_edit.plan(doc, 1)
    assert spec['ok'] and 'Visible' not in json.dumps(spec)
    out = Path(tmp) / 'edited.pka'
    report = pka_edit.apply(src, 1, spec, out)
    assert report['verified'] and 'Visible' not in json.dumps(report)
    sw, _, pc = pka.read_activity(out).snapshots[0].findall('NETWORK/DEVICES/DEVICE/ENGINE')
    assert 'enable secret Visible&<C' in [line.text for line in sw.find('RUNNINGCONFIG')]
    assert pc.findtext('GATEWAY') == '192.0.2.1'


def test_pka_edit_publish_rechecks_and_protects_paths(tmp):
    src, doc = _source(tmp)
    spec = pka_edit.plan(doc, 1)
    dest = Path(tmp) / 'edited.pka'
    _reject(pka_edit.apply, src, 1, spec, src)
    _reject(pka_edit.apply, src, 1, spec, dest.with_suffix('.pkt'))
    _reject(pka_edit.apply, doc, 1, spec, dest)
    for wrong in (doc.container.raw, pkt_core.encode_bytes(doc.xml.rstrip(b'\0'), 'legacy'), b'bad'):
        with patch.object(pkt_core, 'encode_bytes', return_value=wrong):
            _reject(pka_edit.apply, src, 1, spec, dest)
        assert not dest.exists() and src.read_bytes() == doc.container.raw
    encode = pkt_core.encode_bytes

    def race(*args):
        src.write_bytes(b'concurrent')
        return encode(*args)

    with patch.object(pkt_core, 'encode_bytes', side_effect=race):
        _reject(pka_edit.apply, src, 1, spec, dest)
    assert not dest.exists() and src.read_bytes() == b'concurrent'
    src.write_bytes(doc.container.raw)
    dest.symlink_to(Path(tmp) / 'missing')
    _reject(pka_edit.apply, src, 1, spec, dest)
    assert dest.is_symlink() and not dest.exists()
