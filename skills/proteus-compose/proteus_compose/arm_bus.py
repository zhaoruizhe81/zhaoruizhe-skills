"""STM32F103/F401 USART1 和 GPIO 主机的 I²C、SPI 从机。时间戳单位为微秒。

uart.rx[].atUs 是外部帧开始时刻，事件 atUs 是帧或事务完成时刻。
串口按帧推进，波特率偏差超过 2% 记 FE，不模拟逐位采样、DMA 或中断。
I²C 的 devices 用七位地址作键。SPI 为低有效片选，位序取从机配置。
两个从机的 read 从每次读寻址或片选开始顺序移出，用尽后返回 0xff。
配置 model 后，寄存器与故障由主机实际发送的字节驱动。
"""

from collections import deque
from fractions import Fraction
import json
from math import ceil

from .validation import choice as _choice, fields as _fields
from .arm_gpio import F103_PINS, F401_PINS
from .engine import require
from .peripheral_model import RegisterModel, modeled_buses, number as _number, validate_expect


_BASE, _F401_BASE = 0x40013800, 0x40011000
_SR, _DR, _BRR, _CR1, _CR2, _CR3, _GTPR = range(7)
_PE, _FE, _ORE, _RXNE, _TC, _TXE = 1, 2, 8, 32, 64, 128
_UE, _TE, _RE = 0x2000, 8, 4
_STOPS = ('1', '0.5', '2', '1.5')
_FRAMES = tuple(word + stop for word in ('7O', '7E', '8N', '8E', '8O', '9N') for stop in _STOPS)
_RULE_FIELDS = {
    'uart': ('tx', 'rx', 'baud', 'baudTolerance', 'frame', 'order', 'timeoutUs'),
    'i2c': ('address', 'start', 'directions', 'restarts', 'acks', 'stop', 'write', 'read', 'index', 'model'),
    'spi': ('cs', 'mode', 'bitOrder', 'write', 'read', 'index', 'model'),
}


def _reply(config, path, *, spi=False):
    if 'model' in config:
        if 'read' in config:
            raise ValueError(path+': read 和 model 互斥')
        return RegisterModel(config['model'], path+'/model', spi=spi)
    return _bytes(config.get('read', []), path+'/read')


def _bytes(values, path, high=255):
    if not isinstance(values, list):
        raise ValueError(f'{path}: 需要字节数组')
    for index, value in enumerate(values):
        _number(value, f'{path}/{index}', high=high)
    return values


def _bits(frame):
    return 1 + int(frame[0]) + (frame[1] != 'N') + Fraction(frame[2:])


def validate_rule(rule, path='', *, f401=False):
    kind = rule.get('type') if isinstance(rule, dict) else None
    _choice(kind, path + '/type', _RULE_FIELDS)
    _fields(rule, path, ('type',), _RULE_FIELDS[kind])
    if 'model' in rule:
        validate_expect(rule['model'], path+'/model', spi=kind == 'spi')
        if kind == 'i2c' and 'address' not in rule:
            raise ValueError(path+'/address: 模型断言须指定七位地址')
    for key in ('tx', 'rx', 'read', 'write'):
        if key in rule:
            _bytes(rule[key], path + '/' + key, 511 if kind == 'uart' else 255)
    for key in ('index', 'restarts', 'baudTolerance', 'baud', 'timeoutUs', 'address', 'mode'):
        if key in rule:
            high = {'address': 127, 'mode': 3}.get(key, 0xffffffff)
            _number(rule[key], path + '/' + key, int(key in ('baud', 'timeoutUs')), high)
    if 'baudTolerance' in rule and rule['baudTolerance'] >= rule.get('baud', 0):
        raise ValueError(path + '/baudTolerance: 容差须小于目标波特率')
    pins = F401_PINS if f401 else F103_PINS
    for key, choices in (('frame', _FRAMES), ('bitOrder', ('msb', 'lsb')), ('cs', pins)):
        if key in rule:
            _choice(rule[key], path + '/' + key, choices)
    for key, letters in (('order', 'TR'), ('directions', 'WR')):
        if key in rule and (not isinstance(rule[key], str) or not rule[key] or set(rule[key]) - set(letters)):
            raise ValueError(f'{path}/{key}: 需要由 {letters} 组成的序列')
    for key in ('start', 'stop'):
        if key in rule and type(rule[key]) is not bool:
            raise ValueError(f'{path}/{key}: 需要布尔值')
    if 'acks' in rule and (not isinstance(rule['acks'], list) or any(type(b) is not bool for b in rule['acks'])):
        raise ValueError(path + '/acks: 需要布尔数组')


