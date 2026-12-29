"""重开 PBIX 采集缓存，或按原始行和当前输入离线复判。"""

import json
from decimal import Decimal
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from sys import float_info

from .desktop import run_desktop
from .fingerprints import fingerprint, input_files, snapshot
from .readback import unique_keys
from .requirements import prepare_requirements, assess_requirements
from .spec import _load_spec


def _number(value):
    return type(value) in (int, float) and -float_info.max <= value <= float_info.max


def _json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=unique_keys)


def _load_checks(path):
    data = _json(path)
    if not isinstance(data, dict) or not isinstance(data.get('checks'), list) or not data['checks']:
        raise ValueError('配置需要非空 checks 数组')
    if set(data) - {'checks', 'spec', 'requirements', 'modelContract', 'workbook', 'pagePlan'}:
        raise ValueError('检查配置含未知字段')
    for key in ('spec','workbook','pagePlan'):
        if key in data and (not isinstance(data[key], str) or not data[key].strip()):
            raise ValueError(f'{key} 需要文件路径')
    if 'modelContract' in data:
        contract = data['modelContract']
        if (not isinstance(contract,dict) or contract.keys() - {'tablesCount','relationshipsCount','relationships'}
                or any(type(v) is not int or v < 0 for k,v in contract.items() if k.endswith('Count'))
                or not isinstance(contract.get('relationships',[]),list)):
            raise ValueError('modelContract 需要非负计数和关系数组')
        for rel in contract.get('relationships',[]):
            if (not isinstance(rel,dict) or set(rel) != {'from','to','active'} or type(rel['active']) is not bool
                    or not all(isinstance(rel[k],str) and rel[k] for k in ('from','to'))):
                raise ValueError('关系需要 from、to 和布尔 active')
    seen = set()
    for i, check in enumerate(data['checks']):
        label = f'checks[{i}]'
        if not isinstance(check, dict) or set(check) - {'name', 'dax', 'expected', 'absTol', 'relTol', 'columnOrder', 'columnTolerance'}:
            raise ValueError(f'{label} 格式错误或含有未知字段')
        for key in ('name', 'dax'):
            if not isinstance(check.get(key), str) or not check[key].strip():
                raise ValueError(f'{label}.{key} 必须是非空字符串')
        if check['name'] in seen:
            raise ValueError(f'{label} 查询名称重复')
        seen.add(check['name'])
        expected = check.get('expected')
        if not isinstance(expected, list) or any(not isinstance(r, dict) or not r for r in expected):
            raise ValueError(f'{label}.expected 必须是行对象数组')
        if 'columnOrder' in check:
            cols = check['columnOrder']
            if (not isinstance(cols, list) or not cols or not all(isinstance(c,str) and c for c in cols)
                    or len(set(cols)) != len(cols) or any(set(r) != set(cols) for r in expected)):
                raise ValueError(f'{label}.columnOrder 需要完整列名顺序')
        for row in expected:
            if row.keys() != expected[0].keys() or any(
                    v is not None and not isinstance(v, (str, bool)) and not _number(v) for v in row.values()):
                raise ValueError(f'{label}.expected 各行须包含相同列，值须为 JSON 标量')
        rules = check.get('columnTolerance', {})
        columns = check.get('columnOrder', expected[0] if expected else [])
        if not isinstance(rules, dict) or rules.keys() - set(columns):
            raise ValueError(f'{label}.columnTolerance 需要已声明列名')
        for col, rule in rules.items():
            if (not isinstance(rule, dict) or not rule or rule.keys() - {'absTol', 'relTol'}
                    or any(r[col] is not None and not _number(r[col]) for r in expected)):
                raise ValueError(f'{label}.{col} 需要数值列及明确的容差')
        for rule in [check, *rules.values()]:
            for key in ('absTol', 'relTol'):
                value = rule.get(key, 0)
                if not _number(value) or value < 0 or (key == 'relTol' and value >= 1):
                    raise ValueError(f'{label}.{key} 容差无效')
    return data


