"""Capture native VSM digital events on a project copy and replay without Proteus."""

import os
from pathlib import Path
import shutil
import time

from . import injection
from .digital_wave import summarize, to_vcd
from .instrument_cli import desktop_path
from .instruments import DigitalTap, InstrumentPlan, keys, read_json, require
from .pipeline import EvidenceMissing, digest, evidence_file as _file


MODEL = Path(__file__).resolve().parent / 'resources/vsm' / DigitalTap.dll
MODEL_SHA256 = '4d4a5902d25393fde858061184520ba4ac40319a4bee3e735a9285a6126eafed'


def register(sub):
    cmd = sub.add_parser('wave', help='在工程副本连续采集 VSM 数字事件，或离线复判并输出 VCD')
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


def _validate_settings(data):
    keys(data, {'schemaVersion', 'channels', 'endPs'}, {'startPs'}, 'wave')
    require(type(data['schemaVersion']) is int and data['schemaVersion'] == 1, '不支持的波形清单版本')
    start, end = data.get('startPs', 0), data['endPs']
    require(type(start) is int and type(end) is int and 0 <= start < end <= 3600 * 10**12,
            '需要整数皮秒窗口 0 <= startPs < endPs <= 3600000000000000')
    channels = data['channels']
    require(isinstance(channels, dict) and 1 <= len(channels) <= 256, 'channels 需要 1–256 个通道')
    for name, target in channels.items():
        require(name and name == name.strip() and name.isprintable(), f'无效通道名 {name!r}')
        require(isinstance(target, str) and target.strip() and not target.strip().upper().startswith('@LOCAL.'),
                f'{name} 需要原工程的网络目标')
    return start, end, channels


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
    plan, positions, records = injection._bind(rows, before)
    taps = []
    for i, inst in enumerate(plan.instruments):
        config = dict(PRQGROUP=i, PRQSTOP=end)
        taps.append(DigitalTap(inst.ref, inst.kind, inst.pins, config, inst.sdf_ref))
        records[i].update(kind='digitalRecorder', channels=list(channels)[4*i:4*i+4])
    return InstrumentPlan(tuple(taps), None), positions, records


def _finished(path):
    if not path.is_file():
        return False
    try:
        with path.open('rb') as stream:
            stream.seek(max(0, os.fstat(stream.fileno()).st_size - 96))
            tail = stream.read()
    except PermissionError:  # Some CRT versions deny readers until the callback closes the stream.
        return False
    if b'\nOVERFLOW\n' in tail:
        raise EvidenceMissing(f'{path.name} 超过单组 100 万次回调，请缩短窗口')
    return b'\nEND ' in tail and tail.endswith(b'\n')


def _capture(exe, project, sdf, paths, timeout, compare, report, *, recorder=None, digital=False):
    from .desktop import Desktop
    from core.driver import CMD_RUN_SIM, CMD_STOP_SIM

    require(max(len(str(p)) for p in paths) < 260, 'Windows 记录路径过长')
    models = [recorder] if recorder else []
    if digital or not recorder:
        models.append((MODEL, MODEL_SHA256, 'PRQ_WAVE_DIR'))
    env = dict(os.environ)
    for library, signature, variable in models:
        _file(library.parent, library.name, signature)
        model = project.parent / library.name
        with library.open('rb') as src, model.open('xb') as dst:
            shutil.copyfileobj(src, dst)
        _file(project.parent, model.name, signature)
        env[variable] = str(project.parent)
    desk = Desktop(exe)
    report['stage'] = 'export'
    with desk.open(project, env=env) as (hwnd, pid):
        report['result']['verificationPid'] = pid
        desk.export(hwnd, pid, sdf)
        compare()
        report['stage'] = 'sample'
        deadline = time.monotonic() + timeout
        desk.gui.PostMessage(hwnd, desk.con.WM_COMMAND, CMD_RUN_SIM, 0)
        try:
            while not all(_finished(p) for p in paths):
                if not desk.gui.IsWindow(hwnd) or desk.owner(hwnd) != pid:
                    raise EvidenceMissing('采集窗口提前关闭')
                if time.monotonic() >= deadline:
                    missing = [p.name for p in paths if not _finished(p)]
                    raise EvidenceMissing(f'采集超时，缺少结束记录 {missing}')
                time.sleep(.08)
        finally:
            if desk.gui.IsWindow(hwnd) and desk.owner(hwnd) == pid:
                desk.gui.PostMessage(hwnd, desk.con.WM_COMMAND, CMD_STOP_SIM, 0)
                time.sleep(.5)
    for library, signature, _ in models:
        _file(project.parent, library.name, signature)


