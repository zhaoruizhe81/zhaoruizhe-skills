"""Read-only discovery by default. Explicit probes bind one operation to raw evidence."""
from argparse import Namespace
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import time

from .command_registry import add_command
from .evidence_io import EvidenceMissing, digest, evidence_file, fingerprint
from .validation import read_json, require
from . import backend_registry as registry, catalog, diagnostics, health, inspection, interaction, profiles


def register(sub):
    cmd = add_command(sub, 'capabilities')
    cmd.add_argument('--backend', choices=sorted({backend.name for backend, _ in registry.operations()}))
    cmd.add_argument('--action', choices=sorted({op.action for _, op in registry.operations()}))
    cmd.add_argument('--project', type=Path)
    cmd.add_argument('--scenario', type=Path, help='校验 run 场景。提供工程时另核对实际端点')
    cmd.add_argument('--device', help='精确器件型号或 MCU 配置名称')
    cmd.add_argument('--library', type=Path)
    cmd.add_argument('--index', type=Path)
    cmd.add_argument('--index-library')
    cmd.add_argument('--pds', type=Path)
    cmd.add_argument('--calibration', type=Path, help='原生 watch 的桌面标定配置')
    mode = cmd.add_mutually_exclusive_group()
    mode.add_argument('--probe', type=Path, help='在新目录实测指定动作并复判，Proteus 将启动桌面')
    mode.add_argument('--receipt', type=Path, help='复验本机探针目录的环境、有效期和原始记录')
    mode.add_argument('--replay', type=Path, help='仅复判历史原始记录，跳过本机后端预检')
    cmd.add_argument('--receipt-sha256', help='从独立保存的实测报告取得 capability.json 摘要')
    cmd.add_argument('--plan', type=Path, help='实测或复判的采集计划或仿真场景')
    cmd.add_argument('--manifest', type=Path, help='simulate 的 MCU 清单')
    cmd.add_argument('--electrical', type=Path, help='simulate 的可选配套电气快照')
    cmd.add_argument('--peripheral-plugin', type=Path, action='append', dest='peripheral_plugins',
                     help='列出指定的外设 JSON 文件或目录，可重复。实测仅用于 Unicorn simulate')
    cmd.add_argument('-o', '--output', type=Path)


def _device(args, name, inputs):
    sub = {'inputs': {}, 'checks': {}}
    try:
        catalog.lookup(name, sub, library=args.library, index=args.index, index_library=args.index_library)
    except (OSError, RuntimeError, EvidenceMissing, ValueError) as exc:
        candidates = sub.get('result', {}).get('candidates')
        if candidates is not None:
            code = 1 if candidates else 3
        elif isinstance(exc, ValueError):
            raise
        else:
            code = 3 if isinstance(exc, EvidenceMissing) else 2
        return dict(status='unknown', exitCode=code, reason=str(exc), candidates=candidates or [])
    finally:
        inputs['catalog'] = sub['inputs']
    obj = sub['result']
    return dict(status='found', exitCode=0, source='index' if args.index else 'library',
                checks=sub['checks'], **{k: obj[k] for k in ('name', 'library', 'package', 'model')})


def _host(args, backend, op, profile):
    if backend.name == 'offline':
        return {'issues': []}
    sub = dict(inputs={}, checks={})
    health.check_dependencies(op.probe, sub, library=args.library, pds=args.pds,
                              index=args.index if op.probe.library == 'indexable' else None,
                              plan=args.plan if args.probe and op.action == 'analog' else None,
                              backend=backend.name if op.probe.engine else None, profile=profile)
    info = dict(sub['result'], checks=sub['checks'])
    if op.probe.engine and not profile and info.get('backend'):
        info['backend'].pop('core', None)
    return info


def _scenario(path, board, inputs):
    from .run_scheduler import validate
    inputs['scenario'] = digest(path)
    _, wiring = validate(read_json(path))
    require(inputs['scenario'] == digest(path), '检查期间场景已变化')
    bound = board is not None and board['complete'] and all(f['status'] == 'present' for f in board['firmware'])
    if bound:
        wiring.bind(None, board)
    return dict(devices=wiring.interactions.devices, endpointBinding='pass' if bound else 'untested')


