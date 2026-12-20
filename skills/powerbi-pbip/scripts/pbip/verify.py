"""重开指定 PBIX，按查询顺序核对未刷新模型。"""

import json
import math
import tempfile
from sys import float_info
from pathlib import Path

from .desktop import run_desktop


def _number(value):
    return type(value) in (int, float) and -float_info.max <= value <= float_info.max


def _load_checks(path):
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict) or set(data) != {'checks'} or not isinstance(data['checks'], list) or not data['checks']:
        raise ValueError('配置需要非空 checks 数组')
    seen = set()
    for i, check in enumerate(data['checks']):
        label = f'checks[{i}]'
        if not isinstance(check, dict) or set(check) - {'name', 'dax', 'expected', 'absTol', 'relTol'}:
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
        for row in expected:
            if row.keys() != expected[0].keys() or any(
                    v is not None and not isinstance(v, (str, bool)) and not _number(v) for v in row.values()):
                raise ValueError(f'{label}.expected 各行须包含相同列，值须为 JSON 标量')
        for key in ('absTol', 'relTol'):
            value = check.get(key, 0)
            if not _number(value) or value < 0 or (key == 'relTol' and value >= 1):
                raise ValueError(f'{label}.{key} 容差无效')
    return data['checks']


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
                if type(a) is int and type(b) is int:
                    match = a == b
                else:
                    match = math.isclose(a, b, abs_tol=check.get('absTol', 1e-9), rel_tol=check.get('relTol', 1e-9))
            else:
                match = type(a) is type(b) and a == b
            if not match:
                yield f'第 {i} 行 {key} 预期 {a!r}，实际 {b!r}'


def verify_model(pbix, config, output=None):
    if not pbix.is_file() or pbix.suffix.lower() != '.pbix':
        raise ValueError(f'需要已有的 PBIX 文件 {pbix}')
    if output and (output.exists() or output.is_symlink()):
        raise ValueError(f'验收报告路径已存在 {output}')
    checks = _load_checks(config)
    report = {'source': str(pbix.resolve()), 'passed': False, 'checks': []}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            queries = [{'name': c['name'], 'dax': c['dax']} for c in checks]
            (folder / 'queries.json').write_text(json.dumps(queries, ensure_ascii=False), encoding='utf-8')
            run_desktop(pbix.resolve(), 'query', query_dir=folder, timeout=155 + 50 * len(checks))
            results = json.loads((folder / 'results.json').read_text(encoding='utf-8-sig'))
        if not isinstance(results, list) or len(results) != len(checks):
            raise ValueError('模型返回的查询数量不符')
        for check, result in zip(checks, results):
            if (not isinstance(result, dict) or result.get('name') != check['name'] or
                    not isinstance(result.get('rows'), list) or not all(isinstance(r, dict) for r in result['rows'])):
                raise ValueError(f"查询 {check['name']} 返回格式错误")
            errors = list(_differences(check, result['rows']))
            report['checks'].append({**result, 'passed': not errors, 'errors': errors})
        report['passed'] = all(r['passed'] for r in report['checks'])
    except (ValueError, OSError) as exc:
        report['error'] = str(exc)
    if output:
        with output.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
    return report
