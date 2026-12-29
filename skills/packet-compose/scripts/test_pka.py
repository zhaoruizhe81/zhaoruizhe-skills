"""活动结构和原格式不变量。所有活动都在临时目录现场构造。"""
from __future__ import annotations

from contextlib import redirect_stderr
from io import StringIO
import json
import os
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET

import pkt_core
import pkt_guard
import pkt_surgery
from pkt_compose import pka


def _xml():
    return ('''\ufeff<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE PACKETTRACER5_ACTIVITY>
<!--序言--><?pt option?>
<PACKETTRACER5_ACTIVITY>
 <VERSION>8.2.0.0162</VERSION>
 <PACKETTRACER5><NETWORK><DEVICES><DEVICE><ENGINE><TYPE model="PC-PT">Pc</TYPE>
 </ENGINE></DEVICE></DEVICES><LINKS/></NETWORK></PACKETTRACER5>
 <COMPARISONS><NODE><NODE/><NODE/></NODE></COMPARISONS>
 <INITIALSETUP><NODE/><NODE/></INITIALSETUP>
 <LOCKINGTREE enabled="true"><NODE/></LOCKINGTREE>
 <ACTIVITY PASS="private-attribute"><INSTRUCTIONS>
  <PAGE><![CDATA[字符 <PAGE/> & </ACTIVITY>]]></PAGE><PAGE>文本 &amp; 引号</PAGE>
 </INSTRUCTIONS></ACTIVITY>
 <VARIABLE_MANAGER/><OVERALL_INCOMPLETE_FEEDBACK/>
 <EXTRA key=">">前缀<A/>间隔<A q='>'>第二个</A>尾</EXTRA>
 <EXTRA><A>private-text</A></EXTRA>
</PACKETTRACER5_ACTIVITY><!--结束-->\n''').replace('\n', '\r\n').encode()


def _reject(call, *args, **kwargs):
    try:
        call(*args, **kwargs)
    except (ValueError, pkt_core.PacketTracerError, FileExistsError) as exc:
        return str(exc)
    raise AssertionError(f'{call.__name__} accepted invalid input')


def test_pka_document_offsets_and_unknown_sections(tmp):
    xml = _xml() + b'\0'
    doc = pka.Activity(pkt_core.encode_bytes(xml, 'pkt'))
    report = doc.inspect(tree=True)
    assert report['trailing_nul'] and doc.xml == xml and doc.data == xml[:-1]
    assert report['tree_counts'] == {'COMPARISONS': 3, 'INITIALSETUP': 2, 'LOCKINGTREE': 1}
    assert [s['kind'] for s in report['sections']][-4:] == ['variables', 'feedback', 'unknown', 'unknown']
    assert report['unknown_sections'] == [s['id'] for s in report['sections'][-2:]]
    assert report['snapshots'][0]['models'] == {'PC-PT': 1} and report['snapshots'][0]['role'] is None
    assert 'private-' not in json.dumps(report)
    assert [xml[m['start']:m['end']].decode() for m in report['markup']] == [
        '<?xml version="1.0" encoding="UTF-8"?>', '<!DOCTYPE PACKETTRACER5_ACTIVITY>',
        '<!--序言-->', '<?pt option?>', '<![CDATA[字符 <PAGE/> & </ACTIVITY>]]>', '<!--结束-->']
    plain = list(ET.fromstring(xml[:-1]).iter())
    assert len(plain) == len(report['nodes']) == report['element_count']
    for idx, (elem, row) in enumerate(zip(plain, report['nodes'])):
        assert idx == row['id'] and elem.tag == row['tag']
        node = doc.elements[idx]
        assert (elem.attrib, elem.text, elem.tail) == (node.attrib, node.text, node.tail)
        part = xml[row['start']:row['end']]
        assert part == doc.raw(node) and ET.fromstring(part).tag == elem.tag
        assert doc.inner(node) == xml[row['content_start']:row['content_end']]
        if idx:
            parent = report['nodes'][row['parent']]
            assert parent['content_start'] <= row['start'] < row['end'] <= parent['content_end']
    assert [r['occurrence'] for r in report['nodes'] if r['tag'] == 'A'] == [1, 2, 1]
    assert doc.locate(xml.index('第二个'.encode())).endswith('/EXTRA[1]/A[2]')
    assert doc.locate(1) == 'before-root' and doc.locate(len(xml) - 1) == 'after-root'


