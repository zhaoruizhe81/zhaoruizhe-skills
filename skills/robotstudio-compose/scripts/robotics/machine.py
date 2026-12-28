"""Build, run, select and independently reconstruct v3 projects."""

import json
import zipfile
from pathlib import Path

from planning import load, require

from . import assembly_audit, behaviors, certification, controller
from .project import contents, encode, file_digest, pack, put, sha


def resolve(raw, root):
    exports, files = behaviors.registry(raw.get('modules', []), root)
    a, p = controller.prepare(raw, exports)
    p['modules'] = {k: sha(v) for k, v in files.items()}
    return a, p, files


def _scenarios(a, p, backend, block):
    if 'native_choice' not in p:
        return [review_trace(a, p, controller.execute(a, p, block), backend)]
    return [review_trace(a, p, tr, backend) for tr in controller.choice_arms(a, p, block)]


def simulate(a, p, backend, block=None):
    trials = _scenarios(a, p, backend, block)
    if len(trials) == 1:
        return trials[0]
    # Keep both complete observations. A failed arm blocks delivery even if the initial input is low.
    result, data = trials[0]
    branches = {}
    for label, (verdict, files) in zip(('low', 'high'), trials):
        branches[label] = {k: verdict[k] for k in ('ok', 'frames', 'duration', 'first_unmet')}
        for name in ('trace.json', 'verdict.json', 'mujoco.json'):
            if name in files:
                data[f'{label}/{name}'] = files[name]
    failure = next((k for k, v in branches.items() if not v['ok']), None)
    summary = dict(result, branches=branches, ok=failure is None)
    if failure:
        summary.update(first_unmet=branches[failure]['first_unmet'], failed_branch=failure)
    data['verdict.json'] = summary
    return summary, data


def review_trace(a, p, trace, backend):
    """Share contact and control verdict priority between simulation and native staging."""
    from . import assembly_mj

    require(backend in ('kinematic', 'mujoco'), '未知机构仿真后端')
    xml = assembly_mj.xml(a, p['obstacles'])
    result = assembly_audit.inspect(a, p, trace)
    data = {'resolved.json': p, 'model.xml': xml.encode(), 'trace.json': trace, 'verdict.json': result}
    if backend == 'mujoco':
        physics = assembly_mj.evaluate(a, p['obstacles'], trace, xml)
        data['mujoco.json'] = physics
        if not physics['ok']:
            if trace.get('first_unmet'):
                result['controller_failure'] = trace['first_unmet']
            result.update(ok=False, first_unmet=physics['first_unmet'])
    result.update(backend=backend, verified_contacts='mujoco.json' in data)
    if backend == 'kinematic':
        result['pending'] = ['未复核形体接触，交付前须用 mujoco 运行和复验']
    return result, data


def build(raw, source, root, backend, block=None):
    a, p, files = resolve(raw, root)
    result, objects = simulate(a, p, backend, block)
    payload = {k: v if isinstance(v, bytes) else encode(v) for k, v in objects.items()}
    payload['plan.json'] = source
    for path, blob in files.items():
        require(
            path.lower() not in {f.lower() for f in (*payload, 'run.json', 'project.zip')},
            f'能力包路径与工程文件冲突 {path}',
        )
        payload[path] = blob
    manifest = dict(
        version=3,
        plan=sha(source),
        backend=backend,
        files={k: sha(v) for k, v in payload.items()},
        ok=result['ok'],
        status=('delivered' if result['verified_contacts'] else 'preview') if result['ok'] else 'failed',
    )
    return result, payload, manifest


def audit(raw, source, root, path, backend=None):
    def check(z):
        require(
            z.namelist().count('run.json') == 1 and z.getinfo('run.json').file_size <= 1024**2,
            '缺少有效 run.json',
        )
        return json.loads(z.read('run.json'))

    if path.is_dir():
        manifest = load(path / 'run.json')
        require(contents(path) == manifest.get('files'), '工程内容或清单已变化')
        archive = path / 'project.zip'
    else:
        archive = path
        with zipfile.ZipFile(archive) as z:
            manifest = check(z)
    mode = manifest['backend']
    require(mode in ('kinematic', 'mujoco') and backend in (None, mode), '工程后端不符')
    result, payload, expected = build(raw, source, root, mode)
    payload['run.json'] = encode(expected)
    require(manifest == expected, '复验清单、版本或输入不符')
    if path.is_dir():
        for key, blob in payload.items():
            require((path / key).read_bytes() == blob, f'重放证据不符 {key}')
    if result['ok']:
        require(not archive.is_symlink(), '归档不能为符号链接')
        with zipfile.ZipFile(archive) as z:
            require(sorted(z.namelist()) == sorted(payload), '归档缺失文件、重复或含额外文件')
            for key, blob in payload.items():
                require(
                    z.getinfo(key).file_size == len(blob) and z.read(key) == blob,
                    f'原始规划重放与归档不符 {key}',
                )
    else:
        require(path.is_dir() and not archive.exists(), '失败运行出现交付包')
    return dict(
        result, status=manifest['status'], delivered=manifest['status'] == 'delivered', reproduced=True
    )


