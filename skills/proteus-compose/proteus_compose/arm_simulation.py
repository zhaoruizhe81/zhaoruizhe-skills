"""STM32 CLI adapter. Replays bind the original board, image, model and case."""
import json

from .evidence_io import fingerprint, save, sha
from .validation import read_snapshot_json as read_json
from .arm_image import load_arm_image
from .arm_review import review
from .arm_scenario import compile_plan
from .engine import Incomplete, require
from .peripheral_model import VERSION, modeled_buses
from .peripheral_plugins import bind_plugins
from .profiles import profile_for
from .snapshots import load


def _replay(folder, report):
    source = read_json(folder/'simulate.report.json')
    require(source['model'].get('peripheralPlugins') == report['model'].get('peripheralPlugins'),
            '外设插件声明、文件摘要或实例配置与采集时不同版')
    require(source.get('binding') == report['binding'], '轨迹与清单、场景、模型、固件或快照不同版')
    require(fingerprint(source['model']) == report['binding']['model'], '采集端模型记录损坏')
    require(source.get('checks', {}).get('offlineExecution') == 'pass', '原始执行记录不完整')
    raw = (folder/'trace.jsonl').read_bytes()
    require(source.get('traceSha256') == sha(raw), '轨迹摘要不符')
    report['replay'] = dict(traceSha256=sha(raw), sourcePlatform=source['platform'])
    return [json.loads(row) for row in raw.splitlines()]


def simulate_arm(args, manifest, engine, report, *, peripheral_plugins=None):
    out, checks = args.output, report['checks']
    stage = 'input'
    try:
        profile = profile_for(manifest)
        path = args.hex or args.manifest.parent/manifest['mcu']['firmware']
        raw = path.read_bytes()
        image = load_arm_image(raw, path.suffix, profile)
        spec = read_json(args.scenario)
        if args.replay:
            stage = 'replay'
        expanded, plugins = bind_plugins(spec, args.scenario, peripheral_plugins or ())
        stage = 'input'
        mapping, plan = compile_plan(manifest, expanded, image)
        electrical = None
        if args.electrical:
            electrical = sha(args.electrical.read_bytes())
            mapping.verify(load(args.electrical, 'electrical', manifest))
            require(sha(args.electrical.read_bytes()) == electrical, '验证期间快照发生变化')
        model = dict(engine.capabilities, profile=mapping.profile['id'], profileDigest=fingerprint(mapping.profile),
                     hseHz=plan.hse, availablePads=sorted(plan.pads), pulls=plan.pulls)
        buses = modeled_buses(plan.bus)
        if buses:
            model['peripheralModel'] = dict(version=VERSION, buses=sorted(buses))
        if plugins:
            model['peripheralPlugins'] = plugins
            save(out/'scenario.resolved.json', expanded)
        report.update(model=model, scenario=spec['name'], input=dict(file=path.name, sha256=sha(raw),
                      override=bool(args.hex), loadedBytes=len(image)),
                      binding=dict(manifest=fingerprint(manifest), scenario=fingerprint(spec), firmware=sha(raw),
                                   model=fingerprint(model), electrical=electrical))
        save(out/'scenario.json', spec)
        save(out/'manifest.json', manifest)
        (out/('input'+path.suffix.lower())).write_bytes(raw)
        checks['input'] = 'pass'
        if args.replay:
            stage = 'replay'
            events = _replay(args.replay, report)
        else:
            stage = 'engine'
            report['engine'] = engine.identify(args.sim)
            stage = 'calibration'
            report['calibration'] = engine.calibrate(out)
            checks['calibration'] = 'pass'
            stage = 'offlineExecution'
            report['run'] = {}
            events = engine.capture(plan, out, report['run'])
        data = b''.join((json.dumps(e, sort_keys=True, separators=(',',':'), allow_nan=False)+'\n').encode()
                        for e in events)
        (out/'trace.jsonl').write_bytes(data)
        report['traceSha256'] = sha(data)
        evaluation = review(expanded, mapping, plan, events)
        report['evaluation'] = evaluation
        checks['offlineExecution'] = 'pass'
        checks['offlineInput'] = 'pass' if all(a['confirmed'] for a in evaluation['inputs']) else 'untested'
        checks['offlineFunction'] = evaluation['status']
        code = {'pass':0,'fail':1,'untested':3}[evaluation['status']]
    except (Incomplete, OSError, ValueError, TypeError, KeyError, IndexError, AttributeError,
            ArithmeticError) as exc:
        report.update(stage=stage, reason=str(exc) or type(exc).__name__)
        if stage == 'input' and not isinstance(exc, Incomplete):
            checks['input'], code = 'fail', 1
        elif stage == 'engine' or isinstance(exc, OSError) and stage != 'replay':
            code = 2
        else:
            code = 3
    report.update(exitCode=code, status={0:'pass',1:'fail',2:'untested',3:'untested'}[code])
    from .diagnostics import finish
    save(out/'simulate.report.json', finish(report))
    return report
