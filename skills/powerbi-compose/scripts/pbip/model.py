from __future__ import annotations

import math
import re
import uuid
from datetime import date


TMDL_TYPE = {"int64": "int64", "int": "int64", "double": "double", "decimal": "decimal",
             "number": "double", "text": "string", "string": "string",
             "date": "dateTime", "datetime": "dateTime", "bool": "boolean", "boolean": "boolean"}
M_TYPE = {"int64": "Int64.Type", "double": "type number", "decimal": "Currency.Type",
          "string": "type text", "dateTime": "type datetime", "date": "type date", "boolean": "type logical"}


def tag() -> str:
    return str(uuid.uuid4())


def qid(s: str) -> str:
    """Quote a TMDL identifier when it contains chars that break bare names."""
    if not isinstance(s, str) or not s.strip() or s.splitlines() != [s]:
        raise ValueError(f"无效的 TMDL 名称: {s!r}")
    if all(ch.isalnum() or ch == "_" for ch in s):
        return s
    return "'" + s.replace("'", "''") + "'"


def _m_text(s: str) -> str:
    if not isinstance(s, str):
        raise ValueError(f"M 文本必须是字符串: {s!r}")
    # 先保护原文里的 #(，再引入控制字符的转义序列。
    s = s.replace('#(', '#(#)(').replace('"', '""')
    s = s.replace('\r', '#(cr)').replace('\n', '#(lf)').replace('\t', '#(tab)')
    return '"' + re.sub(r'[\x00-\x1f\x7f-\x9f\u2028\u2029]', lambda m: f'#({ord(m[0]):04X})', s) + '"'


def _m_value(value) -> str:
    if value is None:
        return 'null'
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, int) or (isinstance(value, float) and math.isfinite(value)):
        return str(value)
    if isinstance(value, str):
        return _m_text(value)
    raise ValueError(f"无效的 M 标量值: {value!r}")


def _parameter(kind: str, value) -> str:
    if kind == 'Text':
        return _m_text(value)
    if kind == 'Logical':
        if isinstance(value, bool):
            return _m_value(value)
        if isinstance(value, str) and value.lower() in ('true', 'false'):
            return value.lower()
    if kind == 'Number':
        if type(value) in (int, float):
            return _m_value(value)
        if isinstance(value, str) and re.fullmatch(r'[+-]?(?:[0-9]+|[0-9]*\.[0-9]+)(?:[eE][+-]?[0-9]+)?', value):
            return value
    if kind == 'Date' and isinstance(value, str) and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value):
        d = date.fromisoformat(value)
        return f'#date({d.year}, {d.month}, {d.day})'
    raise ValueError(f"无效的 M 参数类型或值: {kind} {value!r}")


def m_expression(e: dict) -> str:
    """返回包含一级缩进、无结尾换行的 TMDL expression 声明。"""
    if not isinstance(e, dict) or not isinstance(e.get('isParameter', False), bool):
        raise ValueError("expression 必须是对象，isParameter 必须是布尔值")
    prefix = f"\texpression {qid(e.get('name'))} ="
    value = e.get('value')
    if e.get('isParameter'):
        kind = e.get('type', 'Text')
        if not isinstance(kind, str):
            raise ValueError(f"无效的 M 参数类型: {kind!r}")
        kind = kind.capitalize()
        return (f'{prefix} {_parameter(kind, value)} meta '
                f'[IsParameterQuery=true, Type="{kind}", IsParameterQueryRequired=true]')
    if not isinstance(value, str) or not value.strip():
        raise ValueError("expression.value 必须是非空 M 表达式")
    value = value.replace('\r\n', '\n').replace('\r', '\n').rstrip('\n')
    if '\n' in value:
        return prefix + '\n\t\t' + value.replace('\n', '\n\t\t')
    return prefix + ' ' + value