def run(raw, source, root, out, backend):
    require(json.loads(source.decode('utf-8-sig')) == raw, '规划已变化')
    result, payload, manifest = build(raw, source, root, backend)
    out.mkdir(parents=True, exist_ok=False)
    for key, data in payload.items():
        (out / key).parent.mkdir(parents=True, exist_ok=True)
        put(out / key, data)
    require(contents(out) == manifest['files'], '生成期间工程内容改变')
    if result['ok']:
        digest = pack(out, manifest)
        result = dict(result, sha256=digest, package=str(out / 'project.zip'))
    try:
        put(out / 'run.json', manifest)
    except Exception:
        if result['ok']:
            (out / 'project.zip').unlink(missing_ok=True)
        raise
    return dict(
        result,
        status=manifest['status'],
        delivered=manifest['status'] == 'delivered',
        plan=manifest['plan'],
    )


def certify(raw, source, root, out, backend, blocks):
    """Run failure injections against exported behavior contracts, not just top-level task success."""
    exports, files = behaviors.registry(raw.get('modules', []), root)
    a, p = controller.prepare(raw, exports)
    require(exports, '需要声明可复用的控制模块')
    p['program'] = certification.instrument(p['program'])
    require(
        0 < len(blocks) <= 16 and len(set(blocks)) == len(blocks) and set(blocks) <= set(p['signals']),
        '指定 1~16 个不同的已声明信号',
    )
    out.mkdir(parents=True, exist_ok=False)
    put(out / 'plan.json', source)
    for path, data in files.items():
        (out / path).parent.mkdir(exist_ok=True, parents=True)
        put(out / path, data)

    def trial(tag, block):
        runs = _scenarios(a, p, backend, block)
        for i, (_, objects) in enumerate(runs):
            folder = out / tag if len(runs) == 1 else out / tag / ('low', 'high')[i]
            folder.mkdir(parents=True)
            for key in ('verdict.json', 'trace.json', 'mujoco.json'):
                if key in objects:
                    put(folder / key, objects[key])
        return runs

    baseline = trial('positive', None)
    positive = all(v['ok'] for v, _ in baseline)
    calls = {
        key: sum(c.get('module') == key for v, _ in baseline for c in v['checks']) for key in exports
    }
    groups = [certification.effects(objects['trace.json']) for _, objects in baseline]
    if len(groups) == 2:
        for label, group in zip(('low', 'high'), groups):
            for site in group:
                site['branch'] = label
    sites = [row for group in groups for row in group]
    cases = []
    contact = None
    if positive:
        for i, channel in enumerate(blocks):
            failed = set()
            first = None
            for arm, (fault, objects) in enumerate(trial(f'negative-{i}', channel)):
                physics = objects.get('mujoco.json')
                if physics is not None and not physics['ok']:
                    contact = contact or dict(
                        physics['first_unmet'],
                        blocked=channel,
                        **({'branch': ('low', 'high')[arm]} if len(groups) == 2 else {}),
                    )
                first = first or fault['first_unmet']
                failed.update(
                    certification.attribute(groups[arm], channel, objects['trace.json'], fault)
                )
            cases.append(dict(blocked=channel, detected_by=sorted(failed), first_unmet=first))
    missing = sorted(
        {key for key, n in calls.items() if not n}
        | {
            row['module']
            for row in sites
            if not row['outputs'] or set(row['outputs']) != set(row['detected'])
        }
    )
    ok = bool(
        positive
        and contact is None
        and all(calls.values())
        and not missing
        and all(c['detected_by'] for c in cases)
    )
    result = dict(
        ok=ok,
        status=('tested' if backend == 'mujoco' else 'logic_only') if ok else 'failed',
        certified=ok and backend == 'mujoco',
        scope=['outputs', 'local_checks'] + (['geometry'] if backend == 'mujoco' else []),
        backend=backend,
        plan=sha(source),
        modules={k: sha(v) for k, v in files.items()},
        positive=positive,
        local_checks=calls,
        invocations=sites,
        negatives=cases,
        unexercised=sorted(k for k, n in calls.items() if not n),
        undetected=missing,
        files=contents(out),
    )
    if not ok:
        missed = next(
            (r for r in sites if not r['outputs'] or set(r['outputs']) != set(r['detected'])), None
        )
        if missed:
            reason = dict(
                reason='本次调用没有可归属的输出上升沿'
                if not missed['outputs']
                else '本次调用的输出未被对应局部判据检出',
                **missed,
            )
        else:
            reason = dict(reason='存在未执行的导出或未被局部判据检出的阻断')
        result['first_unmet'] = (
            next((v['first_unmet'] for v, _ in baseline if not v['ok']), None) or contact or reason
        )
    put(out / 'certification.json', result)
    return result


