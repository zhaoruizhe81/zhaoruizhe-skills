"""F103/F401 单次 ADC1 规则转换、单器件 1-Wire 和 DHT11 开漏引脚。

时间均为整数微秒。ADC 在采样窗末端锁存阶跃电压，F401 使用 ADC_CCR 分频。
两根数字线各有外部上拉，DS18B20 独立供电，DHT11 在场景开始时已就绪。
"""

from collections import deque

from .validation import choice as _choice, fields as _fields
from .arm_gpio import F103_PINS, F401_PINS
from .engine import require


_ADC, _F401_ADC = 0x40012400, 0x40012000
_SR, _CR1, _CR2, _SMPR1, _SMPR2, _SQR1, _SQR3, _DR, _CCR = 0, 4, 8, 12, 16, 0x2C, 0x34, 0x4C, 0x304
_SAMPLE_HALF_CYCLES = (3, 15, 27, 57, 83, 111, 143, 479)
_F401_SAMPLE_CYCLES = (3, 15, 28, 56, 84, 112, 144, 480)
_F401_SWSTART = 1 << 30
_ANALOG_PINS = [f'PA{i}' for i in range(8)] + ['PB0', 'PB1'] + [f'PC{i}' for i in range(6)]


def _integer(value, path, lo, hi):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError(f'{path}: 须为 {lo} 到 {hi} 的整数')


def adc_pin(channel):
    _integer(channel, '/sensors/adc/channel', 0, 15)
    return _ANALOG_PINS[channel]


def _digital(kind, device, path, *, rule=False, f401=False):
    required = ['pin', 'temperatureC']
    optional = []
    if rule:
        required.append('type')
    else:
        optional.append('fault')
    if kind == 'ds18b20':
        _fields(device, path, required, [*optional, 'conversionUs'])
        t = device['temperatureC']
        if type(t) not in (int, float) or not -55 <= t <= 125 or (16 * t) % 1:
            raise ValueError(path + '/temperatureC: 须在 -55 到 125 °C，步长 1/16 °C')
        _integer(device.get('conversionUs', 750000), path + '/conversionUs', 1, 750000)
    else:
        _fields(device, path, [*required, 'humidityPct'], optional)
        _integer(device['temperatureC'], path + '/temperatureC', 0, 50)
        _integer(device['humidityPct'], path + '/humidityPct', 0, 100)
    _choice(device['pin'], path + '/pin', F401_PINS if f401 else F103_PINS)
    if not rule:
        _choice(device.get('fault', 'none'), path + '/fault', ('none', 'absent', 'timeout', 'badChecksum'))


def validate_rule(rule, path='', *, f401=False):
    kind = rule.get('type') if isinstance(rule, dict) else None
    _choice(kind, path + '/type', ('adc', 'ds18b20', 'dht11'))
    if kind != 'adc':
        return _digital(kind, rule, path, rule=True, f401=f401)
    _fields(rule, path, ('type', 'channel', 'vrefMv', 'bits', 'samples'), ('tolerance',))
    _integer(rule['channel'], path + '/channel', 0, 15 if f401 else 9)
    _integer(rule['vrefMv'], path + '/vrefMv', 1, 3600)
    _integer(rule['bits'], path + '/bits', 1, 32)
    _integer(rule.get('tolerance', 0), path + '/tolerance', 0, 4095)
    if not isinstance(rule['samples'], list) or not rule['samples']:
        raise ValueError(path + '/samples: 至少需要一个期望样本')
    for i, target in enumerate(rule['samples']):
        p = f'{path}/samples/{i}'
        _fields(target, p, ('fromUs', 'untilUs', 'mv', 'value'))
        _integer(target['fromUs'], p + '/fromUs', 0, 2**63 - 1)
        _integer(target['untilUs'], p + '/untilUs', target['fromUs'] + 1, 2**63 - 1)
        _integer(target['mv'], p + '/mv', 0, 3600)
        _integer(target['value'], p + '/value', 0, 4095)


