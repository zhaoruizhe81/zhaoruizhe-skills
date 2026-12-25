"""STM32F401 GPIO and external pin interrupts (RM0368, sections 7, 8 and 10)."""
from .arm_gpio import Pads
from .engine import require

BASE = 0x40020000
AHB1ENR = 0x40023830
SYSCFG = 0x40013800
EXTI = 0x40013C00

_MODER, _OTYPER, _OSPEEDR, _PUPDR, _IDR, _ODR, _BSRR, _LCKR, _AFRL, _AFRH = range(10)
_WIDTH = {_MODER: 2, _OTYPER: 1, _OSPEEDR: 2, _PUPDR: 2, _ODR: 1, _AFRL: 4, _AFRH: 4}
_LOCK = 1 << 16


class F401GPIO(Pads):
    odr_index = _ODR
    exticr = SYSCFG + 8
    exti = EXTI

    def __init__(self, host, plan):
        super().__init__(host, plan)
        self.ports = {p: [0] * 10 for p in 'ABCDEH'}
        # SWJ pins reset to AF0, with nonzero speed and bias fields.
        self.ports['A'][:4] = [0xA8000000, 0, 0x0C000000, 0x64000000]
        self.ports['B'][:4] = [0x00000280, 0, 0x000000C0, 0x00000100]
        self._lock_stage = dict.fromkeys(self.ports, 0)

    def moder(self, pin):
        return self.ports[pin[1]][_MODER] >> (2 * int(pin[2:])) & 3

    def af(self, pin):
        bit = int(pin[2:])
        return self.ports[pin[1]][_AFRL + bit // 8] >> (4 * (bit % 8)) & 15

    def mode(self, pin):
        # The common driver and input replay use F1 direction bits. Keep the
        # actual F4 MODER/AFR fields in the trace alongside those bits.
        reg, bit = self.ports[pin[1]], int(pin[2:])
        mode = self.moder(pin)
        if mode == 0:
            return 8 if reg[_PUPDR] & (3 << (2 * bit)) else 4
        if mode == 3 or (mode == 2 and (pin != 'PA1' or self.af(pin) != 1)):
            return 0
        return (9 if mode == 2 else 1) | (4 if reg[_OTYPER] & (1 << bit) else 0)

    def _pin_state(self, pin):
        return dict(odr=self._latch(pin), moder=self.moder(pin), af=self.af(pin))

    def _bias(self, pin):
        pull = self.ports[pin[1]][_PUPDR] >> (2 * int(pin[2:])) & 3
        return (None, 1, 0, None)[pull]

    def pad(self, pin, *, read=False):
        # Analog and unmodelled AF pins cannot prove a digital waveform.
        if not self.mode(pin) or (self.moder(pin) == 2 and self.alt.get(pin) is None):
            return None
        return super().pad(pin, read=read)

    def _edge(self, pin, level):
        if not self.host.time.r.get(EXTI + 20, 0) & (1 << int(pin[2:])):
            super()._edge(pin, level)

    def _update(self, pin):
        # Bit-banged buses may release a previously driven pin via MODER.
        if self.moder(pin) == 0 and self.output.get(pin) is not None:
            for device in self.host.devices:
                device.edge(pin, None, self.host.us)
        super()._update(pin)

    def alternate(self, pin, value):
        if pin == 'PA1' and pin in self.implemented:
            super().alternate(pin, value)

    def _access(self, addr, size):
        require(BASE <= addr < BASE + 0x2000 and size in (1, 2, 4) and addr % size == 0,
                f'无效 GPIO 访问 {addr:#x}')
        port, offset = divmod(addr - BASE, 0x400)
        letter, index = chr(65 + port), offset // 4
        require(letter in self.ports and index <= _AFRH, f'未建模 GPIO 寄存器 {addr:#x}')
        require(self.host.time.r.get(AHB1ENR, 0) & (1 << port), f'GPIO{letter} 未开启时钟')
        require(index != _LCKR or size == 4, 'GPIO LCKR 仅支持 32 位访问')
        return letter, index, 8 * (offset % 4), (1 << (8 * size)) - 1

    @staticmethod
    def _config(reg):
        return dict(moder=reg[_MODER], otyper=reg[_OTYPER], ospeedr=reg[_OSPEEDR],
                    pupdr=reg[_PUPDR], odr=reg[_ODR], afrl=reg[_AFRL], afrh=reg[_AFRH])

    def read(self, addr, size=4):
        letter, index, shift, mask = self._access(addr, size)
        reg = self.ports[letter]
        if index == _IDR:
            value = self._read_idr(letter, **self._config(reg))
        else:
            if index == _LCKR:
                if self._lock_stage[letter] == 3:
                    reg[_LCKR] |= _LOCK
                self._lock_stage[letter] = 0
            value = reg[index]
        return value >> shift & mask

    def _lock(self, letter, data):
        reg = self.ports[letter]
        if reg[_LCKR] & _LOCK:
            return
        # LCKK must be written 1, 0, 1 with an unchanged pin mask, then read.
        stage = self._lock_stage[letter]
        pins = data & 0xFFFF
        if stage in (1, 2) and pins == reg[_LCKR] and bool(data & _LOCK) == (stage == 2):
            self._lock_stage[letter] += 1
        else:
            self._lock_stage[letter] = int(bool(data & _LOCK))
        reg[_LCKR] = pins

    def write(self, addr, value, size=4):
        letter, index, shift, mask = self._access(addr, size)
        reg = self.ports[letter]
        value = (value & mask) << shift
        if index == _LCKR:
            self._lock(letter, value)
            return
        require(index != _IDR, f'GPIO{letter} IDR 只读')
        if index == _BSRR:
            # The set bit wins if both halves select the same pin.
            index = _ODR
            data = (reg[_ODR] & ~(value >> 16) | value) & 0xFFFF
        else:
            data = (reg[index] & ~(mask << shift)) | value
            if index in (_OTYPER, _ODR):
                data &= 0xFFFF
        width = _WIDTH[index]
        first = 8 if index == _AFRH else 0
        locked = reg[_LCKR] if reg[_LCKR] & _LOCK and index != _ODR else 0
        changes = reg[index] ^ data
        if not changes:
            return
        pins = []
        for i in range(8 if width == 4 else 16):
            field = ((1 << width) - 1) << (i * width)
            if not changes & field:
                continue
            if locked & (1 << (first + i)):
                data ^= changes & field
                continue
            require(index != _PUPDR or data & field != field, f'P{letter}{i} 上下拉配置保留值')
            pins.append(f'P{letter}{first + i}')
        if pins:
            reg[index] = data
            self.host.log('port', port='P' + letter, **self._config(reg))
            for pin in pins:
                if pin in self.implemented:
                    self._update(pin)
            self._scan()