class _USART:
    def __init__(self, config, events, f401, gpio):
        _fields(config, '/bus/uart', (), ('rx', 'baud', 'frame'))
        self.f401, self.gpio = f401, gpio
        self.events = events
        self.reg = [_TXE | _TC, 0, 0, 0, 0, 0, 0]
        self.sr_read = False
        self.tx = self.holding = self.receiving = None
        self.rx = deque()
        self.baud = _number(config.get('baud', 9600), '/bus/uart/baud', 1)
        self.frame = config.get('frame', '8N1')
        _choice(self.frame, '/bus/uart/frame', _FRAMES)
        duration = _bits(self.frame) * 1_000_000 / self.baud
        if not isinstance(config.get('rx', []), list):
            raise ValueError('/bus/uart/rx: 需要帧数组')
        for i, row in enumerate(config.get('rx', [])):
            path = f'/bus/uart/rx/{i}'
            _fields(row, path, ('atUs', 'byte'), ('parityError',))
            at = _number(row['atUs'], path + '/atUs')
            _number(row['byte'], path + '/byte', high=(1 << int(self.frame[0])) - 1)
            if type(row.get('parityError', False)) is not bool:
                raise ValueError(path + '/parityError: 需要布尔值')
            if self.rx and at < self.rx[-1][1]:
                raise ValueError(path + '/atUs: 接收帧重叠或顺序错误')
            self.rx.append((at, ceil(at + duration), row))

    def _line(self, pin):
        if not self.f401:
            return
        require(not self.reg[_CR1] & ~0xB60C and not self.reg[_CR2] & ~0x2000
                and not self.reg[_CR3] & ~0x0800, 'F401 USART1 仅支持轮询异步收发')
        if self.gpio is not None:
            require(pin in self.gpio.implemented and self.gpio.moder(pin) == 2 and self.gpio.af(pin) == 7,
                    f'F401 USART1 需要 {pin} 配置为 AF7')

    def _settings(self, hz):
        ctrl = self.reg[_CR1]
        parity = ('O' if ctrl & 0x200 else 'E') if ctrl & 0x400 else 'N'
        width = 8 + bool(ctrl & 0x1000) - (parity != 'N')
        frame = str(width) + parity + _STOPS[(self.reg[_CR2] >> 12) & 3]
        divider = self.reg[_BRR]
        if self.f401 and ctrl & 0x8000:
            # OVER8 removes DIV_Fraction[3] from the encoded divider.
            require(not divider & 8, 'F401 USART1 OVER8 要求 BRR[3] 为 0')
            divider = (divider >> 4) * 8 + (divider & 7)
        baud = hz / divider if hz > 0 and self.reg[_BRR] >= 16 else 0
        return frame, baud, divider

    def _send(self, data, start, hz):
        self._line('PA9')
        frame, baud, divider = self._settings(hz)
        if not baud:
            self.reg[_SR] |= _TXE
            return
        data &= (1 << int(frame[0])) - 1
        end = start + _bits(frame) * 1_000_000 * divider / hz
        event = dict(kind='uart', dir='tx', startUs=ceil(start), atUs=ceil(end),
                     baud=baud, frame=frame, byte=data)
        self.tx = (end, event)
        self.reg[_SR] |= _TXE

    def _receive(self, at, end, row, hz):
        frame, baud, _ = self._settings(hz)
        event = dict(kind='uart', dir='rx', startUs=at, atUs=end, baud=baud, frame=frame,
                     wireBaud=self.baud, wireFrame=self.frame, byte=row['byte'])
        if (self.reg[_CR1] & (_UE | _RE)) != (_UE | _RE) or not baud:
            event['error'] = 'receiverDisabled'
        else:
            self._line('PA10')
            if (abs(baud - self.baud) > self.baud * 0.02 or frame[0] != self.frame[0]
                    or frame[2:] != self.frame[2:]):
                event['error'] = 'FE'
            elif frame[1] != self.frame[1] or row.get('parityError'):
                event['error'] = 'PE'
        self.receiving = event

    def _finish_rx(self):
        event, self.receiving = self.receiving, None
        if event.get('error') != 'receiverDisabled':
            self._line('PA10')
            if self.reg[_SR] & _RXNE:
                self.reg[_SR] |= _ORE
                event['error'] = 'ORE'
            else:
                self.reg[_DR] = event['byte'] & ((1 << int(event['frame'][0])) - 1)
                self.reg[_SR] |= _RXNE | {'PE': _PE, 'FE': _FE}.get(event.get('error'), 0)
        self.events.append(event)

    def advance(self, us, hz):
        # 先结算前一帧，再启动同刻的下一帧。连续发送保留不足 1 us 的余数。
        while self.tx or self.rx or self.receiving:
            rx_time = self.rx[0][0] if self.rx else us + 1
            if self.receiving:
                rx_time = self.receiving['atUs']
            if self.tx and self.tx[0] <= min(us, rx_time):
                self._line('PA9')
                end, event = self.tx
                self.events.append(event)
                self.tx = None
                if self.holding is None:
                    self.reg[_SR] |= _TC
                else:
                    self._send(self.holding, end, hz)
                    self.holding = None
            elif rx_time > us:
                break
            elif self.receiving:
                self._finish_rx()
            else:
                self._receive(*self.rx.popleft(), hz)

    def read(self, reg):
        if reg == _SR:
            self.sr_read = True
        elif reg == _DR:
            self.reg[_SR] &= ~_RXNE
            if self.sr_read:
                self.reg[_SR] &= ~(_ORE | _FE | _PE)
            self.sr_read = False
        return self.reg[reg]

    def write(self, reg, mask, value, us, hz):
        if reg == _SR:
            self.reg[_SR] &= ~(mask & ~value & (_TC | _RXNE))
        elif reg == _DR:
            if (self.reg[_CR1] & (_UE | _TE)) != (_UE | _TE):
                return
            self.reg[_SR] &= ~_TC
            if self.tx is None:
                self._send(value, us, hz)
            else:
                self.holding = value
                self.reg[_SR] &= ~_TXE
        else:
            self.reg[reg] = ((self.reg[reg] & ~mask) | value) & 0xffff
            if reg == _CR1:
                if (self.reg[_CR1] & (_UE | _TE)) != (_UE | _TE):
                    self.tx = self.holding = None
                    self.reg[_SR] |= _TXE | _TC
                if (self.reg[_CR1] & (_UE | _RE)) != (_UE | _RE) and self.receiving:
                    self.receiving['error'] = 'receiverDisabled'