def _validate(config, f401):
    _fields(config, '/sensors', (), ('adc', 'ds18b20', 'dht11'))
    used = set()
    for kind, device in config.items():
        path = '/sensors/' + kind
        if kind == 'adc':
            _fields(device, path, ('channel', 'vrefMv', 'steps'))
            _integer(device['channel'], path + '/channel', 0, 15 if f401 else 9)
            _integer(device['vrefMv'], path + '/vrefMv', 1, 3600)
            steps = device['steps']
            if not isinstance(steps, list) or not steps:
                raise ValueError(path + '/steps: 至少需要一个电压阶跃')
            previous = -1
            for i, step in enumerate(steps):
                p = f'{path}/steps/{i}'
                _fields(step, p, ('atUs', 'mv'))
                _integer(step['atUs'], p + '/atUs', previous + 1, 2**63 - 1)
                _integer(step['mv'], p + '/mv', 0, device['vrefMv'])
                previous = step['atUs']
            pin = adc_pin(device['channel'])
        else:
            _digital(kind, device, path, f401=f401)
            pin = device['pin']
        if pin in used:
            raise ValueError(f'{path}: {pin} 已被其他传感器占用')
        used.add(pin)


def _crc8(data):
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0x8C if crc & 1 else 0)
    return crc


class _OneWire:
    def __init__(self, config, events):
        self.cfg, self.events = config, events
        self.fault = config.get('fault')
        self.phase = 'idle'
        self.reset = self.conversion = self.slot = None

    def _record(self, us, op, **fields):
        self.events.append(dict(atUs=us, kind='ds18b20', pin=self.cfg['pin'], op=op, **fields))

    def _ready(self, us):
        return (self.conversion is not None and self.fault != 'timeout' and
                us - self.conversion >= self.cfg.get('conversionUs', 750000))

    def _command(self, byte, us):
        if self.phase == 'rom' and byte == 0xCC:
            self.phase = 'function'
        elif self.phase == 'function' and byte == 0x44:
            self.phase, self.conversion = 'poll', us
        elif self.phase == 'function' and byte == 0xBE:
            # 未完成转换时保留器件的上电值 +85 °C。
            raw = int(self.cfg['temperatureC'] * 16) if self._ready(us) else 0x0550
            data = [raw & 255, (raw >> 8) & 255, 0x4B, 0x46, 0x7F, 0xFF, 0x0C, 0x10]
            data.append(_crc8(data) ^ int(self.fault == 'badChecksum'))
            self.bits = deque((b >> i) & 1 for b in data for i in range(8))
            self.phase = 'read'
        else:
            self.phase = 'idle'

    def release(self, start, us):
        width = us - start
        self.slot = None
        if width >= 480:
            self._record(us, 'reset', lowUs=width)
            self.reset, self.phase = us, 'rom' if self.fault != 'absent' else 'idle'
            self.byte = self.count = 0
            return
        self.reset = None
        if self.phase in ('poll', 'read'):
            if self.phase == 'poll':
                bit = int(self._ready(start))
            else:
                bit = self.bits.popleft() if self.bits else 1
            self.slot = (start, width, bit)
            self.sampled = False
            return
        self._record(us, 'write', lowUs=width)
        if self.phase in ('rom', 'function'):
            self.byte |= int(width <= 15) << self.count
            self.count += 1
            if self.count == 8:
                self._command(self.byte, us)
                self.byte = self.count = 0

    def drive(self, us):
        if self.reset is not None:
            delay = us - self.reset
            if self.fault == 'absent':
                if delay >= 60:
                    self._record(us, 'absent')
                    self.reset = None
                return 1
            return int(not 30 <= delay < 150)
        if self.slot is None:
            return 1
        start, width, bit = self.slot
        level = int(bit or us - start >= 45)
        if not self.sampled:
            self._record(us, self.phase, startUs=start, lowUs=width, level=level)
            self.sampled = True
        return level


class _Dht:
    def __init__(self, config, events):
        self.cfg, self.events = config, events
        self.pending = deque()
        self.level = 1

    def _record(self, us, op, **fields):
        self.events.append(dict(atUs=us, kind='dht11', pin=self.cfg['pin'], op=op, **fields))

    def release(self, start, us):
        self.pending.clear()
        self.level = 1
        self._record(us, 'start', lowUs=us - start)
        if us - start < 18000:
            return
        fault = self.cfg.get('fault')
        if fault == 'absent':
            self.pending.append((us + 60, 'absent'))
            return
        self.pending.append((us + 30, 0))
        if fault == 'timeout':
            self.pending.append((us + 150, 'timeout'))
            return
        self.pending.append((us + 110, 1))
        at = us + 190
        data = [self.cfg['humidityPct'], 0, self.cfg['temperatureC'], 0]
        data.append((sum(data) & 255) ^ int(fault == 'badChecksum'))
        for byte in data:
            for i in range(7, -1, -1):
                self.pending.extend(((at, 0), (at + 50, 1)))
                at += 50 + (70 if byte & (1 << i) else 26)
        self.pending.extend(((at, 0), (at + 50, 1)))

    def advance(self, us):
        # 只发布已过的边沿。中断采集不会留下看似完整的未来应答。
        while self.pending and self.pending[0][0] <= us:
            at, value = self.pending.popleft()
            if isinstance(value, str):
                self._record(at, value)
            else:
                self.level = value
                self._record(at, 'edge', level=value)


