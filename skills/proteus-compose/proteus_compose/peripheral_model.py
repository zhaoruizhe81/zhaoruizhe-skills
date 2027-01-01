"""Byte-level I²C, SPI and UART peers. No GPIO, clock or CPU dependencies."""
from collections import deque
from fractions import Fraction
from math import ceil

from .peripheral_behavior import Behaviors, StateMachine, state_name
from .validation import choice as _choice
from .validation import fields as _fields

VERSION = 1
BUS_MODELS = Behaviors()
_FORMATS = {'u8': (1, 'big', False), 'i8': (1, 'big', True),
            'u16be': (2, 'big', False), 'u16le': (2, 'little', False),
            'i16be': (2, 'big', True), 'i16le': (2, 'little', True)}
_INDEX_MAX = 0xffffffff
_TIME_MAX = 60_000_000
UART_STOPS = ('1', '0.5', '2', '1.5')
UART_FRAMES = tuple(word + stop for word in ('7O', '7E', '8N', '8E', '8O', '9N') for stop in UART_STOPS)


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


def frame_bits(frame):
    return 1 + int(frame[0]) + (frame[1] != 'N') + Fraction(frame[2:])


class SerialPeer:
    """Schedule external frames and compare them with receiver settings."""

    def __init__(self, config, path):
        _fields(config, path, (), ('rx', 'baud', 'frame'))
        self.rx = deque()
        self.baud = number(config.get('baud', 9600), path + '/baud', 1)
        self.frame = config.get('frame', '8N1')
        _choice(self.frame, path + '/frame', UART_FRAMES)
        duration = frame_bits(self.frame) * 1_000_000 / self.baud
        for _, row, where in _rows(config, 'rx', path):
            _fields(row, where, ('atUs', 'byte'), ('parityError',))
            at = number(row['atUs'], where + '/atUs')
            number(row['byte'], where + '/byte', high=(1 << int(self.frame[0])) - 1)
            if type(row.get('parityError', False)) is not bool:
                raise ValueError(where + '/parityError: 需要布尔值')
            if self.rx and at < self.rx[-1][1]:
                raise ValueError(where + '/atUs: 接收帧重叠或顺序错误')
            self.rx.append((at, ceil(at + duration), row))

    def error(self, baud, frame, row):
        if (abs(baud - self.baud) > self.baud * 0.02 or frame[0] != self.frame[0]
                or frame[2:] != self.frame[2:]):
            return 'FE'
        if frame[1] != self.frame[1] or row.get('parityError'):
            return 'PE'
        return None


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


class BytePeer:
    """One instance per device. Only accept/complete_read consume a byte.

    SPI calls accept on each full-duplex byte. I²C calls accept after a
    slave ACK and complete_read even for the final master NACK.
    """

    def begin(self, start_us):
        """Return an optional transaction record, updated in place until STOP/CS."""

    def nack(self, address, offset):
        return False

    def address_nack(self, byte, offset, us):
        return self.nack(True, offset)

    def complete_address(self):
        pass

    def finish(self, us):
        pass

    def peek_at(self, offset, us):
        self.now = us
        return self.peek(offset)

    def accept_at(self, byte, offset, us):
        self.now = us
        self.accept(byte, offset)

    def peek(self, offset):
        return 255

    def accept(self, byte, offset):
        pass

    def complete_read(self):
        pass


class FixedBytes(BytePeer):
    def __init__(self, data):
        self.data = data

    def peek(self, offset):
        return self.data[offset] if offset < len(self.data) else 255


def bus_peer(config, path, *, spi=False):
    if 'model' not in config:
        data = config.get('read', [])
        if not isinstance(data, list):
            raise ValueError(path + '/read: 需要字节数组')
        for i, byte in enumerate(data):
            number(byte, f'{path}/read/{i}', high=255)
        return FixedBytes(data)
    if 'read' in config:
        raise ValueError(path+': read 和 model 互斥')
    path += '/model'
    if not isinstance(config['model'], dict):
        raise ValueError(path+': 必须是对象')
    settings = config['model'].copy()
    kind = settings.pop('kind', 'registers')
    return BUS_MODELS.create(kind, path+'/kind', settings, path, spi=spi)


@BUS_MODELS.register('registers')
class RegisterModel(BytePeer):
    """One bank per address or chip select. Only completed bytes advance the pointer."""

    def __init__(self, config, path, *, spi=False):
        self.spi = spi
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

    def begin(self, start_us):
        self._start_record(start_us)
        position = self.start if self.axis == 'atUs' else self.index
        while self.samples and self.samples[0][0] <= position:
            _, i, start, data = self.samples.popleft()
            self.bank[start:start+len(data)] = data
            self.record['samples'].append(i)
        return self.record

    def _start_record(self, start_us):
        self.index += 1
        # Earlier Python callers passed the transaction dict for in-place recording.
        event = start_us if isinstance(start_us, dict) else None
        self.start = event['startUs'] if event is not None else start_us
        self.record = dict(index=self.index, pointerBefore=self.pointer,
                           pointerAfter=self.pointer, samples=[], faults=[],
                           readRegisters=[], nominal=[], writeRegisters=[], written=[])
        if event is not None:
            event['model'] = self.record

    def peek(self, offset):
        if self.spi:
            if not offset:
                return self.status
            if not self.reading:
                return self.fill
        return self.read(commit=False)

    def accept(self, byte, offset):
        if not offset:
            self.reading = self.spi and bool(byte & 128)
            self.select(byte & 127 if self.spi else byte)
        elif self.reading:
            self.complete_read()
        else:
            self.write(byte)

    def complete_read(self):
        self.read(commit=True)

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
        self.bank[self.pointer] = byte
        self._record_write(byte)

    def _record_write(self, byte):
        self.record['writeRegisters'].append(self.pointer)
        self.record['written'].append(byte)
        self._advance()

    def read(self, *, commit):
        # SPI may prepare a next bit before CS rises. Never consume a speculative byte.
        return self._read_byte(self.bank[self.pointer], commit)

    def _read_byte(self, value, commit):
        mask = self._fault('xorRead', len(self.record['nominal']), commit)
        if commit:
            self.record['readRegisters'].append(self.pointer)
            self.record['nominal'].append(value)
            self._advance()
        return value ^ mask