class _I2C:
    def __init__(self, config, events):
        _fields(config, '/bus/i2c', ('devices',), ('scl', 'sda'))
        self.events = events
        self.scl, self.sda = config.get('scl', 'PB6'), config.get('sda', 'PB7')
        self.pins = (self.scl, self.sda)
        self.devices = {}
        if not isinstance(config['devices'], dict):
            raise ValueError('/bus/i2c/devices: 需要七位地址到设备的映射')
        for key, device in config['devices'].items():
            path = f'/bus/i2c/devices/{key}'
            try:
                addr = int(key, 0) if isinstance(key, str) else key
            except ValueError as exc:
                raise ValueError(path + ': 需要十进制或 0x 前缀的七位地址') from exc
            _number(addr, path, high=127)
            if addr in self.devices:
                raise ValueError(path + ': 地址重复')
            _fields(device, path, (), ('read', 'model'))
            self.devices[addr] = _reply(device, path)
        self.clock = self.data = self.slave = 1
        self.record = None

    def drive(self, pin):
        return self.data & self.slave if pin == self.sda else self.clock

    def _start(self, us):
        if self.record is None:
            self.record = dict(kind='i2c', startUs=us, start=True, stop=False, restarts=0,
                               address=None, directions='', write=[], read=[], acks=[], slots='', byteUs=[])
        else:
            self.record['restarts'] += 1
        self.addressing = True
        self.reading = False
        self.device = None
        self.bits = self.value = self.cursor = 0
        self.slave = 1

    def _ack(self, us):
        event = self.record
        ack = not self.drive(self.sda)
        event['acks'].append(ack)
        event['byteUs'].append(us)
        event['slots'] += 'A' if self.addressing else 'R' if self.reading else 'W'
        if not self.reading and not self.data:
            event.setdefault('error', 'sdaNotReleased')
        if self.addressing:
            address = self.value >> 1
            if event['address'] is None:
                event['address'] = address
            elif event['address'] != address:
                event.setdefault('error', 'restartAddress')
            self.reading = bool(self.value & 1)
            event['directions'] += 'R' if self.reading else 'W'
            self.addressing = False
        elif self.reading:
            event['read'].append(self.value)
            if isinstance(self.device, RegisterModel):
                self.device.read(commit=True)
            self.cursor += 1
        else:
            event['write'].append(self.value)
            if isinstance(self.device, RegisterModel) and not self.slave:
                if self.cursor == 0:
                    self.device.select(self.value)
                else:
                    self.device.write(self.value)
            self.cursor += 1
        if not ack or (event['slots'][-1] != 'R' and self.slave):
            self.device = None

    def _fall(self):
        # 仅在 SCL 低电平时改变从机驱动。第九个时钟的应答由接收方给出。
        if self.bits == 9:
            self.bits = self.value = 0
        self.slave = 1
        if self.bits == 8:
            if self.addressing:
                self.device = self.devices.get(self.value >> 1)
                if isinstance(self.device, RegisterModel):
                    if self.record['address'] is None:
                        self.device.begin(self.record)
                    elif self.record['address'] != self.value >> 1:
                        self.device = None  # restartAddress is reported by _ack.
            if not self.reading and self.device is not None:
                self.slave = 0
                if isinstance(self.device, RegisterModel):
                    offset = len(self.record['directions'] if self.addressing else self.record['write'])
                    self.slave = int(self.device.nack(self.addressing, offset))
        elif self.reading and self.device is not None:
            if self.bits == 0:
                if isinstance(self.device, RegisterModel):
                    self.reply = self.device.read(commit=False)
                else:
                    self.reply = self.device[self.cursor] if self.cursor < len(self.device) else 255
            self.slave = (self.reply >> (7 - self.bits)) & 1

    def edge(self, pin, level, us):
        value = int(level != 0)  # 开漏写 1 和切换至浮空输入均释放总线。
        if pin == self.sda:
            old, self.data = self.data, value
            if old != value and self.clock and self.slave:
                # STOP 或重复 START 前上拉 SCL 的一次上升沿不计入下一字节。
                if self.record and (self.bits != 1 or self.addressing):
                    self.record.setdefault('error', 'incompleteByte')
                if not value:
                    self._start(us)
                elif self.record is not None:
                    if self.record['address'] is not None:
                        self.record.update(atUs=us, stop=True)
                        self.events.append(self.record)
                    self.record = None
            return
        if self.clock == value:
            return
        self.clock = value
        if self.record is None:
            return
        if not self.clock:
            self._fall()
        elif self.bits == 8:
            self._ack(us)
            self.bits += 1
        else:
            if self.reading and self.device is not None and not self.data:
                self.record.setdefault('error', 'sdaNotReleased')
            self.value = (self.value << 1) | self.drive(self.sda)
            self.bits += 1


