"""Adapt exported SQL metadata and query results to grids and console text."""
from itertools import zip_longest
import re

from wcwidth import wcswidth

from .content.display import cell_lines
from .grid_data import parse_grid


_HEADERS = ('字段名', '类型', '长度', '主键', '非空', '默认值', '注释')
_ALIASES = {
    'name': ('字段名', '字段', '名称', '列名', 'field', 'name', 'columnname', 'fieldname', 'column'),
    'type': ('类型', '数据类型', '字段类型', 'type', 'columntype', 'datatype'),
    'length': ('长度', '字段长度', 'length', 'size', 'charactermaximumlength'),
    'primary': ('主键', '是否主键', '键', 'primarykey', 'isprimarykey', 'pk', 'primary', 'key', 'columnkey'),
    'required': ('非空', '不为空', '是否非空', '不能为空', 'notnull', 'isnotnull', 'required'),
    'nullable': ('允许为空', '可空', '允许空值', '是否可空', '是否允许为空', 'null', 'nullable', 'isnullable'),
    'default': ('默认值', '默认', 'default', 'defaultvalue', 'columndefault'),
    'comment': ('注释', '备注', '说明', 'comment', 'columncomment', 'description'),
}


def _flag(value, column, index):
    token = (value or '').strip().casefold()
    if token in ('1', 'yes', 'y', 'true', '是', '√', '✓', '☑'):
        return True
    if token in ('', '0', 'no', 'n', 'false', '否', '×', '☐', '□'):
        return False
    if column == 'primary':
        if token in ('pri', 'pk', 'primary', 'primary key', '主键'):
            return True
        if token in ('uni', 'mul'):
            return False
    raise ValueError(f'Invalid {column} flag in structure row {index}: {value!r}')


def parse_structure(text: str, suffix: str = '') -> tuple[list[str], list[list[str | None]], list[bool]]:
    """Read CSV/TSV headers, JSON objects or JSON columns/rows via parse_grid.

    Require 字段名/类型 or name/type. Accept the other five Chinese headers,
    length/primary_key/not_null/default/comment, or SHOW FULL COLUMNS exports.
    Null and nullable describe permission to store NULL, the inverse of 非空.
    """
    headers, records, numeric = parse_grid(text, suffix)
    names = {re.sub(r'[\s_-]+', '', name.casefold()): i for i, name in enumerate(headers)}
    columns = {}
    for key, aliases in _ALIASES.items():
        for alias in aliases:
            if alias in names:
                columns[key] = names[alias]
                break
    if 'name' not in columns or 'type' not in columns:
        raise ValueError('Structure requires 字段名 (Field/name) and 类型 (Type) columns')

    rows = []
    for index, record in enumerate(records, 1):
        data = {key: record[pos] for key, pos in columns.items()}
        name, kind = data['name'], (data['type'] or '').strip()
        if not (name or '').strip() or not kind:
            raise ValueError(f'Missing field name or type in structure row {index}')
        length = (data.get('length') or '').strip()
        # Split numeric parameters only. ENUM and SET literals belong to the type.
        match = re.fullmatch(r'([^()]+)\(\s*(\d+(?:\s*,\s*\d+)?)\s*\)(.*)', kind)
        if match:
            base, params, modifiers = match.groups()
            kind = ' '.join(filter(None, (base.strip(), modifiers.strip())))
            length = length or params

        primary = _flag(data.get('primary'), 'primary', index)
        if (data.get('required') or '').strip():
            required = _flag(data['required'], 'required', index)
        elif (data.get('nullable') or '').strip():
            required = not _flag(data['nullable'], 'nullable', index)
        else:
            required = primary
        rows.append([name, kind, length, '☑' if primary else '☐', '☑' if required else '☐',
                     data.get('default', ''), data.get('comment', '')])

    flags = [False] * len(_HEADERS)
    lengths = [row[2] for row in rows if row[2]]
    flags[2] = bool(lengths) and all(value.isdecimal() for value in lengths)
    if 'default' in columns:
        flags[5] = numeric[columns['default']]
    return list(_HEADERS), rows, flags


class MySQLPages:
    """Measure the grid once, retaining raw records and formatting one page at a time."""

    def __init__(self, headers, rows, numeric, *, max_columns=None, tab_size=4, split_lines=None):
        self.rows = rows if isinstance(rows, (list, tuple)) else list(rows)
        self.numeric = numeric
        self.max_columns, self.tab_size = max_columns, tab_size
        self.widths = [0] * len(headers)
        self.header = self._wrap(headers)
        header_lines = self._measure(self.header)
        body_lines = sum(self._measure(self._wrap(row)) for row in self.rows)
        count = len(self.rows)
        self.size = split_lines or count or 1
        page_count = max(1, (count + self.size - 1) // self.size)
        # Each page repeats the header and three rules. Empty set replaces the last rule.
        self.line_count = page_count * (header_lines + 3) + body_lines + int(count > 0)

    def _wrap(self, record):
        return [['NULL'] if value is None else cell_lines(value, self.tab_size, self.max_columns)
                for value in record]

    def _measure(self, cells):
        for col, lines in enumerate(cells):
            self.widths[col] = max(self.widths[col], max(map(wcswidth, lines)))
        return max(map(len, cells), default=0)

    def _format(self, cells, is_header=False):
        for line in zip_longest(*cells, fillvalue=''):
            parts = []
            for col, value in enumerate(line):
                pad = ' ' * (self.widths[col] - wcswidth(value))
                parts.append(pad + value if self.numeric[col] and not is_header else value + pad)
            yield '| ' + ' | '.join(parts) + ' |'

    def __iter__(self):
        border = '+' + '+'.join('-' * (width + 2) for width in self.widths) + '+'
        top = [border, *self._format(self.header, is_header=True), border]
        count = len(self.rows)
        if not count:
            yield '\n'.join([*top, 'Empty set'])
            return
        for start in range(0, count, self.size):
            lines = top.copy()
            end = min(count, start + self.size)
            for index in range(start, end):
                lines.extend(self._format(self._wrap(self.rows[index])))
            lines.append(border)
            if end == count:
                lines.append(f"{count} {'row' if count == 1 else 'rows'} in set")
            yield '\n'.join(lines)


def mysql_table(headers, rows, numeric, *, max_columns=None, tab_size=4, split_lines=None) -> list[str]:
    """Return all console tables for callers that need a list of page strings."""
    return list(MySQLPages(headers, rows, numeric, max_columns=max_columns, tab_size=tab_size, split_lines=split_lines))
