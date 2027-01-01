"""Observe accepted SPICE transient points on a copy, optionally with a bounded PWL source."""

import csv
import io
import math
import os
from pathlib import Path
import re
import uuid

from . import injection, wave
from .instrument_cli import desktop_path
from .instruments import AnalogTap, DigitalTap, InstrumentPlan, keys, read_json, require
from .digital_wave import summarize, to_vcd
from .wave_raw import parse_group
from .pipeline import EvidenceMissing, digest, evidence_file

MODEL = Path(__file__).resolve().parent / 'resources/vsm' / AnalogTap.dll
MODEL_SHA256 = 'b3af1330bea1d27ac18b37611d8e7fb57a4e76ec59ca9d541f9f5127dfea1d14'
PS = 10**12
_DECIMAL = re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?')


def register(sub):
    p = sub.add_parser('analog', help='在副本记录 SPICE 接受的解算点，导出电压 CSV 与测量结果')
    p.add_argument('project', type=Path)
    p.add_argument('--plan', required=True, type=Path)
    p.add_argument('--analysis', type=Path, help='仅随 --replay 使用，在原计划复核后追加测量与断言')
    p.add_argument('-o', '--out', required=True, type=Path)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--replay', type=Path)
    mode.add_argument('--pds', type=Path)
    p.add_argument('--timeout', type=int, default=45)


def _number(x):
    return type(x) in (float, int) and abs(x) <= 1e10 and math.isfinite(x)


def settings(data):
    keys(
        data,
        {'schemaVersion', 'channels', 'endPs', 'maxStepPs'},
        {'startPs', 'source', 'measure', 'derive', 'assertions', 'digital'},
        'analog',
    )
    _, end, channels = wave._validate_settings(
        {k: v for k, v in data.items() if k in ('schemaVersion', 'channels', 'endPs', 'startPs')}
    )
    require(
        len(channels) <= 64 and all(re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,62}', n) for n in channels),
        '需 1–64 个 ASCII 通道标识符',
    )
    require(isinstance(data.get('derive', {}), dict), 'derive 须为对象')
    if 'digital' in data:
        wave._validate_settings(dict(schemaVersion=1, endPs=end, channels=data['digital']))
        require(
            not set(data['digital']).intersection((*channels, *data.get('derive', {}))),
            '数字、模拟或推导通道重名',
        )
    step = data['maxStepPs']
    require(type(step) is int and 1 <= step <= end and end <= step * 999999, '步长或预计点数超限')
    if 'source' in data:
        src = data['source']
        keys(src, {'channel', 'reference', 'rangeV', 'ohms', 'pwl'}, set(), 'source')
        require(
            isinstance(src['channel'], str) and src['channel'] in channels and src['reference'] == 'GND',
            '激励必须指定测量通道并以 GND 为参考',
        )
        require(_number(src['ohms']) and 0.001 <= src['ohms'] <= 1e9, '源阻抗超限')
        limits = src['rangeV']
        require(
            isinstance(limits, list)
            and len(limits) == 2
            and all(map(_number, limits))
            and -100 <= limits[0] < limits[1] <= 100,
            '需明确量程，限 ±100 V',
        )
        points = src['pwl']
        require(isinstance(points, list) and 1 <= len(points) <= 4096, '激励需 1–4096 个拐点')
        last = -1
        for p in points:
            require(
                isinstance(p, list)
                and len(p) == 2
                and type(p[0]) is int
                and last < p[0] <= end
                and _number(p[1])
                and limits[0] <= p[1] <= limits[1],
                'PWL 时刻须严格递增且电压在量程内',
            )
            last = p[0]
        require(points[0][0] == 0, '需要零时刻的初始源电压')
    return data