class _SPI:
    def __init__(self, config, events):
        _fields(config, '/bus/spi', (), ('cs', 'sck', 'mosi', 'miso', 'mode', 'bitOrder', 'read', 'model'))
        self.events = events
        self.cs, self.sck = config.get('cs', 'PA4'), config.get('sck', 'PA5')
        self.miso, self.mosi = config.get('miso', 'PA6'), config.get('mosi', 'PA7')
        self.pins = (self.cs, self.sck, self.miso, self.mosi)
        self.mode = _number(config.get('mode', 0), '/bus/spi/mode', high=3)
        self.order = config.get('bitOrder', 'msb')
        _choice(self.order, '/bus/spi/bitOrder', ('msb', 'lsb'))
        self.reply = _reply(config, '/bus/spi', spi=True)
        self.clock = self.mode >> 1
        self.data = self.output = self.record = None

    def drive(self, pin):
        return self.output if pin == self.miso else None

    def _position(self):
        return self.bits if self.order == 'lsb' else 7 - self.bits

    def _shift(self):
        if not self.bits:
            index = len(self.record['read'])
            if isinstance(self.reply, RegisterModel):
                if not index:
                    self.byte = self.reply.status
                else:
                    self.byte = self.reply.read(commit=False) if self.reading else self.reply.fill
            else:
                self.byte = self.reply[index] if index < len(self.reply) else 0xff
        self.output = (self.byte >> self._position()) & 1

    def _sample(self, us):
        if self.data is None or self.output is None:
            self.record.setdefault('error', 'floatingData')
        self.tx |= (self.data or 0) << self._position()
        self.rx |= (self.output or 0) << self._position()
        self.bits += 1
        if self.bits == 8:
            if isinstance(self.reply, RegisterModel):
                if not self.record['write']:
                    self.reading = bool(self.tx & 128)
                    self.reply.select(self.tx & 127)
                elif self.reading:
                    self.reply.read(commit=True)
                else:
                    self.reply.write(self.tx)
            self.record['write'].append(self.tx)
            self.record['read'].append(self.rx)
            self.record['byteUs'].append(us)
            self.bits = self.tx = self.rx = 0

    def edge(self, pin, level, us):
        if pin == self.cs:
            if level == 0 and self.record is None:
                self.bits = self.tx = self.rx = 0
                self.byte = 0xff
                self.record = dict(kind='spi', cs=self.cs, startUs=us, mode=self.mode,
                                   bitOrder=self.order, idle=self.clock, edges=0, byteUs=[], write=[], read=[])
                if isinstance(self.reply, RegisterModel):
                    self.reply.begin(self.record)
                if self.clock != self.mode >> 1:
                    self.record['error'] = 'clockPolarity'
                if not self.mode & 1:
                    self._shift()
            elif level != 0 and self.record is not None:
                if level is None or not self.record['edges'] or self.record['edges'] % 16:
                    self.record.setdefault('error', 'incompleteSelect')
                self.record['atUs'] = us
                self.events.append(self.record)
                self.record = self.output = None
        elif pin == self.mosi:
            # MOSI 有翻转才有相位证据。恒定字节仍按从机指定的采样沿解码。
            if self.record and self.data != level and self.record['edges']:
                phase = int(self.clock != self.record['idle'])
                self.record['observedPhase'] = phase
                if phase != self.mode & 1:
                    self.record.setdefault('error', 'clockPhase')
            self.data = level
        elif pin == self.sck and level != self.clock:
            self.clock = level
            if self.record is not None:
                self.record['edges'] += 1
                if level is None:
                    self.record.setdefault('error', 'floatingClock')
                elif (level != self.mode >> 1) ^ bool(self.mode & 1):
                    self._sample(us)
                else:
                    self._shift()


