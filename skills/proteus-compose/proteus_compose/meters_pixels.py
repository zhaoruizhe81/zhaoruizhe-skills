"""Read 8.17 paused bitmaps. A missing glyph or an obscured trace is a gap."""

from decimal import Decimal
import os
import re

from .evidence_io import EvidenceMissing, digest, evidence_file, sha
from .validation import keys, read_json, require
from . import capture_io, injection_review
from .runtime import ANALOG_MODEL, ANALOG_SHA256
from .instruments import DC_MODELS, LOGIC_INPUTS


# Columns from the 100% DPI status bar, as measured in scripts/demo_pixels.py.
_PAUSED = (511, 17, 17, 17, 14, 0, 384, 96, 46, 35, 44, 224, 256, 0, 255, 256,
           256, 256, 256, 255, 0, 128, 398, 273, 273, 273, 226, 0, 0, 511, 273, 273,
           273, 273, 0, 0, 511, 257, 257, 257, 130, 124, 0, 0, 264)
_DIGITS = ((455, 257, 257, 487), (2, 2, 511, 0), (451, 353, 289, 282), (387, 257, 273, 238),
           (80, 76, 487, 64), (415, 265, 265, 241), (190, 273, 273, 499), (1, 193, 33, 13),
           (430, 273, 273, 494), (411, 273, 273, 250))
_RANGES = {2: ('', '1'), 3: ('m', '0.001'), 4: ('u', '0.000001'), 5: ('k', '1000')}
# The printed unit is a separate region below READOUT. Validate it independently of STATE.
_UNIT_RGB = {
    'V': '1284385aa89188f45126fd6a178a0953841ff6d43bdfbddf3e162972dd00a99c',
    'mV': '4eed7e832779e3305decb51b958f83846d7a0fc27598886fa4dddccbab12374c',
    'mA': '57e2ac0fff61ef8240f6ac1b34bbd05e4de9b3bb47ba9344df545a97572c585a',
    'uA': '0e0ee611414e0809ea22542ab3d4f0f7a29caff38c913b2a37cba6c831971b44',
}
# Column masks from 8.17 READOUT, full sheet at 200 dpi. Keep absolute baseline including the point.
_GLYPHS = {
    '+': [512, 512, 512, 8128, 512, 512, 512], '-': [2048] * 5, '.': [32768],
    '0': [16320, 16416, 32784, 32784, 32784, 16416, 16320], '1': [128, 64, 32, 65520],
    '3': [24640, 16416, 33296, 33296, 33552, 17632, 14336],
    '5': [9088, 16752, 33040, 33040, 33040, 16912, 15376],
    '6': [16320, 16928, 33040, 33040, 33040, 16928, 15456],
    '7': [16, 16, 57360, 7696, 400, 112, 16],
}
_MAX_RGB = 'e19c1829fbc2523e8f7a9fbe1c2e5c861a4a34d3794d413807f92da948767853'
_EMPTY_GRID = 'c6a4a0981f9e9e2e5044390e22bb3216f9548484fd7bb04361c6d00fc24fb1ba'
_CURSOR_GRID = 'da2bad59cac88e6d51f61db14b5b6aa77fd1798920be01e37ce21abae03f15be'
_CAPTURE = 'cd35b9f3fc406617faa74ae1ccdb2ae35924414925e1b8afb6156b0d9b9722f9'
_PINK_CAPTURE = '8cd1e452e65076c726c5d31f6bd55385c933461d6589146e6965d2bb71babaac'
_CAPTURE_POINT = [1184, 247]
_LABELS_A0_A4 = 'c34729929ca38d8f7a0553a4578787ffd75b0d8b46de77ba967ac696581f52c5'
_RESOLUTION_DIAL = '94e08950900303a30658e7b47e657ee205dd99896499821d2fc0f0864936c35e'
_DISPLAY_DIALS = {
    'd91264eaa9284b593cb11a5035a08d51b1f1e1c0c3a8d0421b36c7af5480d72e': (1, '0.5m'),
    'afb04e5588e02cf755e6e771880f33e5d99218f0f25ed53c00c24cc711dbf6c0': (200, '0.1'),
}


def _visible(ok, message):
    if not ok:
        raise EvidenceMissing(message)


