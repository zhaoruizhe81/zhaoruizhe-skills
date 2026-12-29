"""对生成前的 PBIR 节点和磁盘回读的节点执行相同的静态布局检查。"""

import math
import re
from decimal import Decimal


def _get(value, *keys):
    for key in keys:
        if isinstance(value, dict):
            value = value.get(key)
        elif isinstance(value, list) and isinstance(key, int) and 0 <= key < len(value):
            value = value[key]
        else:
            return None
    return value


def _literal(obj, *keys):
    raw = _get(obj, *keys, 'expr', 'Literal', 'Value')
    if isinstance(raw, str) and raw.startswith("'") and raw.endswith("'"):
        return raw[1:-1].replace("''", "'")
    return raw


def _font(props, default):
    raw = _literal(props, 'fontSize')
    if isinstance(raw, str) and re.fullmatch(r'\d+(?:\.\d+)?[DL]?', raw):
        size = float(raw.rstrip('DL'))
        if 0 < size < 10000:
            return size
    return default


def _luminance(color):
    if not isinstance(color, str) or not re.fullmatch(r'#[a-fA-F0-9]{6}', color):
        return None
    total = 0
    for offset, weight in ((1, .2126), (3, .7152), (5, .0722)):
        c = int(color[offset:offset + 2], 16) / 255
        total += weight * (c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4)
    return total


def _contrast(container, title, objects):
    background = _get(container, 'background', 0, 'properties')
    # 只有明确启用且不透明的背景可用于比较，不能从主题名推断实际底色。
    base = None
    if (_literal(background, 'show') == 'true' and
            _literal(background, 'transparency') in ('0', '0D', '0L')):
        base = _literal(background, 'color', 'solid', 'color')
    pairs = []
    if _literal(title, 'show') == 'true':
        bg = _literal(title, 'background', 'solid', 'color') if 'background' in title else base
        pairs.append(('标题', _literal(title, 'fontColor', 'solid', 'color'), bg))
    paragraphs = _get(objects, 'general', 0, 'properties', 'paragraphs')
    for p in paragraphs if isinstance(paragraphs, list) else []:
        runs = _get(p, 'textRuns')
        for run in runs if isinstance(runs, list) else []:
            if _get(run, 'value'):
                pairs.append(('文本框', _get(run, 'textStyle', 'color'), base))
    for label, fg, bg in pairs:
        a, b = _luminance(fg), _luminance(bg)
        if a is None or b is None:
            continue
        ratio = (max(a, b) + .05) / (min(a, b) + .05)
        if ratio < 3:
            yield f'{label}对比度低（{fg} / {bg}，{ratio:.2f}:1），请拉开文字与背景的明暗差异'


def _text_width(text, size):
    return size * sum(.72 if c.isascii() else 1.4 for c in text)


def _text_risks(visual, width, height):
    objects = visual.get('objects')
    container = visual.get('visualContainerObjects')
    title = _get(container, 'title', 0, 'properties')
    yield from _contrast(container, title, objects)
    kind = visual.get('visualType')
    projections = _get(visual, 'query', 'queryState', 'Values', 'projections')
    if kind == 'card' and _literal(title, 'show') == 'true':
        text = _literal(title, 'text')
        if not isinstance(text, str) or not text:
            return
        pt = _font(title, 16)
        if '\n' in text or _text_width(text, pt) > width - 20:
            yield f'卡片标题可能换行或截断（{pt:g} 磅），建议加宽卡片或调小 titleSize'
        show = _literal(objects, 'categoryLabels', 0, 'properties', 'show')
        label = _get(projections, 0, 'nativeQueryRef')
        if show == 'true' and isinstance(label, str) and label and label in text:
            yield '卡片类别标签与标题重复，建议设 showCategoryLabel 为 false'
        value_pt = _font(_get(objects, 'labels', 0, 'properties'), 0)
        if value_pt and 16 + 2 * pt + 1.8 * value_pt + (24 if show == 'true' else 0) > height:
            yield '卡片高度可能不足，建议增加高度或减小数字字号 fontSize'
    elif kind == 'tableEx' and isinstance(projections, list) and projections:
        pt = _font(_get(objects, 'columnHeaders', 0, 'properties'), 10)
        headers = [str(_get(item, 'displayName') or _get(item, 'nativeQueryRef') or '')
                   for item in projections]
        needed = sum(max(48, _text_width(header, pt) + 20) for header in headers)
        if needed > width:
            yield (f'表格列宽可能不足（{len(headers)} 列表头估算需 {math.ceil(needed)}，实际宽 {width:g}），'
                   '建议加宽表格或缩短列名')


