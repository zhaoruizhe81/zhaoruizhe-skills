"""Adapters and firmware evidence for explicitly requested capability probes."""
from argparse import Namespace

from . import backend_registry as registry
from . import diagnostics, inspection, profiles
from .evidence_io import EvidenceMissing, digest, evidence_file, fingerprint
from .validation import require


def _controllers(board):
    refs = {f['ref'] for f in board['firmware']}
    return [c['device'] for c in board['components'] if c['ref'] in refs]


def _simulation_inputs(args, board):
    from .manifest import load_manifest
    from .project_erc import check_project
    manifest = load_manifest(args.manifest)
    require('mcu' in manifest and len(board['firmware']) == 1, '需要单 MCU 清单与配套工程')
    mcu, fw = manifest['mcu'], board['firmware'][0]
    profile = profiles.profile_for(manifest)
    require(registry.engine_for(profile, 'simulate').name == args.backend and fw['ref'] == mcu['ref']
            and _controllers(board) == [profile['device']], '清单、工程和后端的 MCU 不匹配')
    source = args.manifest.parent / mcu['firmware']
    require(not source.is_symlink() and fw['program'] == source.name and fw['sha256'] == digest(source),
            '清单与工程固件不符或固件为链接')
    require(check_project(board, manifest=manifest)['checks']['manifest'] == 'pass', '工程器件或接线与清单不符')
    return source


def _offline(args):
    board = inspection.inspect_project(args.project, detailed=True)
    require(board['complete'], '原工程未完整回读')
    board['source'].pop('path', None)
    if args.action == 'extract':
        return dict(command='extract', result=board, exitCode=0)
    require(args.action == 'check-project', '未注册只读操作')
    from .project_erc import check_project
    result = check_project(board)
    return dict(command='check-project', result=result, exitCode={'pass': 0, 'fail': 1, 'untested': 3}[result['status']])


def _invoke(args, out, replay=None):
    """Only call registered adapters with explicit arguments. Never interpret a saved command line."""
    if args.backend == 'offline':
        return _offline(args)
    if args.action == 'simulate':
        from .simulation import simulate
        return simulate(Namespace(manifest=args.manifest, scenario=args.plan, electrical=args.electrical,
                                  output=out, hex=None, sim=None, replay=replay, peripheral_plugins=args.peripheral_plugins))
    if args.action == 'run':
        from .scenario_run import execute as capture
    elif args.action == 'wave':
        from .wave import execute as capture
    elif args.action == 'analog':
        from .analog import execute as capture
    else:
        raise EvidenceMissing('未注册采集适配器')
    options = Namespace(project=args.project, plan=args.plan, scenario=args.plan, out=out, pds=None,
                        replay=replay, timeout=600 if args.action == 'run' else 45)
    doc = diagnostics.new_report(args.action)
    doc['checks'] = {}
    code = capture(options, doc)
    return diagnostics.finish(doc, code)


def _simulation_record(args, folder, doc, replay, environment):
    require('replay' in replay and replay['checks']['offlineExecution'] == 'pass'
            and replay['checks']['calibration'] == 'untested', replay.get('reason') or '轨迹复判失败')
    checks = doc['checks']
    require(type(doc['schemaVersion']) is int and doc['schemaVersion'] == 1 and 'replay' not in doc
            and doc.get('source', 'offline') == 'offline' and checks['calibration'] == 'pass'
            and checks['offlineExecution'] == 'pass' and checks['input'] == 'pass'
            and type(doc['run']['instructions']) is int and doc['run']['instructions'] > 0, '缺少原始模拟执行记录')
    engine = doc['engine']
    if args.backend == 'ucsim':
        require(engine['version'] == '0.9.12' and engine['cpu'] == '51 CMOS' and doc['run']['processExitCode'] == 0
                and doc['calibration']['ram'] == 'FE FD A5', 'uCsim 校准或执行记录不符')
        if environment:
            require(engine['sha256'] == environment['executableSha256'] and engine['path'] == environment['executable'],
                    'uCsim 文件与实测环境不符')
        run = folder / 'run'
        require(not run.is_symlink(), '模拟记录目录不应为链接')
        for name in ('input.hex', 'pins.vcd', 'run.sim', 'console.log', 'observed.json'):
            evidence_file(run, name, doc['run']['files'][name] or '')
    else:
        core = {'cortex-m3': 'Cortex-M3', 'cortex-m4': 'Cortex-M4'}[replay['model']['architecture']]
        require(engine == dict(name='unicorn', version='2.1.4', core=core)
                and doc['calibration'] == dict(thumbR0=12, pc=0x08000004), 'Unicorn 核心或校准记录不符')
    for key in ('model', 'binding', 'traceSha256', 'evaluation', 'scenario', 'status'):
        require(fingerprint(doc[key]) == fingerprint(replay[key]), f'模拟原始记录与复判不符 {key}')
    require(all(checks[k] == replay['checks'][k] for k in ('offlineInput', 'offlineFunction')),
            '输入或功能判定与原始轨迹不符')
    return dict(modelSha256=replay['binding']['model'], traceSha256=replay['traceSha256'],
                function=replay['checks']['offlineFunction'])
