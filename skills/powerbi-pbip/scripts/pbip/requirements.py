"""把查询、最终 PBIR 绑定和外部页面操作记录分别对应到需求。"""

import json
import math
from collections import Counter
from zipfile import BadZipFile, ZipFile

from .bindings import read_bindings
from .model import build_index
from .pbix import _spec_visuals
from .readback import _compare, actual_binding, expected_binding, unique_keys


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _scalar(value):
    return _text(value) or isinstance(value, int) or (isinstance(value, float) and math.isfinite(value))


def _observations(path, pbix, steps, digest, replay):
    data = json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=unique_keys)
    if (not isinstance(data, dict) or set(data) - {'source', 'steps', 'pbixSha256', 'pageEvidence'} or
            not _text(data.get('source')) or not isinstance(data.get('steps'), list)):
        raise ValueError('操作记录需要 source 和 steps 数组')
    if not replay and not (path.parent / data['source']).samefile(pbix):
        raise ValueError('操作记录 source 与当前 PBIX 不一致')
    if not _text(data.get('pbixSha256')) or data['pbixSha256'].lower() != digest:
        raise ValueError('操作记录 pbixSha256 缺失或不符，请对当前 PBIX 重新采集操作证据')
    if not steps and 'pageEvidence' not in data:
        raise ValueError('--observations 需要 interaction 需求')
    records = {}
    order = {name: i for i, name in enumerate(steps)}
    last = -1
    for i, item in enumerate(data['steps']):
        where = f'{path}#/steps/{i}'
        if (not isinstance(item, dict) or set(item) - {'step', 'actual', 'note'} or
                not _text(item.get('step')) or not isinstance(item.get('actual'), dict) or
                ('note' in item and not _text(item['note']))):
            raise ValueError(f'{where} 需要 step 和 actual 对象，可选 note')
        step = item['step']
        if step not in steps or order[step] <= last:
            raise ValueError(f'{where} 步骤未知、重复或乱序 {step}')
        last = order[step]
        for target, value in item['actual'].items():
            if target not in steps[step] or not _scalar(value):
                raise ValueError(f'{where} 未知目标或无效读数 {target}')
            records[step, target] = (value, where, item.get('note'))
    return records


def prepare_requirements(data, spec, pbix, observations, *, digest, replay=False):
    """启动 Desktop 前解析所有引用。数据预期只写在 checks，绑定预期只写在 spec。"""
    if 'requirements' not in data:
        if observations is not None:
            raise ValueError('--observations 需要 requirements 需求表')
        return []
    items = data['requirements']
    if not isinstance(items, list) or not items:
        raise ValueError('requirements 必须是非空数组')
    queries = {c['name']: c['expected'] for c in data['checks']}
    visuals, index = {}, {}
    if spec is not None:
        try:
            visuals = {f'{p}/{v}': obj for (p, v), obj in _spec_visuals(spec).items()}
            index = build_index(spec)
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError(f'spec 目标解析失败 {exc}') from exc
    seen, steps, plan = set(), {}, []
    base = {'id', 'text', 'required', 'target', 'precondition', 'type'}
    for i, item in enumerate(items):
        label = f'requirements[{i}]'
        if (not isinstance(item, dict) or type(item.get('required')) is not bool or
                not all(_text(item.get(k)) for k in base - {'required'})):
            raise ValueError(f'{label} 需要 id、text、required 布尔值、target、precondition、type')
        rid, kind, target = item['id'], item['type'], item['target']
        if rid in seen:
            raise ValueError(f'{label} 需求编号重复 {rid}')
        seen.add(rid)
        if kind not in ('dax', 'binding', 'interaction'):
            raise ValueError(f'{rid} 未知证据类型 {kind}')
        keys = base | {'step', 'expected'} if kind == 'interaction' else base
        if set(item) != keys:
            raise ValueError(f'{rid} 缺失或未知字段 {sorted(set(item) ^ keys)}')
        if kind == 'dax':
            if target not in queries:
                raise ValueError(f'{rid} 未知查询 {target}')
            expected = queries[target]
        elif target not in visuals:
            raise ValueError(f'{rid} 未知视觉 {target}，请核对 spec 和页面名/视觉名')
        elif kind == 'binding':
            try:
                expected = expected_binding(visuals[target], index)
            except (KeyError, ValueError, AttributeError, TypeError) as exc:
                raise ValueError(f'{rid} {target} 绑定预期无效 {exc}') from exc
            if not expected['queryState']:
                raise ValueError(f'{rid} {target} 缺少绑定预期')
        else:
            step, expected = item['step'], item['expected']
            if not _text(step) or not _scalar(expected):
                raise ValueError(f'{rid} 操作步骤或预期值为空或无效')
            if target in steps.setdefault(step, set()):
                raise ValueError(f'{rid} 重复的步骤和目标 {step} {target}')
            steps[step].add(target)
        plan.append({**item, 'expected': expected, 'actual': None, 'evidence': None,
                     'status': '未执行', 'errors': []})
    if not any(row['required'] for row in plan):
        raise ValueError('需求表至少需要一项必验要求')
    if observations is not None:
        records = _observations(observations, pbix, steps, digest, replay)
        for row in plan:
            if row['type'] != 'interaction':
                continue
            record = records.get((row['step'], row['target']))
            if record:
                row['actual'], row['evidence'], note = record
                if note:
                    row['note'] = note
    else:
        for row in plan:
            if row['type'] == 'interaction':
                row['status'] = '需人工确认'
    return plan


