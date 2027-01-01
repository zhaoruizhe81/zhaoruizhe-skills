"""只读查询、语义差异与基于源摘要的单根图副本编辑。"""

from pathlib import Path
import json
import os
import re
import xml.etree.ElementTree as ET

from .command_registry import add_command
from .evidence_io import EvidenceMissing, digest
from .validation import keys, read_json, require
from . import inspection
from .edit_compare import component, diff, query, summary
from .project_io import copy_files, member_receipt, read_project, validate_firmware, write_archive
from .project_transaction import staged_project


_firmware = validate_firmware


def register(sub):
    lookup = add_command(sub, 'query')
    compare = add_command(sub, 'diff')
    edit = add_command(sub, 'edit')
    for cmd in (lookup, compare, edit):
        cmd.add_argument('project', type=Path)
    for cmd in (lookup, compare):
        cmd.add_argument('-o', '--output', type=Path, help='新的 JSON 报告')
    select = lookup.add_mutually_exclusive_group()
    for flag in ('ref', 'pin', 'net'):
        select.add_argument('--' + flag)
    compare.add_argument('other', type=Path)
    edit.add_argument('-o', '--output', '--out', dest='out', type=Path, required=True, help='新的输出目录')
    edit.add_argument('--sha256', help='源工程 SHA-256，使用 --set 时必填')
    action = edit.add_mutually_exclusive_group(required=True)
    action.add_argument('--set', nargs=3, metavar=('REF.FIELD', 'OLD', 'NEW'))
    action.add_argument('--plan', type=Path, help='含 sourceSha256 与 operations 的 JSON')
    edit.add_argument('--firmware', type=Path, help='PROGRAM 新固件的显式来源，文件名须与新绑定一致')
    mode = edit.add_mutually_exclusive_group()
    mode.add_argument('--preview', action='store_true', help='只输出内存回读及预计差异')
    mode.add_argument('--verify', action='store_true', help='Windows 导 SDF、另存、关闭重开再导 SDF')
    mode.add_argument('--sdf', type=Path, help='只核对已有 SDF 与修改后工程')
    mode.add_argument('--replay', type=Path, help='复判一次 --verify 的原始输出目录')
    edit.add_argument('--pds', type=Path, help='Windows PDS.EXE')


def _read(path, report, key, *, full=False):
    require(path.suffix.lower() == '.pdsprj', f'需要 .pdsprj 工程 {path}')
    before = report['inputs'][key] = digest(path)
    files, members = inspection.read_archive(path, full=full)
    return inspection.inspect_members(path, files, members, expected=before), files


def _check(report, target, expected, actual):
    if expected != actual:
        reason = f'{target} 期望 {expected!r}，实际 {actual!r}'
        report['evaluation'] = dict(firstDifference=dict(signal=target, expected=expected, actual=actual, reason=reason))
        raise ValueError(reason)


def _plan(args, report):
    if args.plan:
        report['inputs']['plan'] = digest(args.plan)
        plan = read_json(args.plan)
        # 在把输入写入 steps 前验证，避免孤立代理项或 NaN 破坏错误回执。
        json.dumps(plan, ensure_ascii=False, allow_nan=False).encode('utf-8')
        keys(plan, {'sourceSha256', 'operations'}, set(), 'plan')
        require(args.sha256 is None, '--plan 已包含源摘要')
    else:
        target, old, new = args.set
        ref, _, field = target.rpartition('.')
        require(ref and field, '需要 REF.FIELD，例如 R1.VALUE')
        plan = dict(sourceSha256=args.sha256, operations=[dict(op='set', ref=ref, field=field, old=old, new=new)])
    expected, ops = plan['sourceSha256'], plan['operations']
    require(isinstance(expected, str) and re.fullmatch('[0-9a-fA-F]{64}', expected), '需要 --sha256 或 sourceSha256')
    _check(report, 'sourceSha256', expected.lower(), report['inputs']['project'])
    require(isinstance(ops, list) and 1 <= len(ops) <= 128, '需要 1–128 项 operations')
    return ops


