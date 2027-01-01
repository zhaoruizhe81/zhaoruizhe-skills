"""在完整回读的单张根图副本上增加仪表，独立核对接线、属性和可选原生网表。"""

import os

from .evidence_io import digest
from .validation import require
from .project_io import copy_firmware, member_receipt, read_project, verify_firmware, write_archive
from .project_transaction import staged_project
from .injection_review import (
    bind as _bind,  # noqa: F401 - legacy injection planners
    plan as _plan, compare_sdf as _compare_sdf, readback as _readback,
    _check_base as _check_base, _stable as _stable, _new_terminals as _new_terminals,
    _network as _network, _meter_baseline as _meter_baseline, _sdf_projection as _sdf_projection,
)


_read = read_project
_copy_firmware = copy_firmware


def _router(before, positions, records):
    from .injection_route import make_router
    router = make_router(before, positions)
    cuts = {r['ref']: r['seriesCut'] for r in records if 'seriesCut' in r}
    if not cuts:
        return router

    def route(objects, inst, device, uid):
        if inst.kind == 'dcAmmeter':
            cut = cuts[inst.ref]
            ptr = cut['wireOffset']
            wires = [o for o in objects if o.offset == ptr and o.points]
            ends = [pin for o in objects for pin, link in zip(o.pins, o.pointers) if link == ptr]
            require(len(wires) == 1 and len(ends) == 2 and set(ends) == set(inst.pins.values()),
                    f'{inst.ref} 串入点的实际导线端点不符')
            objects.remove(wires[0])
            for obj in objects:
                if ptr in obj.pointers:
                    obj.pointers = tuple(0 if link == ptr else link for link in obj.pointers)
        router(objects, inst, device, uid)

    return route


def _review(report, project, plan, after, exe, sdf):
    result = report['result']
    if exe is not None:
        from .desktop import Desktop
        report['stage'] = 'export'
        sdf = project.with_suffix('.SDF')
        desktop = Desktop(exe)
        with desktop.open(project) as (hwnd, pid):
            result['verificationPid'] = pid
            desktop.export(hwnd, pid, sdf)
    report['stage'] = 'compare'
    result.update(sdf=str(sdf), sdfSha256=digest(sdf), sdfSource='reopen' if exe is not None else 'supplied')
    _compare_sdf(sdf, project.name, after, plan)
    require(digest(sdf) == result['sdfSha256'], '比对期间 SDF 摘要变化')
    require(digest(project) == result['projectSha256'], '导出或比对期间工程副本摘要变化')
    verify_firmware(project, after['firmware'])


def _prepare(args, report, sources, planner):
    from .injection_binary import inject

    source, out = args.project.absolute(), args.out.absolute()
    checks = report['checks']
    checks.update(readback='untested', firmwareCopy='untested', sdfComparison='untested', nativeSdf='untested',
                  execution='untested')
    report['stage'] = 'input'
    require(source.suffix.lower() == '.pdsprj', '需要 .pdsprj 工程文件')
    require(not os.path.lexists(out), f'请指定全新输出目录 {out}')
    inputs = report['inputs']
    before, original = read_project(source, inputs['project'])
    report['stage'] = 'plan'
    plan, positions, records = planner(args.plan, before)
    report['stage'] = 'inject'
    modified = inject(original.copy(), list(plan.instruments), _router(before, positions, records))
    members = member_receipt(original, modified)
    changed = {name for name, item in members.items() if item['changed']}
    require(changed == {'ROOT.DSN', 'ROOT.CDB'}, f'注入后 ZIP 成员变化异常 {sorted(changed)}')

    def originals_unchanged():
        for name, signature in copied.items():
            path = source.parent / name
            if path.is_symlink() or not path.is_file() or digest(path) != signature:
                return False
        return all(path.is_file() and digest(path) == inputs[key] for key, path in sources.items())

    project = out / source.name
    report['stage'] = 'readback'
    with staged_project(out) as stage:
        copy = stage / project.name
        write_archive(source, copy, modified)
        try:
            copied = copy_firmware(source, stage, before['firmware'])
        except ValueError:
            checks['firmwareCopy'] = 'fail'
            raise
        try:
            after, saved = read_project(copy)
            require(list(saved) == list(original) and saved == modified, '副本 ZIP 成员或内容不符')
            comparison = _readback(before, after, plan, positions, records)
        except ValueError:
            checks['readback'] = 'fail'
            raise
        require(originals_unchanged(), '注入期间输入或原固件摘要变化')
        report['stage'] = 'publish'

    after['source']['path'] = str(project)
    report['reportPath'] = str(out / (report['command'] + '.report.json'))
    checks['readback'] = 'pass'
    warnings = [f'{item["ref"]} 未复制固件 {item["program"]!r}（{item["status"]}）'
                for item in before['firmware'] if item['status'] != 'present']
    if copied and not warnings:
        checks['firmwareCopy'] = 'pass'
    report['result'] = dict(
        mode='inject', project=str(project), projectSha256=after['source']['sha256'], source=str(source),
        sourceSha256=inputs['project'], planSha256=inputs['plan'], originalsUnchanged=True, firmware=after['firmware'],
        warnings=warnings, instruments=records, comparison=comparison, before=before['counts'], after=after['counts'],
        sdfStatus='untested', sdfBound=False, members=members)
    return project, plan, after, originals_unchanged


def execute(args, report, sources, exe):
    project, plan, after, originals_unchanged = _prepare(args, report, sources, _plan)
    result, checks = report['result'], report['checks']
    if exe is not None or args.sdf is not None:
        try:
            _review(report, project, plan, after, exe, args.sdf)
        except ValueError:
            result['status'] = 'fail'
            if report['stage'] == 'compare':
                checks['sdfComparison'] = 'fail'
            if exe is not None:
                result['sdfStatus'] = checks['nativeSdf'] = 'fail'
            raise
        finally:
            result['originalsUnchanged'] = originals_unchanged()
        require(result['originalsUnchanged'], '导出或比对期间输入或原固件摘要变化')
        checks['sdfComparison'] = 'pass'
        if exe is not None:
            result['sdfBound'] = True
            result['sdfStatus'] = checks['nativeSdf'] = 'pass'
    result['status'] = 'pass'
    return 0
