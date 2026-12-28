"""Freeze closed-loop problems and replay every submission and independent negative control."""

from collections import Counter
from pathlib import Path

from planning import require

from . import trials_contract as contract
from .assembly import _fields
from .batch import _ids
from .challenge import _json
from .project import encode, file_digest, put, sha


def _members(root, names=None):
    require(root.is_dir() and not root.is_symlink(), f'缺少目录或为链接 {root.name}')
    paths = list(root.iterdir())
    require(not any(p.is_symlink() for p in paths), f'{root.name} 含链接')
    found = {p.name for p in paths}
    require(names is None or found == set(names), f'{root.name} 目录成员不符')
    return found


def _read(root, name):
    require(isinstance(name, str) and name and ':' not in name and '\\' not in name,
            '需要相对文件名')
    path = Path(name)
    require(not path.is_absolute() and '..' not in path.parts, '文件须在清单目录内')
    for part in path.parts:
        root = root / part
        require(not root.is_symlink(), f'禁止链接 {name}')
    require(root.is_file(), f'缺少文件 {name}')
    return root.read_bytes()


def _question(item, root):
    _fields(item, '题目', 'id plan hidden', 'brief editable negative')
    editable = item.get('editable', ['servo'])
    negative = item.get('negative', [])
    require(isinstance(negative, list) and len(negative) <= 16, '每题最多 16 个负样本')
    source, secret = (_read(root, item[k]) for k in ('plan', 'hidden'))
    plan = _json(source)
    require(isinstance(plan, dict), '题目工程须为对象')
    selection = {}
    if 'morphology' in plan:
        selection = contract.select(plan)
        plan = contract.selected(plan, selection['topology.json'])
    scenarios = contract.prepare(plan, _json(secret), editable, root)
    assignment = dict(id=item['id'], editable=editable, limits=contract.limits(plan))
    files = {'public/assignment.json': encode(assignment), 'public/plan.json': contract.public(plan),
             'private/plan.json': source, 'private/hidden.json': secret}
    files.update({'private/' + name: blob for name, blob in selection.items()})
    if 'brief' in item:
        files['public/brief.md'] = _read(root, item['brief'])
    seen = set()
    for i, name in enumerate(negative):
        blob = _read(root, name)
        candidate = contract.combine(scenarios, editable, blob, root)[0]
        require(sha(candidate) not in seen, '重复的负样本')
        seen.add(sha(candidate))
        files[f'private/negative-{i}.json'] = blob
    row = dict(id=item['id'], editable=editable, trials=len(scenarios), negatives=len(negative),
               files={name: sha(blob) for name, blob in files.items()})
    return row, files


def freeze(suite: Path, out: Path) -> dict:
    """The caller retains the returned fingerprint separately and distributes only public/."""
    source = _read(suite.parent, suite.name)
    request = _json(source)
    _fields(request, '题单', 'version cases')
    require(type(request['version']) is int and request['version'] == 1, '闭环题单版本须为整数 1')
    _ids(request['cases'])
    cases = [_question(item, suite.parent) for item in request['cases']]
    return _lock(suite, out, source, cases, 'rsq.trial/1')


def _lock(suite, out, source, cases, protocol):
    require(suite.read_bytes() == source, '冻结期间题单变动')
    out.mkdir(parents=True, exist_ok=False)
    (out / 'public').mkdir()
    (out / 'private').mkdir(mode=0o700)
    put(out / 'private/suite.json', source)
    for row, files in cases:
        for side in ('public', 'private'):
            (out / side / row['id']).mkdir()
        for key, blob in files.items():
            side, name = key.split('/')
            put(out / side / row['id'] / name, blob)
    spec = dict(format=protocol, suite_sha256=sha(source), cases=[row for row, _ in cases])
    require(suite.read_bytes() == source, '冻结期间题单变动')
    put(out / 'lock.json', spec)
    return dict(ok=True, status='frozen', fingerprint=sha(encode(spec)), **spec)


