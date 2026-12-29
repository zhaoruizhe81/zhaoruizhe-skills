"""按内部名对齐报表对象，按原始下标对齐数组。路径采用 JSON Pointer。"""

import json


def _category(parts):
    if parts[0] == 'model':
        return 'model'
    if parts[0] == 'pages':
        parts = parts[4:] if parts[2:3] == ('visuals',) else parts[3:]
        if not parts:
            return 'structure'
    if 'filterConfig' in parts:
        return 'filter'
    if 'sortDefinition' in parts:
        return 'sort'
    if 'categoryAxis' in parts or 'valueAxis' in parts:
        return 'axis'
    if 'visualContainerObjects' in parts and 'title' in parts:
        return 'title'
    if 'queryState' in parts:
        return 'aggregation' if parts[-1] == 'Function' else 'binding'
    if 'pageOrder' in parts or parts[-1] in ('tabOrder', 'z'):
        return 'order'
    if 'position' in parts or parts[-1] in ('width', 'height'):
        return 'position'
    return 'structure'


def _changes(left, right, *, identifier=False, prefix=()):
    groups = {'added': [], 'removed': [], 'changed': []}
    absent = object()

    def walk(a, b, parts, reorder=False):
        # 首次设置轴或标题时，Desktop 可能连同外层格式容器一起写入。
        if parts[-2:-1] == ('visual',) and parts[-1] in ('objects', 'visualContainerObjects', 'query'):
            if a is absent and isinstance(b, dict) and b:
                a = {}
            if b is absent and isinstance(a, dict) and a:
                b = {}
        if isinstance(a, dict) and isinstance(b, dict):
            for key in sorted(a.keys() | b.keys()):
                walk(a.get(key, absent), b.get(key, absent), (*parts, key), reorder)
        elif isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
            # 仅在整个数组是同一组对象的排列时单列为顺序变化。比较仍按原始下标。
            if not reorder and len(a) == len(b) > 1 and a != b:
                reorder = sorted(json.dumps(x, sort_keys=True) for x in a) == sorted(
                    json.dumps(x, sort_keys=True) for x in b)
            for i in range(max(len(a), len(b))):
                walk(a[i] if i < len(a) else absent, b[i] if i < len(b) else absent, (*parts, str(i)), reorder)
        elif a != b or isinstance(a, bool) != isinstance(b, bool):
            path = ''.join('/' + key.replace('~', '~0').replace('/', '~1') for key in parts)
            category = 'identifier' if identifier else 'order' if reorder else _category(parts)
            entry = dict(path=path, category=category)
            if a is not absent:
                entry['before'] = a
            if b is not absent:
                entry['after'] = b
            kind = 'added' if a is absent else 'removed' if b is absent else 'changed'
            groups[kind].append(entry)

    walk(left, right, prefix)
    return groups


def compare_reports(before, after, expected=()):
    from .inspection import inspect_structure

    if any(not path.startswith('/') for path in expected):
        raise ValueError('--expect 应为 / 开头的完整变化路径')
    a, b = inspect_structure(before), inspect_structure(after)
    review = []
    keys = ('report', 'pagesMetadata', 'pages', 'otherDefinitions')
    left, right = ({k: item[k] for k in keys} for item in (a, b))
    old, new = a['model'], b['model']
    if old['status'] == new['status'] == 'read':
        left['model'], right['model'] = old, new
        model_status = 'definition'
    elif all(m['binary'] and m['binary']['size'] for m in (old, new)):
        if old['binary'] == new['binary']:
            model_status = 'binaryEqual'
        else:
            model_status = 'binaryChanged'
            review.append('DataModel 字节变化，需复核模型与 DAX，不能据此判断业务计算变化')
    else:
        model_status = 'unknown'
        review.append('模型定义不可对照，请另行核对模型')

    changes = _changes(left, right)
    paths = {entry['path'] for entries in changes.values() for entry in entries}
    unexpected = sorted(paths - set(expected))
    missing = sorted(set(expected) - paths)
    if unexpected:
        review.append('存在未声明的变化')
    if missing:
        review.append('预期变化未出现')
    if a['errors'] or b['errors']:
        review.append('存在绑定或布局错误')

    def source(item):
        data = {key: item[key] for key in ('project', 'format', 'errors', 'warnings')}
        data['model'] = {k: v for k, v in item['model'].items() if k != 'definition'}
        return data

    ids = None
    if a['format'] == b['format'] == 'pbip' and model_status == 'definition':
        ids = _changes(a['identifiers'], b['identifiers'], identifier=True)
    return dict(schemaVersion=1, before=source(a), after=source(b), changes=changes,
                identifiers=ids, modelComparison=model_status,
                unexpected=unexpected, missing=missing, review=review, passed=not review)
