"""只检查 spec 定义的对象。None 表示到此为止，包括内联数据和视觉格式。"""

from difflib import get_close_matches

from .visuals import ROLE_KEY


_COLUMN = dict.fromkeys(('name', 'type', 'format', 'summarize'))
_TABLE = {
    **dict.fromkeys(('name', 'dataCategory', 'csv', 'm', 'rows')),
    'columns': {**_COLUMN, 'isKey': None, **dict.fromkeys(('required', 'unique', 'min', 'max', 'period'))},
    'calc': {**_COLUMN, 'dax': None},
    'measures': dict.fromkeys(('name', 'dax', 'format', 'displayFolder','rank')),
    'hierarchies': dict.fromkeys(('name', 'levels')),
}
_ENDPOINT = dict.fromkeys(('table', 'column'))
_FILTER = dict.fromkeys(('field', 'values'))
_VISUAL = {
    **dict.fromkeys(('name', 'type', 'x', 'y', 'w', 'h', 'agg', 'title', 'titleSize',
                     'titleBold', 'titleAlign', 'titleColor', 'fontSize', 'showCategoryLabel',
                     'allowOverlapWith', 'backgroundColor', 'sortBy', 'secondaryAxis', 'lineStyles',
                     'expandRows', 'forecast', 'conditionalFormats',
                     'text', 'fontsize', 'bold', 'align', 'color', 'shapeType', 'xAxis', 'yAxis')),
    **dict.fromkeys(ROLE_KEY),
    **dict.fromkeys(f'{key}_qrefs' for key in ROLE_KEY),
    'filters': _FILTER,
}
_PAGE = {
    **dict.fromkeys(('name', 'nameFromDisplay', 'display', 'width', 'height')),
    'filters': _FILTER,
    'visuals': _VISUAL,
}
_SPEC = {
    **dict.fromkeys(('name', 'out', 'culture', 'theme')),
    'tables': _TABLE,
    'relationships': {'name': None, 'inactive': None, 'from': _ENDPOINT, 'to': _ENDPOINT},
    'expressions': dict.fromkeys(('name', 'value', 'type', 'isParameter')),
    'pages': _PAGE,
}
# _load_spec 保留 v1 原键，仅在展开后的 tables/pages 检查子字段，避免重复警告。
_FLAT_SPEC = {**_SPEC, **dict.fromkeys((*_TABLE, 'table', 'page', 'visuals'))}


def _check(obj, fields, path):
    if not isinstance(obj, dict):
        return  # 结构错误由 validate 报告。
    for key, value in obj.items():
        if key not in fields:
            matches = get_close_matches(str(key), fields, n=1, cutoff=0.72)
            hint = f'，是否想写 {matches[0]!r}？' if matches else ''
            yield f'{path}: 未知字段 {key!r}{hint}'
        elif fields[key] is not None:
            if isinstance(value, list):
                for i, child in enumerate(value):
                    yield from _check(child, fields[key], f'{path}.{key}[{i}]')
            else:
                yield from _check(value, fields[key], f'{path}.{key}')


def unknown_fields(spec):
    return _check(spec, _FLAT_SPEC if 'table' in spec else _SPEC, 'spec')
