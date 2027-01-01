"""Review a native instrument capture or undo a single verified injection batch."""

from pathlib import Path

from .command_registry import add_command, desktop_arg
from .evidence_io import digest
from .validation import read_json, require
from . import diagnostics, injection_review, injection
from .project_io import copy_files, firmware_sources, member_receipt, read_project, verify_firmware
from .project_transaction import staged_project


def register(sub):
    root = add_command(sub, 'meters')
    modes = root.add_subparsers(dest='operation', required=True)
    read = modes.add_parser('read', help='依据原始 PAUSED 状态、位图和 SDF 复判读数')
    read.add_argument('--capture', type=Path, required=True)
    read.add_argument('--calibration', type=Path, help='额外的仪表位图标定')
    read.add_argument('-o', '--output', type=Path)
    remove = modes.add_parser('remove', help='核实新增记录，另存恢复后的工程与固件')
    remove.add_argument('-o', '--out', type=Path, required=True)
    for mode in (read, remove):
        mode.add_argument('project', type=Path, help='接表副本')
        mode.add_argument('--base', type=Path, required=True, help='该次注入的未改动原件')
        mode.add_argument('--plan', type=Path, required=True, help='该次注入的清单')
        mode.add_argument('--receipt', type=Path, help='缺省读取副本旁的 instrument.report.json')
    capture = modes.add_parser('capture', help='用软件逻辑分析仪复判已有数字波形，按触发点取窗')
    capture.add_argument('capture', type=Path, help='wave 目录、单组 PRQ1 .raw 或 .vcd')
    capture.add_argument('--plan', type=Path, required=True, help='总线、触发窗、软件缓存和 I²C 设置')
    capture.add_argument('--pins', nargs='+', help='仅单组 .raw 按 A–D 顺序命名')
    capture.add_argument('-o', '--output', type=Path, help='新的 JSON 报告')
    panel = modes.add_parser('panel', help='原生逻辑分析仪多轮捕获或复判')
    panel.add_argument('project', type=Path, help='带单台分析仪的独立工程')
    panel.add_argument('--plan', required=True, type=Path, help='面板通道、总线与取数计划')
    mode = panel.add_mutually_exclusive_group(required=True)
    mode.add_argument('--replay', type=Path, help='已有 panel.json 所在目录')
    mode.add_argument('--out', type=Path, help='Windows 实采新目录')
    panel.add_argument('-o', '--output', type=Path, help='新的 JSON 报告')
    desktop_arg(panel)


def bind(project, base, plan, receipt):
    """Reproduce the exact wire edits first, including any split series connection."""
    from .injection_binary import inject

    doc = read_json(receipt)
    require(isinstance(doc, dict) and type(doc.get('protocolVersion')) is int and doc['protocolVersion'] == 1
            and doc.get('command') == 'instrument' and doc.get('operation') == 'inject'
            and type(doc.get('exitCode')) is int and doc['exitCode'] == 0 and doc.get('status') == 'pass'
            and isinstance(doc.get('checks'), dict) and doc['checks'].get('readback') == 'pass',
            '需要成功注入的版本 1 回执')
    result = doc.get('result')
    require(isinstance(result, dict) and result.get('mode') == 'inject' and result.get('status') == 'pass'
            and result.get('originalsUnchanged') is True and result.get('sourceSha256') == digest(base)
            and result.get('planSha256') == digest(plan) and result.get('projectSha256') == digest(project),
            '工程、原件或清单与注入回执不符')
    inputs = doc.get('inputs')
    require(isinstance(inputs, dict) and inputs.get('project') == result['sourceSha256']
            and inputs.get('plan') == result['planSha256'], '回执输入摘要冲突')
    before, original = read_project(base, result['sourceSha256'])
    after, modified = read_project(project, result['projectSha256'])
    planner = injection_review.plan
    if 'meterReference' in result:
        from .meters_reference import REFERENCE, planner
        require(result['meterReference'] == REFERENCE, '未知的仪表对照模式')
    description, positions, records = planner(plan, before)
    expected = inject(original, list(description.instruments), injection._router(before, positions, records))
    require(list(modified) == list(original) and modified == expected, '接表副本存在额外变更')
    members = member_receipt(original, modified)
    require(members == result.get('members') and before['counts'] == result.get('before') and
            after['counts'] == result.get('after') and after['firmware'] == result.get('firmware'),
            '成员、固件或器件计数与回执不符')
    comparison = injection_review.readback(before, after, description, positions, records)
    require(records == result.get('instruments') and comparison == result.get('comparison'),
            '新增仪表的实例、接线或属性与回执不符')
    return before, after, description, records


def restore(project, base, before, out):
    """Recover original geometry, UID gaps and wire styles, not only logical connectivity."""
    with staged_project(out) as staged:
        copy = staged / base.name
        copy_files({base: before['source']['sha256'], **firmware_sources(base, before['firmware'])}, staged)
        restored, _ = read_project(copy)
        require(restored['source']['sha256'] == before['source']['sha256'] == digest(base) and
                all(restored[k] == before[k] for k in ('components', 'terminals', 'generators', 'nets',
                                                       'power', 'firmware', 'wires')),
                '撤表副本与原工程不一致')
        verify_firmware(base, before['firmware'])
    return {'mode': 'restoreBatch', 'project': str(out / base.name), 'projectSha256': restored['source']['sha256'],
            'measuredSha256': digest(project), 'counts': restored['counts'], 'byteIdentical': True}


def execute(args, report):
    report.update(operation=args.operation, stage='binding')
    if args.operation == 'capture':
        from .logic_analyzer import execute as capture
        return capture(args, report)
    if args.operation == 'panel':
        from .meters_panel import execute as panel
        return panel(args, report)
    receipt = args.receipt or args.project.with_name('instrument.report.json')
    sources = {'project': args.project, 'base': args.base, 'plan': args.plan, 'receipt': receipt}
    for name in ('capture', 'calibration'):
        if getattr(args, name, None):
            sources[name] = getattr(args, name)
    report['inputs'] = {k: digest(p) for k, p in sources.items()}
    checks = report['checks']
    checks.update(readback='untested', nativeSdf='untested', execution='untested')
    before, after, plan, records = bind(args.project, args.base, args.plan, receipt)
    checks['readback'] = 'pass'
    code = 0
    if args.operation == 'remove':
        report['stage'] = 'restore'
        result = restore(args.project, args.base, before, args.out)
        result['removed'] = [r['sdfRef'] for r in records]
        checks['restored'] = 'pass'
    else:
        from .meters_pixels import review
        report['stage'] = 'replay'
        checks.update(sdfComparison='untested', reading='untested', calibrated='untested')
        result = review(args.project, receipt, after, plan, records, args.capture, args.calibration)
        checks['sdfComparison'] = 'pass'
        checks['reading'] = result['status']
        if 'sameWindow' in result:
            checks['calibrated'] = result['sameWindow']['status']
        if result['status'] == 'untested':
            report['gaps'] = result['gaps']
            code = 3
    require(all(digest(p) == report['inputs'][k] for k, p in sources.items()), '操作期间输入摘要变化')
    report.update(result=result, stage='complete' if not code else 'replay')
    if args.operation == 'remove':
        target = args.out / 'meters.report.json'
        report['reportPath'] = str(target)
        diagnostics.write_new(target, diagnostics.finish(report, code))
    return code
