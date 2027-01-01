"""Action-specific preflight, portable catalog export and offline session review."""

import os
from pathlib import Path
import platform
import shutil
import sys
from tempfile import TemporaryFile
from zipfile import BadZipFile

from .command_registry import add_command
from .evidence_io import ROOT, EvidenceMissing, digest, evidence_file, fingerprint
from .validation import read_json, require
from . import backend_registry as registry, catalog, diagnostics, inspection
from .engine import Incomplete
from .health_session import review


def register(sub):
    doctor = add_command(sub, 'doctor')
    doctor.add_argument('action', choices=sorted(registry.PROBES))
    doctor.add_argument('project', type=Path, nargs='?', help='可选，待检查的 .pdsprj')
    doctor.add_argument('--library', type=Path)
    doctor.add_argument('--index', type=Path, help='search/device 使用的离线器件索引')
    doctor.add_argument('--pds', type=Path)
    doctor.add_argument('--model', type=Path, help='核对指定的模型副本，不改变采集时的模型路径')
    doctor.add_argument('--plan', type=Path, help='analog 计划，按通道检查所需记录器和复判分组')
    doctor.add_argument('--workdir', type=Path, help='计划输出目录，检查可写性和余量')
    doctor.add_argument('--min-free-mib', type=int, default=1)
    doctor.add_argument('--replay', type=Path, help='只检查复判所需的输入和环境')
    doctor.add_argument('--backend', choices=list(registry.ENGINES), help='simulate 所需的执行引擎')
    index = add_command(sub, 'library-index')
    index.add_argument('names', nargs='+')
    index.add_argument('--library', type=Path)
    session = add_command(sub, 'session-review')
    session.add_argument('folder', type=Path)
    for cmd in (doctor, index, session):
        cmd.add_argument('-o', '--output', type=Path, help='新的 JSON 文件路径')


def _desktop():
    if os.name != 'nt':
        raise OSError('需要 Windows 交互桌面')
    import win32api, win32gui
    import win32con, win32event, win32process  # noqa: F401 - required by desktop execution

    if not win32gui.GetForegroundWindow() or not win32api.GetSystemMetrics(0):
        raise OSError('未找到前台窗口，请检查桌面登录及锁屏')


def probe_environment(backend):
    """Identify the local runtime independently of all paths in a saved receipt."""
    package = Path(__file__).resolve().parent
    patterns = {
        'offline': ('project_erc*.py', 'erc.py'),
        'proteus': ('capture*.py', 'analog*.py', 'run_*.py', 'scenario_run.py', 'wave.py', 'injection*.py'),
        'unicorn': ('arm_*.py', 'peripheral*.py', 'simulation.py', 'profiles.py'),
        'ucsim': ('ucsim*.py', 'simulation.py', 'calibration.py', 'mcs51.py', 'signals.py', 'assertions.py'),
    }
    tracked = ('inspection.py', 'capabilities.py', 'capability_probes.py', *patterns[backend])
    sources = {p.name: digest(p) for pattern in tracked for p in package.glob(pattern)}
    sources['project_inspector.py'] = digest(ROOT / 'vendor/proteus-auto/core/project_inspector.py')
    identity = dict(system=platform.system(), release=platform.release(), machine=platform.machine(),
                    python=sys.version, pythonSha256=digest(Path(sys.executable)), sourceSha256=fingerprint(sources))
    if backend == 'offline':
        return identity
    if backend == 'proteus':
        path = registry.desktop_candidate()
    elif backend == 'ucsim':
        path = os.getenv('UCSIM_51') or shutil.which('ucsim_51')
    else:
        # The Python package version alone does not identify the loaded native library.
        import unicorn
        from unicorn.unicorn_py3.unicorn import uclib
        identity.update(version=unicorn.__version__, wrapperSha256=digest(Path(unicorn.__file__)))
        path = uclib._name
    if not path or not Path(path).is_file():
        raise OSError(f'缺少本机 {backend} 后端文件')
    identity.update(executable=str(Path(path).resolve()), executableSha256=digest(Path(path)))
    return identity


def _analog_replay(probe, folder, inputs, issue):
    from .health_session import analog_groups

    required = list(probe.replay_files)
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
        models = [('modelSha256', probe.model)]
        if any(record['kind'] == 'digitalRecorder' for _, record in groups):
            required.append('wave.vcd')
            models.append(('digitalModelSha256', probe.digital_model))
        if receipt.get('stage') == 'complete':
            for field, load in models:
                model, expected = load()
                actual = receipt['binding'].get(field)
                if actual != expected:
                    issue('MODEL.MISMATCH', model.name, expected, actual, 1)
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
    code = check_dependencies(registry.PROBES[args.action], report, project=args.project,
                              library=args.library, index=args.index, pds=args.pds, model=args.model,
                              plan=getattr(args, 'plan', None), replay_dir=args.replay, backend=args.backend,
                              profile=getattr(args, 'engine_profile', None), workdir=args.workdir,
                              output=args.output, min_free_mib=args.min_free_mib)
    if code:
        diagnostics.finish(report, code)
        report['diagnostics'] = [dict(stage='preflight', severity='error', code=x['code'], object=x['object'],
                                      message=f"{x['object']} 需要 {x['expected']}", expected=x['expected'],
                                      actual=x['actual'], evidence=report['inputs']) for x in report['result']['issues']]
    return code


