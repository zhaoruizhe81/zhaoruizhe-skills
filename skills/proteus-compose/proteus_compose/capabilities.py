"""Resolve operation, host and input constraints without running a project."""
from argparse import Namespace
import os
from pathlib import Path

from . import catalog, health, inspection, profiles
from .instruments import read_json, require
from .interaction import _CAPABILITIES
from .pipeline import EvidenceMissing, digest


# Use the same probes as doctor. An action may be available through several backends.
_OPERATIONS = {
    'offline': {
        'extract': '8.17 工程按实际回读范围判断',
        'timing': '同一采集时轴和会话。模拟穿越按夹逼区间判定',
        'check-project': '动态规则需提供与工程绑定的波形和电气条件',
        'meters capture': '软件总线、触发及缓存窗口。需要数字记录或 VCD',
        'pages': '写入仅限已验证的图页结构、对象和操作',
        'placement': '完整单根图，固定未选对象，需核对电气等价',
        'fault': '只生成或恢复副本。实采另需 Proteus',
        'replay': '按原始记录复判。图像判读另需 Pillow',
    },
    'proteus': {
        'device': '真库或显式离线索引。不能由型号推出可仿真性',
        'compose': '真库、模板与清单。索引不能代替器件库',
        'verify': 'Windows 桌面、原生 SDF 和 ERC',
        'native': '桌面、标定窗口与时钟字形，操作前核对归属和遮挡',
        'run': '按场景在副本插桩。需校验驱动、端点、固件及模型',
        'wave': '四态数字回调，需接到有引出脚的网络',
        'analog': '记录求解器接受的点，启动间隙及探头负载须单独核对',
        'probe': '被动 I²C 树。每次读取相邻完整事务，序号不超过 127',
        'watch': '校准的 8.17 中文桌面及 U1 或 U1/U2 STM32F103C8，断点另需源码和符号',
        'fault': '注入工程副本后原生重开，行为与恢复另行判定',
    },
    'ucsim': {'simulate': 'AT89C51，12 MHz。行扫描和锁存须有固件观测点',
              'watch': '单 MCU 离线观测，按后端支持的地址空间读取'},
    'unicorn': {'simulate': '单 MCU，按场景声明 I²C、SPI、传感器和故障，时序为模型时间',
                'watch': '单 MCU 离线观测。与原生调试分别取证'},
}


def register(sub):
    cmd = sub.add_parser('capabilities', help='按本机、型号、工程及场景查询可用操作和限制')
    cmd.add_argument('--backend', choices=sorted(_OPERATIONS))
    cmd.add_argument('--action', choices=sorted(set().union(*_OPERATIONS.values())))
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
    query = Namespace(command='device', name=name, package=None, library=args.library,
                      index=args.index, index_library=args.index_library)
    try:
        catalog.execute(query, sub)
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


def _host(args, backend, action, profile):
    if backend == 'offline':
        return {'issues': []}
    engine = backend if backend in ('ucsim', 'unicorn') else None
    probe = 'simulate' if engine else {'watch': 'native', 'fault': 'verify'}.get(action, action)
    opts = Namespace(command='doctor', action=probe, project=None, model=None, min_free_mib=1,
                     replay=None, library=args.library, index=args.index if probe == 'device' else None,
                      pds=args.pds, backend=engine, engine_profile=profile, workdir=None, output=None)
    sub = dict(command='doctor', inputs={}, checks={})
    health.preflight(opts, sub)
    info = dict(sub['result'], checks=sub['checks'])
    if backend == 'unicorn' and not profile and info.get('backend'):
        info['backend'].pop('core', None)
    return info


def _scenario(path, board, inputs):
    from .scenario_run import validate
    inputs['scenario'] = digest(path)
    _, wiring = validate(read_json(path))
    require(inputs['scenario'] == digest(path), '检查期间场景已变化')
    bound = board is not None and board['complete'] and all(f['status'] == 'present' for f in board['firmware'])
    if bound:
        wiring.bind(None, board)
    return dict(devices=wiring.interactions.devices, endpointBinding='pass' if bound else 'untested')


def _engines():
    from .arm_backend import ArmEngine
    from .ucsim_backend import UcsimEngine
    entries = {}
    for key in profiles._FILES:
        doc = profiles._load(key)[0]
        is51 = key == 'at89c51'
        entries[doc['device']] = dict(profile=key, backend='ucsim' if is51 else 'unicorn',
                                      model=UcsimEngine.capabilities if is51 else ArmEngine(doc).capabilities)
    return entries


def _watch_host(backend):
    from .watch_desktop import calibrated
    home = os.environ.get('PROTEUS_HOME')
    if not home or Path(backend['file']).resolve() != (Path(home) / 'BIN/PDS.EXE').resolve():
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


def _limitations(backend, action, board, device, engines, args, env):
    if backend in ('ucsim', 'unicorn'):
        names = [device] if device else []
        if board:
            nodes = _controllers(board)
            if len(nodes) != 1:
                return '离线固件引擎要求单个带程序的 MCU 和配套清单'
            names.extend(nodes)
        if any(engines.get(n, {}).get('backend') != backend for n in names):
            return '型号未注册到该离线引擎'
    if backend == 'proteus' and action == 'watch':
        if device and device != 'STM32F103C8':
            return '该型号未做原生调试标定'
        if board and board['complete']:
            from .watch_native import _bind
            try:
                _bind(args.project, board['source']['sha256'])
            except (ValueError, EvidenceMissing, OSError) as exc:
                return str(exc)
        if env.get('backend', {}).get('installed') and env['checks'].get('desktop') == 'pass':
            reason = _watch_host(env['backend'])
            if reason:
                return reason
    if board and action not in ('device', 'compose', 'pages', 'replay', 'meters capture', 'timing'):
        if not board['complete']:
            return '工程回读不完整'
        if backend != 'offline' and any(f['status'] != 'present' for f in board['firmware']):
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
    engines = _engines()
    device = args.device.strip().upper() if args.device else None
    if device and device.lower() in profiles._FILES:
        device = profiles._load(device.lower())[0]['device']
    result = report['result'] = dict(actions=[], backends={}, interactions=_CAPABILITIES,
                                     profiles={k: v for k, v in engines.items() if not device or k == device})
    inputs = report['inputs']
    board = None
    if args.project:
        sub = {'inputs': inputs}
        status = inspection.execute(Namespace(command='extract', project=args.project), sub)
        board = sub['result']
        checks['readback'] = 'untested' if status else 'pass'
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
    arm = engines.get(target, {})
    profile = profiles._load(arm['profile'])[0] if arm.get('backend') == 'unicorn' else None
    for backend, operations in _OPERATIONS.items():
        if args.backend and backend != args.backend:
            continue
        for action, notes in operations.items():
            if args.action and args.action != action:
                continue
            key = backend if backend != 'proteus' else {'watch': 'native', 'fault': 'verify'}.get(action, action)
            if key not in result['backends']:
                result['backends'][key] = _host(args, backend, action, profile)
            env = result['backends'][key]
            reason = _limitations(backend, action, board, device, engines, args, env)
            code = env['issues'][0]['exitCode'] if env['issues'] else 0
            if reason:
                code = 3
            if device and action in ('device', 'compose'):
                if action == 'device' or result['device']['exitCode']:
                    code = result['device']['exitCode']
                    reason = result['device'].get('reason')
                elif args.index and not args.library:
                    reason = '索引未与本机目标库核对，提供 --library 或去掉 --index'
                    code = code or 3
            result['actions'].append(dict(action=action, backend=backend, probe=key, limit=notes,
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
