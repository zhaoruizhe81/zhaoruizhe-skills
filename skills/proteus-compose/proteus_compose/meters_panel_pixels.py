"""Read the 8.17 DLA's own tracks, cursor labels and scroll positions at 100% DPI."""

import re
from decimal import Decimal
from itertools import groupby

from .evidence_io import EvidenceMissing, sha
from .meters_pixels import _image, _native_logic, _visible, analyser_panel
from .validation import require

_LABELS = '14dec71a1dd4dccf05d02bd99c6d28b270c20bc83433b4327c5efbf6a22254ec'
_DEFAULT = '1e0f72c9cc40e6a23940b6bd703d813d86faf8c8ce0087c7ad0d654a841b175d'
_REST = '67c5dae02a6585545c58e1609971266cc992d68f8569227e940d8389fe8737e1'
_SLIDERS = {_DEFAULT: 'any', '2b425a39b8a8efa9277c72bdacdd76a0058d460091c97bd7c9d79ffedcb4737b': 'right'}

# Red-channel masks from bus4 and panel2. The green channel also contains the bus crossings.
_MASKS = {
    '0': (2032, 8188, 15390, 28679, 24579, 24579, 24579, 28679, 16382, 8188),
    '1': (24, 24, 12, 32766, 32767),
    '2': (24584, 30734, 31750, 27651, 26115, 25347, 25475, 25031, 24830, 24636),
    '3': (2056, 14350, 12302, 24579, 24771, 24771, 24771, 28918, 16318, 7960),
    '4': (1792, 1920, 1728, 1648, 1592, 1548, 32766, 32767, 32767, 1536),
    '5': (2048, 14584, 12543, 24647, 24675, 24675, 24675, 28899, 16323, 8067),
    '6': (4080, 8188, 14798, 28903, 24675, 24675, 24675, 28903, 16334, 8076),
    '7': (3, 3, 3, 31747, 32643, 2019, 243, 63, 15, 7),
    '8': (3584, 16188, 14846, 28903, 24771, 24771, 24771, 29159, 16382, 7964),
    '9': (120, 14844, 14798, 25479, 25347, 25347, 25347, 12678, 16382, 4092),
    'A': (16384, 30720, 16128, 4032, 1016, 831, 775, 799, 1020, 2016, 16256, 31744, 24576),
    'B': (32767, 32767, 24771, 24771, 24771, 24771, 24771, 24771, 29159, 16382, 7964),
    'C': (992, 4088, 7740, 14342, 28679, 24579, 24579, 24579, 24579, 28679, 14350, 7196, 3096),
    'D': (32767, 32767, 24579, 24579, 24579, 24579, 24579, 24579, 28679, 14350, 8188, 4088),
    'E': (32767, 32767, 24771, 24771, 24771, 24771, 24771, 24771, 24771, 24771, 24579),
    'F': (32767, 32767, 195, 195, 195, 195, 195, 195, 195, 3),
    'S': (1024, 7228, 14462, 28775, 24771, 24771, 24771, 24771, 24963, 29062, 16142, 7948),
    'm': (32752, 32752, 480, 32, 48, 48, 32752, 32736, 224, 48, 48, 48, 32752, 32736),
    '.': (24576,) * 3, '-': (768,) * 6,
}
_FONT = {v: k for k, v in _MASKS.items()}
_FONT[_MASKS['A'] * 2] = 'AA'


def _glyphs(image, left, right, top, marker=None):
    pixels = image.load()
    masks = [0 if x == marker else sum((pixels[x, top + y][0] > 70) << y for y in range(15))
             for x in range(left, right)]
    start = left
    for ink, run in groupby(masks, key=bool):
        pattern = tuple(run)
        if ink:
            yield start, start + len(pattern), _FONT.get(pattern, '?')
        start += len(pattern)