def _verify(lock, fingerprint, protocol='rsq.trial/1'):
    _members(lock, ['public', 'private', 'lock.json'])
    manifest = _read(lock, 'lock.json')
    require(sha(manifest) == fingerprint, '闭环题单的外部指纹不符')
    spec = _json(manifest)
    require(spec['format'] == protocol, '闭环题单版本不符')
    ids = _ids(spec['cases'])
    _members(lock / 'public', ids)
    _members(lock / 'private', [*ids, 'suite.json'])
    require(sha(_read(lock, 'private/suite.json')) == spec['suite_sha256'], '原题单变化')
    for row in spec['cases']:
        for side in ('public', 'private'):
            names = [p.split('/')[1] for p in row['files'] if p.startswith(side + '/')]
            _members(lock / side / row['id'], names)
        for path, digest in row['files'].items():
            side, name = path.split('/')
            require(sha(_read(lock / side / row['id'], name)) == digest,
                    f'{row["id"]}/{path} 与冻结字节不一致')
    return spec['cases']


def _submissions(root, ids):
    names = _members(root)
    require(names <= set(ids), '交卷含未知题号')
    snapshot = {}
    for key in ids:
        attempts = []
        folder = root / key
        versions = sorted(_members(folder)) if key in names else []
        require(versions == ['0', '1', '2'][:len(versions)], f'{key} 须从 0 连续编号，至多修订两次')
        for index in versions:
            directory = folder / index
            entries = _members(directory)
            require(all((directory / name).is_file() for name in entries), '每稿仅接受普通文件')
            attempts.append({name: file_digest(directory / name) for name in entries})
        snapshot[key] = attempts
    return snapshot


def _evidence(path, blob, record):
    if record:
        put(path, blob)
    else:
        require(_read(path.parent, path.name) == blob, f'复验字节不符 {path}')


def _trial(plan, tag, folder, record, measure=None):
    from . import coupled, trials_checks

    if record:
        folder.mkdir()
    else:
        _members(folder, ['plan.json', 'records'])
    path = folder / 'plan.json'
    _evidence(path, plan, record)
    records = folder / 'records'
    proof = (coupled.run if record else coupled.audit)(path, records)
    require(record or proof.get('reproduced') is True, f'{tag} 闭环工程未复现')
    require(proof['backend'] == 'mujoco' and proof['fingerprint'] == sha(plan) and
            proof['trace'] == file_digest(records / 'steps.jsonl'), f'{tag} 工程或物理记录绑定不符')
    readings = (measure or trials_checks.measure)(_json(plan), records, proof)
    failed = next((c for c in readings if not c['ok']), None)
    status = 'project_failed' if not proof['ok'] else 'requirements_failed' if failed else 'passed'
    reason = proof['first_unmet'] or failed
    return dict(id=tag, ok=status == 'passed', status=status, project_status=proof['status'],
                plan_sha256=proof['fingerprint'], steps=proof['steps'], duration=proof['duration'],
                steps_sha256=proof['trace'], checks=readings,
                first_unmet=reason)


def _attempt(folder, files, source, record, prepare, measure=None):
    if record:
        folder.mkdir()
    else:
        _members(folder)
    names = ['attempt.json']
    if source is not None:
        require(sha(source) == files['plan.json'], '交卷原件变化')
        names.append('submission.json')
        _evidence(folder / 'submission.json', source, record)
    result = dict(ok=False, files=files, submission_sha256=sha(encode(files)), trials=[])
    if not files:
        result.update(status='missing', first_unmet=dict(code='missing', reason='缺少 plan.json'))
    else:
        try:
            require(set(files) == {'plan.json'}, '每稿只接收一个 plan.json')
            plans = prepare(source, folder)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, ArithmeticError, RecursionError) as exc:
            result.update(status='invalid_submission',
                          first_unmet=dict(code='invalid_submission', reason=str(exc)))
        else:
            for name, plan in plans:
                names.append(name)
                result['trials'].append(_trial(plan, name, folder / name, record, measure))
            bad = next((t for t in result['trials'] if not t['ok']), None)
            result.update(ok=bad is None, status=bad['status'] if bad else 'passed',
                          first_unmet=dict(scenario=bad['id'], failure=bad['first_unmet']) if bad else None)
    _evidence(folder / 'attempt.json', encode(result), record)
    _members(folder, names)
    return result


