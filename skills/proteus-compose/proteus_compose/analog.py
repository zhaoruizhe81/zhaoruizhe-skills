"""Observe accepted SPICE transient points on a copy, optionally with a bounded PWL source."""

from hashlib import sha256
import io
import math
import os
from pathlib import Path
import re
import uuid

from .backend_registry import desktop_path
from .command_registry import add_command
from .evidence_io import EvidenceMissing, digest, evidence_file
from .validation import keys, read_json, require
from . import analog_stats, capture_io, capture_review, injection_review, injection
from .instruments import AnalogTap, DigitalTap, InstrumentPlan
from .digital_wave import summarize, to_vcd
from .wave_raw import parse_group
from .runtime import ANALOG_MODEL as MODEL, ANALOG_SHA256 as MODEL_SHA256, WAVE_SHA256

PS = capture_io.PS
config_text = capture_io.config_text
parse = capture_io.parse_analog
_raw_number = capture_io.raw_number
_fields = capture_review.fields


def register(sub):
    p = add_command(sub, 'analog')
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
    _, end, channels = capture_io.validate_settings(
        {k: v for k, v in data.items() if k in ('schemaVersion', 'channels', 'endPs', 'startPs')}
    )
    require(
        len(channels) <= 64 and all(re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,62}', n) for n in channels),
        '需 1–64 个 ASCII 通道标识符',
    )
    require(isinstance(data.get('derive', {}), dict), 'derive 须为对象')
    if 'digital' in data:
        capture_io.validate_settings(dict(schemaVersion=1, endPs=end, channels=data['digital']))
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
    plan, positions, records = injection_review.bind(rows, before)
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


def read_samples(folder, records, data, session):
    export = io.BytesIO()
    export.write(capture_io.CSV_HEADER)
    channels = {k: [] for k in data['channels']}
    groups = []
    for i, rec in enumerate(records):
        groups.append(capture_io.analog_group(folder / f'analog-{i:02d}.raw', session, i, rec['channels'],
                                              data, export.write, channels))
    return capture_io.settled(channels), groups, export.getvalue()


def _receipt(folder, inputs, digital):
    return capture_review.analog_receipt(read_json(evidence_file(folder, 'analog.report.json')), inputs, digital)


def additional_plan(capture, analysis):
    """沿用已绑定的接线、激励与步长，独立声明要复算的统计窗及判据。"""
    keys(analysis, {'schemaVersion'}, {'startPs', 'measure', 'derive', 'assertions'}, 'analysis')
    require(analysis.get('measure') or analysis.get('assertions'), '追加分析需要测量或断言')
    start = analysis.get('startPs', capture.get('startPs', 0))
    require(type(start) is int and start >= capture.get('startPs', 0), '追加窗口不得早于原计划')
    return settings({**{k: v for k, v in capture.items() if k not in ('measure', 'derive', 'assertions')},
                     **analysis})


def _describe(result, data):
    result.update(mode='analog', sampler='SPICE.accept', unit='V', reference='GND',
                  sourceModel=data.get('source'), requestedMaxStepPs=data['maxStepPs'])


def _analyze(report, points, data, groups):
    report['stage'] = 'analysis'
    evaluation = report['evaluation'] = analog_stats.analyze(points, data)
    report['startup'] = analog_stats.startup(points, data)
    report['result'].update(channels=evaluation['channels'], groups=groups)
    return evaluation


def review(folder, original, plan_path):
    """Verify a native archive and the original measurement verdict without publishing a replay."""
    require(original.suffix.lower() == '.pdsprj', '工程类型无效')
    paths = dict(project=original, plan=plan_path)
    report = dict(inputs={k: digest(p) for k, p in paths.items()}, checks={})
    data = settings(read_json(plan_path))
    analog_stats.validate(data)
    return _review(folder, paths, data, report)


def _review(folder, paths, data, report):
    files = capture_io.CaptureFiles(folder)
    inputs = {k: report['inputs'][k] for k in ('project', 'plan')}
    old = read_json(files('analog.report.json'))
    reader = capture_review.AnalogReview(files, old, inputs=inputs, plan=data)
    binding = old['binding']
    project, plan, after, result = capture_review.bind_project(folder, paths['project'], old, lambda b: taps(data, b))
    report['result'] = result
    report['checks']['readback'] = 'pass'
    _describe(result, data)
    report['stage'] = 'compare'
    sdf = evidence_file(folder, project.with_suffix('.SDF').name, binding['sdfSha256'])
    injection_review.compare_sdf(sdf, project.name, after, plan)
    report['checks']['sdfComparison'] = 'pass'
    report['stage'] = 'sample'
    capture, exports = reader.read()
    bound = report['binding'] = dict(modelSha256=MODEL_SHA256, session=capture.session,
                                    projectSha256=after['source']['sha256'], sdfSha256=digest(sdf),
                                    firmware={f['program']: f['sha256'] for f in after['firmware']},
                                    files={name: files.inputs[name] for name in binding['files']})
    if capture.digital:
        result['digital'] = old['result']['digital']
        bound.update(digitalModelSha256=WAVE_SHA256, vcdSha256=sha256(exports['wave.vcd']).hexdigest())
    _fields(binding['firmware'], 'binding.firmware', bound['firmware'])
    require(binding == bound, '模拟原始文件、网表或模型摘要不符')
    evaluation = _analyze(report, capture.settled(), data, old['result']['groups'])
    require(type(old['exitCode']) is int and old['status'] == evaluation['status']
            and old['exitCode'] == {'pass': 0, 'fail': 1, 'untested': 3}[evaluation['status']]
            and old['checks'].get('function') == (evaluation['status'] if data.get('assertions') else 'untested'),
            '实采测量结论不符')
    require(old.get('evaluation') == evaluation and all(old['result'].get(k) == v for k, v in result.items()),
            '重算的采样窗口、接线或测量结果不符')
    require('startup' not in old or old['startup'] == report['startup'], '重算的启动间隙不符')
    capture_review.verify_project_files(folder, project, bound, bound['files'])
    require(all(digest(paths[k]) == signature for k, signature in inputs.items()), '处理期间输入变化')
    return capture_review.ProjectCapture(capture, old, data, exports)


