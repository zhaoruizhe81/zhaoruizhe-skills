"""合成双快照夹具。只验证持久化判据，学习与重开仍需实际 PT 证据。"""
import json
from pathlib import Path
import re
from unittest.mock import patch

import pkt_core
from pkt_compose import pka, pka_edit
from pkt_compose.pka_persist import persist
from test_pka_edit import _xml


_ADDRESS = b'0201.0203.AA77'
_OTHER = b'0201.0203.AA88'
_ENABLE = b'<LINE> switchport port-security mac-address sticky</LINE>'
_OBSERVED = b'<LINE> switchport port-security mac-address sticky ' + _ADDRESS + b'</LINE>'


def _network_xml(modern):
    addresses = iter((_OTHER, _ADDRESS) * 2)

    def card(_):
        value = next(addresses).lower()
        return b'<MACADDRESS>' + value + b'</MACADDRESS><BIA>' + value + b'</BIA><IP/>'

    return re.sub(rb'<IP/>', card, _xml(modern))


def _fixtures(tmp, native_index=1, *, fmt='legacy'):
    original, edited, learned = [Path(tmp) / f'{name}.pka' for name in ('source', 'base', 'learned')]
    original.write_bytes(pkt_core.encode_bytes(_network_xml(False), 'legacy'))
    spec = pka_edit.plan(pka.read_activity(original), 1)
    assert pka_edit.apply(original, 1, spec, edited)['verified']
    # 单独构造现代快照，令引用形式和原稿不同。老格式不携带这个扩展标记。
    modern = pka.Activity(pkt_core.encode_bytes(_network_xml(True), fmt))
    spec, xml = pka_edit._prepare(modern, native_index, True)
    assert spec['ok'] and xml.count(_ENABLE) == 2
    xml = xml.replace(_ENABLE, _ENABLE.replace(b'sticky<', b'sticky <') + _OBSERVED, 1)
    xml = xml.replace(b'<LINE>enable secret VisibleC', b'<LINE>enable secret 5 NativeRepresentation', 1)
    xml = xml.replace(b'<OPTIONS/>', b'<OPTIONS><NEW_UUID/></OPTIONS>')
    learned.write_bytes(pkt_core.encode_bytes(xml, fmt))
    return original, edited, learned


def _reject(inputs, dest, **options):
    source, base, native = inputs
    try:
        persist(source, 1, base, native, dest, **options)
    except (ValueError, FileExistsError, pkt_core.PacketTracerError) as exc:
        assert all(key not in str(exc) for key in ('Visible', 'Previous', 'NativeRepresentation', _ADDRESS.decode()))
        return
    raise AssertionError('输入或输出冲突应阻止持久化')


def test_pka_persist_portable_delta_and_redaction(tmp):
    source, base, native = inputs = _fixtures(tmp, 2, fmt='pkt')
    original_bytes = [p.read_bytes() for p in inputs]
    dest = Path(tmp) / 'out' / 'portable.pka'
    with patch.object(pkt_core, 'encode_bytes', side_effect=AssertionError('预演不应生成文件')):
        preview = persist(source, 1, base, native, native_index=2)
    assert preview['ok'] and preview['dry_run'] and preview['output'] is None and not preview['verified']
    assert not dest.parent.exists()
    report = persist(source, 1, base, native, dest, native_index=2)
    assert report['verified'] and report['outside_unchanged'] and report['index'] == 1 and report['native_index'] == 2
    assert report['native_auth_changed'] and report['authentication'] == 'UNKNOWN' and not report['delivery_ready']
    assert report['changes'] == ['RUNNINGCONFIG', 'STARTUPCONFIG']
    text = json.dumps([preview, report]).lower()
    for token in ('visible', 'previous', 'nativerepresentation', 'switchport', '192.0.2.', _ADDRESS.decode().lower()):
        assert token not in text
    before, after = pka.read_activity(base), pka.read_activity(dest)
    assert after.container.format_name == 'legacy' and report['result'] == after.identity()
    assert after.xml.endswith(b'\0') and not after.xml.endswith(b'\0\0')
    assert after.xml == before.xml.replace(_ENABLE, _ENABLE + _OBSERVED)
    assert after.xml.count(_OBSERVED) == 2 and b'NEW_UUID' not in after.xml and b'NativeRepresentation' not in after.xml
    assert [p.read_bytes() for p in inputs] == original_bytes


def test_pka_persist_wrong_source_index_and_edited_identity(tmp):
    source, base, native = inputs = _fixtures(tmp, 2)
    dest = Path(tmp) / 'no.pka'
    for index in (None, 1, 0, -1, True, 3, '2'):
        _reject(inputs, dest, native_index=index)
    for wrong in ((base, source, native), (source, source, native), (source, base, base), (native, base, source)):
        _reject(wrong, dest, native_index=2)
    init = pka.read_activity(base)
    for old, new in ((b'NotVisible', b'changed'), (b'<OPTIONS/>', b'<OPTIONS foo="1"/>'),
                     (b'<LINE> description keep', b'<LINE> description modified'),
                     (b'VisibleA', b'Previous'), (b'<IP>192.0.2.18', b'<IP>192.0.2.21'), (b'\0', b'')):
        assert old in init.xml
        base.write_bytes(pkt_core.encode_bytes(init.xml.replace(old, new, 1), 'legacy'))
        _reject(inputs, dest, native_index=2)
    assert not dest.exists()


