"""合成图像只测试判据和记录绑定。PT 的真实截图另放在本地验收目录。"""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

from PIL import Image, PngImagePlugin

from pkt_compose import pka_score
from test_acceptance import _pc
from test_pka_audit import _activity
from test_pka_cli import _run


def _items():
    return [dict(path=['Network', 'PC7'], status='', points='0', component='', feedback=''),
            dict(path=['Network', 'PC7', 'IP Address'], status='Correct', points='0', component='PC', feedback='')]


def _labels():
    return {'m_pointsText': ': 0/0', 'm_compCompText': ': 1/1', 'm_txtFeedbackMsg': 'You completed the activity.',
            'progressLbl': 'Completion: 100%'}


def _write(root, record):
    (root / 'record.json').write_text(json.dumps(record), encoding='utf-8')


def _round(root, source, day):
    root.mkdir()
    timestamps = {k: f'2024-01-{day:02d}T10:10:0{n}.1234567Z'
                  for n, k in enumerate(('started', 'captured', 'assessed', 'finished'))}
    rec = dict(schema=1, kind='pt-activity', id=f'{day:032x}', sha256=sha256(source.read_bytes()).hexdigest(),
               version='8.2.0.0162', pid=1000+day, handle=10000+day, opened=r'C:\sample.pka', **timestamps,
               rects={k: [n, 10, 50, 15] for n, k in enumerate(_labels())}, images={}, items=_items(), tests=[],
               ping=dict(source='PC7', target='192.0.2.1', attempts=[_pc('192.0.2.1', 3), _pc('192.0.2.1')]))
    for name in ('assessment.png', 'completion.png', 'connectivity.png', 'ping-1.png', 'ping-2.png'):
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text('pt-compose', f"pka|{rec['id']}|{rec['sha256']}|{name}")
        image = Image.linear_gradient('L')
        image.save(root / name, pnginfo=metadata)
        rec['images'][name] = sha256((root / name).read_bytes()).hexdigest()
    _write(root, rec)
    return rec


def _ocr_fixture(image, rect):
    return list(_labels().values())[rect[0]]


def test_pka_score_reopen_and_image_binding(tmp):
    root = Path(tmp)
    source, one, two = root / 'source.pka', root / 'open', root / 'reopen'
    source.write_bytes(_activity().container.raw)
    first = _round(one, source, 1)
    again = _round(two, source, 2)
    with patch.object(pka_score, '_ocr', _ocr_fixture):
        single = _run(0, 'pka', 'score', source, one)
        assert not single['reopen_verified'] and not single['delivery_ready']
        result = _run(0, 'pka', 'score', source, one, '--reopen', two)
        assert result['reopen_verified'] and len(result['rounds']) == 2
        assert [r['opened'] for r in result['rounds']] == [first['opened'], again['opened']]
        assert result['summary'][0]['score']['full_points'] is None
        assert result['summary'][0]['connectivity_status'] == 'NO_VISIBLE_TESTS'
        assert [x['received'] for x in result['summary'][0]['ping']['attempts']] == [3, 4]
        _run(1, 'pka', 'score', source, one, '--reopen', one)
        for mutation in (dict(started=first['started']), dict(sha256='0'*64), dict(version='9.0.1.0858'),
                         dict(items=[]), dict(started=again['finished']), dict(schema=True),
                         dict(pid=first['pid']), dict(pid=first['pid'], handle=first['handle'], opened=first['opened'])):
            _write(two, again | mutation)
            assert not pka_score.review(source, one, two)['ok']
        # 同一份活动的另一轮截图，即使更新清单中的哈希也不属于本轮。
        name = 'assessment.png'
        (two / name).write_bytes((one / name).read_bytes())
        again['images'][name] = first['images'][name]
        _write(two, again)
        assert '轮次' in pka_score.review(source, one, two)['reason']
        (one / 'completion.png').unlink()
        _run(1, 'pka', 'score', source, one)


def test_pka_score_native_incomplete_and_ambiguous(tmp):
    record = dict(items=_items(), tests=[])
    labels = _labels()
    native = pka_score._native
    assert native(record, labels)['status'] == 'PASS'
    assert native(record, labels | {'m_pointsText': ': 3/4'})['status'] == 'FAIL'
    assert native(record, labels | {'m_pointsText': ': 4/4'})['score']['full_points'] is True
    failed = deepcopy(record)
    failed['items'][1].update(status='Incorrect', feedback='Check address')
    result = native(failed, labels | {'m_compCompText': '0/1', 'progressLbl': 'Completion: 0%',
                                      'm_txtFeedbackMsg': 'You did not complete the activity.'})
    assert result['status'] == 'FAIL' and result['incorrect'][0]['feedback'] == 'Check address'
    tests = [dict(status='Failed', source='PC7', destination='SW9', type='ICMP', condition='Yes', points='0')]
    assert native(record | dict(tests=tests), labels)['connectivity_status'] == 'FAIL'
    for rows in ([], _items()[:1], _items() + _items(), failed['items']):
        try:
            native(dict(items=rows, tests=[]), labels)
        except ValueError:
            continue
        raise AssertionError('错误的检查项或计数被接受')
    for change in ({'m_pointsText': ': 0'}, {'progressLbl': ''}, {'m_txtFeedbackMsg': 'You did not complete the activity.'}):
        try:
            native(record, labels | change)
        except pka_score.acceptance._Pending:
            continue
        raise AssertionError('证据不完整仍判定为完成')


def test_pka_score_incomplete_ping_and_absent_ocr(tmp):
    root = Path(tmp)
    source, one = root / 'source.pka', root / 'round'
    source.write_bytes(_activity().container.raw)
    rec = _round(one, source, 1)
    with patch.object(pka_score.subprocess, 'run', side_effect=FileNotFoundError):
        assert pka_score.review(source, one)['status'] == 'UNKNOWN'
    with patch.object(pka_score, '_ocr', _ocr_fixture):
        for ping, status in [(dict(source='PC8'), 'FAIL'), (dict(target='192.0.2.7'), 'FAIL'),
                             (dict(attempts=[_pc('192.0.2.1'), _pc('192.0.2.1', 3)]), 'FAIL'),
                             (dict(attempts=[_pc('192.0.2.1'), 'C:\\>ping 192.0.2.1']), 'UNKNOWN')]:
            _write(one, rec | {'ping': rec['ping'] | ping})
            assert pka_score.review(source, one)['status'] == status
        rec['ping'] = None
        rec['images'] = {k: v for k, v in rec['images'].items() if not k.startswith('ping-')}
        _write(one, rec)
        result = _run(3, 'pka', 'score', source, one)
        assert result['summary'][0]['correct'] == 1 and result['summary'][0]['ping']['status'] == 'UNKNOWN'
