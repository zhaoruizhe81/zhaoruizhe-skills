"""在 PBIR 视觉副本上规划局部修改。预览、写入和回读使用同一份目标定义。"""

import json
import re
from copy import deepcopy
from sys import float_info

from .differences import _changes
from .readback import unique_keys
from .visuals import AXIS_CHARTS, BAR_CHARTS, _axis_properties, lit, vco_title_props


TITLE_FIELDS = {'title': 'text', 'titleSize': 'fontSize', 'titleBold': 'bold',
                'titleAlign': 'alignment', 'titleColor': 'fontColor'}


def _wrap(x):
    if isinstance(x, bool):
        return lit('true' if x else 'false')
    if isinstance(x, str):
        if re.fullmatch(r'\d+(\.\d+)?[DL]', x) or x.startswith("'"):
            return lit(x)
        return lit("'" + x.replace("'", "''") + "'")
    if isinstance(x, (int, float)):
        return lit(str(x))
    return x


def _wrap_props(props):
    return {k: _wrap(v) for k, v in props.items()}


def _update_literal(old, new):
    # 仅更新常量叶子，保留原有的格式元数据。复杂表达式仍按整个属性替换。
    keys = ('expr', 'Literal')
    if isinstance(new, dict) and 'solid' in new:
        keys = ('solid', 'color', *keys)
    for key in keys:
        if not isinstance(new, dict) or set(new) != {key} or not isinstance(old, dict):
            return False
        old, new = old.get(key), new[key]
    if not isinstance(old, dict) or not isinstance(new, dict) or set(new) != {'Value'}:
        return False
    old['Value'] = new['Value']
    return True


def _merge_format(current, items, label):
    if not isinstance(items, list) or not items or not isinstance(current, list):
        raise ValueError(f'{label} 需要非空数组')
    for i, item in enumerate(items):
        if not isinstance(item, dict) or not isinstance(item.get('properties'), dict):
            raise ValueError(f'{label}[{i}] 需要 properties 对象')
        if item.keys() - {'properties'}:
            raise ValueError(f'{label}[{i}] 不支持的键 {sorted(item.keys() - {"properties"})}')
        if i == len(current):
            current.append({})
        if not isinstance(current[i], dict) or not isinstance(current[i].get('properties', {}), dict):
            raise ValueError(f'原视觉的 {label}[{i}] 格式错误')
        props = current[i].setdefault('properties', {})
        for prop, value in _wrap_props(item['properties']).items():
            if not _update_literal(props.get(prop), value):
                props[prop] = value


def _apply_patch_node(visual, spec_node):
    """兼容原有的格式与排序补丁，排序定义作为整体替换。"""
    if not isinstance(spec_node, dict) or not spec_node:
        raise ValueError('补丁必须是非空对象')
    unknown = spec_node.keys() - {'objects', 'vco', 'sort'}
    if unknown:
        raise ValueError(f'不支持的补丁键 {sorted(unknown)}')
    for key, target in (('objects', 'objects'), ('vco', 'visualContainerObjects')):
        if key not in spec_node:
            continue
        block = spec_node[key]
        if not isinstance(block, dict) or not block:
            raise ValueError(f'{key} 必须是非空对象')
        cur = visual.setdefault(target, {})
        if not isinstance(cur, dict):
            raise ValueError(f'原视觉的 {target} 格式错误')
        for obj_name, items in block.items():
            _merge_format(cur.setdefault(obj_name, []), items, f'{key}.{obj_name}')
    if 'sort' in spec_node:
        query = visual.setdefault('query', {})
        if not isinstance(query, dict) or not isinstance(spec_node['sort'], dict):
            raise ValueError('query 和 sort 必须是对象')
        query['sortDefinition'] = spec_node['sort']


def _number(value):
    return type(value) in (int, float) and -float_info.max <= value <= float_info.max


def _title(visual, patch):
    options = {k: patch.pop(k) for k in TITLE_FIELDS if k in patch}
    if not options:
        return
    text = options.get('title', ' ')
    if 'title' in options and (not isinstance(text, str) or not text.strip()):
        raise ValueError('title 必须是非空字符串')
    size = options.get('titleSize', 1)
    if not _number(size) or size <= 0:
        raise ValueError('titleSize 必须为有限正数')
    if 'titleBold' in options and type(options['titleBold']) is not bool:
        raise ValueError('titleBold 必须为布尔值')
    if options.get('titleAlign', 'left') not in ('left', 'center', 'right'):
        raise ValueError('titleAlign 必须为 left、center 或 right')
    if not re.fullmatch(r'#[0-9a-fA-F]{6}', str(options.get('titleColor', '#000000'))):
        raise ValueError('titleColor 应为 #RRGGBB')
    encoded = vco_title_props({'title': text, **options})
    props = {TITLE_FIELDS[k]: encoded[TITLE_FIELDS[k]] for k in options}
    if 'title' in options and not visual.get('visualContainerObjects', {}).get('title'):
        props['show'] = lit('true')
    _format(patch, 'vco', 'title', props)