def paused(image):
    _visible(image.size == (400, 15), '未标定的状态栏尺寸')
    pixels = image.convert('L').load()
    mask = tuple(sum((pixels[x, y + 3] < 155) << y for y in range(9)) for x in range(133))
    _visible(mask[3:48] == _PAUSED, '状态栏没有清晰的 PAUSED')

    def number(x, count):
        value = 0
        for column in range(x, x + 6 * count, 6):
            glyph = mask[column + 1:column + 5]
            _visible(glyph in _DIGITS, f'暂停时钟第 {column} 列未识别')
            value = value * 10 + _DIGITS.index(glyph)
        return value

    if mask[59] == 256 and mask[115:119] == (176, 296, 328, 208):
        return number(52, 1) * 10**9 + number(61, 9), 1
    _visible((mask[65], mask[80], mask[95]) == (264, 264, 256), '暂停时钟格式未识别')
    h, m, s = (number(x, 2) for x in (52, 67, 82))
    require(m < 60 and s < 60, '暂停时钟越界')
    return (h * 3600 + m * 60 + s) * 10**9 + number(97, 6) * 1000, 1000


def _path(folder, entry, name):
    _visible(isinstance(entry, dict) and 'file' in entry and 'sha256' in entry, f'缺少 {name} 或摘要')
    require(entry['file'] == name and isinstance(entry['sha256'], str), f'{name} 文件绑定不符')
    return evidence_file(folder, name, entry['sha256'])


def _image(folder, entry, name):
    from PIL import Image
    path = _path(folder, entry, name)
    with Image.open(path) as image:
        require(image.format == 'PNG' and image.mode in ('RGB', 'RGBA') and image.width * image.height <= 32_000_000,
                f'{name} 需要原生 RGB PNG')
        if image.mode == 'RGBA':
            _visible(image.getchannel('A').getextrema() == (255, 255), f'{name} 含透明像素')
        raw = image.convert('RGB')
    require(digest(path) == entry['sha256'], f'{name} 读取期间变化')
    return raw


def _frames(folder, trace):
    rows = trace.get('frames')
    _visible(trace.get('complete') is True and isinstance(rows, list) and len(rows) >= 2, '缺少完整的两次暂停')
    require(len(rows) <= 32, '帧数超过单次复判上限')
    last = 0
    for index, row in enumerate(rows):
        require(isinstance(row, dict) and all(type(row.get(k)) is int and row[k] == trace[k] for k in ('pid', 'hwnd')),
                f'第 {index} 帧跨窗口或进程')
        now, resolution = paused(_image(folder, row.get('status'), f'time-{index}.png'))
        after = paused(_image(folder, row.get('after'), f'after-{index}.png'))
        require((now, resolution) == after, f'第 {index} 帧导出期间暂停时刻变化')
        _visible(now > last, f'第 {index} 帧仿真时钟未推进')
        last = now
        sheet = _image(folder, row.get('sheet'), f'frame-{index}.png')
        _visible(sheet.size == (2021, 1421) and tuple(round(n) for n in sheet.info.get('dpi', ())) == (200, 200),
                 '仅标定了 2021×1421、200 dpi 的根图全帧')
        yield index, row, sheet, dict(row, atNs=now, resolutionNs=resolution)


def _journal(folder, trace, project):
    from .health_session import read_journal

    files = list(folder.glob('desktop-*.jsonl'))
    if not files and not {'journal', 'arm', 'reference'}.intersection(trace):
        return None  # The earliest native trials predate Desktop journalling.
    _visible(files, '缺少本轮桌面日志')
    require(len(files) == 1, '桌面日志不唯一')
    path, = files
    signature = digest(path)
    if 'journal' in trace:
        _path(folder, trace['journal'], path.name)
    rows = read_journal(path)
    require(rows[0].get('project') == project.name and rows[0].get('projectSha256') == trace['projectSha256']
            and rows[0]['kind'] == 'desktop', '桌面日志对应工程不符')
    require(all(r.get('pid') == trace['pid'] and r.get('hwnd') == trace['hwnd'] for r in rows[3:]),
            '桌面日志与状态栏的 PID 或主窗不符')
    order = ['queued', 'launch', 'launched', 'open', 'export', 'sdf', 'run']
    arm = trace.get('arm', {})
    stages = [r['stage'] for r in rows]
    activations = [row for row in rows if row['stage'] == 'activate']
    checks = arm.get('checks', [])
    refocus = any(step.get('stage') == 'ready' and step.get('foreground') == trace['hwnd'] for step in checks)
    require(len(activations) <= 1 + int(refocus) and (not arm.get('recheck') or activations),
            'Capture 激活次数与前台检查不符')
    for index, activation in enumerate(activations):
        target = arm.get('before', {}).get('hwnd')
        require(target and activation.get('target') == target and
                ((activation.get('verified') is True and activation.get('foreground') == target) or
                 (activation.get('verified') is False and index == len(activations) - 1 and
                  'armError' in trace and not arm['dispatched'] and 'recheck' not in arm)),
                'Capture 激活记录与分析仪窗口不符')
        order.append('activate')
    if arm.get('dispatched'):
        order.append('dispatch')
    order.append('pause')
    for _ in trace['frames'][1:]:
        order.extend(['resume', 'pause'])
    endings = [['stop', 'close', 'cleanup']]
    if 'reference' in trace:
        endings.append(['resume', 'stop', 'close', 'cleanup'])
    require(any(stages == order + tail for tail in endings), '运行、暂停、恢复或清理顺序不符')
    require(rows[5].get('sha256') == trace['sdf']['sha256'] and rows[5].get('file') == trace['sdf']['file'],
            '桌面日志的 SDF 与原始记录不符')
    if 'dispatch' in stages:
        dispatch = rows[stages.index('dispatch')]
        require(dispatch.get('operation') == 'capture' and dispatch.get('target') == arm['before']['hwnd'],
                'Capture 的窗口与桌面记录不符')
    require(rows[-1]['exited'] and not rows[-1]['forced'] and rows[-1].get('exitCode') == 0, '桌面进程退出异常')
    require(digest(path) == signature, '读取期间桌面日志变化')
    return dict(file=path.name, sha256=signature, pid=trace['pid'], hwnd=trace['hwnd'],
                stages=stages, elapsedNs=rows[-1]['elapsedNs'], exitCode=0, forced=False)