def _replay(args, report, folder, channels, end):
    receipt = read_json(_file(folder, 'wave.report.json'))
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
    before, original = injection._read(args.project, report['inputs']['project'])
    if before['firmware']:
        require(checks.get('firmwareCopy') == 'pass', '原生采集缺少固件副本校验')
    plan, positions, records = _taps(before, channels, end)
    project = _file(folder, args.project.name, binding.get('projectSha256') or '')
    after, files = injection._read(project)
    require(original.keys() == files.keys() and {n for n in original if original[n] != files[n]} == {'ROOT.DSN', 'ROOT.CDB'},
            '记录工程的 ZIP 成员变化不符')
    comparison = injection._readback(before, after, plan, positions, records)
    require(result.get('channels') == channels and result.get('instruments') == records
            and result.get('comparison') == comparison and result.get('firmware') == before['firmware']
            and result.get('projectSha256') == binding['projectSha256'], '采集报告的通道接线、工程或固件不符')
    report['result'] = dict(comparison=comparison, instruments=records, firmware=before['firmware'])
    return project, plan, after, receipt


def execute(args, report):
    report.update(stage='binding', source='replay' if args.replay else 'vsm')
    require(1 <= args.timeout <= 7200, '超时须为 1–7200 秒')
    require(args.project.suffix.lower() == '.pdsprj', '需要 .pdsprj 工程文件')
    out = args.out.absolute()
    require(not os.path.lexists(out), f'请指定全新输出目录 {out}')
    paths = dict(project=args.project.absolute(), plan=args.plan.absolute())
    inputs = report['inputs'] = {k: digest(p) for k, p in paths.items()}
    report['stage'] = 'plan'
    start, end, channels = _settings(args.plan)
    checks = report['checks']
    checks.update(readback='untested', nativeSdf='untested', sdfComparison='untested',
                  execution='untested', capture='untested', waveform='untested', function='untested')
    if args.replay:
        report['stage'] = 'binding'
        folder = args.replay.absolute()
        out.mkdir(parents=True)
        report['reportPath'] = str(out / 'wave.report.json')
        project, plan, after, receipt = _replay(args, report, folder, channels, end)
        checks['readback'] = 'pass'
    else:
        folder = out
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
            injection._compare_sdf(sdf, project.name, after, plan)
        except ValueError:
            checks['sdfComparison'] = 'fail'
            raise
        checks['sdfComparison'] = 'pass'
        if not args.replay:
            checks['nativeSdf'] = result['sdfStatus'] = 'pass'
            result['sdfBound'] = True

    if args.replay:
        compare()
    else:
        try:
            _capture(exe, project, sdf, raw, args.timeout, compare, report)
        finally:
            result['originalsUnchanged'] = unchanged()
        require(result['originalsUnchanged'], '采集期间原工程、清单或固件变化')
    report['stage'] = 'replay' if args.replay else 'sample'
    binding['raw'] = {p.name: digest(_file(folder, p.name)) for p in raw}
    require({p.name for p in folder.glob('group-*.raw')} == binding['raw'].keys(), '存在未声明的采集组')
    if args.replay:
        require(binding == receipt['binding'], '原始波形、固件或网表摘要不符')

    from .wave_raw import parse_group
    signals, groups = {}, []
    for index, path in enumerate(raw):
        names = list(channels)[4*index:4*index+4]
        values, info = parse_group(path, index, names, start, end)
        groups.append(dict(info, file=path.name, channels=names))
        signals.update(values)
    require(list(signals) == list(channels), '采集通道与清单顺序不符')
    summary = summarize(signals, start, end)
    text = to_vcd(signals, start, end)
    if args.replay:
        original_vcd = _file(folder, 'wave.vcd', receipt.get('traceSha256') or '')
        require(original_vcd.read_bytes() == text.encode('utf-8') and receipt['result'].get('groups') == groups
                and receipt['result'].get('summary') == summary, '原始记录重算的 VCD 或统计与采集报告不符')
    for name, signature in {project.name: binding['projectSha256'], sdf.name: binding['sdfSha256'],
                            **firmware, **binding['raw']}.items():
        _file(folder, name, signature)
    for name, signature in firmware.items():
        _file(paths['project'].parent, name, signature)
    require(all(digest(p) == inputs[k] for k, p in paths.items()), '处理期间输入变化')
    vcd = out / 'wave.vcd'
    with vcd.open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(text)
    report['traceSha256'] = digest(vcd)
    if not args.replay:
        checks['execution'] = checks['capture'] = 'pass'
    checks['waveform'] = 'pass'
    result.update(groups=groups, summary=summary, vcd=str(vcd), status='pass')
    report['stage'] = 'complete'
    return 0
