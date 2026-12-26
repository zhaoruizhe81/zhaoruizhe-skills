"""原稿返修的定向回归。所有文件均在临时目录中生成。"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch as replace
import xml.etree.ElementTree as ET

from pkt_core import Lab, encode_bytes
from pkt_edit import Fragment
import pkt_surgery as surgery
from pkt_compose import build, layout, native, plan as schema, services, verify


def _fail(message, fn, *args):
    try:
        fn(*args)
    except ValueError as exc:
        assert message in str(exc), str(exc)
    else:
        raise AssertionError(f'{fn.__name__} 未拦截 {message}')


def _save(tmp, xml, name='source.pkt'):
    path = Path(tmp) / name
    path.write_bytes(encode_bytes(xml, 'pkt'))
    return path


def _source(legacy=False):
    version = '6.1.0.0073' if legacy else '9.0.1.0858'
    refs = [str(i) if legacy else f'save-ref-id:{100 + i}' for i in range(3)]
    devices, physical = [], []
    for i, name in enumerate(['SW', 'Peer', 'Client']):
        if i == 0:
            ports = '<PORT><TYPE>eCopperFastEthernet</TYPE></PORT>' * 4
            module = f'<MODULE><SLOT><TYPE>eNonRemovableModule</TYPE><MODULE>{ports}</MODULE></SLOT></MODULE>'
            kind = '<TYPE customModel="Custom" model="2950-24">Switch</TYPE>'
            config = ('<RUNNINGCONFIG><LINE>!</LINE><LINE>hostname SW</LINE><LINE>! note</LINE>'
                      '<LINE> vendor unsupported</LINE><LINE>end</LINE></RUNNINGCONFIG>')
            if not legacy:
                config += '<STARTUPCONFIG><LINE>hostname Boot</LINE></STARTUPCONFIG>'
        else:
            address = ('<IP>10.0.0.2</IP><SUBNET>255.255.255.0</SUBNET>'
                       '<PORT_GATEWAY>10.0.0.1</PORT_GATEWAY><PORT_DNS>10.0.0.3</PORT_DNS>'
                       '<PORT_DHCP_ENABLE>false</PORT_DHCP_ENABLE>') if i == 1 else (
                       '<IP/><SUBNET/><PORT_GATEWAY/><PORT_DNS/><PORT_DHCP_ENABLE>true</PORT_DHCP_ENABLE>')
            module = ('<MODULE><SLOT><TYPE>ePtHostModule</TYPE><MODULE><MODEL>PT-HOST-NM-1CFE</MODEL>'
                      '<PORT><TYPE>eCopperFastEthernet</TYPE><POWER>true</POWER>' + address +
                      '<IPV6_ENABLED>false</IPV6_ENABLED><IPV6_ADDRESSES/></PORT></MODULE></SLOT>'
                      '<PORT><TYPE>eBluetooth</TYPE><POWER>false</POWER><IP/><SUBNET/>'
                      '<PORT_DHCP_ENABLE>true</PORT_DHCP_ENABLE></PORT></MODULE>')
            kind = '<TYPE model="PC-PT">Pc</TYPE>'
            config = ('<GATEWAY>10.0.0.1</GATEWAY><DNS_CLIENT><SERVER_IP>10.0.0.3</SERVER_IP></DNS_CLIENT>'
                      if i == 1 else '<GATEWAY/><DNS_CLIENT><SERVER_IP/></DNS_CLIENT>')
        ref = '' if legacy else f'<SAVE_REF_ID>{refs[i]}</SAVE_REF_ID>'
        devices.append(f'<DEVICE><ENGINE>{kind}<NAME>{name}</NAME><SYS_NAME>{name}</SYS_NAME>'
                       f'<POWER>true</POWER>{ref}{module}{config}<FOREIGN k="1">A&#38;B</FOREIGN></ENGINE>'
                       f'<WORKSPACE><PHYSICAL>Rack,{name}</PHYSICAL><LOGICAL><X>{100 * i + 100}.5</X>'
                       '<Y>200</Y></LOGICAL><PHYSICAL_CPUR><X>100</X></PHYSICAL_CPUR></WORKSPACE></DEVICE>')
        physical.append(f'<NODE><NAME>{name}</NAME></NODE>')
    links = [f'<LINK><TYPE>eCopper</TYPE><CABLE><FUNCTIONAL>true</FUNCTIONAL><FROM>{refs[0]}</FROM>'
             f'<PORT>FastEthernet0/{i}</PORT><TO>{refs[i]}</TO><PORT>FastEthernet0</PORT>'
             '<GEO_VIEW_COLOR>#000000</GEO_VIEW_COLOR><UNRECOGNIZED a="2"/>\n'
             '<TYPE>eStraightThrough</TYPE></CABLE></LINK>' for i in (1, 2)]
    return (f'<PACKETTRACER5><VERSION>{version}</VERSION><NETWORK><DEVICES>{"".join(devices)}</DEVICES>'
            f'<LINKS>{"".join(links)}</LINKS></NETWORK><PHYSICALWORKSPACE>{"".join(physical)}'
            '<NOTES><NOTE uuid="keep"><X>55</X><Y>283</Y><TEXT>R&amp;D</TEXT><Z>40000</Z></NOTE></NOTES>'
            '</PHYSICALWORKSPACE><!-- keep me --><FOREIGN_ROOT/></PACKETTRACER5>').encode()


def test_native_read_and_exact_copy(tmp):
    src = _save(tmp, _source())
    dst = Path(tmp) / 'copy.pkt'
    plan = json.loads(json.dumps(native.read_packet(src)))
    assert plan['target'] == '9.0.1' and plan['flows'] == []
    assert plan['notes'] == [{'x': 55, 'y': 283, 'text': 'R&D'}]
    sw, peer, client = plan['devices']
    assert sw['model'] == '2950-24' and sw['ports'] == [f'FastEthernet0/{i}' for i in range(1, 5)]
    assert sw['ios'][-2:] == [' vendor unsupported', 'end'] and sw['startup'] == ['hostname Boot']
    assert (peer['ip'], peer['gateway'], peer['dns']) == ('10.0.0.2/24', '10.0.0.1', '10.0.0.3')
    assert client['ip'] == 'dhcp' and 'lease' not in client
    info = plan['source']
    assert info['version'] == '9.0.1.0858' and info['sha256'] == sha256(src.read_bytes()).hexdigest()
    assert info['devices']['SW']['custom_model'] == 'Custom'
    assert info['devices']['Peer']['slots'][0]['model'] == 'PT-HOST-NM-1CFE'
    assert info['devices']['Peer']['ports'][1]['type'] == 'eBluetooth'
    assert info['unparsed'] == [{'device': 'SW', 'field': 'ios', 'line': 4, 'command': ' vendor unsupported'}]
    assert {p.rsplit('/', 1)[1] for p in info['unknown']} >= {'FOREIGN', 'FOREIGN_ROOT', 'UNRECOGNIZED'}
    plan['devices'].reverse()
    plan['links'].reverse()
    assert native.patch(src, plan)['changes'] == [] and not dst.exists()
    result = native.patch(src, plan, dst)
    assert result['verified'] and not result['changed'] and dst.read_bytes() == src.read_bytes()
    assert not native.patch(src, plan, dst)['written']


def test_native_layout_preserves_noncoordinates(tmp):
    xml = _source().replace(b'<FUNCTIONAL>true', b'<FUNCTIONAL>false', 1)
    src = _save(tmp, xml)
    dst = Path(tmp) / 'layout.pkt'
    plan = native.read_packet(src)
    assert plan['links'][0]['down'] is True
    plan['devices'][0]['locked'] = True
    moved = layout.arrange(plan, 'star')
    changes = native.patch(src, moved, dst)['changes']
    assert changes and all(c['path'].endswith(('.x', '.y')) for c in changes)
    part = Fragment(xml)
    for item, node in zip(moved['devices'][1:], part.root.findall('NETWORK/DEVICES/DEVICE')[1:]):
        for key in ('x', 'y'):
            field = node.find('WORKSPACE/LOGICAL/' + key.upper())
            if item[key] != float(field.text):
                part.set_text(field, str(item[key]))
    assert surgery.load(dst).xml == part.finish()
    assert native.patch(dst, moved)['changes'] == []


def test_native_patch_stable_ids_and_replay(tmp):
    src = _save(tmp, _source())
    dst, replay = Path(tmp) / 'new.pkt', Path(tmp) / 'again.pkt'
    original = src.read_bytes()
    plan = native.read_packet(src)
    sw, peer, client = plan['devices']
    peer.update(name='甲 & <乙>', ip='10.0.0.3/24', gateway='10.0.0.254', dns='10.0.0.4',
                ipv6='2001:db8::3/64', gateway6='fe80::1', x=67.25, power=False)
    client.update(ip='10.0.0.5/24', gateway='10.0.0.1', dns='10.0.0.4')
    sw['ios'].insert(1, 'description R&D <中文>')
    sw['startup'] = ['!', 'hostname ColdBoot', 'end']
    plan['links'][0].update(type='cross', a='SW:FastEthernet0/4', down=True)
    plan['notes'][0].update(x=211, text='网关 & DNS')
    plan['devices'].reverse()
    plan['links'].reverse()
    copied = deepcopy(plan)
    preview = native.patch(src, plan)
    assert preview['dry_run'] and not dst.exists() and not preview['written']
    result = native.patch(src, plan, dst)
    assert result['verified'] and result['changes'] == preview['changes'] == native.diff(native.read_packet(src), plan)
    assert original == src.read_bytes() and copied == plan
    observed = native.read_packet(dst)
    assert native.diff(plan, observed) == []
    assert observed['devices'][0]['ios'] == sw['ios'] and observed['devices'][0]['startup'] == sw['startup']
    assert observed['links'][0]['a'] == 'SW:FastEthernet0/4' and observed['links'][0]['down']
    xml = surgery.load(dst).xml
    for literal in (b'<UNRECOGNIZED a="2"/>', b'A&#38;B', b'<!-- keep me -->', b'<NOTE uuid="keep">'):
        assert literal in xml
    root = ET.fromstring(xml)
    assert root.findall('PHYSICALWORKSPACE/NODE/NAME')[1].text == '甲 & <乙>'
    engine = root.findall('NETWORK/DEVICES/DEVICE/ENGINE')[1]
    port, bluetooth = engine.findall('.//PORT')
    assert port.findtext('PORT_DNS') == engine.findtext('DNS_CLIENT/SERVER_IP') == peer['dns']
    assert port.findtext('PORT_GATEWAY') == engine.findtext('GATEWAY') == peer['gateway']
    assert port.findtext('POWER') == 'true' and engine.findtext('POWER') == 'false'
    assert not bluetooth.findtext('IP') and bluetooth.findtext('PORT_DHCP_ENABLE') == 'true'
    assert not native.patch(dst, plan, replay)['changed'] and replay.read_bytes() == dst.read_bytes()
    peer.update(ipv6='2001:0DB8:0000::3/64', gateway6='FE80::1')
    assert not native.patch(dst, plan)['changed']


def test_native_legacy_startup_and_dhcp(tmp):
    src = _save(tmp, _source(legacy=True))
    dst = Path(tmp) / 'patched.pkt'
    plan = native.read_packet(src)
    assert plan['target'] == '6.1.0' and not plan['source']['devices']['SW']['has_startup']
    original = plan['devices'][0]['ios'].copy()
    plan['devices'][0]['startup'] = ['hostname saved', 'end']
    plan['devices'][1].update(ip='dhcp', name='NewPeer')
    plan['links'][0]['b'], plan['links'][1]['b'] = plan['links'][1]['b'], plan['links'][0]['b']
    native.patch(src, plan, dst)
    observed = native.read_packet(dst)
    assert observed['devices'][0]['ios'] == original and observed['source']['devices']['SW']['has_startup']
    assert observed['devices'][0]['startup'] == ['hostname saved', 'end']
    peer = observed['devices'][1]
    assert peer['ip'] == 'dhcp' and 'gateway' not in peer and 'dns' not in peer
    assert observed['source']['devices']['NewPeer']['physical'] == 'Rack,NewPeer'
    assert [x['to'] for x in surgery.dump_links(surgery.load(dst).xml)] == ['2', '1']
    assert not native.patch(dst, plan)['changed']


def test_native_diff_after_reassigned_refs(tmp):
    xml = _source()
    for i, name in enumerate((b'SW', b'Peer', b'Client')):
        uid = b'{device-' + str(i).encode() + b'}'
        xml = xml.replace(b'Rack,' + name, b'Rack,' + uid)
        xml = xml.replace(b'<NODE><NAME>' + name, b'<NODE><UUID_STR>' + uid + b'</UUID_STR><NAME>' + name)
    src = _save(tmp, xml)
    dst = Path(tmp) / 'renamed.pkt'
    plan = native.read_packet(src)
    plan['devices'][1]['name'] = 'Workstation'
    assert native.patch(src, plan, dst)['verified']
    saved = surgery.load(dst).xml
    reassigned = _save(tmp, saved.replace(b'save-ref-id:10', b'save-ref-id:30'), 'resaved.pkt')
    read = native.read_packet(reassigned)
    assert not native.diff(plan, read) and not native.diff(read, plan)
    assert native.diff(native.read_packet(src), read) == [
        {'path': 'devices[Peer].name', 'before': 'Peer', 'after': 'Workstation'}]
    _fail('source.sha256', native.patch, reassigned, plan)
    conflict = saved.replace(b'{device-1}', b'{tmp}').replace(b'{device-2}', b'{device-1}')
    bad = native.read_packet(_save(tmp, conflict.replace(b'{tmp}', b'{device-2}'), 'conflict.pkt'))
    _fail('UUID', native.diff, plan, bad)


def test_native_conflicts_and_atomic_failure(tmp):
    src = _save(tmp, _source())
    dst = Path(tmp) / 'protected.pkt'
    plan = native.read_packet(src)
    for path, value, field in [('devices', dict(name='Client'), 'name'), ('devices', dict(x=float('nan')), 'x'),
                               ('devices', dict(id='Peer'), 'id'), ('devices', dict(model='2811'), 'model'),
                               ('links', dict(a='SW:FastEthernet0/9'), '.a'), ('links', dict(id='L2'), 'id'),
                               ('links', dict(a='SW:FastEthernet0/2'), '端口复用')]:
        bad = deepcopy(plan)
        bad[path][0].update(value)
        _fail(field, native.patch, src, bad, dst)
        assert not dst.exists()
    _fail('source', native.patch, src, dict(plan, source={}), dst)
    bad = deepcopy(plan)
    bad['source']['devices']['Peer']['index'] = 0
    _fail('binding', native.patch, src, bad, dst)
    another = _save(tmp, _source().replace(b'FOREIGN_ROOT', b'NEW_FIELD'), 'other.pkt')
    _fail('source.sha256', native.patch, another, plan, dst)
    comment = _save(tmp, _source().replace(b'keep me', b'other edit'), 'other-comment.pkt')
    _fail('source.sha256', native.patch, comment, plan, dst)
    _fail('dst', native.patch, src, plan, src)
    alias = Path(tmp) / 'alias.pkt'
    alias.hardlink_to(src)
    _fail('dst', native.patch, src, plan, alias)
    ambiguous = _save(tmp, _source().replace(b'save-ref-id:101', b'save-ref-id:102'), 'duplicate.pkt')
    _fail('duplicate-save-ref-id', native.read_packet, ambiguous)
    plan['devices'][0]['x'] = 0
    with replace('pkt_compose.patching.save', lambda xml, path, original: path.write_bytes(src.read_bytes())):
        _fail('dst.xml', native.patch, src, plan, dst)
    assert not dst.exists() and surgery.load(src).xml == _source()


def test_native_replay_requires_matching_original(tmp):
    xml = _source().replace(b'<PORT_DNS>10.0.0.3', b'<PORT_DNS>10.0.0.7')
    src = _save(tmp, xml)
    changed = Path(tmp) / 'changed.pkt'
    plan = native.read_packet(src)
    assert any('Peer].dns' in w for w in plan['warnings'])
    plan['devices'][0]['x'] = 251
    assert native.patch(src, plan, changed)['verified']
    assert not native.patch(changed, plan)['changed']
    expected = surgery.load(changed).xml
    assert expected == xml.replace(b'<X>100.5', b'<X>251')
    for original, altered in [(b'keep me', b'other comment'), (b'Rack,Peer', b'OtherRack,Peer'),
                              (b'</RUNNINGCONFIG>', b'<UNKNOWN/></RUNNINGCONFIG>'),
                              (b'<SYS_NAME>Peer', b'<SYS_NAME>new'),
                              (b'<PORT_DNS>10.0.0.7', b'<PORT_DNS>10.0.0.8'),
                              (b'<NODE><NAME>Peer', b'<NODE><NAME>other')]:
        other = _save(tmp, expected.replace(original, altered), 'other.pkt')
        _fail('source.sha256', native.patch, other, plan)
    plan['devices'][1]['dns'] = '10.0.0.10'
    _fail('source.sha256', native.patch, changed, plan)
    _fail('dst', native.patch, src, plan, changed)
    assert surgery.load(changed).xml == expected
    repaired = Path(tmp) / 'fixed.pkt'
    preview = native.patch(src, plan)
    result = native.patch(src, plan, repaired)
    assert result['verified'] and result['warnings'] == preview['warnings']
    assert not any('Peer].dns' in w for w in native.read_packet(repaired)['warnings'])


def test_native_lab_serial_and_service_evidence(tmp):
    lab = Lab()
    lab.prune_seed_devices()
    r = lab.add_device('2811', 'R', 100, 30, install='WIC-1ENET', ios_config=['hostname R', 'end'])
    lab.install_module(r, 'WIC-2T', slot=2)
    other = lab.add_device('1841', 'Other', 400, 30, ios_config=['hostname Other', 'end'])
    lab.link(r, 'Serial0/2/0', other, 'Serial0/0/0', kind='serial', dce=r, clock=64000)
    srv = lab.add_device('Server-PT', 'Server', 550, 300, pc_ip=('10.0.0.4', '255.255.255.0', '10.0.0.1'))
    lab.link(r, 'Ethernet0/0/0', srv, 'FastEthernet0')
    services.apply(lab, srv, {'model': 'Server-PT', 'ip': '10.0.0.4/24',
                               'services': {'http': {'enabled': True, 'page': 'Sample page'}}}, '9.0.1')
    src = Path(tmp) / 'lab.pkt'
    lab.save(str(src))
    plan = native.read_packet(src)
    router, peer, server = plan['devices']
    assert router['modules'] == [{'model': 'WIC-1ENET', 'slot': 0}, {'model': 'WIC-2T', 'slot': 2}]
    assert peer['modules'] == [{'model': 'HWIC-2T', 'slot': 0}]
    assert {'Ethernet0/0/0', 'Serial0/2/0', 'Serial0/2/1'} <= set(router['ports'])
    assert server['services']['http'] == {'enabled': True, 'page': 'Sample page'}
    serial, copper = plan['links']
    assert serial == {'id': 'L1', 'a': 'R:Serial0/2/0', 'b': 'Other:Serial0/0/0', 'type': 'serial',
                      'dce': 'R', 'clock': 64000}
    serial.update(a='Other:Serial0/0/0', b='R:Serial0/2/1')
    copper['type'] = 'cross'
    dst = Path(tmp) / 'wired.pkt'
    native.patch(src, plan, dst)
    xml = surgery.load(dst).xml
    rows = surgery.dump_links(xml)
    assert rows[0]['dce_dev'] == r and rows[0]['dce_port'] == 'Serial0/2/1'
    assert rows[1]['cable_type'] == 'eCrossOver' and rows[1]['geo_view_color'] == '#f7990d'
    assert not native.patch(dst, plan)['changed']
    corrupt = _save(tmp, xml.replace(b'Sample page', b'Other page', 1), 'server.pkt')
    imported = native.read_packet(corrupt)
    assert any('index.html' in w for w in imported['warnings'])
    assert 'services' not in imported['devices'][2]
    imported['devices'][0]['x'] += 30
    assert native.patch(corrupt, imported)['changed']


def test_native_ios_updates_physical_ports(tmp):
    def serial(network, clock):
        return schema.expand({
            'schema': 1, 'id': 'clock', 'target': '8.2.0',
            'devices': [{'id': f'R{i}', 'model': '1841', 'x': i * 300, 'y': 150,
                         'interfaces': {'Serial0/0/0': {'ip': f'{network}.{i}/30', 'encapsulation': 'ppp'}}}
                        for i in (1, 2)],
            'links': [{'id': 'wan', 'a': 'R1:Serial0/0/0', 'b': 'R2:Serial0/0/0',
                       'dce': 'R1', 'clock': clock}]})

    src, dst = Path(tmp) / 'before.pkt', Path(tmp) / 'after.pkt'
    build.generate(serial('10.0.0', 64000), src)
    plan = native.read_packet(src)
    expected = serial('10.8.0', 56000)
    bad = deepcopy(plan)
    bad['links'][0]['clock'] = 56000
    _fail('links[L1].clock', native.patch, src, bad)
    for device, target in zip(plan['devices'], expected['devices']):
        device.update(ios=target['ios'], startup=target['startup'])
    result = native.patch(src, plan, dst)
    assert {'path': 'links[L1].clock', 'before': 64000, 'after': 56000} in result['changes']
    assert verify.verify(expected, dst)['ok']
    assert not native.patch(dst, plan)['changed']
    saved = surgery.load(dst).xml
    wrong = _save(tmp, saved.replace(b'<CLOCKRATE>56000', b'<CLOCKRATE>64000', 1), 'wrong.pkt')
    _fail('ports[Serial0/0/0].clock', native.patch, wrong, plan)


def test_native_gateway_moves_port_power(tmp):
    def gateway(port):
        return schema.expand({
            'schema': 1, 'id': 'gateway', 'target': '8.2.0',
            'devices': [{'id': 'R1', 'model': '1841', 'x': 100, 'y': 100,
                         'interfaces': {port: {'ip': '192.168.47.1/24'}}},
                        {'id': 'SW1', 'model': '2950-24', 'x': 500, 'y': 100}],
            'links': [{'id': 'uplink', 'a': 'R1:' + port, 'b': 'SW1:FastEthernet0/1'}]})

    def router(xml):
        part = Fragment(xml)
        engine = part.root.find('NETWORK/DEVICES/DEVICE/ENGINE')
        ports = [p for p in engine.iter('PORT') if p.findtext('TYPE') == 'eCopperFastEthernet']
        return part, engine, ports

    # PT 回存会省略启用接口的 no shutdown。两只串口的 XML 排在板载口之前。
    generated, dst = Path(tmp) / 'generated.pkt', Path(tmp) / 'moved.pkt'
    build.generate(gateway('FastEthernet0/0'), generated)
    part, engine, ports = router(surgery.load(generated).xml)
    part.set_text(ports[1].find('POWER'), 'false')
    part.replace(next(l for l in engine.findall('RUNNINGCONFIG/LINE') if l.text == ' no shutdown'), b'')
    src = _save(tmp, part.finish())
    plan = native.read_packet(src)
    expected = gateway('FastEthernet0/1')
    r = plan['devices'][0]
    r['startup'] = expected['devices'][0]['startup']
    boot = Path(tmp) / 'boot.pkt'
    assert native.patch(src, plan, boot)['verified']
    before = plan['source']['devices']['R1']['ports']
    assert native.read_packet(boot)['source']['devices']['R1']['ports'] == before
    r['ios'] = expected['devices'][0]['ios']
    plan['links'][0]['a'] = 'R1:FastEthernet0/1'
    assert native.patch(src, plan, dst)['verified']
    part, engine, ports = router(surgery.load(dst).xml)
    assert [(p.findtext('POWER'), p.findtext('IP')) for p in ports] == [('false', ''), ('true', '192.168.47.1')]
    assert engine.findtext('POWER') == 'true' and verify.verify(expected, dst)['ok']
    back = native.read_packet(dst)['source']['devices']
    assert back['R1']['ports'][:2] == before[:2] and back['SW1']['ports'] == plan['source']['devices']['SW1']['ports']
    assert not native.patch(dst, plan)['changed']
    part.set_text(ports[1].find('POWER'), 'false')
    wrong = _save(tmp, part.finish(), 'stale-power.pkt')
    _fail('ports[FastEthernet0/1].power', native.patch, wrong, plan)
    r['ios'] = [line for line in r['ios'] if line != ' no shutdown']
    implicit = Path(tmp) / 'implicit.pkt'
    assert native.patch(src, plan, implicit)['verified']
    assert router(surgery.load(implicit).xml)[2][1].findtext('POWER') == 'true'


def test_native_ambiguous_power_is_not_written(tmp):
    dst = Path(tmp) / 'no-output.pkt'
    for power, message in [(b'', 'POWER'), (b'<POWER>true</POWER><POWER>false</POWER>', 'ambiguous PORT/POWER')]:
        xml = _source().replace(b'</PORT>', power + b'</PORT>', 1)
        src = _save(tmp, xml)
        plan = native.read_packet(src)
        plan['devices'][0]['ios'] = ['int Fa0/1', ' shut', '!']
        _fail(message, native.patch, src, plan, dst)
        assert not dst.exists()
    for port in ('Fa0/99', 'range Fa0/1 - 3'):
        plan['devices'][0]['ios'] = ['interface ' + port, ' no shut']
        _fail('唯一物理端口', native.patch, src, plan, dst)
    plan['devices'][0]['ios'] = ['interface Vlan1', ' shutdown', 'interface Fa0/1.10', ' no shut']
    assert native.patch(src, plan, dst)['verified']
    assert native.read_packet(dst)['source']['devices']['SW']['ports'] == plan['source']['devices']['SW']['ports']


def test_native_cable_only_port_is_not_hardware(tmp):
    xml = _source(legacy=True).replace(b'FastEthernet0/1</PORT>', b'FastEthernet0/99</PORT>')
    src = _save(tmp, xml)
    plan = native.read_packet(src)
    assert plan['source']['devices']['SW']['unconfirmed_ports'] == ['FastEthernet0/99']
    assert plan['source']['devices']['Peer']['unconfirmed_ports'] == []
    assert 'FastEthernet0/99' not in plan['devices'][0]['ports']
    assert plan['links'][0]['a'] == 'SW:FastEthernet0/99' and any('FastEthernet0/99' in w for w in plan['warnings'])
    plan['devices'][0]['x'] = 137
    moved = Path(tmp) / 'layout.pkt'
    assert native.patch(src, plan, moved)['verified']
    assert surgery.load(moved).xml == xml.replace(b'<X>100.5', b'<X>137')
    plan['links'][0]['type'] = 'cross'
    _fail('未由模块确认', native.patch, src, plan)
    plan['links'][0]['a'] = 'SW:FastEthernet0/1'
    plan['links'][1]['a'] = 'SW:FastEthernet0/99'
    _fail('links[L2].a', native.patch, src, plan)
    plan['links'][1]['a'] = 'SW:FastEthernet0/2'
    repaired = Path(tmp) / 'fixed.pkt'
    assert native.patch(src, plan, repaired)['verified']
    assert native.read_packet(repaired)['source']['devices']['SW']['unconfirmed_ports'] == []
    assert not native.patch(repaired, plan)['changed']


def test_native_vlan_table_diff_and_guard(tmp):
    default = b'<VLAN number="1" name="default"/><VLAN number="1002" name="fddi-default"/>'
    staff = b'<VLAN number="10" name="Staff" rspan="0"/>'
    table = b'<VLANS>' + default + staff + b'</VLANS>'
    xml = _source().replace(b'<RUNNINGCONFIG>', table + b'<RUNNINGCONFIG>')
    xml = xml.replace(b'<LINE>end</LINE>', b'<LINE>interface Fa0/1</LINE><LINE> switchport access vlan 10</LINE>')
    xml = xml.replace(b'hostname Boot</LINE>', b'vlan 10</LINE><LINE> name Staff</LINE>')
    src = _save(tmp, xml)
    plan = native.read_packet(src)
    assert plan['source']['devices']['SW']['vlan_table'] == {'1': 'default', '1002': 'fddi-default', '10': 'Staff'}
    empty = native.read_packet(_save(tmp, xml.replace(table, b'<VLANS/>'), 'empty.pkt'))
    absent = native.read_packet(_save(tmp, xml.replace(table, b''), 'absent.pkt'))
    assert empty['source']['devices']['SW']['vlan_table'] == {} and 'vlan_table' not in absent['source']['devices']['SW']
    assert native.diff(empty, absent) == [{'path': 'devices[SW].vlan_table', 'before': {}, 'after': None}]
    for value, expected in [(b'', None), (staff.replace(b'Staff', b'Visitors'), 'Visitors')]:
        faulty = _save(tmp, xml.replace(staff, value), 'faulty.pkt')
        changed = native.read_packet(faulty)
        assert native.diff(plan, changed) == [{'path': 'devices[SW].vlan_table[10]', 'before': 'Staff', 'after': expected}]
        changed['devices'][0]['x'] = 250
        _fail('vlan_table[10]', native.patch, faulty, changed)
    plan['devices'][0]['name'] = 'Core'
    dst = Path(tmp) / 'renamed.pkt'
    assert native.patch(src, plan, dst)['verified'] and table in surgery.load(dst).xml
    assert not native.diff(plan, native.read_packet(dst))
    changed = _save(tmp, surgery.load(dst).xml.replace(staff, b''), 'renamed-bad.pkt')
    assert native.diff(plan, native.read_packet(changed))[0]['path'] == 'devices[SW].vlan_table[10]'
    _fail('vlan_table[10]', native.patch, changed, plan)
    for command in [['vlan 10', ' name Other'], ['no vlan 10'], ['interface Fa0/1', ' switchport access vlan 99']]:
        plan['devices'][0]['ios'] = command
        _fail('vlan_table', native.patch, src, plan)


def test_native_design_diff_and_wireless(tmp):
    expanded = schema.expand({
        'schema': 1, 'id': 'cross-format', 'target': '9.0.1',
        'devices': [{'id': 'switch', 'name': 'SW', 'model': '2950-24', 'x': 300, 'y': 300,
                     'vlans': [{'id': 10, 'name': 'Staff'}], 'interfaces': {'FastEthernet0/1': {'access': 10}}},
                    {'id': 'user', 'name': 'PC A', 'model': 'PC-PT', 'x': 600, 'y': 300,
                     'ip': '192.168.40.3/24', 'gateway': '192.168.40.1'},
                    {'id': 'wifi', 'model': 'Laptop-PT', 'x': 900, 'y': 300,
                     'wireless': {'ssid': 'demo'}, 'ip': 'dhcp'}],
        'links': [{'id': 'access', 'a': 'switch:FastEthernet0/1', 'b': 'user:FastEthernet0'}]})
    src = Path(tmp) / 'base.pkt'
    build.generate(expanded, src)
    read = native.read_packet(src)
    assert read['source']['devices']['SW']['vlan_table']['10'] == 'Staff'
    assert not native.diff(expanded, read) and not native.diff(read, expanded)
    for removed in ([' name Staff'], ['vlan 10', ' name Staff']):
        bad = deepcopy(read)
        switch = bad['devices'][0]
        switch['ios'] = [line for line in switch['ios'] if line not in removed]
        _fail('vlan_table[10]', native.patch, src, bad)
    assert read['devices'][2]['ports'] == ['Wireless0']
    read['devices'][2].update(ip='192.168.40.4/24', gateway='192.168.40.1', dns='192.168.40.2')
    read['links'][0]['a'] = 'SW:FastEthernet0/4'
    observed = native.diff(expanded, read)
    assert {c['path'] for c in observed} == {'links[access].a', 'devices[wifi].ip',
                                              'devices[wifi].gateway', 'devices[wifi].dns'}
    dst = Path(tmp) / 'new.pkt'
    native.patch(src, read, dst)
    assert not native.patch(dst, read)['changed']
    xml = surgery.load(dst).xml
    host = ET.fromstring(surgery.block_of(xml, 'wifi'))
    for profile in host.findall('ENGINE/WIRELESS_CLIENT/*/WIRELESS_PROFILE'):
        assert profile.findtext('IP_ADDRESS') == '192.168.40.4'
        assert profile.findtext('DHCP_ENABLED') == '0'
