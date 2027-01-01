"""Resolve operation, host and input constraints without running a project."""
from copy import deepcopy
from pathlib import Path

from .command_registry import add_command
from .evidence_io import EvidenceMissing, digest
from .validation import read_json, require
from . import backend_registry as registry, catalog, health, inspection, interaction, profiles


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


def _watch_host(backend):
    from .watch_calibration import calibrated
    installed = registry.desktop_candidate()
    if not installed or Path(backend['file']).resolve() != installed.resolve():
        return '原生 watch 只使用 PROTEUS_HOME 指向的 PDS.EXE'
    try:
        import win32api
        info = win32api.GetFileVersionInfo(backend['file'], '\\')
        version = [n for key in ('FileVersionMS', 'FileVersionLS') for n in divmod(info[key] & 0xffffffff, 65536)]
        width, height = (win32api.GetSystemMetrics(i) for i in (0, 1))
        backend.update(version=version, screen=[width, height])
        calibrated(backend)
    except (ImportError, OSError, KeyError, EvidenceMissing) as exc:
        return f'原生 watch 标定条件未确认，{exc}'
    except Exception as exc:
        # pywintypes.error is not an OSError on all supported pywin32 builds.
        if type(exc).__module__ != 'pywintypes':
            raise
        return f'读取 PDS 版本失败，{exc}'
    if width != 1920 or height < 1032:
        return '原生 watch 需要 1920×1032 主窗口'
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
            reason = _watch_host(env['backend'])
            if reason:
                return reason
    if board and op.readback:
        if not board['complete']:
            return '工程回读不完整'
        if backend.name != 'offline' and any(f['status'] != 'present' for f in board['firmware']):
            return '工程固件未完整绑定'
    return None


def execute(args, report):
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
    if device:
        result['device'] = _device(args, device, inputs)
    nodes = _controllers(board) if board else []
    target = device or (nodes[0] if len(nodes) == 1 else None)
    selected = engines.get(target, {})
    for backend, op in registry.operations(args.backend, args.action):
        key = backend.probe_key(op)
        if key not in result['backends']:
            profile = registered[selected['profile']] if selected.get('backend') == backend.name else None
            result['backends'][key] = _host(args, backend, op, profile)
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
                                      blockedBy=reason, exitCode=code, execution='untested',
                                      status='unavailable' if code else 'preflight-pass'))
    require(result['actions'], '指定后端未实现该操作')
    result['available'] = sum(r['exitCode'] == 0 for r in result['actions'])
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
