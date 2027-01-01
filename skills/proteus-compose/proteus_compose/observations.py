"""Re-read Proteus screen evidence as discrete observations, without a desktop."""
from pathlib import Path
import re
from zipfile import BadZipFile
import zlib

from .command_registry import add_command
from .evidence_io import EvidenceMissing, digest
from .validation import keys, read_snapshot_json as read_json, require
from . import native_review as native
from .instruments import decimal_value, load_plan, verify_instrument_sdf


_RESOURCES = Path(__file__).resolve().parent / 'resources'
_TRACE = _RESOURCES / 'trace'
_PROJECTS = (_TRACE / 'button.pdsprj', _RESOURCES / 'native/terminal/f401-native.pdsprj')
_SCENARIOS = (_TRACE / 'button.desktop.json', _TRACE / 'peripherals.desktop.json')

# The archived scope run predates scope.trace.json. Its instrument report binds
# the project, SDF and plan only. The 100 us difference between the two settings
# is smaller than the coarse/fine tolerance, so filenames alone cannot bind them.
_ARCHIVE_REPORT = '7836caf4936f7b8a0019d563e4ad52dff1f762ba314d959441934497b5996545'
_ARCHIVE_FIRMWARE = '3bee15d19f587ef1670c1ae4f4b94f814d762df602d4e80233b92b01bef6b00b'
_ARCHIVE_PAIRS = [
    {'wide': {'file': 'scopeWide.png', 'sha256': '16118cefe7be4b1be79f5e25ea5331f733d6a74f32f997b8af55f29182b6a479'},
     'zoom': {'file': 'scopeCenter.png', 'sha256': '9418ee322902488605cf8e177d44f0f93cbd706758985a7850c5a824e4a2ae79'}},
    {'wide': {'file': 'scopeHigh.png', 'sha256': '321f968cdccea0413037c5cecf0442f48e806d15b83093df38de3996b459204b'},
     'zoom': {'file': 'scopeZoom.png', 'sha256': '273c138dac90a59e1b04bfea6a431f03ad93b3a42617f26ee117771d04557af6'}},
]


def register(sub):
    parser = add_command(sub, 'trace')
    parser.add_argument('record', type=Path, help='记录目录、native.trace.json 或 scope.trace.json')
    parser.add_argument('--project', type=Path, help='采集时的 .pdsprj，固件与工程同目录')
    parser.add_argument('--scenario', type=Path, help='native 场景 JSON，留存样例可按摘要匹配')
    parser.add_argument('--plan', type=Path, help='示波器仪表清单，留存样例默认使用 scope.json')
    parser.add_argument('-o', '--output', type=Path, help='导出到新的 JSON 文件')


def _record(path):
    if path.is_dir():
        found = [path / name for name in ('native.trace.json', 'scope.trace.json') if (path / name).is_file()]
        require(len(found) <= 1, '目录内有多种记录，请指定具体的 trace.json')
        if not found and not (path / 'instrument.report.json').is_file():
            raise EvidenceMissing(f'{path} 缺少 native.trace.json 或 scope.trace.json')
        path = found[0] if found else path / 'instrument.report.json'
    require(path.name in ('native.trace.json', 'scope.trace.json', 'instrument.report.json'),
            '需要原始记录目录、native.trace.json 或 scope.trace.json')
    if not path.is_file() or path.is_symlink():
        raise EvidenceMissing(f'缺少原始记录 {path}')
    return path.resolve()


def _select(option, path, expected, local, examples):
    candidates = [path] if path is not None else list(local) or examples
    matches = [p for p in candidates if p.is_file() and digest(p) == expected]
    require(len(matches) == 1, f'需要唯一且与采集摘要一致的 --{option} 文件，已检查 {list(map(str, candidates))}')
    return matches[0].resolve()


