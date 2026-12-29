"""核对 PT 的原生检查结果。分数、完成度、检查项和额外 ping 分别保留。"""
from __future__ import annotations

from io import BytesIO
from pathlib import Path, PureWindowsPath
import re
import subprocess

from PIL import Image, ImageOps

from pkt_image import _decoded_image
from . import acceptance, pka, pka_requirements
from .live import _date, _file, _require
from .plan import read_json


def _ocr(image, rect):
    # PT 8.2.0 的 UIA 标签会返回上一次的值。UIA 只用于定位，数字从窗口截图读取。
    _require(isinstance(rect, list) and len(rect) == 4 and all(type(i) is int for i in rect), '缺少标签位置')
    x, y, w, h = rect
    _require(0 <= x < x + w <= image.width and 0 <= y < y + h <= image.height and h <= 100,
             '评分标签超出截图范围')
    w = min(w, 488)
    region = image.crop((x, y, x + w, y + h)).convert('L')
    region = region.resize((w * 5, h * 5), Image.Resampling.LANCZOS)
    stream = BytesIO()
    ImageOps.expand(region, border=28, fill=255).save(stream, format='PNG')
    try:
        text = subprocess.run(['tesseract', 'stdin', 'stdout', '-l', 'eng', '--psm', '7'], timeout=12,
                              input=stream.getvalue(), capture_output=True, check=True).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise acceptance._Pending('请检查 Tesseract 和英文语言包，尚未读到 PT 截图中的数值') from exc
    return ' '.join(text.decode('utf-8').split())


def _screenshots(root, record, attempts):
    names = {'assessment.png': ('m_pointsText', 'm_compCompText', 'm_txtFeedbackMsg'),
             'connectivity.png': (), 'completion.png': ('progressLbl',)}
    for i in range(len(attempts)):
        names[f'ping-{i + 1}.png'] = ()
    _require(isinstance(record['images'], dict) and names.keys() == record['images'].keys(), '采集截图清单不全或多余')
    labels = {}
    for name, keys in names.items():
        sha = record['images'][name]
        _require(isinstance(sha, str) and re.fullmatch('[a-f0-9]{64}', sha), '缺少截图 SHA256')
        file = _file(root, name, sha)
        tag = f"pka|{record['id']}|{record['sha256']}|{name}"
        with _decoded_image(file) as image:
            _require(image.format == 'PNG' and image.info.get('pt-compose') == tag, f'{name} 的活动或轮次不匹配')
            _require(120 <= min(image.size) and image.width * image.height <= 40_000_000 and
                     len(image.convert('L').getcolors(256)) >= 16, f'{name} 不是有效的窗口截图')
            for key in keys:
                labels[key] = _ocr(image, record['rects'][key])
    return labels


def _fraction(label):
    pair = re.fullmatch(r':?\s*(\d+)\s*/\s*(\d+)', label)
    if not pair:
        raise acceptance._Pending('截图中的原生分数或检查项计数无法辨认')
    count, total = map(int, pair.groups())
    _require(count <= total, '原生计数超过总数')
    return count, total


def _leaves(rows):
    _require(isinstance(rows, list) and rows, '缺少原生检查项')
    paths = set()
    leaves = []
    groups = set()
    for row in rows:
        path = row['path']
        _require(isinstance(path, list) and path and all(isinstance(x, str) and x.strip() for x in path),
                 '检查项路径不完整')
        path = tuple(path)
        _require(path not in paths, '检查项重复')
        paths.add(path)
        if row['status'] == '' and row['points'] in ('', '0') and not row['feedback']:
            groups.add(path)
        else:
            _require(row['status'] in ('Correct', 'Incorrect'), '存在未知状态的检查项')
            leaves.append(row)
    # 树里有空状态的分组行，缺少实际子项时不能将其当作已检查。
    ancestors = {tuple(row['path'][:n]) for row in leaves for n in range(1, len(row['path']))}
    _require(leaves and groups <= ancestors, '检查树未展开或缺少叶子项')
    return leaves


def _native(record, labels):
    leaves = _leaves(record['items'])
    failed = [r for r in leaves if r['status'] == 'Incorrect']
    correct, total = _fraction(labels['m_compCompText'])
    _require((correct, total) == (len(leaves) - len(failed), len(leaves)), '原生项目表与截图的正确项计数不符')
    earned, possible = _fraction(labels['m_pointsText'])
    percent = re.fullmatch(r'Completion\s*:\s*(\d{1,3})\s*%', labels['progressLbl'], flags=re.I)
    if not percent:
        raise acceptance._Pending('未读到原生活动完成度')
    completion = int(percent[1])
    _require(completion <= 100, '完成度超出范围')
    tests = record['tests']
    _require(isinstance(tests, list), '原生连通性表缺失')
    for row in tests:
        if row['status'] not in ('Successful', 'Success', 'Correct', 'Failed', 'Incorrect'):
            raise acceptance._Pending('存在无法识别的原生连通性状态')
    failed_tests = [r for r in tests if r['status'] in ('Failed', 'Incorrect')]
    feedback = labels['m_txtFeedbackMsg']
    full = not failed and not failed_tests and earned == possible and completion == 100
    if full and not re.search(r'\byou completed the activity\b', feedback, flags=re.I):
        raise acceptance._Pending('原生完成反馈未确认，请复查截图')
    return dict(status='PASS' if full else 'FAIL', correct=correct, total=total, completion=completion,
                score=dict(earned=earned, possible=possible, full_points=earned == possible if possible else None),
                feedback=feedback, incorrect=failed, items=leaves, connectivity=tests,
                connectivity_status=('FAIL' if failed_tests else 'PASS') if tests else 'NO_VISIBLE_TESTS')


