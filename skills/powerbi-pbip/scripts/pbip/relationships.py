"""检查本地数据的关系键，以及单向筛选从一端向多端传播的路径。"""

import csv
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .model import normalize_rows


def csv_rows(table):
    path = Path(table['csv'])
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.reader(f, strict=True)
        header = next(reader, [])
        expected = [c['name'] for c in table['columns']]
        if sorted(header) != sorted(expected):
            raise ValueError(f'CSV 表头与声明列不一致，期望 {expected}，实际 {header}')
        for row in reader:
            if not row:
                continue
            if len(row) != len(header):
                raise ValueError(f'CSV 第 {reader.line_num} 行列数错误')
            yield dict(zip(header, row))


def _key(value, kind):
    if value is None or value == '':
        return None
    text = str(value).rstrip().casefold()
    if kind in ('int64', 'double', 'decimal'):
        try:
            number = Decimal(text)
            if number.is_finite() and (kind != 'int64' or number == number.to_integral_value()):
                return number
        except InvalidOperation:
            pass
        raise ValueError(f'无效的数值关系键 {value!r}')
    if kind == 'dateTime':
        try:
            return datetime.fromisoformat(str(value))
        except ValueError:
            # 自定义区域格式由 Power Query 在刷新时解释。
            pass
    return text


def _keys(table, col, kind):
    if col not in {c['name'] for c in table.get('columns', [])}:
        return None
    if table.get('csv'):
        rows = csv_rows(table)
    elif 'rows' in table:
        _, rows = normalize_rows(table['rows'], [c['name'] for c in table['columns']])
    else:
        return None
    return (_key(r.get(col), kind) for r in rows)


def _endpoint(rel, side, tables, idx):
    ref = rel.get(side)
    if not isinstance(ref, dict):
        raise ValueError(f'缺少 {side} 端')
    tn, cn = ref.get('table'), ref.get('column')
    if not isinstance(tn, str) or tn not in tables:
        raise ValueError(f'{side} 表不存在 {tn!r}')
    member = idx.get((tn, cn)) if isinstance(cn, str) else None
    if not member or member[0] != 'column':
        raise ValueError(f'{side} 列不存在 {tn}[{cn}]')
    return tn, cn, member[1]


def _check_keys(tables, many, one):
    a, ac, kind = many
    b, bc, other = one
    if kind != other:
        raise ValueError(f'关系列类型不一致 {kind} / {other}')
    keys = _keys(tables[b], bc, kind)
    if keys is None:
        return 0
    unique = set()
    for k in keys:
        if k in unique:
            raise ValueError(f'一端 {b}[{bc}] 存在重复键 {k!r}')
        unique.add(k)
    values = _keys(tables[a], ac, kind)
    return sum(k not in unique for k in values) if values is not None else 0


def check_relationships(rels, tables, idx, errors, warnings):
    graph = defaultdict(list)
    names = set()
    for i, rel in enumerate(rels):
        name = rel.get('name', f'rel{i}')
        try:
            if not isinstance(name, str) or not name.strip() or '\n' in name or '\r' in name:
                raise ValueError('关系名无效')
            if name.casefold() in names:
                raise ValueError('关系名重复')
            names.add(name.casefold())
            if not isinstance(rel.get('inactive', False), bool):
                raise ValueError('inactive 必须是布尔值')
            many = _endpoint(rel, 'from', tables, idx)
            one = _endpoint(rel, 'to', tables, idx)
            if not rel.get('inactive'):
                graph[one[0]].append(many[0])
            missing = _check_keys(tables, many, one)
            if missing:
                warnings.append(f'关系 {name} 有 {missing} 行未匹配 {one[0]}[{one[1]}]')
        except (ValueError, OSError, csv.Error) as exc:
            errors.append(f'关系 {name}: {exc}')

    # 保留平行边。两个事实表共享维表时，无向环并不代表筛选路径冲突。
    for start in graph:
        seen, stack = {start}, [start]
        while stack:
            here = stack.pop()
            for dest in graph.get(here, ()):
                if dest in seen:
                    warnings.append(f'关系 {start} → {dest} 有环或第二条筛选路径，可设置 inactive')
                    stack.clear()
                    break
                seen.add(dest)
                stack.append(dest)