def _range(record):
    state = int(record['properties']['STATE'])
    prefix, factor = _RANGES[state]
    unit = 'V' if record['kind'] == 'dcVoltmeter' else 'A'
    return dict(state=state, displayUnit=prefix + unit, unit=unit, scale=float(factor),
                fullScale=float(Decimal(factor) * 100), load=record['properties'].get('LOAD'))


def _box(record):
    x, y = record['position']
    cx, cy = round(1010 + 20 * x), round(710 - 20 * y)
    return (cx - 28, cy - 16, cx + 28, cy + 4)


def _unit_box(box):
    left, _, right, bottom = box
    return left, bottom + 4, right, bottom + 23


def _check_unit(image, box, unit):
    signature = sha(image.crop(_unit_box(box)).tobytes())
    _visible(signature in _UNIT_RGB.values(), f'显示单位被遮挡或未标定 {unit}')
    require(_UNIT_RGB.get(unit) == signature, f'表盘单位与量程不符，预期 {unit}')


def _read_display(image, box, calibration):
    left, top, right, bottom = box
    _visible(0 <= left < right <= image.width and 0 <= top < bottom <= image.height, '读数窗越过原图')
    display = image.crop(box)
    if sha(display.tobytes()) == _MAX_RGB:
        return '+MAX'
    pixels = display.load()
    width, height = right - left, bottom - top
    columns = []
    for x in range(width):
        mask = 0
        for y in range(height):
            r, g, b = pixels[x, y]
            if x in (0, width - 1) or y in (0, height - 1):
                _visible((r, g, b) == (0, 255, 0), '读数窗边框不完整')
            elif (r, g, b) == (0, 255, 0):
                mask |= 1 << y
            else:
                _visible((r, g, b) == (0, 64, 0), '读数窗背景或颜色异常')
        columns.append(mask)
    _visible(any(columns), '未看到点亮的数字')
    _visible(not columns[1] and not columns[-2], '读数窗边缘被裁切')
    extra = calibration.get('glyphs', {})
    require(isinstance(extra, dict) and not extra.keys() & _GLYPHS.keys(), 'glyphs 仅允许补充未知字模')
    glyphs = _GLYPHS | extra
    lookup = {}
    for char, values in glyphs.items():
        require(len(char) == 1 and char in '+-.0123456789' and isinstance(values, list) and
                1 <= len(values) < width and all(type(v) is int and 0 < v < 1 << height for v in values)
                and tuple(values) not in lookup, f'字模 {char!r} 无效或重复')
        lookup[tuple(values)] = char
    text, start = '', None
    for x, mask in enumerate(columns):
        if mask and start is None:
            start = x
        if not mask and start is not None:
            glyph = tuple(columns[start:x])
            _visible(glyph in lookup, f'未标定字模 x={left + start} {glyph}')
            text += lookup[glyph]
            start = None
    _visible(text == '0.00' or re.fullmatch(r'[+-](?:[0-9]\.[0-9]{2}|[0-9]{2}\.[0-9]|[1-9][0-9]{2})', text),
             '缺少极性、位数异常或超量程')
    return text


