"""F1 pad model. Preserve drive, direction, ODR and known IDR bits separately."""
from .arm_clocks import RCC
from .engine import require
from .peripheral_behavior import matrix_low_columns

BASE = 0x40010800
EXTI = 0x40010400
F103_PINS = tuple(f'P{p}{i}' for p in 'AB' for i in range(16)) + ('PC13', 'PC14', 'PC15', 'PD0', 'PD1')
F401_PINS = tuple(f'P{p}{i}' for p in 'ABCDE' for i in range(16)) + ('PH0', 'PH1')


def label(pin):
    return pin.port.split('.')[-1] + str(pin.bit)


class Pads:
    odr_index = 3
    exticr = 0x40010008
    exti = EXTI

    def __init__(self, host, plan):
        self.host = host
        self.implemented = set(plan.pads)
        self.pulls = plan.pulls.copy()
        self.matrix = plan.matrix or {}
        self.keys = set()
        self.external, self.output, self.actual, self.alt = {}, {}, {}, {}
        self.ports = {p: [0x44444444, 0x44444444, 0, 0] for p in 'ABCD'}
        self.pending = []

    def mode(self, pin):
        bit = int(pin[2:])
        return (self.ports[pin[1]][bit//8] >> ((bit%8)*4)) & 15

    def _latch(self, pin):
        return self.ports[pin[1]][self.odr_index] >> int(pin[2:]) & 1

    def _bias(self, pin):
        return self._latch(pin) if self.mode(pin) == 8 else None

    def pad(self, pin, *, read=False):
        driver = self.output.get(pin)
        drive = self.external.get(pin)
        if driver is not None:
            if drive is not None and drive != driver:
                return None
            return driver
        if drive is not None:
            return drive
        if read:
            for device in self.host.devices:
                state = device.drive(pin, self.host.us)
                if state is not None:
                    return state
        if self.mode(pin) == 0:
            return None
        if pin in self.pulls:
            return self.pulls[pin]
        return self._bias(pin)

    def _pin_state(self, pin):
        return dict(odr=self._latch(pin))

    def _changed(self, pin, level):
        prev = self.actual.get(pin)
        if prev == level and pin in self.actual:
            return
        self.actual[pin] = level
        mode = self.mode(pin)
        self.host.log('gpio', pin=pin, level=level, mode=mode, drive=self.external.get(pin),
                      **self._pin_state(pin))
        if prev is not None and level is not None:
            self._edge(pin, level)

    def _edge(self, pin, level):
        bit = int(pin[2:])
        r = self.host.time.r
        mux = r.get(self.exticr + 4*(bit//4), 0) >> (4*(bit % 4)) & 15
        if (ord(pin[1])-65 == mux and r.get(self.exti, 0) & (1 << bit)
                and r.get(self.exti + (8 if level else 12), 0) & (1 << bit)):
            r[self.exti+20] = r.get(self.exti+20, 0) | 1 << bit
            irq = 6+bit if bit < 5 else 23 if bit < 10 else 40
            self.host.log('exti', pin=pin, edge='rising' if level else 'falling', irq=irq)
            self.host.raise_irq(16+irq)

    def _update(self, pin):
        mode = self.mode(pin)
        latch = self._latch(pin)
        value = (self.alt.get(pin) if mode & 8 else latch) if mode & 3 else None
        open_drain = bool(mode & 4 and mode & 3)
        released = open_drain and value == 1
        out = None if released else value
        if out != self.output.get(pin) or pin not in self.output:
            self.output[pin] = out
            if mode & 3:
                for device in self.host.devices:
                    device.edge(pin, value, self.host.us)
        self._changed(pin, self.pad(pin))

    def alternate(self, pin, value):
        self.alt[pin] = value
        self._update(pin)

    def _scan(self):
        if not self.matrix:
            return
        rows = sum(1 << i for i, row in enumerate(self.matrix['rows']) if self.output.get(row) != 0)
        columns = self.matrix['columns']
        contacts = [0] * len(columns)
        for i, names in enumerate(self.matrix['keys']):
            for j, name in enumerate(names):
                if name in self.keys:
                    contacts[j] |= 1 << i
        bits = [1 << j for j in range(len(columns))]
        low = matrix_low_columns(rows, contacts, bits)
        for mask, col in zip(bits, columns):
            self.external[col] = 0 if low & mask else None
            self._changed(col, self.pad(col))

    def action(self, action):
        pin, value = action['pin'], action['drive']
        if 'row' in action:
            self.keys.symmetric_difference_update([action['key']])
            self._scan()
        else:
            self.external[pin] = value
            self._changed(pin, self.pad(pin))
        self.host.log('input', **action, level=self.actual.get(pin), mode=self.mode(pin))

    def read(self, addr):
        port, offset = divmod(addr-BASE, 0x400)
        letter = chr(65+port)
        reg = self.ports[letter]
        if offset in (0, 4, 12):
            return reg[offset//4]
        require(offset == 8, f'不支持的 GPIO 读取 {addr:#x}')
        return self._read_idr(letter, odr=reg[3], crl=reg[0], crh=reg[1])

    def _read_idr(self, letter, **config):
        mask = value = 0
        for i in range(16):
            pin = f'P{letter}{i}'
            if pin not in self.implemented:
                continue
            v = self.pad(pin, read=True)
            if v is not None:
                mask |= 1 << i
                value |= v << i
            self._changed(pin, v)
        self.host.log('idr', port='P'+letter, value=value, known=mask, **config)
        return value

    def write(self, addr, value):
        port, offset = divmod(addr-BASE, 0x400)
        require(self.host.time.r.get(RCC+24, 0) & (4 << port), f'GPIO{chr(port+65)} 未开启时钟')
        letter = chr(65+port)
        reg = self.ports[letter]
        if offset in (0, 4):
            changed = [i for i in range(8) if (value ^ reg[offset//4]) & (15 << (4*i))]
            reg[offset//4] = value
            bits = [i+2*offset for i in changed]
        else:
            old = reg[3]
            if offset == 12:
                reg[3] = value & 65535
            elif offset == 16:
                reg[3] = (old & ~(value >> 16) | value) & 65535
            elif offset == 20:
                reg[3] &= ~value
            else:
                require(False, f'不支持的 GPIO 写入 {addr:#x}')
            bits = [i for i in range(16) if (reg[3] ^ old) & 1 << i]
        if bits:
            self.host.log('port', port='P'+letter, crl=reg[0], crh=reg[1], odr=reg[3])
            for i in bits:
                pin = f'P{letter}{i}'
                if pin in self.implemented:
                    self._update(pin)
            self._scan()
