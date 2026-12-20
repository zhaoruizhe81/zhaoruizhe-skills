"""在落盘前验证规格、数据源及实际的模型和视觉绑定。"""

import csv
import math
import re

from .fields import unknown_fields
from .model import TMDL_TYPE, build_index, m_expression, tmdl_table
from .relationships import _keys, check_relationships, csv_rows
from .spec import page_name
from .visuals import filters_payload, visual_json


IDENT_RE = re.compile(r'^[A-Za-z0-9_]+$')
RESERVED = re.compile(r'^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\.|$)', re.I)
SUMMARIZE = {'sum', 'average', 'min', 'max', 'count', 'none', 'default', 'distinctCount'}


def _objects(obj, key):
    items = obj.get(key, [])
    if not isinstance(items, list) or any(not isinstance(x, dict) for x in items):
        raise ValueError(f'{key} 必须是对象数组')
    return items


def _name(name, label, *, path=False, limited=False):
    if not isinstance(name, str) or not name.strip() or re.search(r'[\x00-\x1f]', name):
        raise ValueError(f'{label} 缺少有效的 name')
    if path and (re.search(r'[<>:"/\\|?*]', name) or name.endswith((' ', '.')) or RESERVED.match(name)):
        raise ValueError(f'{label} 名称不能用于文件路径 {name!r}')
    if limited and len(name) > 50:
        raise ValueError(f'{label} 内部名超过 50 个字符')
    return name


def _unique(seen, name, label):
    if name.casefold() in seen:
        raise ValueError(f'{label}重复 {name}')
    seen.add(name.casefold())


def _check_key(t, column):
    kind = TMDL_TYPE[column.get('type', 'text').lower()]
    keys = _keys(t, column['name'], kind)
    if keys is None:
        return
    seen = set()
    for key in keys:
        if key is None or key == '':
            raise ValueError(f"主键 {t['name']}[{column['name']}] 存在空值")
        if key in seen:
            raise ValueError(f"主键 {t['name']}[{column['name']}] 存在重复键 {key!r}")
        seen.add(key)


def _table(t, warnings):
    tn = t['name']
    names, cols = set(), set()
    for key, label in [('columns', '列'), ('calc', '计算列'), ('measures', '度量值')]:
        for member in _objects(t, key):
            name = _name(member.get('name'), label)
            if key == 'measures' and name.casefold() in {c.casefold() for c in cols}:
                raise ValueError(f'度量值与列重名 {name}')
            _unique(names, name, label)
            if key != 'columns':
                dax = member.get('dax')
                if not isinstance(dax, str) or not dax.strip():
                    raise ValueError(f'{name} 缺少 dax')
            if key != 'measures':
                cols.add(name)
                if 'type' not in member:
                    warnings.append(f'{tn}.{name}: 未指定 type，默认 text')
                mode = member.get('summarize', 'none')
                if not isinstance(mode, str) or mode not in SUMMARIZE:
                    raise ValueError(f'{name} 未知 summarize {mode!r}')
    for h in _objects(t, 'hierarchies'):
        name = _name(h.get('name'), '层次')
        _unique(names, name, '层次名')
        levels = h.get('levels')
        if not isinstance(levels, list) or not levels or any(
            not isinstance(lv, str) or lv not in cols for lv in levels
        ) or len(set(levels)) != len(levels):
            raise ValueError(f'层次 {name} 的 levels 必须引用不重复的现有列')

    sources = set(t) & {'m', 'csv', 'rows'}
    if len(sources) > 1:
        raise ValueError('csv、m、rows 只能指定一个数据源')
    if not sources:
        warnings.append(f'{tn}: 无数据源，将生成占位表')
    for key in sources - {'rows'}:
        if not isinstance(t[key], str) or not t[key].strip():
            raise ValueError(f'{key} 必须是非空字符串')
    if sources & {'csv', 'rows'} and not t.get('columns'):
        raise ValueError('CSV 和内联数据需要声明模型 columns')
    tmdl_table(t)
    if 'csv' in sources:
        for _ in csv_rows(t):
            pass
    key_cols = [c for c in t.get('columns', []) if c.get('isKey')]
    if t.get('dataCategory') == 'Time':
        for column in key_cols:
            if str(column.get('type', 'text')).lower() not in ('date', 'datetime'):
                raise ValueError(f"Time 表 {tn} 的主键 {column['name']} 必须为 date/datetime 类型")
    for column in key_cols:
        _check_key(t, column)


