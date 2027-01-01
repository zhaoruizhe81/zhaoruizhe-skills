"""CPU state from bounded offline runs or calibrated Proteus debug windows."""
from pathlib import Path
import subprocess

from .command_registry import add_command
from .evidence_io import digest, evidence_file, fingerprint, save
from .validation import choice as _choice, fields as _fields, integer as _integer, read_snapshot_json as read_json
from . import backend_registry as registry
from .engine import Incomplete, require
from .manifest import load_manifest
from .profiles import profile_for


def __getattr__(name):
    # Keep the historical class exports without importing both engines for --help.
    if name == 'UcsimEngine':
        from .ucsim_backend import UcsimEngine
        return UcsimEngine
    if name == 'ArmEngine':
        from .arm_backend import ArmEngine
        return ArmEngine
    raise AttributeError(name)


def register(sub):
    p = add_command(sub, 'watch')
    p.add_argument('manifest', nargs='?', type=Path, metavar='INPUT', help='离线清单或 --native 的 .pdsprj 工程')
    backend = p.add_mutually_exclusive_group(required=True)
    backend.add_argument('--scenario', type=Path, help='与 simulate 相同的离线场景，提供时长和激励')
    backend.add_argument('--native', action='store_true', help='已校准的 Proteus STM32F103C8 暂停帧')
    backend.add_argument('--list-calibrations', action='store_true', help='核对并列出原生校准配置，不启动桌面')
    p.add_argument('--calibration', type=Path, help='原生校准配置索引 JSON，默认仅内置 8.17 中文版')
    p.add_argument('--plan', type=Path, help='离线 v1 或原生 v2 观察计划 JSON')
    p.add_argument('--firmware', '--hex', type=Path, dest='firmware')
    p.add_argument('-o', '--out', '--output', type=Path, help='新的采集或复判目录')
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--sim', type=Path, help='uCsim 0.9.12 可执行文件')
    mode.add_argument('--replay', type=Path, help='复判原始记录，不启动引擎')