def evaluate_candidate(spec, plan, backend):
    from .synthesis import independent

    try:
        require(not plan.get('modules'), '自动设计必须自包含')
        a, p, _ = resolve(plan, Path('.'))
        result, data = simulate(a, p, backend)
        if not result['ok']:
            return result
        judged = independent(spec, data['trace.json'], plan)
        return dict(result, independent=judged, ok=judged['ok'], first_unmet=judged.get('first_unmet'))
    except (ValueError, ArithmeticError) as exc:
        return dict(ok=False, first_unmet=dict(reason=str(exc)), duration=None)


def _selection(path, backend):
    from . import synthesis

    raw = path.read_bytes()
    spec = load(path)
    synthesis.validate(spec)
    require(
        backend == 'mujoco' or not spec.get('obstacles'),
        '有障碍物的机构搜索需要 --backend mujoco 验证实体接触',
    )
    result = synthesis.design(spec, lambda plan: evaluate_candidate(spec, plan, backend))
    require(path.read_bytes() == raw, '任务需求已变化')
    files = {'request.json': raw, 'search.json': encode(result)}
    selected = result['selected']
    summary = dict(
        ok=result['ok'],
        status='selected' if result['ok'] else 'unsolved',
        backend=backend,
        request=sha(raw),
        search=sha(files['search.json']),
        selected=selected,
        attempted=len(result['candidates']),
    )
    if result['ok']:
        plan = result['candidates'][selected]['plan']
        proof = evaluate_candidate(spec, plan, backend)
        require(proof['ok'], '选中方案未通过独立复算')
        files['plan.json'] = encode(plan)
        files['independent.json'] = encode(proof['independent'])
        summary.update(
            plan=sha(files['plan.json']),
            duration=proof['duration'],
            topology=result['candidates'][selected]['topology'],
        )
    else:
        summary['first_unmet'] = result.get('first_unmet') or dict(reason='本次预算内未找到可行方案')
    files['design.json'] = encode(summary)
    return spec, files, summary


def design(path, out, backend):
    _, files, summary = _selection(path, backend)
    out.mkdir(parents=True, exist_ok=False)
    for key, data in files.items():
        put(out / key, data)
    return summary