def _dc(record, values):
    display = _range(record)
    _visible(len(set(values)) == 1, '各帧示值未稳定')
    if values[0] == '+MAX':
        return dict(display=values[0], indication='overrange', **display)
    value = Decimal(values[0])
    if abs(value) >= 100 and display['displayUnit'] == 'uA':
        # The localised 8.17 font garbles µA. Keep the literal digits and never promote them to SI.
        return dict(display=values[0], indication='aboveNominal', unitSource='IMETER_4 / STATE=4',
                    unitLegible=False, **display)
    _visible(display['displayUnit'] != 'uA', '微安档单位字形异常，缺少可辨识的单位标定')
    _visible(abs(value) < 100 and values[0] != '+88.8', '超量程或仍为初始占位图形')
    step = Decimal(1).scaleb(value.as_tuple().exponent)
    factor = Decimal(str(display['scale']))
    return dict(display=values[0], value=float(value * factor), resolution=float(step * factor), **display)


def analyser_panel(image):
    """Read only calibrated subregions, independent of title-bar focus and screen position."""
    board = dict(size=list(image.size), captureButton='unknown', traceArea='unknown')
    if image.size != (1214, 903):
        return board
    def matches(box, signature):
        return sha(image.crop(box).tobytes()) == signature

    if matches((1084, 228, 1201, 265), _CAPTURE):
        board.update(captureButton='unlit', captureCenter=_CAPTURE_POINT.copy())
    elif matches((1084, 228, 1201, 265), _PINK_CAPTURE):
        board.update(captureButton='pink')
    grid = sha(image.crop((217, 58, 1018, 859)).tobytes())
    if grid in (_EMPTY_GRID, _CURSOR_GRID):
        board.update(traceArea='emptyGrid', gridBox=[217, 58, 1018, 859], pixelsPerDivision=40)
        if grid == _CURSOR_GRID:
            board.update(cursorX=956, cursorTextBox=[897, 413, 1015, 437])
    scale = _DISPLAY_DIALS.get(sha(image.crop((1027, 472, 1206, 681)).tobytes()))
    if scale:
        board['displayScaleText'] = scale[1]
    if matches((1085, 870, 1152, 893), '40667df37f9d26c2d1d5ef7944eff807075f51fda10f3e30b2e287c1583c1b3f'):
        board['captureResolutionText'] = '0.5m'
    if matches((1037, 346, 1199, 426), 'cbc8bb6148b1b533e95e009957c96a888a0cc4e34cd49355ceb97c3b59a8c18f'):
        board['positionText'] = '25'
    return board


def _arm_evidence(folder, trace):
    arm = trace.get('arm')
    require(isinstance(arm, dict) and type(arm.get('dispatched')) is bool, '缺少 Capture 动作状态')
    if arm['dispatched']:
        require(arm.get('center') == _CAPTURE_POINT, '未在标定坐标下发 Capture')
    else:
        require('armError' in trace and 'after' not in arm and 'center' not in arm, '未点击记录与 Capture 证据冲突')
    expected = trace['frames'][0].get('logic')
    _visible(isinstance(expected, dict), '缺少分析仪暂停原图')
    panels = {}
    for key, name in [('before', 'logic-before.png'), ('ready', 'logic-ready.png'),
                      ('recheck', 'logic-recheck.png'), ('after', 'logic-armed.png')]:
        if (key in ('ready', 'recheck') and key not in arm) or (key == 'after' and not arm['dispatched']):
            continue
        item = arm.get(key)
        _visible(isinstance(item, dict), f'缺少 {name}')
        require(all(item.get(k) == expected.get(k) for k in ('pid', 'hwnd', 'title', 'method')),
                'Capture 按钮与暂停图归属不符')
        panels[key] = analyser_panel(_image(folder, item, name))
    checks = arm.get('checks', [])
    require(isinstance(checks, list) and all(isinstance(step, dict) for step in checks) and
            ('recheck' not in arm or 'checks' in arm), 'Capture 点击检查格式不符')
    if arm['dispatched']:
        ready = [panels.get('ready', panels['before'])]
        if 'recheck' in panels:
            ready.append(panels['recheck'])
        require(panels['before']['captureButton'] == 'unlit' and all(
            p['traceArea'] == 'emptyGrid' and p['captureButton'] == 'unlit' for p in ready), 'Capture 前置图不符')
        if 'checks' in arm:
            stages = ['move', 'ready'] + (['recheck'] if 'recheck' in arm else [])
            require('ready' in panels and [row.get('stage') for row in checks] == stages, 'Capture 点击检查顺序不符')
            rect = checks[0].get('rect')
            require(isinstance(rect, list) and len(rect) == 4 and all(type(v) is int for v in rect) and
                    [rect[2] - rect[0], rect[3] - rect[1]] == panels['ready']['size'], 'Capture 窗口尺寸不符')
            point = [rect[i] + _CAPTURE_POINT[i] for i in (0, 1)]
            for row in checks:
                foreground = trace['hwnd'] if row['stage'] == 'ready' and 'recheck' in arm else expected['hwnd']
                require(row.get('pid') == trace['pid'] and row.get('root') == expected['hwnd'] and
                        type(row.get('target')) is int and row['target'] > 0 and row.get('rect') == rect and
                        row.get('foreground') == foreground and (row['stage'] == 'move' or row.get('cursor') == point),
                        'Capture 命中位置、前台或归属不符')
    return dict(arm, panels=panels)


