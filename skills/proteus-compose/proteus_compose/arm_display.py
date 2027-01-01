"""从 I²C 写事务还原 SSD1306 页窗口，从 GPIO 的 E 下降沿还原四位 LCD1602。

SSD1306 检查首个数据字节的页列和窗口内的最终像素，窗口外只记录写入。
LCD1602 以 3.3 V 上电时刻为零点，R/W 接地，仅判读自增、无移屏的 ASCII 文本。
"""
from .validation import choice as _choice, fields as _fields



_PINS = {f'P{port}{i}' for port in 'AB' for i in range(16)} | {'PC13', 'PC14', 'PC15', 'PD0', 'PD1'}


def validate_rule(rule, path=''):
    kind = rule.get('type') if isinstance(rule, dict) else None
    _choice(kind, path + '/type', ('ssd1306', 'lcd1602'))
    if kind == 'ssd1306':
        _fields(rule, path, ('type', 'address', 'page', 'column', 'bitmap'))
        for key, lo, hi in (('address', 0x3C, 0x3D), ('page', 0, 7), ('column', 0, 127)):
            if type(rule[key]) is not int or not lo <= rule[key] <= hi:
                raise ValueError(f'{path}/{key}: 须为 {lo} 至 {hi} 的整数')
        rows = rule['bitmap']
        if not isinstance(rows, list) or len(rows) != 8:
            raise ValueError(f'{path}/bitmap: 一页须有 8 行')
        for i, row in enumerate(rows):
            if (not isinstance(row, str) or not 1 <= len(row) <= 128 - rule['column']
                    or len(row) != len(rows[0]) or set(row) - {'.', '#'}):
                raise ValueError(f'{path}/bitmap/{i}: 需要页内等宽的 .# 点阵行')
        return
    _fields(rule, path, ('type', 'rs', 'enable', 'data', 'lines'))
    data, lines = rule['data'], rule['lines']
    if not isinstance(data, list) or len(data) != 4:
        raise ValueError(f'{path}/data: 需要 D4、D5、D6、D7 四个引脚')
    pins = [rule['rs'], rule['enable'], *data]
    if not all(isinstance(s, str) and s in _PINS for s in pins) or len(set(pins)) != 6:
        raise ValueError(f'{path}: RS、E 和四根数据线须使用独立且已引出的 GPIO')
    if (not isinstance(lines, list) or len(lines) != 2 or
            any(not isinstance(s, str) or len(s) > 16 or not s.isascii() or not s.isprintable() for s in lines)):
        raise ValueError(f'{path}/lines: 需要两行文本，每行至多 16 个可打印 ASCII 字符')


class _Difference(Exception):
    def __init__(self, at, kind, expected, actual, **location):
        self.detail = dict(atUs=at, kind=kind, expected=expected, actual=actual, **location)


class _Missing(Exception):
    """没有足够的采样判定一次写入。"""


def evaluate(rule, events):
    """按时间顺序复判，所有坐标从 0 开始。LCD 的 data 按 D4 到 D7 排列。"""
    actual = {}
    try:
        validate_rule(rule)
    except ValueError as exc:
        return dict(status='fail', actual=actual,
                    firstDifference=dict(atUs=None, kind='rule', expected=str(exc), actual=rule))
    try:
        if rule['type'] == 'ssd1306':
            _ssd1306(rule, events, actual)
        else:
            _lcd1602(rule, events, actual)
    except _Difference as diff:
        return dict(status='fail', actual=actual, firstDifference=diff.detail)
    except _Missing as gap:
        return dict(status='untested', actual=actual, firstDifference=None, reason=str(gap))
    return dict(status='pass', actual=actual, firstDifference=None)