def row_objects(rows: list, names: list[str]) -> tuple[list[str], list[dict]]:
    """检查表形，保留未转换的字段，以便逐格报告原始输入位置。"""
    if not isinstance(rows, list):
        raise ValueError('rows 必须是数组')
    if not isinstance(names, list):
        raise ValueError('names 必须是列名数组')
    if rows and isinstance(rows[0], list):
        header = rows[0]
        if not header or any(not isinstance(k, str) or not k.strip() for k in header):
            raise ValueError('rows 表头必须由非空列名组成')
        if len(set(header)) != len(header):
            raise ValueError('rows 表头含重复列名')
        records = []
        for i, row in enumerate(rows[1:], 1):
            if not isinstance(row, list) or len(row) != len(header):
                raise ValueError(f'rows[{i}] 必须是与表头等宽的数组')
            records.append(dict(zip(header, row)))
        fields = header
    else:
        records = rows
        for i, row in enumerate(records):
            if not isinstance(row, dict):
                raise ValueError(f'rows[{i}] 必须是对象')
        fields = list(dict.fromkeys(k for row in records for k in row))
    names = list(names or fields)
    if not names or any(not isinstance(k, str) or not k.strip() for k in names):
        raise ValueError('rows 缺少有效列名')
    declared = set(names)
    if len(declared) != len(names):
        raise ValueError('rows 声明的列名重复')
    for field in fields:
        if field not in declared:
            raise ValueError(f'rows 含未声明的列: {field!r}')
    return names, records


def normalize_rows(rows: list, names: list[str]) -> tuple[list[str], list[dict]]:
    """按声明顺序返回列名与原始标量记录，缺失字段补 None。空列名列表允许从数据推导。"""
    names, records = row_objects(rows, names)
    normalized = []
    for i, row in enumerate(records):
        for key, value in row.items():
            if value is None or isinstance(value, (str, int)):
                continue
            if not isinstance(value, float) or not math.isfinite(value):
                raise ValueError(f'rows 第 {i + 1} 条记录的 {key!r} 不是有效标量')
        normalized.append({k: row.get(k) for k in names})
    return names, normalized


def _inline_table(rows: list, names: list[str]) -> str:
    names, records = normalize_rows(rows, names)
    columns = ', '.join(_m_text(k) for k in names)
    data = ', '.join('{' + ', '.join(_m_value(row[k]) for k in names) + '}' for row in records)
    return f'#table({{{columns}}}, {{{data}}})'


def _column_type(c: dict) -> str:
    kind = c.get('type', 'text')
    if not isinstance(kind, str) or kind.lower() not in TMDL_TYPE:
        raise ValueError(f"无效的列类型: {kind!r}")
    return TMDL_TYPE[kind.lower()]


def _members(t: dict, key: str) -> list[dict]:
    members = t.get(key, [])
    if not isinstance(members, list) or any(not isinstance(m, dict) for m in members):
        raise ValueError(f'{key} 必须是对象数组')
    return members


def _dax(member: dict) -> str:
    if 'rank' in member:
        from .advanced import rank_dax
        return rank_dax(member)
    dax = member.get('dax')
    if not isinstance(dax, str) or not dax.strip():
        raise ValueError(f"{member.get('name')!r} 缺少有效的 dax 表达式")
    return dax


def key_column(table):
    key = None
    for col in table.get('columns', []):
        if not isinstance(col.get('isKey', False), bool):
            raise ValueError(f"{col.get('name')!r} 的 isKey 必须是布尔值")
        if col.get('isKey'):
            if key is not None:
                raise ValueError(f"{table.get('name')} 每表至多一个 isKey: true 的列")
            key = col
    return key