class Sensors:
    def __init__(self, config, *, f401=False, gpio=None):
        _validate(config, f401)
        self.f401, self.gpio = f401, gpio
        self._base = _F401_ADC if f401 else _ADC
        self.events = []
        self.lines, self.low = {}, {}
        self.ds = self.dht = None
        if 'ds18b20' in config:
            self.ds = _OneWire(config['ds18b20'], self.events)
            self.lines[self.ds.cfg['pin']] = self.ds
        if 'dht11' in config:
            self.dht = _Dht(config['dht11'], self.events)
            self.lines[self.dht.cfg['pin']] = self.dht
        self.adc = config.get('adc', {})
        self.reg = [0] * ((_CCR if f401 else _DR) // 4 + 1)
        if f401:
            self.reg[0x24 // 4] = 0xFFF  # ADC_HTR reset value
        self.pending = self.result = None

    def advance(self, us, pclk2_hz=None):
        ds = self.ds
        if ds and ds.reset is not None and ds.fault != 'absent' and ds.reset + 150 <= us:
            end = ds.reset + 150
            if self.dht:
                self.dht.advance(end)
            ds._record(end, 'presence', delayUs=30, lowUs=120)
            ds.reset = None
        if self.dht:
            self.dht.advance(us)
        if self.pending and us >= self.pending['readyUs']:
            if self.f401 and self.reg[_SR] & 2 and self.reg[_CR2 // 4] & (1 << 10):
                self.reg[_SR] |= 1 << 5
            self.result, self.pending = self.pending, None
            self.reg[_SR] |= 2
            bits = self.result['bits']
            # RM0368 fig. 37: six-bit conversions align to a byte, not a halfword.
            shift = (8 if bits == 6 else 16) - bits if self.reg[_CR2 // 4] & (1 << 11) else 0
            self.reg[_DR // 4] = (self.result['value'] or 0) << shift

    def edge(self, pin, level, us):
        if pin not in self.lines:
            return
        self.advance(us)
        if level == 0:
            self.low.setdefault(pin, us)
        elif pin in self.low:
            self.lines[pin].release(self.low.pop(pin), us)

    def drive(self, pin, us):
        line = self.lines.get(pin)
        if line is None or pin in self.low:
            return None
        self.advance(us)
        return line.level if line is self.dht else line.drive(us)

    def _start(self, us, pclk2_hz):
        channel = self.reg[_SQR3 // 4] & 31
        if self.f401:
            require(channel <= 15 and not self.reg[_SQR1 // 4] & (15 << 20),
                    'F401 ADC1 仅支持单个外部规则通道 IN0..15')
            pin = adc_pin(channel)
            if self.gpio is not None:
                require(pin in self.gpio.implemented and self.gpio.moder(pin) == 3,
                        f'F401 ADC1_IN{channel} 需要 {pin} 配置为模拟输入')
            divider = 2 * (1 + (self.reg[_CCR // 4] >> 16 & 3))
            require(600_000 * divider <= pclk2_hz <= 36_000_000 * divider, 'F401 ADC1 时钟超出 0.6..36 MHz')
            smpr = _SMPR1 if channel >= 10 else _SMPR2
            code = self.reg[smpr // 4] >> (3 * (channel % 10)) & 7
            half = 2 * _F401_SAMPLE_CYCLES[code]
            bits = 12 - 2 * (self.reg[_CR1 // 4] >> 24 & 3)
            conversion = bits * 2
        else:
            divider, bits, conversion = 2, 12, 25
            code = (self.reg[_SMPR2 // 4] >> (channel * 3)) & 7
            half = _SAMPLE_HALF_CYCLES[code]
        # Round acquisition and completion separately, using the exact PCLK2 ratio.
        scale = divider * 500_000
        sample = us + (half * scale + pclk2_hz - 1) // pclk2_hz
        ready = us + ((half + conversion) * scale + pclk2_hz - 1) // pclk2_hz
        ref = self.adc.get('vrefMv', 3300)
        mv = step = value = None
        if channel == self.adc.get('channel'):
            for change in self.adc['steps']:
                if change['atUs'] > sample:
                    break
                step, mv = change['atUs'], change['mv']
                value = (mv * ((1 << bits) - 1) + ref // 2) // ref
        if self.f401:
            require(value is not None, f'F401 ADC1_IN{channel} 在 {sample} µs 缺少输入电压')
        self.reg[_SR] |= 16
        self.pending = dict(startUs=us, sampleUs=sample, readyUs=ready, channel=channel,
                            vrefMv=ref, bits=bits, stepUs=step, mv=mv, value=value)
        self.events.append(dict(kind='adc', op='start', atUs=us, channel=channel, inputChannel=self.adc.get('channel'),
                                adcHz=pclk2_hz // divider, sampleHalfCycles=half))

    def _offset(self, address, size):
        offset = address - self._base
        if not (0 <= offset < 0x50 or self.f401 and _CCR <= offset < _CCR + 4):
            return None
        if self.f401 and (size not in (1, 2, 4) or address % size or _DR + 2 <= offset < _DR + 4):
            return None
        return offset

    def read(self, address, size, us, pclk2_hz):
        offset = self._offset(address, size)
        if offset is None:
            return None
        self.advance(us)
        if offset // 4 == _DR // 4:
            if self.result is not None:
                self.events.append(dict(atUs=us, kind='adc', op='read', **self.result))
                self.result = None
            self.reg[_SR] &= ~2
        return (self.reg[offset // 4] >> (8 * (offset % 4))) & ((1 << (8 * size)) - 1)

    def write(self, address, size, value, us, pclk2_hz):
        offset = self._offset(address, size)
        if offset is None:
            return False
        require(not self.f401 or size == 4, 'F401 ADC1 仅支持 32 位写入')
        self.advance(us)
        index, shift = offset // 4, (offset % 4) * 8
        old = self.reg[index]
        mask = ((1 << (size * 8)) - 1) << shift
        data = (old & ~mask) | ((value << shift) & mask)
        if index == _SR:
            self.reg[index] &= data
        elif self.f401:
            self._write_f401(index, old, data, us, pclk2_hz)
        elif index == _CR2 // 4:
            # 单次规则组，软件触发或不改变其余位的第二次 ADON 写入。
            self.reg[index] = data & ~((1 << 22) | 12)
            if not data & 1:
                self.pending = self.result = None
                self.reg[_SR] = 0
            elif old & 1 and not self.pending and pclk2_hz > 0:
                swstart = (data >> 22) & 1 and (data >> 17) & 15 == 15
                if swstart or (data == old and not shift):
                    self._start(us, pclk2_hz)
        elif index != _DR // 4:
            self.reg[index] = data
        return True

    def _write_f401(self, index, old, data, us, pclk2_hz):
        offset = 4 * index
        if offset == _CR2 and not data & 1:
            self.pending = self.result = None
            self.reg[_SR] = 0
        require(not self.pending or old == data, 'F401 ADC1 转换中切换配置或重复触发')
        if offset == _CCR:
            require(not data & ~0x00C30000, 'F401 ADC_CCR 仅有 ADCPRE、VBATE、TSVREFE')
        elif offset == _CR1:
            require(not data & ~(3 << 24), 'F401 ADC1 仅支持轮询单通道规则转换')
        elif offset == _CR2:
            # EXTSEL/JEXTSEL are inert when both trigger enables are zero.
            require(not data & ~(_F401_SWSTART | 0x0F0F0C01),
                    'F401 ADC1 仅支持软件触发单次规则转换，无 DMA、外部触发或注入转换')
            self.reg[index] = data & ~_F401_SWSTART
            if old & data & 1 and data & _F401_SWSTART:
                self._start(us, pclk2_hz)
            return
        elif 0x3C <= offset <= _DR:
            require(False, 'F401 ADC 数据寄存器只读')
        self.reg[index] = data


class _Difference(Exception):
    def __init__(self, at, kind, expected, actual, **where):
        self.detail = dict(atUs=at, kind=kind, expected=expected, actual=actual, **where)


class _Missing(Exception):
    pass


def _equal(at, key, expected, actual, **where):
    if actual is None:
        raise _Missing(f'{at} µs 缺少 {key}')
    if actual != expected:
        raise _Difference(at, key, expected, actual, **where)


def _width(at, key, width, lo, hi, **where):
    if not lo <= width <= hi:
        raise _Difference(at, key, [lo, hi], width, **where)


def _adc(rule, rows, actual):
    tolerance = rule.get('tolerance', 0)
    targets = rule['samples']
    actual['samples'] = []
    trigger = None
    for row in rows:
        at = row['atUs']
        index = len(actual['samples'])
        _equal(at, 'channel', rule['channel'], row['channel'], index=index)
        if row['op'] == 'start':
            _equal(at, 'channel', row['channel'], row['inputChannel'], index=index)
            if trigger is not None:
                raise _Missing(f'missingSample: {trigger} µs 触发的 ADC 转换缺少读数')
            trigger = at
            continue
        _equal(at, 'op', 'read', row['op'])
        actual['samples'].append(row)
        if index >= len(targets):
            raise _Difference(at, 'extraSample', len(targets), index + 1)
        target = targets[index]
        for key in ('vrefMv', 'bits'):
            _equal(at, key, rule[key], row[key], index=index)
        if trigger is None or trigger != row['startUs']:
            raise _Missing(f'missingSample: 第 {index + 1} 个 ADC 样本缺触发记录')
        trigger = None
        t = row['sampleUs']
        if not row['startUs'] <= t <= row['readyUs'] <= at or not target['fromUs'] <= t < target['untilUs']:
            raise _Difference(at, 'sampleUs', [target['fromUs'], target['untilUs']], t, index=index)
        _equal(t, 'mv', target['mv'], row['mv'], index=index)
        if row['value'] is None:
            raise _Missing(f'{t} µs 缺少 ADC 读数')
        if abs(row['value'] - target['value']) > tolerance:
            raise _Difference(at, 'value', target['value'], row['value'], index=index, tolerance=tolerance)
    count = len(actual['samples'])
    if count < len(targets) or trigger is not None:
        raise _Missing(f'missingSample: ADC 期望 {len(targets)} 次，实读 {count} 次，{int(trigger is not None)} 次触发未读')


def _take(rows, op):
    row = next(rows)
    observed = row['op']
    if observed in ('absent', 'timeout'):
        raise _Difference(row['atUs'], observed, op, observed)
    _equal(row['atUs'], 'op', op, observed)
    return row


def _ow(rule, rows, actual):
    actual.update(commands=[], presence=[], polls=0, scratchpad=[])
    previous = None

    def slot(op):
        nonlocal previous
        row = _take(rows, op)
        at, width = row['atUs'], row['lowUs']
        start = at - width if op == 'write' else row['startUs']
        if previous is not None and start < previous:
            raise _Difference(at, 'slotStartUs', previous, start)
        previous = start + max(60, width + 1)
        if op == 'write':
            if not (1 <= width <= 15 or 60 <= width <= 120):
                raise _Difference(at, 'writeLowUs', '1..15 / 60..120', width)
            return at, int(width <= 15)
        _width(at, 'readLowUs', width, 1, 15)
        _width(at, 'sampleDelayUs', at - start, width, 15)
        if row['level'] not in (0, 1):
            raise _Missing(f'{at} µs 的 1-Wire 读数未知')
        return at, row['level']

    for function in (0x44, 0xBE):
        reset = _take(rows, 'reset')
        release = reset['atUs']
        if reset['lowUs'] < 480:
            raise _Difference(release, 'resetLowUs', '>=480', reset['lowUs'])
        response = _take(rows, 'presence')
        delay, width = response['delayUs'], response['lowUs']
        _width(release, 'presenceDelayUs', delay, 15, 60)
        _width(release, 'presenceLowUs', width, 60, 240)
        _equal(release, 'presenceEndUs', release + delay + width, response['atUs'])
        actual['presence'].append(dict(resetLowUs=reset['lowUs'], delayUs=delay, lowUs=width))
        previous = release + 480
        for expected in (0xCC, function):
            byte = 0
            for i in range(8):
                at, bit = slot('write')
                byte |= bit << i
            actual['commands'].append(byte)
            _equal(at, 'command', expected, byte, index=len(actual['commands']) - 1)
        if function == 0x44:
            conversion = at
            while True:
                at, ready = slot('poll')
                actual['polls'] += 1
                elapsed = at - conversion
                if ready:
                    actual['readyAfterUs'] = elapsed
                    if elapsed < rule.get('conversionUs', 0):
                        raise _Difference(at, 'conversionUs', rule['conversionUs'], elapsed)
                    break
                if elapsed >= 750000:
                    raise _Difference(at, 'timeout', 1, 0)
    frame = actual['scratchpad']
    for _ in range(9):
        byte = 0
        for i in range(8):
            at, bit = slot('read')
            byte |= bit << i
        frame.append(byte)
    crc = _crc8(frame[:8])
    raw = frame[0] | frame[1] << 8
    actual.update(crc=crc, temperatureC=(raw - 65536 if raw & 0x8000 else raw) / 16)
    _equal(at, 'crc', crc, frame[8])
    _equal(at, 'temperatureC', rule['temperatureC'], actual['temperatureC'])


def _dht(rule, rows, actual):
    start = _take(rows, 'start')
    previous = start['atUs']
    if start['lowUs'] < 18000:
        raise _Difference(previous, 'startLowUs', '>=18000', start['lowUs'])
    actual.update(startLowUs=start['lowUs'], frame=[], highUs=[])

    def edge(level):
        nonlocal previous
        row = _take(rows, 'edge')
        at = row['atUs']
        _equal(at, 'level', level, row['level'])
        width = at - previous
        previous = at
        return width

    for key, level, lo, hi in (('delayUs', 0, 20, 40), ('ackLowUs', 1, 70, 100), ('ackHighUs', 0, 70, 100)):
        actual[key] = edge(level)
        _width(previous, key, actual[key], lo, hi)
    byte = 0
    for i in range(40):
        low, high = edge(1), edge(0)
        _width(previous - high, 'bitLowUs', low, 45, 60, bit=i)
        if not (20 <= high <= 32 or 60 <= high <= 80):
            raise _Difference(previous, 'bitHighUs', '20..32 / 60..80', high, bit=i)
        actual['highUs'].append(high)
        byte = (byte << 1) | int(high > 50)
        if i % 8 == 7:
            actual['frame'].append(byte)
            byte = 0
    end = edge(1)
    _width(previous, 'endLowUs', end, 45, 60)
    frame = actual['frame']
    actual.update(checksum=sum(frame[:4]) & 255, humidityPct=frame[0] + frame[1] / 10,
                  temperatureC=frame[2] + frame[3] / 10)
    _equal(previous, 'checksum', actual['checksum'], frame[4])
    for key in ('humidityPct', 'temperatureC'):
        _equal(previous, key, rule[key], actual[key])


def evaluate(rule, events):
    """仅按原始事件复判。缺边沿或缺读数保留待验，明确的协议偏差单列。"""
    actual = {}
    try:
        # The scenario compiler enforces the package-specific channel and pin limits.
        validate_rule(rule, '/expect', f401=True)
        kind = rule['type']
        decoders = {'adc': _adc, 'ds18b20': _ow, 'dht11': _dht}
        rows = [r for r in events if r.get('kind') == kind]
        if rows and kind != 'adc':
            actual['pin'] = rows[0]['pin']
            for row in rows:
                _equal(row['atUs'], 'pin', rule['pin'], row['pin'])
        stream = iter(rows)
        decoders[kind](rule, stream, actual)
        extra = next(stream, None)
        if extra:
            raise _Difference(extra['atUs'], 'extraTransaction', None, extra['op'])
    except _Difference as exc:
        return dict(status='fail', actual=actual, firstDifference=exc.detail)
    except ValueError as exc:
        return dict(status='fail', actual=actual, firstDifference=dict(atUs=None, kind='rule',
                                                                   expected=str(exc), actual=rule))
    except (StopIteration, KeyError, _Missing) as exc:
        return dict(status='untested', actual=actual, firstDifference=None,
                    reason=str(exc) or f'{kind} 事务采集不完整')
    return dict(status='pass', actual=actual, firstDifference=None)
