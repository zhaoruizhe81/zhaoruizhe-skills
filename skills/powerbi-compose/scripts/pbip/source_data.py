"""复算用的原始行、关系覆盖和逐行对照。保留位置，不生成模型。"""

import csv
from collections import defaultdict
from decimal import Decimal

from .model import _column_type
from .quality import RegionalValue, is_blank, parse_value
from .relationships import ambiguous_paths, numbered_records


class Pending(ValueError):
    """需要由 Desktop 或人工确认，禁止按零或空表处理。"""


def obj(value, label, allowed=None):
    if not isinstance(value, dict) or (allowed is not None and value.keys() - allowed):
        raise ValueError(f'{label} 需要对象且不能有未知字段')
    return value


def name(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{label} 需要非空名称')
    return value


def key(value):
    return value.rstrip().casefold() if isinstance(value, str) else value


def typed(value, kind):
    if is_blank(value):
        return None
    if isinstance(value, Decimal):
        value = str(value)
    try:
        converted = parse_value(value, kind)
    except RegionalValue:
        raise Pending('区域格式需由 Power Query 确认') from None
    if kind == 'string':
        return str(value)
    if kind == 'int64':
        return int(converted)
    return converted


def numeric(kind):
    return kind in ('int64', 'decimal', 'double')


def product(row, columns):
    total = 1
    for c in columns:
        if row[c] is None:
            return None
        total *= row[c]
    return total


class Table:
    def __init__(self, spec, options, trace=None):
        self.name = spec['name']
        self.types = {}
        if not isinstance(spec.get('columns'), list) or not spec['columns']:
            raise ValueError(f'{self.name} 缺少 columns')
        seen = set()
        for col in spec['columns']:
            field = name(obj(col, '列').get('name'), '列')
            if field.casefold() in seen:
                raise ValueError(f'{self.name} 重复列 {field}')
            seen.add(field.casefold())
            kind = _column_type(col)
            self.types[field] = 'date' if col.get('type', '').lower() == 'date' else kind
        self.identity = options.get('key')
        if 'key' in options:
            self.column(self.identity)
        self.amount = options.get('amount')
        if 'amount' in options:
            if isinstance(self.amount, str):
                self.amount = [self.amount]
            elif not isinstance(self.amount, list) or len(self.amount) != 2:
                raise ValueError('amount 需要金额列或两列乘积')
            for c in self.amount:
                self.column(c, number=True)
        self.rows = {}
        self.ids = {}
        for pos, (where, raw) in enumerate(numbered_records(spec)):
            if trace:
                where = f"{trace['sheet']} 第 {trace['sourceRows'][pos]} 行"
            row = {}
            for c, kind in self.types.items():
                try:
                    row[c] = typed(raw.get(c), kind)
                except ValueError as exc:
                    raise type(exc)(f'{self.name}[{c}] {where} {exc}') from exc
            ident = key(row[self.identity]) if self.identity else where
            if self.identity and (ident is None or ident in self.ids):
                raise ValueError(f'{self.name}[{self.identity}] {where} 对照键为空或重复，无法逐行定位')
            self.ids[ident] = where
            self.rows[where] = row

    def column(self, field, number=False):
        kind = self.types.get(name(field, '列'))
        if kind is None:
            raise Pending(f'{self.name}[{field}] 不是已声明的原始列')
        if number and not numeric(kind):
            raise ValueError(f'{self.name}[{field}] 需要数值列')
        return kind

    def detail(self, where):
        row = self.rows[where]
        result = {'line': where}
        if self.identity:
            result['id'] = row[self.identity]
        if self.amount:
            result['amount'] = product(row, self.amount)
        return result


def _coverage(fact, fk, dim, pk):
    kinds = {fact.column(fk), dim.column(pk)}
    if len(kinds) > 1 and kinds != {'date', 'dateTime'}:
        raise ValueError('关系两端列类型不同')
    lookup = defaultdict(list)
    blank = []
    for line, row in dim.rows.items():
        k = key(row[pk])
        if k is None:
            blank.append(line)
        else:
            lookup[k].append(line)
    duplicates = [{'key': k, 'lines': locs} for k, locs in lookup.items() if len(locs) > 1]
    missing, repeated = [], []
    joined = 0
    before = after = lost = extra = Decimal(0)
    empty = 0
    for line, row in fact.rows.items():
        k = row[fk]
        matches = len(lookup.get(key(k), ()))
        joined += matches
        if matches != 1:
            (repeated if matches else missing).append({**fact.detail(line), 'key': k, 'matches': matches})
        if fact.amount:
            amount = product(row, fact.amount)
            if amount is None:
                empty += 1
                continue
            before += amount
            after += amount * matches
            if matches == 0:
                lost += amount
            else:
                extra += amount * (matches - 1)
    audit = {'beforeRows': len(fact.rows), 'afterRows': joined, 'unmatchedRows': len(missing),
             'unmatched': missing, 'duplicateKeys': duplicates, 'repeated': repeated, 'blankKeys': blank,
             'passed': not (missing or duplicates or blank)}
    if fact.amount:
        audit.update(beforeAmount=before, afterAmount=after, unmatchedAmount=lost, extraAmount=extra,
                     delta=after - before, blankAmounts=empty)
    return audit, lookup


class Sources:
    def __init__(self, spec, options, traces=None):
        self.tables, self.coverage, self.links = {}, {}, {}
        self.pending, self.errors = [], []
        seen = set()
        for item in spec.get('tables', []):
            tn = name(item.get('name'), '表')
            if tn.casefold() in seen:
                raise ValueError(f'重复表名 {tn}')
            seen.add(tn.casefold())
            opts = obj(options.get(tn, {}), tn, {'key', 'amount'})
            if len(item.keys() & {'csv', 'rows', 'm'}) > 1:
                raise ValueError(f'{tn} 数据源冲突')
            if 'm' in item or not item.keys() & {'csv', 'rows'}:
                self.pending.append(f'{tn} 自定义 M 或无本地数据')
                continue
            if 'csv' in item:
                name(item['csv'], f'{tn} CSV 路径')
            try:
                self.tables[tn] = Table(item, opts, (traces or {}).get(tn))
            except Pending as exc:
                self.pending.append(str(exc))
            except csv.Error as exc:
                raise ValueError(f'{tn} CSV 读取失败 {exc}') from exc
        if options.keys() - {t['name'] for t in spec.get('tables', [])}:
            raise ValueError('复算方案引用了不存在的表')
        self._relationships(spec.get('relationships', []))

    def table(self, tn):
        if name(tn, '表') not in self.tables:
            raise Pending(f'{tn} 没有可复算的原始行')
        return self.tables[tn]

    def _relationships(self, rels):
        graph = defaultdict(list)
        if not isinstance(rels, list):
            raise ValueError('relationships 需要数组')
        seen = set()
        for i, rel in enumerate(rels):
            label = name(obj(rel, '关系').get('name', f'rel{i}'), '关系')
            if label.casefold() in seen:
                raise ValueError(f'重复关系 {label}')
            seen.add(label.casefold())
            if rel.keys() - {'name', 'from', 'to', 'inactive'} or type(rel.get('inactive', False)) is not bool:
                self.pending.append(f'{label} 复杂关系待验')
                continue
            left, right = (obj(rel.get(side), label, {'table', 'column'}) for side in ('from', 'to'))
            tn, dn = name(left.get('table'), label), name(right.get('table'), label)
            active = not rel.get('inactive')
            if active:
                graph[dn].append(tn)
            fk, pk = left.get('column'), right.get('column')
            try:
                fact, dim = self.table(tn), self.table(dn)
                audit, lookup = _coverage(fact, fk, dim, pk)
            except Pending as exc:
                self.pending.append(f'{label} {exc}')
                continue
            self.coverage[label] = dict(audit, active=active, **{'from': left, 'to': right})
            if not audit['passed']:
                self.errors.append(f'{label} 未匹配 {audit["unmatchedRows"]} 行，重复键 {len(audit["duplicateKeys"])} 组，维表空键 {len(audit["blankKeys"])} 行')
            if active and not audit['duplicateKeys'] and not audit['blankKeys']:
                self.links[label] = (tn, fk, dim, lookup)
        ambiguous = list(ambiguous_paths(graph))
        if ambiguous:
            self.pending.extend(ambiguous)
            self.links.clear()


def changed_rows(old, new):
    for tn in sorted(old.tables.keys() & new.tables.keys()):
        a, b = old.tables[tn], new.tables[tn]
        if a.types != b.types:
            raise ValueError(f'{tn} 基准列或类型不一致')
        for ident in a.ids | b.ids:
            first, last = a.ids.get(ident), b.ids.get(ident)
            before, after = a.rows.get(first, {}), b.rows.get(last, {})
            if before == after:
                continue
            fields = {c: [before.get(c), after.get(c)] for c in a.types if before.get(c) != after.get(c)}
            original = (after or before)[a.identity] if a.identity else ident
            change = {'table': tn, 'key': original, 'beforeLine': first, 'afterLine': last, 'fields': fields}
            if a.amount:
                x = product(before, a.amount) if first else 0
                y = product(after, b.amount) if last else 0
                change.update(beforeAmount=x, afterAmount=y, delta=None if x is None or y is None else y - x)
            yield change
