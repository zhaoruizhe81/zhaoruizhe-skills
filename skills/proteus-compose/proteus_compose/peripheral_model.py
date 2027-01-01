"""Stateful byte registers shared by the GPIO I²C and SPI slaves."""
from collections import deque

from .validation import choice as _choice, fields as _fields



VERSION = 1
_FORMATS = {'u8': (1, 'big', False), 'i8': (1, 'big', True),
            'u16be': (2, 'big', False), 'u16le': (2, 'little', False),
            'i16be': (2, 'big', True), 'i16le': (2, 'little', True)}
_INDEX_MAX = 0xffffffff
_TIME_MAX = 60_000_000


def modeled_buses(bus):
    result = {}
    if any('model' in d for d in bus.get('i2c', {}).get('devices', {}).values()):
        result['i2c'] = bus['i2c']
    if 'model' in bus.get('spi', {}):
        result['spi'] = bus['spi']
    return result


def number(n, path, low=0, high=_INDEX_MAX):
    if type(n) is not int or not low <= n <= high:
        raise ValueError(f'{path}: 需要 {low} 到 {high} 的整数')
    return n


def _rows(config, key, path):
    rows = config.get(key, [])
    if not isinstance(rows, list):
        raise ValueError(f'{path}/{key}: 需要数组')
    for i, row in enumerate(rows):
        yield i, row, f'{path}/{key}/{i}'


def _samples(config, path, size):
    samples = deque()
    axis, previous, used = None, -1, set()
    for i, row, where in _rows(config, 'samples', path):
        _fields(row, where, ('register', 'value'), ('atUs', 'index', 'format'))
        if axis is None:
            axis = 'atUs' if 'atUs' in row else 'index'
        if axis not in row or ('atUs' in row and 'index' in row):
            raise ValueError(f'{where}: 同一设备的采样须统一按 atUs 或 index 排序')
        at = number(row[axis], where+'/'+axis, max(0, previous), _TIME_MAX if axis == 'atUs' else _INDEX_MAX)
        fmt = row.get('format', 'u8')
        _choice(fmt, where+'/format', _FORMATS)
        width, order, signed = _FORMATS[fmt]
        start = number(row['register'], where+'/register', high=size-width)
        limit = 1 << (8*width - signed)
        value = number(row['value'], where+'/value', -limit if signed else 0, limit-1)
        if at != previous:
            used.clear()
        if used.intersection(range(start, start+width)):
            raise ValueError(f'{where}: 同一采样点的寄存器重叠')
        used.update(range(start, start+width))
        previous = at
        samples.append((at, i, start, value.to_bytes(width, order, signed=signed)))
    return axis, samples


def _faults(config, path, spi):
    faults = {}
    for i, row, where in _rows(config, 'faults', path):
        _fields(row, where, ('kind',), ('index', 'fromUs', 'untilUs', 'byteIndex', 'mask'))
        kind = row['kind']
        _choice(kind, where+'/kind', ('xorRead',) if spi else ('nackAddress', 'nackWrite', 'xorRead'))
        offset = number(row.get('byteIndex', 0), where+'/byteIndex')
        mask = 0
        if kind == 'xorRead':
            mask = number(row.get('mask'), where+'/mask', 1, 255)
        elif 'mask' in row:
            raise ValueError(where+'/mask: 仅用于 xorRead')
        timed = 'fromUs' in row
        if timed:
            start = number(row['fromUs'], where+'/fromUs', high=_TIME_MAX-1)
            stop = number(row.get('untilUs', _TIME_MAX), where+'/untilUs', start+1, _TIME_MAX)
            if 'index' in row:
                raise ValueError(where+': index 和时间窗互斥')
        else:
            start = number(row.get('index'), where+'/index')
            stop = start+1
            if 'untilUs' in row:
                raise ValueError(where+': untilUs 需要 fromUs')
        group = faults.setdefault((kind, offset), deque())
        if group and (timed != group[-1][0] or start < group[-1][2]):
            raise ValueError(f'{where}: 同一故障位置须按同一坐标递增且互不重叠')
        group.append((timed, start, stop, i, mask))
    return faults


