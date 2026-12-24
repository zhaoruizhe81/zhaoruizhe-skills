from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil

from . import pipeline as p
from .manifest import load_manifest


def parse_args(argv):
    parser = argparse.ArgumentParser(prog='prq', description='Proteus 8.17 清单、电路与数字仿真工具')
    sub = parser.add_subparsers(dest='command', required=True)
    validate = sub.add_parser('validate', help='校验清单，默认检查 HEX 和本机库')
    validate.add_argument('manifest', type=Path)
    validate.add_argument('--syntax-only', action='store_true', help='只检查 JSON 和静态约束')
    compose = sub.add_parser('compose', help='生成并严格回读工程')
    compose.add_argument('manifest', type=Path)
    compose.add_argument('-o', '--output', type=Path, required=True)
    compose.add_argument('--replace', action='store_true', help='更新本工具发布且未经修改的工程')
    compose.add_argument('--snapshots', action='store_true', help='同时发布电气和布线场景快照')
    snapshot = sub.add_parser('snapshot', help='从本机器件库导出快照，无需 HEX、模板、桌面')
    snapshot.add_argument('manifest', type=Path)
    snapshot.add_argument('-o', '--output', type=Path, required=True, help='新的快照目录')
    snapshot.add_argument('--electrical-only', action='store_true', help='仅导出电气数据，跳过布线')
    check = sub.add_parser('check', help='无库离线 ERC，默认将诊断写入标准输出')
    check.add_argument('snapshot', type=Path, help='*.electrical.json')
    check.add_argument('-o', '--output', type=Path, help='新的 *.erc.json')
    check.add_argument('--waivers', type=Path, help='带理由的豁免列表 JSON')
    render = sub.add_parser('render', help='从布线场景生成静态 SVG')
    render.add_argument('snapshot', type=Path, help='*.scene.json')
    render.add_argument('-o', '--output', type=Path, required=True, help='新的 .svg 文件')
    render.add_argument('--erc', type=Path, help='叠加同版离线 ERC 诊断')
    for command in (check, render):
        command.add_argument('--manifest', type=Path, help='额外核对当前清单，拒绝过期快照')
    digital = sub.add_parser('simulate', help='离线执行 8051 或 STM32F103C8 场景，或复判轨迹')
    digital.add_argument('manifest', type=Path)
    digital.add_argument('--scenario', type=Path, required=True, help='输入和断言 JSON')
    digital.add_argument('--hex', '--firmware', type=Path, help='指定 HEX，STM32 也接受 ELF 和 AXF')
    digital.add_argument('--electrical', type=Path, help='复核同版电气快照中的物理接线')
    backend = digital.add_mutually_exclusive_group()
    backend.add_argument('--sim', type=Path, help='uCsim 0.9.12 路径，默认查 UCSIM_51 和 PATH')
    backend.add_argument('--replay', type=Path, help='从现有记录目录复判，无需模拟器')
    digital.add_argument('-o', '--output', type=Path, required=True, help='新的仿真记录目录')
    verify = sub.add_parser('verify', help='在独立目录用 Proteus 核对已发布的工程和固件')
    verify.add_argument('project', type=Path)
    verify.add_argument('--manifest', type=Path, required=True)
    verify.add_argument('--out', type=Path, default=Path('build/verification'))
    verify.add_argument('--frames', action='store_true', help='另取四帧原生位图，须人工判读')
    return parser.parse_args(argv)


def execute(args, report, run):
    if args.command in ('check', 'render'):
        from .offline import consume
        return consume(args, report)
    source = args.manifest.resolve()
    if source.is_file():
        report['inputs']['manifest'] = p.digest(source)
    manifest = p.check(report, 'syntax', lambda: load_manifest(source))
    if getattr(args, 'syntax_only', False):
        return
    fw = None
    if 'mcu' not in manifest:
        report['checks']['firmware']['reason'] = '无 MCU，固件检查不适用'
    elif args.command != 'snapshot':
        fw = p.check(report, 'firmware', lambda: p.firmware(source, manifest))
        report['inputs']['firmware'] = p.digest(fw)
    arm = manifest.get('mcu', {}).get('device') in ('STM32F103C8', 'BLUEPILL')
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
    args = parse_args(argv)
    report = p.new_report(args.command)
    run = None
    try:
        if args.command == 'simulate':
            from .simulation import simulate
            report = simulate(args)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return report['exitCode']
        if args.command in ('compose', 'verify'):
            root = args.out if args.command == 'verify' else args.output.parent / '.prq'
            run = root.absolute() / report['runId']
            run.mkdir(parents=True)
        code = execute(args, report, run) or 0
    except Exception as exc:
        code = 1 if isinstance(exc, (ValueError, AssertionError)) else 3 if isinstance(exc, p.EvidenceMissing) else 2
        if code == 3 and any(c['status'] == 'fail' for c in report['checks'].values()):
            code = 1
        report['error'] = str(exc) or type(exc).__name__
    report['exitCode'] = code
    if run and run.is_dir():
        if args.command == 'compose' and not code:
            shutil.rmtree(run, ignore_errors=True)
        else:
            file = run / f'{args.command}.report.json'
            report['reportPath'] = str(file)
            try:
                p.dump(file, report)
            except OSError as exc:
                report['reportError'] = str(exc)
                code = report['exitCode'] = 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return code