def _preview(args, report, before, files, ops):
    from .edit_binary import Root, changes
    data = before
    result = report['result']
    steps = result['steps'] = []
    override = None
    for index, op in enumerate(ops):
        where = f'/operations/{index}'
        require(isinstance(op, dict) and isinstance(op.get('op'), str), f'{where} 需要 op')
        step = dict(index=index, operation=op)
        steps.append(step)
        root = Root(files)
        if op['op'] == 'set':
            keys(op, {'op', 'ref', 'field', 'old', 'new'}, set(), where)
            row = component(data, op['ref'])
            require(row['kind'] == 'component' and isinstance(op['field'], str) and isinstance(op['old'], str),
                    f'{where} 需要普通器件、属性名和旧值字符串')
            field = op['field'].upper()
            target = row['ref'] + '.' + field
            _check(report, target, op['old'], row['properties'].get(field))
            patch = changes(row, field, op['old'], op['new'])
            root.change(row, patch)
            affected = {p['net'] for p in row['pins']}
            step.update(target=target, nets=[n for n in data['nets'] if n['id'] in affected])
            if field == 'PROGRAM' and args.firmware:
                require(override is None, '--firmware 只对应一个 PROGRAM 修改')
                override = row['ref'], args.firmware.absolute()
        else:
            from .edit_route import apply
            expected_nets = apply(root, data, op, step)
        files = root.save()
        actual = inspection.inspect_members(args.project, files)
        require(actual['complete'], f"{where} 修改后回读不完整 {actual['omissions']}")
        if op['op'] == 'set':
            expected = [dict(ref=row['ref'], field=k, before=row['properties'][k], after=v) for k, v in sorted(patch.items())]
            delta = diff(data, actual)
            _check(report, target, expected, delta['properties'])
            require(not (delta['components'] or delta['geometry'] or delta['power'] or any(delta['nets'].values())
                         or any(delta['terminals'].values())), f'{where} 出现额外结构改动')
            require(all(field == 'PROGRAM' and f['key'] == row['ref'] for f in delta['firmware']),
                    f'{where} 出现额外固件绑定变化')
        else:
            from .edit_route import validate
            validate(data, actual, op, step, expected_nets)
        data = actual
    require(not args.firmware or override, '--firmware 只用于替换 PROGRAM')
    report['stage'] = 'firmware'
    firmware = validate_firmware(args.project, data, override)
    result['preview'] = diff(before, data)
    result['firmware'] = data['firmware']
    result['after'] = data['counts']
    return files, data, firmware


def _write(path, source, files, firmware):
    write_archive(source, path, files)
    copy_files(firmware, path.parent)