def _format(patch, block, name, props):
    items = patch.setdefault(block, {})
    if not isinstance(items, dict) or name in items:
        raise ValueError(f'{block}.{name} 配置冲突')
    items[name] = [{'properties': props}]


def _axis(visual, patch, key):
    kind = visual.get('visualType')
    if kind not in AXIS_CHARTS:
        raise ValueError(f'{kind} 不支持 {key}')
    options = patch.pop(key)
    if not isinstance(options, dict) or not options or options.keys() - {'start', 'end', 'fontSize', 'type'}:
        raise ValueError(f'{key} 仅支持 start、end、fontSize 和显式连续轴 type')
    if not all(_number(x) for k, x in options.items() if k != 'type'):
        raise ValueError(f'{key} 必须是有限数值')
    _, props = _axis_properties(key, options)
    category = key == ('yAxis' if kind in BAR_CHARTS else 'xAxis')
    if 'type' in options:
        if not category or options['type'] != 'continuous' or kind == 'waterfallChart':
            raise ValueError(f'{key} 仅允许在分类字段侧明确指定 continuous')
        props['axisType'] = lit("'Scalar'")
    name = 'categoryAxis' if category else 'valueAxis'
    role = ('X' if kind == 'scatterChart' else 'Category') if category else 'Y'
    projections = visual.get('query', {}).get('queryState', {}).get(role, {}).get('projections')
    if not projections:
        raise ValueError(f'{key} 缺少 {role} 绑定')
    if {'start', 'end', 'type'} & options.keys():
        if category and (kind == 'waterfallChart' or len(projections) != 1):
            raise ValueError(f'{key} 不支持固定范围')
        existing = visual.get('objects', {}).get(name) or [{}]
        old = existing[0].get('properties', {})
        if category and 'type' not in options and old.get('axisType', lit("'Scalar'")) != lit("'Scalar'"):
            raise ValueError(f'{key} 不是连续轴')
        bounds = dict(options)
        for field in ('start', 'end'):
            if field not in options and field in old:
                raw = old[field].get('expr', {}).get('Literal', {}).get('Value', '')
                try:
                    bounds[field] = float(raw.rstrip('DL'))
                except ValueError as exc:
                    raise ValueError(f'{key}.{field} 不是固定数值，无法核对范围') from exc
        _axis_properties(key, bounds)
    _format(patch, 'objects', name, props)


def _edit(data, request):
    if not isinstance(request, dict) or not request:
        raise ValueError('补丁必须是非空对象')
    patch = deepcopy(request)
    after = deepcopy(data)
    if 'position' in patch:
        position = patch.pop('position')
        if not isinstance(position, dict) or not position or position.keys() - {'x', 'y', 'width', 'height', 'z', 'tabOrder'}:
            raise ValueError('position 只接受 x、y、width、height、z、tabOrder')
        for key, value in position.items():
            if (not _number(value) or (key in ('width', 'height') and value <= 0)
                    or (key in ('tabOrder', 'z') and (type(value) is not int or value < 0))):
                raise ValueError(f'position.{key} 无效')
        after.setdefault('position', {}).update(position)
    visual = after['visual']
    _title(visual, patch)
    for key in ('xAxis', 'yAxis'):
        if key in patch:
            _axis(visual, patch, key)
    if patch:
        _apply_patch_node(visual, patch)
    json.dumps(request, allow_nan=False)
    return after


def definition(raw):
    data = json.loads(raw, object_pairs_hook=unique_keys)
    if not isinstance(data, dict):
        raise ValueError('PBIR 定义必须为对象')
    return data


def difference(before, after, page, name):
    return _changes(before, after, prefix=('pages', page, 'visuals', name))


def plan_visual(data, request, page, name):
    if not isinstance(data.get('visual'), dict):
        raise ValueError('缺少 visual 对象')
    if not isinstance(request, dict):
        raise ValueError('补丁必须是非空对象')
    request = request.copy()
    try:
        if 'expect' in request:
            expected = _edit(data, request.pop('expect'))
            for entries in difference(data, expected, page, name).values():
                if entries:
                    raise ValueError(f"更新前提不符 {entries[0]['path']}")
        after = _edit(data, request)
        json.dumps(after, allow_nan=False)
    except (AttributeError, IndexError, KeyError, TypeError, OverflowError) as exc:
        raise ValueError('补丁或现有视觉格式错误') from exc
    return after, difference(data, after, page, name)