class Bus:
    """按虚拟时间调用。无后续 MMIO 或 GPIO 操作时，结束前用 advance 结算串口。"""

    def __init__(self, config, *, f401=False, gpio=None, trace=None):
        _fields(config, '/bus', (), ('uart', 'i2c', 'spi'))
        self._base = _F401_BASE if f401 else _BASE
        self._gpio = gpio if f401 else None
        self.events = []
        self._uart = _USART(config.get('uart', {}), self.events, f401, gpio)
        self._hz = 0
        self._pins = {}
        self._models = set()
        self._model_pins = set()
        pins = F401_PINS if f401 else F103_PINS
        reserved = {'PA9', 'PA10'} if 'uart' in config else set()
        for name, cls in (('i2c', _I2C), ('spi', _SPI)):
            if name in config:
                device = cls(config[name], self.events)
                if name == 'i2c':
                    addresses = [addr for addr, d in device.devices.items() if isinstance(d, RegisterModel)]
                else:
                    addresses = [None] if isinstance(device.reply, RegisterModel) else []
                for pin in device.pins:
                    if not isinstance(pin, str) or pin not in pins or pin in reserved or pin in self._pins:
                        raise ValueError(f'/bus/{name}: 引脚 {pin!r} 无效或重复占用')
                    self._pins[pin] = device
                if addresses:
                    self._models.update((name, addr) for addr in addresses)
                    self._model_pins.update(device.pins)
        self.pins = frozenset(reserved | self._pins.keys())
        self._trace = trace

    def has_model(self, kind, address):
        return (kind, address) in self._models

    def advance(self, us, pclk2_hz):
        self._hz = pclk2_hz
        self._uart.advance(us, pclk2_hz)

    def _mmio(self, address, size):
        register, lane = divmod(address - self._base, 4)
        if 0 <= register <= _GTPR and size in (1, 2, 4) and lane % size == 0:
            if self._uart.f401:
                require(size != 1, 'F401 USART1 仅支持 16/32 位访问')
                if register == _DR and lane:
                    return None
            return register, 8 * lane, (1 << (8 * size)) - 1
        return None

    def read(self, address, size, us, pclk2_hz):
        access = self._mmio(address, size)
        if access is None:
            return None
        self.advance(us, pclk2_hz)
        register, shift, mask = access
        return (self._uart.read(register) >> shift) & mask

    def write(self, address, size, value, us, pclk2_hz):
        access = self._mmio(address, size)
        if access is None:
            return False
        self.advance(us, pclk2_hz)
        register, shift, mask = access
        self._uart.write(register, mask << shift, (value & mask) << shift, us, pclk2_hz)
        return True

    def edge(self, pin, level, us):
        self._uart.advance(us, self._hz)
        device = self._pins.get(pin)
        if device is not None:
            if self._gpio is not None and isinstance(device, _I2C):
                if pin == device.scl and level != 0 and not device.slave:
                    require(self._gpio.output.get(device.sda) != 1,
                            f'F401 I²C 从机拉低 {device.sda} 时主机仍推挽驱动高电平')
            elif self._gpio is not None and level == 1:
                # An open-drain SPI output without a pull-up is floating.
                level = self._gpio.pad(pin)
            if self._trace and pin in self._model_pins:
                self._trace('busEdge', pin=pin, level=level)
            device.edge(pin, level, us)

    def drive(self, pin, us):
        self._uart.advance(us, self._hz)
        device = self._pins.get(pin)
        return device.drive(pin) if device is not None else None


