"""Externally pinned v2 batches. Separate issuance, experiment and read-only judgment."""

from pathlib import Path

from planning import require

from . import batch, challenge, challenge_metrics
from .project import encode, put, sha
from .strict_common import check, evidence, fields


def _domain(domain):
    if domain == 'control':
        from . import strict_control as handler
    elif domain == 'dynamics':
        from . import strict_dynamics as handler
    else:
        require(domain == 'topology', '未知验收领域')
        from . import strict_topology as handler
    return handler


def _members(root, names):
    require(root.is_dir() and not root.is_symlink(), f'目录缺失或为链接 {root.name}')
    paths = list(root.iterdir())
    require(
        {p.name for p in paths} == set(names) and not any(p.is_symlink() for p in paths),
        f'{root.name} 目录成员变动或为链接',
    )


def _sources(item):
    fields(item, 'id brief engineering', 'rules inputs hidden')
    return {
        'public/brief.md': 'brief',
        'public/engineering.json': 'engineering',
        'private/rules.json': 'rules',
        **({'public/inputs.json': 'inputs'} if 'inputs' in item else {}),
        **({'private/hidden.json': 'hidden'} if 'hidden' in item else {}),
    }


def _read_suite(source):
    data = challenge._json(source)
    fields(data, 'cases', 'version')
    version = data.get('version', 2)
    require(type(version) is int and version == 2, '严格批次版本须为整数 2')
    batch._ids(data['cases'])
    return data['cases']


def _compile(item, files):
    brief = files['public/brief.md']
    rules = files['private/rules.json']
    nominal = challenge._compile(brief, rules.decode('utf8'))
    domain = nominal['domain']
    require(('inputs' in item) == (domain == 'control'), '仅控制题须提供公开 inputs')
    inputs = challenge._json(files['public/inputs.json']) if 'inputs' in item else None
    hidden = challenge._json(files.get('private/hidden.json', b'[]'))
    require(
        isinstance(hidden, list) and len(hidden) <= 32 and (hidden or 'hidden' not in item),
        'hidden 须为 1 至 32 个工况的数组',
    )
    require(all(v not in hidden[:i] for i, v in enumerate(hidden)), '隐藏工况重复')
    raw = challenge._json(files['public/engineering.json'])
    spec = _domain(domain).compile_spec(raw, nominal['requirements'], inputs, hidden)
    return {
        'version': 2,
        'id': item['id'],
        'nominal': nominal,
        'engineering': spec,
        'inputs': inputs,
        'hidden': hidden,
        'files': {k: sha(v) for k, v in files.items()},
    }


def _entry(root, item, source=None):
    key = item['id']
    names = _sources(item)
    for side in ('public', 'private'):
        folder = root / side / key
        if source is not None:
            folder.mkdir()
        else:
            expected = [Path(n).name for n in names if n.startswith(side + '/')]
            _members(folder, expected + (['contract.json'] if side == 'private' else []))
    files = {}
    for path, name in names.items():
        side, filename = path.split('/')
        directory = root / side / key
        if source is not None:
            if name == 'rules' and 'rules' not in item:
                blob = encode(challenge.index(files['public/brief.md']))
            else:
                blob = batch._file(source, item[name]).read_bytes()
            put(directory / filename, blob)
        files[path] = batch._file(directory, filename).read_bytes()
    contract = _compile(item, files)
    digest = evidence(root / 'private' / key / 'contract.json', contract, source is not None)
    nominal = contract['nominal']
    return {
        'id': key,
        'version': 2,
        'domain': nominal['domain'],
        'fingerprint': digest,
        'coverage': challenge._scope(nominal)['coverage'],
        'files': contract['files'],
        'trials': 1 + len(contract['hidden']),
    }


