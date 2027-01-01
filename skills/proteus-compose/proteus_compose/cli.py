from __future__ import annotations

import argparse
from importlib import import_module
import json
from pathlib import Path
import shutil
import sys
from zipfile import BadZipFile

from . import diagnostics
from .command_registry import add_command, register_selected
from .evidence_io import EvidenceMissing, digest, dump


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise diagnostics.ArgumentError(message)


def parse_args(argv):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = Parser(prog='prq', description='Proteus 8.17 工程、电路与仿真工具')
    sub = parser.add_subparsers(dest='command', required=True)
    # The root accepts no option values. Let argparse report stray switches
    # after it has checked the actual subcommand's required arguments.
    command = next((arg for arg in argv if not arg.startswith('-') or arg in ('-', '-h', '--help')), None)
    register_selected(sub, command, _register_builtin, import_module)
    return parser.parse_args(argv)


def _register_builtin(sub):
    validate = add_command(sub, 'validate')
    validate.add_argument('manifest', type=Path)
    validate.add_argument('--syntax-only', action='store_true', help='只检查 JSON 和静态约束')
    compose = add_command(sub, 'compose')
    compose.add_argument('manifest', type=Path)
    compose.add_argument('-o', '--output', type=Path, required=True)
    compose.add_argument('--replace', action='store_true', help='更新本工具发布且未经修改的工程')
    compose.add_argument('--snapshots', action='store_true', help='同时发布电气和布线场景快照')
    snapshot = add_command(sub, 'snapshot')
    snapshot.add_argument('manifest', type=Path)
    snapshot.add_argument('-o', '--output', type=Path, required=True, help='新的快照目录')
    snapshot.add_argument('--electrical-only', action='store_true', help='仅导出电气数据，跳过布线')
    check = add_command(sub, 'check')
    check.add_argument('snapshot', type=Path, help='*.electrical.json')
    check.add_argument('-o', '--output', type=Path, help='新的 *.erc.json')
    check.add_argument('--waivers', type=Path, help='带理由的豁免列表 JSON')
    render = add_command(sub, 'render')
    render.add_argument('snapshot', type=Path, help='*.scene.json')
    render.add_argument('-o', '--output', type=Path, required=True, help='新的 .svg 文件')
    render.add_argument('--erc', type=Path, help='叠加同版离线 ERC 诊断')
    for command in (check, render):
        command.add_argument('--manifest', type=Path, help='额外核对当前清单，拒绝过期快照')
    digital = add_command(sub, 'simulate')
    digital.add_argument('manifest', type=Path)
    digital.add_argument('--scenario', type=Path, required=True, help='输入和断言 JSON')
    digital.add_argument('--hex', '--firmware', type=Path, help='指定 HEX，STM32 也接受 ELF 和 AXF')
    digital.add_argument('--electrical', type=Path, help='复核同版电气快照中的物理接线')
    digital.add_argument('--peripheral-plugin', type=Path, action='append', dest='peripheral_plugins',
                         help='外设声明文件或目录，可重复')
    backend = digital.add_mutually_exclusive_group()
    backend.add_argument('--sim', type=Path, help='uCsim 0.9.12 路径，默认查 UCSIM_51 和 PATH')
    backend.add_argument('--replay', type=Path, help='从现有记录目录复判，无需模拟器')
    digital.add_argument('-o', '--output', type=Path, required=True, help='新的仿真记录目录')
    verify = add_command(sub, 'verify')
    verify.add_argument('project', type=Path)
    verify.add_argument('--manifest', type=Path, required=True)
    verify.add_argument('--out', type=Path, default=Path('build/verification'))
    verify.add_argument('--frames', action='store_true', help='另取四帧原生位图，须人工判读')
    native = add_command(sub, 'native')
    native.add_argument('project', type=Path)
    native.add_argument('--scenario', type=Path, required=True)
    native.add_argument('-o', '--output', type=Path, required=True)
    mode = native.add_mutually_exclusive_group()
    mode.add_argument('--replay', type=Path, help='复判原始帧，不启动桌面')
    mode.add_argument('--video', action='store_true', help='用 ffmpeg 录制本次 Proteus 窗口')