def _bind(args, root, expected, scope):
    keys(expected, {'project', 'firmware'} | ({'plan', 'sdf'} if scope else {'scenario'}), set(), 'inputs')
    project = _select('project', args.project, expected['project'], root.glob('*.pdsprj'), () if scope else _PROJECTS)
    try:
        paths = dict(project=project, firmware=native.program_file(project))
    except (BadZipFile, zlib.error, EOFError, KeyError, RuntimeError) as exc:
        raise ValueError(f'工程读取失败 {project.name} {exc}') from exc
    if scope:
        require(args.scenario is None, '示波器记录使用 --plan 指定仪表清单')
        paths['plan'] = _select('plan', args.plan, expected['plan'], root.glob('scope.json'), (_TRACE / 'scope.json',))
        paths['sdf'] = root / project.with_suffix('.SDF').name
    else:
        require(args.plan is None, 'native 记录使用 --scenario 指定场景')
        paths['scenario'] = _select('scenario', args.scenario, expected['scenario'], root.glob('*.desktop.json'), _SCENARIOS)
    for key, path in paths.items():
        if not path.is_file() or not path.stat().st_size:
            raise EvidenceMissing(f'缺少 {key} 文件 {path}')
        require(digest(path) == expected[key], f'{key} 与采集记录不符 {path.name}')
    return paths


def _desktop(root, trace, scenario, report):
    plan = native.validate(read_json(scenario))
    samples = trace.get('samples')
    require(isinstance(samples, list), '需要 native 采样列表')
    require(isinstance(trace.get('error', ''), str) and type(trace.get('videoRequested', False)) is bool,
            'native 记录的 error 或 videoRequested 格式错误')
    for i, (raw, step) in enumerate(zip(samples, plan['steps'])):
        required = {'atUs', 'sha256'}
        if 'uart' in step:
            required.update(('afterUs', 'afterSha256', 'uartImage', 'uartText'))
        if {'press', 'release', 'click'} & step.keys():
            required.update(('afterUs', 'afterSha256', 'action'))
        require(isinstance(raw, dict) and raw.keys() <= required, f'第 {i+1} 步采样类型与场景不符')
        if required - raw.keys():
            raise EvidenceMissing(f'第 {i+1} 步缺少 {sorted(required - raw.keys())}')
        require(all(type(raw[k]) is int for k in ('atUs', 'afterUs') if k in raw), f'第 {i+1} 步时钟格式错误')

    review = native.review(root, plan, trace)
    report.update(checks=review['checks'], gaps=review['gaps'], mismatches=review['mismatches'])
    result = report['result']
    result.update(clock='ANIMATING',
                  limitations=['GPIO 为逐帧像素读数，操作帧取操作前的电平，未知电平记为 null。',
                               '操作与终端截图时间由前后状态栏读数限定。终端只取末行，字段为固件报告值，未测字节时序。'])
    if review['gaps']:
        return 3
    events = result['events']
    for i, (sample, raw) in enumerate(zip(review['samples'], samples, strict=True)):
        stamp = dict(sampleIndex=i, atUs=sample['atUs'], timeUnit='us')
        frame = dict(file=f'frame-{i:02}.png', sha256=raw['sha256'])
        for pin, value in sample['levels'].items():
            events.append(dict(**stamp, kind='gpio', source='framePixel', pin=pin, pixel=plan['probes'][pin],
                               value=None if value == '?' else value, unit='logic', evidence={'frame': frame}))
        if 'afterUs' not in sample:
            continue
        stamp['afterUs'] = sample['afterUs']
        evidence = dict(frame=frame, after=dict(file=f'after-{i:02}.png', sha256=raw['afterSha256']))
        if 'action' in sample:
            events.append(dict(**stamp, kind='action', source='nativeAction', action=sample['action'],
                               unit='px', evidence=evidence))
        else:
            evidence.update(uartImage=dict(file=f'uart-{i:02}.png', sha256=raw['uartImage']),
                            uartText=dict(file=f'uart-{i:02}.txt', sha256=raw['uartText']))
            units = {'ADC': 'count', 'KEY': 'flag', 'PWM_US': 'us'}
            events.append(dict(**stamp, kind='uart', source='virtualTerminal', fields=sample['uart'],
                               fieldUnits={k: units.get(k, 'text') for k in sample['uart']}, evidence=evidence))
    return review['exitCode']