def audit_design(path, directory, backend=None, fingerprint=None, evidence=None, *, control=None):
    """Re-run the bounded search, then check the measured station directly against task targets."""
    try:
        expected = file_digest(path)
        require(fingerprint in (None, expected), '原始任务指纹不匹配')
        mode = load(directory / 'design.json')['backend']
        require(mode in ('kinematic', 'mujoco') and backend in (None, mode), '自动设计后端不符')
        spec, files, summary = _selection(path, mode)
        require(summary['request'] == expected, '重新搜索期间需求变化')
        hashes = {k: sha(v) for k, v in files.items()}
        pins = {}

        def unchanged():
            require(
                file_digest(path) == expected
                and contents(directory) == hashes
                and {p.name for p in directory.iterdir()} == set(files),
                '候选、评分、选中方案或目录清单与重算不符',
            )
            require(
                all(file_digest(f) == expected_hash for f, expected_hash in pins.items()),
                '复验期间控制规划或能力包变化',
            )

        unchanged()
        result = dict(summary, reproduced=True, solution=summary['ok'])
        source = files.get('plan.json')
        root = directory
        if control is not None:
            from .synthesis import independent

            require(source is not None, '未选中机构，不能换用控制规划')
            original = json.loads(source)
            source = control.read_bytes()
            raw = load(control)
            require(
                isinstance(raw, dict) and control.read_bytes() == source,
                '控制规划类型错误或读取期间变化',
            )

            def fixed(plan):
                return {k: v for k, v in plan.items() if k not in ('program', 'modules')}

            require(fixed(raw) == fixed(original), '复用选中机构只允许改 program 和 modules')
            root = control.parent
            a, p, _ = resolve(raw, root)
            pins[control] = sha(source)
            pins.update({root / name: value for name, value in p['modules'].items()})
            proof, records = simulate(a, p, mode)
            checked = independent(spec, records['trace.json'], raw)
            unchanged()
            result.update(
                control=sha(source), modules=p['modules'], execution=proof, independent=checked
            )
            if not proof['ok'] or not checked['ok']:
                return dict(
                    result,
                    ok=False,
                    status='failed',
                    first_unmet=proof['first_unmet'] or checked['first_unmet'],
                )
            result.update(status='verified_control', control_duration=proof['duration'])
        if evidence is None:
            return result
        require(summary['ok'], '无入选方案可与原生记录对照')
        from . import assembly_native as native

        a, p, tr, payload = native.prepare(json.loads(source.decode('utf-8-sig')), source, root)
        if mode != 'mujoco':
            result['precheck'] = native._precheck(a, p, tr)
        if control is not None:
            require(p['modules'] == result['modules'], '控制模块引用变化')
        package = evidence / (p['name'] + '.rspag')
        meta = native.verify(package, payload)
        result['geometry'] = meta['geometry']
        proofs = result['native'] = {}
        for stage in ('first', 'reopened'):
            proof = native.accept(
                a, p, tr, source, meta, evidence / stage / (stage + '.json'), stage, task=spec
            )
            proofs[stage] = proof
            if not proof['ok']:
                return dict(result, ok=False, status='failed', first_unmet=proof['first_unmet'])
        native.independent(proofs['first']['session'], proofs['reopened']['session'])
        unchanged()
        require(
            file_digest(package) == meta['package']
            and all(
                row['files'] == native.snapshot(evidence / m / (m + '.json'), m)
                for m, row in proofs.items()
            ),
            '原生证据在复验期间变化',
        )
        return dict(result, status='verified', package=meta['package'])
    except (OSError, ValueError, KeyError, TypeError, IndexError, zipfile.BadZipFile) as exc:
        return dict(ok=False, status='failed', reproduced=False, first_unmet=dict(reason=str(exc)))


def dispatch(args, raw, *, prepared=None):
    op = args.command
    out = getattr(args, 'out', None)
    target = out or getattr(args, 'directory', None)
    if args.report and target:
        require(not args.report.resolve().is_relative_to(target.resolve()), '把 --report 写在工程目录外')
    require(
        not any(getattr(args, k, None) for k in ('media', 'retry', 'fault', 'candidate', 'speed', 'fps'))
        or op in ('reopen', 'accept', 'verify'),
        'v3 暂不支持该选项',
    )
    require(
        getattr(args, 'timeout', None) is None or getattr(args, 'install', None),
        '--timeout 仅适用于原生启动',
    )
    source = args.plan.read_bytes()
    require(json.loads(source.decode('utf-8-sig')) == raw, '规划已变化')
    root = args.plan.parent
    backend = getattr(args, 'backend', None)
    if op == 'audit':
        try:
            return audit(raw, source, root, args.directory, backend)
        except (ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile, IndexError) as exc:
            return dict(ok=False, reproduced=False, first_unmet=dict(reason=str(exc)))
    if op in ('build', 'reopen', 'verify', 'accept') or (
        op == 'run' and (args.install or args.evidence)
    ):
        from .assembly_native import dispatch as native

        return native(args, raw, source)
    mode = backend or ('mujoco' if op == 'run' else 'kinematic')
    if op == 'run':
        return run(raw, source, root, out, mode)
    if op == 'certify':
        return certify(raw, source, root, out, mode, args.block)
    a, p, files = prepared if prepared is not None else resolve(raw, root)
    base = dict(
        ok=True,
        version=3,
        plan=sha(source),
        name=p['name'],
        joints=a.names,
        tools=list(a.spec['tools']),
        modules=p['modules'],
        signals=p['signals'],
    )
    if op == 'lint':
        return base
    if op == 'compile':
        from .assembly_mj import xml

        data = xml(a, p['obstacles']).encode()
        out.mkdir(parents=True, exist_ok=False)
        put(out / 'plan.json', source)
        put(out / 'resolved.json', p)
        put(out / 'model.xml', data)
        for key, blob in files.items():
            (out / key).parent.mkdir(parents=True, exist_ok=True)
            put(out / key, blob)
        return dict(base, status='compiled', directory=str(out))
    require(op == 'simulate', '不支持的 v3 操作')
    return simulate(a, p, mode, args.block)[0]