def _native_logic(image, record, panel, *, channels=None, marker=None):
    """Decode visible 8.17 tracks. Preserve gaps where the native marker overwrites the trace."""
    _visible(image.size == (1214, 903) and panel['captureButton'] == 'unlit', '分析仪未完成采集或窗口未标定')
    _visible(sha(image.crop((167, 58, 207, 259)).tobytes()) == _LABELS_A0_A4, '分析仪 A0 至 A4 标签不清晰')
    _visible(sha(image.crop((1027, 687, 1206, 895)).tobytes()) == _RESOLUTION_DIAL, '采样分辨率旋钮或读数未标定')
    scale = _DISPLAY_DIALS.get(sha(image.crop((1027, 472, 1206, 681)).tobytes()))
    _visible(scale, '显示倍率旋钮或读数未标定')
    samples, text = scale
    panel_series = channels is not None
    if channels is None:
        channels = [f'A{i}' for i in range(5)]
    _visible({p for p in LOGIC_INPUTS if record['targets'][p]['sourceNet']} == set(channels),
             '自动读数仅标定连续接线 A0 至 A4')
    props = record['properties']
    # The retained 8.17 dial reads 0.5m, beyond the range listed in the online manual.
    resolution = 500_000_000
    require(abs(Decimal(props['HORIZVAL']) * 10**12 - resolution) < Decimal('.5') and
            Decimal(props['HORIZSCALE']) == samples, '分析仪屏幕刻度与工程属性不符')
    left, right, division = 217, 1017, 40
    ps = resolution * samples // division
    grid = image.load()
    tracks = {}
    for name in channels:
        index = int(name[1:])
        high = 59 + index * division
        low = high + 38
        edges, unresolved, last, transition = [], [], None, None
        clipped = []
        gap = None
        for x in range(left, right):
            if panel_series and x == marker:
                _visible(last is not None and transition is None, f'{name} 零点左侧电平不清晰')
                gap = dict(x=x, level=None, leftLevel=last, reason='zeroMarker')
                continue
            # Native traces have a second colour where they cross a vertical grid line.
            line = (x - left) % division == 0
            bg = (0, 64, 0) if line else (0, 0, 0)
            ink = (0, 210, 63) if line else (0, 146, 63)
            column = [grid[x, y] for y in range(high, low + 1)]
            _visible(grid[x, high - 1] == grid[x, low + 1] == (0, 64, 0), f'{name} 网格遮挡 x={x}')
            if column == [ink] * len(column):
                _visible(x-1 != marker, f'{name} 零点右侧电平不清晰')
                if panel_series and x in (left, right - 1):
                    clipped.append(x)
                    continue
                _visible(last is not None and transition is None, f'{name} 边沿模糊 x={x}')
                transition = x
                continue
            level = int(column[0] == ink)
            expected = [bg] * len(column)
            expected[0 if level else -1] = ink
            _visible(column == expected, f'{name} 轨迹不完整或被遮挡 x={x}')
            if last is None:
                initial = level
            elif x-1 == marker:
                gap['rightLevel'] = level
            elif transition is not None:
                boundary = dict(x=transition, fromLeftPs=(transition - left) * ps)
                if last == level:
                    # A single full-height column returning to the same level has no measurable width.
                    unresolved.append(dict(boundary, adjacentLevel=level, widthStatus='untested'))
                else:
                    edges.append(dict(boundary, level=level))
                transition = None
            else:
                _visible(last == level, f'{name} 缺少可见边沿 x={x}')
            last = level
        _visible(transition is None, f'{name} 右边沿截断')
        tracks[name] = dict(endpoint=record['targets'][name]['endpoint'], highY=high, lowY=low,
                            initial=initial, edges=edges)
        if unresolved:
            tracks[name]['unresolvedColumns'] = unresolved
        if clipped:
            tracks[name]['clippedColumns'] = clipped
        if gap:
            tracks[name]['maskedColumn'] = gap
    return dict(traces=tracks, scope='visiblePixelsOnly', timeOrigin='leftGridLine',
                windowPs=[0, (right - left) * ps], psPerPixel=ps, uncertaintyPs=resolution + ps,
                calibration=dict(source='native817', left=left, right=right, pixelsPerDivision=division,
                                 samplesPerDivision=samples, resolutionPs=resolution, divisionPs=resolution * samples,
                                 displayScaleText=text, captureResolutionText=panel['captureResolutionText'],
                                 traceRGB=[0, 146, 63], gridCrossingRGB=[0, 210, 63]))