def _native(args, report, paths, data):
    folder = args.out.absolute()
    session = uuid.uuid4().hex
    exe = desktop_path(args.pds)
    project, plan, after, unchanged = injection._prepare(args, report, paths, lambda _, before: taps(data, before))
    checks, result = report['checks'], report['result']
    records = result['instruments']
    _describe(result, data)
    sdf = project.with_suffix('.SDF')
    probes = [r for r in records if r['kind'] == 'spiceRecorder']
    digital = [r for r in records if r['kind'] == 'digitalRecorder']
    raw = [folder / f'analog-{i:02d}.raw' for i in range(len(probes))]
    events = [folder / f'group-{i:02d}.raw' for i in range(len(digital))]
    for rec, f in zip(probes, raw):
        path = f.with_suffix('.in')
        expected = config_text(rec, data, session).encode('ascii')
        with path.open('xb') as stream:
            stream.write(expected)

    def compare():
        report['stage'] = 'compare'
        evidence_file(folder, project.name, after['source']['sha256'])
        injection_review.compare_sdf(evidence_file(folder, sdf.name), project.name, after, plan)
        checks['sdfComparison'] = 'pass'
        checks['nativeSdf'] = result['sdfStatus'] = 'pass'
        result['sdfBound'] = True

    try:
        from . import capture_desktop
        capture_desktop.capture_native(exe, project, sdf, raw + events, args.timeout, compare, report,
                                  recorder=(MODEL, MODEL_SHA256, 'PRQ_ANALOG_DIR'), digital=bool(digital))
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
    exports = {'analog.csv': csv_bytes}
    if digital:
        signals = {}
        start, end = data.get('startPs', 0), data['endPs']
        for index, (record, path) in enumerate(zip(digital, events)):
            group, _ = parse_group(path, index, record['channels'], start, end)
            signals.update(group)
        result['digital'] = summarize(signals, start, end)
        vcd = to_vcd(signals, start, end).encode('utf-8')
        bound['digitalModelSha256'] = WAVE_SHA256
        exports['wave.vcd'] = vcd
        bound['vcdSha256'] = sha256(vcd).hexdigest()
    checks['capture'] = checks['execution'] = 'pass'
    _analyze(report, points, data, groups)
    capture_review.verify_project_files(folder, project, bound, bound['files'])
    return exports


def execute(args, report):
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
    checks.update(readback='untested', nativeSdf='untested', execution='untested', capture='untested',
                  sdfComparison='untested', waveform='untested', function='untested')
    report['stage'] = 'binding'
    if args.replay:
        out.mkdir(parents=True)
        report['reportPath'] = str(out / 'analog.report.json')
        reviewed = _review(args.replay.absolute(), paths, data, report)
        exports = reviewed.exports
    else:
        exports = _native(args, report, paths, data)
    evaluation = report['evaluation']
    if extra:
        points = reviewed.capture.settled()
        additional = analog_stats.analyze(points, extra)
        additional['startup'] = analog_stats.startup(points, extra)
        checks['additionalAnalysis'] = additional['status']
        # 追加窗口通过也保留原计划的失败或缺证，诊断仍指向最高优先级的首个偏差。
        first = min((dict(d, plan=key) for key, item in [('capture', evaluation), ('analysis', additional)]
                     if (d := item['firstDifference'])), key=lambda d: (d['status'] != 'fail', d['atPs']), default=None)
        evaluation.update(captureStatus=evaluation['status'], captureFirstDifference=evaluation['firstDifference'],
                          additional=additional, status=first['status'] if first else 'pass', firstDifference=first)
        bound = report['binding']
        capture_review.verify_project_files(args.replay, args.project, bound, bound['files'])
    require(all(digest(p) == inputs[k] for k, p in paths.items()), '处理期间输入变化')
    for name, content in exports.items():
        with (out / name).open('xb') as stream:
            stream.write(content)
    report['traceSha256'] = digest(out / 'analog.csv')
    checks['waveform'] = 'pass'
    if data.get('assertions') or extra and extra.get('assertions'):
        checks['function'] = evaluation['status']
    report['stage'] = 'complete'
    return {'pass': 0, 'fail': 1, 'untested': 3}[evaluation['status']]