def taps(data, before):
    if any(row['status'] != 'present' for row in before['firmware']):
        raise EvidenceMissing('工程缺少同版固件')
    require(
        not any(
            i['properties'].get('MODDLL', '').upper() in (AnalogTap.dll, DigitalTap.dll)
            for i in before['instruments']
        ),
        '请使用未含记录器的原件',
    )
    rows = []
    groups = []
    for kind, prefix in [('channels', 'PRQANA'), ('digital', 'PRQDIG')]:
        targets = data.get(kind, {})
        for idx in range(0, len(targets), 4):
            names = list(targets)[idx : idx + 4]
            pins = dict.fromkeys('ABCD')
            pins.update(zip('ABCD', (targets[k] for k in names)))
            rows.append(
                dict(ref=f'{prefix}{idx // 4}', kind='oscilloscope', pins=pins, config={'HORIZVAL': '0.001'})
            )
            groups.append((kind, idx // 4, names))
    plan, positions, records = injection._bind(rows, before)
    probes = []
    source = data.get('source', {}).get('channel')
    for i, inst in enumerate(plan.instruments):
        kind, group, names = groups[i]
        if kind == 'digital':
            config = dict(PRQGROUP=group, PRQSTOP=data['endPs'])
            probes.append(DigitalTap(inst.ref, inst.kind, inst.pins, config, inst.sdf_ref))
            records[i].update(kind='digitalRecorder', channels=names)
            continue
        active = names.index(source) + 1 if source in names else 0
        if active:
            require(not records[i]['targets']['ABCD'[active - 1]]['rail'], '不得直接驱动供电轨')
        config = dict(
            PRQGROUP=group,
            PRQCOUNT=len(names),
            PRQSTOP=data['endPs'],
            PRQSTEP=data['maxStepPs'],
            PRQSOURCE=active,
        )
        probes.append(AnalogTap(inst.ref, inst.kind, inst.pins, config, inst.sdf_ref))
        records[i].update(kind='spiceRecorder', channels=names, sourcePin=active)
    return InstrumentPlan(tuple(probes), None), positions, records


def config_text(record, data, session):
    source = data['source'] if record['sourcePin'] else {}
    return f'{session} {source.get("ohms", 0):.17g}\n' + ''.join(
        f'{p} {v:.17g}\n' for p, v in source.get('pwl', [])
    )


def _raw_number(text):
    require(_DECIMAL.fullmatch(text), '原始记录数值格式不符')
    value = float(text)
    require(math.isfinite(value), '原始记录含非有限数值')
    if value == 0.0:
        require(not re.search('[1-9]', text.lower().partition('e')[0]), '原始记录中非零值下溢')
    return value


def parse(path, session, group, names, data):
    header = f'PRQA1 {session} {group} {len(names)} {data["endPs"]} {data["maxStepPs"]} s V\n'
    rows = []
    # Match Probe::accept in seconds before rounding any labels to picoseconds.
    start = data.get('startPs', 0) * 1.0e-12 + 1.0e-16
    stop = data['endPs'] * 1.0e-12 - 1.0e-16
    with path.open('r', encoding='ascii', newline='') as stream:
        require(stream.readline() == header, f'{path.name} 单位、会话或组不符')
        for line in stream:
            if not line.endswith('\n') or line.startswith('OVERFLOW'):
                raise EvidenceMissing(f'{path.name} 在第 {len(rows)} 帧截断或溢出')
            if line.startswith('END '):
                require(line == f'END {len(rows)}\n' and not stream.read(1), 'END 计数不符或尾部多出数据')
                break
            parts = line.split()
            require(
                len(parts) == len(names) + 2 and parts[0] == str(len(rows)) and len(rows) < 1000000,
                '帧宽、序号或上限不符',
            )
            require(not rows or rows[-1][0] < stop, '到达原生终点后仍有额外帧')
            seconds, *volts = map(_raw_number, parts[1:])
            require(0 <= seconds <= 7200, '时钟越界')
            require(not rows or seconds >= rows[-1][0], '求解器时间倒退')
            rows.append((seconds, round(seconds * PS), volts))
        else:
            raise EvidenceMissing(
                f'{path.name} 缺少 END，最后有效时刻 {rows[-1][1] if rows else None} ps，目标 {data["endPs"]} ps'
            )
    if len(rows) < 2 or rows[0][0] > start or rows[-1][0] < stop:
        raise EvidenceMissing(
            f'{path.name} 实际覆盖 {rows[0][0] if rows else None} 至 {rows[-1][0] if rows else None} s，目标 {data["endPs"]} ps'
        )
    return rows


def read_samples(folder, records, data, session):
    export = io.StringIO(newline='')
    writer = csv.writer(export, lineterminator='\n')
    writer.writerow(['group', 'sequence', 'seconds', 'ps', 'channel', 'reference', 'unit', 'value', 'valid'])
    channels = {k: [] for k in data['channels']}
    groups = []
    for i, rec in enumerate(records):
        names = rec['channels']
        raw = parse(folder / f'analog-{i:02d}.raw', session, i, names, data)
        gaps = [b[1] - a[1] for a, b in zip(raw, raw[1:])]
        groups.append(
            dict(
                channels=names,
                frames=len(raw),
                startPs=raw[0][1],
                endPs=raw[-1][1],
                maxGapPs=max(gaps),
                sameTime=gaps.count(0),
            )
        )
        for seq, (seconds, ps, values) in enumerate(raw):
            for name, v in zip(names, values):
                writer.writerow([i, seq, format(seconds, '.17g'), ps, name, 'GND', 'V', format(v, '.17g'), 1])
                col = channels[name]
                if col and col[-1][0] == ps:
                    col[-1] = (ps, v)
                else:
                    col.append((ps, v))
    return channels, groups, export.getvalue().encode('ascii')


def _fields(obj, label, fields):
    require(isinstance(obj, dict), f'{label} 须为对象')
    missing = set(fields) - obj.keys()
    if missing:
        raise EvidenceMissing(f'{label} 缺少 {sorted(missing)}')


def _receipt(folder, inputs, digital):
    old = read_json(evidence_file(folder, 'analog.report.json'))
    _fields(old, '实采回执', ('protocolVersion', 'command', 'inputs', 'source', 'stage', 'checks'))
    require(type(old['protocolVersion']) is int and old['protocolVersion'] == 1
            and old['command'] == 'analog' and old['source'] == 'vsm' and old['inputs'] == inputs,
            '原始工程、计划或实采来源不匹配')
    if old['stage'] != 'complete':
        raise EvidenceMissing(f'原生采集未完成，停在 {old["stage"]}')
    _fields(old, '实采回执', ('binding', 'traceSha256', 'exitCode', 'status', 'evaluation', 'result'))
    stages = ('capture', 'nativeSdf', 'readback', 'sdfComparison', 'execution', 'waveform')
    _fields(old['checks'], 'checks', (*stages, 'function'))
    if any(old['checks'][k] == 'untested' for k in stages):
        raise EvidenceMissing('原生采集缺少完整检查')
    require(all(old['checks'][k] == 'pass' for k in stages), '原生采集未通过检查')
    result, binding = old['result'], old['binding']
    _fields(result, 'result', ('sdfBound', 'sdfStatus', 'sourceSha256', 'planSha256', 'projectSha256',
                               'originalsUnchanged', 'instruments', 'firmware', 'comparison', 'channels', 'groups'))
    hashes = ['projectSha256', 'modelSha256', 'sdfSha256']
    if digital:
        hashes.extend(('digitalModelSha256', 'vcdSha256'))
    _fields(binding, 'binding', (*hashes, 'session', 'files', 'firmware'))
    require(isinstance(binding['session'], str) and re.fullmatch('[0-9a-f]{32}', binding['session']),
            '采集会话不符')
    require(isinstance(binding['files'], dict) and isinstance(binding['firmware'], dict), '证据清单格式不符')
    signatures = [old['traceSha256'], *(binding[k] for k in hashes),
                  *binding['files'].values(), *binding['firmware'].values()]
    require(all(isinstance(s, str) and re.fullmatch('[0-9a-f]{64}', s) for s in signatures), '实采摘要格式不符')
    require(result['sdfBound'] is True and result['sdfStatus'] == 'pass'
            and result['sourceSha256'] == inputs['project'] and result['planSha256'] == inputs['plan']
            and result['projectSha256'] == binding['projectSha256'], '原生绑定信息不匹配')
    return old


def additional_plan(capture, analysis):
    """沿用已绑定的接线、激励与步长，独立声明要复算的统计窗及判据。"""
    keys(analysis, {'schemaVersion'}, {'startPs', 'measure', 'derive', 'assertions'}, 'analysis')
    require(analysis.get('measure') or analysis.get('assertions'), '追加分析需要测量或断言')
    start = analysis.get('startPs', capture.get('startPs', 0))
    require(type(start) is int and start >= capture.get('startPs', 0), '追加窗口不得早于原计划')
    return settings({**{k: v for k, v in capture.items() if k not in ('measure', 'derive', 'assertions')},
                     **analysis})


def execute(args, report):
    from . import analog_stats

    report.update(stage='plan', source='replay' if args.replay else 'vsm')
    out = args.out.absolute()
    require(not os.path.lexists(out), '请使用新的输出目录')
    require(args.project.suffix.lower() == '.pdsprj' and 1 <= args.timeout <= 7200, '工程类型或超时无效')
    paths = {'project': args.project.absolute(), 'plan': args.plan.absolute()}
    inputs = report['inputs'] = {k: digest(p) for k, p in paths.items()}
    data = settings(read_json(args.plan))
    analog_stats.validate(data)
    extra = None
    if getattr(args, 'analysis', None):
        require(args.replay, '--analysis 仅用于 --replay，实采请在 --plan 内声明测量')
        paths['analysis'] = args.analysis.absolute()
        inputs['analysis'] = digest(paths['analysis'])
        extra = additional_plan(data, read_json(paths['analysis']))
        analog_stats.validate(extra)
    checks = report['checks']
    checks.update(
        readback='untested',
        nativeSdf='untested',
        execution='untested',
        capture='untested',
        sdfComparison='untested',
        waveform='untested',
        function='untested',
    )
    report['stage'] = 'binding'
    if args.replay:
        out.mkdir(parents=True)
        report['reportPath'] = str(out / 'analog.report.json')
        folder = args.replay.absolute()
        old = _receipt(folder, {k: inputs[k] for k in ('project', 'plan')}, 'digital' in data)
        binding = old['binding']
        session = binding['session']
        project = evidence_file(folder, args.project.name, binding['projectSha256'])
        before, original = injection._read(args.project, inputs['project'])
        plan, positions, records = taps(data, before)
        after, files = injection._read(project)
        require(
            files.keys() == original.keys()
            and {n for n in files if files[n] != original[n]} == {'ROOT.DSN', 'ROOT.CDB'},
            '采集副本成员变化不符',
        )
        comparison = injection._readback(before, after, plan, positions, records)
        result = report['result'] = dict(
            comparison=comparison, instruments=records, firmware=before['firmware']
        )
        require(
            all(old['result'].get(k) == v for k, v in result.items())
            and old['result'].get('originalsUnchanged') is True,
            '原生接线或固件不符',
        )
        checks['readback'] = 'pass'
    else:
        folder = out
        session = uuid.uuid4().hex
        exe = desktop_path(args.pds)
        project, plan, after, unchanged = injection._prepare(
            args, report, paths, lambda _, before: taps(data, before)
        )
        result = report['result']
        records = result['instruments']
    result.update(
        mode='analog',
        sampler='SPICE.accept',
        unit='V',
        reference='GND',
        sourceModel=data.get('source'),
        requestedMaxStepPs=data['maxStepPs'],
    )
    sdf = project.with_suffix('.SDF')
    probes = [r for r in records if r['kind'] == 'spiceRecorder']
    digital = [r for r in records if r['kind'] == 'digitalRecorder']
    raw = [folder / f'analog-{i:02d}.raw' for i in range(len(probes))]
    events = [folder / f'group-{i:02d}.raw' for i in range(len(digital))]
    for rec, f in zip(probes, raw):
        path = f.with_suffix('.in')
        expected = config_text(rec, data, session).encode('ascii')
        if args.replay:
            require(evidence_file(folder, path.name).read_bytes() == expected, '采集输入或会话不匹配')
        else:
            with path.open('xb') as stream:
                stream.write(expected)

    def compare():
        report['stage'] = 'compare'
        evidence_file(folder, project.name, after['source']['sha256'])
        injection._compare_sdf(evidence_file(folder, sdf.name), project.name, after, plan)
        checks['sdfComparison'] = 'pass'
        if not args.replay:
            checks['nativeSdf'] = result['sdfStatus'] = 'pass'
            result['sdfBound'] = True

    if args.replay:
        compare()
    else:
        try:
            wave._capture(
                exe,
                project,
                sdf,
                raw + events,
                args.timeout,
                compare,
                report,
                recorder=(MODEL, MODEL_SHA256, 'PRQ_ANALOG_DIR'),
                digital=bool(digital),
            )
        finally:
            result['originalsUnchanged'] = unchanged()
        require(result['originalsUnchanged'], '实采期间原件变化')
    report['stage'] = 'sample'
    files = [*raw, *events, *(p.with_suffix('.in') for p in raw)]
    require(
        not {p.name for pattern in ('*.raw', 'analog-*.in') for p in folder.glob(pattern)}
        - {p.name for p in files},
        '未声明的采集组',
    )
    bound = report['binding'] = dict(
        modelSha256=MODEL_SHA256,
        session=session,
        projectSha256=after['source']['sha256'],
        sdfSha256=digest(sdf),
        firmware={f['program']: f['sha256'] for f in after['firmware']},
        files={p.name: digest(evidence_file(folder, p.name)) for p in files},
    )
    points, groups, csv_bytes = read_samples(folder, probes, data, session)
    if digital:
        signals = {}
        start, end = data.get('startPs', 0), data['endPs']
        for index, (record, path) in enumerate(zip(digital, events)):
            group, _ = parse_group(path, index, record['channels'], start, end)
            signals.update(group)
        result['digital'] = summarize(signals, start, end)
        vcd = to_vcd(signals, start, end).encode('utf-8')
        bound['digitalModelSha256'] = wave.MODEL_SHA256
        if args.replay:
            require(
                evidence_file(folder, 'wave.vcd', binding.get('vcdSha256', '')).read_bytes() == vcd,
                '数模同窗 VCD 与原始记录不符',
            )
        from hashlib import sha256

        bound['vcdSha256'] = sha256(vcd).hexdigest()
    if args.replay:
        _fields(binding['files'], 'binding.files', bound['files'])
        _fields(binding['firmware'], 'binding.firmware', bound['firmware'])
        require(binding == bound, '模拟原始文件、网表或模型摘要不符')
    else:
        checks['capture'] = checks['execution'] = 'pass'
    report['stage'] = 'analysis'
    evaluation = analog_stats.analyze(points, data)
    report['evaluation'] = evaluation
    report['startup'] = analog_stats.startup(points, data)
    result.update(channels=evaluation['channels'], groups=groups)
    if args.replay:
        require(
            type(old['exitCode']) is int and old['status'] == evaluation['status']
            and old['exitCode'] == {'pass': 0, 'fail': 1, 'untested': 3}[evaluation['status']]
            and old['checks'].get('function')
            == (evaluation['status'] if data.get('assertions') else 'untested'),
            '实采测量结论不符',
        )
        require(
            old.get('evaluation') == evaluation and all(old['result'].get(k) == v for k, v in result.items()),
            '重算的采样窗口、接线或测量结果不符',
        )
        require('startup' not in old or old['startup'] == report['startup'], '重算的启动间隙不符')
        require(
            evidence_file(folder, 'analog.csv', old['traceSha256']).read_bytes() == csv_bytes,
            '重算的模拟 CSV 不符',
        )
    if extra:
        additional = analog_stats.analyze(points, extra)
        additional['startup'] = analog_stats.startup(points, extra)
        checks['additionalAnalysis'] = additional['status']
        # 追加窗口通过也保留原计划的失败或缺证，诊断仍指向最高优先级的首个偏差。
        first = min((dict(d, plan=key) for key, item in [('capture', evaluation), ('analysis', additional)]
                     if (d := item['firstDifference'])), key=lambda d: (d['status'] != 'fail', d['atPs']), default=None)
        evaluation.update(captureStatus=evaluation['status'], captureFirstDifference=evaluation['firstDifference'],
                          additional=additional, status=first['status'] if first else 'pass', firstDifference=first)
    for name, sha in {
        **bound['files'],
        **bound['firmware'],
        project.name: bound['projectSha256'],
        sdf.name: bound['sdfSha256'],
    }.items():
        evidence_file(folder, name, sha)
    require(all(digest(p) == inputs[k] for k, p in paths.items()), '处理期间输入变化')
    if digital:
        with (out / 'wave.vcd').open('xb') as stream:
            stream.write(vcd)
    with (out / 'analog.csv').open('xb') as stream:
        stream.write(csv_bytes)
    report['traceSha256'] = digest(out / 'analog.csv')
    checks['waveform'] = 'pass'
    if data.get('assertions') or extra and extra.get('assertions'):
        checks['function'] = evaluation['status']
    report['stage'] = 'complete'
    return {'pass': 0, 'fail': 1, 'untested': 3}[evaluation['status']]