def _logic(image, record, calibration):
    """Only sample a trace if its entire visible width and the time scale are identified."""
    panel = analyser_panel(image)
    _visible(panel['traceArea'] != 'emptyGrid', '分析仪波形区仅有网格，未见任何捕获轨迹')
    if calibration is None or (image.size == (1214, 903) and panel.get('captureResolutionText') == '0.5m'):
        require(calibration is None, '原生 0.5m 轨道从面板直接标定，不接受外部刻度或触发点')
        return _native_logic(image, record, panel)
    keys(calibration, {'size', 'left', 'right', 'resolutionPs', 'samplesPerDivision', 'pixelsPerDivision',
                       'triggerX', 'triggerSource', 'rows', 'captureComplete'}, set(), 'logic')
    _visible(calibration['captureComplete'] is True, '分析仪尚未完成采集')
    require(calibration['size'] == list(image.size), '分析仪窗口尺寸与标定不符')
    fields = ('left', 'right', 'resolutionPs', 'samplesPerDivision', 'pixelsPerDivision', 'triggerX')
    require(all(type(calibration[k]) is int for k in fields), '逻辑分析仪刻度应为整数')
    left, right, resolution, samples, pixels, trigger = (calibration[k] for k in fields)
    require(0 <= left < right <= image.width and right - left >= 8 and left <= trigger < right and
            500 <= resolution <= 200_000_000 and 1 <= samples <= 1000 and 1 <= pixels <= right - left,
            '逻辑分析仪时窗、触发位置或刻度不符')
    rows = calibration['rows']
    connected = {p for p in LOGIC_INPUTS if record['targets'][p]['sourceNet']}
    keys(rows, connected, set(), 'logic.rows')
    require(isinstance(calibration['triggerSource'], str) and calibration['triggerSource'] in connected | {'any'},
            '触发源未接线')
    ps = resolution * samples / pixels
    require((right - left) * samples <= 40000 * pixels, '窗口超过 40000 个样本')
    traces, occupied = {}, set()
    grid = image.load()
    for name, row in rows.items():
        keys(row, {'highY', 'lowY', 'rgb'}, set(), name)
        high, low, color = row['highY'], row['lowY'], row['rgb']
        require(type(high) is int and type(low) is int and 0 <= high < low < image.height and
                occupied.isdisjoint(range(high, low + 1)) and isinstance(color, list) and len(color) == 3 and
                all(type(v) is int and 0 <= v <= 255 for v in color) and max(color) - min(color) >= 40,
                f'{name} 轨道交叠或颜色、纵坐标无效')
        occupied.update(range(high, low + 1))
        rgb = tuple(color)
        edges, last, transition = [], None, None
        for x in range(left, right):
            hi, lo = grid[x, high] == rgb, grid[x, low] == rgb
            _visible(hi or lo, f'{name} 轨迹在 x={x} 中断')
            if hi and lo:
                _visible(last is not None and transition is None and
                         all(grid[x, y] == rgb for y in range(high, low + 1)), f'{name} 边沿模糊 x={x}')
                transition = x
                continue
            level = int(hi)
            if last is None:
                initial = level
            elif transition is not None:
                _visible(last != level, f'{name} 可能存在未分辨的窄脉冲 x={transition}')
                edges.append(dict(x=transition, level=level, relativePs=(transition - trigger) * ps))
                transition = None
            else:
                _visible(last == level, f'{name} 缺少可见边沿 x={x}')
            last = level
        _visible(transition is None, f'{name} 右端截断')
        traces[name] = dict(initial=initial, edges=edges, endpoint=record['targets'][name]['endpoint'])
    return dict(traces=traces, psPerPixel=ps, uncertaintyPs=resolution + ps,
                windowPs=[(left - trigger) * ps, (right - 1 - trigger) * ps], calibration=calibration,
                bufferTruncation='unknown', scope='visiblePixelsOnly')


MIDPOINT_PLAN = dict(schemaVersion=1, channels={'mid': 'R1.2'}, startPs=0, endPs=4_000_000_000_000,
            maxStepPs=1_000_000_000)