def _oled_bytes(events, address):
    first = None
    matched = False
    for event in events:
        if event.get('kind') != 'i2c':
            continue
        if first is None:
            first = event
        if event.get('address') != address:
            continue
        matched = True
        at = event['atUs']
        if event.get('error'):
            raise _Difference(at, 'i2c', 'valid', event['error'])
        for field, expected in (('start', True), ('stop', True), ('restarts', 0)):
            if field in event and event[field] != expected:
                raise _Difference(at, field, expected, event[field])
        if event.get('directions', 'W') != 'W':
            raise _Difference(at, 'direction', 'W', event['directions'])
        if event.get('read'):
            raise _Difference(at, 'direction', 'W', 'R')
        data = event.get('write')
        if not isinstance(data, list) or any(type(b) is not int or not 0 <= b <= 255 for b in data):
            raise _Missing(f'{at} µs 的 SSD1306 写入缺少已知字节')
        # Bus.byteUs/acks 的第 0 项属于地址字节，write 从控制字节开始。
        times = event.get('byteUs')
        if times is not None and (not isinstance(times, list) or len(times) != len(data) + 1
                                  or any(type(t) is not int for t in times)):
            raise _Missing(f'{at} µs 的 SSD1306 字节时刻不完整')
        if 'acks' in event:
            acks = event['acks']
            if not isinstance(acks, list) or any(type(ack) is not bool for ack in acks):
                raise _Missing(f'{at} µs 的 SSD1306 应答未知')
            if False in acks:
                byte = acks.index(False)
                when = times[byte] if times and byte < len(times) else at
                raise _Difference(when, 'ack', True, False, byte=byte)
            if len(acks) != len(data) + 1:
                raise _Missing(f'{at} µs 的 SSD1306 应答记录不完整')
        if not data:
            raise _Difference(at, 'control', 'Co D/C 000000', None)
        i = 0
        while i < len(data):
            control = data[i]
            if control & 0x3F:
                raise _Difference(times[i + 1] if times else at, 'control', 'Co D/C 000000', control, byte=i + 1)
            # Co=1 时只取一个字节，再读控制字节。Co=0 管到本次 STOP。
            i += 1
            end = i + 1 if control & 0x80 else len(data)
            if i == len(data) or (control & 0x80 and end == len(data)):
                raise _Difference(at, 'controlPayload', 'data' if i == len(data) else 'control', None, byte=end)
            while i < end:
                yield times[i + 1] if times else at, bool(control & 0x40), data[i]
                i += 1
    if not matched:
        if first is None or first.get('address') is None:
            raise _Missing('未采到 I²C 地址和写事务')
        raise _Difference(first['atUs'], 'i2cAddress', address, first['address'])


# SSD1306 页模式，128×64，内部电荷泵，SEG/COM 正向。None 表示参数不影响坐标。
_PARAMS = {0x20: 2, 0x8D: 0x14, 0xA8: 63, 0xDA: 0x12, 0xD3: 0,
           0x81: None, 0xD5: None, 0xD9: None, 0xDB: None}


def _ssd1306(rule, events, actual):
    address, page, column, bitmap = (rule[k] for k in ('address', 'page', 'column', 'bitmap'))
    actual.update(commands=[], displayOn=False, writes=0)
    ram = {}
    pending = p = lo = hi = None
    required = {0x8D, 0x20, 0xA8, 0xDA}
    for at, data, value in _oled_bytes(events, address):
        if not actual['commands'] and (data or value != 0xAE):
            raise _Difference(at, 'init', 0xAE, value if not data else 'data')
        if data or (pending is None and value == 0xAF):
            if pending is not None or required:
                raise _Difference(at, 'init', sorted(required), 'data' if data else value, pending=pending)
        if data:
            x = None if hi is None or lo is None else (hi << 4) | lo
            if p is None or x is None:
                raise _Difference(at, 'pageColumn', [page, column], [p, x])
            if not ram:
                actual.update(page=p, column=x, atUs=at)
            ram[p, x] = (at, value)
            actual['writes'] += 1
            hi, lo = divmod((x + 1) % 128, 16)
            continue
        actual['commands'].append(value)
        if pending is not None:
            expected = _PARAMS[pending]
            if expected is not None and value != expected:
                raise _Difference(at, 'initParameter', expected, value, command=pending)
            required.discard(pending)
            pending = None
        elif value in _PARAMS:
            pending = value
        elif value in (0xAE, 0xAF):
            actual['displayOn'] = value == 0xAF
        elif 0xB0 <= value <= 0xB7:
            p = value & 7
        elif value < 0x10:
            lo = value
        elif value < 0x18:
            hi = value & 7
        elif value not in (0x40, 0xA0, 0xC0, 0xA4, 0xA6, 0x2E, 0xE3):
            raise _Difference(at, 'command', '128×64 正向页模式', value)

    actual['pixels'] = [[x, p * 8 + bit] for (p, x), (_, b) in sorted(ram.items())
                        for bit in range(8) if b & (1 << bit)]
    if pending is not None:
        raise _Difference(at, 'initParameter', _PARAMS[pending], None, command=pending)
    if not ram or (actual['page'], actual['column']) != (page, column):
        raise _Difference(actual.get('atUs', at), 'pageColumn', [page, column],
                          [actual.get('page'), actual.get('column')])
    # 逐列检查最终显存。没有写过的列保持未知，不能当作熄灭的像素。
    for i in range(len(bitmap[0])):
        x = column + i
        written, b = ram.get((page, x), (at, None))
        for bit, row in enumerate(bitmap):
            lit = (b >> bit) & 1 if b is not None else None
            expected = int(row[i] == '#')
            if lit != expected:
                raise _Difference(written, 'pixel', expected, lit, page=page, column=x, y=page * 8 + bit)
    if not actual['displayOn']:
        raise _Difference(at, 'displayOn', True, False)