def _cursor(plain, image, x, marker=None):
    from PIL import ImageChops
    _visible(all(image.crop((x, y, x + 1, z)).getextrema() == ((128, 128),) * 3 for y, z in ((32, 418), (442, 859))),
             f'未看到完整游标 x={x}')
    diff = ImageChops.difference(image, plain)
    diff.paste(0, (x, 32, x + 1, 859))
    diff.paste(0, (217, 418, 1019, 442))
    _visible(diff.crop((217, 32, 1019, 859)).getbbox() is None, '游标与底图不在同一捕获页')
    text = ''.join(ch for _, _, ch in _glyphs(image, max(217, x-170), min(1019, x+170), 422, marker))
    match = re.fullmatch(r'(-?[0-9]+\.[0-9]+)(m?S)([0-9A-F?]{4})', text)
    _visible(match, f'游标字形未标定 x={x} {text!r}')
    unit = 10**12 if match[2] == 'S' else 10**9
    return {'x': x, 'display': text, 'atPs': int(Decimal(match[1]) * unit),
                'stepPs': unit // 10**len(match[1].split('.')[1])}


def _scale(image, mode):
    panel = analyser_panel(image)
    _visible(panel.get('displayScaleText') == '0.1' and panel.get('captureResolutionText') == '0.5m' and
             panel.get('positionText') == '25' and sha(image.crop((167, 58, 207, 859)).tobytes()) == _LABELS,
             '标签、位置或刻度未标定')
    slider = _SLIDERS.get(sha(image.crop((5, 58, 165, 98)).tobytes()))
    _visible(slider and sha(image.crop((5, 98, 165, 859)).tobytes()) == _REST, '触发控件未标定')
    require(mode is None or slider == mode, '捕获期间 A0 滑块发生变化')
    return slider, panel


def _thumb(image):
    cols = [x for x in range(168, 1024) if image.getpixel((x, 880)) == (133, 133, 133)]
    _visible(len(cols) in (161, 162) and cols[-1] - cols[0] + 1 == len(cols), '水平滑块未标定')
    return [cols[0], cols[-1]]


def _marker(image):
    pixels = image.load()
    found = [x for x in range(217, 1017) if pixels[x, 58] == (128, 128, 128)]
    if not found:
        return None
    _visible(len(found) == 1 and 218 <= found[0] < 1016 and
             all(pixels[found[0], y] == ((128,) * 3 if (y-58) % 6 < 3 else (0,) * 3)
                 for y in range(58, 859)), '零点虚线被遮挡或未标定')
    return found[0]


def _word(image, lines, x):
    levels = [image.getpixel((x, 59 + 40 * int(pin[1:])))[2] == 63 for pin in lines]
    return sum(level << bit for bit, level in enumerate(levels))


def _bus(image, view, lines):
    pixels, marker = image.load(), view['markerX']
    tracks = [view['traces'][pin] for pin in lines]
    crossings = [x for x in range(217, 1017) if pixels[x, 718][2] == 63]
    _visible(not any(t.get('unresolvedColumns') or t.get('clippedColumns') or
                     (marker and t['maskedColumn']['leftLevel'] != t['maskedColumn']['rightLevel']) for t in tracks),
             '参照通道含模糊边沿')
    require(crossings == sorted({e['x'] for t in tracks for e in t['edges']}), 'B0 交叉点与参照边沿不符')
    # Verify the green X-shaped boundaries and rails independently of the grey hex glyphs.
    limits = {x+i: abs(i) for x in crossings for i in range(-3, 4)}
    for x in range(217, 1017):
        if x == marker:
            continue
        ink = (0, 210 if (x-217) % 40 == 0 else 146, 63)
        dx = limits.get(x)
        actual = [abs(y-718) for y in range(699, 738) if pixels[x, y] == ink]
        expected = [19, 19] if dx is None else [abs(y) for y in range(-19, 20) if (abs(y)+2)//6 == dx]
        _visible(actual == expected, f'B0 轨道不清晰 x={x}')
    words = []
    for left, right in zip([217, *crossings], [*crossings, 1017]):
        text = ''.join(ch for _, _, ch in _glyphs(image, left, right, 710, marker))
        item = {'pixels': [left, right], 'hex': None}
        if re.fullmatch('[0-9A-F]{2}', text):
            x = (left + right) // 2
            require(int(text, 16) == _word(image, lines, x + (x == marker)), f'B0 字值与独立轨道不符 x={x}')
            item['hex'] = text
        elif not text and right-left <= 25:
            item['reason'] = 'noLabel'
        elif marker is not None and left < marker < right and abs((left+right)//2 - marker) <= 14:
            item['reason'] = 'zeroMarker'
        else:
            raise EvidenceMissing(f'B0 字形未标定 x={left}…{right}')
        words.append(item)
    return words


def _view(get, prefix, plan, record, gaps):
    image = get(prefix)
    panel = analyser_panel(image)
    marker = _marker(image)
    view = _native_logic(image, record, panel, channels=plan['channels'], marker=marker)
    view['markerX'] = marker
    view.update(thumb=_thumb(image), cursors=[])
    if 'B0' in plan.get('buses', {}):
        view['B0'] = _bus(image, view, plan['buses']['B0'])
    for x in (257, 617, 977):
        cursor = get(f'{prefix}-{x}')
        try:
            item = _cursor(image, cursor, x, marker)
            # The rightmost page can show 0000 despite high traces. Keep both observations.
            suffix = item['display'][-4:]
            item['wordComparison'] = 'untested'
            if '?' not in suffix and x != marker and all(image.getpixel((x, 75+40*int(p[1:])))[2] != 63
                                                         for p in plan['channels']):
                pins = plan['channels']
                value = sum(_word(image, [p], x) << int(p[1:]) for p in pins)
                mask = sum(1 << int(p[1:]) for p in pins)
                item['wordComparison'] = 'match' if int(suffix, 16) & mask == value else 'mismatch'
            view['cursors'].append(item)
        except EvidenceMissing as exc:
            gaps.append(f'{prefix} {exc}')
    if len(view['cursors']) == 3:
        center = view['cursors'][1]
        for cur in view['cursors']:
            delta = (cur['x'] - center['x']) * view['psPerPixel']
            require(abs(cur['atPs'] - center['atPs'] - delta) <= (cur['stepPs'] + center['stepPs']) // 2,
                    '三点游标与屏幕刻度不符')
        half = 400 * view['psPerPixel']
        view.update(cursorWindowPs=[center['atPs'] - half, center['atPs'] + half],
                    cursorUncertaintyPs=center['stepPs'] // 2 + view['uncertaintyPs'])
        if marker is not None:
            require(abs(center['atPs'] + (marker - center['x']) * view['psPerPixel']) <= view['cursorUncertaintyPs'],
                    '原生虚线与三点游标的零点冲突')
    return image, view


def _buffer(views, result):
    _visible('left' in views and 'right' in views, '未取左右极限视图')
    left, right = views['left'], views['right']
    _visible(left['thumb'][0] == 188 and right['thumb'][1] == 1004, '水平滑块未抵达已标定的两端')
    _visible('cursorWindowPs' in left and 'cursorWindowPs' in right, '缺少极限视图时标')
    start, end = left['cursorWindowPs'][0], right['cursorWindowPs'][1]
    require(start < 0 < end, '极限游标未跨越零点')
    error = left['cursorUncertaintyPs'] + right['cursorUncertaintyPs']
    result['buffer'] = {'scope': 'scrollableDisplay', 'startPs': start, 'endPs': end, 'spanPs': end - start,
                            'spanUncertaintyPs': error, 'capacitySamples': None, 'truncation': 'unknown',
                            'sampledPages': list(views), 'fullContents': False}


def review(folder, images, plan, record, times, checks, result):
    gaps = []
    mode = None

    def get(label):
        image = _image(folder, images[label], f'logic-{label}.png')
        _scale(image, mode)
        return image

    initial, board = _scale(get('before'), None)
    _visible(initial == 'any' and board['captureButton'] == 'unlit', '初始面板状态不符')
    mode = _scale(get('slider'), 'right')[0] if 'slider' in images else initial
    result['sliderA0'] = mode
    previous = None
    for i, at in enumerate(times):
        ready = get(f'{i}-ready')
        _visible(analyser_panel(ready)['captureButton'] == 'unlit', 'Capture 之前未熄灭')
        if previous is None:
            _visible(analyser_panel(ready)['traceArea'] == 'emptyGrid', '首轮缺少空网格')
        else:
            require(ready.crop((217, 58, 1018, 859)).tobytes() == previous, '重新启动前波形发生变化')
        lamps = [analyser_panel(get(f'{i}-{stage}'))['captureButton'] for stage in ('armed', 'running')]
        _visible(lamps[0] == 'pink', f'第 {i} 轮未观察到点亮')
        views = {}
        result['captures'].append({'index': i, 'pausedNs': at, 'lamps': lamps, 'views': views})
        for name in ('home', 'zero', 'left', 'right'):
            prefix = f'{i}-{name}'
            if prefix in images:
                image, views[name] = _view(get, prefix, plan, record, gaps)
        end = get(f'{i}-end')
        _visible(analyser_panel(end)['captureButton'] == 'unlit', 'Capture 读数尚未完成')
        previous = end.crop((217, 58, 1018, 859)).tobytes()
        require(image.crop((217, 58, 1018, 859)).tobytes() == previous, '暂停读图期间面板发生变化')
    checks['nativeAnalyzer'] = 'pass'
    if len(times) < plan['count']:
        gaps.append('独立重臂次数不足')
    elif len(times) > 1:
        checks['consecutive'] = 'pass'
    views = result['captures'][0]['views']
    if plan.get('buffer'):
        try:
            _buffer(views, result)
            checks['buffer'] = 'pass'
        except EvidenceMissing as exc:
            gaps.append(str(exc))
    if 'trigger' in plan:
        zero = views.get('zero', {})
        gap = zero.get('traces', {}).get('A0', {}).get('maskedColumn')
        if mode != 'right' or not gap or 'cursorWindowPs' not in zero or gap['leftLevel'] == gap['rightLevel']:
            gaps.append('缺少 A0 右档、零点虚线或原生游标')
        else:
            edge = plan['trigger']['edge']
            require((gap['leftLevel'], gap['rightLevel']) == ((1, 0) if edge == 'falling' else (0, 1)),
                    '零点两侧的 A0 电平与要求的边沿冲突')
            delta = zero['psPerPixel'] + zero['cursorUncertaintyPs']
            result['trigger'] = {'pin': 'A0', 'edge': edge, 'markerX': zero['markerX'], 'windowPs': zero['cursorWindowPs'],
                                     'bracketPs': [-delta, delta], 'markerLevel': None, 'source': 'adjacentLevels'}
            checks['trigger'] = 'pass'
    if plan.get('buses'):
        words = [w for c in result['captures'] for v in c['views'].values() for w in v.get('B0', [])]
        values = [int(w['hex'], 16) for w in words if w['hex'] is not None]
        patterns = {tuple((v >> bit) & 1 for v in values) for bit in range(8)}
        if set(plan['buses']) != {'B0'} or len(patterns) != 8 or not all(min(p) != max(p) for p in patterns):
            gaps.append('仅标定 B0，需要八个位各有两种电平且变化可区分')
        else:
            result['B0'] = {'lsbFirst': plan['buses']['B0'], 'readable': len(values), 'unknown': len(words)-len(values)}
            checks['buses'] = 'pass'
    return gaps
