"""读取 PBIR 的真实投影。名称可以改写，不能由 queryRef 反推表达式。"""

from .visuals import AGG_LABEL, ROLES, missing_role


def _field(expr):
    function = None
    if isinstance(expr, dict) and set(expr) == {'Aggregation'}:
        agg = expr['Aggregation']
        function = agg.get('Function') if isinstance(agg, dict) else None
        if type(function) is not int or function not in AGG_LABEL:
            raise ValueError(f'Aggregation.Function={function!r}')
        expr = agg.get('Expression')
    if not isinstance(expr, dict) or len(expr) != 1:
        raise ValueError('field 应含一个表达式')
    kind, member = next(iter(expr.items()))
    if kind not in ('Column', 'Measure', 'Hierarchy') or not isinstance(member, dict):
        raise ValueError(kind)
    if function is not None and kind != 'Column':
        raise ValueError(f'Aggregation.Expression.{kind}')
    key = 'Hierarchy' if kind == 'Hierarchy' else 'Property'
    try:
        expression = member['Expression']
        source = expression['SourceRef']['Entity']
        name = member[key]
    except (KeyError, TypeError):
        raise ValueError(f'{kind} 缺少 SourceRef.Entity 或 {key}') from None
    if set(expression) != {'SourceRef'}:
        raise ValueError(f'{kind}.Expression 含其他表达式')
    if not all(isinstance(s, str) and s.strip() for s in (source, name)):
        raise ValueError(f'{kind} 的实体或成员名无效')
    return source, kind, name, function


def read_bindings(page, name, visual, *, native=False):
    """返回按角色和原始数组下标定位的记录与问题，单项失败也保留其位置。"""
    rows, issues = [], []
    seen = {}
    kind = visual.get('visualType')
    if not isinstance(kind, str) or not kind:
        issues.append('缺 visualType')
        kind = '?'
    elif kind == 'funnelChart':
        issues.append('旧类型 funnelChart，原生类型应为 funnel')
        kind = 'funnel'
    elif kind not in ROLES and kind != 'image':
        issues.append(f'未登记类型 {kind}，角色待核对')
    query = visual.get('query', {'queryState': {}})
    state = query.get('queryState') if isinstance(query, dict) else None
    if not isinstance(state, dict):
        return rows, ['queryState 缺失或无效']
    if problem := missing_role(kind, state):
        issues.append(problem)
    for role, group in state.items():
        if role == 'Legend':
            issues.append('角色 Legend 应为 Series')
        elif kind in ROLES and role not in ROLES[kind]:
            issues.append(f'{kind} 无角色 {role}')
        items = group.get('projections') if isinstance(group, dict) else None
        if not isinstance(items, list) or not items:
            issues.append(f'{kind} 的 {role}.projections 应为非空数组')
            continue
        for i, item in enumerate(items):
            where = f'queryState.{role}.projections[{i}]'
            if not isinstance(item, dict):
                item = {}
            row = dict(page=page, visual=name, role=role, index=i, entity=None, kind=None,
                       field=None, function=None, active=item.get('active'),
                       queryRef=item.get('queryRef'), nativeQueryRef=item.get('nativeQueryRef'))
            rows.append(row)
            if 'displayName' in item:
                row['displayName'] = item['displayName']
            for key in ('queryRef', 'nativeQueryRef'):
                if key not in item:
                    continue
                label = item.get(key)
                if not isinstance(label, str) or not label.strip():
                    issues.append(f'{where}.{key} 缺失或为空')
                    continue
                identity = key, label.strip().casefold()
                if identity in seen:
                    issues.append(f'{key} 冲突 {seen[identity]} 与 {where}')
                seen[identity] = where
            try:
                row['entity'], row['kind'], row['field'], row['function'] = _field(item.get('field'))
            except ValueError as exc:
                row['unresolved'] = str(exc)
                issues.append(f'{where}.field 待解析：{exc}')
            if 'active' in item and type(item['active']) is not bool:
                issues.append(f'{where}.active 应为布尔值')
            elif (kind == 'tableEx' and role == 'Values' and row['active'] is not True
                  and not (native and 'active' not in item)):
                issues.append(f'{where}.active: 期望 True，实际 {row["active"]!r}')
            if kind == 'slicer' and (row['kind'] != 'Column' or row['function'] is not None):
                issues.append(f'{where}: 切片器必须绑定纯列')
            if kind == 'funnel' and role == 'Y' and row['kind'] != 'Measure' and row['function'] is None:
                issues.append(f'{where}: 漏斗人数应为度量值或聚合列')
    return rows, issues


def describe(row):
    prefix = f"{row['page']}/{row['visual']} {row['role']}.projections[{row['index']}]"
    if 'unresolved' in row:
        field = f"待解析({row['unresolved']})"
    else:
        fn = row['function']
        agg = '-' if fn is None else f'{AGG_LABEL[fn][0]}({fn})'
        field = f"{row['kind']} {row['entity']}[{row['field']}] aggregation={agg}"
    active = '-' if row['active'] is None else str(row['active']).lower()
    return (f"{prefix} {field} active={active} queryRef={row['queryRef']!r} "
            f"nativeQueryRef={row['nativeQueryRef']!r}")
