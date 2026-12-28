"""Freeze a task set before submission. Score every numbered attempt in isolation."""

import re
from collections import Counter
from pathlib import Path

from planning import load, require

from . import challenge
from .project import encode, put, sha


def _file(root, relative):
    require(
        isinstance(relative, str) and relative and '\\' not in relative and ':' not in relative,
        '需要相对文件名',
    )
    path = Path(relative)
    require(not path.is_absolute() and '..' not in path.parts, '题目文件须在清单目录内')
    source = root / path
    require(
        source.is_file()
        and not source.is_symlink()
        and source.resolve().is_relative_to(root.resolve()),
        f'缺少或越界的文件 {relative}',
    )
    return source


def _ids(cases):
    require(isinstance(cases, list) and 1 <= len(cases) <= 128, '批量题数须在 1 到 128 之间')
    ids = []
    for item in cases:
        name = item.get('id') if isinstance(item, dict) else None
        require(
            isinstance(name, str)
            and re.fullmatch('[a-z][a-z0-9_-]{0,39}', name)
            and name not in ids,
            '题号须唯一，以小写字母起始',
        )
        ids.append(name)
    return ids


def freeze(suite, out):
    data = load(suite)
    if isinstance(data, dict) and data.get('version', 2) == 2:
        from . import strict

        return strict.freeze(suite, out)
    require(
        isinstance(data, dict)
        and set(data) == {'version', 'cases'}
        and type(data['version']) is int
        and data['version'] == 1,
        '批量输入须为 version 2 或兼容的 version 1 和 cases',
    )
    rows = []
    ids = _ids(data['cases'])
    out.mkdir(parents=True, exist_ok=False)
    for key, item in zip(ids, data['cases'], strict=True):
        require(
            {'brief', 'rules'} <= item.keys() <= {'id', 'brief', 'rules', 'inputs'},
            f'{key} 题目字段不符',
        )
        folder = out / key
        folder.mkdir()
        for field, filename in [('brief', 'brief.md'), ('rules', 'rules.json')]:
            put(folder / filename, _file(suite.parent, item[field]).read_bytes())
        verdict = challenge.freeze(
            folder / 'brief.md', folder / 'rules.json', folder / 'contract.json'
        )
        if 'inputs' in item:
            require(verdict['domain'] == 'control', f'{key} 仅 control 支持输入序列')
            from .feedback import _schedule

            inputs = _file(suite.parent, item['inputs'])
            put(folder / 'inputs.json', inputs.read_bytes())
            _schedule(load(folder / 'inputs.json'))
        rows.append(
            {
                'id': key,
                'domain': verdict['domain'],
                'fingerprint': verdict['fingerprint'],
                'coverage': verdict['coverage'],
                'files': {p.name: sha(p.read_bytes()) for p in folder.iterdir()},
            }
        )
    spec = {'format': 'rsq.batch/1', 'cases': rows}
    put(out / 'lock.json', spec)
    return dict(ok=True, status='frozen', fingerprint=sha(encode(spec)), **spec)


def _verify(lock, expected):
    path = _file(lock, 'lock.json')
    content = path.read_bytes()
    require(sha(content) == expected, '批次指纹不符')
    manifest = challenge._json(content)
    if manifest.get('format') == 'rsq.batch/2':
        from . import strict

        return strict.verify(lock, manifest)
    require(manifest.get('format') == 'rsq.batch/1', '批次指纹不符')
    for key, case in zip(_ids(manifest['cases']), manifest['cases'], strict=True):
        require(not (lock / key).is_symlink(), f'{key} 题目不得为链接')
        require(
            {p.name for p in (lock / key).iterdir()} == set(case['files']),
            f'{key} 题目文件集合变动',
        )
        for name, digest in case['files'].items():
            require(
                sha(_file(lock / key, name).read_bytes()) == digest,
                f'{key}/{name} 与冻结内容不一致',
            )
    return manifest['cases']


def _snapshot(source):
    files = {}
    for p in source.rglob('*'):
        require(not p.is_symlink(), '交卷目录不接受符号链接')
        if p.is_file():
            files[p.relative_to(source).as_posix()] = sha(p.read_bytes())
    require('plan.json' in files, '本稿缺少 plan.json')
    return files