def _check_project(project, firmware_required, report, issue):
    info, checks = report['result'], report['checks']
    try:
        require(project.suffix.lower() == '.pdsprj', '需要 .pdsprj 文件')
        result = inspection.inspect_project(project)
        report['inputs']['project'] = result['source']['sha256']
        info['project'] = {k: result.get(k) for k in ('release', 'fileVersion', 'complete', 'omissions', 'firmware')}
        checks['readback'] = 'pass' if result['complete'] else 'untested'
        if not result['complete']:
            issue('PROJECT.UNSUPPORTED', project, '817/847 单张根图完整回读', result['omissions'], 3)
        if firmware_required:
            for row in result['firmware']:
                if row['status'] != 'present':
                    issue('FIRMWARE.MISSING' if row['status'] == 'missing' else 'FIRMWARE.BINDING',
                          row['ref'], '同目录普通固件文件', row, 2 if row['status'] == 'missing' else 1)
    except (BadZipFile, ValueError) as exc:
        issue('PROJECT.INVALID', project, '有效 .pdsprj', str(exc), 1)
    except OSError as exc:
        issue('PROJECT.MISSING', project, '可读取的工程', str(exc))


def _check_plan(plan, report, issue):
    from . import analog, analog_stats

    info = report['result']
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


def _check_library(probe, library, index, report, issue):
    info, checks = report['result'], report['checks']
    if index:
        try:
            info['index'], index_checks = catalog.index_summary(index, library)
            checks.update(index_checks)
        except (OSError, ValueError, EvidenceMissing) as exc:
            issue('INDEX.INVALID', index, '有效的本地器件索引及匹配的源库摘要', str(exc),
                  2 if isinstance(exc, OSError) else 1)
    elif not info['replay'] and probe.library:
        try:
            path, count = catalog.library_summary(library)
            info['library'] = dict(path=str(path), deviceLibraries=count)
            if probe.library == 'system' and not (path / 'SYSTEM.LIB').is_file():
                raise OSError('缺少 SYSTEM.LIB')
            checks['library'] = 'pass'
        except (OSError, RuntimeError, ValueError) as exc:
            issue('LIBRARY.UNAVAILABLE', library or 'PROTEUS_HOME', '匹配的器件库', str(exc))
        if probe.template:
            home = os.environ.get('PROTEUS_HOME')
            default = Path(home) / 'DATA/TEMPLATES/DEFAULT.DTF' if home else None
            override = os.environ.get('PROTEUS_TEMPLATE_PDSPRJ')
            template = Path(override) if override else default
            if not template or not template.is_file():
                issue('TEMPLATE.MISSING', 'PROTEUS_TEMPLATE_PDSPRJ', '有效工程模板', str(template))
            else:
                info['template'] = dict(file=str(template), sha256=digest(template))


def _check_models(probe, model, report, issue):
    info = report['result']

    def check_model(field, model, expected, path):
        item = info[field] = dict(file=str(path), name=model.name, expectedSha256=expected,
                                  installed=path.is_file() and not path.is_symlink(), loaded='untested', buildId=expected)
        if not item['installed']:
            issue('MODEL.MISSING', path, expected, '缺少模型副本或为链接')
        else:
            item['sha256'] = digest(path)
            if item['sha256'] != expected:
                issue('MODEL.MISMATCH', path, expected, item['sha256'], 1)

    source, expected = probe.model()
    check_model('model', source, expected, model or source)
    if probe.digital_model and info.get('plan', {}).get('digitalGroups'):
        digital, expected = probe.digital_model()
        check_model('digitalModel', digital, expected, digital)
    if not any(x['code'].startswith('MODEL.') for x in info['issues']):
        report['checks']['modelDigest'] = 'pass'


def _check_desktop(pds, report, issue):
    info = report['result']
    path = registry.desktop_candidate(pds)
    installed = registry.desktop_installed(path)
    info['backend'] = dict(file=str(path) if path else None, installed=installed, loaded='untested')
    if installed:
        info['backend']['sha256'] = digest(path)
    else:
        issue('BACKEND.MISSING', 'PROTEUS_HOME', 'Proteus 8.17 BIN/PDS.EXE', str(path))
    try:
        _desktop()
        report['checks']['desktop'] = 'pass'
    except (ImportError, OSError) as exc:
        issue('DESKTOP.UNAVAILABLE', 'Windows', '交互桌面与 pywin32', str(exc))


