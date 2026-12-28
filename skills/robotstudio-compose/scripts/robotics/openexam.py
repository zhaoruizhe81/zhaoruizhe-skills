"""Issue text-only problems and score independent, self-contained v4 designs."""

from functools import partial
from pathlib import Path

from planning import require

from . import openexam_checks, openexam_contract, trials
from .assembly import _fields
from .batch import _ids
from .challenge import _json
from .project import encode, sha

PROTOCOL = 'rsq.openexam/1'


def _question(key, brief, rules):
    try:
        contract = openexam_contract.compile_rules(brief, rules)
    except (ValueError, TypeError, AttributeError, KeyError, IndexError, ArithmeticError, RecursionError) as exc:
        raise ValueError(f'试题 {key} 无效，{exc}') from exc
    files = {'public/brief.md': brief, 'private/rules.json': rules, 'private/contract.json': encode(contract)}
    row = dict(id=key, domain=contract['domain'], trials=len(contract['scenarios']),
               unquantified=contract['unquantified'], files={k: sha(v) for k, v in files.items()})
    if 'window_overlaps' in contract:
        row['window_overlaps'] = contract['window_overlaps']
    return row, files


def freeze(source: Path, directory: Path) -> dict:
    raw = trials._read(source.parent, source.name)
    request = _json(raw)
    _fields(request, '题单', 'version cases')
    require(type(request['version']) is int and request['version'] == 1, '开放题单版本须为整数 1')
    _ids(request['cases'])
    cases = []
    for item in request['cases']:
        _fields(item, '试题', 'id brief rules')
        brief, rules = (trials._read(source.parent, item[k]) for k in ('brief', 'rules'))
        cases.append(_question(item['id'], brief, rules))
    return trials._lock(source, directory, raw, cases, PROTOCOL)


def _contracts(lock, fingerprint):
    contracts = {}
    for row in trials._verify(lock, fingerprint, PROTOCOL):
        key = row['id']
        brief = trials._read(lock / 'public' / key, 'brief.md')
        rules = trials._read(lock / 'private' / key, 'rules.json')
        expected, files = _question(key, brief, rules)
        require(encode(expected) == encode(row), f'{key} 冻结规则与原题重新编译结果不符')
        contracts[key] = _json(files['private/contract.json'])
    return contracts


def _assess(source, submissions, directory, fingerprint, *, record):
    # Validate all issuer-owned inputs before touching even the first candidate's scores.
    contracts = _contracts(source, fingerprint)
    for src in (source, submissions):
        require(not directory.resolve().is_relative_to(src.resolve()), '结果应在题单和交卷目录外')
    original = trials._submissions(submissions, contracts)
    if record:
        directory.mkdir(parents=True, mode=0o700, exist_ok=False)
    else:
        trials._members(directory, [*contracts, 'exam.json'])
    cases, manual = [], []
    for key, contract in contracts.items():
        folder = directory / key
        if record:
            folder.mkdir()
        else:
            trials._members(folder)
        prepare = partial(openexam_contract.prepare, contract)
        measure = partial(openexam_checks.measure, contract['requirements'])
        row = trials._drafts(key, original[key], submissions, folder, record, prepare, measure)
        trials._members(folder, [str(i) for i in range(len(original[key]))])
        row.update(domain=contract['domain'], brief_sha256=contract['brief_sha256'],
                   rules_sha256=contract['rules_sha256'], unquantified=contract['unquantified'])
        if 'window_overlaps' in contract:
            row['window_overlaps'] = contract['window_overlaps']
        cases.append(row)
        if row['unquantified']:
            manual.append(key)
    require(original == trials._submissions(submissions, contracts), '评分期间交卷发生变化')
    trials._verify(source, fingerprint, PROTOCOL)
    result = trials._summary(cases, fingerprint)
    result.update(pending_review=manual, missing=result['outcomes'].get('missing', 0))
    if manual and result['ok']:
        result.update(ok=False, status='pending_review')
    trials._evidence(directory / 'exam.json', encode(result), record)
    trials._members(directory, [*contracts, 'exam.json'])
    return result


def run(source: Path, submissions: Path, directory: Path, *, fingerprint: str) -> dict:
    return _assess(source, submissions, directory, fingerprint, record=True)


def audit(source: Path, submissions: Path, directory: Path, *, fingerprint: str) -> dict:
    try:
        result = _assess(source, submissions, directory, fingerprint, record=False)
        return dict(result, reproduced=True)
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OSError, RuntimeError,
            ArithmeticError, ImportError) as exc:
        return dict(ok=False, status='unreproduced', reproduced=False,
                    first_unmet=dict(code='audit', reason=str(exc)))