@BUS_MODELS.register('readClear')
class ReadClear(RegisterModel):
    """Status registers clear on a complete read, never on speculative shifts."""

    def read(self, *, commit):
        address = self.pointer
        value = super().read(commit=commit)
        if commit:
            self.bank[address] = 0
        return value


@BUS_MODELS.register('maskedRegisters')
class MaskedRegisters(RegisterModel):
    """Per-register status and control bits, applied only to completed transfers."""

    def __init__(self, config, path, *, spi=False):
        settings = config.copy()
        rules = settings.pop('rules', None)
        super().__init__(settings, path, spi=spi)
        if not isinstance(rules, list) or not rules:
            raise ValueError(path + '/rules: 需要非空寄存器规则数组')
        self.masks = {}
        for i, rule in enumerate(rules):
            where = f'{path}/rules/{i}'
            _fields(rule, where, ('register',), ('clearOnRead', 'writeMask'))
            addr = number(rule['register'], where + '/register', high=len(self.bank)-1)
            if len(rule) == 1 or addr in self.masks:
                raise ValueError(where + ': 缺少掩码或寄存器重复')
            self.masks[addr] = (number(rule.get('clearOnRead', 0), where + '/clearOnRead', high=255),
                                number(rule.get('writeMask', 255), where + '/writeMask', high=255))

    def read(self, *, commit):
        address = self.pointer
        value = super().read(commit=commit)
        if commit and address in self.masks:
            self.bank[address] &= ~self.masks[address][0]
        return value

    def write(self, byte):
        address = self.pointer
        previous = self.bank[address]
        super().write(byte)
        if address in self.masks:
            mask = self.masks[address][1]
            self.bank[address] = (previous & ~mask) | (byte & mask)


@BUS_MODELS.register('stateMachine')
class StatefulRegisters(RegisterModel):
    """The bus stamps now at byte selection or completion, including during replay."""

    def __init__(self, config, path, *, spi=False):
        settings = config.copy()
        machine = settings.pop('machine', None)
        super().__init__(settings, path, spi=spi)
        self.machine = StateMachine(machine, path + '/machine', size=len(self.bank), spi=spi)

    def _commit(self, trial):
        self.machine.commit(trial, self.bank, self.record)
        return trial.reply

    def _start_record(self, start_us):
        super()._start_record(start_us)
        self.record.update(stateBefore=self.machine.state, transitions=[], transitionUs=[])
        # Settle idle time before latching this transaction's samples.
        self._commit(self.machine.advance(self.start, self.bank))

    def begin(self, start_us):
        record = super().begin(start_us)
        self.now = self.start
        self.pending = self.address = None
        reply = self._commit(self.machine.preview('begin', self.start, self.bank))
        self.current_status = self.status if reply is None else reply
        return record

    def address_nack(self, byte, offset, us):
        # A repeated START may interrupt a read before its first byte completes.
        self.pending = None
        if self.nack(True, offset):
            self.address = self.machine.advance(us, self.bank)
            return True
        self.address = self.machine.preview('address', us, self.bank, byte=byte)
        return self.address.nack

    def complete_address(self):
        self._commit(self.address)
        self.address = None

    def accept(self, byte, offset):
        super().accept(byte, offset)
        if not offset:
            self._commit(self.machine.preview('select', self.now, self.bank, self.pointer, byte))

    def write(self, byte):
        self._commit(self.machine.preview('write', self.now, self.bank, self.pointer, byte))
        self._record_write(byte)

    def peek(self, offset):
        if self.spi and not offset:
            return self.current_status
        return super().peek(offset)

    def read(self, *, commit):
        if self.pending is None:
            self.pending = self.machine.preview('read', self.now, self.bank, self.pointer)
        value = self.pending.reply
        if commit:
            self._commit(self.pending)
            self.pending = None
        return self._read_byte(value, commit)

    def finish(self, us):
        self.pending = None
        self._commit(self.machine.preview('end', us, self.bank))


def validate_expect(model, path, *, spi):
    pointers = ('pointerBefore', 'pointerAfter')
    _fields(model, path, (), ('index', *pointers, 'samples', 'faults', 'readRegisters', 'nominal',
                              'writeRegisters', 'written', 'stateBefore', 'stateAfter',
                              'transitions', 'transitionUs'))
    if not model:
        raise ValueError(path+': 需要至少一个模型断言')
    for key, value in model.items():
        where = path+'/'+key
        limit = 127 if spi else 255
        if key in ('stateBefore', 'stateAfter'):
            state_name(value, where)
        elif key in pointers or key == 'index':
            number(value, where, high=_INDEX_MAX if key == 'index' else limit)
        else:
            if not isinstance(value, list):
                raise ValueError(where+': 需要数组')
            if key in ('samples', 'faults'):
                limit = _INDEX_MAX
            elif key == 'transitions':
                limit = 511
            elif key == 'transitionUs':
                limit = _TIME_MAX
            elif key in ('nominal', 'written'):
                limit = 255
            for i, n in enumerate(value):
                number(n, f'{where}/{i}', high=limit)
