"""Action-specific preflight, portable catalog export and offline session review."""

import os
from pathlib import Path
import shutil
from tempfile import TemporaryFile
from zipfile import BadZipFile

from . import catalog, diagnostics, inspection
from .engine import Incomplete
from .health_session import desktop_session, review
from .instruments import read_json, require
from .pipeline import EvidenceMissing, digest, evidence_file


_NATIVE = {'verify', 'instrument', 'native', 'probe', 'wave', 'run', 'analog'}
_LIBRARY = {'search', 'device', 'library-index', 'validate', 'compose', 'snapshot', 'verify'}
_ACTIONS = _NATIVE | _LIBRARY | {'inspect', 'extract', 'replay', 'check', 'render', 'simulate'}


def register(sub):
    doctor = sub.add_parser('doctor', help='按操作预检依赖和工程，不启动仿真')
    doctor.add_argument('action', choices=sorted(_ACTIONS))
    doctor.add_argument('project', type=Path, nargs='?', help='可选，待检查的 .pdsprj')
    doctor.add_argument('--library', type=Path)
    doctor.add_argument('--index', type=Path, help='search/device 使用的离线器件索引')
    doctor.add_argument('--pds', type=Path)
    doctor.add_argument('--model', type=Path, help='核对指定的模型副本，不改变采集时的模型路径')
    doctor.add_argument('--plan', type=Path, help='analog 计划，按通道检查所需记录器和复判分组')
    doctor.add_argument('--workdir', type=Path, help='计划输出目录，检查可写性和余量')
    doctor.add_argument('--min-free-mib', type=int, default=1)
    doctor.add_argument('--replay', type=Path, help='只检查复判所需的输入和环境')
    doctor.add_argument('--backend', choices=['ucsim', 'unicorn'], help='simulate 所需的执行引擎')
    index = sub.add_parser('library-index', help='导出指定型号、同名来源及所有封装的只读索引')
    index.add_argument('names', nargs='+')
    index.add_argument('--library', type=Path)
    session = sub.add_parser('session-review', help='逐段复核会话、原始帧与退出记录，不运行桌面')
    session.add_argument('folder', type=Path)
    for cmd in (doctor, index, session):
        cmd.add_argument('-o', '--output', type=Path, help='新的 JSON 文件路径')


def _desktop():
    if os.name != 'nt':
        raise OSError('需要 Windows 交互桌面')
    import win32api, win32con, win32event, win32gui, win32process

    if not win32gui.GetForegroundWindow() or not win32api.GetSystemMetrics(0):
        raise OSError('未找到前台窗口，请检查桌面登录及锁屏')


def _backend(name, profile=None):
    if name == 'ucsim':
        from .ucsim_backend import UcsimEngine
        info = UcsimEngine().identify(None)
    else:
        from .arm_backend import ArmEngine
        info = ArmEngine(profile).identify()
    return dict(info, installed=True, loaded='pass')


def _analog_replay(folder, inputs, issue):
    from . import analog, wave
    from .health_session import analog_groups

    required = ['analog.report.json', 'analog.csv', 'analog-00.raw', 'analog-00.in']
    try:
        receipt = read_json(evidence_file(folder, required[0]))
        require(receipt['command'] == 'analog' and receipt['protocolVersion'] == 1 and receipt['source'] == 'vsm',
                '需要原始 analog 采集报告')
        for field in ('project', 'plan'):
            if field in inputs:
                require(inputs[field] == receipt['inputs'][field], f'{field} 与实采输入不符')
        if receipt.get('stage') != 'complete':
            issue('EVIDENCE.MISSING', folder, '完整的原生采集，局部记录可用 session-review 诊断', receipt.get('stage'), 3)
            if not receipt.get('result', {}).get('instruments'):
                return required
        groups = analog_groups(receipt['result']['instruments'])
        for name, record in groups:
            required.append(name)
            if record['kind'] == 'spiceRecorder':
                required.append(name[:-4] + '.in')
        models = [('modelSha256', analog)]
        if any(record['kind'] == 'digitalRecorder' for _, record in groups):
            required.append('wave.vcd')
            models.append(('digitalModelSha256', wave))
        if receipt.get('stage') == 'complete':
            for field, module in models:
                actual = receipt['binding'].get(field)
                if actual != module.MODEL_SHA256:
                    issue('MODEL.MISMATCH', module.MODEL.name, module.MODEL_SHA256, actual, 1)
            for name in receipt['binding']['firmware']:
                require(isinstance(name, str) and not any(c in name for c in '/\\:')
                        and name.lower().endswith(('.hex', '.elf', '.axf')), '固件文件名不符')
                required.append(name)
        copies = list(folder.glob('*.pdsprj'))
        if len(copies) == 1:
            required.extend([copies[0].name, copies[0].with_suffix('.SDF').name])
        else:
            issue('EVIDENCE.MISSING' if not copies else 'EVIDENCE.MISMATCH', folder,
                  '唯一采集工程副本', len(copies), 3 if not copies else 1)
    except EvidenceMissing:
        pass  # The caller lists all missing entry files together.
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        issue('EVIDENCE.MISMATCH', folder, '有效的模拟采集报告和分组', str(exc), 1)
    return list(dict.fromkeys(required))