def freeze(suite, out):
    source = suite.read_bytes()
    items = _read_suite(source)
    out.mkdir(parents=True, exist_ok=False)
    (out / 'public').mkdir()
    (out / 'private').mkdir(mode=0o700)
    put(out / 'private/suite.json', source)
    rows = [_entry(out, item, suite.parent) for item in items]
    spec = {'format': 'rsq.batch/2', 'suite_sha256': sha(source), 'cases': rows}
    put(out / 'lock.json', spec)
    require(suite.read_bytes() == source, '冻结期间清单变化')
    return dict(ok=True, status='frozen', fingerprint=sha(encode(spec)), **spec)


def verify(lock, manifest):
    """Recompile only from the frozen bytes, after the caller verifies the external digest."""
    _members(lock, ['public', 'private', 'lock.json'])
    source = batch._file(lock / 'private', 'suite.json').read_bytes()
    require(sha(source) == manifest['suite_sha256'], '批次原清单变化')
    items = _read_suite(source)
    ids = batch._ids(items)
    _members(lock / 'public', ids)
    _members(lock / 'private', ids + ['suite.json'])
    cases = [_entry(lock, item) for item in items]
    require(encode(manifest['cases']) == encode(cases), '冻结题面、工程约束或隐藏输入变化')
    return cases


def _trial(domain, handler, plan, folder, raw, contract, variant, record):
    if record:
        folder.mkdir()
    require(folder.is_dir() and not folder.is_symlink(), '工况目录缺失或为链接')
    spec = contract['engineering']
    paths = ['records']
    kwargs = {}
    inputs = None
    if domain == 'control':
        inputs = handler.schedule(contract, variant)
        paths.append('inputs.json')
        kwargs['inputs'] = folder / 'inputs.json'
        evidence(kwargs['inputs'], inputs, record)
    elif variant is not None:
        if domain == 'topology' and (failure := handler.incompatible(raw, spec, variant)):
            digest = evidence(folder / 'incompatible.json', failure, record)
            _members(folder, ['incompatible.json'])
            info = {
                'executed': False,
                'project_ok': None,
                'evidence_sha256': {'incompatible.json': digest},
            }
            return info, [failure], None
        raw = handler.apply(raw, variant)
        plan = folder / 'plan.json'
        paths.append('plan.json')
        evidence(plan, raw, record)
    source = plan.read_bytes()
    require(encode(challenge._json(source)) == encode(raw), '工况规划与原工程不一致')
    directory = folder / 'records'
    if record:
        handler.backend.run(plan, directory, **kwargs)
    probe = domain == 'control' and variant is not None
    proof, observations, hashes = challenge._replay(
        domain, plan, directory, source, extra=handler.EXTRA, read_failed=domain != 'topology'
    )
    info = {
        'executed': True,
        'plan_sha256': sha(source),
        'evidence_sha256': hashes,
        'project_ok': proof['ok'],
        'trace_sha256': hashes.get('trace.json', hashes.get('trace.jsonl')),
    }
    project_failure = proof['first_unmet']
    if domain == 'control':
        handler.bind(observations, inputs)
        info['inputs_sha256'] = sha(encode(inputs))
        if probe:
            info['nominal_checks_ok'] = proof['ok']
            project_failure = handler.probe_failure(observations)
            info['project_ok'] = project_failure is None
    checks = []
    if not info['project_ok']:
        checks.append(check('project.replay', True, project_failure, False, 'project'))
        if domain != 'dynamics':
            if domain == 'control':
                checks.extend(handler.measure(spec, observations))
            _members(folder, paths)
            return info, checks, None
    measure = challenge_metrics.reader(domain, raw, observations)
    rows = contract['nominal']['requirements']
    if probe:
        # Only the nominal input has the nominal branch, pulse and terminal-state obligations.
        rows = [r for r in rows if r['kind'] == 'duration']
    checks.extend(challenge._measure(rows, measure))
    if domain == 'topology':
        checks.extend(handler.measure(raw, spec, observations, folder, record, variant))
        paths.extend(['contact.json', 'model.xml'])
    elif domain == 'dynamics':
        checks.extend(handler.measure(spec, observations, variant))
    else:
        checks.extend(handler.measure(spec, observations))
    _members(folder, paths)
    return info, checks, observations if domain == 'control' else None


