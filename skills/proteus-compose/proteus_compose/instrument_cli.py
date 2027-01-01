"""Place, study, and independently compare Proteus instruments."""
import os
from pathlib import Path

from .instruments import load_plan, verify_instrument_sdf
from .pipeline import digest


def desktop_arg(cmd):
    cmd.add_argument('--pds', type=Path, help='PDS.EXE，默认使用 PROTEUS_HOME/BIN/PDS.EXE')


def desktop_path(path):
    if os.name != 'nt':
        raise OSError('采集或重开工程需要 Windows 交互桌面')
    if path is None:
        if not os.getenv('PROTEUS_HOME'):
            raise OSError('需提供 --pds 或设置 PROTEUS_HOME')
        path = Path(os.environ['PROTEUS_HOME']) / 'BIN/PDS.EXE'
    if not path.is_file() or path.name.casefold() != 'pds.exe':
        raise OSError(f'未找到 PDS.EXE {path}')
    return path.resolve()


def register(sub):
    root = sub.add_parser('instrument', help='研究、生成原生仪表，复核保存后的完整网表')
    modes = root.add_subparsers(dest='operation', required=True)
    study = modes.add_parser('study', help='比较基准工程与已放置仪表的工程')
    study.add_argument('base', type=Path)
    study.add_argument('project', type=Path)
    study.add_argument('--sdf', type=Path)
    make = modes.add_parser('make', help='从已验证的基准生成新的仪表工程副本')
    make.add_argument('base', type=Path)
    make.add_argument('--mode', choices=['direct', 'template'], default='direct')
    make.add_argument('--firmware', type=Path)
    inject = modes.add_parser('inject', help='在完整回读的工程副本上按网络添加一台或多台仪表')
    inject.add_argument('project', type=Path, metavar='PROJECT')
    inject.add_argument('--manifest', type=Path, help='核对 v3 节点与工程绑定')
    evidence = inject.add_mutually_exclusive_group()
    evidence.add_argument('--verify', action='store_true', help='在 Windows 重开注入后的副本，导出并核对新 SDF')
    evidence.add_argument('--sdf', type=Path, metavar='EXISTING', help='只离线比对已导出的逻辑 SDF')
    desktop_arg(inject)
    apply = modes.add_parser('apply', help='在 Windows 副本上放置仪表或仅重开，导出新 SDF')
    apply.add_argument('project', type=Path)
    apply.add_argument('--profile', type=Path, help='已校准的桌面动作，省略时只做重开验证')
    apply.add_argument('--companion', type=Path, action='append', default=[])
    desktop_arg(apply)
    review = modes.add_parser('review', help='对照清单复判原生逻辑 SDF')
    review.add_argument('sdf', type=Path)
    review.add_argument('--design', required=True, help='导出时的工程文件名，含 .pdsprj')
    for cmd in (study, make, inject, apply, review):
        cmd.add_argument('--plan', type=Path, required=True, help='仪表与原始电路网络清单')
        if cmd in (study, review):
            cmd.add_argument('-o', '--output', type=Path, help='新的 JSON 报告')
        else:
            cmd.add_argument('-o', '--out', '--output', type=Path, required=True, help='新的工程目录')


def execute(args, report):
    op = args.operation
    report.update(operation=op, stage='plan')
    sources = {k: v for k in ('plan', 'base', 'project', 'sdf', 'firmware', 'profile')
               if (v := getattr(args, k, None)) is not None}
    report['inputs'] = {key: digest(path) for key, path in sources.items()}
    if op == 'inject':
        from .injection import execute as inject
        if args.pds is not None and not args.verify:
            raise ValueError('--pds 仅用于 --verify')
        return inject(args, report, sources, desktop_path(args.pds) if args.verify else None)
    plan = load_plan(args.plan)
    report['stage'] = op
    if op == 'apply':
        from .desktop import apply
        args.pds = desktop_path(args.pds)
        result = apply(args, plan, report['inputs']['plan'])
        result['mode'] = 'desktop' if args.profile else 'reopen'
        report['stage'] = result['stage']
    elif op == 'review':
        comparison = verify_instrument_sdf(args.sdf, plan, design=args.design)
        result = dict(comparison=comparison, status='pass' if comparison['matched'] else 'fail', mode='sdf')
        report['stage'] = 'compare'
    elif op == 'study':
        from .instrument_data import analyze_instrument_data
        result = analyze_instrument_data(args.base, args.project, args.plan, sdf=args.sdf)
    else:
        from .instrument_data import generate_instrument
        result = generate_instrument(args.base, args.plan, args.out, firmware=args.firmware, mode=args.mode)
    report['result'] = result
    if any(digest(path) != report['inputs'][key] for key, path in sources.items()):
        raise ValueError('操作过程中输入发生变化')
    report['checks']['nativeSdf'] = (result['status'] if op in ('apply', 'review') and result.get('comparison')
                                    else result['sdfStatus'] if op == 'study' else 'untested')
    return {'pass': 0, 'fail': 1, 'error': 2, 'untested': 3}[result['status']]