def _intersection(a, b):
    left, top = max(a[0], b[0]), max(a[1], b[1])
    right, bottom = min(a[2], b[2]), min(a[3], b[3])
    if right > left and bottom > top:
        return left, top, right, bottom
    return None


def _rect_text(rect):
    x, y, r, b = rect
    return f'x={float(x):g}, y={float(y):g}, w={float(r-x):g}, h={float(b-y):g}'


def _allowed_pairs(page, specs, errors):
    pairs = set()
    for name, v in specs.items():
        others = v.get('allowOverlapWith', [])
        if not isinstance(others, list):
            errors.append(f'{page}/{name}: allowOverlapWith 必须为同页视觉名数组')
            continue
        for other in others:
            if not isinstance(other, str) or other == name or other not in specs:
                errors.append(f'{page}/{name}: allowOverlapWith 应指定同页其他视觉，实际 {other!r}')
            else:
                pairs.add(frozenset((name, other)))
    return pairs


def check_layout(page, width, height, nodes, specs, errors, warnings):
    """按页面检查。spec 只提供允许叠放的视觉对，矩形和样式均取自节点。"""
    for key, value in (('width', width), ('height', height)):
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            errors.append(f'{page}/page.json: {key} 无效 {value!r}')
            return
    allowed = _allowed_pairs(page, specs, errors)
    # 以 JSON 十进制坐标求交，避免 0.1 + 0.2 与 0.3 贴边时报出微小交叠。
    canvas = (0, 0, Decimal(str(width)), Decimal(str(height)))
    visible = []
    for name, node in nodes.items():
        where = f'{page}/{name}'
        x, y, w, h = (_get(node, 'position', k) for k in ('x', 'y', 'width', 'height'))
        if (any(type(n) not in (int, float) or not math.isfinite(n) for n in (x, y, w, h))
                or w <= 0 or h <= 0 or not math.isfinite(x + w) or not math.isfinite(y + h)):
            errors.append(f'{where}: position 坐标或宽高无效 {x!r}, {y!r}, {w!r}, {h!r}')
            continue
        left, top, dx, dy = (Decimal(str(n)) for n in (x, y, w, h))
        rect = (left, top, left + dx, top + dy)
        shown = _intersection(rect, canvas)
        if shown is None:
            errors.append(f'{where}: 完全越界，画布 {width:g}×{height:g}，{_rect_text(rect)}')
            continue
        if shown != rect:
            warnings.append(f'{where}: 部分越界，画布 {width:g}×{height:g}，{_rect_text(rect)}，'
                            f'可见范围 {_rect_text(shown)}')
        visual = node.get('visual')
        if not isinstance(visual, dict):
            continue
        warnings.extend(f'{where}: {risk}' for risk in _text_risks(visual, w, h))
        shape = None
        if visual.get('visualType') == 'shape':
            shape = _literal(visual, 'objects', 'shape', 0, 'properties', 'tileShape')
            if shape == 'line':
                continue
        z = _get(node, 'position', 'z')
        for other, box, other_shape, other_z in visible:
            overlap = _intersection(shown, box)
            if not overlap or frozenset((other, name)) in allowed:
                continue
            # 只有位于下层并覆盖对方的矩形装饰才视为背景。
            if type(z) in (int, float) and type(other_z) in (int, float):
                if ((shape == 'rectangle' and z < other_z and overlap == box) or
                        (other_shape == 'rectangle' and other_z < z and overlap == shown)):
                    continue
            label = '完全重合' if box == shown else '相互遮挡风险'
            warnings.append(f'{page}/{other} 与 {where}: {label}，交叠范围 {_rect_text(overlap)}')
        visible.append((name, shown, shape, z))