def numeric_match(a, b, check, column):
    if type(a) is int and type(b) is int:
        return a == b
    rule = check.get('columnTolerance', {}).get(column)
    if rule is None:
        rule = {'absTol': 1e-9, 'relTol': 1e-9, **check}
    absolute = Decimal(str(rule.get('absTol', 0)))
    relative = Decimal(str(rule.get('relTol', 0)))
    left, right = Decimal(str(a)), Decimal(str(b))
    return abs(left-right) <= max(absolute, relative * max(abs(left), abs(right)))


def _differences(check, rows):
    expected = check['expected']
    if len(rows) != len(expected):
        yield f'行数预期 {len(expected)}，实际 {len(rows)}'
    for i, (want, got) in enumerate(zip(expected, rows), 1):
        if want.keys() != got.keys():
            yield f'第 {i} 行列名不符，缺失 {sorted(want.keys()-got.keys())}，多出 {sorted(got.keys()-want.keys())}'
        for key in sorted(want.keys() & got.keys()):
            a, b = want[key], got[key]
            if _number(a) and _number(b):
                match = numeric_match(a, b, check, key)
            else:
                match = type(a) is type(b) and a == b
            if not match:
                yield f'第 {i} 行 {key} 预期 {a!r}，实际 {b!r}'


def _query(pbix, checks, capture):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        queries = [{'name': c['name'], 'dax': c['dax']} for c in checks]
        (folder / 'queries.json').write_text(json.dumps(queries, ensure_ascii=False), encoding='utf-8')
        try:
            run_desktop(pbix.resolve(), 'query', query_dir=folder, timeout=155 + 50 * len(checks))
        finally:
            version = folder / 'desktop-version.txt'
            if version.is_file():
                capture['desktopVersion'] = version.read_text(encoding='utf-8-sig').strip()
            if (folder/'model.json').is_file():
                capture['model'] = _json(folder/'model.json')
        return _json(folder / 'results.json')


def _definition(check):
    return {'absTol': 1e-9, 'relTol': 1e-9, **check}


def _result(check, result, replay):
    name = check['name']
    if not isinstance(result, dict) or result.get('name') != name:
        raise ValueError(f'查询缺失或顺序不符，预期 {name}')
    if result.get('failed') is True:
        raise ValueError(f'查询 {name} 执行失败，请在 Desktop 中检查 DAX 和数据源')
    definition = _definition(check)
    if replay:
        # JSON 标量须区分 true 与 1，行对象的键顺序不影响判定。
        stored = {k: result[k] for k in definition if k in result}
        if json.dumps(stored, sort_keys=True) != json.dumps(definition, sort_keys=True):
            raise ValueError(f'查询 {name} 的 DAX、预期或容差与配置不符')
    columns, rows = result.get('columns'), result.get('rows')
    if (not isinstance(columns, list) or not columns or not all(isinstance(k, str) and k for k in columns)
            or len(set(columns)) != len(columns) or not isinstance(rows, list)):
        raise ValueError(f'查询 {name} 缺少有效的列或返回行')
    keys = set(columns)
    for i, row in enumerate(rows, 1):
        if (not isinstance(row, dict) or row.keys() != keys or any(
                v is not None and not isinstance(v, (str, bool)) and not _number(v) for v in row.values())):
            raise ValueError(f'查询 {name} 第 {i} 行与结果列不一致或含无效值')
    errors = list(_differences(check, rows))
    if 'columnOrder' in check and columns != check['columnOrder']:
        errors.insert(0, f"列顺序预期 {check['columnOrder']}，实际 {columns}")
    return {**definition, 'columns': columns, 'rows': rows, 'passed': not errors, 'errors': errors}


def _fail(report, stage, message):
    report.update(passed=False, failedStep=stage, error=message)
    if 'allPassed' in report:
        report['allPassed'] = False


def _capture_error(exc):
    # PowerShell 的 stderr 可能回显环境、文件内容或连接字符串，只公开已知诊断。
    text = str(exc)
    if text in ('无本地模型', 'Desktop 不可用', '操作原生 PBIX 需要 Windows、PowerShell 7 和 Power BI Desktop。'):
        return text
    if '超时' in text:
        return 'Desktop 查询超时，请检查本地模型和响应状态'
    return 'Desktop 采集失败，请检查报表是否能打开、本地模型和查询权限'