def execute(args, report, run):
    if args.command in ('check', 'render'):
        from .offline import consume
        return consume(args, report)
    from . import pipeline as p
    from .manifest import load_manifest
    source = args.manifest.resolve()
    if source.is_file():
        report['inputs']['manifest'] = digest(source)
    manifest = p.check(report, 'syntax', lambda: load_manifest(source))
    if getattr(args, 'syntax_only', False):
        return
    if manifest.get('schemaVersion') == 3:
        from . import multi
        return multi.execute(args, report, run)
    fw = None
    if 'mcu' not in manifest:
        report['checks']['firmware']['reason'] = '无 MCU，固件检查不适用'
    elif args.command != 'snapshot':
        fw = p.check(report, 'firmware', lambda: p.firmware(source, manifest))
        report['inputs']['firmware'] = digest(fw)
    from .stm32 import is_arm
    arm = is_arm(manifest)
    p.check(report, 'library', lambda: p.environment(report, args.command == 'compose',
                                                     with_firmware='arm' if arm else 'mcu' in manifest))
    from .circuit import build_circuit
    sch, origins = p.check(report, 'expand', lambda: build_circuit(manifest))
    elec = None
    if args.command == 'snapshot' or getattr(args, 'snapshots', False):
        from .snapshots import electrical
        elec = p.check(report, 'snapshot', lambda: electrical(manifest, sch, origins))
        report['designId'] = elec['designId']
    if args.command == 'snapshot':
        from .offline import export
        return export(args, report, sch, elec)
    model = p.resolved(manifest, sch, origins)
    if args.command == 'validate':
        return
    if args.command == 'verify':
        from .verify import verify
        verify(args.project.absolute(), fw, sch, run, report, frames=args.frames)
        return
    output = args.output.absolute()
    if output.suffix.lower() != '.pdsprj':
        raise ValueError('-o 需要指定 .pdsprj 文件')
    stage = run / 'stage'
    stage.mkdir()
    p.generate(stage, output, fw, sch, model, report, elec)
    p.check(report, 'publish', lambda: p.publish(stage, output, report, args.replace, sch))


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        args = parse_args(argv)
    except diagnostics.ArgumentError as exc:
        result = dict(command=str(argv[0]) if argv else 'prq', stage='arguments', error=str(exc))
        print(json.dumps(diagnostics.finish(result, 1, error_code='CLI.ARGUMENT'), ensure_ascii=False, indent=2))
        return 1
    report = diagnostics.new_report(args.command)
    tool = getattr(args, 'tool', None)
    if tool:
        report['checks'] = {}
    run = None
    output = None
    key = None
    try:
        if tool:
            path = getattr(args, 'output', None)
            if path:
                if path.suffix.lower() != '.json':
                    raise ValueError(f'请提供新的 JSON 文件路径 {path}')
                if path.exists() or path.is_symlink():
                    key = 'OUTPUT.EXISTS'
                    report.update(stage='publish', errorFile=str(path))
                    raise ValueError(f'输出已存在 {path}')
                if args.command == 'case':
                    tool.check_output(args)
                output = path
            if getattr(args, 'manifest', None) and (args.command in ('run', 'wave') or getattr(args, 'operation', None) == 'inject'):
                from . import multi
                multi.preflight(args, report)
            code = tool.execute(args, report) or 0
        elif args.command == 'native':
            from .health_session import desktop_session
            from .native import run as run_native
            with desktop_session(args, report):
                report = run_native(args)
            code = report['exitCode']
        elif args.command == 'simulate':
            from .simulation import simulate
            report = simulate(args)
            code = report['exitCode']
        else:
            if args.command in ('compose', 'verify'):
                root = args.out if args.command == 'verify' else args.output.parent / '.prq'
                run = root.absolute() / report['runId']
                run.mkdir(parents=True)
            if args.command == 'verify':
                from .health_session import desktop_session
                with desktop_session(args, report, run):
                    code = execute(args, report, run) or 0
            else:
                code = execute(args, report, run) or 0
    except Exception as exc:
        code = 1 if isinstance(exc, (ValueError, AssertionError, BadZipFile)) else 3 if isinstance(exc, EvidenceMissing) else 2
        if code == 3 and any(isinstance(c, dict) and c.get('status') == 'fail' for c in report['checks'].values()):
            code = 1
        if isinstance(exc, FileNotFoundError):
            key = 'FILE.MISSING'
        if isinstance(exc, FileExistsError):
            key = 'OUTPUT.EXISTS'
        report['error'] = str(exc) or type(exc).__name__
        if getattr(exc, 'filename', None):
            report['errorFile'] = str(exc.filename)
    target = report.get('errorFile') or next((str(v) for k, v in vars(args).items()
                                             if k not in ('out', 'output') and isinstance(v, Path)), None)
    if run and run.is_dir() and (args.command != 'compose' or code):
        report['reportPath'] = str(run / f'{args.command}.report.json')
    # Commands that publish an atomic receipt already finalized this exact object.
    if report.get('protocolVersion') != 1 or report.get('exitCode') != code or key:
        diagnostics.finish(report, code, target=target, error_code=key)
    else:
        diagnostics.normalize_diagnostics(report)
    if run and run.is_dir():
        if args.command == 'compose' and not code:
            shutil.rmtree(run, ignore_errors=True)
        else:
            try:
                dump(Path(report['reportPath']), report)
            except OSError as exc:
                report['reportError'] = str(exc)
                code = 2
                diagnostics.finish(report, code, error_code='OUTPUT.WRITE')
    if (args.command in ('probe', 'wave', 'run', 'analog', 'edit', 'watch') or getattr(args, 'operation', None) == 'inject') and 'reportPath' in report:
        output = Path(report['reportPath'])
    if output:
        try:
            diagnostics.write_new(output, report)
        except OSError as exc:
            code = 2
            report.update(stage='publish', reportError=str(exc))
            diagnostics.finish(report, code, target=str(output), error_code='OUTPUT.WRITE')
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return code
