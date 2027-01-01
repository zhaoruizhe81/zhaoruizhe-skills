"""F103/F401 单次 ADC1 规则转换、单器件 1-Wire 和 DHT11 开漏引脚。

时间均为整数微秒。ADC 在采样窗末端锁存阶跃电压，F401 使用 ADC_CCR 分频。
两根数字线各有外部上拉，DS18B20 独立供电，DHT11 在场景开始时已就绪。
"""

from functools import partial

from .arm_gpio import F103_PINS, F401_PINS
from .engine import require
from .peripheral_sensors import DHT11, DS18B20, LINE_MODELS, VoltageSteps
from .peripheral_sensors import crc8 as _crc8
from .peripheral_sensors import integer as _integer
from .validation import choice as _choice
from .validation import fields as _fields

_ADC, _F401_ADC = 0x40012400, 0x40012000
_SR, _CR1, _CR2, _SMPR1, _SMPR2, _SQR1, _SQR3, _DR, _CCR = 0, 4, 8, 12, 16, 0x2C, 0x34, 0x4C, 0x304
_SAMPLE_HALF_CYCLES = (3, 15, 27, 57, 83, 111, 143, 479)
_F401_SAMPLE_CYCLES = (3, 15, 28, 56, 84, 112, 144, 480)
_F401_SWSTART = 1 << 30
_ANALOG_PINS = [f'PA{i}' for i in range(8)] + ['PB0', 'PB1'] + [f'PC{i}' for i in range(6)]


def adc_pin(channel):
    _integer(channel, '/sensors/adc/channel', 0, 15)
    return _ANALOG_PINS[channel]


def _line_config(device, path, f401):
    if not isinstance(device, dict) or 'pin' not in device:
        raise ValueError(path + '/pin: 缺少传感器引脚')
    config = device.copy()
    pin = config.pop('pin')
    _choice(pin, path + '/pin', F401_PINS if f401 else F103_PINS)
    return pin, config


def validate_rule(rule, path='', *, f401=False):
    kind = rule.get('type') if isinstance(rule, dict) else None
    _choice(kind, path + '/type', ('adc', 'ds18b20', 'dht11'))
    if kind != 'adc':
        _, config = _line_config(rule, path, f401)
        config.pop('type')
        return {'dht11': DHT11, 'ds18b20': DS18B20}[kind].validate(config, path)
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


class Sensors:
    bases = (_ADC, _F401_ADC)

    def __init__(self, config, *, f401=False, gpio=None):
        _fields(config, '/sensors', (), ('adc', *LINE_MODELS.names()))
        self.f401, self.gpio = f401, gpio
        self._base = _F401_ADC if f401 else _ADC
        self.events = []
        self.lines, self.low = {}, {}
        self.pins = set()
        self.source = self.channel = None
        if 'adc' in config:
            adc = config['adc']
            _fields(adc, '/sensors/adc', ('channel', 'vrefMv', 'steps'))
            self.channel = adc['channel']
            _integer(self.channel, '/sensors/adc/channel', 0, 15 if f401 else 9)
            self.source = VoltageSteps({k: v for k, v in adc.items() if k != 'channel'}, '/sensors/adc')
            self.pins.add(adc_pin(self.channel))
        for kind in sorted(config.keys() - {'adc'}):
            path = '/sensors/' + kind
            pin, settings = _line_config(config[kind], path, f401)
            if pin in self.pins:
                raise ValueError(f'{path}: {pin} 已被其他传感器占用')
            self.pins.add(pin)
            self.lines[pin] = LINE_MODELS.create(kind, path, settings, path, partial(self._emit, kind, pin))
        self.reg = [0] * ((_CCR if f401 else _DR) // 4 + 1)
        if f401:
            self.reg[0x24 // 4] = 0xFFF  # ADC_HTR reset value
        self.pending = self.result = None

    def _emit(self, kind, pin, us, op, **fields):
        self.events.append(dict(atUs=us, kind=kind, pin=pin, op=op, **fields))

    def advance(self, us, pclk2_hz=None):
        start = len(self.events)
        for line in self.lines.values():
            line.advance(us)
        if len(self.lines) > 1 and len(self.events) > start + 1:
            self.events[start:] = sorted(self.events[start:], key=lambda e: e['atUs'])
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
        return line.drive(us)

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
        ref = self.source.reference if self.source else 3300
        mv = step = value = None
        if channel == self.channel:
            step, mv, value = self.source.sample(sample, bits)
        if self.f401:
            require(value is not None, f'F401 ADC1_IN{channel} 在 {sample} µs 缺少输入电压')
        self.reg[_SR] |= 16
        self.pending = dict(startUs=us, sampleUs=sample, readyUs=ready, channel=channel,
                            vrefMv=ref, bits=bits, stepUs=step, mv=mv, value=value)
        self.events.append(dict(kind='adc', op='start', atUs=us, channel=channel, inputChannel=self.channel,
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
