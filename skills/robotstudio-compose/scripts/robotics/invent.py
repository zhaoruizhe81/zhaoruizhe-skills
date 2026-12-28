"""反馈程序生成、失败学习对照与冻结后的异构机构迁移。"""

from pathlib import Path
from tempfile import TemporaryDirectory

from planning import require

from . import invent_program as grammar
from .invent_trials import Case, archive, challenge, trial
from .project import encode, file_digest, put, sha
from .skillshelf import _fresh, _inventory
from .skillshelf_plan import fields, read, relative


def _score(episodes):
    results = [e['result'] for e in episodes]
    return (sum(r['physical_failure'] is not None for r in results), sum(not r['ok'] for r in results),
            max(r['worst'] for r in results), sum(r['worst'] for r in results) / len(results))


def _search(cases, root, rounds, width, *, shuffled):
    root.mkdir()
    candidates, updates, tried = [], [], set()

    def evaluate(policy, parent=None, mse=None):
        index = len(candidates)
        dest = root / f'candidate-{index}'
        dest.mkdir()
        put(dest / 'program.json', policy)
        runs = [trial(c, policy) for c in cases]
        traces = [archive(dest / f'train-{i}', run)['trace'] for i, run in enumerate(runs)]
        digest = sha(encode(policy))
        tried.add(digest)
        row = dict(index=index, policy=digest, parent=parent, mse=mse, traces=traces, score=_score(runs))
        candidates.append(row)
        return row, policy, runs

    current = best = evaluate(grammar.program())
    samples, targets = [], []
    for iteration in range(rounds):
        row, policy, episodes = current
        if not row['score'][1]:
            break
        x, y = grammar.observations(episodes, shuffled)
        if not x:
            break
        samples.extend(x)
        targets.extend(y)
        count, proposals = grammar.proposals(policy, samples, targets, width, tried)
        if not proposals:
            break
        batch = [evaluate(p['policy'], row['index'], p['mse']) for p in proposals]
        current = min(batch, key=lambda item: item[0]['score'])
        best = min(best, current, key=lambda item: item[0]['score'])
        failures = [dict(train=i, trace=row['traces'][i], first_unmet=e['result']['first_unmet'])
                    for i, e in enumerate(episodes) if not e['result']['ok']]
        updates.append(dict(round=iteration + 1, parent=row['index'], failures=failures,
                            new_samples=len(x), samples=len(samples), observations=sha(encode([samples, targets])),
                            structures=count, tested=[item[0]['index'] for item in batch],
                            selected=current[0]['index'], improved=current[0]['score'] < row['score']))
    row, policy, _ = best
    summary = dict(shuffled=shuffled, candidates=candidates, updates=updates, selected=row['index'],
                   policy=row['policy'], score=row['score'], evaluations=len(candidates),
                   trials=len(candidates) * len(cases))
    put(root / 'search.json', summary)
    return policy, summary


def _learned(policy, guided, control):
    terms = policy['terms']
    if guided['score'][1]:
        return '预算内未找到通过全部训练的策略'
    if (len(terms) < 2 or sum(row['improved'] for row in guided['updates']) < 2
            or not any(isinstance(t['expr'], dict) and grammar.leaves(t['expr']) & grammar.FEEDBACK
                       for t in terms)):
        return '缺少两轮失败改进或新增非线性实测反馈'
    if (guided['trials'] != control['trials'] or not control['score'][1]
            or guided['score'] >= control['score']):
        return '未优于等预算的反馈打乱对照'
    return None


def _test(case, folder, policy, control):
    positive = trial(case, policy)
    summary = archive(folder / 'positive', positive)
    report = dict(ok=False, worst=summary['worst'], policy=summary['policy'], structure=case.structure,
                  first_unmet=summary['first_unmet'], comparisons={}, challenges=[])
    if summary['ok']:
        terms = policy['terms']
        comparisons = {'seed': grammar.program(), 'shuffled': control,
                       'feedforward': grammar.program([dict(expr='acceleration', gain=1)])}
        for i in range(len(terms)):
            comparisons[f'omit-{i}'] = grammar.program(terms[:i] + terms[i + 1:])
        for key, alternative in comparisons.items():
            dest = folder / key
            result = archive(dest, trial(case, alternative))
            put(dest / 'program.json', alternative)
            witness = result['first_unmet']
            report['comparisons'][key] = dict(worst=result['worst'], ok=result['ok'], first_unmet=witness)
            if not witness or witness['code'] != 'check' or result['worst'] <= summary['worst']:
                report['first_unmet'] = report['first_unmet'] or dict(reason=f'{key} 对照未显示可归因的超差')
        for i, axis in enumerate(case.a.names):
            witness = challenge(folder / f'axis-{i}', case, policy, positive, axis)
            report['challenges'].append(witness)
            if not witness['ok']:
                report['first_unmet'] = report['first_unmet'] or dict(reason='扰动或阻断缺少本轴因果证据', axis=axis)
        report['ok'] = report['first_unmet'] is None
    put(folder / 'transfer.json', report)
    return report