def _engines(registered):
    entries = {}
    for key, doc in registered.items():
        backend = registry.engine_for(doc, 'simulate')
        entries[doc['device']] = dict(profile=key, backend=backend.name,
                                      model=deepcopy(backend.load(doc).capabilities))
    return entries


def _watch_host(backend, calibration=None):
    from .watch_calibration import preflight
    installed = registry.desktop_candidate()
    if not installed or Path(backend['file']).resolve() != installed.resolve():
        return '原生 watch 只使用 PROTEUS_HOME 指向的 PDS.EXE'
    try:
        import win32api
        info = win32api.GetFileVersionInfo(backend['file'], '\\')
        version = [n for key in ('FileVersionMS', 'FileVersionLS') for n in divmod(info[key] & 0xffffffff, 65536)]
        width, height = (win32api.GetSystemMetrics(i) for i in (0, 1))
        backend.update(version=version, screen=[width, height])
        backend['watchCalibration'] = preflight(backend, calibration)
    except (ImportError, OSError, KeyError, EvidenceMissing, ValueError) as exc:
        return f'原生 watch 标定条件未确认，{exc}'
    except Exception as exc:
        # pywintypes.error is not an OSError on all supported pywin32 builds.
        if type(exc).__module__ != 'pywintypes':
            raise
        return f'读取 PDS 版本失败，{exc}'
    return None


def _controllers(board):
    refs = {f['ref'] for f in board['firmware']}
    return [c['device'] for c in board['components'] if c['ref'] in refs]


def _limitations(backend, op, board, device, engines, args, env):
    if backend.factory:
        names = [device] if device else []
        if board:
            nodes = _controllers(board)
            if len(nodes) != 1:
                return '离线固件引擎要求单个带程序的 MCU 和配套清单'
            names.extend(nodes)
        if any(engines.get(n, {}).get('backend') != backend.name for n in names):
            return '型号未注册到该离线引擎'
    if backend.name == 'proteus' and op.action == 'watch':
        if device and device != 'STM32F103C8':
            return '该型号未做原生调试标定'
        if board and board['complete']:
            from .watch_native import bind_project
            try:
                bind_project(args.project, board['source']['sha256'])
            except (ValueError, EvidenceMissing, OSError) as exc:
                return str(exc)
        if env.get('backend', {}).get('installed') and env['checks'].get('desktop') == 'pass':
            reason = _watch_host(env['backend'], args.calibration)
            if reason:
                return reason
    if board and op.readback:
        if not board['complete']:
            return '工程回读不完整'
        if backend.name != 'offline' and any(f['status'] != 'present' for f in board['firmware']):
            return '工程固件未完整绑定'
    return None


def _options(args):
    explicit = args.probe or args.receipt or args.replay
    require(not args.calibration or (args.backend in (None, 'proteus') and args.action in (None, 'watch')),
            '--calibration 仅适用于原生 watch')
    require(args.receipt_sha256 is None or args.receipt, '--receipt-sha256 需要 --receipt')
    require(not args.peripheral_plugins or (args.backend in (None, 'unicorn') and args.action in (None, 'simulate')),
            '--peripheral-plugin 仅适用于 Unicorn simulate')
    if not explicit:
        require(not (args.plan or args.manifest or args.electrical), '实测输入需要 --probe、--receipt 或 --replay')
        return None
    require(args.backend and args.action and args.project, '实测和复判须指定 --backend、--action 和 --project')
    require(not (args.library or args.index or args.index_library or args.pds or args.calibration),
            '实测和复判不接受库、索引、程序或标定路径。实采使用 PROTEUS_HOME')
    match = next(registry.operations(args.backend, args.action), None)
    require(match, '指定后端未实现该操作')
    _, op = match
    if not op.record:
        raise EvidenceMissing('该动作只有预检，尚无实测复验器')
    if args.scenario:
        require(args.action == 'run' and not args.plan, 'run 请选择 --plan 或 --scenario 之一')
        args.plan = args.scenario
    require(bool(args.plan) == (args.backend != 'offline'), 'offline 使用内置只读计划，其余动作需要 --plan')
    require(not args.replay or args.backend != 'offline', 'offline 请用 --receipt 复验探针目录')
    require(bool(args.manifest) == (args.action == 'simulate') and (not args.electrical or args.manifest),
            '仅 simulate 需要 --manifest，可另给 --electrical')
    return op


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


