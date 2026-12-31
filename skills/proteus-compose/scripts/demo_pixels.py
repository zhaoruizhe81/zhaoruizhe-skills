"""D08 独立复读 8.17 的 PAUSED 时钟和 200 dpi 原图，再与同刻波形对照。"""

import json
from pathlib import Path

from proteus_compose.digital_wave import read_vcd
from scripts.demo_oled import COLS, _font, review


NAMES = ('master', 'slave', 'zero', 'close', 'single', 'positive', 'negative',
         'limit', 'stopped', 'unlock', 'opened', 'again')

# 状态栏 9 像素高。每个数字宽 6，左右边缘有相邻字符的抗锯齿，取中间四列。
DIGITS = (
    (455, 257, 257, 487), (2, 2, 511, 0), (451, 353, 289, 282), (387, 257, 273, 238),
    (80, 76, 487, 64), (415, 265, 265, 241), (190, 273, 273, 499), (1, 193, 33, 13),
    (430, 273, 273, 494), (411, 273, 273, 250),
)
PAUSED = (511, 17, 17, 17, 14, 0, 384, 96, 46, 35, 44, 224, 256, 0, 255, 256,
          256, 256, 256, 255, 0, 128, 398, 273, 273, 273, 226, 0, 0, 511, 273, 273,
          273, 273, 0, 0, 511, 257, 257, 257, 130, 124, 0, 0, 264)


def _clock(image):
    """返回暂停读数和末位分辨率，单位 ns。超过 1 秒时状态栏只显示到 µs。"""
    if image.size != (400, 15):
        raise ValueError('时钟图尺寸异常')
    gray = image.convert('L').load()
    mask = tuple(sum((gray[x, y + 3] < 155) << y for y in range(9)) for x in range(133))
    if mask[3:48] != PAUSED:
        raise ValueError('时钟图未显示 PAUSED')

    def digits(x, count):
        value = 0
        for left in range(x, x + 6 * count, 6):
            glyph = mask[left + 1:left + 5]
            if glyph not in DIGITS:
                raise ValueError(f'时钟数字无法辨认，横坐标 {left}')
            value = value * 10 + DIGITS.index(glyph)
        return value

    if mask[59] == 256 and mask[115:119] == (176, 296, 328, 208):
        return digits(52, 1) * 10**9 + digits(61, 9), 1
    if (mask[65], mask[80], mask[95]) == (264, 264, 256):
        seconds = digits(52, 2) * 3600 + digits(67, 2) * 60 + digits(82, 2)
        return seconds * 10**9 + digits(97, 6) * 1000, 1000
    raise ValueError('时钟小数点或分隔符异常')


# 以该组原生位图中的实际黑白跳变标定点阵边界，单个发光点占 2–3 个像素。
X = tuple(779 + (142 * i + 27) // 53 for i in range(129))
Y = tuple(799 + (107 * i + 19) // 42 for i in range(65))


def _lines(image):
    if image.size != (2021, 1421) or image.mode != 'RGB':
        raise ValueError('需要 2021×1421 RGB 原图')
    if tuple(round(x) for x in image.info.get('dpi', ())) != (200, 200):
        raise ValueError('需要原生 200 dpi 位图')
    pixels = image.load()
    pages = [bytearray(128) for _ in range(8)]
    for y in range(64):
        for x in range(128):
            colors = {pixels[i, j] for i in range(X[x], X[x+1]) for j in range(Y[y], Y[y+1])}
            if colors == {(255, 255, 255)}:
                pages[y // 8][x] |= 1 << (y % 8)
            elif colors != {(0, 0, 0)}:
                raise ValueError(f'OLED 点阵 ({x}, {y}) 颜色或覆盖范围异常')

    font, lines = _font(), []
    for page, data in enumerate(pages):
        if any(data[0 if page % 2 else 6 * COLS:]):
            raise ValueError(f'OLED 第 {page} 页行间或行尾有残点')
        if page % 2 == 0:
            text = ''.join(font.get(bytes(data[x:x+6]), '?') for x in range(0, 6 * COLS, 6))
            lines.append(text.rstrip())
    return lines


def _compare(trace, lines, at, resolution):
    # 只提交已 STOP 的写入和已收到 CR 的终端行。刷新中保留位图实读值。
    bus = next((u for u in reversed(trace['updates']) if u['endPs'] <= at), None)
    uart = next((s for s in reversed(trace['snapshots']) if s['endPs'] <= at), None)
    bus_lines = bus['lines'] if bus else None
    uart_lines = uart['lines'] if uart else None
    writing = any(t['kind'] == 'data' and t['startPs'] < at + resolution and t['endPs'] > at - resolution
                  for t in trace['transactions'])
    sending = any(s['startPs'] < at + resolution and s['endPs'] > at - resolution
                  for s in trace['snapshots'])
    if writing or sending or (bus and not bus['valid'] and lines == bus_lines):
        status = 'transient'
    elif lines == bus_lines == uart_lines:
        status = 'pass'
    else:
        status = 'fail'
    return dict(status=status, busLines=bus_lines, busEndPs=bus['endPs'] if bus else None,
                uartLines=uart_lines, uartStartPs=uart['startPs'] if uart else None,
                uartEndPs=uart['endPs'] if uart else None, marker=uart['marker'] if uart else None,
                busMatch=lines == bus_lines, uartMatch=lines == uart_lines,
                busWriting=writing, uartSending=sending)


def audit(folder: Path) -> dict:
    """复核 sequence 目录。actualPs 是状态栏显示值，精度由 resolutionNs 指明。"""
    from PIL import Image

    shots = folder / 'screenshots'
    requests = json.loads((folder / 'report.json').read_text(encoding='utf-8'))['result']['screenshots']
    signals, start, end = read_vcd((folder / 'wave.vcd').read_text(encoding='utf-8'))
    trace = review(signals)
    errors = list(trace['errors'])
    terminal = (folder / 'serial.log').read_text(encoding='utf-8').splitlines()
    records = ['|'.join(s['lines'] + ([s['marker']] if s['marker'] else [])) for s in trace['snapshots']]
    if records != [line for line in terminal if '|' in line]:
        errors.append('serial.log 与 CONSOLE1 的快照顺序或内容不符')

    frames = []
    for name in NAMES:
        file = name + '.png'
        requested = requests[file]['requestedPs']
        with Image.open(shots / ('clock-' + file)) as clock:
            ns, resolution = _clock(clock)
        at = ns * 1000
        with Image.open(shots / file) as image:
            lines = _lines(image)
        result = _compare(trace, lines, at, resolution * 1000)
        # 本场景每 20 ms 停在回调处等待指令，暂停读数应落在本次请求后的窗口内。
        if not (start <= requested <= at <= end and at - requested < 20 * 10**9):
            errors.append(f'{file} 暂停读数超出请求窗口')
            result['status'] = 'fail'
        if result['status'] == 'fail':
            errors.append(f'{file} 未通过同刻核对')
        frames.append(dict(name=name, file=file, requestedPs=requested, actualPs=at, actualNs=ns,
                           resolutionNs=resolution, lines=lines, **result))
    matched = sum(f['status'] == 'pass' for f in frames)
    status = 'fail' if errors else 'pass' if matched == len(frames) else 'transient'
    return dict(status=status, matched=matched, frames=frames, errors=errors)