def verify_models(config, events, *, f401=False):
    """Rebuild transfers from ordered host edges, even within a single microsecond."""
    selected = modeled_buses(config)
    if not selected:
        return
    bus = Bus(selected, f401=f401)
    devices = dict.fromkeys(bus._pins.values())
    transfers = []
    for e in events:
        if e['kind'] == 'busEdge':
            pin, level = e['pin'], e['level']
            require(pin in bus.pins and (level is None or type(level) is int and level in (0, 1)),
                    '模型引脚或电平记录无效')
            bus.edge(pin, level, e['atUs'])
        elif e['kind'] == 'idr':
            for device in devices:
                if device.record is None:
                    continue
                pin = device.sda if isinstance(device, _I2C) else device.miso
                level = device.drive(pin)
                if pin[:2] == e['port'] and level is not None:
                    bit = 1 << int(pin[2:])
                    require(e['known'] & bit and bool(e['value'] & bit) == level,
                            f"{e['atUs']} µs {pin} 的 IDR 与外设应答不符")
        elif e['kind'] in selected:
            transfers.append(e)
    require(all(d.record is None for d in devices), '采样结束时外设事务尚未完成')
    require(len(transfers) == len(bus.events), '主机边沿与外设事务数量不符')
    for e, rebuilt in zip(transfers, bus.events):
        require(json.dumps(e, sort_keys=True) == json.dumps(rebuilt, sort_keys=True),
                f"{e['atUs']} µs {e['kind']} 事务与主机边沿重算结果不符")


def _difference(at, kind, expected, actual, **extra):
    return dict(atUs=at, kind=kind, expected=expected, actual=actual, **extra)


def _check_uart(rule, rows, until):
    tolerance = rule.get('baudTolerance', 0)
    timeout = rule.get('timeoutUs', 0)
    actual = dict(tx=[], rx=[], order='', frames=rows)
    previous = 0
    diff = None
    for i, row in enumerate(rows):
        at, direction = row['atUs'], row['dir']
        index = len(actual[direction])
        letter = direction[0].upper()
        actual[direction].append(row['byte'])
        actual['order'] += letter
        if diff is not None:
            continue
        if timeout and at - previous > timeout:
            diff = _difference(previous + timeout, 'timeoutUs', timeout, at - previous, frameIndex=i)
        elif 'order' in rule and rule['order'][i:i + 1] != letter:
            diff = _difference(at, 'order', rule['order'][i:i + 1] or None, letter, frameIndex=i)
        elif 'baud' in rule and abs(row['baud'] - rule['baud']) > tolerance:
            diff = _difference(at, 'baud', rule['baud'], row['baud'], frameIndex=i)
        elif 'baud' in rule and abs(row.get('wireBaud', rule['baud']) - rule['baud']) > tolerance:
            diff = _difference(at, 'wireBaud', rule['baud'], row['wireBaud'], frameIndex=i)
        elif 'frame' in rule and row['frame'] != rule['frame']:
            diff = _difference(at, 'frame', rule['frame'], row['frame'], frameIndex=i)
        elif row.get('error'):
            diff = _difference(at, 'error', None, row['error'], frameIndex=i)
        elif direction in rule:
            wanted = rule[direction][index] if index < len(rule[direction]) else None
            if row['byte'] != wanted:
                diff = _difference(at, direction, wanted, row['byte'], byteIndex=index, frameIndex=i)
        previous = at
    fields = ['tx', 'rx', 'order']
    if rule.get('order', '')[len(rows):].startswith('R'):
        fields = ['rx', 'tx', 'order']
    for field in fields:
        index = len(actual[field])
        if diff is None and field in rule and index < len(rule[field]):
            if timeout and until is not None:
                if until < previous + timeout:
                    raise _Missing('采样结束时尚未到达下一帧的超时期限')
                diff = _difference(previous + timeout, 'timeoutUs', timeout, None, frameIndex=len(rows), missing=field)
            else:
                diff = _difference(previous, field, rule[field][index], None, frameIndex=len(rows))
    return actual, diff