def _binding(args, op, board):
    paths = {k: getattr(args, k) for k in ('project', 'plan', 'manifest', 'electrical') if getattr(args, k)}
    require(not any(p.is_symlink() for p in paths.values()), '探针输入不应为链接')
    inputs = {k: digest(v) for k, v in paths.items()}
    require(inputs['project'] == board['source']['sha256'], '工程在预检后变化')
    if not args.plan:
        inputs['plan'] = fingerprint(dict(action=op.action, detailed=True, schemaVersion=1))
    if args.manifest:
        paths['firmware'] = _simulation_inputs(args, board)
        inputs['firmware'] = digest(paths['firmware'])
        require(inputs['firmware'] == board['firmware'][0]['sha256'], '固件摘要变化')
    for fw in board['firmware']:
        if fw['status'] == 'present':
            paths['program.' + fw['ref']] = args.project.parent / fw['program']
            inputs['program.' + fw['ref']] = fw['sha256']
    models = {}
    if args.backend == 'proteus':
        loaders = [op.probe.model]
        if op.probe.digital_model and read_json(args.plan).get('digital'):
            loaders.append(op.probe.digital_model)
        for load in loaders:
            model, expected = load()
            if not args.replay:
                evidence_file(model.parent, model.name, expected)
                paths[model.name] = model
                inputs[model.name] = expected
            models[model.name] = expected
    return paths, dict(backend=args.backend, action=args.action, inputs=inputs, firmware=board['firmware'], models=models)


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


def _review(args, op, folder, binding, environment):
    require(not folder.is_symlink(), '原始记录目录不应为链接')
    path = evidence_file(folder, op.record)
    original = digest(path)
    doc = read_json(path)
    require(isinstance(doc, dict) and doc.get('command') == args.action and type(doc.get('exitCode')) is int,
            '原始报告未绑定指定动作')
    if args.action == 'simulate':
        evidence_file(folder, 'trace.jsonl', doc.get('traceSha256') or '')
    with TemporaryDirectory() as tmp:
        replay = _invoke(args, Path(tmp) / 'review', folder)
    if args.backend == 'offline':
        require(fingerprint(doc) == fingerprint(replay), '离线只读结果与工程重算不符')
        result = dict(function='untested', modelSha256=environment['sourceSha256'])
    elif args.action == 'simulate':
        result = _simulation_record(args, folder, doc, replay, environment)
    else:
        legacy = args.replay and args.action == 'run' and 'source' not in doc
        require((legacy or doc.get('source') == 'vsm') and doc['checks']['execution'] == 'pass'
                and replay['source'] == 'replay' and replay['checks'].get('execution', 'untested') == 'untested',
                '需要原始 VSM 采集及独立回放')
        require(replay['inputs'] == {k: binding['inputs'][k] for k in ('project', 'plan')}, '原工程或计划摘要不符')
        result = dict(function=replay['checks']['function'], modelSha256=fingerprint(binding['models']),
                      traceSha256=replay.get('traceSha256') or digest(evidence_file(folder, 'replay.json')))
        require(doc['checks']['function'] == result['function'], '原生功能验收与回放不符')
        if args.action == 'run' and result['function'] == 'pass' and not any(
                step.get('evidence') for step in replay['result']['steps']):
            # Starting, delaying or taking a screenshot alone has no observed functional result.
            result['function'] = 'untested'
    require(doc['exitCode'] == replay['exitCode'] and digest(path) == original, '报告退出码或摘要不符')
    return dict(result, exitCode=doc['exitCode'], reportSha256=original)


