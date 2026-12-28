"""Evaluate an explicit finite set of native design choices without changing requirements."""

import json
import math
import shutil
from copy import deepcopy
from itertools import product
from pathlib import Path

from compile_plan import digest
from planning import load, read_plan, require, simulate, validate


def _write(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')


def _copy_assets(raw, source, folder):
    # Keep the relative references and original plan bytes, including STEP digests.
    for asset in raw['assets'].values():
        if not isinstance(asset, dict):
            continue
        relative = Path(asset['step'])
        target = (folder / relative).resolve()
        require(
            not relative.is_absolute() and target.is_relative_to(folder.resolve()),
            'STEP 需使用规划目录内的相对路径',
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            shutil.copyfile(source.parent / relative, target)
        require(digest(target) == asset['sha256'], '试算 STEP 副本指纹异常')


def _choices(raw, plan, alternatives, options):
    require(
        isinstance(options, dict) and set(options) <= {'clear', 'bases', 'points', 'speeds'},
        'search 只接受 clear、bases、points 和 speeds',
    )
    require(
        not (alternatives and 'clear' in options), '净空请只在 --try-clear 或 search.clear 中指定一次'
    )
    choices = {}

    def axis(keys, values, length=0):
        require(isinstance(values, list) and 1 <= len(values) <= 16, f'{keys} 需要 1 至 16 个备选值')
        original = raw
        for k in keys:
            original = original[k]
        choices[keys] = [original]
        for value in values:
            if length:
                require(
                    isinstance(value, list) and len(value) == length, f'{keys} 候选坐标需 {length} 个数'
                )
            numbers = value if length else [value]
            require(
                all(type(n) in (int, float) and -1e6 <= n <= 1e6 for n in numbers), f'{keys} 需有效数值'
            )
            if not length:
                require(value > 0, f'{keys} 需正值')
            if value not in choices[keys]:
                choices[keys].append(value)

    if alternatives or 'clear' in options:
        axis(('process', 'clear'), alternatives or options['clear'])
    for kind in ('bases', 'points', 'speeds'):
        fields = options.get(kind, {})
        require(isinstance(fields, dict), f'search.{kind} 需按名称指定候选值')
        for key, values in sorted(fields.items()):
            if kind == 'bases':
                require(
                    key in {c['robot'] for c in plan['controllers'].values()},
                    '基座只允许引用已绑定机器人 ' + key,
                )
                axis(('layout', key, 'pose'), values, 4)
            elif kind == 'points':
                require(key in raw.get('points', {}), '无此自定义路径点 ' + key)
                axis(('points', key, 'xyz'), values, 3)
            else:
                # Resolve IDs against the source tree, before repeat/when expansion.
                role, *names = key.split('/')
                require(names and role in raw.get('tasks', {}), '速度需用 任务/动作 ID 指定 ' + key)
                keys = ('tasks', role)
                task = raw['tasks'][role]
                for name in names:
                    index = next(
                        (i for i, a in enumerate(task.get('actions', [])) if a['id'] == name), None
                    )
                    require(index is not None, '找不到动作 ' + key)
                    keys += ('actions', index)
                    task = task['actions'][index]
                require(
                    task['op'] in ('linear', 'joint') and 'speed' in task,
                    '仅调节显式直线或关节动作速度 ' + key,
                )
                axis((*keys, 'speed'), values)
    require(math.prod(map(len, choices.values())) <= 256, '含原值的候选组合超过 256，缩小搜索范围')
    return choices


def _variants(raw, choices):
    for values in product(*choices.values()):
        edited, changes = deepcopy(raw), {}
        for keys, value in zip(choices, values):
            field = edited
            for k in keys[:-1]:
                field = field[k]
            if value != field[keys[-1]]:
                changes['.'.join(map(str, keys))] = value
                field[keys[-1]] = value
        yield edited, changes


def attempts(path, out, alternatives=None, *, search=None):
    path, out = Path(path), Path(out)
    alternatives = list(alternatives or [])
    original = digest(path)
    raw = load(path)
    require(isinstance(raw, dict) and raw.get('version') != 2, 'preflight 仅适用于 RobotStudio 原生规划')
    plan = validate(raw, path.parent, check_schedule=False)
    options = load(search) if search is not None else {}
    choices = _choices(raw, plan, alternatives, options)
    require(digest(path) == original, '试算前规划变化')
    out.mkdir(parents=True, exist_ok=False)
    trials = []
    result = dict(
        ok=False,
        status='blocked',
        delivered=False,
        source=original,
        attempts=trials,
        allowed={'.'.join(map(str, keys)): values[1:] for keys, values in choices.items()},
        ranking=['warnings', 'estimate_ms', 'changed_fields', 'index'],
        selected=None,
    )
    best = None
    for i, (candidate, changes) in enumerate(_variants(raw, choices)):
        folder = out / f'pass-{i}'
        folder.mkdir()
        trial = folder / 'plan.json'
        _copy_assets(raw, path, folder)
        if i:
            _write(trial, candidate)
        else:
            shutil.copyfile(path, trial)
            require(digest(trial) == original, '原规划副本不符')
        fingerprint = digest(trial)
        try:
            p = read_plan(trial, check_schedule=False)
        except ValueError as exc:
            if not i:
                raise
            report = dict(
                ok=False,
                status='invalid',
                delivered=False,
                first_unmet=dict(
                    code='invalid_candidate',
                    reason=str(exc),
                    suggestion='核对候选参数、动作速度和工件净空',
                ),
            )
        else:
            report = simulate(p)
        require(digest(path) == original and digest(trial) == fingerprint, '推演期间规划变化')
        report['plan'] = fingerprint
        record = folder / 'preflight.json'
        _write(record, report)
        warnings = report.get('warnings', [])
        eligible = report.get('eligible', False)
        risk = next((w for w in warnings if w['code'] == 'time_risk'), None)
        score = (
            [sum(w['count'] for w in warnings), report.get('estimate_ms'), len(changes), i]
            if eligible
            else None
        )
        trials.append(
            dict(
                clear_mm=candidate['process']['clear'],
                changes=changes,
                eligible=eligible,
                score=score,
                estimate_ms=report.get('estimate_ms'),
                plan=str(trial.relative_to(out)),
                sha256=fingerprint,
                report=str(record.relative_to(out)),
                report_sha256=digest(record),
                ok=report['ok'],
                status=report['status'],
                first_unmet=report.get('first_unmet', risk),
                warnings=len(warnings),
            )
        )
        if eligible and (best is None or score < best):
            best = score
            result.update(
                ok=True,
                status='prechecked',
                selected=trials[-1]['plan'],
                selected_sha256=fingerprint,
                score=score,
                pending=report['pending'],
                warnings=report['warnings'],
            )
    for row in trials:
        require(
            digest(out / row['plan']) == row['sha256']
            and digest(out / row['report']) == row['report_sha256'],
            '试算副本或报告已变化，停止选优',
        )
    if not result['ok']:
        result['first_unmet'] = trials[0]['first_unmet']
        if any(t['ok'] for t in trials):
            result['status'] = 'review'
    _write(out / 'run.json', result)
    return result
