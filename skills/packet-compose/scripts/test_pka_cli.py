"""用临时活动检查 PKA 命令的输出、往返和原稿保护。"""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path

from pkt_core import decode_bytes, encode_bytes
from pkt_compose import cli


def _run(code, *args):
    output = StringIO()
    with redirect_stdout(output):
        rc = cli.main(list(map(str, args)))
    data = json.loads(output.getvalue())
    assert rc == code, (args, rc, data)
    return data


def _network(tag, version):
    return (f'<{tag}><VERSION>{version}</VERSION>'
            f'<NETWORK><DEVICES/><LINKS/></NETWORK></{tag}>')


def _activity(fmt='legacy'):
    tag, version = ('PACKETTRACER', '4.1') if fmt == 'legacy' else ('PACKETTRACER5', '9.0.1.0858')
    xml = (f'<{tag}_ACTIVITY><VERSION>{version}</VERSION>{_network(tag, version) * 3}'
           '<ACTIVITY><INSTRUCTIONS><PAGE>说明 page-marker</PAGE><PAGE>2</PAGE></INSTRUCTIONS>'
           '<EXTRA flag="attr-marker"><ITEM>text-marker</ITEM><ITEM/></EXTRA></ACTIVITY>'
           f'</{tag}_ACTIVITY>')
    return xml.encode('utf-8') + (b'\0' if fmt == 'legacy' else b'')


def test_pka_cli_inspect(tmp):
    source = Path(tmp) / 'source.pka'
    source.write_bytes(encode_bytes(_activity(), 'legacy'))
    for command in [('pka', 'inspect'), ('inspect',)]:
        data = _run(0, *command, source)
        assert data['ok'] is True and data['root'] == 'PACKETTRACER_ACTIVITY'
        assert data['version'] == '4.1' and data['format'] == 'legacy'
        assert len(data['snapshots']) == 3 and len(data['instructions']['pages']) == 2
        report = json.dumps(data)
        assert all(marker not in report for marker in ('page-marker', 'attr-marker', 'text-marker'))


def test_pka_cli_tree(tmp):
    source, tree = Path(tmp) / 'source.pka', Path(tmp) / 'tree.json'
    xml = _activity('pkt')
    source.write_bytes(encode_bytes(xml, 'pkt'))
    command = ('pka', 'inspect', source, '--tree', '-o', tree)
    _run(0, *command)
    nodes = json.loads(tree.read_text(encoding='utf-8'))['nodes']
    assert len({node['id'] for node in nodes}) == len(nodes)
    parent, = [node for node in nodes if node['tag'] == 'EXTRA']
    items = [node for node in nodes if node['tag'] == 'ITEM']
    assert [node['parent'] for node in items] == [parent['id'], parent['id']]
    assert [xml[node['start']:node['end']] for node in items] == [b'<ITEM>text-marker</ITEM>', b'<ITEM/>']
    tree.write_bytes(b'keep')
    _run(2, *command)
    assert tree.read_bytes() == b'keep'


def test_pka_cli_roundtrip_verify(tmp):
    for fmt in ('legacy', 'pkt'):
        source = Path(tmp) / f'{fmt}.pka'
        xml = _activity(fmt)
        original = encode_bytes(xml, fmt, level=0)
        source.write_bytes(original)
        exact = Path(tmp) / f'{fmt}-exact.pka'
        repacked = Path(tmp) / f'{fmt}-repack.pka'
        _run(0, 'pka', 'roundtrip', source, '-o', exact)
        _run(0, 'pka', 'roundtrip', source, '-o', repacked, '--repack')
        assert exact.read_bytes() == original
        for result in (exact, repacked):
            decoded = decode_bytes(result.read_bytes())
            assert decoded.format_name == fmt and decoded.xml == xml
        _run(0, 'pka', 'verify', source, exact, '--exact')
        _run(0, 'pka', 'verify', source, repacked)

        other = Path(tmp) / f'{fmt}-other.pka'
        other.write_bytes(encode_bytes(xml, fmt))
        assert other.read_bytes() != original
        _run(0, 'pka', 'verify', source, other)
        _run(1, 'pka', 'verify', source, other, '--exact')
        other.write_bytes(encode_bytes(xml.replace(b'text-marker', b'edit-marker'), fmt))
        _run(1, 'pka', 'verify', source, other)
        assert source.read_bytes() == original


def test_pka_cli_reject_invalid_input_and_output(tmp):
    source, target = Path(tmp) / 'source.pka', Path(tmp) / 'target.pka'
    original = encode_bytes(_activity(), 'legacy')
    source.write_bytes(original)
    target.write_bytes(b'keep')
    wrong = Path(tmp) / 'wrong.pkt'
    for dest in (source, target, wrong):
        _run(2, 'pka', 'roundtrip', source, '-o', dest)
    assert source.read_bytes() == original and target.read_bytes() == b'keep' and not wrong.exists()
    bad, result = Path(tmp) / 'bad.pka', Path(tmp) / 'result.pka'
    plain = _network('PACKETTRACER5', '9.0.1.0858').encode('utf-8')
    for raw in (original[:8], encode_bytes(plain, 'pkt')):
        bad.write_bytes(raw)
        _run(2, 'pka', 'inspect', bad)
        _run(2, 'inspect', bad)
        _run(2, 'pka', 'verify', source, bad)
        _run(2, 'pka', 'roundtrip', bad, '-o', result)
        assert not result.exists()