def _final_ping(activity):
    model = pka_requirements.analyze(activity)
    checks = [e for e in model['events'] if e['op'] == 'check' and e['field'] == 'ping'
              and not e['value'].get('conditional')]
    if not checks:
        return None
    last = checks[-1]
    target = last['value']
    if target.get('expect') != 'allow' or not target.get('ip') or not last.get('device'):
        raise acceptance._Pending('题面最后的连通性要求须另行核对')
    return last['device'], target['ip']


def _probe(ping, expected):
    if ping is None:
        return dict(status='UNKNOWN' if expected else 'NOT_RUN', attempts=[])
    source, target = ping['source'], ping['target']
    _require(expected and (source, target) == expected, '附加 ping 与题面最终源设备或目标地址不符')
    counts = []
    for text in ping['attempts']:
        body = acceptance._last_command(text, f'ping {target}')
        sent, received = acceptance._pc_ping(body, target)
        counts.append(dict(sent=sent, received=received))
    return dict(status='PASS' if counts[-1]['received'] == 4 else 'FAIL', source=source,
                target=target, attempts=counts)


def _capture(root, sha, expected):
    record = read_json(_file(root, 'record.json'))
    _require(record['kind'] == 'pt-activity' and type(record['schema']) is int and record['schema'] == 1
             and record['sha256'] == sha,
             '采集记录不是所给活动的逐字节副本')
    _require(re.fullmatch('[a-f0-9]{32}', record['id']) and re.fullmatch(r'\d+(?:\.\d+){3}', record['version']),
             '缺少 PT 版本或采集标识')
    path = PureWindowsPath(record['opened'])
    _require(path.is_absolute() and path.suffix.lower() == '.pka' and
             all(type(record[k]) is int and record[k] > 0 for k in ('pid', 'handle')), '缺少活动窗口身份')
    times = ('started', 'captured', 'assessed', 'finished')
    started, captured, assessed, finished = [_date(record[k]) for k in times]
    _require(started <= captured < assessed <= finished, '采集时间顺序不符')
    ping = record['ping']
    attempts = [] if ping is None else ping['attempts']
    _require(ping is None or (isinstance(attempts, list) and 1 <= len(attempts) <= 2 and assessed < finished),
             '附加 ping 记录数量或时间不符')
    labels = _screenshots(root, record, attempts)
    native = _native(record, labels)
    probe = _probe(ping, expected)
    if native['status'] == 'FAIL' or probe['status'] == 'FAIL':
        status = 'FAIL'
    else:
        status = 'UNKNOWN' if probe['status'] == 'UNKNOWN' else 'PASS'
    result = {k: record[k] for k in ('id', 'sha256', 'version', 'pid', 'handle', 'opened', 'images', *times)}
    return dict(result, status=status, native=native, ping=probe)


def _same_assessment(first, again):
    _require(first['id'] != again['id'] and first['pid'] != again['pid'] and
             _date(first['finished']) < _date(again['started']),
             '需关闭后用全新 PT 进程独立重开，不接受同一轮次或同一进程')
    _require(first['version'] == again['version'], '两轮 PT 版本不同')
    def criteria(capture):
        result = capture['native']
        return ([(r['path'], r['component'], r['points']) for r in result['items']],
                [{k: v for k, v in r.items() if k != 'status'} for r in result['connectivity']],
                result['score']['possible'])
    _require(criteria(first) == criteria(again), '两轮原生检查项或连通性测试不匹配')


def review(source, capture, reopen=None):
    """只判定提交的实测记录。原稿约束、运行与启动核对由 pka audit 单独执行。"""
    activity = pka.read_activity(source)
    result = dict(schema=1, kind='activity-score', source=activity.identity(), status='FAIL', ok=False,
                  reopen_verified=False, delivery_ready=False, rounds=[], summary=[])
    try:
        expected = _final_ping(activity)
        for folder in [capture] + ([] if reopen is None else [reopen]):
            row = _capture(Path(folder), result['source']['sha256'], expected)
            if result['rounds']:
                _same_assessment(result['rounds'][0], row)
            result['rounds'].append(row)
            n = row['native']
            result['summary'].append({k: n[k] for k in ('correct', 'total', 'completion', 'score', 'incorrect',
                                                        'connectivity_status')} | {'ping': row['ping'], 'status': row['status']})
        states = {r['status'] for r in result['rounds']}
        result['status'] = 'FAIL' if 'FAIL' in states else 'UNKNOWN' if 'UNKNOWN' in states else 'PASS'
        result['ok'] = result['status'] == 'PASS'
        result['reopen_verified'] = result['ok'] and len(result['rounds']) == 2
    except (acceptance._Pending, acceptance._Conflict) as exc:
        result.update(status=exc.status, reason=str(exc))
    except (ValueError, TypeError, OSError, IndexError, KeyError, AttributeError,
            Image.DecompressionBombError, OverflowError) as exc:
        result.update(reason=f'原生证据核对失败，{exc}')
    return result