def _load_capture(path, report):
    report['evidenceFile'] = fingerprint(path)
    old = _json(path)
    if (not isinstance(old, dict) or type(old.get('reportVersion')) is not int or old['reportVersion'] != 1
            or old.get('mode') != 'verify' or not isinstance(old.get('files'), dict)):
        raise ValueError('旧版或非采集报告，缺少可核对的文件指纹，请重新采集')
    if 'failedStep' in old or 'error' in old:
        raise ValueError('采集未完成或已作废，请重新采集')
    capture = old.get('capture')
    if (not isinstance(capture, dict) or capture.get('refreshed') is not False or
            not all(isinstance(capture.get(k), str) and capture[k].strip() for k in ('desktopVersion', 'capturedAt'))):
        raise ValueError('缺少刷新前的采集环境记录，请重新采集')
    if datetime.fromisoformat(capture['capturedAt']).tzinfo is None:
        raise ValueError('采集时间缺少时区，请重新采集')
    report['capture'] = {k: capture[k] for k in ('desktopVersion', 'capturedAt', 'refreshed')}
    if 'model' in capture:
        report['capture']['model'] = capture['model']
    return old


def _changed(left, right):
    return sorted((left.keys() ^ right.keys()) | {key for key in left.keys() & right.keys() if left[key] != right[key]})


def _prepare(report, pbix, config, observations, old, bundled=None):
    # 在解析检查配置和规格之前记录身份，防止解析后文件被替换。
    files = report['files']
    files['checks'] = fingerprint(config)
    if old is not None and files['checks'] != old['files'].get('checks'):
        _fail(report, 'fingerprint', '检查文件指纹过期，请重新采集')
        return
    data = _load_checks(config)
    spec_path = spec = None
    if 'spec' in data:
        spec_path = config.parent / data['spec']
        files['spec'] = fingerprint(spec_path)
        if old is not None and files['spec'] != old['files'].get('spec'):
            _fail(report, 'fingerprint', '规格文件 spec 指纹过期，请重新采集')
            return
        _, spec = _load_spec(spec_path)
    paths = input_files(pbix, config, observations, spec_path, spec)
    for key in ('workbook','pagePlan'):
        if key in data:
            paths[key] = config.parent / data[key] if bundled is None else bundled[key]
    if 'modelContract' in data:
        report['modelContract'] = data['modelContract']
    if 'pagePlan' in paths:
        from .pages import load_plan
        report['pagePlan'] = load_plan(paths['pagePlan'])
        report['pages'] = {'status':'待验','errors':[]}
    for key, path in paths.items():
        if key not in files:
            files[key] = fingerprint(path)
    if old is not None:
        changed = _changed(files, old['files'])
        if changed:
            _fail(report, 'fingerprint', f'文件指纹过期或缺失 {", ".join(changed)}，请重新采集')
            return
    if observations is not None:
        doc = _json(observations)
        if isinstance(doc, dict) and 'pageEvidence' in doc:
            report['pages'] = {'status': '待验', 'errors': []}
            page_data = doc['pageEvidence']
            if (not isinstance(page_data, dict) or page_data.get('errors') or not doc.get('steps') or 'requirements' not in data or
                    doc.get('pbixSha256') != files['pbix']['sha256']):
                observations = None
    plan = prepare_requirements(data, spec, pbix, observations, digest=files['pbix']['sha256'], replay=old is not None)
    return paths, data['checks'], plan


