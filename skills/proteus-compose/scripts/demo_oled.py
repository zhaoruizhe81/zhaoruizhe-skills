"""从双轴演示的 VCD 边沿复原 OLED 写入和主机串口快照。时间均为绝对 ps。

局部写按 oled.c 的冷启动约定将未写过的字符视为空格。这里只核对总线，
不据此推断实体屏幕的初始 RAM、亮度或实际画面。
"""

from bisect import bisect_right
from functools import cache
from pathlib import Path
import re

from proteus_compose.run_decode import Decoder
from proteus_compose.serial_memory import decode_i2c


APP = Path(__file__).resolve().parents[1] / 'examples/demo/firmware/App'
INIT = bytes.fromhex('7800 AE D580 A83F D300 40 8D14 2002 A1 C8 DA12 817F D9F1 DB40 A4 A6 2E AF')
COLS = 18
RX_STOP = 19 * 10**12 // (2 * 9600)
PERIOD = 200 * 10**9
NUMBER = r'(?!-00000)[+-][0-9]{5}'
POSITION = re.compile(rf'M({NUMBER}) S({NUMBER}|------)')
ERROR = re.compile(rf'E({NUMBER}|------)( ALARM)?')
GRIP = re.compile(r'GRIP ([COX-]{2}) F([0-9][0-9-])')
GUIDANCE = {
    'CHECK LINK', 'RELEASE K2', 'RELEASE K1', 'CHECK K6', 'CHECK K5', 'SEND U',
    'CLEAR FAULT', 'PRESS K1 MASTER', 'PRESS K5 SLAVE', 'G ENDS LOOP', 'RUNNING',
    'OPEN BOTH', 'SEND H OR G', 'CLOSE BOTH', 'SEND G M OR O', 'SEND G OR C', 'WAIT',
}


@cache
def _font():
    source = (APP / 'oled.c').read_text(encoding='utf-8')
    table = re.search(r'\bfont\[\]\[5\]\s*=\s*\{(.*?)\};', source, re.S)
    rows = re.findall(r'\{([^{}]+)\}', table[1]) if table else []
    glyphs = {bytes(6): ' '}
    for char, row in zip('0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ+-', rows, strict=True):
        pixels = bytes(int(x, 0) for x in row.split(',')) + b'\0'
        if len(pixels) != 6 or pixels in glyphs:
            raise ValueError(f'oled.c 字模异常 {char}')
        glyphs[pixels] = char
    return glyphs


def _fields(lines):
    if len(lines) != 4 or lines[3] not in GUIDANCE:
        return None
    p, e, g = POSITION.fullmatch(lines[0]), ERROR.fullmatch(lines[1]), GRIP.fullmatch(lines[2])
    if not (p and e and g):
        return None
    live = p[2] != '------'
    if live != (e[1] != '------') or live != (g[2][1] != '-') or live == (lines[3] == 'CHECK LINK'):
        return None
    if not live and (e[2] or g[1][1] != '-'):
        return None
    return dict(master=int(p[1]), slave=int(p[2]) if live else None,
                error=int(e[1]) if live else None, grip=g[1], fault=g[2], alarm=bool(e[2]))


def _console(signals, errors):
    decoder = Decoder({'tx': dict(type='uart', pin='CONSOLE1', baud=9600)})
    until = max((rows[-1][0] for rows in signals.values() if rows), default=0)
    snapshots, text, start, bad = [], '', None, False
    for event in decoder.update(signals, until, final=True):
        t, value = event['ps'], event['value']
        if event['kind'] == 'incomplete':
            break
        if event['kind'] == 'error':
            errors.append(f'{t} ps CONSOLE1 {value}')
            bad = True
        elif value in '\r\n':
            # 启动横幅、PC 和命令回执都不属于四行显示内容。
            if not bad and '|' in text:
                lines = text.split('|', 4)
                marker = None
                if len(lines) == 5 and re.fullmatch(r'.#\+[0-9]{5}', lines[4]):
                    marker = lines.pop()
                fields = _fields(lines)
                if fields:
                    snapshots.append(dict(startPs=start, endPs=t, lines=lines, marker=marker, **fields))
                else:
                    errors.append(f'{start} ps 快照格式错误 {text!r}')
            text, start, bad = '', None, False
        else:
            if start is None:
                start = t - RX_STOP
            text += value
    return snapshots, text


def _pixels(page, x, data):
    full = x == 0 and len(data) == 128
    if full:
        width = 0 if page % 2 else COLS * 6
        if any(data[width:]):
            raise ValueError('空白页或行尾列未清零')
        data = data[:width]
    elif page % 2 or not data or len(data) % 6 or x + len(data) > COLS * 6:
        raise ValueError('页、起始列或字模长度异常')
    font = _font()
    text = ''.join(font.get(data[i:i+6], '?') for i in range(0, len(data), 6))
    if '?' in text:
        raise ValueError(f'页 {page} 第 {x + 6 * text.index("?")} 列字模或间隔错误')
    return full, text