def _edit(args, report, before, original):
    from .backend_registry import desktop_path
    source, out = args.project, args.out
    checks = report['checks']
    checks.update(dict.fromkeys(('preview', 'firmware', 'readback', 'publish', 'nativeSave', 'nativeReopen',
                                 'sdfComparison', 'execution', 'input', 'capture', 'function'), 'untested'))
    result = report['result'] = dict(before=summary(before), sourceSha256=report['inputs']['project'],
                                   mode='preview' if args.preview else 'replay' if args.replay else 'edit')
    report['stage'] = 'plan'
    ops = _plan(args, report)
    if not before['complete']:
        if any(o['code'] in ('CDB', 'CDB_MISMATCH', 'CONNECTIVITY') for o in before['omissions']):
            raise ValueError(before['reason'])
        raise EvidenceMissing(before['reason'])
    names = before['source']['members']
    xml = ET.fromstring(original['PROJECT.XML'])
    if xml.get('ENCODING', '').lower() not in ('windows-936', 'windows-1252', 'utf-8'):
        raise EvidenceMissing('PROJECT.XML 未验证的工程编码')
    if any(name.upper().endswith(('.LYT', '.PCB')) for name in names) or xml.findall('VARIANTS/*'):
        raise EvidenceMissing('未支持 PCB 联动或装配变体写回')
    require(not args.pds or args.verify, '--pds 需搭配 --verify')
    exe = desktop_path(args.pds) if args.verify else None
    sources = {source: report['inputs']['project']}
    if args.plan:
        sources[args.plan] = report['inputs']['plan']
    if args.sdf:
        sources[args.sdf] = report['inputs']['sdf'] = digest(args.sdf)
    report['stage'] = 'firmware'
    sources.update(validate_firmware(source, before))
    report['stage'] = 'preview'
    modified, after, firmware = _preview(args, report, before, original, ops)
    for path, signature in firmware.items():
        _check(report, str(path), sources.setdefault(path, signature), signature)
    if firmware:
        checks['firmware'] = 'pass'
    result['members'] = member_receipt(original, modified)
    changed = [name for name, item in result['members'].items() if item['changed']]
    require(set(changed) <= {'ROOT.DSN', 'ROOT.CDB'}, f'变更成员异常 {changed}')
    result['changedMembers'] = changed
    checks['preview'] = 'pass'

    def unchanged():
        result['originalsUnchanged'] = False
        for path, signature in sources.items():
            require(not path.is_symlink(), f'输入为链接 {path}')
            _check(report, str(path), signature, digest(path))
        result['originalsUnchanged'] = True

    unchanged()
    if args.preview:
        report['stage'] = 'preview'
        return
    if args.replay:
        from .edit_native import replay
        replay(args.replay.absolute(), modified, after, report)
        unchanged()
        return
    report['stage'] = 'readback'
    project = out / source.name
    with staged_project(out, publish=[*(path.name for path in firmware), source.name]) as stage:
        staged = stage / source.name
        _write(staged, source, modified, firmware)
        observed, saved = read_project(staged)
        require(list(saved) == names and saved == modified, '工程副本成员或字节与预览不符')
        _check(report, 'firmware', after['firmware'], observed['firmware'])
        result['readback'] = diff(before, observed)
        _check(report, 'readback', result['preview'], result['readback'])
        checks['readback'] = 'pass'
        if args.sdf:
            from .edit_native import verify_sdf
            report['stage'] = 'sdfComparison'
            verify_sdf(args.sdf, staged.name, observed, report)
            checks['sdfComparison'] = 'pass'
        unchanged()
        report['stage'] = 'publish'
    result.update(project=str(project), projectSha256=observed['source']['sha256'])
    checks['publish'] = 'pass'
    report['published'] = [str(project), *(str(out / p.name) for p in firmware)]
    if args.verify:
        from .edit_native import verify
        try:
            verify(exe, project, observed, saved, report)
        finally:
            unchanged()
            _check(report, str(project), result['projectSha256'], digest(project))
            for src, signature in firmware.items():
                _check(report, src.name, signature, digest(out / src.name))
    report['stage'] = 'complete'


def execute(args, report):
    report['stage'] = 'input'
    args.project = args.project.absolute()
    if args.command == 'edit':
        args.out = args.out.absolute()
        require(not os.path.lexists(args.out), f'输出目录已存在 {args.out}')
        args.out.mkdir(parents=True, exist_ok=False)
        report['reportPath'] = str(args.out / 'edit.report.json')
    before, files = _read(args.project, report, 'project', full=args.command == 'edit')
    report['checks']['structure'] = 'pass' if before['complete'] else 'untested'
    report['stage'] = args.command
    if args.command == 'query':
        report['result'] = query(before, args)
    elif args.command == 'diff':
        after, _ = _read(args.other.absolute(), report, 'other')
        report['result'] = dict(before=summary(before), after=summary(after), **diff(before, after))
        _check(report, str(args.project), report['inputs']['project'], digest(args.project))
    else:
        try:
            return _edit(args, report, before, files)
        except ValueError:
            report['checks'][report['stage']] = 'fail'
            raise
    if not report['result']['complete']:
        report['checks']['structure'] = 'untested'
        report['reason'] = '单根图解析不完整，详见 omissions 或 unresolved'
        return 3
    return 0