def _legacy(case, question, plan, run_dir):
    if case['domain'] == 'control':
        from . import feedback

        stimulus = question / 'inputs.json' if 'inputs.json' in case['files'] else None
        feedback.run(plan, run_dir, inputs=stimulus)
    elif case['domain'] == 'dynamics':
        from . import dynamics

        dynamics.run(plan, run_dir)
    elif case['domain'] == 'topology':
        from . import topology

        topology.run(plan, run_dir)
    else:
        raise ValueError('未知验收领域')
    return challenge.judge(
        question / 'brief.md',
        question / 'contract.json',
        plan,
        run_dir,
        fingerprint=case['fingerprint'],
    )


def _score(case, lock, attempt, index, out, fingerprint):
    folder = out / case['id'] / str(index)
    folder.mkdir(parents=True, exist_ok=False)
    result = {'attempt': index, 'ok': False}
    try:
        require(not attempt.is_symlink() and attempt.is_dir(), '交卷版本目录异常')
        files = _snapshot(attempt)
        result.update(files=files, submission_sha256=sha(encode(files)))
        run_dir = folder / 'run'
        if case.get('version') == 2:
            from . import strict

            score = strict._assess(lock, case, attempt, run_dir, files, fingerprint)
        else:
            score = _legacy(case, lock / case['id'], attempt / 'plan.json', run_dir)
        require(files == _snapshot(attempt), '验收期间交卷内容变化')
        put(folder / 'score.json', score)
        failures = [r['id'] for r in score.get('results', []) if not r['ok']]
        result.update(
            ok=score['ok'] and score['scope_complete'],
            status=score['status'],
            failed=failures,
            first_unmet=score.get('first_unmet'),
        )
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
        OSError,
        ImportError,
        RuntimeError,
        ArithmeticError,
    ) as exc:
        result.update(
            status='execution_error', first_unmet={'type': type(exc).__name__, 'reason': str(exc)}
        )
    put(folder / 'attempt.json', result)
    return result


def run(lock, submissions, out, *, fingerprint, prior=None):
    cases = _verify(lock, fingerprint)
    ids = _ids(cases)
    require(submissions.is_dir() and not submissions.is_symlink(), '交卷根目录无效')
    for src in (lock, submissions):
        require(not out.resolve().is_relative_to(src.resolve()), '结果应写到题目和交卷目录外')
    require({p.name for p in submissions.iterdir()} <= set(ids), '交卷含未知题号')
    previous = {}
    if prior is not None:
        last = load(prior)
        require(last.get('batch') == fingerprint and _ids(last['cases']) == ids, '前一轮题单不符')
        previous = {row['id']: row for row in last['cases']}
    out.mkdir(parents=True, exist_ok=False)
    rows = []
    for key, case in zip(ids, cases, strict=True):
        folder = submissions / key
        require(
            not folder.is_symlink() and (not folder.exists() or folder.is_dir()),
            f'{key} 交卷目录无效',
        )
        versions = sorted(p.name for p in folder.iterdir()) if folder.exists() else []
        require(
            versions == ['0', '1', '2'][: len(versions)], f'{key} 交卷须从 0 连续编号，最多两次修订'
        )
        attempts = [_score(case, lock, folder / v, int(v), out, fingerprint) for v in versions]
        prior_case = previous.get(key)
        saved = prior_case['attempts'] if prior_case else []
        require(saved == attempts[: len(saved)], f'{key} 已记录的交卷或结论发生变化')
        # A late first submission can repair the final score, never the frozen first round.
        missing_first = prior_case['missing_first'] if prior_case else not attempts
        rows.append(
            {
                'id': key,
                'domain': case['domain'],
                'manual': case['coverage']['manual'],
                'attempts': attempts,
                'missing_first': missing_first,
                'first': bool(not missing_first and attempts and attempts[0]['ok']),
                'final': bool(attempts and attempts[-1]['ok']),
                'status': attempts[-1]['status'] if attempts else 'missing',
            }
        )
    require(cases == _verify(lock, fingerprint), '评分期间题单发生变化')
    groups = Counter(r['status'] for r in rows)
    first = sum(r['first'] for r in rows)
    final = sum(r['final'] for r in rows)
    result = {
        'ok': final == len(rows),
        'status': 'passed' if final == len(rows) else 'incomplete',
        'batch': fingerprint,
        'total': len(rows),
        'first': first,
        'final': final,
        'first_rate': first / len(rows),
        'final_rate': final / len(rows),
        'revisions': sum(max(0, len(r['attempts']) - 1) for r in rows),
        'pending': sum(bool(r['manual']) for r in rows),
        'missing_first': sum(r['missing_first'] for r in rows),
        'late_submissions': sum(r['missing_first'] and bool(r['attempts']) for r in rows),
        'outcomes': dict(groups),
        'cases': rows,
    }
    put(out / 'batch.json', result)
    return result
