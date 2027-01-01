"""CLI for root-sheet geometry, local routing and copy comparison."""

from pathlib import Path

from .command_registry import add_command
from .evidence_io import digest
from .validation import read_snapshot_json
from . import snapshots


def register(sub):
    parser = add_command(sub, 'placement')
    commands = parser.add_subparsers(dest='operation', required=True)
    check = commands.add_parser('check', help='检查工程或场景快照，预检待插入器件')
    compare = commands.add_parser('compare', help='分别比较两份工程的电气连接与可读性')
    route = commands.add_parser('route', help='局部重布，计划可用 auto 自动调整布局，默认仅预览')
    for command in (check, compare, route):
        command.add_argument('project', type=Path)
        command.add_argument('-o', '--output', type=Path, help='新的 JSON 报告')
    compare.add_argument('other', type=Path)
    for command in (check, route):
        command.add_argument('--plan', type=Path, required=command is route, help='布局约束 JSON')
    route.add_argument('--copy-dir', type=Path, help='将回读通过的独立工程和相邻固件发布到新目录')


def execute(args, report):
    from .placement_constraints import prepare
    from .placement_geometry import COORDINATES, metrics, scene_layout
    from .placement_project import compare, read_project, route, scope_for

    report['stage'] = 'input'
    inputs = report.setdefault('inputs', {})
    checks = report.setdefault('checks', {})
    checks.update(nativeReopen='untested', sdf='untested')
    result = report['result'] = dict(operation=args.operation, coordinates=COORDINATES)
    plan = {'schemaVersion': 1}
    if getattr(args, 'plan', None):
        inputs['plan'] = digest(args.plan)
        plan = read_snapshot_json(args.plan)
        if not isinstance(plan, dict) or digest(args.plan) != inputs['plan']:
            raise ValueError('布局约束格式错误或读取时发生变化')
    report['stage'] = 'readback'
    scene = args.operation == 'check' and args.project.suffix.lower() == '.json'
    if scene:
        inputs['project'] = digest(args.project)
        layout = scene_layout(snapshots.load(args.project, 'scene'))
        if inputs['project'] != digest(args.project):
            raise ValueError('场景快照读取时发生变化')
    else:
        project = read_project(args.project)
        inputs['project'] = project.data['source']['sha256']
        result['counts'] = project.data['counts']
        layout = project.layout
    if 'sourceSha256' in plan and plan['sourceSha256'] != inputs['project']:
        raise ValueError('sourceSha256 与原件不符')
    checks['readback'] = 'pass'
    result['before'] = metrics(layout)
    checks['sourceGeometry'] = result['before']['status']
    if args.operation == 'check':
        report['stage'] = 'constraints'
        if 'auto' in plan:
            raise ValueError('自动布局请用 placement route 预览')
        if scene and ('scope' in plan or plan.get('moves')):
            raise ValueError('移动和 WIRE 范围需要原始工程')
        if not scene and ('scope' in plan or plan.get('moves')):
            result['scope'] = scope_for(project, plan)
        excluded = result.get('scope', {}).get('wireOffsets', [])
        _, result['constraints'], _ = prepare(layout, plan, exclude=excluded)
        checks['constraints'] = result['constraints']['status']
        if 'fail' in (checks['constraints'], checks['sourceGeometry']):
            result['reason'] = '布局冲突，详见 constraints.conflicts 和 before 的几何证据'
            return 1
    elif args.operation == 'compare':
        other = read_project(args.other)
        inputs['other'] = other.data['source']['sha256']
        report['stage'] = 'compare'
        result['after'] = metrics(other.layout)
        result['comparison'] = comparison = compare(project, other)
        checks['copyGeometry'] = result['after']['status']
        checks['electrical'] = 'pass' if comparison['electrical']['electricalEqual'] else 'fail'
        checks['firmware'] = 'untested' if comparison['sameFirmware'] is None else (
            'pass' if comparison['sameFirmware'] else 'fail')
        if comparison['equivalent'] is not True:
            if comparison['equivalent'] is False:
                result['reason'] = '器件、属性、供电、引脚分区或固件变化，详见 comparison.electrical'
                return 1
            result['reason'] = '缺少可核对的固件摘要'
            return 3
    else:
        report['stage'] = 'route'
        if 'auto' in plan:
            checks.update(optimization='untested', firmware='untested', electrical='untested')
        if args.copy_dir and args.output and args.output.resolve().is_relative_to(args.copy_dir.resolve()):
            raise ValueError('JSON 报告请放在副本目录之外')
        try:
            route(project, plan, result, args.copy_dir)
        finally:
            if 'constraints' in result:
                checks['constraints'] = result['constraints']['status']
            if 'blocked' in result:
                checks['route'] = 'fail'
            if 'optimization' in result:
                checks['optimization'] = result['optimization']['status']
            if 'auto' in plan and 'comparison' in result:
                comparison = result['comparison']
                if comparison['sameFirmware'] is not None:
                    checks['firmware'] = 'pass' if comparison['sameFirmware'] else 'fail'
                checks['electrical'] = 'pass' if comparison['electrical']['electricalEqual'] else 'fail'
        checks.update(route='pass', electrical='pass', scope='pass', copyGeometry=result['after']['status'])
        if args.copy_dir:
            checks['publish'] = 'pass'
    report['stage'] = 'complete'
    return 0