def _check_storage(folder, min_free_mib, info, issue):
    folder = folder.resolve()
    root = next(p for p in (folder, *folder.parents) if p.exists())
    try:
        with TemporaryFile(dir=root) as stream:
            stream.write(b'prq')
            stream.flush()
        free = shutil.disk_usage(root).free
        info['storage'] = dict(requested=str(folder), probed=str(root), writable=True, freeBytes=free,
                               minimumBytes=min_free_mib * 2**20)
        if free < min_free_mib * 2**20:
            issue('OUTPUT.DISK', folder, min_free_mib * 2**20, free)
    except OSError as exc:
        issue('OUTPUT.UNWRITABLE', root, '可写目录', str(exc))


def check_dependencies(probe, report, *, project=None, library=None, index=None, pds=None, model=None,
                       plan=None, replay_dir=None, backend=None, profile=None, workdir=None, output=None,
                       min_free_mib=1):
    """Check dependencies and read inputs without executing the project or calibrating."""
    action = probe.action
    replay = action == 'replay' or bool(replay_dir)
    live = not replay and probe.desktop
    require(min_free_mib >= 0, '磁盘余量下限须为非负整数')
    require(not model or live and probe.model, '--model 仅用于 wave/run/analog 实采预检')
    require(not plan or action == 'analog', '--plan 仅用于 analog 预检')
    require(not index or probe.library == 'indexable', '--index 仅用于 search/device')
    require(not backend or probe.engine, '--backend 仅用于 simulate')
    report['stage'] = 'preflight'
    checks = report['checks']
    checks.update(execution='untested', calibration='untested', function='untested')
    issues = []
    info = report['result'] = dict(action=action, replay=replay, issues=issues,
                                   projectExecution='untested', modelLoaded='untested', calibration='untested')

    def issue(code, obj, expected, actual, rc=2):
        issues.append(dict(code=code, object=str(obj), expected=expected, actual=actual, exitCode=rc))

    if project:
        _check_project(project, live or bool(probe.replay_files), report, issue)
    if plan:
        _check_plan(plan, report, issue)
    if replay_dir:
        if action == 'analog':
            required = _analog_replay(probe, replay_dir, report['inputs'], issue)
        else:
            required = list(probe.replay_files)
        missing = [s for s in required if not (replay_dir / s).is_file() or (replay_dir / s).is_symlink()]
        if not replay_dir.is_dir() or missing:
            issue('EVIDENCE.MISSING', replay_dir, '原始采集目录及入口文件', missing, 3)
        info['replayFiles'] = required
    _check_library(probe, library, index, report, issue)
    if live and probe.model:
        _check_models(probe, model, report, issue)
    if live:
        _check_desktop(pds, report, issue)
    if (live and probe.image) or (replay and probe.replay_image):
        try:
            from PIL import Image
            info['imageBackend'] = Image.__version__
        except ImportError as exc:
            issue('BACKEND.MISSING', 'Pillow', '图像读取', str(exc))
    if live and probe.powershell == 'ocr' and not shutil.which('powershell.exe'):
        issue('BACKEND.MISSING', 'powershell.exe', 'Windows OCR 宿主', '未找到 powershell.exe')
    if live and probe.powershell == 'msaa':
        ps = Path(os.environ.get('SystemRoot', '')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
        if not ps.is_file():
            issue('BACKEND.MISSING', ps, 'Windows MSAA 仪表树读取宿主', '未找到 powershell.exe')
    if probe.engine and not replay:
        require(backend, 'simulate 预检需要 --backend ' + ' 或 '.join(registry.ENGINES))
        try:
            engine = registry.ENGINES[backend].load(profile)
            info['backend'] = dict(engine.identify(None), installed=True, loaded='pass')
        except Incomplete as exc:
            issue('BACKEND.MISMATCH', backend, '与执行引擎版本一致', str(exc), 1)
        except (ImportError, OSError) as exc:
            issue('BACKEND.MISSING', backend, '已安装的离线引擎', str(exc))
    if workdir or output or live:
        _check_storage(workdir or (output.parent if output else Path.cwd()), min_free_mib, info, issue)
    if issues:
        # Input contradictions take priority over missing dependencies on another machine.
        issues.sort(key=lambda row: {1: 0, 3: 1, 2: 2}[row['exitCode']])
        report['error'] = issues[0]['code']
        return issues[0]['exitCode']
    report['stage'] = 'complete'
    return 0


def execute(args, report):
    if args.command == 'doctor':
        return preflight(args, report)
    if args.command == 'library-index':
        return catalog.export_index(args, report)
    return review(args.folder.resolve(), report)