def _assess(lock, case, attempt, directory, files, fingerprint, *, record=True):
    """Score a verified case. No verdict or submitted result directory is an input."""
    key, domain = case['id'], case['domain']
    blob = batch._file(lock / 'private' / key, 'contract.json').read_bytes()
    require(sha(blob) == case['fingerprint'], '合同指纹不符')
    contract = challenge._json(blob)
    handler = _domain(domain)
    plan = attempt / 'plan.json'
    source = plan.read_bytes()
    require(files['plan.json'] == sha(source), '交卷规划变化')
    raw = challenge._json(source)
    require(isinstance(raw, dict), '原工程须为对象')
    if domain == 'control':
        for module in raw.get('modules', []):
            require(files.get(module['path']) == module['sha256'], '原工程模块与交卷快照不一致')
    if record:
        directory.mkdir(parents=True, exist_ok=False)
    require(directory.is_dir() and not directory.is_symlink(), '缺少实测目录或为链接')
    binding = {
        'batch': fingerprint,
        'id': key,
        'contract': case['fingerprint'],
        'files': files,
        'submission_sha256': sha(encode(files)),
    }
    evidence(directory / 'binding.json', binding, record)
    trials, results = [], []
    baseline = None
    for i, variant in enumerate([None, *contract['hidden']]):
        tag = f'test-{i:03d}' if i else 'base'
        folder = directory / tag
        info, checks, observed = _trial(
            domain, handler, plan, folder, raw, contract, variant, record
        )
        if not i or domain == 'control':
            require(info['plan_sha256'] == files['plan.json'], '实测没有使用本稿原始工程')
        if not i:
            baseline = observed
        elif domain == 'control' and baseline is not None and observed is not None:
            checks.extend(handler.causal(plan, contract, variant, baseline, observed))
        trials.append(dict(id=tag, **info, ok=all(c['ok'] for c in checks)))
        for c in checks:
            results.append(dict(c, scenario=tag, id=f'{tag}/{c["id"]}' if i else c['id']))
    _members(directory, ['binding.json', *(t['id'] for t in trials)])
    require(batch._snapshot(attempt) == files, '复验期间交卷变化')
    failed = next((c for c in results if not c['ok']), None)
    complete = not case['coverage']['manual']
    project_ok = not any(c['kind'] == 'project' and not c['ok'] for c in results)
    status = (
        'project_failed'
        if not project_ok
        else 'requirements_failed'
        if failed
        else 'requirements_passed'
        if complete
        else 'covered_passed'
    )
    return dict(
        ok=not failed and complete,
        status=status,
        reproduced=True,
        plan_ok=project_ok,
        scope_complete=complete,
        domain=domain,
        plan_sha256=sha(source),
        **binding,
        coverage=case['coverage'],
        trials=trials,
        results=results,
        first_unmet=failed,
    )


def judge(lock, case_id, attempt, directory, *, fingerprint, submission_sha256=None):
    """Read-only single-attempt replay from the external batch SHA and original submission."""
    try:
        cases = batch._verify(lock, fingerprint)
        selected = [r for r in cases if r['id'] == case_id and r.get('version') == 2]
        require(len(selected) == 1, '需要已冻结的严格批次题号')
        require(attempt.is_dir() and not attempt.is_symlink(), '交卷目录无效')
        files = batch._snapshot(attempt)
        require(
            submission_sha256 is None or submission_sha256 == sha(encode(files)), '交卷指纹不符'
        )
        score = _assess(lock, selected[0], attempt, directory, files, fingerprint, record=False)
        require(cases == batch._verify(lock, fingerprint), '复验期间题单变化')
        return score
    except (
        ValueError,
        OSError,
        AttributeError,
        KeyError,
        TypeError,
        IndexError,
        RuntimeError,
        ArithmeticError,
        ImportError,
    ) as exc:
        return {
            'ok': False,
            'status': 'unreproduced',
            'reproduced': False,
            'results': [],
            'first_unmet': {'code': 'audit', 'detail': str(exc)},
        }