def validate(doc, profile, duration_us):
    _fields(doc, '', ('version', 'points'))
    _integer(doc['version'], 1, 1, 'version')
    points = doc['points']
    if not isinstance(points, list) or not 1 <= len(points) <= 64:
        raise ValueError('需要 1..64 个观察点')
    c51 = profile['architecture'] == 'mcs51'
    if c51:
        spaces = {'iram': (0, 128), 'rom': (0, 4096)}
    else:
        from .arm_backend import SRAM
        spaces = {'sram': (SRAM, SRAM+profile['sramBytes'])}
    registers = ['PC', 'SP', *(f'R{i}' for i in range(8 if c51 else 13))]
    registers += ['ACC', 'B', 'PSW', 'DPTR'] if c51 else ['LR']
    seen = set()
    for i, p in enumerate(points):
        where = f'/points/{i}'
        register = isinstance(p, dict) and 'register' in p
        fields = ('register',) if register else ('space', 'address', 'bits', 'endian')
        _fields(p, where, ('id', 'atUs', *fields), ('expect',))
        name = p['id']
        if (not isinstance(name, str) or not 1 <= len(name) <= 64 or not name.strip()
                or not name.isprintable() or name in seen):
            raise ValueError(f'{where}/id 为空、过长或重复')
        seen.add(name)
        _integer(p['atUs'], int(c51), duration_us, f'{where}/atUs')
        counted = False
        if register:
            _choice(p['register'], where+'/register', registers)
            bits = 32 if not c51 else 16 if p['register'] in ('PC', 'DPTR') else 8
        else:
            _choice(p['space'], where+'/space', spaces)
            _choice(p['endian'], where+'/endian', ('little', 'big'))
            bits = p['bits']
            if type(bits) is not int or bits not in (8, 16, 32):
                raise ValueError(f'{where}/bits 应为 8、16 或 32')
            start, end = spaces[p['space']]
            _integer(p['address'], start, end-bits//8, f'{where}/address')
            counted = not c51 or (p['space'] == 'iram' and p['address'] >= 0x30)
        if 'expect' in p:
            expected = p['expect']
            _fields(expected, where+'/expect', (), ('value', 'writes', 'writtenBytes') if counted else ('value',))
            if not expected:
                raise ValueError(f'{where}/expect 不能为空')
            for key, value in expected.items():
                limit = {'value': (1 << bits)-1, 'writes': 0x7fffffff, 'writtenBytes': bits//8}[key]
                _integer(value, 0, limit, f'{where}/expect/{key}')
    if c51 and len({p['atUs'] for p in points}) > 12:
        raise ValueError('8051 每个时刻两次冷启动，单次最多 12 个时刻')
    return points


def evaluate(points, samples):
    results, first = [], None
    for p in points:
        actual = samples[p['id']]
        expected = p.get('expect', {})
        mismatch = {k: actual[k] for k, v in expected.items() if actual[k] != v}
        if mismatch and (first is None or actual['atUs'] < first['atUs']):
            first = dict(signal=p['id'], expected={k: expected[k] for k in mismatch}, actual=mismatch,
                         evidence=actual['evidence'], atUs=actual['atUs'], reason='内部状态与预期不符')
        results.append(dict(point=p, actual=actual, status='fail' if mismatch else 'pass' if expected else 'untested'))
    return dict(firstDifference=first, results=results)


def _work(args, report):
    out = args.out
    checks = report['checks']
    report['stage'] = 'input'
    report.setdefault('inputs', {})['manifest'] = digest(args.manifest)
    manifest = load_manifest(args.manifest)
    require('mcu' in manifest and 'nodes' not in manifest, '内部状态只支持清单中唯一的 MCU，禁止猜测同名节点')
    profile = profile_for(manifest)
    mcu = manifest['mcu']
    fw = args.firmware or args.manifest.parent/mcu['firmware']
    paths = dict(manifest=args.manifest, firmware=fw, plan=args.plan, scenario=args.scenario)
    inputs = report['inputs']
    inputs.update({k: digest(path) for k, path in paths.items() if k != 'manifest'})
    doc = read_json(args.plan)
    c51 = profile['architecture'] == 'mcs51'
    if c51:
        from . import watch_51 as backend
        from .program import load_program
        from .scenario import groups, load_scenario
        spec = load_scenario(args.scenario, manifest)
        require(mcu['clockHz'] == 12000000 and not groups(spec, manifest),
                '8051 内部观测已核定 12 MHz、无外部驱动的单步定时场景')
        from .signals import CircuitMap
        require(not CircuitMap(manifest).fixed, '8051 固定端口接线需联合仿真')
        program = load_program(args.manifest, args.firmware, out, report, manifest)
    else:
        from . import watch_arm as backend
        from .arm_image import load_arm_image
        from .arm_scenario import compile_plan
        spec = read_json(args.scenario)
        blob = fw.read_bytes()
        image = load_arm_image(blob, fw.suffix, profile)
        _, program = compile_plan(manifest, spec, image)
        # A scenario supplies stimuli only. The A/B runs share no legacy RAM probes.
        program.watch = []
        (out/('input'+fw.suffix.lower())).write_bytes(blob)
        save(out/'manifest.json', manifest)
    engine = registry.engine_for(profile, 'watch').load(profile)
    points = validate(doc, profile, spec['durationMs']*1000)
    checks['structure'] = 'pass'
    save(out/'plan.json', doc)
    save(out/'scenario.json', spec)
    model = dict(version=1, capabilities=engine.capabilities, profile=profile['id'],
                 profileSha256=fingerprint(profile), ref=mcu['ref'])
    report.update(model=model, source='replay' if args.replay else 'offline')
    checks['input'] = 'pass'
    source = args.replay or out
    path = source/'watch.raw.json'
    if args.replay:
        report['stage'] = 'replay'
        receipt = read_json(evidence_file(source, 'watch.report.json'))
        if (receipt['protocolVersion'] != 1 or receipt['command'] != 'watch'
                or receipt['source'] != 'offline' or receipt['inputs'] != inputs or receipt['model'] != model):
            raise ValueError('复判来源、清单、场景、观察点或固件不同版')
        evidence_file(source, path.name, receipt['traceSha256'] or '')
        raw = read_json(path)
        if raw['inputs'] != inputs or raw['model'] != model or raw['engine'] != receipt['engine']:
            raise ValueError('原始记录与输入、模型或引擎不一致')
        if c51:
            from .ucsim import ARGS, STDIN
            identity = dict(cpu='51 CMOS', version='0.9.12', args=ARGS, stdin=STDIN.decode('ascii'))
        else:
            identity = dict(name='unicorn', version='2.1.4', core='Cortex-M4' if program.f401 else 'Cortex-M3')
        if any(raw['engine'][k] != v for k, v in identity.items()):
            raise ValueError('原始记录引擎版本未经核定')
        report.update(sourceEngine=raw['engine'], replay=str(source))
    else:
        report['stage'] = 'engine'
        report['engine'] = engine.identify(args.sim)
        report['stage'] = 'calibration'
        report['calibration'] = engine.calibrate(out)
        checks['calibration'] = 'pass'
        report['stage'] = 'offlineExecution'
        data = backend.capture(engine, program[0] if c51 else program, points, out)
        raw = dict(model=model, inputs=inputs, engine=report['engine'], data=data)
        save(path, raw)
        raw = read_json(path)
        checks['offlineExecution'] = 'pass'
    report['traceSha256'] = digest(path)
    if args.replay and report['traceSha256'] != receipt['traceSha256']:
        raise ValueError('复判期间原始记录变化')
    report['stage'] = 'replay' if args.replay else 'review'
    if c51:
        samples, controls = backend.review(raw['data'], source, program, points)
    else:
        samples, controls = backend.review(raw['data'], program, points)
        if program.actions:
            from .arm_review import _inputs, _waves
            trace = raw['data']['measured']
            report['stimuli'] = _inputs(trace, program, _waves(trace))
            require(all(row['confirmed'] for row in report['stimuli']), '存在未确认的 GPIO 输入')
            checks['offlineInput'] = 'pass'
    if any(digest(file) != inputs[k] for k, file in paths.items()) or digest(path) != report['traceSha256']:
        raise ValueError('处理期间输入或记录变化')
    report['comparison'] = controls
    checks['offlineObservation'] = checks['control'] = 'pass'
    result = report['evaluation'] = evaluate(points, samples)
    if any('expect' in p for p in points):
        checks['offlineFunction'] = 'fail' if result['firstDifference'] else 'pass'
    report['stage'] = 'offlineFunction' if result['firstDifference'] else 'complete'
    return int(bool(result['firstDifference']))


def execute(args, report):
    report['stage'] = 'input'
    if args.list_calibrations:
        from . import watch_calibration
        report['source'] = 'catalog'
        if any((args.manifest, args.plan, args.out, args.firmware, args.sim, args.replay)):
            raise ValueError('--list-calibrations 仅接受 --calibration')
        report['profiles'] = [watch_calibration.summary(p) for p in watch_calibration.load(args.calibration)]
        report['checks'].update(structure='pass', calibration='untested', execution='untested')
        report['stage'] = 'complete'
        return 0
    if not (args.manifest and args.plan and args.out):
        raise ValueError('采集或复判需要 INPUT、--plan 和 -o')
    if args.calibration and not args.native:
        raise ValueError('--calibration 仅适用于原生观察')
    args.out.mkdir(parents=True, exist_ok=False)
    report.update(reportPath=str(args.out/'watch.report.json'), checks=dict.fromkeys(
        ('input', 'structure', 'calibration', 'offlineExecution', 'offlineInput', 'offlineObservation', 'control',
         'offlineFunction', 'nativeState', 'execution', 'function'), 'untested'))
    try:
        if args.native:
            from . import watch_native
            return watch_native.execute(args, report)
        return _work(args, report)
    except ValueError:
        if report['stage'] == 'input':
            report['checks']['input'] = 'fail'
        elif report['stage'] in ('review', 'replay'):
            report['checks']['nativeState' if args.native else 'offlineObservation'] = 'fail'
        raise
    except (Incomplete, subprocess.SubprocessError) as exc:
        report['reason'] = str(exc)
        return 3
    except (KeyError, TypeError, IndexError, AttributeError) as exc:
        if report['stage'] not in ('input', 'replay', 'review'):
            raise
        report['reason'] = f'输入或原始记录字段不完整 {exc}'
        return 1 if report['stage'] == 'input' else 3