def tmdl_table(t: dict) -> str:
    if not isinstance(t, dict):
        raise ValueError('表必须是对象')
    name = qid(t.get('name'))
    cols = _members(t, 'columns')
    for key in ('csv', 'm'):
        value = t.get(key)
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise ValueError(f'{key} 必须是非空字符串')
    if sum((bool(t.get('m')), bool(t.get('csv')), 'rows' in t)) > 1:
        raise ValueError('m、csv 和 rows 只能指定一个数据源')
    lines = [f"table {name}"]
    if t.get("dataCategory"):
        lines.append(f"\tdataCategory: {t['dataCategory']}")
    lines += [f"\tlineageTag: {tag()}", ""]

    for m in _members(t, 'measures'):
        dax = _dax(m)
        measure = qid(m.get('name'))
        if "\n" in dax:
            lines.append(f"\tmeasure {measure} =")
            if not dax.startswith("\t"):
                dax = "\t\t\t" + dax.replace("\n", "\n\t\t\t")
            lines.append(dax)
        else:
            lines.append(f"\tmeasure {measure} = {dax}")
        if m.get("format"):
            lines.append(f"\t\tformatString: {m['format']}")
        if m.get("displayFolder"):
            lines.append(f"\t\tdisplayFolder: {m['displayFolder']}")
        lines.append(f"\t\tlineageTag: {tag()}")
        lines.append("")

    for c in _members(t, 'calc'):
        dt = _column_type(c)
        dax = _dax(c)
        column = qid(c.get('name'))
        if "\n" in dax:
            lines.append(f"\tcolumn {column} =")
            lines.append("\t\t\t" + dax.replace("\n", "\n\t\t\t"))
        else:
            lines.append(f"\tcolumn {column} = {dax}")
        lines.append(f"\t\tdataType: {dt}")
        if c.get("format"):
            lines.append(f"\t\tformatString: {c['format']}")
        lines.append(f"\t\tsummarizeBy: {c.get('summarize', 'none')}")
        lines.append(f"\t\tlineageTag: {tag()}")
        lines.append("")

    key = key_column(t)
    for c in cols:
        dt = _column_type(c)
        column = qid(c.get('name'))
        lines.append(f"\tcolumn {column}")
        lines.append(f"\t\tdataType: {dt}")
        if c.get("format"):
            lines.append(f"\t\tformatString: {c['format']}")
        if c is key:
            lines.append("\t\tisKey: true")
        lines.append(f"\t\tsummarizeBy: {c.get('summarize', 'sum' if dt in ('int64', 'double', 'decimal') else 'none')}")
        lines.append(f"\t\tsourceColumn: {column}")
        lines.append(f"\t\tlineageTag: {tag()}")
        lines.append("")

    for h in _members(t, 'hierarchies'):
        lines.append(f"\thierarchy {qid(h.get('name'))}")
        if not isinstance(h.get('levels'), list) or not h['levels']:
            raise ValueError('hierarchies.levels 必须是非空数组')
        for lv in h["levels"]:
            lines.append(f"\t\tlevel {qid(lv)}")
            lines.append(f"\t\t\tcolumn: {qid(lv)}")
        lines.append("")

    lines.extend([f"\tpartition {name} = m", "\t\tmode: import", "\t\tsource ="])
    lines.extend('\t\t\t\t' + line for line in partition_source(t).split('\n'))
    lines.append("")
    lines.append("\tannotation PBI_ResultType = Table")
    return "\n".join(lines) + "\n"


def partition_source(t: dict) -> str:
    """规格对应的 M 源文本，不含 TMDL 分区声明和缩进。"""
    cols = t.get('columns', [])
    names = [c['name'] for c in cols]
    if len(set(names)) != len(names):
        raise ValueError('columns 含重复列名')
    if t.get("m"):
        return t['m']
    if t.get("csv") or 'rows' in t:
        pairs = []
        for c in cols:
            # TMDL 将 date 和 datetime 合并为 dateTime，M 仍需区分两者。
            kind = 'date' if c.get('type', 'text').lower() == 'date' else _column_type(c)
            pairs.append(f'{{{_m_text(c["name"])}, {M_TYPE[kind]}}}')
        transforms = ', '.join(pairs)
        if not t.get('csv'):
            tbl = _inline_table(t['rows'], names)
            return (f'let\n    Source = {tbl},\n'
                    f'    Typed = Table.TransformColumnTypes(Source, {{{transforms}}})\nin\n    Typed')
        n = max(1, len(cols))
        return '\n'.join([
            "let",
            f'    Source = Csv.Document(File.Contents({_m_text(t["csv"])}),'
            f'[Delimiter=",", Columns={n}, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),',
            "    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),",
            f"    Typed = Table.TransformColumnTypes(Promoted, {{{transforms}}})",
            "in",
            "    Typed",
        ])
    return 'let\n    Source = #table({"占位"}, {{1}})\nin\n    Source'


class FieldIndex(dict):
    """保留旧接口的 (kind, type) 二元组，另记用户明示的列聚合。"""
    def __init__(self):
        super().__init__()
        self.summarize = {}


def build_index(spec: dict) -> dict:
    idx = FieldIndex()
    for t in spec["tables"]:
        tn = t["name"]
        for c in (*t.get("columns", []), *t.get("calc", [])):
            idx[(tn, c["name"])] = ("column", TMDL_TYPE[c.get("type", "text").lower()])
            if c.get('summarize', 'default') != 'default':
                idx.summarize[tn, c['name']] = c['summarize']
        for m in t.get("measures", []):
            idx[(tn, m["name"])] = ("measure", None)
        for h in t.get("hierarchies") or []:
            idx[(tn, h["name"])] = ("hierarchy", None)
    return idx