def preflight(args, report):
    action = args.action
    replay = action == 'replay' or bool(args.replay)
    live = not replay and action in _NATIVE
    require(args.min_free_mib >= 0, '磁盘余量下限须为非负整数')
    require(not args.model or live and action in ('wave', 'run', 'analog'), '--model 仅用于 wave/run/analog 实采预检')
    plan = getattr(args, 'plan', None)
    require(not plan or action == 'analog', '--plan 仅用于 analog 预检')
    require(not args.index or action in ('search', 'device'), '--index 仅用于 search/device')
    require(not args.backend or action == 'simulate', '--backend 仅用于 simulate')
    report['stage'] = 'preflight'
    checks = report['checks']
    checks.update(execution='untested', calibration='untested', function='untested')
    issues = []
    info = report['result'] = dict(action=action, replay=replay, issues=issues,
                                   projectExecution='untested', modelLoaded='untested', calibration='untested')

    def issue(code, obj, expected, actual, rc=2):
        issues.append(dict(code=code, object=str(obj), expected=expected, actual=actual, exitCode=rc))

    if args.project:
        try:
            require(args.project.suffix.lower() == '.pdsprj', '需要 .pdsprj 文件')
            sub = {}
            status = inspection.execute(args, sub)
            result = sub['result']
            report['inputs'].update(sub['inputs'])
            info['project'] = {k: result.get(k) for k in ('release', 'fileVersion', 'complete', 'omissions', 'firmware')}
            checks['readback'] = 'untested' if status else 'pass'
            if status:
                issue('PROJECT.UNSUPPORTED', args.project, '817/847 单张根图完整回读', result['omissions'], 3)
            if live or action in ('run', 'wave', 'probe', 'native', 'analog'):
                for row in result['firmware']:
                    if row['status'] != 'present':
                        issue('FIRMWARE.MISSING' if row['status'] == 'missing' else 'FIRMWARE.BINDING',
                              row['ref'], '同目录普通固件文件', row, 2 if row['status'] == 'missing' else 1)
        except (BadZipFile, ValueError) as exc:
            issue('PROJECT.INVALID', args.project, '有效 .pdsprj', str(exc), 1)
        except OSError as exc:
            issue('PROJECT.MISSING', args.project, '可读取的工程', str(exc))
    if plan:
        from . import analog, analog_stats
        try:
            report['inputs']['plan'] = digest(plan)
            data = analog.settings(read_json(plan))
            analog_stats.validate(data)
            info['plan'] = dict(startPs=data.get('startPs', 0), endPs=data['endPs'], maxStepPs=data['maxStepPs'],
                                analogGroups=(len(data['channels']) + 3) // 4,
                                digitalGroups=(len(data.get('digital', {})) + 3) // 4)
        except OSError as exc:
            issue('PLAN.MISSING', plan, '可读的模拟采集计划', str(exc))
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            issue('PLAN.INVALID', plan, '有效的模拟采集计划', str(exc), 1)
    if args.replay:
        required = {'run': ['replay.json', 'report.json', 'raw/0.raw', 'raw/project.SDF'],
                    'wave': ['wave.report.json', 'wave.vcd', 'group-00.raw'],
                    'probe': ['probe.report.json', 'probe.trace.json', 'instrument.png'],
                    'native': ['native.trace.json']}.get(action, [])
        if action == 'analog':
            required = _analog_replay(args.replay, report['inputs'], issue)
        missing = [s for s in required if not (args.replay / s).is_file() or (args.replay / s).is_symlink()]
        if not args.replay.is_dir() or missing:
            issue('EVIDENCE.MISSING', args.replay, '原始采集目录及入口文件', missing, 3)
        info['replayFiles'] = required
    if args.index:
        try:
            from argparse import Namespace
            query = Namespace(index=args.index, library=args.library, offset=0, limit=1)
            summary = {}
            catalog._indexed(query, summary, '*', None, False)
            info['index'] = summary['inputs']
            checks.update(summary['checks'])
        except (OSError, ValueError, EvidenceMissing) as exc:
            issue('INDEX.INVALID', args.index, '有效的本地器件索引及匹配的源库摘要', str(exc),
                  2 if isinstance(exc, OSError) else 1)
    elif not replay and action in _LIBRARY:
        try:
            path = catalog._path(args.library, catalog._engine())
            libs = catalog._libraries(path)
            info['library'] = dict(path=str(path), deviceLibraries=len(libs))
            if action not in ('search', 'device', 'library-index') and not (path / 'SYSTEM.LIB').is_file():
                raise OSError('缺少 SYSTEM.LIB')
            checks['library'] = 'pass'
        except (OSError, RuntimeError, ValueError) as exc:
            issue('LIBRARY.UNAVAILABLE', args.library or 'PROTEUS_HOME', '匹配的器件库', str(exc))
        if action == 'compose':
            home = os.environ.get('PROTEUS_HOME')
            default = Path(home) / 'DATA/TEMPLATES/DEFAULT.DTF' if home else None
            override = os.environ.get('PROTEUS_TEMPLATE_PDSPRJ')
            template = Path(override) if override else default
            if not template or not template.is_file():
                issue('TEMPLATE.MISSING', 'PROTEUS_TEMPLATE_PDSPRJ', '有效工程模板', str(template))
            else:
                info['template'] = dict(file=str(template), sha256=digest(template))

    def check_model(field, model, expected, path):
        item = info[field] = dict(file=str(path), name=model.name, expectedSha256=expected,
                                  installed=path.is_file() and not path.is_symlink(), loaded='untested', buildId=expected)
        if not item['installed']:
            issue('MODEL.MISSING', path, expected, '缺少模型副本或为链接')
        else:
            item['sha256'] = digest(path)
            if item['sha256'] != expected:
                issue('MODEL.MISMATCH', path, expected, item['sha256'], 1)

    if live and action in ('wave', 'run', 'analog'):
        if action == 'analog':
            from .analog import MODEL as model, MODEL_SHA256 as expected
        elif action == 'wave':
            from .wave import MODEL as model, MODEL_SHA256 as expected
        else:
            from .run_io import MODEL as model, SHA as expected
        check_model('model', model, expected, args.model or model)
        if action == 'analog' and info.get('plan', {}).get('digitalGroups'):
            from . import wave
            check_model('digitalModel', wave.MODEL, wave.MODEL_SHA256, wave.MODEL)
        if not any(x['code'].startswith('MODEL.') for x in issues):
            checks['modelDigest'] = 'pass'
    if live:
        home = os.environ.get('PROTEUS_HOME')
        path = args.pds or (Path(home) / 'BIN/PDS.EXE' if home else None)
        installed = bool(path and path.name.casefold() == 'pds.exe' and path.is_file())
        info['backend'] = dict(file=str(path) if path else None, installed=installed, loaded='untested')
        if installed:
            info['backend']['sha256'] = digest(path)
        else:
            issue('BACKEND.MISSING', 'PROTEUS_HOME', 'Proteus 8.17 BIN/PDS.EXE', str(path))
        try:
            _desktop()
            checks['desktop'] = 'pass'
        except (ImportError, OSError) as exc:
            issue('DESKTOP.UNAVAILABLE', 'Windows', '交互桌面与 pywin32', str(exc))
    if live and action in ('verify', 'probe', 'native') or action == 'native' and replay:
        try:
            from PIL import Image
            info['imageBackend'] = Image.__version__
        except ImportError as exc:
            issue('BACKEND.MISSING', 'Pillow', '图像读取', str(exc))
    if live and action == 'verify' and not shutil.which('powershell.exe'):
        issue('BACKEND.MISSING', 'powershell.exe', 'Windows OCR 宿主', '未找到 powershell.exe')
    if live and action == 'probe':
        ps = Path(os.environ.get('SystemRoot', '')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
        if not ps.is_file():
            issue('BACKEND.MISSING', ps, 'Windows MSAA 仪表树读取宿主', '未找到 powershell.exe')
    if action == 'simulate' and not replay:
        require(args.backend, 'simulate 预检需要 --backend ucsim 或 unicorn')
        try:
            info['backend'] = _backend(args.backend, getattr(args, 'engine_profile', None))
        except Incomplete as exc:
            issue('BACKEND.MISMATCH', args.backend, '与执行引擎版本一致', str(exc), 1)
        except (ImportError, OSError) as exc:
            issue('BACKEND.MISSING', args.backend, '已安装的离线引擎', str(exc))
    if args.workdir or args.output or live:
        folder = (args.workdir or (args.output.parent if args.output else Path.cwd())).resolve()
        root = next(p for p in (folder, *folder.parents) if p.exists())
        try:
            with TemporaryFile(dir=root) as probe:
                probe.write(b'prq')
                probe.flush()
            free = shutil.disk_usage(root).free
            info['storage'] = dict(requested=str(folder), probed=str(root), writable=True, freeBytes=free,
                                   minimumBytes=args.min_free_mib * 2**20)
            if free < args.min_free_mib * 2**20:
                issue('OUTPUT.DISK', folder, args.min_free_mib * 2**20, free)
        except OSError as exc:
            issue('OUTPUT.UNWRITABLE', root, '可写目录', str(exc))
    if issues:
        # Input contradictions take priority over missing dependencies on another machine.
        issues.sort(key=lambda row: {1: 0, 3: 1, 2: 2}[row['exitCode']])
        code = issues[0]['exitCode']
        report['error'] = issues[0]['code']
        diagnostics.finish(report, code)
        report['diagnostics'] = [dict(stage='preflight', severity='error', code=x['code'], object=x['object'],
                                      message=f"{x['object']} 需要 {x['expected']}", expected=x['expected'],
                                      actual=x['actual'], evidence=report['inputs']) for x in issues]
        return code
    report['stage'] = 'complete'
    return 0


def execute(args, report):
    if args.command == 'doctor':
        return preflight(args, report)
    if args.command == 'library-index':
        return catalog.export_index(args, report)
    return review(args.folder.resolve(), report)
