"""从数据源复算，按需对照原始版本、验收预期及指定 PBIX 的缓存读数。"""

import json
from datetime import datetime
from decimal import Decimal, DecimalException, localcontext

from .fingerprints import snapshot, spec_files
from .excel import read_excel, workbook_path
from .metrics import delta, evaluate, group_changes
from .readback import unique_keys
from .source_data import Pending, Sources, changed_rows, name, obj
from .spec import _load_spec
from .verify import _changed, _load_capture, _load_checks, _result, numeric_match


def _decimal(text):
    try:
        value = Decimal(text)
        if value.is_finite() and (not value or -324 <= value.adjusted() <= 308):
            return value if value else Decimal(0)
    except DecimalException:
        pass
    raise ValueError('JSON 数值非有限或指数超出可复算范围')


def _read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'), parse_float=_decimal,
                      parse_constant=_decimal, object_pairs_hook=unique_keys)


def _public(value):
    if isinstance(value, dict):
        return {k: _public(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_public(v) for v in value]
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else format(value, 'f')
    return value


def _matches(actual, expected, check, column):
    diff = delta(actual, expected)
    if diff is None:
        if isinstance(actual, datetime):
            actual = _public(actual)
        return type(actual) is type(expected) and actual == expected
    if column not in check.get('columnTolerance', {}):
        # 旧复算方案保留严格的默认值，避免放宽既有财务验收。
        if actual == int(actual) and expected == int(expected):
            return actual == expected
        check = {'relTol': 0, **check}
    return numeric_match(actual, expected, check, column)


def _compare(query, check, reference):
    # 先按分组配对，再检查顺序。对照少一个产品时，其余产品不应产生虚假的金额偏差。
    labels = query['groupBy']

    def identity(row):
        return tuple(v.isoformat() if isinstance(v, datetime) else v for v in (row[k] for k in labels))

    differences = []
    pairs = {}
    for i, row in enumerate(reference, 1):
        missing = sorted(set(labels) - row.keys())
        if missing:
            differences.append({'referenceRow': i, 'error': f'对照缺少分组列 {missing}'})
        elif identity(row) in pairs:
            differences.append({'referenceRow': i, 'error': '对照分组重复', 'reference': row})
        else:
            pairs[identity(row)] = (i, row)
    previous = 0
    for i, group in enumerate(query['groups'], 1):
        detail = {'row': i, 'group': group['group'], 'table': group['table'], 'lines': group['lines']}
        match = pairs.pop(identity(group['group']), None)
        if match is None:
            differences.append({**detail, 'error': '对照缺行', 'computed': group['values']})
            continue
        number, other = match
        detail['referenceRow'] = number
        if number < previous:
            differences.append({**detail, 'error': '分组顺序不符'})
        previous = number
        current = {**group['group'], **group['values']}
        for col in sorted(current.keys() | other.keys()):
            origin = group['sources'].get(col, {})
            if col not in current or col not in other:
                differences.append({**detail, **origin, 'field': col, 'error': '复算缺列' if col not in current else '对照缺列'})
            elif not _matches(current[col], other[col], check, col):
                differences.append({**detail, **origin, 'field': col, 'computed': current[col], 'reference': other[col],
                                    'delta': delta(current[col], other[col])})
    for number, row in pairs.values():
        differences.append({'referenceRow': number, 'group': {k: row[k] for k in labels},
                            'table': query['table'], 'lines': [], 'error': '复算缺行', 'reference': row})
    return {'passed': not differences, 'differences': differences}


def _desktop_rows(capture, files, checks, section):
    old = _load_capture(capture, section)
    # 页面操作不属于本命令的对照范围。检查其余输入，禁止混用别版报表的查询行。
    expected = {k: v for k, v in files.items() if k in ('pbix', 'checks', 'workbook', 'pagePlan')}
    if 'spec' in checks:
        expected.update({k:v for k,v in files.items() if k == 'spec' or k.startswith('csv:')})
    changed = _changed(expected, {k: v for k, v in old['files'].items() if k != 'observations'})
    if changed:
        raise ValueError(f'采集文件指纹不符 {changed}')
    results = old.get('checks')
    if not isinstance(results, list) or len(results) != len(checks['checks']):
        raise ValueError('采集报告缺少查询行')
    for q, result in zip(checks['checks'], results):
        _result(q, result, True)
    # 与 verify 共用原有的报告校验，再从原始 JSON 取十进制行，避免先经 float 舍入。
    return {r['name']: r['rows'] for r in _read(capture)['checks']}


def _compare_checks(report, spec, config, capture):
    data = _load_checks(config)
    if 'spec' in data and (config.parent / data['spec']).resolve() != spec.resolve():
        raise ValueError('checks 的 spec 必须指向本次复算规格')
    checks = data['checks']
    if {q['name'] for q in checks} != report['queries'].keys():
        raise ValueError('复算方案与 checks 的查询名必须一一对应')
    report['expected'] = {}
    desk = report['desktop']
    cached = None
    if capture:
        try:
            if 'spec' not in data and ('workbook' not in data or 'excel' not in report):
                raise ValueError('采集配置需绑定复算规格或本次 Excel 工作簿')
            cached = _desktop_rows(capture, report['files'], data, desk)
            desk.update(status='已对照', queries={})
        except (ValueError, OSError) as exc:
            desk.update(status='证据无效', error=str(exc))
            report['errors'].append(str(exc))
    for check in _read(config)['checks']:
        label = check['name']
        query = report['queries'][label]
        if 'groups' not in query:
            if cached:
                desk['status'] = '对照未完成'
            continue
        for section, ref in [('expected', check['expected']), ('desktop', cached[label] if cached else None)]:
            if ref is None:
                continue
            comparison = _compare(query, check, ref)
            target = desk['queries'] if section == 'desktop' else report['expected']
            target[label] = comparison
            if not comparison['passed']:
                report['errors'].append(f'{section} 与原始行复算不符 {label}')


def _calculate(source, queries, report, baseline):
    report.update(coverage=source.coverage, errors=source.errors.copy(), pending=source.pending.copy(), queries={})
    if baseline:
        report['pending'].extend(f'基准 {msg}' for msg in baseline.pending)
        report['errors'].extend(f'基准 {msg}' for msg in baseline.errors)
        if source.tables.keys() != baseline.tables.keys():
            report['errors'].append('基准与当前表集合不符')
        changes = list(changed_rows(baseline, source))
        report['baseline'] = {'rows': changes, 'queries': {}, 'coverage': baseline.coverage}
        if changes:
            report['errors'].append(f'与基准相比有 {len(changes)} 条原始行变化')
    for label, query in queries.items():
        entry = report['queries'][name(label, '查询名')] = {}
        try:
            entry['groups'] = evaluate(source, query)
            entry.update(table=query['table'], groupBy=list(query.get('groupBy', {})))
            if baseline:
                diff = list(group_changes(evaluate(baseline, query), entry['groups']))
                if diff:
                    report['baseline']['queries'][label] = diff
                    report['errors'].append(f'{label} 分组结果变化')
        except Pending as exc:
            entry['pending'] = str(exc)
            report['pending'].append(f'{label} {exc}')


def recalculate(spec, plan, *, baseline=None, checks=None, pbix=None, capture=None, report=None):
    if bool(pbix) != bool(capture) or (capture and not checks):
        raise ValueError('对照 Desktop 必须同时提供 --checks、--pbix 和 --capture')
    if report and (report.exists() or report.is_symlink()):
        raise ValueError(f'复算报告已存在 {report}')
    paths = {'spec': spec, 'plan': plan}
    for label, path in [('baseline', baseline), ('checks', checks), ('pbix', pbix), ('capture', capture)]:
        if path:
            paths[label] = path
    initial = snapshot(paths)
    config = obj(_read(plan), '复算方案', {'tables', 'queries'})
    options = obj(config.get('tables', {}), 'tables')
    queries = obj(config.get('queries'), 'queries')
    if not queries:
        raise ValueError('queries 不能为空')
    specs, traces = {}, {}
    for prefix, path in [('', spec), ('baseline:', baseline)]:
        if path:
            sp, data = _load_spec(path, parse_float=_decimal, parse_constant=_decimal, object_pairs_hook=unique_keys)
            specs[prefix] = data
            if 'workbook' in data:
                paths[prefix+'workbook'] = workbook_path(sp, data)
            paths.update({prefix + k: v for k, v in spec_files(sp, data).items() if k != 'spec'})
    if checks:
        settings = _load_checks(checks)
        for key in ('workbook', 'pagePlan'):
            if key in settings:
                attachment = checks.parent / settings[key]
                if key in paths and not paths[key].samefile(attachment):
                    raise ValueError('checks 工作簿与复算映射不符')
                paths[key] = attachment
    files = snapshot(paths)
    if any(files[k] != v for k, v in initial.items()):
        raise ValueError('读取期间输入发生变化')
    result = {'mode': 'recalc', 'files': files, 'desktop': {'status': '未提供'}}
    try:
        with localcontext() as context:
            # 两个 double 相乘的十进制指数约覆盖 -648 到 616。先保留整个跨度，再单独舍入比率。
            context.prec = 1400
            for prefix, data in specs.items():
                if 'workbook' in data:
                    specs[prefix], traces[prefix] = read_excel(paths[prefix+'workbook'], data)
                    result[prefix+'excel'] = traces[prefix]
            current = Sources(specs[''], options, traces.get(''))
            old = Sources(specs['baseline:'], options, traces.get('baseline:')) if baseline else None
            _calculate(current, queries, result, old)
            if checks:
                _compare_checks(result, spec, checks, capture)
    except DecimalException as exc:
        raise ValueError('复算数值超出可处理范围') from exc
    changed = _changed(files, snapshot(paths))
    if changed:
        result['errors'].append(f'复算期间文件变化 {changed}，结果作废')
    result['passed'] = not (result['errors'] or result['pending'])
    result = _public(result)
    if report:
        with report.open('x', encoding='utf-8') as stream:
            json.dump(result, stream, ensure_ascii=False, allow_nan=False, indent=2)
            stream.write('\n')
    return result