def _measure(args, op, board, report):
    paths, binding = _binding(args, op, board)
    if args.scenario:
        require(binding['inputs']['plan'] == report['inputs']['scenario'], '预检后场景已变化')
    if args.peripheral_plugins:
        binding['peripheralPlugins'] = report['result']['peripheralPlugins']
    report['inputs'].update(binding['inputs'])
    environment = None if args.replay else health.probe_environment(args.backend)
    if environment:
        binding['environment'] = environment
    root = args.probe or args.receipt
    folder = root / 'capture' if root else args.replay
    evidence = report['result']['measurement'] = dict(binding=binding, directory=str(folder))
    if args.probe:
        require(not root.is_symlink() and not root.exists(), '实测需要全新目录')
        root.mkdir(parents=True)
        live = _invoke(args, folder)
        if args.action == 'simulate':
            if live['checks']['offlineExecution'] != 'pass':
                reason = live.get('reason') or '未取得模拟执行证据'
                if live['exitCode'] == 1:
                    raise ValueError(reason)
                if live['exitCode'] == 2:
                    raise OSError(reason)
                raise EvidenceMissing(reason)
        else:
            diagnostics.write_new(folder / op.record, live)
        require(fingerprint(read_json(evidence_file(folder, op.record))) == fingerprint(live), '实测报告与落盘记录不符')
    elif args.receipt:
        require(not root.is_symlink(), '回执目录不应为链接')
        path = evidence_file(root, 'capability.json')
        signature = digest(path)
        require(args.receipt_sha256 is None or args.receipt_sha256 == signature, 'capability.json 摘要不符')
        saved = read_json(path)
        require(isinstance(saved, dict) and fingerprint(saved.get('binding')) == fingerprint(binding),
                '回执与后端、动作、工程、计划、模型或本机环境不符')
        stamp = saved.get('measuredAt')
        require(type(stamp) is int and 0 < stamp <= int(time.time()), '实测时间无效或晚于本机时间')
        if int(time.time()) - stamp > 86400:
            raise EvidenceMissing('实测回执超过 24 小时，请重新实测或用 --replay 复判历史记录')
    report['stage'] = 'replay'
    observation = _review(args, op, folder, binding, environment)
    if args.peripheral_plugins:
        from .peripheral_plugins import discover
        require(discover(args.peripheral_plugins) == binding['peripheralPlugins'], '外设插件在处理期间变化')
    require(all(not p.is_symlink() and digest(p) == binding['inputs'][k] for k, p in paths.items()),
            '处理期间输入文件变化或为链接')
    if root:
        require(health.probe_environment(args.backend) == environment, '处理期间实测环境变化')
        receipt = dict(schemaVersion=1, measuredAt=int(time.time()) if args.probe else stamp,
                       binding=binding, observation=observation)
        if args.probe:
            path = root / 'capability.json'
            diagnostics.write_new(path, receipt)
            signature = digest(path)
        else:
            require(fingerprint(receipt) == fingerprint(saved) and digest(path) == signature, '实测回执与重算结果不符')
            report['inputs']['receipt'] = signature
        evidence.update(receiptSha256=signature, measuredAt=receipt['measuredAt'], pinned=bool(args.receipt_sha256))
    evidence['observation'] = observation
    return observation