def compare_midpoint(folder, trace, frames, reading):
    if len(frames) < 2 or 'value' not in reading or 'resolution' not in reading:
        raise EvidenceMissing('同窗对照需要两次暂停及稳定的数值示值')
    ref = trace.get('reference')
    if not isinstance(ref, dict) or not ref.get('rawSha256'):
        raise EvidenceMissing('同窗模拟量原始回调不完整')
    session = ref.get('session')
    require(ref.get('modelSha256') == ANALOG_SHA256 and isinstance(ref.get('configSha256'), str) and
            isinstance(ref['rawSha256'], str) and isinstance(session, str) and
            re.fullmatch('[a-f0-9]{32}', session), '同窗模拟量记录器或会话错误')
    # Archives may omit a duplicate DLL. A local copy, when present, must match the pinned model too.
    models = folder if os.path.lexists(folder / ANALOG_MODEL.name) else ANALOG_MODEL.parent
    evidence_file(models, ANALOG_MODEL.name, ref['modelSha256'])
    config = evidence_file(folder, 'analog-00.in', ref.get('configSha256'))
    require(config.read_bytes() == capture_io.config_text({'sourcePin': 0}, MIDPOINT_PLAN, session).encode('ascii'),
            '同窗记录器输入与被动观测配置不符')
    raw = evidence_file(folder, 'analog-00.raw', ref['rawSha256'])
    samples = capture_io.parse_analog(raw, session, 0, ['mid'], MIDPOINT_PLAN)
    require(digest(raw) == ref['rawSha256'] and digest(config) == ref['configSha256'], '同窗记录读取期间变化')
    rows = []
    for frame in frames:
        at = frame['atNs'] * 1000
        start, end = at - frame['resolutionNs'] * 1000, at + frame['resolutionNs'] * 1000
        left = next((i for i in reversed(range(len(samples))) if samples[i][1] <= start), None)
        right = next((i for i, row in enumerate(samples) if row[1] >= end), None)
        if left is None or right is None:
            raise EvidenceMissing(f'模拟量未包围暂停读数 {at} ps')
        subset = samples[left:right + 1]
        gap = max(b[1] - a[1] for a, b in zip(subset, subset[1:]))
        if gap > MIDPOINT_PLAN['maxStepPs'] + 1:
            raise EvidenceMissing(f'暂停点附近的模拟量采样间隔 {gap} ps 过大')
        volts = [row[2][0] for row in subset]
        display = Decimal(str(reading['value']))
        error = max(abs(Decimal(str(v)) - display) for v in volts)
        tolerance = Decimal(str(reading['resolution'])) / 2
        require(error <= tolerance, f'{at} ps 表显与 SPICE 偏差 {error} V，容差 {tolerance} V')
        rows.append(dict(atPs=at, sequence=[left, right], sampleWindowPs=[subset[0][1], subset[-1][1]],
                         maxGapPs=gap, minV=min(volts), maxV=max(volts), maxErrorV=float(error),
                         toleranceV=float(tolerance)))
    return dict(status='pass', kind='SPICE.accept', channel='R1.2', reference='GND', samples=len(samples),
                frames=rows, binding=ref)