def _nibbles(events, rs, enable, data):
    pins = dict.fromkeys([rs, enable, *data])
    rise = None
    for event in events:
        if event.get('kind') != 'gpio' or event.get('pin') not in pins:
            continue
        pin, level, at = event['pin'], event.get('level'), event['atUs']
        if pins[pin] == level:
            continue
        previous, pins[pin] = pins[pin], level
        if pin != enable:
            if pin == rs and rise is not None:
                if None in (previous, level):
                    raise _Missing(f'{at} µs 的 RS 未知')
                raise _Difference(at, 'rs', previous, level)
            continue
        if level is None:
            raise _Missing(f'{at} µs 的 E 电平未知')
        if level == 1:
            rise = at
        elif rise is not None:
            if at <= rise:
                raise _Difference(at, 'enableHighUs', '>=1', at - rise)
            for signal, bit in pins.items():
                if bit not in (0, 1):
                    raise _Missing(f'{at} µs 的 {signal} 电平未知')
            yield rise, at, pins[rs], sum(pins[name] << i for i, name in enumerate(data))
            rise = None
    if rise is not None:
        raise _Difference(rise, 'enable', 'fallingEdge', None)


def _lcd1602(rule, events, actual):
    rs, enable, data, lines = (rule[k] for k in ('rs', 'enable', 'data', 'lines'))
    # HD44780U 图 24 和表 6。3.3 V 上电，270 kHz，R/W 接地，按整微秒检查等待时间。
    boot = (3, 3, 3, 2)
    init = (0x28, 0x08, 0x01, 0x06)
    actual.update(pulses=0, commands=[], displayOn=False, cursor=None, bootWaitUs=[])
    cells = {}
    last, wait = 0, 40001
    high = None
    for rise, at, select, nibble in _nibbles(events, rs, enable, data):
        index = actual['pulses']
        actual['pulses'] += 1
        elapsed, width = rise - last, at - rise
        actual['minEnableHighUs'] = min(actual.get('minEnableHighUs', width), width)
        if index < len(boot):
            actual['bootWaitUs'].append(elapsed)
        elif high is None:
            key = 'minClearHomeWaitUs' if wait == 1520 else 'minInstructionWaitUs'
            actual[key] = min(actual.get(key, elapsed), elapsed)
        if elapsed < wait:
            raise _Difference(rise, 'waitUs', wait, elapsed, pulse=index)
        last = at
        if index < len(boot):
            if select or nibble != boot[index]:
                raise _Difference(at, 'initNibble', [0, boot[index]], [select, nibble], pulse=index)
            wait = (4101, 101, 37, 37)[index]
            continue
        if high is None:
            high = select, nibble
            wait = 1
            continue
        if high[0] != select:
            raise _Difference(at, 'rs', high[0], select, pulse=index)
        value = (high[1] << 4) | nibble
        high = None
        wait = 37
        n = len(actual['commands'])
        if n < len(init) and (select or value != init[n]):
            raise _Difference(at, 'initCommand', [0, init[n]], [select, value], pulse=index)
        if select:
            address = actual['cursor']
            cells[address] = (at, chr(value))
            actual['cursor'] = {0x27: 0x40, 0x67: 0}.get(address, address + 1)
            continue
        actual['commands'].append(value)
        if value & 0x80:
            address = value & 0x7F
            if address % 64 >= 40:
                raise _Difference(at, 'cursor', '00–27h, 40–67h', address)
            actual['cursor'] = address
        elif value in (1, 2, 3):
            if value == 1:
                cells.clear()
            actual['cursor'] = 0
            wait = 1520
        elif 0x08 <= value <= 0x0F:
            actual['displayOn'] = bool(value & 4)
        elif value not in (0x28, 0x06):
            raise _Difference(at, 'command', '4 位双行、地址自增、无移屏', value)

    if not actual['pulses']:
        raise _Missing('未采到 LCD1602 使能脉冲')
    if high is not None:
        raise _Difference(last, 'nibble', 'low', None, pulse=actual['pulses'])
    if actual['pulses'] < 4 or len(actual['commands']) < len(init):
        raise _Difference(last, 'init', list(init), actual['commands'])
    actual['lines'] = [''.join(cells.get(base + i, (last, ' '))[1] for i in range(16)).rstrip(' ')
                       for base in (0, 0x40)]
    for row, text in enumerate(lines):
        for column, expected in enumerate(text.ljust(16)):
            address = row * 64 + column
            at, char = cells.get(address, (last, ' '))
            if char != expected:
                raise _Difference(at, 'character', expected, char, row=row, column=column, address=address)
    if not actual['displayOn']:
        raise _Difference(last, 'displayOn', True, False)
