"""Capture native VSM digital events on a project copy and replay without Proteus."""

import os
from pathlib import Path

from .backend_registry import desktop_path
from .command_registry import add_command
from .evidence_io import EvidenceMissing, digest, evidence_file as _file
from .validation import read_json, require
from . import capture_io, capture_review, injection_review, injection
from .digital_wave import summarize, to_vcd
from .instruments import DigitalTap, InstrumentPlan
from .runtime import WAVE_MODEL, WAVE_SHA256 as MODEL_SHA256


MODEL = WAVE_MODEL
_validate_settings = capture_io.validate_settings


def _finished(path):
    from .capture_desktop import finished
    return finished(path)


def _capture(*args, **kwargs):
    from .capture_desktop import capture_native
    return capture_native(*args, **kwargs)


def register(sub):
    cmd = add_command(sub, 'wave')
    cmd.add_argument('project', type=Path, help='未加记录器的原工程')
    cmd.add_argument('--manifest', type=Path, help='核对 v3 节点与工程绑定')
    cmd.add_argument('--plan', type=Path, required=True, help='数字通道和仿真时间窗口 JSON')
    cmd.add_argument('-o', '--out', '--output', type=Path, required=True, help='全新目录')
    source = cmd.add_mutually_exclusive_group()
    source.add_argument('--replay', type=Path, help='含 wave.report.json 与原始记录的原生采集目录')
    source.add_argument('--pds', type=Path, help='Proteus 8.17 的 PDS.EXE')
    cmd.add_argument('--timeout', type=int, default=45, help='等待采集结束的墙钟秒数，默认 45')


def _settings(path):
    return _validate_settings(read_json(path))


def _taps(before, channels, end):
    require(not any(i['properties'].get('MODDLL', '').upper() == DigitalTap.dll for i in before['instruments']),
            '输入已含记录器，请使用原工程')
    if any(i['status'] != 'present' for i in before['firmware']):
        raise EvidenceMissing('采集需要同目录的全部固件')
    occupied = {c['ref'].upper().split(':', 1)[0] for k in ('components', 'generators', 'terminals') for c in before[k]}
    targets = list(channels.values())
    rows = []
    for i in range(0, len(targets), 4):
        ref = f'PRQWAVE{i // 4}'
        while ref in occupied:
            ref += '_'
        pins = dict.fromkeys('ABCD')
        pins.update(zip('ABCD', targets[i:i+4]))
        rows.append(dict(ref=ref, kind='oscilloscope', pins=pins, config={'HORIZVAL': '0.001'}))
    plan, positions, records = injection_review.bind(rows, before)
    taps = []
    for i, inst in enumerate(plan.instruments):
        config = dict(PRQGROUP=i, PRQSTOP=end)
        taps.append(DigitalTap(inst.ref, inst.kind, inst.pins, config, inst.sdf_ref))
        records[i].update(kind='digitalRecorder', channels=list(channels)[4*i:4*i+4])
    return InstrumentPlan(tuple(taps), None), positions, records


def _replay(args, report, folder, channels, end):
    receipt = read_json(_file(folder, 'wave.report.json'))
    return _binding(args.project, report, folder, channels, end, receipt)


def _binding(original, report, folder, channels, end, receipt):
    require(isinstance(receipt, dict) and receipt.get('command') == 'wave' and receipt.get('source') == 'vsm'
            and receipt.get('protocolVersion') == 1 and receipt.get('stage') == 'complete'
            and receipt.get('status') == 'pass' and receipt.get('exitCode') == 0
            and receipt.get('inputs') == report['inputs'], '需要匹配原工程与清单的成功原生采集报告')
    checks = receipt.get('checks')
    require(isinstance(checks, dict) and all(checks.get(key) == 'pass' for key in
            ('readback', 'nativeSdf', 'sdfComparison', 'execution', 'capture', 'waveform')), '原生采集检查项不完整')
    binding = receipt.get('binding')
    require(isinstance(binding, dict) and binding.get('modelSha256') == MODEL_SHA256, '记录器版本或采集绑定不符')
    result = receipt.get('result')
    require(isinstance(result, dict) and result.get('mode') == 'wave' and result.get('status') == 'pass'
            and result.get('continuous') is True and result.get('originalsUnchanged') is True
            and result.get('sdfBound') is True and result.get('sdfStatus') == 'pass'
            and result.get('sourceSha256') == report['inputs']['project']
            and result.get('planSha256') == report['inputs']['plan'], '采集报告的原件或网表绑定不符')
    project, plan, after, checked = capture_review.bind_project(folder, original, receipt,
                                                                lambda b: _taps(b, channels, end))
    if checked['firmware']:
        require(checks.get('firmwareCopy') == 'pass', '原生采集缺少固件副本校验')
    require(result.get('channels') == channels, '采集报告的通道与清单不符')
    report['result'] = checked
    return project, plan, after, receipt


def review(folder, original, plan_path, *, receipt_path=None):
    """Bind the verified raw clock to its original project, adjacent firmware and native SDF."""
    paths = dict(project=original, plan=plan_path)
    report = dict(inputs={k: digest(p) for k, p in paths.items()}, checks={})
    return _review(folder, paths, read_json(plan_path), report, receipt_path)