def _check_transfer(rule, rows):
    i2c = rule['type'] == 'i2c'
    index = rule.get('index', 0)
    if i2c and 'address' in rule:
        address = rule['address']
        matches = [r for r in rows if r['address'] == address]
        if not matches:
            first = rows[0]
            at = first['byteUs'][0] if first.get('byteUs') else first['atUs']
            return first, _difference(at, 'address', address, first['address'])
        rows = matches
    if index >= len(rows):
        return rows, _difference(rows[-1]['atUs'], 'index', index, None)
    row = rows[index]
    end = row['atUs']
    if row.get('error'):
        return row, _difference(end, 'error', None, row['error'])
    expected = dict(rule)
    if i2c:
        expected.setdefault('start', True)
        expected.setdefault('stop', True)
        # 连读最后一字节由主机 NACK，其它字节应收到 ACK。允许显式断言缺席设备。
        slots = row.get('slots', '')
        if slots:
            expected.setdefault('acks', [s != 'R' or slots[i + 1:i + 2] == 'R' for i, s in enumerate(slots)])
    diffs = []
    for key in _RULE_FIELDS[rule['type']]:
        if key == 'index' or key not in expected:
            continue
        if key not in row:
            raise _Missing(f'{end} µs 的事务缺少 {key} 记录')
        want, have = expected[key], row.get(key)
        if key == 'model':
            for field, value in want.items():
                if field not in have:
                    raise _Missing(f'{end} µs 的事务缺少 model.{field} 记录')
                if have[field] != value:
                    diffs.append(_difference(end, 'model.'+field, value, have[field]))
            continue
        if want == have:
            continue
        if not isinstance(want, list) or not isinstance(have, list):
            at = row.get('startUs', end) if key in ('cs', 'start') else end
            diffs.append(_difference(at, key, want, have))
            continue
        pos = next((i for i, pair in enumerate(zip(want, have)) if pair[0] != pair[1]), min(len(want), len(have)))
        times = row.get('byteUs', [])
        if i2c and key != 'acks':
            times = [t for t, s in zip(times, slots) if s == key[0].upper()]
        at = times[pos] if pos < len(times) else end
        diffs.append(_difference(at, key, want[pos] if pos < len(want) else None,
                                 have[pos] if pos < len(have) else None, byteIndex=pos))
    return row, min(diffs, key=lambda d: d['atUs'], default=None)


class _Missing(Exception):
    """复判轨迹不足。"""


def evaluate(rule, events):
    """复判完整事件流。timeoutUs 限制从上电到首帧及相邻帧完成时刻之间的间隔。"""
    try:
        # compile_plan already checked the actual package. Replay accepts both pin sets.
        validate_rule(rule, '/expect', f401=True)
    except ValueError as exc:
        return dict(status='fail', actual=[], firstDifference=_difference(None, 'rule', str(exc), rule))
    kind = rule['type']
    rows, until = [], None
    for item in events:
        if item.get('kind') == kind:
            rows.append(item)
        elif item.get('kind') == 'end':
            until = item['atUs']
    try:
        wait = kind == 'uart' and until is not None and 'timeoutUs' in rule
        if not rows and not (wait and (rule.get('tx') or rule.get('rx') or rule.get('order'))):
            raise _Missing(f'缺少 {kind} 完整事务')
        if kind == 'uart':
            actual, diff = _check_uart(rule, rows, until)
        else:
            actual, diff = _check_transfer(rule, rows)
    except (_Missing, KeyError) as exc:
        return dict(status='untested', actual=rows, firstDifference=None, reason=f'{kind} 证据不足，{exc}')
    return dict(status='fail' if diff else 'pass', actual=actual, firstDifference=diff)
