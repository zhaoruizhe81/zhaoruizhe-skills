"""Cold-start digital scenarios and offline replay. No Proteus or GUI imports."""
import json
import platform
import subprocess

from .evidence_io import fingerprint, save, sha
from .validation import read_snapshot_json as read_json
from .assertions import _byte, evaluate
from . import backend_registry as registry
from .engine import Engine, Incomplete, RunPlan, require
from .manifest import load_manifest
from .profiles import profile_for
from .program import load_program
from .scenario import groups, load_scenario
from .signals import CircuitMap
from . import keypad, peripherals


# Existing v1 recordings bind this exact model fingerprint.
MODEL = {'device': 'AT89C51', 'clockHz': 12000000, 'clocksPerCycle': 12, 'cycleUs': 1,
         'ports': ['U1.P1', 'U1.P3'], 'drive': 'P1 active low, released=FF',
         'stepAllowanceUs': 4, 'totalAllowanceUs': 50, 'engine': 'uCsim 0.9.12 C51'}


def _model(mapping, capabilities):
    profile = mapping.profile
    require(profile['id'] in capabilities['profiles'] and
            mapping.manifest['mcu']['clockHz'] == capabilities['clockHz'] and
            all(profile[k] == capabilities[k] for k in ('clocksPerCycle', 'programBytes')) and
            set(mapping.ports.values()).issubset(capabilities['ports']), '引擎与 MCU 配置或时钟不匹配')
    if mapping.manifest['schemaVersion'] == 1:
        return dict(MODEL, engine=capabilities['engine'])
    require(not mapping.fixed, 'GPIO 直连供电或其他 GPIO 需要电路联合仿真')
    return {'device': profile['device'], 'ports': list(mapping.ports), 'mapping': mapping.describe(),
            'capabilities': capabilities, 'engine': capabilities['engine']}


def _project(trace, spec, mapping):
    """Keep raw byte traces for replay. Derive bit aliases only at assertion time."""
    signals = trace['signals'].copy()
    names = [r['signal'] for r in spec['expect'] if 'signal' in r]
    for d in mapping.devices.values():
        names.extend(peripherals.endpoints(d))
    for name in names:
        if name in signals:
            continue
        pin = mapping.pin(name)
        wave = signals[name] = []
        for t, value in signals[pin.port]:
            byte = _byte(value)
            bit = None if byte is None else ('01' if int(byte, 16) & pin.mask else '00')
            if not wave or wave[-1][1] != bit:
                wave.append([t, bit])
    read_port = next(k for k, p in mapping.ports.items() if p == 'P1')
    mask = sum(pin.mask for pin, _ in set(mapping.keys.values()) if pin.port == read_port)
    # A P1 read probe cannot establish that the CPU saw a stimulus on another port.
    windows = trace['readWindows'] if all(a.get('port') == read_port for a in trace['actions']) else []
    return dict(trace, signals=signals, devices=mapping.devices, readPort=read_port, readMask=mask, readWindows=windows,
                released=mapping.initial[read_port], generic=True)


def trace_bytes(trace):
    rows = [{'type': 'start', 'version': 1, 'unit': 'us', 'readWindows': trace['readWindows']}]
    events = [{'type': 'pin', 'signal': s, 'atUs': t, 'value': v}
              for s, changes in trace['signals'].items() for t, v in changes]
    events.extend(dict(a, type='action') for a in trace['actions'])
    events.extend({'type': 'read', 'atUs': t, 'value': v} for t, v in trace['reads'])
    rows.extend(sorted(events, key=lambda e: e['atUs']))
    rows.append({'type': 'end', 'endUs': trace['endUs']})
    return b''.join((json.dumps(r, sort_keys=True, separators=(',', ':')) + '\n').encode() for r in rows)


def _replay(folder, report):
    prev = read_json(folder / 'simulate.report.json')
    require(isinstance(prev, dict) and prev.get('schemaVersion') == 1, '原始报告版本不匹配')
    require(prev.get('binding') == report['binding'], '轨迹与清单、固件、场景、快照或模型不同版')
    require(prev['checks']['offlineExecution'] == 'pass', '原记录缺少执行证据')
    raw = (folder / 'trace.jsonl').read_bytes()
    require(sha(raw) == prev.get('traceSha256'), '轨迹摘要不符，请核实原始记录')
    rows = [json.loads(line) for line in raw.splitlines()]
    trace = {'signals': {name: [] for name in _channels(report['model'])}, 'actions': [], 'reads': [],
             'endUs': rows[-1]['endUs'], 'readWindows': rows[0]['readWindows']}
    for row in rows[1:-1]:
        kind = row.pop('type')
        if kind == 'action':
            trace['actions'].append(row)
        else:
            dest = trace['reads'] if kind == 'read' else trace['signals'][row['signal']]
            dest.append([row['atUs'], row['value']])
    require(trace_bytes(trace) == raw, '原始轨迹格式不完整')
    report['replay'] = {'source': str(folder), 'engine': prev.get('engine'), 'sourceTraceSha256': sha(raw)}
    return trace


def _channels(model):
    return model['ports'] + (['matrix.external', 'matrix.latch'] if 'matrix' in model else [])