class RegisterModel:
    """One bank per address or chip select. Only completed bytes advance the pointer."""

    def __init__(self, config, path, *, spi=False):
        _fields(config, path, ('registers',), ('samples', 'faults', 'fill', 'increment',
                                              'status' if spi else 'pointer'))
        size = 128 if spi else 256
        self.fill = number(config.get('fill', 255), path+'/fill', high=255)
        self.status = number(config.get('status', self.fill), path+'/status', high=255)
        self.pointer = number(config.get('pointer', 0), path+'/pointer', high=size-1)
        self.increment = config.get('increment', True)
        if type(self.increment) is not bool:
            raise ValueError(path+'/increment: 需要布尔值')
        self.bank = bytearray([self.fill])*size
        if not isinstance(config['registers'], dict):
            raise ValueError(path+'/registers: 需要地址到字节的映射')
        seen = set()
        for key, value in config['registers'].items():
            where = f'{path}/registers/{key}'
            try:
                register = int(key, 0) if isinstance(key, str) else key
            except ValueError as exc:
                raise ValueError(where+': 无效寄存器地址') from exc
            number(register, where, high=size-1)
            if register in seen:
                raise ValueError(where+': 寄存器重复')
            seen.add(register)
            self.bank[register] = number(value, where, high=255)
        self.axis, self.samples = _samples(config, path, size)
        self.faults = _faults(config, path, spi)
        self.index = -1

    def begin(self, event):
        self.index += 1
        self.start = event['startUs']
        self.record = event['model'] = dict(index=self.index, pointerBefore=self.pointer,
                                            pointerAfter=self.pointer, samples=[], faults=[],
                                            readRegisters=[], nominal=[], writeRegisters=[], written=[])
        position = self.start if self.axis == 'atUs' else self.index
        while self.samples and self.samples[0][0] <= position:
            _, i, start, data = self.samples.popleft()
            self.bank[start:start+len(data)] = data
            self.record['samples'].append(i)

    def _fault(self, kind, offset, commit=True):
        group = self.faults.get((kind, offset))
        while group:
            timed, start, stop, i, mask = group[0]
            position = self.start if timed else self.index
            if position >= stop:
                group.popleft()
                continue
            if position < start:
                break
            if commit:
                self.record['faults'].append(i)
            return mask if kind == 'xorRead' else True
        return 0

    def nack(self, address, offset):
        return self._fault('nackAddress' if address else 'nackWrite', offset)

    def select(self, register):
        self.pointer = self.record['pointerAfter'] = register

    def _advance(self):
        if self.increment:
            self.select((self.pointer+1) % len(self.bank))

    def write(self, byte):
        self.record['writeRegisters'].append(self.pointer)
        self.record['written'].append(byte)
        self.bank[self.pointer] = byte
        self._advance()

    def read(self, *, commit):
        # SPI may prepare a next bit before CS rises. Never consume a speculative byte.
        value = self.bank[self.pointer]
        mask = self._fault('xorRead', len(self.record['nominal']), commit)
        if commit:
            self.record['readRegisters'].append(self.pointer)
            self.record['nominal'].append(value)
            self._advance()
        return value ^ mask


def validate_expect(model, path, *, spi):
    pointers = ('pointerBefore', 'pointerAfter')
    _fields(model, path, (), ('index', *pointers, 'samples', 'faults', 'readRegisters', 'nominal',
                              'writeRegisters', 'written'))
    if not model:
        raise ValueError(path+': 需要至少一个模型断言')
    for key, value in model.items():
        where = path+'/'+key
        limit = 127 if spi else 255
        if key in pointers or key == 'index':
            number(value, where, high=_INDEX_MAX if key == 'index' else limit)
        else:
            if not isinstance(value, list):
                raise ValueError(where+': 需要数组')
            if key in ('samples', 'faults'):
                limit = _INDEX_MAX
            elif key in ('nominal', 'written'):
                limit = 255
            for i, n in enumerate(value):
                number(n, f'{where}/{i}', high=limit)