def _dimensions(obj, keys):
    for key in keys:
        value = obj.get(key, 1)
        if type(value) not in (int, float) or not math.isfinite(value) or (key not in ('x', 'y') and value <= 0):
            raise ValueError(f'{key} 尺寸或坐标无效 {value!r}')


def _pages(pages, idx, errors, warnings):
    seen = set()
    for i, page in enumerate(pages):
        try:
            name = _name(page_name(i, page), '页面', path=True, limited=True)
            if not IDENT_RE.fullmatch(name):
                raise ValueError(f'页面内部名必须是 ASCII 字母、数字或下划线，当前 {name!r}')
            _unique(seen, name, '页面内部名')
            _dimensions(page, ('height', 'width'))
            if not isinstance(page.get('display', ''), str):
                raise ValueError('display 必须是字符串')
            filters_payload(page.get('filters', []), name, idx)
            visuals = _objects(page, 'visuals')
        except ValueError as exc:
            errors.append(f'pages[{i}]: {exc}')
            continue
        if not visuals:
            warnings.append(f'页面 {name} 没有任何视觉对象')
        names = set()
        for z, v in enumerate(visuals):
            try:
                vn = _name(v.get('name'), '视觉', path=True, limited=True)
                _unique(names, vn, '视觉名')
                _dimensions(v, ('x', 'y', 'w', 'h', 'titleSize', 'fontSize', 'fontsize'))
                if not isinstance(v.get('title', ''), str):
                    raise ValueError('title 必须是字符串')
                _objects(v, 'filters')
                vt = visual_json(v, z, idx)['visual']['visualType']
                if not v.get('title', '').strip() and vt not in ('textbox', 'shape', 'slicer', 'card'):
                    warnings.append(f'视觉 {vn}: 没有 title')
            except (ValueError, TypeError, OverflowError) as exc:
                errors.append(f'{name}.visuals[{z}]: {exc}')


def validate(spec: dict) -> tuple[list[str], list[str]]:
    if not isinstance(spec, dict):
        return ['spec 必须是对象'], []
    errors, warnings = [], list(unknown_fields(spec))
    try:
        _name(spec.get('name'), 'spec', path=True)
        for key in ('out', 'culture', 'theme'):
            if key in spec and (not isinstance(spec[key], str) or not spec[key].strip()):
                raise ValueError(f'{key} 必须是非空字符串')
        tables = _objects(spec, 'tables')
        rels = _objects(spec, 'relationships')
        expressions = _objects(spec, 'expressions')
        pages = _objects(spec, 'pages')
    except ValueError as exc:
        return [str(exc)], warnings
    if not tables:
        errors.append('spec 缺少 tables（至少一张表）')
    if not pages:
        errors.append('spec 缺少 pages（至少一页）')

    names = set()
    for i, table in enumerate(tables):
        try:
            tn = _name(table.get('name'), '表', path=True)
            _unique(names, tn, '表名')
            _table(table, warnings)
        except (ValueError, OSError, csv.Error) as exc:
            errors.append(f"tables[{i}] {table.get('name', '')}: {exc}")
    for i, expr in enumerate(expressions):
        try:
            name = _name(expr.get('name'), 'M 表达式')
            _unique(names, name, 'M 表达式或表名')
            m_expression(expr)
        except ValueError as exc:
            errors.append(f'expressions[{i}]: {exc}')

    if not errors:
        idx = build_index(spec)
        check_relationships(rels, {t['name']: t for t in tables}, idx, errors, warnings)
        _pages(pages, idx, errors, warnings)
    return errors, warnings