def _read_targets(pbix, targets):
    results = {}
    with ZipFile(pbix) as archive:
        names = Counter(archive.namelist())
        for target in targets:
            page, name = target.split('/', 1)
            parent = f'Report/definition/pages/{page}'
            path = f'{parent}/visuals/{name}/visual.json'
            errors = []
            actual = None
            try:
                for file, key in ((f'{parent}/page.json', page), (path, name)):
                    if names[file] != 1:
                        raise ValueError(f'{file} 缺失或重复')
                    node = json.loads(archive.read(file), object_pairs_hook=unique_keys)
                    if not isinstance(node, dict) or node.get('name') != key:
                        raise ValueError(f'{file} 内部名与路径不一致')
                visual = node.get('visual')
                if not isinstance(visual, dict):
                    raise ValueError(f'{path} 缺少视觉定义')
                actual = actual_binding(visual)
                _, errors = read_bindings(page, name, visual)
            except (ValueError, BadZipFile) as exc:
                errors.append(str(exc))
            results[target] = actual, f'{pbix}!/{path}', errors
    return results


def assess_requirements(plan, pbix, report):
    queries = {result['name']: (i, result) for i, result in enumerate(report['checks'])}
    targets = {row['target'] for row in plan if row['type'] != 'dax'}
    try:
        visuals = _read_targets(pbix, targets) if targets else {}
    except (BadZipFile, OSError, RuntimeError) as exc:
        visuals = {key: (None, str(pbix), [str(exc)]) for key in targets}
    for row in plan:
        kind, target = row['type'], row['target']
        if kind == 'dax':
            if target not in queries:
                row['errors'].append(report.get('error', '缺少查询结果'))
                continue
            i, result = queries[target]
            row.update(actual=result['rows'], evidence=f'#/checks/{i}/rows', errors=result['errors'])
        else:
            binding, path, issues = visuals[target]
            row['errors'].extend(issues)
            if kind == 'binding':
                row.update(actual=binding, evidence=path)
            elif issues:
                row['targetEvidence'] = path
            elif not row['evidence']:
                continue
            if row['actual'] is not None:
                _compare(row['errors'], target, row['expected'], row['actual'])
        row['status'] = '失败' if row['errors'] else '通过'

    report['requirements'] = plan
    counts = Counter(row['status'] for row in plan)
    report['summary'] = {s: counts[s] for s in ('通过', '失败', '未执行', '需人工确认')}
    report['pending'] = [{k: row[k] for k in ('id', 'required', 'type', 'target', 'step', 'precondition', 'status') if k in row}
                         for row in plan if row['status'] in ('未执行', '需人工确认')]
    # 未列入需求表的旧 checks 仍保留原有的阻断语义。
    mapped = {row['target'] for row in plan if row['type'] == 'dax'}
    report['passed'] = ('error' not in report and
                        all(r['passed'] for r in report['checks'] if r['name'] not in mapped) and
                        all(row['status'] == '通过' for row in plan if row['required']))
    report['allPassed'] = report['passed'] and counts['通过'] == len(plan)