def test_pka_verify_first_change_and_format(tmp):
    src, dst = Path(tmp) / '原稿.PKA', Path(tmp) / '回读.pka'
    xml = _xml()
    src.write_bytes(pkt_core.encode_bytes(xml, 'legacy'))
    dst.write_bytes(pkt_core.encode_bytes(xml, 'pkt'))
    diff = pka.verify(src, dst)
    assert not diff['ok'] and diff['same_xml'] and diff['differences'] == [{'field': 'format'}]
    for before, after, location in [('第二个', '修改', '/EXTRA[1]/A[2]'), ('结束', '注释', 'after-root'),
                                    ('字符', '短', '/INSTRUCTIONS[1]/PAGE[1]')]:
        dst.write_bytes(pkt_core.encode_bytes(xml.replace(before.encode(), after.encode()), 'legacy'))
        diff = pka.verify(src, dst)
        assert not diff['ok'] and diff['same_format'] and not diff['same_xml']
        assert diff['differences'][0]['source'].endswith(location)
    dst.write_bytes(pkt_core.encode_bytes(xml + b'\0', 'legacy'))
    change, = pka.verify(src, dst)['differences']
    assert change == {'field': 'xml', 'offset': len(xml), 'source': 'eof', 'result': 'after-root'}


def test_pka_rejects_malformed_structure(tmp):
    xml = _xml()
    for bad in (xml + b'\0\0', xml.replace(b'<A/>', b'<A>\0</A>'), xml.replace(b'<A/>', b'<A>'),
                xml.replace(b'<VERSION>', b'<VERSION>4.1</VERSION><VERSION>'),
                xml.replace(b'8.2.0.0162', b'bad'), xml.replace(b'<LINKS/>', b''),
                xml.replace(b'<LINKS/>', b'<LINKS/><LINKS/>'),
                xml.replace(b'PACKETTRACER5>', b'OTHER>'),
                xml.replace(b'<!DOCTYPE PACKETTRACER5_ACTIVITY>', b'<!DOCTYPE PACKETTRACER5_ACTIVITY []>')):
        _reject(pka.Activity, pkt_core.encode_bytes(bad, 'pkt'))


def test_pka_repack_rechecks_data_before_publishing(tmp):
    src, out = Path(tmp) / 'original.pka', Path(tmp) / 'saved.pka'
    xml = _xml() + b'\0'
    original = pkt_core.encode_bytes(xml, 'pkt')
    src.write_bytes(original)
    for wrong in (pkt_core.encode_bytes(xml[:-1], 'pkt'), pkt_core.encode_bytes(xml, 'legacy'), b'bad'):
        with patch.object(pkt_core, 'encode_bytes', return_value=wrong) as encode:
            _reject(pka.roundtrip, src, out, repack=True)
            encode.assert_called_once_with(xml, 'pkt')
        assert not out.exists() and src.read_bytes() == original
    with patch.object(pkt_core, 'encode_bytes', side_effect=AssertionError('unexpected re-encode')):
        assert pka.roundtrip(src, out)['same_bytes']
    assert out.read_bytes() == original


def test_pka_protects_files_during_publish(tmp):
    src, out = Path(tmp) / 'original.pka', Path(tmp) / 'saved.pka'
    original = pkt_core.encode_bytes(_xml(), 'pkt')
    src.write_bytes(original)
    os.link(src, out)
    _reject(pka.roundtrip, src, out)
    assert src.samefile(out) and src.read_bytes() == original
    out.unlink()

    def concurrent_write(*args):
        out.write_bytes(b'existing')
        return original

    with patch.object(pkt_core, 'encode_bytes', side_effect=concurrent_write):
        _reject(pka.roundtrip, src, out, repack=True)
    assert out.read_bytes() == b'existing' and src.read_bytes() == original


def test_pka_packet_tools_do_not_rewrite_activity(tmp):
    src, dst = Path(tmp) / '活动.pka', Path(tmp) / '改写.pkt'
    xml = _xml().split(b'<?pt option?>')[1].strip()
    raw = pkt_core.encode_bytes(xml, 'pkt')
    src.write_bytes(raw)
    report = pkt_guard._gate_report(src, None)
    assert not report['ok'] and 'pka inspect' in report['error']
    src = src.rename(src.with_suffix('.pkt'))
    stderr = StringIO()
    with redirect_stderr(stderr):
        try:
            pkt_surgery.main(['pkt_surgery.py', 'normalize-ports', str(src), str(dst)])
        except SystemExit as exc:
            assert exc.code == 2
    assert 'pka inspect' in stderr.getvalue() and not dst.exists() and src.read_bytes() == raw
    # 带 XML 声明的活动也可能被改了扩展名，根节点仍需拦截。
    container = pkt_core.decode_bytes(pkt_core.encode_bytes(_xml(), 'pkt'))
    assert 'pka roundtrip' in _reject(pkt_surgery.save, container.xml, dst, container)
    assert not dst.exists()