def _assess(report, pbix, checks, plan, old, observations):
    if old is None:
        report['capture'] = {'capturedAt': datetime.now(timezone.utc).isoformat(),
                             'desktopVersion': None, 'refreshed': False}
        try:
            results = _query(pbix, checks, report['capture'])
            if not report['capture']['desktopVersion']:
                raise ValueError('缺少 Desktop 版本')
        except (ValueError, OSError) as exc:
            _fail(report, 'desktop', _capture_error(exc))
            results = None
    else:
        results = old.get('checks')
    if 'error' not in report:
        if not isinstance(results, list) or len(results) != len(checks):
            _fail(report, 'results', '查询结果缺项或数量不符')
        else:
            issues = []
            for check, result in zip(checks, results):
                try:
                    report['checks'].append(_result(check, result, old is not None))
                except ValueError as exc:
                    issues.append(str(exc))
            if issues:
                _fail(report, 'results', '，'.join(issues))
            else:
                report['passed'] = all(r['passed'] for r in report['checks'])
    # Desktop 查询可能很慢。在汇总前才核对实际截图，避免使用查询期间被替换的文件。
    if 'pages' in report:
        from .pages import page_issues
        try:
            if not observations:
                raise ValueError('缺少必验页面记录')
            doc = _json(observations)
            errors = page_issues(doc, observations.parent, pbix)
            if not isinstance(doc, dict) or not isinstance(doc.get('pageEvidence'), dict):
                raise ValueError('缺少有效的页面记录')
            if 'pagePlan' in report and doc['pageEvidence'].get('plan') != report['pagePlan']:
                errors.append('页面计划与采集记录不符')
            if doc.get('pbixSha256') != report['files']['pbix']['sha256']:
                errors = ['页面证据与 PBIX 指纹不符']
        except (ValueError, OSError) as exc:
            errors = [f'操作记录不可读 {exc}']
        report['pages'] = {'status': '待验' if errors else '已采集', 'errors': errors}
        if not errors:
            evidence = doc['pageEvidence']
            full = set(evidence['plan'].get('fullTables', []))
            partial = sorted({f"{frame['page']}/{v}" for frame in evidence['frames']
                              for v, data in frame.get('detail', {}).items() if data['scroll'] or data['cut']} - full)
            if full:
                report['pages']['fullTables'] = sorted(full)
            if evidence['plan'].get('expectedEmpty'):
                report['pages']['expectedEmpty'] = evidence['plan']['expectedEmpty']
            if partial:
                report['pages']['visibleOnly'] = partial
        if errors:
            for row in plan:
                if row['type'] == 'interaction':
                    row.pop('note', None)
                    row.update(actual=None, evidence=None, status='需人工确认')
    if plan:
        assess_requirements(plan, pbix, report)
    if 'modelContract' in report or 'model' in report['capture']:
        from .native import model_errors
        try:
            report['modelErrors'] = model_errors(report['capture'].get('model'), report.get('modelContract', {}))
        except (KeyError, TypeError, AttributeError):
            report['modelErrors'] = ['模型证据不完整']
    if report.get('pages', {}).get('errors') or report.get('modelErrors'):
        report['passed'] = False
        if plan:
            report['allPassed'] = False


def verify_model(pbix, config, output=None, *, observations=None, evidence=None, bundled=None):
    if not pbix.is_file() or pbix.suffix.lower() != '.pbix':
        raise ValueError(f'需要已有的 PBIX 文件 {pbix}')
    if output and (output.exists() or output.is_symlink()):
        raise ValueError(f'验收报告路径已存在 {output}')
    report = {'source': str(pbix.resolve()), 'passed': False, 'checks': [], 'reportVersion': 1,
              'mode': 'verify' if evidence is None else 'recheck', 'files': {}}
    try:
        old = _load_capture(evidence, report) if evidence is not None else None
        inputs = _prepare(report, pbix, config, observations, old, bundled)
    except (ValueError, OSError) as exc:
        if evidence is None:
            raise
        _fail(report, 'evidence', f'证据不足，{exc}')
        inputs = None
    if inputs:
        paths, checks, plan = inputs
        _assess(report, pbix, checks, plan, old, observations)
        try:
            changed = _changed(report['files'], snapshot(paths))
            if evidence is not None and report['evidenceFile'] != fingerprint(evidence):
                changed.append('evidence')
        except (OSError, ValueError):
            changed = ['文件不可读']
        if changed:
            _fail(report, 'fingerprint', f'验收期间文件变化 {", ".join(changed)}，本次结果作废')
    if output:
        with output.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
    return report
