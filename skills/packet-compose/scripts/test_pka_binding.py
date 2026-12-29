"""用两个同构快照检验定位、命令间的原稿绑定以及范围保护。"""
from hashlib import sha256
import json
from pathlib import Path

import pkt_core
from pkt_compose import pka_binding
from test_pka_cli import _run
from test_pka_edit import _xml


def _inputs(tmp, *, same=False, extra=None):
    # 让第二份网络承担作答。测试不能依赖某个固定序号。
    name = b'<IP/><SUBNET/>'
    initial = b'<MACADDRESS>0200.0000.0001</MACADDRESS>' + name
    src = _xml().replace(name, initial)
    if not same:
        src = src.replace(initial, initial.replace(b'0001', b'0002'), 1)
    head, tail = src.split(b'</LOCKINGTREE>')
    tail = tail.replace(name, b'<IP>192.0.2.233</IP><SUBNET>255.255.255.0</SUBNET>', 1)
    if extra:
        assert extra[0] in tail
        tail = tail.replace(*extra, 1)
    changed = head + b'</LOCKINGTREE>' + tail
    files = [Path(tmp) / f'{n}.pka' for n in ('source', 'control', 'changed')]
    for path, xml in zip(files, (src, src, changed)):
        path.write_bytes(pkt_core.encode_bytes(xml, 'legacy'))
    return files


def test_pka_locate_then_edit_cli(tmp):
    source, control, probe = _inputs(tmp)
    original = sha256(source.read_bytes()).hexdigest()
    proof, spec, dest = (Path(tmp) / name for name in ('proof.json', 'plan.json', 'copy.pka'))
    located = _run(0, 'pka', 'locate', source, control, probe, '--device', 'PC8', '--address', '192.0.2.233', '-o', proof)
    assert located['index'] == 2
    opts = ['--binding', proof, '--control', control, '--probe', probe]
    _run(0, 'pka', 'plan', source, *opts, '-o', spec)
    plan = json.loads(spec.read_text(encoding='utf-8'))
    assert plan['snapshot']['index'] == 2 and plan['source']['sha256'] == original
    assert _run(0, 'pka', 'patch', source, spec, *opts, '--dry-run')['dry_run'] and not dest.exists()
    saved = _run(0, 'pka', 'patch', source, spec, *opts, '-o', dest)
    assert saved['verified'] and saved['outside_unchanged']
    assert sha256(source.read_bytes()).hexdigest() == original and dest.read_bytes() != source.read_bytes()
    audit = _run(0, 'pka', 'audit', source, *opts, '--candidate', dest)
    assert audit['definition']['mode'] == 'exact-outside' and not audit['delivery_ready']
    _run(2, 'pka', 'patch', source, spec, *opts, '-o', dest)
    forged = json.loads(proof.read_text(encoding='utf-8'))
    forged['index'] = 1
    proof.write_text(json.dumps(forged), encoding='utf-8')
    _run(2, 'pka', 'plan', source, *opts, '-o', Path(tmp) / 'wrong.json')
    assert not (Path(tmp) / 'wrong.json').exists()


def test_pka_binding_ruling_out_ambiguous_or_extra_changes(tmp):
    for options in (dict(same=True), dict(extra=(b'<IP/>', b'<IP>192.0.2.77</IP>')),
                    dict(extra=(b'<LINE>hostname Switch', b'<LINE>hostname Other')),
                    dict(extra=(b'FastEthernet0/2</PORT>', b'FastEthernet0/3</PORT>')),
                    dict(extra=(b'NotVisible', b'Changed'))):
        result = pka_binding.locate(*_inputs(tmp, **options), 'PC8', '192.0.2.233')
        assert result['status'] == 'UNKNOWN' and 'index' not in result, result
    source, control, probe = _inputs(tmp)
    for path, host, marker in ((probe, 'PC7', '192.0.2.233'), (control, 'PC8', '192.0.2.233'),
                               (probe, 'PC8', '192.0.2.232')):
        assert not pka_binding.locate(source, control, path, host, marker)['ok']


def test_pka_audit_rejects_changed_definition(tmp):
    source, control, probe = _inputs(tmp)
    proof = Path(tmp) / 'origin.json'
    _run(0, 'pka', 'locate', source, control, probe, '--device', 'PC8', '--address', '192.0.2.233', '-o', proof)
    dest = Path(tmp) / 'changed-rules.pka'
    xml = pkt_core.decode_bytes(source.read_bytes()).xml
    for old, new in [(b'NotVisible', b'Changed'), (b'<LOCKINGTREE>', b'<LOCKINGTREE enabled="false">'),
                     (b'hostname Switch', b'hostname Other')]:
        dest.write_bytes(pkt_core.encode_bytes(xml.replace(old, new, 1), 'legacy'))
        result = _run(1, 'pka', 'audit', source, '--binding', proof, '--control', control, '--probe', probe,
                      '--candidate', dest)
        assert result['definition']['differences'] and not result['delivery_ready']
