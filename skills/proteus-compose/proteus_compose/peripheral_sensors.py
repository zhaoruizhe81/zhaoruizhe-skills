"""Sensor behavior in microseconds. Adapters bind channels, pins and trace fields."""
from bisect import bisect_right
from collections import deque

from .peripheral_behavior import Behaviors
from .validation import choice, fields

LINE_MODELS = Behaviors()


def integer(value, path, lo, hi):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError(f'{path}: 须为 {lo} 到 {hi} 的整数')


class VoltageSteps:
    def __init__(self, config, path):
        fields(config, path, ('vrefMv', 'steps'))
        self.reference = config['vrefMv']
        integer(self.reference, path + '/vrefMv', 1, 3600)
        if not isinstance(config['steps'], list) or not config['steps']:
            raise ValueError(path + '/steps: 至少需要一个电压阶跃')
        self.times, self.values = [], []
        for i, step in enumerate(config['steps']):
            p = f'{path}/steps/{i}'
            fields(step, p, ('atUs', 'mv'))
            integer(step['atUs'], p + '/atUs', self.times[-1] + 1 if i else 0, 2**63 - 1)
            integer(step['mv'], p + '/mv', 0, self.reference)
            self.times.append(step['atUs'])
            self.values.append(step['mv'])

    def sample(self, us, bits):
        i = bisect_right(self.times, us) - 1
        if i < 0:
            return None, None, None
        mv = self.values[i]
        value = (mv * ((1 << bits) - 1) + self.reference // 2) // self.reference
        return self.times[i], mv, value


def crc8(data):
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0x8C if crc & 1 else 0)
    return crc


class _PulseSensor:
    """An adapter calls advance before release or drive and binds the event sink."""
    required = ('temperatureC',)
    optional = ()

    @classmethod
    def validate(cls, config, path):
        fields(config, path, cls.required, cls.optional)

    def __init__(self, config, path, emit):
        self.fault = config.get('fault', 'none')
        choice(self.fault, path + '/fault', ('none', 'absent', 'timeout', 'badChecksum'))
        self.cfg = {k: v for k, v in config.items() if k != 'fault'}
        self.validate(self.cfg, path)
        self.emit = emit


@LINE_MODELS.register('ds18b20')
class DS18B20(_PulseSensor):
    optional = ('conversionUs',)

    @classmethod
    def validate(cls, config, path):
        super().validate(config, path)
        t = config['temperatureC']
        if type(t) not in (int, float) or not -55 <= t <= 125 or (16 * t) % 1:
            raise ValueError(path + '/temperatureC: 须在 -55 到 125 °C，步长 1/16 °C')
        integer(config.get('conversionUs', 750000), path + '/conversionUs', 1, 750000)

    def __init__(self, config, path, emit):
        super().__init__(config, path, emit)
        self.phase = 'idle'
        self.reset = self.conversion = self.slot = None

    def _ready(self, us):
        return (self.conversion is not None and self.fault != 'timeout' and
                us - self.conversion >= self.cfg.get('conversionUs', 750000))

    def _command(self, byte, us):
        if self.phase == 'rom' and byte == 0xCC:
            self.phase = 'function'
        elif self.phase == 'function' and byte == 0x44:
            self.phase, self.conversion = 'poll', us
        elif self.phase == 'function' and byte == 0xBE:
            # Until a conversion finishes the power-on value is +85 °C.
            raw = int(self.cfg['temperatureC'] * 16) if self._ready(us) else 0x0550
            data = [raw & 255, (raw >> 8) & 255, 0x4B, 0x46, 0x7F, 0xFF, 0x0C, 0x10]
            data.append(crc8(data) ^ int(self.fault == 'badChecksum'))
            self.bits = deque((b >> i) & 1 for b in data for i in range(8))
            self.phase = 'read'
        else:
            self.phase = 'idle'

    def advance(self, us):
        if self.reset is not None and self.fault != 'absent' and self.reset + 150 <= us:
            self.emit(self.reset + 150, 'presence', delayUs=30, lowUs=120)
            self.reset = None

    def release(self, start, us):
        width = us - start
        self.slot = None
        if width >= 480:
            self.emit(us, 'reset', lowUs=width)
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
        self.emit(us, 'write', lowUs=width)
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
                    self.emit(us, 'absent')
                    self.reset = None
                return 1
            return int(not 30 <= delay < 150)
        if self.slot is None:
            return 1
        start, width, bit = self.slot
        level = int(bit or us - start >= 45)
        if not self.sampled:
            self.emit(us, self.phase, startUs=start, lowUs=width, level=level)
            self.sampled = True
        return level


@LINE_MODELS.register('dht11')
class DHT11(_PulseSensor):
    required = ('temperatureC', 'humidityPct')

    @classmethod
    def validate(cls, config, path):
        super().validate(config, path)
        integer(config['temperatureC'], path + '/temperatureC', 0, 50)
        integer(config['humidityPct'], path + '/humidityPct', 0, 100)

    def __init__(self, config, path, emit):
        super().__init__(config, path, emit)
        self.pending = deque()
        self.level = 1

    def release(self, start, us):
        self.pending.clear()
        self.level = 1
        self.emit(us, 'start', lowUs=us - start)
        if us - start < 18000:
            return
        if self.fault == 'absent':
            self.pending.append((us + 60, 'absent'))
            return
        self.pending.append((us + 30, 0))
        if self.fault == 'timeout':
            self.pending.append((us + 150, 'timeout'))
            return
        self.pending.append((us + 110, 1))
        at = us + 190
        data = [self.cfg['humidityPct'], 0, self.cfg['temperatureC'], 0]
        data.append((sum(data) & 255) ^ int(self.fault == 'badChecksum'))
        for byte in data:
            for i in range(7, -1, -1):
                self.pending.extend(((at, 0), (at + 50, 1)))
                at += 50 + (70 if byte & (1 << i) else 26)
        self.pending.extend(((at, 0), (at + 50, 1)))

    def advance(self, us):
        while self.pending and self.pending[0][0] <= us:
            at, value = self.pending.popleft()
            if isinstance(value, str):
                self.emit(at, value)
            else:
                self.level = value
                self.emit(at, 'edge', level=value)

    def drive(self, us):
        return self.level
