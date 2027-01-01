"""Offline session review and the original desktop journal API."""
import os
import re

from .evidence_io import EvidenceMissing, digest, evidence_file
from .validation import read_json, require
from . import capture_review
from .capture_io import CSV_HEADER, CaptureFiles, analog_groups, run_segment as _run_segment, validate_settings
from .capture_io import raw_number  # noqa: F401 - legacy import
from .runtime import ANALOG_MODEL, RUN_SHA256, WAVE_MODEL, WAVE_SHA256
from .session_journal import classify, progress, raw_tail, read_journal, sdf_name, stream_tails, verify_windows
from .session_journal import Journal, desktop_lock, desktop_session, paused_clock, wave_observation  # noqa: F401 - legacy API


def _wave_segment(root, segment, signatures, names, start, end):
    from .digital_wave import to_vcd
    from .wave_raw import parse_group

    expected = {f'group-{i // 4:02d}.raw' for i in range(0, len(names), 4)}
    require(names and set(signatures) == expected | {'wave.vcd'} and
            not ({p.name for p in root.glob('group-*.raw')} - expected), '波形分组或文件集合不匹配')
    signals = {}
    for i in range(0, len(names), 4):
        name = f'group-{i // 4:02d}.raw'
        segment['lastPs'] = None
        path = evidence_file(root, name)
        segment['lastPs'] = raw_tail(path)['lastPs']
        part, _ = parse_group(path, i // 4, names[i:i + 4], start, end)
        require(digest(path) == signatures.get(name), f'{name} 摘要不符')
        signals.update(part)
    vcd = evidence_file(root, 'wave.vcd', signatures.get('wave.vcd') or '')
    require(vcd.read_bytes() == to_vcd(signals, start, end).encode(), '原始回调与 VCD 不匹配')
    segment['lastPs'] = end


def _firmware(folder, binding, *, archived=False):
    files = binding.get('firmware')
    require(isinstance(files, dict), '固件清单无效')
    checked = 0
    for name, signature in files.items():
        require(re.fullmatch(r'[^/\\:]+\.(?:hex|elf|axf)', name, re.I) and isinstance(signature, str)
                and re.fullmatch('[a-f0-9]{64}', signature), '固件路径或摘要无效')
        # Older run archives omit redistributable firmware and only retain its identity.
        if archived and not os.path.lexists(folder / name):
            continue
        evidence_file(folder, name, signature)
        checked += 1
    return 'pass' if files and len(files) == checked else 'untested'


def _run_windows(folder, data, journals):
    binding, result, files = data['binding'], data['result'], data['files']
    sessions, images = result['sessions'], result['screenshots']
    require(binding.get('model') == RUN_SHA256 and not (folder / 'project').is_symlink(), '原生模型或工程目录不符')
    copies = list((folder / 'project').glob('*.pdsprj'))
    if not copies:
        raise EvidenceMissing('缺少采集工程副本')
    require(len(copies) == 1 and not copies[0].is_symlink() and digest(copies[0]) == binding['project'],
            '工程副本与采集摘要不符')
    for directory in ('raw', 'screenshots'):
        root = folder / directory
        require(not root.is_symlink() and (not root.exists() or all(f'{directory}/{p.name}' in files for p in root.iterdir())),
                '含未登记原始回调、网表或截图')
    transitions = []
    for step in result['steps']:
        action = step['step'].get('action')
        if action in ('restart', 'reopen'):
            require(step['session'] == len(transitions), '重启步骤与会话编号不符')
            transitions.append(action)
    transitions.append('stop')
    require(len(sessions) == len(transitions), '会话与重启步骤数量不符')
    windows = binding.get('windows', [])
    require(isinstance(windows, list), '窗口记录格式不符')
    expected = {f'raw/{i}.raw' for i in range(len(sessions))}
    for i in range(max(1, len(windows))):
        name = 'raw/' + sdf_name(i)
        expected.add(name)
        evidence_file(folder, name, files.get(name) or '')
    for image, meta in images.items():
        require(re.fullmatch(r'[^/\\:]+\.[pP][nN][gG]', image), '无效截图路径')
        for prefix, field in [('', 'sha256'), ('clock-', 'clockSha256')]:
            name = 'screenshots/' + prefix + image
            expected.add(name)
            require(files.get(name) == meta[field], '截图文件摘要未登记')
            evidence_file(folder, name, meta[field])
    require(set(files) == expected, '原生会话文件清单异常')
    verify_windows(folder, sessions, transitions, images, binding)
    require({j['file'] for j in journals} == {w['file'] for w in windows}, '窗口日志与回执不匹配')
    return transitions


def _analog_journal(folder, journals, receipt, project, streams):
    if not journals:
        return 'untested'
    require(len(journals) == 1, '模拟采集混入多份桌面记录')
    rows = read_journal(folder / journals[0]['file'])
    binding = receipt['binding']
    require(rows[0].get('project') == project.name and rows[0].get('projectSha256') == binding['projectSha256']
            and rows[-1]['pid'] == receipt['result']['verificationPid']
            and [r.get('sha256') for r in rows if r['stage'] == 'sdf'] == [binding['sdfSha256']],
            '模拟采集日志与工程、PID 或 SDF 不符')
    if rows[0]['kind'] in ('desktop', 'wave'):
        # Older captures did not distinguish the SPICE and digital recorders.
        callbacks = [r['lastValid'] for r in rows if r['stage'] == 'firstCallback']
        require(not callbacks or (rows[0]['kind'] == 'wave' and 'digitalModelSha256' in binding
                                  and callbacks == ['group-00.raw:2']), '旧采集日志含非预期的首回调')
        return 'untested'
    require(rows[0]['kind'] == 'analog', '模拟采集日志种类不符')
    if not any(r['stage'] == 'firstCallback' for r in rows):
        raise EvidenceMissing('SESSION.FIRST_FRAME 桌面日志缺少首个模拟回调')
    require([r['stage'] for r in rows[4:]] == ['export', 'sdf', 'run', 'firstCallback', 'stop', 'close', 'cleanup'],
            '模拟采集日志阶段不符')
    first = rows[7]
    require(any(s.get('firstPs') is not None and first['simPs'] == s['firstPs']
                and first['lastValid'] == s['file'] + ':2' for s in streams), '首个模拟回调与原始帧不符')
    require(rows[8].get('streams') == rows[-1].get('streams') == streams and
            rows[8]['lastValid'] == f"{streams[0]['file']}:{streams[0]['lastSequence'] + 2}" and
            rows[8]['simPs'] == streams[0]['lastPs'], '停止或清理记录与采集分组不符')
    return 'pass'


def _analog_review(folder, receipt, report, check, issues):
    from hashlib import sha256

    require(receipt.get('command') == 'analog' and receipt.get('source') == 'vsm'
            and receipt.get('protocolVersion') == 1, '需要原始模拟采集报告')
    result = report['result']
    report['checks']['analogFirstCallback'] = 'untested'
    native = receipt.get('result', {})
    complete = receipt.get('stage') == 'complete'
    if complete:
        reader = capture_review.AnalogReview(CaptureFiles(folder), receipt)
        groups = reader.groups
    else:
        groups = analog_groups(native['instruments']) if native.get('instruments') else []
    names = {name for name, _ in groups}
    streams = {s['file']: s for s in stream_tails(folder, 'analog')}
    for name in names - streams.keys():
        streams[name] = dict(file=name, lastPs=None, end=False, issue='SESSION.FIRST_FRAME')
    result['streams'] = [streams[k] for k in sorted(streams)]
    if not complete:
        # A recorder timeout happens before analog creates the binding and CSV.
        target = next((s['targetPs'] for s in streams.values() if 'targetPs' in s), None)
        if groups and 'PRQSTOP' in groups[0][1].get('properties', {}):
            target = int(groups[0][1]['properties']['PRQSTOP'])
        for i, stream in enumerate(result['streams']):
            end = target if target is not None else stream.get('targetPs')
            item = dict(index=i, name=stream['file'], status='untested', lastPs=stream['lastPs'],
                        endPs=end, end=stream['end'])
            result['segments'].append(item)
            if not stream['end']:
                item['missing'] = dict(afterPs=stream['lastPs'], untilPs=end)
                code = stream.get('issue', 'SESSION.STREAM_GAP')
                issues.append((1 if code == 'SESSION.MISMATCH' else 3, code, stream['file']))
        reason = receipt.get('error') or '缺少完整模拟采集报告'
        rc = 1 if receipt.get('exitCode') == 1 else 3
        issues.append((rc, 'SESSION.MISMATCH' if rc == 1 else classify(reason, stage=receipt.get('stage')), reason))
        return

    binding, evaluation = receipt['binding'], receipt['evaluation']
    require(set(streams) == names, '模拟采集文件集合不符')
    models = [(ANALOG_MODEL, 'modelSha256')]
    if reader.mixed:
        models.append((WAVE_MODEL, 'digitalModelSha256'))
    for model, field in models:
        if os.path.lexists(folder / model.name):
            evidence_file(folder, model.name, binding[field])
    copies = list(folder.glob('*.pdsprj'))
    if not copies:
        raise EvidenceMissing('缺少模拟采集工程副本')
    require(len(copies) == 1, '模拟采集目录工程不唯一')
    project = evidence_file(folder, copies[0].name, binding['projectSha256'])
    evidence_file(folder, project.with_suffix('.SDF').name, binding['sdfSha256'])
    require({r['program']: r['sha256'] for r in native['firmware']} == binding['firmware'], '采集固件清单不符')
    report['checks']['firmwareCopy'] = _firmware(folder, binding)
    # Stream the canonical CSV into the digest without keeping all groups' voltages in memory.
    csv = sha256(CSV_HEADER)

    def verify(item):
        name = item['name']
        tail = streams[name]
        item.update(lastPs=tail['lastPs'], end=tail['end'], firstPs=tail.get('firstPs'))
        if tail.get('issue') == 'SESSION.FIRST_FRAME':
            raise EvidenceMissing(f'SESSION.FIRST_FRAME {name} 缺少完整首帧')
        item.update(reader.read_group(item['index'], csv.update))

    for i, (name, _) in enumerate(groups):
        check(i, name, reader.end, verify)
    if all(s['status'] == 'pass' for s in result['segments']):
        reader.verify_exports(csv.hexdigest())
        report['checks']['analogFirstCallback'] = _analog_journal(folder, result['processes'], receipt,
                                                                 project, result['streams'])
    rc = receipt['exitCode']
    require(receipt['status'] == evaluation['status'] and rc == {'pass': 0, 'fail': 1, 'untested': 3}[receipt['status']],
            '原始模拟测量状态与退出码不符')
    if rc:
        issues.append((rc, 'ASSERT.MISMATCH' if rc == 1 else 'ASSERT.INCOMPLETE', 'analog.report.json'))


def _wave_sessions(folder, check):
    data = read_json(evidence_file(folder, 'session.json'))
    start, end, channels = validate_settings(read_json(evidence_file(folder, 'wave.json')))
    capture = folder / 'capture'
    require(not capture.is_symlink() and data.get('recorder') == WAVE_SHA256
            and not os.path.lexists(folder / 'active.txt') and not any(capture.glob('group-*.raw')),
            '记录器版本不符或含未归档的活动会话')
    for pattern, field in [('*.pdsprj', 'project'), ('*.hex', 'firmware')]:
        copies = list(capture.glob(pattern))
        if not copies:
            raise EvidenceMissing(f'采集目录缺少 {pattern}')
        require(len(copies) == 1, '采集目录有多个工程或固件候选')
        evidence_file(capture, copies[0].name, data.get(field) or '')
    runs = data.get('runs')
    require(isinstance(runs, list) and runs, '缺少分段记录')
    require(len({r['name'] for r in runs}) == len(runs), '分段名称重复')
    for i, row in enumerate(runs):
        name = row['name']
        require(re.fullmatch('[A-Za-z0-9_-]+', name) and not (folder / name).is_symlink()
                and type(row['pid']) is int and row['pid'] > 0 and type(row['window']) is int
                and row['window'] >= 0 and isinstance(row['files'], dict), '会话路径或进程记录无效')
        require(row['window'] == 0 if not i else row['window'] == runs[i-1]['window'] + int(row['pid'] != runs[i-1]['pid']),
                '进程与重开记录不一致')

        def verify_wave(item, row=row, name=name):
            evidence_file(folder, f"window-{row['window']}.SDF", row['sdf'])
            _wave_segment(folder / name, item, row['files'], list(channels), start, end)

        segment = check(i, name, end, verify_wave)
        segment.update(pid=row['pid'], window=row['window'],
                       transition='start' if not i else 'restart' if runs[i-1]['pid'] == row['pid'] else 'reopen')


def _wave_review(folder, report, check, issues):
    journals = report['result']['processes']
    receipt = read_json(evidence_file(folder, 'wave.report.json'))
    if receipt.get('exitCode') == 0:
        require(receipt.get('command') == 'wave' and receipt.get('source') == 'vsm'
                and receipt.get('status') == 'pass' and receipt.get('checks', {}).get('execution') == 'pass',
                '缺少原生采集报告')
        binding = receipt['binding']
        require(binding.get('modelSha256') == WAVE_SHA256, '原生模型版本不符')
        copies = list(folder.glob('*.pdsprj'))
        if not copies:
            raise EvidenceMissing('缺少波形采集工程副本')
        require(len(copies) == 1 and not copies[0].is_symlink() and digest(copies[0]) == binding['projectSha256'],
                '波形工程与摘要不符')
        evidence_file(folder, copies[0].with_suffix('.SDF').name, binding['sdfSha256'])
        report['checks']['firmwareCopy'] = _firmware(folder, binding)
        if journals:
            require(len(journals) == 1 and journals[0]['cleanup']['kind'] == 'wave' and
                    journals[0]['cleanup']['pid'] == receipt['result']['verificationPid']
                    and len(journals[0]['firstWaitNs']) == 1, '波形日志与采集报告不匹配')
        raw = receipt['binding']['raw']
        sig = dict(raw, **{'wave.vcd': receipt['traceSha256']})
        summary = receipt['result']['summary']
        start, end = summary['startPs'], summary['endPs']
        names = list(receipt['result']['channels'])
        check(0, 'wave', end, lambda item: _wave_segment(folder, item, sig, names, start, end))
    elif not issues:
        issues.append((3, classify(receipt.get('error'), stage=receipt.get('stage')), 'wave.report.json'))


def _run_segments(folder, runs, files, check):
    for i, row in enumerate(runs):
        name = f'raw/{i}.raw'
        check(i, name, row['endPs'], lambda item, name=name, row=row: _run_segment(
            evidence_file(folder, name), item, files.get(name), row))


def _run_review(folder, report, check, issues, problem):
    segments, journals = report['result']['segments'], report['result']['processes']
    data = read_json(evidence_file(folder, 'replay.json'))
    source = read_json(evidence_file(folder, 'report.json'))
    runs = capture_review.run_sessions(folder, data, source)
    _run_segments(folder, runs, data['files'], check)
    try:
        transitions = _run_windows(folder, data, journals)
        report['checks']['firmwareCopy'] = _firmware(folder / 'project', data['binding'],
                                                    archived='windows' not in data['binding'])
        for item, transition in zip(segments, transitions):
            item.update(endAction=transition)
    except (EvidenceMissing, OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        problem(exc, 'replay.json')
    if source.get('exitCode') != 0:
        issues.append((1 if source.get('exitCode') == 1 else 3, 'SESSION.ASSERT_TIMEOUT', 'report.json'))


def _partial_run(folder, result, check, issues):
    source = read_json(evidence_file(folder, 'report.json'))
    partial = source.get('partial', {})
    require(source.get('command') == 'run' and not (folder / 'raw').is_symlink(), '缺少闭环采集报告')
    _run_segments(folder, partial.get('completed', []), partial.get('files', {}), check)
    raw = folder / 'raw/stream.raw'
    if raw.is_file():
        result['interrupted'] = raw_tail(evidence_file(folder, 'raw/stream.raw'))
    if not issues:
        issues.append((3, partial.get('fault', 'SESSION.STREAM_GAP'), '缺少完整会话回执'))


def review(folder, report):
    """Check each segment independently. A later complete segment never fills an earlier gap."""
    from . import diagnostics

    report.update(stage='replay', source='replay')
    report['checks'].update(execution='untested', nativeSdf='untested', function='untested')
    segments, journals = [], []
    result = report['result'] = dict(segments=segments, processes=journals, physicalPowerLoss='untested')
    issues = []

    def problem(exc, name):
        code = 1 if isinstance(exc, (ValueError, KeyError, TypeError, IndexError, AttributeError)) else 3
        reason = 'SESSION.FIRST_FRAME' if str(exc).startswith('SESSION.FIRST_FRAME') else 'SESSION.STREAM_GAP'
        issues.append((code, 'SESSION.MISMATCH' if code == 1 else reason, f'{name}: {exc}'))
        return code

    entries = [name for name in ('session.json', 'replay.json', 'wave.report.json', 'analog.report.json')
               if (folder / name).is_file()]
    require(len(entries) <= 1, '混有不同会话的原始回执')
    for path in sorted(folder.glob('desktop-*.jsonl')):
        try:
            rows = read_journal(path)
        except (EvidenceMissing, OSError, ValueError) as exc:
            problem(exc, path.name)
            continue
        cleanup = rows[-1]
        fault = next((r for r in rows if r['stage'] == 'fault'), None)
        journals.append(dict(file=path.name, cleanup=cleanup, fault=fault,
                             firstWaitNs=[r['firstWaitNs'] for r in rows if r['stage'] == 'firstCallback']))
        if fault or not cleanup.get('exited') or cleanup.get('forced') or cleanup.get('exitCode') != 0:
            issues.append((3, fault.get('code', 'SESSION.ERROR') if fault else 'SESSION.EXIT', path.name))
    if (folder / 'clock.json').is_file():
        data = read_json(evidence_file(folder, 'clock.json'))
        result['clock'] = progress(data.get('ticksPsNs'), data.get('totalNs'))
        if result['clock']['state'] in ('stalled', 'unobserved'):
            code = 'SESSION.STALLED' if result['clock']['state'] == 'stalled' else 'SESSION.FIRST_FRAME'
            issues.append((3, code, 'clock.json'))

    def check(index, name, end, action):
        item = dict(index=index, name=name, endPs=end, lastPs=None, status='untested')
        segments.append(item)
        try:
            action(item)
            item['status'] = 'pass'
        except (EvidenceMissing, OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
            code = problem(exc, name)
            item.update(error=str(exc), status='fail' if code == 1 else 'untested',
                        missing=dict(afterPs=item['lastPs'], untilPs=end))
        return item

    if (folder / 'session.json').is_file():
        _wave_sessions(folder, check)
    elif (folder / 'replay.json').is_file():
        _run_review(folder, report, check, issues, problem)
    elif (folder / 'analog.report.json').is_file():
        try:
            receipt = read_json(evidence_file(folder, 'analog.report.json'))
            _analog_review(folder, receipt, report, check, issues)
        except (EvidenceMissing, OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
            problem(exc, 'analog.report.json')
    elif (folder / 'wave.report.json').is_file():
        _wave_review(folder, report, check, issues)
    elif (folder / 'report.json').is_file():
        _partial_run(folder, result, check, issues)
    elif not issues:
        raise EvidenceMissing('缺少可复判的原始会话与摘要')
    result['completed'] = sum(item['status'] == 'pass' for item in segments)
    if issues:
        code = min(i[0] for i in issues)
        _, key, report['error'] = next(item for item in issues if item[0] == code)
        diagnostics.finish(report, code, error_code=key)
        result['issues'] = [dict(exitCode=c, code=k, detail=d) for c, k, d in issues]
        return code
    report['checks']['segments'] = 'pass'
    report['stage'] = 'complete'
    return 0
