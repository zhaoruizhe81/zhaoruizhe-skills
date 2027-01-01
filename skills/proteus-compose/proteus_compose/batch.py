"""Plan, isolate and compare parameter experiments using ordinary prq receipts."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from random import Random
from uuid import uuid4

from .command_registry import add_command
from .evidence_io import EvidenceMissing, digest, fingerprint
from .validation import read_json, require
from . import diagnostics
from .batch_plan import compare, expand, number, snapshot
from .batch_run import problem, run_trial, runtime


def register(sub):
    cmd = add_command(sub, 'batch')
    cmd.add_argument('plan', type=Path, help='批次 JSON，路径相对该文件')
    mode = cmd.add_mutually_exclusive_group(required=True)
    mode.add_argument('--preview', action='store_true', help='只读核对输入和预算')
    mode.add_argument('-o', '--out', '--output', type=Path, help='全新批次目录')
    cmd.add_argument('--resume', type=Path, help='复用旧目录中输入相同、证据完整的成功轮次')
    cmd.add_argument('--only', help='仅运行给定组名，基准组为 base')
    cmd.add_argument('--trial', type=int, help='仅运行第 N 轮，从 1 开始')


def _prepare(plan, rows, args, result):
    folder = args.plan.parent
    limits = plan['limits']
    repeat = plan.get('repeat', 1)
    require(args.trial is None or 1 <= args.trial <= repeat, '--trial 超出重复次数')
    require(args.only is None or any(args.only == row['id'] for row in rows), '--only 未找到试验组')
    engine = runtime(plan['command'])
    engine['backend'] = plan['backend']
    if plan['backend'] == 'desktop':
        from .backend_registry import desktop_path
        try:
            engine['desktopSha256'] = digest(desktop_path(None))
        except OSError:
            engine['desktopSha256'] = None
    result.update(engine=engine, factors=plan['factors'], groups=[], estimatedRawBytes=0,
                  workers=1 if plan['backend'] == 'desktop' else limits['workers'])
    jobs = []
    base = None
    for row in rows:
        name = row['id']
        if args.only and name not in ('base', args.only):
            continue
        group = dict(id=name, values=row['values'], expect=row['expect'], changes=[], edit=row.get('edit', False))
        result['groups'].append(group)
        current = None
        try:
            if name != 'base' and base is None:
                raise EvidenceMissing('基准输入未通过，暂停该组比较')
            current = snapshot(folder, row)
            group.update(inputs=current.inputs, projectVersion={k: current.sheet[k] for k in ('release', 'fileVersion')})
            if row.get('edit'):
                fields = current.fields.copy()
                for factor, value in row['values'].items():
                    for key in plan['factors'][factor]:
                        fields[key] = value
                candidate = replace(current, fields=fields)
            else:
                candidate = current
            changes, errors = compare(base or current, candidate, plan['factors'], row)
            group.update(changes=changes, comparison='planned' if row.get('edit') else 'readback')
            if errors:
                group.update(exitCode=1, firstDifference=errors[0], violations=errors)
            elif name == 'base':
                base = current
        except (OSError, ValueError, EvidenceMissing) as exc:
            group['exitCode'], group['firstDifference'] = problem(exc)
        if name != 'base' and base is None and args.only:
            baseline = result['groups'][0]
            group.update(exitCode=baseline['exitCode'], firstDifference=baseline['firstDifference'])
        if args.only and name != args.only:
            continue
        size = limits['rawBytesPerRun'] if plan['backend'] == 'desktop' else current.raw_bytes if current else 0
        group['estimatedRawBytesPerRun'] = size
        for index in ([args.trial] if args.trial else range(1, repeat + 1)):
            result['estimatedRawBytes'] += size
            seed = plan.get('seed', 0) + index - 1
            trial = dict(group, trial=index, seed=seed, runId=uuid4().hex, engine=engine,
                         directory=f'trial-{name}-{index:04d}', observations=[],
                         rerun=['batch', str(args.out / 'plan.json' if args.out else args.plan),
                                '--only', name, '--trial', str(index), '-o', 'NEW'])
            trial['key'] = fingerprint(dict(inputs=group.get('inputs'), baseline=base.inputs if base else None,
                                            id=name, trial=index, seed=seed, engine=engine, factors=plan['factors'],
                                            expected=row['expect'], changes=group['changes'], edit=group['edit'],
                                            timeoutSeconds=limits['timeoutSeconds'], rawBytesPerRun=size))
            jobs.append((row, current, trial))
    result['trialCount'] = len(jobs)
    require(result['estimatedRawBytes'] <= limits['maxRawBytes'],
            f"预计原始数据 {result['estimatedRawBytes']} 字节超过 maxRawBytes={limits['maxRawBytes']}")
    return jobs


def _pairs(trials):
    base = {t['trial']: t for t in trials if t['id'] == 'base' and not t['exitCode']}
    comparisons = []
    for trial in trials:
        ref = base.get(trial['trial'])
        if not ref or trial['id'] == 'base' or not trial['observations']:
            continue
        original = {o['signal']: o for o in ref['observations']}
        changes = []
        for item in trial['observations']:
            before = original.get(item['signal'])
            if not before or item['actual'] is None:
                continue
            if 'session' in before.get('alignment', {}):
                a, b = before['alignment'], item.get('alignment', {})
                if (a['session'], a['index']) != (b.get('session'), b.get('index')):
                    continue
            x, y = before['actual'], item['actual']
            change = dict(signal=item['signal'], before=x, after=y)
            if number(x) and number(y):
                change['delta'] = y - x
            if 'alignment' in before:
                change['alignment'] = [before['alignment'], item.get('alignment')]
            changes.append(change)
        first = next((c for c in changes if c['before'] != c['after']), None)
        comparisons.append(dict(id=trial['id'], trial=trial['trial'], metrics=changes, firstDifference=first))
    return comparisons


def _schedule(jobs, shuffle):
    blocks = {}
    for i, (_, _, trial) in enumerate(jobs):
        blocks.setdefault(trial['seed'], []).append(i)
    order = []
    for seed, indices in blocks.items():
        if shuffle:
            Random(seed).shuffle(indices)
        order.extend(indices)
    return order


def _reserve(args, report, data):
    if not args.out:
        return
    if isinstance(data, dict):
        rows = [data.get('baseline')]
        if isinstance(data.get('groups'), list):
            rows.extend(data['groups'])
        scan = data.get('scan')
        if isinstance(scan, dict) and isinstance(scan.get('points'), list):
            rows.extend(scan['points'])
        for row in rows:
            if isinstance(row, dict) and isinstance(row.get('replay'), str):
                require(not args.out.is_relative_to((args.plan.parent / row['replay']).resolve()),
                        '输出目录不可置于原始记录内')
    args.out.mkdir(parents=True)
    report['reportPath'] = str(args.out / 'batch.report.json')


def _run(args, report):
    report['stage'] = 'plan'
    args.plan = args.plan.resolve()
    require(not (args.preview and args.resume), '--preview 与 --resume 互斥')
    if args.resume:
        require(args.resume.is_dir() and not args.resume.is_symlink(), '--resume 需要旧批次目录')
        args.resume = args.resume.resolve()
    data = None
    try:
        report['inputs']['plan'] = digest(args.plan)
        data = read_json(args.plan)
    finally:
        _reserve(args, report, data)
    rows = expand(data)
    result = report['result'] = dict(preview=args.preview, plan=str(args.plan))
    jobs = _prepare(data, rows, args, result)
    order = _schedule(jobs, 'seed' in data)
    result['submissionOrder'] = [jobs[i][2]['directory'] for i in order]
    require(digest(args.plan) == report['inputs']['plan'], '预览期间批次清单变化')
    checks = report['checks']
    group_codes = {g.get('exitCode', 0) for g in result['groups']}
    checks['structure'] = 'fail' if 1 in group_codes else 'untested' if group_codes != {0} else 'pass'
    if args.preview:
        trials = [trial for _, _, trial in jobs]
    else:
        report['stage'] = 'batch'
        # Preserve a runnable plan even if the new output is elsewhere.
        for row in [data['baseline'], *data.get('groups', []), *data.get('scan', {}).get('points', [])]:
            for key in ('project', 'scenario', 'replay'):
                if key in row:
                    row[key] = str(args.plan.parent / row[key])
            if 'firmware' in row:
                row['firmware'] = {ref: str(args.plan.parent / path) for ref, path in row['firmware'].items()}
        diagnostics.write_new(args.out / 'plan.json', data)
        pool = ThreadPoolExecutor(max_workers=result['workers'])
        try:
            futures = {i: pool.submit(run_trial, data, *jobs[i], args.out, args.resume) for i in order}
            trials = result['trials'] = [futures[i].result() for i in range(len(jobs))]
        finally:
            pool.shutdown(cancel_futures=True)
        result['comparisons'] = _pairs(trials)
        for check in ('execution', 'capture', 'function'):
            statuses = [t.get('checks', {}).get(check) for t in trials]
            if all(s == 'pass' for s in statuses):
                checks[check] = 'pass'
            elif 'fail' in statuses:
                checks[check] = 'fail'
        result['counts'] = dict(passed=sum(t['exitCode'] == 0 for t in trials),
                                failed=sum(t['exitCode'] == 1 for t in trials),
                                errors=sum(t['exitCode'] == 2 for t in trials),
                                missing=sum(t['exitCode'] == 3 for t in trials),
                                reused=sum('reusedFrom' in t for t in trials))
    codes = {t.get('exitCode', 0) for t in trials}
    code = next((c for c in (1, 2, 3) if c in codes), 0)
    if code:
        first = next(t for t in trials if t.get('exitCode'))
        diff = dict(first['firstDifference'], group=first['id'], trial=first['trial'])
        if not args.preview:
            diff['evidence'] = first['directory'] + '/trial.json'
        result['firstDifference'] = diff
        report.update(error=diff['reason'], evaluation=dict(firstDifference=diff))
    else:
        report['stage'] = 'preview' if args.preview else 'complete'
    if not args.preview:
        checks['comparison'] = ('pass', 'fail', 'untested', 'untested')[code]
    return code


def execute(args, report):
    report['checks'].update(structure='untested', execution='untested', capture='untested', function='untested')
    if args.out:
        require(not args.out.is_symlink() and not args.out.exists(), f'请指定全新输出目录 {args.out}')
        args.out = args.out.resolve()
        if args.resume:
            require(not args.out.is_relative_to(args.resume.resolve()), '新目录不可置于旧批次内')
    try:
        code = _run(args, report)
    except (OSError, ValueError, EvidenceMissing) as exc:
        code, diff = problem(exc)
        report['error'] = diff['reason']
    diagnostics.finish(report, code, target=str(args.plan))
    if 'reportPath' in report:
        diagnostics.write_new(Path(report['reportPath']), report)
    return code