def test_pka_persist_missing_duplicate_or_misplaced_learning(tmp):
    inputs = _fixtures(tmp)
    native, dest = inputs[2], Path(tmp) / 'no.pka'
    xml = pka.read_activity(native).xml
    for bad in (b'', _OBSERVED * 2, _OBSERVED + _OBSERVED.replace(_ADDRESS, _OTHER),
                _OBSERVED.replace(_ADDRESS, b''), _OBSERVED.replace(_ADDRESS, _OTHER),
                _OBSERVED.replace(_ADDRESS, b'0000.0000.0000'), _OBSERVED.replace(_ADDRESS, b'not-a-mac'),
                _OBSERVED.replace(_ADDRESS, _ADDRESS + b'\n shutdown'),
                b'<LINE>interface FastEthernet0/1</LINE>' + _OBSERVED,
                b'<LINE>interface FastEthernet0/2</LINE>' + _OBSERVED,
                _OBSERVED + b'<LINE> no switchport port-security mac-address sticky</LINE>',
                _OBSERVED + b'<LINE> switchport port-security maximum 3</LINE>'):
        native.write_bytes(pkt_core.encode_bytes(xml.replace(_OBSERVED, bad), 'legacy'))
        _reject(inputs, dest)
    assert not dest.exists()


def test_pka_persist_native_wiring_vlan_and_auth_conflicts(tmp):
    inputs = _fixtures(tmp)
    native, dest = inputs[2], Path(tmp) / 'no.pka'
    xml = pka.read_activity(native).xml
    for old, new in ((b'<TO>save-ref-id:22', b'<TO>save-ref-id:21'),
                     (b'<PORT>FastEthernet0/2', b'<PORT>FastEthernet0/1'),
                     (b'<TYPE>eStraightThrough', b'<FUNCTIONAL>false</FUNCTIONAL><TYPE>eStraightThrough'),
                     (b'<MACADDRESS>' + _ADDRESS.lower(), b'<MACADDRESS>'),
                     (b'<MACADDRESS>' + _OTHER.lower(), b'<MACADDRESS>' + _ADDRESS.lower()),
                     (b'<BIA>' + _OTHER.lower(), b'<BIA>' + _ADDRESS.lower()),
                     (b'<IP>192.0.2.18', b'<IP>192.0.2.20'), (b'<GATEWAY>192.0.2.1', b'<GATEWAY>192.0.2.8'),
                     (b'number="73"', b'number="77"'), (b'name="VLAN0073"', b'name="drift"'),
                     (b'<LINE> switchport access vlan 73', b'<LINE> switchport access vlan 74'),
                     (b'<LINE> no shutdown', b'<LINE> shutdown'),
                     (b'<LINE> password VisibleB', b'<LINE> password Previous'),
                     (b'<LINE>enable secret 5 NativeRepresentation', b'<LINE>enable secret Previous'),
                     (b'<LINE>enable secret VisibleC', b'<LINE>enable secret Previous'),
                     (b'SW7(config-line)#password VisibleA', b'SW7(config-line)#password Previous'),
                     (b'<PAGE><![CDATA[', b'<PAGE><![CDATA[<p>Changed</p>')):
        assert old in xml
        native.write_bytes(pkt_core.encode_bytes(xml.replace(old, new, 1), 'legacy'))
        _reject(inputs, dest)
    assert not dest.exists()


def test_pka_persist_readback_and_publish_races(tmp):
    source, base, native = inputs = _fixtures(tmp)
    dest = Path(tmp) / 'portable.pka'
    before = [p.read_bytes() for p in inputs]
    for path in (*inputs, dest.with_suffix('.pkt')):
        _reject(inputs, path)
    for corrupt in (base.read_bytes(), native.read_bytes(), b'corrupt'):
        with patch.object(pkt_core, 'encode_bytes', return_value=corrupt):
            _reject(inputs, dest)
    assert not dest.exists() and [p.read_bytes() for p in inputs] == before
    encode = pkt_core.encode_bytes
    for changing in (*inputs, dest):
        def race(*args):
            changing.write_bytes(b'concurrent')
            return encode(*args)

        with patch.object(pkt_core, 'encode_bytes', side_effect=race):
            _reject(inputs, dest)
        assert changing.read_bytes() == b'concurrent'
        if changing != dest:
            assert not dest.exists()
            changing.write_bytes(before[inputs.index(changing)])
