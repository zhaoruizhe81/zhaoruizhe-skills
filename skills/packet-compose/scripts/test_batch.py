"""批次测试全部在独立目录构建，验收状态与离线构建结果分开检查。"""
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from pkt_compose import batch, build, plan, verify


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'
SPEC = EXAMPLES / 'batch/spec.json'
TEMPLATE = EXAMPLES / 'batch/template.json'


def _reject(spec, out, marker):
    try:
        batch.build_batch(spec, out)
    except ValueError as exc:
        assert marker in str(exc), (marker, exc)
    else:
        raise AssertionError(marker)


def test_batch_examples_verified_separately(tmp):
    listed = batch.templates(EXAMPLES)
    library = {row['id']: row for row in listed['templates']}
    assert listed['ok'] and library['basic-lan']['variables'] == []
    assert library['basic-lan-batch']['variables'] == ['peer', 'portfast', 'subnet']
    out = Path(tmp) / 'class'
    result = batch.build_batch(SPEC, out)
    assert result['ok'] and not result['delivery_ready']
    assert {p.name for p in out.iterdir()} == {'lan-47', 'lan-48'}
    first, second = result['instances']
    packets = []
    for row, subnet, host in ((first, 47, 12), (second, 48, 15)):
        folder = out / f'lan-{subnet}'
        packet = folder / f'lan-{subnet}.pkt'
        assert Path(row['output']) == folder and Path(row['packet']) == packet
        expanded = plan.read_json(folder / 'expanded.json')
        assert expanded['flows'][0]['dst'] == f'192.168.{subnet}.1'
        assert expanded['devices'][3]['ip'] == f'192.168.{subnet}.{host}/24'
        assert verify.verify(expanded, packet)['ok']
        actual = plan.read_json(folder / 'verification.json')
        assert actual['ok'] and actual['strict_gate']['warnings'] == 0
        state = plan.read_json(row['acceptance'])
        assert state['sha256'] == actual['sha256'] == row['sha256'] == build.digest(packet)
        assert state['expanded_sha256'] == build.digest(folder / 'expanded.json')
        assert state['status'] == row['status'] == 'UNKNOWN' and not state['rounds']
        assert not state['delivery_ready'] and not row['delivery_ready']
        assert state['rows'] == [{'id': f['id'], 'status': 'UNKNOWN'} for f in expanded['flows']]
        packets.append((expanded, packet))
    assert not verify.verify(packets[0][0], packets[1][1])['ok']
    build.write_json(first['acceptance'], {'status': 'FAIL'})
    _reject(SPEC, out, '已存在')
    assert plan.read_json(first['acceptance']) == {'status': 'FAIL'}
    assert plan.read_json(second['acceptance'])['status'] == 'UNKNOWN'


def test_batch_whole_json_values_and_literal_parameters(tmp):
    root = Path(tmp)
    raw = plan.read_json(EXAMPLES / 'basic-lan/plan.json')
    values = {'flows': raw['flows'], 'peer': raw['devices'][3], 'x': 310,
              'literal': '${subnet} is literal'}
    raw['devices'][3] = '${peer}'
    raw['devices'][0]['x'] = '${x}'
    raw.update(flows='${flows}', notes=[{'x': 10, 'y': 20, 'text': '${literal}'}])
    build.write_json(root / 'template.json', raw)
    spec = root / 'spec.json'
    build.write_json(spec, {'schema': 1, 'template': 'template.json',
                            'instances': [{'id': 'custom', 'vars': values}]})
    assert batch.build_batch(spec, root / 'build')['ok']
    expanded = plan.read_json(root / 'build/custom/expanded.json')
    assert expanded['flows'] == values['flows'] and expanded['devices'][3]['id'] == 'Peer'
    assert expanded['notes'][0]['text'] == values['literal']
    assert expanded['devices'][0]['x'] == 310


def test_batch_reject_conflict_escape_and_invalid_parameters(tmp):
    root = Path(tmp)
    spec, out = root / 'spec.json', root / 'out'
    original = plan.read_json(SPEC)
    one, two = original['instances']
    raw = plan.read_json(TEMPLATE)
    build.write_json(root / 'template.json', raw)
    (root / 'linked.json').symlink_to(root / 'template.json')
    for override, marker in [
        ({'template': '../plan.json'}, 'template'), ({'template': str(TEMPLATE)}, 'template'),
        ({'template': 'linked.json'}, 'template'), ({'instances': []}, '非空'),
        ({'instances': [one, dict(two, id='LAN-47')]}, '重复 ID'),
        ({'instances': [one, dict(two, id='AUX.txt')]}, '无效 ID'),
        ({'instances': [one, dict(two, id='../outside')]}, '无效 ID'),
        ({'instances': [one, dict(two, vars={})]}, '缺少变量'),
        ({'instances': [one, dict(two, vars=dict(two['vars'], bad=1))]}, '多余变量'),
        ({'instances': [one, dict(two, vars=dict(two['vars'], peer=[]))]}, '嵌入文本'),
        ({'instances': [one, dict(two, vars=dict(two['vars'], portfast='true'))]}, '布尔'),
        ({'instances': [one, dict(two, vars=dict(two['vars'], subnet=300))]}, 'lan-48'),
        ({'script': 'untrusted'}, '未知字段')]:
        build.write_json(spec, dict(original, **override))
        _reject(spec, out, marker)
        assert not out.exists() and not (root / 'outside').exists()
    build.write_json(spec, original)
    bad = deepcopy(raw)
    bad['devices'][0]['x'] = '${x + 1}'
    build.write_json(root / 'template.json', bad)
    _reject(spec, out, '表达式')
    build.write_json(root / 'template.json', dict(raw, notes=[{'${key}': 'x'}]))
    _reject(spec, out, 'JSON 值')
    out.symlink_to(root / 'missing', target_is_directory=True)
    _reject(SPEC, out, '已存在')
    assert out.is_symlink() and not (root / 'missing').exists()


def test_batch_late_failure_does_not_publish(tmp):
    out = Path(tmp) / 'labs'
    original = build.build

    def fail_second(expanded, folder):
        if expanded['id'] == 'lan-48':
            return {'ok': False, 'strict_gate': {'ok': False}, 'differences': [{'path': 'devices.R1'}]}
        return original(expanded, folder)

    with patch.object(build, 'build', side_effect=fail_second):
        result = batch.build_batch(SPEC, out)
    assert not result['ok'] and result['failed_id'] == 'lan-48'
    assert not list(Path(tmp).iterdir())