def review(project, receipt, after, plan, records, capture, calibration=None):
    trace = read_json(capture)
    require(isinstance(trace, dict) and type(trace.get('schemaVersion')) is int and trace['schemaVersion'] == 1
            and trace.get('projectSha256') == digest(project) and trace.get('receiptSha256') == digest(receipt)
            and all(type(trace.get(k)) is int and trace[k] > 0 for k in ('pid', 'hwnd')), '原始记录工程或会话不符')
    folder = capture.parent
    sdf = _path(folder, trace.get('sdf'), project.with_suffix('.SDF').name)
    injection_review.compare_sdf(sdf, project.name, after, plan)
    require(digest(sdf) == trace['sdf']['sha256'], 'SDF 在读取时变化')
    params = read_json(calibration) if calibration else {}
    keys(params, set(), {'glyphs', 'logic'}, 'calibration')
    dc = [r for r in records if r['kind'] in DC_MODELS]
    la = [r for r in records if r['kind'] == 'logicAnalyser']
    require(dc or la, '清单缺少新仪表')
    frames, readings, problems = [], {}, {}
    values = {r['ref']: [] for r in dc + la}
    for index, row, sheet, stamp in _frames(folder, trace):
        frames.append(stamp)
        for r in dc + la:
            ref = r['ref']
            try:
                if r['kind'] in DC_MODELS:
                    box = _box(r)
                    _check_unit(sheet, box, _range(r)['displayUnit'])
                    observed = _read_display(sheet, box, params)
                else:
                    popup = row.get('logic')
                    _visible(isinstance(popup, dict), '缺失分析仪窗口原帧')
                    first_popup = trace['frames'][0].get('logic')
                    _visible(isinstance(first_popup, dict), '缺失分析仪初始窗口原帧')
                    require(type(popup.get('hwnd')) is int and popup['hwnd'] > 0 and
                            popup['hwnd'] == first_popup.get('hwnd') and
                            popup['hwnd'] != trace['hwnd'] and type(popup.get('pid')) is int and
                            popup['pid'] == trace['pid'] and popup.get('title') == 'VSM Logic Analyser' and
                            popup.get('method') == 'PrintWindow' and
                            sum(c['device'] == '$ILOGIC ANALYSER' for c in after['components']) == 1,
                            '逻辑分析仪窗口归属不符')
                    image = _image(folder, popup, f'logic-{index}.png')
                    stamp['analyserPanel'] = analyser_panel(image)
                    observed = _logic(image, r, params.get('logic'))
                    if observed['calibration'].get('source') == 'native817':
                        stamp['analyserPanel'].update(traceArea='A0-A4', gridBox=[217, 58, 1017, 258],
                                                      displayScaleText=observed['calibration']['displayScaleText'],
                                                      pixelsPerDivision=40)
                values[ref].append(observed)
            except EvidenceMissing as exc:
                problems.setdefault(ref, f'{ref} 第 {index} 帧 {exc}')
    for r in dc + la:
        ref = r['ref']
        info = readings[ref] = dict(kind=r['kind'], sdfRef=r['sdfRef'], status='untested', calibrated='untested')
        if r['kind'] in DC_MODELS:
            info.update(box=list(_box(r)), unitBox=list(_unit_box(_box(r))), numericStatus='untested', **_range(r))
        else:
            info.update(channels={k: v['endpoint'] for k, v in r['targets'].items() if v['sourceNet']},
                        sourceFormat='PNG', bufferTruncation='unknown', triggerVerified=False,
                        configured={k: r['properties'][k] for k in ('HORIZVAL', 'HORIZSCALE', 'TRIGGERPOS')})
        if ref in problems:
            continue
        try:
            if r['kind'] in DC_MODELS:
                info.update(_dc(r, values[ref]))
                if 'value' in info:
                    info['numericStatus'] = 'pass'
            else:
                _visible(all(v == values[ref][0] for v in values[ref]), '两帧捕获窗口不一致')
                info.update(values[ref][0])
            info['status'] = 'pass'
        except EvidenceMissing as exc:
            problems[ref] = f'{ref} {exc}'
    result = dict(status='untested' if problems else 'pass', source='pausedBitmap', pid=trace['pid'], hwnd=trace['hwnd'],
                  frames=frames, sdf=trace['sdf'], readings=readings, gaps=list(problems.values()),
                  transform=dict(originPx=[1010, 710], pixelsPerGrid=[20, -20], dpi=200))
    if 'arm' in trace:
        require(len(la) == 1, 'Capture 必须对应唯一的逻辑分析仪')
        result['arm'] = _arm_evidence(folder, trace)
        if not result['arm']['dispatched']:
            result['status'] = 'untested'
            result['gaps'].append('未下发 Capture，保留点击前原图')
    for record in la:
        info = readings[record['ref']]
        if info.get('calibration', {}).get('source') != 'native817':
            continue
        panels = result.get('arm', {}).get('panels', {})
        _visible(result.get('arm', {}).get('dispatched') and
                 panels.get('ready', {}).get('traceArea') == 'emptyGrid' and
                 panels.get('after', {}).get('captureButton') == 'pink' and
                 panels['after']['traceArea'] == 'emptyGrid', '缺少从空网格到 Capture 点亮的原始证据')
        for key in ('displayScaleText', 'captureResolutionText'):
            _visible(all(key in p for p in panels.values()), '缺少 Capture 点击前后刻度')
            require(all(p[key] == info['calibration'][key] for p in panels.values()), 'Capture 前后刻度与暂停图不符')
        info.update(captureComplete=True, calibrated='pass')
    journal = _journal(folder, trace, project)
    if journal:
        result['journal'] = journal
    if any(r['kind'] == 'spiceRecorder' for r in records):
        if not problems:
            meter, = readings.values()
            result['sameWindow'] = compare_midpoint(folder, trace, frames, meter)
            meter['calibrated'] = 'pass'
    else:
        require('reference' not in trace, '原图未接同窗模拟量记录器')
    return result