def _measured_action(args, op, board, report):
    row, = report['result']['actions']
    checks = report['checks']
    report.update(stage='binding', source='probe' if args.probe else 'replay')
    checks.update(backendExecution='untested', replay='untested', environmentBinding='untested')
    try:
        observed = _measure(args, op, board, report)
    except (EvidenceMissing, OSError, ImportError, ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
        code = 3 if isinstance(exc, EvidenceMissing) else 2 if isinstance(exc, (OSError, ImportError)) else 1
        report['error'] = str(exc) or type(exc).__name__
        row.update(status={1: 'invalid', 2: 'unavailable', 3: 'missing-evidence'}[code],
                   blockedBy=report['error'], exitCode=code)
        return code
    code = observed['exitCode']
    checks['replay'] = 'pass'
    if not args.replay:
        checks['environmentBinding'] = 'pass'
    if args.probe:
        checks['backendExecution'] = 'pass'
        if args.backend != 'offline':
            checks['execution'] = 'pass'
        if args.action == 'simulate':
            checks['calibration'] = 'pass'
    checks['function'] = observed['function']
    status = 'executed' if args.probe else 'replayed'
    if code:
        status = 'missing-evidence' if code == 3 else 'function-failed' if checks['function'] == 'fail' else 'failed'
        report.update(stage='assert', error='判据缺证' if code == 3 else '原始记录重算未通过判据')
    elif args.probe and checks['function'] == 'pass':
        status = 'accepted'
    row.update(status=status, execution=checks['backendExecution'], function=checks['function'],
               replay=checks['replay'], exitCode=code)
    if not code:
        report['stage'] = 'complete'
    return code


def execute(args, report):
    measured = _options(args)
    reviewing = bool(args.receipt or args.replay)
    require(not args.index_library or args.index and args.device, '--index-library 需同时指定型号和索引')
    require(not args.device or args.device.strip(), '型号不能为空')
    if args.scenario:
        require(args.backend in (None, 'proteus') and args.action in (None, 'run'), '--scenario 仅适用于 Proteus run')
    report['stage'] = 'preflight'
    checks = report['checks']
    checks.update(execution='untested', calibration='untested', function='untested')
    registered = profiles.registered_profiles()
    engines = _engines(registered)
    device = args.device.strip().upper() if args.device else None
    if device and device.lower() in registered:
        device = registered[device.lower()]['device']
    result = report['result'] = dict(actions=[], backends={}, interactions=interaction.capabilities(),
                                     profiles={k: v for k, v in engines.items() if not device or k == device})
    inputs = report['inputs']
    if args.peripheral_plugins:
        from .peripheral_plugins import discover
        result['peripheralPlugins'] = discover(args.peripheral_plugins)
        inputs['peripheralPlugins'] = fingerprint(result['peripheralPlugins'])
    board = None
    if args.project:
        require(args.project.suffix.lower() == '.pdsprj', '需要 .pdsprj 工程文件')
        # Keep the input identity even when the archive fails to parse.
        inputs['project'] = digest(args.project)
        board = inspection.inspect_project(args.project, detailed=True)
        require(inputs['project'] == board['source']['sha256'], '读取过程中工程摘要发生变化')
        checks['readback'] = 'pass' if board['complete'] else 'untested'
        result['project'] = {k: board[k] for k in ('complete', 'firmware', 'omissions')}
        result['project']['devices'] = {c['ref']: c['device'] for c in board['components']}
        if device:
            require(device in result['project']['devices'].values(), '指定型号与工程器件不符')
    if args.scenario:
        result['scenario'] = _scenario(args.scenario, board, inputs)
    if device and not measured:
        result['device'] = _device(args, device, inputs)
    nodes = _controllers(board) if board else []
    target = device or (nodes[0] if len(nodes) == 1 else None)
    selected = engines.get(target, {})
    for backend, op in registry.operations(args.backend, args.action):
        key = backend.probe_key(op)
        if key not in result['backends']:
            profile = registered[selected['profile']] if selected.get('backend') == backend.name else None
            result['backends'][key] = dict(issues=[], skipped=True) if reviewing else _host(args, backend, op, profile)
        env = result['backends'][key]
        reason = _limitations(backend, op, board, device, engines, args, env)
        code = env['issues'][0]['exitCode'] if env['issues'] else 0
        if reason:
            code = 3
        if device and op.action in ('device', 'compose'):
            if op.action == 'device' or result['device']['exitCode']:
                code = result['device']['exitCode']
                reason = result['device'].get('reason')
            elif args.index and not args.library:
                reason = '索引未与本机目标库核对，提供 --library 或去掉 --index'
                code = code or 3
        result['actions'].append(dict(action=op.action, backend=backend.name, probe=key, limit=op.limit,
                                      measurable=op.record is not None, blockedBy=reason, exitCode=code,
                                      execution='untested', function='untested', replay='untested',
                                      status='unavailable' if code else 'preflight-pass'))
    require(result['actions'], '指定后端未实现该操作')
    result['available'] = sum(r['exitCode'] == 0 for r in result['actions'])
    if measured:
        row, = result['actions']
        row['preflight'] = 'untested' if reviewing else row['status']
        if reviewing:
            result['available'] = 0
        if not row['exitCode']:
            return _measured_action(args, measured, board, report)
        if row['exitCode'] == 3:
            row['status'] = 'missing-evidence'
    # A catalog can list missing dependencies successfully. An explicit target is a gate.
    code = 0
    if args.scenario and not args.action:
        code = next(row['exitCode'] for row in result['actions'] if row['action'] == 'run')
    elif args.action or args.backend:
        if not result['available']:
            codes = {r['exitCode'] for r in result['actions']}
            code = next(c for c in (1, 2, 3) if c in codes)
    elif device and (device not in engines or args.library or args.index):
        code = result['device']['exitCode']
    elif board and not board['complete']:
        code = 3
    if code:
        detail = result.get('device', {}) if args.action in (None, 'device', 'compose') else {}
        report['error'] = (detail.get('reason') if detail.get('exitCode') == code else None) or '未满足指定操作的预检条件，见 result.actions 和对应后端'
    else:
        report['stage'] = 'complete'
    return code