def _review(folder, paths, data, report, receipt_path=None):
    files = capture_io.CaptureFiles(folder)
    receipt = read_json(files('wave.report.json'))
    if receipt_path is not None and receipt_path != folder / 'wave.report.json':
        require(read_json(receipt_path) == receipt, '采集目录与指定回执不符')
    require(isinstance(receipt, dict) and receipt.get('inputs') == report['inputs'], '采集报告的原件或清单绑定不符')
    start, end, channels = _validate_settings(data)
    exports = {}
    capture = capture_review.review_wave(files, receipt, plan=(start, end, channels), exports=exports)
    project, plan, after, _ = _binding(paths['project'], report, folder, channels, end, receipt)
    checks = report['checks']
    checks['readback'] = 'pass'
    result = report['result']
    result.update(mode='wave', continuous=True, project=str(project), channels=channels)
    report['stage'] = 'compare'
    sdf = _file(folder, project.with_suffix('.SDF').name)
    firmware = {i['program']: i['sha256'] for i in after['firmware']}
    binding = report['binding'] = dict(modelSha256=MODEL_SHA256, projectSha256=after['source']['sha256'],
                                      firmware=firmware, sdfSha256=digest(sdf))
    try:
        injection_review.compare_sdf(sdf, project.name, after, plan)
    except ValueError:
        checks['sdfComparison'] = 'fail'
        raise
    checks['sdfComparison'] = 'pass'
    report['stage'] = 'replay'
    binding['raw'] = {name: capture.inputs[name] for name in capture.groups}
    require(binding == receipt['binding'], '原始波形、固件或网表摘要不符')
    capture_review.verify_project_files(folder, project, binding, binding['raw'])
    for name, signature in firmware.items():
        _file(paths['project'].parent, name, signature)
    require(all(digest(p) == report['inputs'][k] for k, p in paths.items()), '处理期间输入变化')
    return capture_review.ProjectCapture(capture, receipt, data, exports)


def execute(args, report):
    report.update(stage='binding', source='replay' if args.replay else 'vsm')
    require(1 <= args.timeout <= 7200, '超时须为 1–7200 秒')
    require(args.project.suffix.lower() == '.pdsprj', '需要 .pdsprj 工程文件')
    out = args.out.absolute()
    require(not os.path.lexists(out), f'请指定全新输出目录 {out}')
    paths = dict(project=args.project.absolute(), plan=args.plan.absolute())
    report['inputs'] = {k: digest(p) for k, p in paths.items()}
    report['stage'] = 'plan'
    data = read_json(args.plan)
    start, end, channels = _validate_settings(data)
    checks = report['checks']
    checks.update(readback='untested', nativeSdf='untested', sdfComparison='untested',
                  execution='untested', capture='untested', waveform='untested', function='untested')
    if args.replay:
        report['stage'] = 'binding'
        folder = args.replay.absolute()
        out.mkdir(parents=True)
        report['reportPath'] = str(out / 'wave.report.json')
        reviewed = _review(folder, paths, data, report)
        groups = reviewed.receipt['result']['groups']
        summary = reviewed.receipt['result']['summary']
        content = reviewed.exports['wave.vcd']
    else:
        groups, summary, content = _native(args, report, paths, start, end, channels)
    vcd = out / 'wave.vcd'
    with vcd.open('xb') as stream:
        stream.write(content)
    report['traceSha256'] = digest(vcd)
    if not args.replay:
        checks['execution'] = checks['capture'] = 'pass'
    checks['waveform'] = 'pass'
    report['result'].update(groups=groups, summary=summary, vcd=str(vcd), status='pass')
    report['stage'] = 'complete'
    return 0


def _native(args, report, paths, start, end, channels):
    folder = args.out.absolute()
    checks = report['checks']
    report['stage'] = 'environment'
    exe = desktop_path(args.pds)
    project, plan, after, unchanged = injection._prepare(args, report, paths, lambda _, b: _taps(b, channels, end))
    result = report['result']
    result.update(mode='wave', continuous=True, project=str(project), channels=channels)
    sdf = project.with_suffix('.SDF')
    raw = [folder / f'group-{i:02d}.raw' for i in range(len(plan.instruments))]
    firmware = {i['program']: i['sha256'] for i in after['firmware']}
    binding = report['binding'] = dict(modelSha256=MODEL_SHA256, projectSha256=after['source']['sha256'], firmware=firmware)

    def compare():
        report['stage'] = 'compare'
        _file(folder, project.name, binding['projectSha256'])
        binding['sdfSha256'] = digest(_file(folder, sdf.name))
        try:
            injection_review.compare_sdf(sdf, project.name, after, plan)
        except ValueError:
            checks['sdfComparison'] = 'fail'
            raise
        checks['sdfComparison'] = 'pass'
        checks['nativeSdf'] = result['sdfStatus'] = 'pass'
        result['sdfBound'] = True

    try:
        from . import capture_desktop
        capture_desktop.capture_native(exe, project, sdf, raw, args.timeout, compare, report)
    finally:
        result['originalsUnchanged'] = unchanged()
    require(result['originalsUnchanged'], '采集期间原工程、清单或固件变化')
    report['stage'] = 'sample'
    binding['raw'] = {p.name: digest(_file(folder, p.name)) for p in raw}
    require({p.name for p in folder.glob('group-*.raw')} == binding['raw'].keys(), '存在未声明的采集组')
    names = list(channels)
    columns = [names[i:i+4] for i in range(0, len(names), 4)]
    signals, groups = capture_io.wave_groups(capture_io.CaptureFiles(folder), columns, start, end, binding['raw'])
    require(list(signals) == list(channels), '采集通道与清单顺序不符')
    summary = summarize(signals, start, end)
    text = to_vcd(signals, start, end)
    capture_review.verify_project_files(folder, project, binding, binding['raw'])
    for name, signature in firmware.items():
        _file(paths['project'].parent, name, signature)
    require(all(digest(p) == report['inputs'][k] for k, p in paths.items()), '处理期间输入变化')
    return groups, summary, text.encode('utf-8')