def _scope(root, trace, paths, result):
    from .scope_measure import measure

    plan = load_plan(paths['plan'])
    scopes = [i for i in plan.instruments if i.kind == 'oscilloscope']
    require(len(scopes) == 1 and scopes[0].pins['A'] and decimal_value(scopes[0].config.get('CHAVAL')) == 5,
            '需要单台 A 通道已接线、5 V/格的示波器')
    scope = scopes[0]
    # The pixel calibration assumes the displayed plateau is the high level of A alone.
    for flag in ('CHAINV', 'CHASUM'):
        require(not scope.config.get(flag), f'示波器估读要求关闭 {flag}')
        scope.config[flag] = False
    wiring = verify_instrument_sdf(paths['sdf'], plan, design=paths['project'].name)
    require(wiring['matched'], f'示波器接线或设置与 SDF 不符 {wiring}')
    pairs = trace.get('samples')
    require(isinstance(pairs, list), '示波器需要成对的宽图和细图')
    if not pairs:
        raise EvidenceMissing('缺少示波器原图')
    events, seen = [], set()
    for i, pair in enumerate(pairs):
        keys(pair, {'wide', 'zoom'}, set(), f'samples/{i}')
        files = {}
        for role, row in pair.items():
            keys(row, {'file', 'sha256'}, set(), f'samples/{i}/{role}')
            name = row['file']
            require(isinstance(name, str) and re.fullmatch(r'[\w. -]+\.png', name, re.I), '需要同目录 PNG 文件名')
            files[role] = native._file(root, name, row['sha256'])
            require(row['sha256'] not in seen, f'重复的示波器原图 {name}')
            seen.add(row['sha256'])
        measurement = measure(files['wide'], files['zoom'])
        require(measurement.pop('sha256') == {k: v['sha256'] for k, v in pair.items()}, '估读期间示波器原图发生变化')
        events.append(dict(kind='pwm', source='oscilloscope', sampleIndex=i, atUs=None, timeUnit='us',
                           channel='A', pin='.'.join(scope.pins['A']),
                           evidence={k: dict(v) for k, v in pair.items()}, **measurement))
    result.update(events=events, clock=None, wiring=wiring,
                  limitations=['两档截图估读相对时长，未采集绝对仿真时钟。各图组独立，未测量电压或输入状态。'])
    return 0


def execute(args, report):
    report['stage'] = 'record'
    report['result'] = result = dict(events=[], continuous=False)
    path = _record(args.record)
    root = path.parent
    result.update(record=str(root), recordFile=path.name)
    inputs = report.setdefault('inputs', {})
    inputs['record'] = digest(path)
    trace = read_json(path)
    require(isinstance(trace, dict), '原始记录应为 JSON 对象')
    if path.name == 'instrument.report.json':
        require(inputs['record'] == _ARCHIVE_REPORT, '仅旧版示波器样例支持该仪表报告，新记录请提供 scope.trace.json')
        expected = {k: trace[k + 'Sha256'] for k in ('project', 'plan', 'sdf')}
        trace = dict(version=1, inputs=dict(expected, firmware=_ARCHIVE_FIRMWARE), samples=_ARCHIVE_PAIRS)
    require(type(trace.get('version')) is int and trace['version'] == 1, '需要 v1 原始记录')
    scope = path.name != 'native.trace.json'
    report['stage'] = 'binding'
    paths = _bind(args, root, trace.get('inputs'), scope)
    inputs.update(trace['inputs'])
    result['inputPaths'] = {k: str(v) for k, v in paths.items()}
    report['stage'] = 'scope' if scope else 'native'
    try:
        if scope:
            code = _scope(root, trace, paths, result)
        else:
            code = _desktop(root, trace, paths['scenario'], report)
    except ImportError as exc:
        raise OSError(f'复判原图需要 Pillow 和仓库内复判脚本，{exc}') from exc
    except OSError as exc:
        if exc.errno is not None:
            raise
        raise ValueError(f'原图读取失败 {exc}') from exc
    for key, source in dict(paths, record=path).items():
        require(digest(source) == inputs[key], f'复判期间 {source.name} 发生变化')
    return code