def _run(path, root):
    raw, source = read(path)
    fields(raw, 'version train holdout', 'rounds width', '策略生成请求')
    require(type(raw['version']) is int and raw['version'] == 1, '策略生成需要 version=1')
    rounds, width = raw.get('rounds', 4), raw.get('width', 2)
    require(type(rounds) is int and 1 <= rounds <= 5 and type(width) is int and 1 <= width <= 4,
            'rounds 需为 1~5，width 需为 1~4 的整数')
    root.mkdir()
    (root / 'source').mkdir()
    put(root / 'source/request.json', source)
    pins = {path: sha(source)}
    workload = 0

    def group(key, minimum, trials):
        nonlocal workload
        rows = raw[key]
        require(isinstance(rows, list) and minimum <= len(rows) <= 4, f'{key} 需要 {minimum}~4 个任务')
        cases, seen = [], set()
        for i, item in enumerate(rows):
            folder = root / f'{key}-{i}'
            if isinstance(item, str):
                location = relative(path.parent, item)
                item, blob = read(location)
                require(pins.setdefault(location, sha(blob)) == sha(blob), '读取期间原件变化')
            else:
                blob = encode(item)
            case = Case(item)
            require(case.identity not in seen, f'{key} 存在重复的机构与行程序列')
            seen.add(case.identity)
            workload += (case.n + case.hold) * len(case.goals) * trials(case) * len(case.a.names)
            require(workload <= 50000, '超过 50000 个轴步的总试验预算')
            put(root / 'source' / (folder.name + '.json'), blob)
            folder.mkdir()
            put(folder / 'model.xml', case.xml)
            cases.append(case)
        return cases

    train = group('train', 2, lambda _: 2 * (1 + rounds * width))
    policy, guided = _search(train, root / 'guided', rounds, width, shuffled=False)
    control, shuffled = _search(train, root / 'shuffled', len(guided['updates']), width, shuffled=True)
    put(root / 'program.json', policy)
    put(root / 'control.json', control)
    # 冻结内容只依赖训练原件和搜索参数。留出规划不得参与排序、参数重估或择优。
    frozen = dict(format='rsq.invent-freeze/1', rounds=rounds, width=width,
                  train=[file_digest(root / 'source' / f'train-{i}.json') for i in range(len(train))],
                  policy=guided['policy'], control=shuffled['policy'],
                  guided=sha(encode(guided)), shuffled=sha(encode(shuffled)))
    put(root / 'freeze.json', frozen)
    reason = _learned(policy, guided, shuffled)
    first = dict(reason=reason) if reason else None
    holdout = group('holdout', 1, lambda c: 4 + len(policy['terms']) + 3 * len(c.a.names))
    require(not {c.structure for c in train} & {c.structure for c in holdout},
            '留出机构需要训练集中未见的运动副结构')
    transfers = []
    for i, case in enumerate(holdout):
        report = _test(case, root / f'holdout-{i}', policy, control)
        if not report['ok']:
            first = first or dict(report['first_unmet'], holdout=i)
        transfers.append(dict(index=i, structure=case.structure, ok=report['ok'], worst=report['worst'],
                              challenges=len(report['challenges'])))
    require(all(not p.is_symlink() and file_digest(p) == digest for p, digest in pins.items()),
            '运行期间策略请求或任务原件变化')
    ok = first is None
    result = dict(ok=ok, status='verified' if ok else 'failed', invented=ok, physical=False,
                  backend='mujoco', request=sha(source), freeze=sha(encode(frozen)), policy=guided['policy'],
                  terms=len(policy['terms']), updates=len(guided['updates']), train_trials=guided['trials'],
                  control_trials=shuffled['trials'], train_worst=guided['score'][2],
                  control_worst=shuffled['score'][2], transfers=transfers, first_unmet=first)
    put(root / 'result.json', result)
    put(root / 'manifest.json', dict(format='rsq.invent/1', files=_inventory(root)))
    return result


def run(plan: Path, out: Path) -> dict:
    out = Path(out)
    _fresh(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        candidate = Path(tmp) / 'run'
        result = _run(Path(plan), candidate)
        _fresh(out)
        candidate.rename(out)
    return result


def audit(plan: Path, directory: Path) -> dict:
    try:
        with TemporaryDirectory() as tmp:
            replay = Path(tmp) / 'run'
            files = _inventory(Path(directory))
            result = _run(Path(plan), replay)
            require(files == _inventory(replay) == _inventory(Path(directory)), '策略原件重放与记录不一致')
            return dict(result, reproduced=True)
    except (ValueError, TypeError, OSError, ArithmeticError, KeyError, IndexError) as exc:
        return dict(ok=False, status='failed', invented=False, reproduced=False, first_unmet=dict(reason=str(exc)))