def _drafts(key, original, submissions, folder, record, prepare, measure=None):
    attempts = []
    for i, files in enumerate(original):
        source = _read(submissions / key / str(i), 'plan.json') if 'plan.json' in files else None
        attempt = _attempt(folder / str(i), files, source, record, prepare, measure)
        attempts.append(dict(attempt=i, **attempt))
    return dict(id=key, attempts=attempts, missing_first=not attempts or attempts[0]['status'] == 'missing',
                first=bool(attempts and attempts[0]['ok']), final=bool(attempts and attempts[-1]['ok']),
                status=attempts[-1]['status'] if attempts else 'missing',
                first_unmet=attempts[-1]['first_unmet'] if attempts else dict(code='missing'))


def _summary(cases, fingerprint):
    total = len(cases)
    first, final = (sum(c[k] for c in cases) for k in ('first', 'final'))
    return dict(ok=final == total, status='passed' if final == total else 'incomplete',
                fingerprint=fingerprint, total=total, first=first, final=final,
                first_rate=first / total, final_rate=final / total,
                missing_first=sum(c['missing_first'] for c in cases),
                revisions=sum(max(0, len(c['attempts']) - 1) for c in cases),
                outcomes=dict(Counter(c['status'] for c in cases)), cases=cases)


def _assess(lock, submissions, directory, fingerprint, *, record):
    entries = _verify(lock, fingerprint)
    ids = _ids(entries)
    for src in (lock, submissions):
        require(not directory.resolve().is_relative_to(src.resolve()), '结果应在题单和交卷目录外')
    original = _submissions(submissions, ids)
    if record:
        directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    else:
        _members(directory, [*ids, 'trial.json'])
    cases, negatives = [], []
    for row in entries:
        key = row['id']
        root = lock / 'private' / key
        folder = directory / key
        if record:
            folder.mkdir()
        else:
            _members(folder)

        def frozen(name):
            blob = _read(root, name)
            require(sha(blob) == row['files']['private/' + name], '冻结工况变动')
            return blob

        plan = _json(frozen('plan.json'))
        if 'morphology' in plan:
            selection = {name: frozen(name) for name in ('search.json', 'topology.json')}
            if not record:
                require(contract.select(plan) == selection, f'{key} 机构搜索复算不符')
            plan = contract.selected(plan, selection['topology.json'])
        scenarios = contract.prepare(plan, _json(frozen('hidden.json')), row['editable'], root)

        def prepare(source, path):
            plans = contract.combine(scenarios, row['editable'], source, path)
            return [(f'test-{i:03d}' if i else 'base', plan) for i, plan in enumerate(plans)]

        cases.append(_drafts(key, original[key], submissions, folder, record, prepare))
        names = [str(i) for i in range(len(original[key]))]
        for i in range(row['negatives']):
            name = f'negative-{i}'
            names.append(name)
            source = frozen(name + '.json')
            result = _attempt(folder / name, {'plan.json': sha(source)}, source, record, prepare)
            rejected = result['status'] in ('project_failed', 'requirements_failed')
            negatives.append(dict(id=key, index=i, rejected=rejected, **result))
        _members(folder, names)
    require(original == _submissions(submissions, ids), '验收期间交卷变动')
    _verify(lock, fingerprint)
    rejected = sum(n['rejected'] for n in negatives)
    result = _summary(cases, fingerprint)
    result.update(negative_total=len(negatives), negative_rejected=rejected, negatives=negatives)
    if rejected != len(negatives):
        result.update(ok=False, status='negative_failed')
    _evidence(directory / 'trial.json', encode(result), record)
    _members(directory, [*ids, 'trial.json'])
    return result


def run(lock: Path, submissions: Path, out: Path, *, fingerprint: str) -> dict:
    return _assess(lock, submissions, out, fingerprint, record=True)


def audit(lock: Path, submissions: Path, directory: Path, *, fingerprint: str) -> dict:
    """A reproduced rejection is still a rejection. Corrupt evidence is a separate outcome."""
    try:
        result = _assess(lock, submissions, directory, fingerprint, record=False)
        return dict(result, reproduced=True)
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OSError, RuntimeError,
            ArithmeticError, ImportError) as exc:
        return dict(ok=False, status='unreproduced', reproduced=False,
                    first_unmet=dict(code='audit', reason=str(exc)))