def _match_actions(requested, trace):
    """绑定动作身份与实测时间，防止另一按键或另一个时段的记录被当作本次输入。"""
    records = trace['actions']
    require(isinstance(records, list) and len(records) == len(requested), '外设动作记录数量不符')
    previous = -1
    for i, (action, record) in enumerate(zip(requested, records)):
        require(isinstance(record, dict) and all(record.get(k) == v for k, v in action.items()),
                f'外设动作 {i} 与场景不符')
        t = record.get('atUs')
        require(type(t) is int and previous <= t < trace['endUs'] and t >= 0 and
                abs(t - action['atMs'] * 1000) <= 50, f'外设动作 {i} 的实测时间不符')
        previous = t


def judge(spec, trace, report):
    checks = report['checks']
    actions = trace['actions']
    confirmed = len(actions) == len(spec['actions']) and all(a['confirmed'] for a in actions)
    checks['offlineInput'] = 'pass' if confirmed else 'untested'
    report['observations'] = {'actions': actions, 'endUs': trace['endUs'],
        'readWindows': trace['readWindows'], 'readCount': len(trace['reads']),
        'transitions': {s: len(changes)-1 for s, changes in trace['signals'].items()}}
    result = evaluate(spec, trace)
    report['evaluation'] = result
    checks['offlineFunction'] = result['status']
    if result['status'] == 'fail':
        return 1
    return 0 if confirmed and result['status'] == 'pass' else 3


def simulate(args, *, engine: Engine | None = None, peripheral_plugins=None):
    out = args.output
    out.mkdir(parents=True)
    checks = dict.fromkeys(('input', 'calibration', 'offlineExecution', 'offlineInput',
                            'offlineFunction', 'execution', 'function'), 'untested')
    report = {'schemaVersion': 1, 'command': 'simulate', 'platform': platform.system(),
               'checks': checks, 'model': None}
    stage = 'input'
    try:
        manifest = load_manifest(args.manifest)
        require('mcu' in manifest, '纯逻辑工程不适用固件仿真')
        profile = profile_for(manifest)
        backend = registry.engine_for(profile, 'simulate')
        if engine is None:
            engine = backend.load(profile)
        if peripheral_plugins is None:
            peripheral_plugins = getattr(args, 'peripheral_plugins', None)
        arch = profile['architecture']
        if arch != 'mcs51':
            require(getattr(engine, 'capabilities', {}).get('architecture') == arch,
                    f'引擎未声明 Cortex-{arch[-2:].upper()} 支持')
            from .arm_simulation import simulate_arm
            return simulate_arm(args, manifest, engine, report, peripheral_plugins=peripheral_plugins)
        if peripheral_plugins:
            raise ValueError('本地外设插件仅用于 ARM 离线仿真')
        mapping = CircuitMap(manifest)
        electrical_digest = sha(args.electrical.read_bytes()) if args.electrical else None
        spec = load_scenario(args.scenario, manifest, args.electrical)
        if args.electrical:
            require(sha(args.electrical.read_bytes()) == electrical_digest, '验证期间电气快照发生变化')
        save(out / 'scenario.json', spec)
        model = report['model'] = _model(mapping, engine.capabilities)
        matrix = next((keypad.layout(d, mapping) for d in mapping.devices.values() if d['type'] == 'matrix_keypad'), None)
        if matrix:
            require(getattr(engine, 'matrix_feedback', False), '该仿真引擎未支持矩阵扫描反馈')
            model['matrix'] = matrix
        binary, image, starts = load_program(args.manifest, args.hex, out, report, manifest)
        report['binding'] = {'manifest': fingerprint(manifest), 'scenario': fingerprint(spec),
            'firmware': report['input']['sha256'], 'model': fingerprint(model),
            'electrical': electrical_digest}
        report['scenario'] = spec['name']
        checks['input'] = 'pass'
        if args.replay:
            stage = 'replay'
            trace = _replay(args.replay, report)
        else:
            stage = 'engine'
            report['engine'] = engine.identify(args.sim)
            stage = 'calibration'
            report['calibration'] = engine.calibrate(out)
            checks['calibration'] = 'pass'
            stage = 'offlineExecution'
            plan = RunPlan(binary, image, starts, {p: mapping.ports[p] for p in model['ports']},
                           spec['durationMs'], spec['actions'], groups(spec, manifest), matrix)
            report['run'] = {}
            trace = engine.capture(plan, out, report['run'])
        require(set(trace['signals']) == set(_channels(model)), '实测端口集合与模型不符')
        if mapping.devices:
            _match_actions(spec['actions'], trace)
        if matrix:
            keypad.confirm(trace, matrix)
        checks['offlineExecution'] = 'pass'
        stage = 'offlineFunction'
        raw = trace_bytes(trace)
        (out / 'trace.jsonl').write_bytes(raw)
        report['traceSha256'] = sha(raw)
        code = judge(spec, _project(trace, spec, mapping) if spec['schemaVersion'] == 2 else trace, report)
    except (Incomplete, subprocess.SubprocessError, ValueError, OSError, KeyError, IndexError, TypeError, AttributeError) as exc:
        if isinstance(exc, (KeyError, IndexError, TypeError, AttributeError)) and stage != 'replay':
            raise
        report.update(stage=stage, reason=str(exc) or type(exc).__name__)
        if stage == 'input' and isinstance(exc, (ValueError, FileNotFoundError)):
            checks['input'], code = 'fail', 1
        else:
            code = 2 if isinstance(exc, OSError) and stage != 'replay' else 3
    report.update(exitCode=code, status={0: 'pass', 1: 'fail', 2: 'untested', 3: 'untested'}[code])
    from .diagnostics import finish
    save(out / 'simulate.report.json', finish(report))
    return report
