"""在落盘前验证规格、数据源及实际的模型和视觉绑定。"""

import csv
import math
import re

from .fields import unknown_fields
from .layout import check_layout
from .model import build_index, key_column, m_expression, partition_source, tmdl_table
from .preflight import dax_issues, m_issues
from .quality import check_data
from .relationships import check_relationships, numbered_records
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


def _table(t, errors, warnings, pending):
    tn = t['name']
    names, cols = set(), set()
    for key, label in [('columns', '列'), ('calc', '计算列'), ('measures', '度量值')]:
        for member in _objects(t, key):
            name = _name(member.get('name'), label)
            if key == 'measures' and name.casefold() in {c.casefold() for c in cols}:
                raise ValueError(f'度量值与列重名 {name}')
            _unique(names, name, label)
            if key != 'columns':
                from .model import _dax
                dax = _dax(member) if 'rank' in member else member.get('dax')
                if not isinstance(dax, str) or not dax.strip():
                    raise ValueError(f'{name} 缺少 dax')
                errors.extend(f'{tn}[{name}] {label} {issue}' for issue in dax_issues(dax))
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
    column = key_column(t)
    if column is not None and t.get('dataCategory') == 'Time':
        if str(column.get('type', 'text')).lower() not in ('date', 'datetime'):
            raise ValueError(f"Time 表 {tn} 的主键 {column['name']} 必须为 date/datetime 类型")
    before = len(errors)
    check_data(t, numbered_records(t), errors, warnings)
    if len(errors) == before:
        tmdl_table(t)
        errors.extend(f'{tn} 分区 {issue}' for issue in m_issues(partition_source(t)))
    if 'm' in sources:
        pending.append(f'{tn} 自定义 M 未执行，列映射、类型、空值、唯一性、范围、期间和关系键待刷新核对')
    for column in t.get('calc', []):
        pending.append(f"{tn}[{column['name']}] 计算列 DAX 未执行，结果类型、值和关系键待刷新核对")
    for measure in t.get('measures', []):
        pending.append(f"{tn}[{measure['name']}] 度量值 DAX 待引擎编译及查询核对")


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
        names, nodes, specs = set(), {}, {}
        for z, v in enumerate(visuals):
            try:
                vn = _name(v.get('name'), '视觉', path=True, limited=True)
                _unique(names, vn, '视觉名')
                _dimensions(v, ('x', 'y', 'w', 'h', 'titleSize', 'fontSize', 'fontsize'))
                if not isinstance(v.get('title', ''), str):
                    raise ValueError('title 必须是字符串')
                _objects(v, 'filters')
                specs[vn] = v
                nodes[vn] = visual_json(v, z, idx)
                vt = nodes[vn]['visual']['visualType']
                if not v.get('title', '').strip() and vt not in ('textbox', 'shape', 'slicer', 'card'):
                    warnings.append(f'视觉 {vn}: 没有 title')
            except (ValueError, TypeError, OverflowError) as exc:
                errors.append(f"{name}.visuals[{z}] ({name}/{v.get('name', '?')}): {exc}")
        check_layout(name, page.get('width', 1280), page.get('height', 720),
                     nodes, specs, errors, warnings)


def validate(spec: dict, *, pending=None) -> tuple[list[str], list[str]]:
    if pending is None:
        pending = []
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
            _table(table, errors, warnings, pending)
        except (ValueError, OSError, csv.Error) as exc:
            errors.append(f"tables[{i}] {table.get('name', '')}: {exc}")
    for i, expr in enumerate(expressions):
        try:
            name = _name(expr.get('name'), 'M 表达式')
            _unique(names, name, 'M 表达式或表名')
            errors.extend(f'{name} 表达式 {issue}' for issue in m_issues(m_expression(expr)))
        except ValueError as exc:
            errors.append(f'expressions[{i}]: {exc}')

    if not errors:
        idx = build_index(spec)
        from .advanced import check_rank_refs
        try:
            check_rank_refs(tables, idx)
        except ValueError as exc:
            errors.append(str(exc))
        check_relationships(rels, {t['name']: t for t in tables}, idx, errors, warnings)
        _pages(pages, idx, errors, warnings)
    return errors, warnings
