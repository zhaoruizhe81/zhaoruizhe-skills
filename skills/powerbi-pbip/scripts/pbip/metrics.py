"""有限的原始行汇总规则。禁止解释任意表达式或执行 DAX。"""

from decimal import Decimal, localcontext

from .source_data import Pending, key, name, numeric, obj, product, typed


def _field(data, table, ref):
    if isinstance(ref, str):
        return table.column(ref), lambda row: row[ref]
    if not isinstance(ref, list) or len(ref) != 2:
        raise Pending('仅支持本表字段或 [关系名, 维表字段]')
    label, column = ref
    link = data.links.get(name(label, '关系'))
    if not link or link[0] != table.name:
        raise Pending(f'{label} 不是 {table.name} 可用的单跳活动关系')
    _, fk, dim, lookup = link

    def related(row):
        hits = lookup.get(key(row[fk]))
        return dim.rows[hits[0]][column] if hits else None

    return dim.column(column), related


def _filter(data, table, where):
    if not isinstance(where, dict) or set(where) != {'field', 'equals'}:
        raise Pending('复杂筛选待验，仅支持单列等值条件')
    kind, read = _field(data, table, where['field'])
    if isinstance(where['equals'], (dict, list)):
        raise Pending('复杂筛选待验，仅支持标量等值')
    want = key(typed(where['equals'], kind))
    return lambda row: key(read(row)) == want


def _sum(rows, columns):
    values = (product(row, columns) for row in rows)
    total = None
    for value in values:
        if value is not None:
            total = (total or 0) + value
    return total


def _whole_table(data, table, op, arg):
    if op == 'tableRows':
        other = data.table(arg)
        origin = {'table': other.name, 'lines': list(other.rows)}
    else:
        audit = data.coverage.get(name(arg, '关系'))
        if not audit or audit['from']['table'] != table.name:
            raise Pending(f'{arg} 缺少 {table.name} 的关系覆盖结果')
        origin = {'table': table.name, 'lines': [r['line'] for r in audit['unmatched']]}
    return lambda items: (len(origin['lines']), origin)


def _measure(data, table, expr):
    if expr == 'count':
        return lambda items: (len(items), None)
    obj(expr, '指标')
    ops = expr.keys() - {'where'}
    if len(ops) != 1:
        raise ValueError('每个指标只允许一种算法')
    op, = ops
    arg = expr[op]
    if op in ('tableRows', 'unmatched'):
        if 'where' in expr:
            raise Pending(f'{op} 仅支持整表统计')
        return _whole_table(data, table, op, arg)
    if op in ('distinct', 'min', 'max'):
        kind, read = _field(data, table, arg)
        if op != 'distinct' and kind in ('string', 'boolean'):
            raise ValueError(f'{op} 仅支持数值或日期')

        def aggregate(rows):
            values = (v for row in rows if (v := read(row)) is not None)
            if op == 'distinct':
                return len({key(v) for v in values})
            return (min if op == 'min' else max)(values, default=None)
    elif op in ('sum', 'product', 'ratio', 'oneMinusRatio'):
        cols = [arg] if op == 'sum' else arg
        if not isinstance(cols, list) or len(cols) != (1 if op == 'sum' else 2):
            raise ValueError(f'{op} 字段数量错误')
        for c in cols:
            table.column(c, number=True)

        def aggregate(rows):
            if op in ('sum', 'product'):
                return _sum(rows, cols)
            a, b = (_sum(rows, [c]) for c in cols)
            if a is None or not b:
                return None
            numerator = a if op == 'ratio' else b - a
            with localcontext() as context:
                context.prec = 50
                return Decimal(numerator) / b
    else:
        raise Pending(f'未支持的复算算法 {op}')
    keep = _filter(data, table, expr['where']) if 'where' in expr else None

    def calculate(items):
        origin = None
        if keep:
            items = [(line, row) for line, row in items if keep(row)]
            origin = {'table': table.name, 'lines': [line for line, _ in items]}
        return aggregate([row for _, row in items]), origin
    return calculate


def _group(table, labels, items, measures):
    values, sources = {}, {}
    for alias, calculate in measures.items():
        values[alias], origin = calculate(items)
        if origin is not None:
            sources[alias] = origin
    return {'group': labels, 'table': table.name, 'lines': [line for line, _ in items],
            'values': values, 'sources': sources}


def evaluate(data, query):
    obj(query, '查询')
    if query.keys() - {'table', 'groupBy', 'values', 'where', 'latest', 'asOf', 'orderBy'}:
        raise Pending('查询包含未支持的字段或复杂筛选')
    table = data.table(query.get('table'))
    groups = obj(query.get('groupBy', {}), 'groupBy')
    values = obj(query.get('values'), 'values')
    if not values or groups.keys() & values.keys():
        raise ValueError('values 需要非空指标，不能与分组同名')
    fields = {name(k, '分组名'): _field(data, table, ref)[1] for k, ref in groups.items()}
    if (fields or 'where' in query or 'latest' in query) and any(
            isinstance(expr, dict) and expr.keys() & {'tableRows', 'unmatched'} for expr in values.values()):
        raise Pending('整表行数和整条关系漏配数不能混用分组或查询级筛选')
    measures = {name(k, '指标名'): _measure(data, table, expr) for k, expr in values.items()}
    keep = _filter(data, table, query['where']) if 'where' in query else lambda row: True
    latest = query.get('latest')
    until = None
    if 'latest' in query or 'asOf' in query:
        kind = table.column(latest)
        if not numeric(kind) and kind not in ('date', 'dateTime'):
            raise ValueError('latest 必须是数值或日期列')
        if 'asOf' in query:
            until = typed(query['asOf'], kind)
            if until is None:
                raise ValueError('asOf 需要有效截止期')

    buckets = {} if fields else {(): ({}, [])}
    for line, row in table.rows.items():
        if not keep(row) or (latest and (row[latest] is None or until is not None and row[latest] > until)):
            continue
        labels = {k: read(row) for k, read in fields.items()}
        identity = tuple(key(v) for v in labels.values())
        buckets.setdefault(identity, (labels, []))[1].append((line, row))
    results = []
    for labels, items in buckets.values():
        if latest and items:
            period = max(row[latest] for _, row in items)
            items = [(line, row) for line, row in items if row[latest] == period]
        results.append(_group(table, labels, items, measures))
    if 'orderBy' in query:
        order = obj(query['orderBy'], 'orderBy', {'field', 'desc'})
        column = name(order.get('field'), '排序列')
        desc = order.get('desc', False)
        if column not in groups.keys() | values.keys() or type(desc) is not bool:
            raise ValueError('orderBy 需要已有列和布尔 desc')
        section = 'group' if column in groups else 'values'
        results.sort(key=lambda r: (r[section][column] is not None, r[section][column]), reverse=desc)
    return results


def delta(current, old):
    if all(type(v) in (Decimal, int, float) for v in (current, old)):
        return Decimal(str(current)) - Decimal(str(old))
    return None


def group_changes(before, after):
    def indexed(rows):
        return {tuple(key(v) for v in r['group'].values()): r for r in rows}
    a, b = indexed(before), indexed(after)
    for ident in dict.fromkeys([*a, *b]):
        left, right = a.get(ident, {}), b.get(ident, {})
        x, y = left.get('values', {}), right.get('values', {})
        if x != y or left.get('group') != right.get('group'):
            yield {'group': (right or left)['group'], 'before': x, 'after': y,
                   'beforeLines': left.get('lines', []), 'afterLines': right.get('lines', []),
                   'delta': {k: delta(y[k], x[k]) for k in y if k in x and x[k] != y[k]}}