def _display(signals, errors):
    transactions, updates, screens, signs, clears = [], [], [], [], []
    initialized, pending, next_page = False, None, 0
    tail = None
    lines = [''] * 4
    frames = decode_i2c(signals.get('SCL', []), signals.get('SDA', []))
    for index, frame in enumerate(frames):
        data, acks = bytes(frame['bytes']), frame['acks']
        at, end = frame['startPs'], frame['endPs']
        if len(data) < 2:
            kind = 'address'
        elif data == INIT:
            kind = 'init'
        else:
            kind = 'data' if data[:2] == b'\x78\x40' else 'command'
        issues = list(frame['errors'])
        tx = dict(startPs=at, endPs=end, bytes=len(data), ack=sum(acks), nack=acks.count(False),
                  stop=frame['stop'], kind=kind, errors=issues)
        transactions.append(tx)
        if tx['nack']:
            issues.append(f'{at} ps NACK 字节下标 {[i for i, ok in enumerate(acks) if not ok]}')
        if frame['repeated']:
            issues.append(f'{at} ps 意外重复 START')
        if not frame['stop'] and index == len(frames) - 1:
            # 窗口末端的未闭合写入只计实测九拍字节，不提交字模。
            tail = dict(stage=kind, startPs=at, endPs=end, bytes=len(data))
            errors.extend(e for e in issues if e != f'{end} ps 缺少 STOP')
            break
        target, pending = pending, None
        try:
            if issues or not frame['stop']:
                raise ValueError('事务未成功')
            if kind == 'init':
                initialized, next_page = True, 0
                continue
            if not initialized:
                raise ValueError('未见有效初始化')
            if kind == 'command':
                if not (len(data) == 5 and data[:2] == b'\x78\0' and 0xb0 <= data[2] <= 0xb7
                        and data[3] < 16 and 0x10 <= data[4] <= 0x17):
                    raise ValueError(f'定位命令异常 {data.hex()}')
                page, x = data[2] - 0xb0, data[3] + 16 * (data[4] - 16)
                if x % 6 or target is not None:
                    raise ValueError('列未对齐或上次定位缺少数据')
                pending = page, x
                tx.update(page=page, x=x)
                continue
            if target is None:
                raise ValueError('数据前缺少定位命令')
            page, x = target
            tx.update(page=page, x=x)
            full, text = _pixels(page, x, data[2:])
        except ValueError as exc:
            if not issues:
                issues.append(f'{at} ps {exc}')
            errors.extend(issues)
            initialized, next_page = False, 0
            continue

        next_page = page + 1 if full and page in (0, next_page) else 0
        if next_page == 8:
            screens.append(end)
            next_page = 0
        if page % 2:
            continue
        row, first = page // 2, x // 6
        old = lines[row].ljust(COLS)
        new = old[:first] + text + old[first + len(text):]
        lines[row] = new.rstrip()
        for r, col, field in ((0, 1, 'master'), (0, 9, 'slave'), (1, 1, 'error')):
            # 局部写时符号和末位可分两次到达，允许中间态 -00000。
            if r == row and old[col] != new[col] and all(
                    re.fullmatch(r'[+-][0-9]{5}', s[col:col+6]) for s in (old, new)):
                signs.append(dict(endPs=end, field=field, before=old[col], after=new[col]))
        if len(lines[row]) < len(old.rstrip()):
            clears.append(dict(endPs=end, row=row, before=old.rstrip(), after=lines[row]))
        updates.append(dict(startPs=at, endPs=end, row=row, first=first, text=text, fullPage=full,
                            lines=lines.copy(), valid=_fields(lines) is not None))

    if pending is not None and tail is None:
        tail = dict(stage='awaitData', page=pending[0], x=pending[1], endPs=transactions[-1]['endPs'])
    first = next((u for u in updates if u['valid']), None)
    return dict(transactions=transactions, updates=updates, signChanges=signs, tailClears=clears, tail=tail,
                firstCompletePs=first['endPs'] if first else None, firstLines=first['lines'] if first else None,
                firstFullScreenPs=screens[0] if screens else None, fullScreens=len(screens), lastLines=lines,
                **{k: sum(tx[k] for tx in transactions) for k in ('bytes', 'ack', 'nack')})


def _correlate(snapshots, updates):
    # 同一快照先入串口队列，再写 OLED。匹配可早于 CR，静止时无需新写入。
    times = [u['endPs'] for u in updates]
    for i, snap in enumerate(snapshots):
        start = snap['startPs']
        stop = start + PERIOD
        if i + 1 < len(snapshots):
            stop = min(stop, snapshots[i+1]['startPs'])
        j = bisect_right(times, start) - 1
        match = observed = None
        for u in updates[max(0, j):bisect_right(times, stop - 1)]:
            observed = u['lines']
            if observed == snap['lines']:
                match = max(start, u['endPs'])
                break
        # 无匹配时保留窗口末尾的屏幕，便于区分残字、错号和完全没有显示。
        snap.update(matchPs=match, lagPs=None if match is None else match - start, oledLines=observed)


def review(signals: dict) -> dict:
    """接受 read_vcd 的通道映射。缺少输出、NACK 和残帧都保留为对照证据。"""
    errors = []
    display = _display(signals, errors)
    snapshots, tail = _console(signals, errors)
    _correlate(snapshots, display['updates'])
    matches = [s['matchPs'] for s in snapshots if s['matchPs'] is not None]
    return dict(**display, snapshots=snapshots, uartTail=tail, matched=len(matches),
                firstMatchedPs=matches[0] if matches else None, errors=errors)


def batch(cases: dict[str, dict]) -> dict:
    """名称到 signals 的映射，按原名分别复判。"""
    return {name: review(signals) for name, signals in cases.items()}


def compare(baseline: dict, candidate: dict) -> dict:
    """比较两份 review 结果。差值为后者减前者，时钟和输入条件由实验端核对。"""
    def stats(result):
        return dict(bytes=result['bytes'], ack=result['ack'], nack=result['nack'],
                    transactions=len(result['transactions']), firstCompletePs=result['firstCompletePs'],
                    fullScreens=result['fullScreens'], snapshots=len(result['snapshots']),
                    matched=result['matched'], signChanges=len(result['signChanges']),
                    tailClears=len(result['tailClears']), errors=len(result['errors']))

    a, b = stats(baseline), stats(candidate)
    delta = {key: None if None in (a[key], b[key]) else b[key] - a[key] for key in a}
    return dict(baseline=a, candidate=b, delta=delta)
