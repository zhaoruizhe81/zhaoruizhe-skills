"""Cortex-M3/M4 instruction execution. Replay works without Unicorn."""
from dataclasses import dataclass
import struct
from time import monotonic

from .evidence_io import sha
from .arm_clocks import Clocks, RCC, US, TIM
from .arm_gpio import Pads, BASE, EXTI
from .engine import Incomplete, require

FLASH, SRAM = 0x08000000, 0x20000000
NVIC = 0xE000E100
VTOR = 0xE000ED08
FRAME = struct.Struct('<8I')


@dataclass
class ArmPlan:
    image: dict
    duration_ms: int
    hse: int
    pads: set
    pulls: dict
    actions: list
    matrix: dict | None
    bus: dict
    sensors: dict
    watch: list
    f401: bool = False
    flash_bytes: int = 65536
    ram_bytes: int = 20480


def flash_data(image, size=65536):
    blob = bytearray(b'\xff'*size)
    for address, value in image.items():
        require(FLASH <= address < FLASH+size, 'Flash 越界')
        blob[address-FLASH] = value
    return bytes(blob)


def touches_word(address, size, word):
    return address < word+4 and word < address+size


class ArmEngine:
    capabilities = dict(engine='Unicorn 2.1.4 + prq F103', architecture='cortex-m3', version=1,
                        flashBytes=65536, sramBytes=20480, resolutionUs=1, instructionClocks=1,
                        irq='MSP, serialized', pwm='TIM2_CH2 PWM1', rcc='HSI/HSE/PLL')

    def __init__(self, profile=None):
        self.f401 = profile is not None and profile['architecture'] == 'cortex-m4'
        if self.f401:
            self.capabilities = dict(self.capabilities, architecture='cortex-m4',
                                     engine='Unicorn 2.1.4 + prq F401',
                                     flashBytes=profile['programBytes'], sramBytes=profile['sramBytes'])

    def identify(self, executable=None):
        if executable:
            raise ValueError('--sim 仅用于 8051。STM32 使用当前 Python 环境的 unicorn 2.1.4')
        try:
            import unicorn
        except ImportError as exc:
            raise OSError('执行 STM32 需 python -m pip install unicorn==2.1.4，复判无需安装') from exc
        require(unicorn.__version__ == '2.1.4', '请使用已验证的 unicorn==2.1.4')
        return dict(name='unicorn', version=unicorn.__version__, core='Cortex-M4' if self.f401 else 'Cortex-M3')

    def calibrate(self, out):
        import unicorn as u
        from unicorn import arm_const as a
        cpu = _core(u, a, self.f401)
        cpu.mem_map(FLASH, 4096)
        cpu.mem_write(FLASH, b'\x05\x20\x07\x30')  # MOVS R0,#5; ADDS R0,#7
        cpu.emu_start(FLASH+1, FLASH+4, count=2)
        require(cpu.reg_read(a.UC_ARM_REG_R0) == 12 and cpu.reg_read(a.UC_ARM_REG_PC) == FLASH+4,
                'Thumb 校准失败')
        return {'thumbR0': 12, 'pc': FLASH+4}

    def capture(self, plan: ArmPlan, out, detail, *, observer=None, trace_start=False) -> list[dict]:
        require((plan.f401, plan.flash_bytes, plan.ram_bytes) ==
                (self.f401, self.capabilities['flashBytes'], self.capabilities['sramBytes']), '芯片与引擎配置不符')
        import unicorn as u
        from unicorn import arm_const as a
        machine = Machine(plan, u, a, observer=observer, trace_start=trace_start)
        try:
            return machine.run(detail)
        except (u.UcError, Incomplete) as exc:
            if out is not None:
                from .evidence_io import save
                save(out/'partial.json', machine.events)
            if isinstance(exc, Incomplete):
                raise
            raise Incomplete(f'CPU 异常停机 PC={machine.pc:#010x} {exc}') from exc
        finally:
            detail.update(instructions=machine.instructions, stopPc=machine.pc, endUs=machine.us)


def _core(u, a, f401=False):
    cpu = u.Uc(u.UC_ARCH_ARM, u.UC_MODE_THUMB | u.UC_MODE_MCLASS)
    cpu.ctl_set_cpu_model(a.UC_CPU_ARM_CORTEX_M4 if f401 else a.UC_CPU_ARM_CORTEX_M3)
    return cpu


class Machine:
    def __init__(self, plan, u, a, *, observer=None, trace_start=False):
        self.plan, self.a = plan, a
        self.observer = observer
        self.trace_start = trace_start
        self.uc = _core(u, a, plan.f401)
        self.events, self.devices = [], []
        self.time = None
        if plan.f401:
            from . import arm_f401_clocks as clocks
            from .arm_f401_gpio import F401GPIO
            self.us_unit = clocks.US
            self.time = clocks.F401Clocks(plan.hse, self.log, self.raise_irq, self._alternate)
            self.gpio = F401GPIO(self, plan)
        else:
            self.us_unit = US
            self.time = Clocks(plan.hse, self.log, self.raise_irq, self._alternate)
            self.gpio = Pads(self, plan)
        options = dict(f401=True, gpio=self.gpio) if plan.f401 else {}
        if plan.bus:
            from .arm_bus import Bus
            self.devices.append(Bus(plan.bus, trace=self.log, **options))
        if plan.sensors:
            from .arm_sensors import Sensors
            self.devices.append(Sensors(plan.sensors, **options))
        self.deadline = plan.duration_ms*1000*self.us_unit
        self.pending, self.enabled = set(), set()
        self.current = 0
        self.writes = set()
        self.instructions = self.cursor = 0
        self.regs = [getattr(a, 'UC_ARM_REG_'+name) for name in ('R0','R1','R2','R3','R12','LR','PC','XPSR')]
        self.flash = flash_data(plan.image, plan.flash_bytes)
        for base in (FLASH, 0):
            self.uc.mem_map(base, plan.flash_bytes, u.UC_PROT_READ | u.UC_PROT_EXEC)
            self.uc.mem_write(base, self.flash)
        self.uc.mem_map(SRAM, plan.ram_bytes, u.UC_PROT_READ | u.UC_PROT_WRITE)
        self.uc.hook_add(u.UC_HOOK_MEM_WRITE, self._ram, begin=SRAM, end=SRAM+plan.ram_bytes-1)
        aliases = (0x42470000, 0x420E0000) if plan.f401 else (0x42420000,)
        regions = [(0x40000000, 0x24000 if plan.f401 else 0x23000), (0xe0001000, 4096), (0xe000e000, 4096)]
        for base, size in regions + [(alias,4096) for alias in aliases]:
            self.uc.mem_map(base, size, u.UC_PROT_READ | u.UC_PROT_WRITE)
            self.uc.hook_add(u.UC_HOOK_MEM_READ | u.UC_HOOK_MEM_WRITE, self._mmio,
                             u.UC_MEM_WRITE, begin=base, end=base+size-1)
        self.uc.hook_add(u.UC_HOOK_CODE, self._step)
        self.uc.hook_add(u.UC_HOOK_INTR, self._intr)
        self.wall_limit = monotonic()+40

    @property
    def pc(self):
        return self.uc.reg_read(self.a.UC_ARM_REG_PC)

    @property
    def us(self):
        return self.time.now//self.us_unit if self.time else 0

    def log(self, kind, **data):
        require(len(self.events) < 150000, '事件记录超限，缩短场景')
        self.events.append(dict(atUs=self.us, kind=kind, **data))

    def raise_irq(self, vector):
        if vector == 15 or vector in self.enabled:
            self.pending.add(vector)

    def _alternate(self, pin, level):
        self.gpio.alternate(pin, level)

    def _ram(self, uc, access, address, size, value, user):
        if self.observer is not None:
            self.observer.store(self, address, size, value)
        for p in self.plan.watch:
            if touches_word(address, size, p):
                self.writes.update(range(address, address+size))
                self.log('store', address=address, size=size, value=value & ((1 << (8*size))-1))
                break

    def _mmio(self, uc, access, addr, size, value, write):
        require(size in (1, 2, 4) and not addr % size, f'MMIO 非对齐 {addr:#x}')
        if self.plan.f401:
            if 0x40020000 <= addr < 0x40022000:
                if access == write:
                    self.gpio.write(addr, value, size)
                else:
                    uc.mem_write(addr, self.gpio.read(addr, size).to_bytes(size, 'little'))
                return
            uart = 0x40011000 <= addr < 0x40011400
            peripheral = uart or 0x40012000 <= addr < 0x40012400
            if peripheral:
                require(self.time.r.get(0x40023844,0) & (1 << (4 if uart else 8)),
                        f'访问未启用 APB2 时钟的外设 {addr:#x}')
        else:
            peripheral = 0x40012400 <= addr < 0x40012800 or 0x40013800 <= addr < 0x40013C00
        if peripheral:
            # USART and ADC decode the byte lane themselves, including high halfwords.
            hz = self.time.clock['pclk2Hz']
            for device in self.devices:
                if access == write:
                    if device.write(addr, size, value, self.us, hz):
                        self.log('register', address=addr, value=value, size=size)
                        return
                else:
                    data = device.read(addr, size, self.us, hz)
                    if data is not None:
                        uc.mem_write(addr, data.to_bytes(size, 'little'))
                        return
            raise Incomplete(f'未配置 ADC1/USART1 {addr:#x}')
        if 0x42000000 <= addr < 0x44000000:
            require(size == 4, '位带别名只能按字访问')
            alias, bit = divmod(addr-0x42000000, 128)
            real = 0x40000000 + 4*alias
            self._known(real)
            mask = 1 << (bit//4)
            old = self.time.read(real)
            if access == write:
                self.time.write(real, old | mask if value & 1 else old & ~mask)
                self.log('bitBand', address=addr, target=real, mask=mask, value=value)
            else:
                uc.mem_write(addr, struct.pack('<I', int(bool(old & mask))))
            return
        word, shift = addr & ~3, (addr & 3)*8
        mask = (1 << (size*8))-1
        if access == write:
            v = (value & mask) << shift
            if size < 4 and not self.plan.f401 and BASE <= word < BASE+0x1000:
                if (word - BASE) % 0x400 in (0, 4, 12):
                    v |= self.gpio.read(word) & ~(mask << shift)
            elif size < 4 and not NVIC <= word < NVIC+512 and word != self._exti()+20:
                v |= self.time.r.get(word, 0) & ~(mask << shift)
            self._write(word, v, size)
        else:
            v = self._read(word, size)
            uc.mem_write(addr, ((v >> shift) & mask).to_bytes(size, 'little'))

    def _read(self, a, size):
        if not self.plan.f401 and BASE <= a < BASE+4096:
            return self.gpio.read(a)
        self._known(a)
        return self.time.read(a)

    def _exti(self):
        return 0x40013c00 if self.plan.f401 else EXTI

    def _known(self, a):
        if self.plan.f401:
            from .arm_f401_clocks import known
            if 0x40013800 <= a <= 0x40013820:
                require(self.time.r.get(0x40023844,0) & (1 << 14), 'SYSCFG 时钟未开启')
                require(0x40013808 <= a <= 0x40013814, f'未建模 SYSCFG {a:#x}')
                return
            peripheral = known(a) or a == 0xe000ed88
        else:
            peripheral = (TIM <= a <= TIM+0x50 or RCC <= a <= RCC+0x24 or
                          0x40010000 <= a <= 0x4001001c or a == 0x40022000)
        require(peripheral or self._exti() <= a < self._exti()+24 or 0xe000e010 <= a <= 0xe000e01c
                or NVIC <= a <= 0xe000e43c or 0xe000ed00 <= a <= 0xe000ed24
                or a in (0xe000edfc, 0xe0001000, 0xe0001004), f'未建模 MMIO {a:#010x}')

    def _write(self, a, v, size):
        if not self.plan.f401 and BASE <= a < BASE+4096:
            self.gpio.write(a, v)
            return
        self._known(a)
        if a == 0xe000ed04 and v & (1 << 25):  # ICSR.PENDSTCLR
            self.pending.discard(15)
        if a == self._exti()+20:
            v = self.time.r.get(a, 0) & ~v
        if NVIC <= a < NVIC+0x100:
            n = ((a-NVIC) % 128)*8+16
            vectors = {n+i for i in range(32) if v & 1 << i}
            if a < NVIC+128:
                self.enabled.update(vectors)
                v |= self.time.r.get(a, 0)
            else:
                self.enabled.difference_update(vectors)
        self.log('register', address=a, value=v)
        self.time.write(a, v)

    def _intr(self, uc, number, unused):
        require(self.current and number == 8 and self.pc == 0xfffffff8,
                f'异常停机 vector={number} PC={self.pc:#010x}')
        self.stop = 'return'
        uc.emu_stop()

    def _enter(self):
        vector = min(self.pending, key=lambda v: (v == 15, v))
        self.pending.remove(vector)
        base = self.time.r.get(VTOR, FLASH)
        require(base in (0, FLASH), f'不支持向量表地址 {base:#x}')
        handler, = struct.unpack_from('<I', self.flash, 4*vector)
        require(handler & 1 and handler-1 in self.plan.image, f'异常入口 {vector} 无效 {handler:#x}')
        sp = self.uc.reg_read(self.a.UC_ARM_REG_SP)-32
        require(SRAM <= sp <= SRAM+self.plan.ram_bytes-32, '中断栈超出 SRAM')
        frame = FRAME.pack(*(self.uc.reg_read(r) for r in self.regs))
        self.uc.mem_write(sp, frame)
        # Host mem_write bypasses Unicorn's instruction hooks. Keep MSP stacking distinct.
        if self.observer is not None:
            self.observer.store(self, sp, len(frame), int.from_bytes(frame, 'little'), 'exceptionFrame')
        self.uc.reg_write(self.a.UC_ARM_REG_SP, sp)
        self.uc.reg_write(self.a.UC_ARM_REG_LR, 0xfffffff9)
        self.uc.reg_write(self.a.UC_ARM_REG_IPSR, vector)
        self.uc.reg_write(self.a.UC_ARM_REG_PC, handler)
        self.current = vector
        self.log('irq', vector=vector, handler=handler)

    def _leave(self):
        sp = self.uc.reg_read(self.a.UC_ARM_REG_SP)
        frame = FRAME.unpack(self.uc.mem_read(sp, 32))
        for reg, value in zip(self.regs, frame):
            self.uc.reg_write(reg, value)
        self.uc.reg_write(self.a.UC_ARM_REG_SP, sp+32)
        self.current = 0

    def _stimuli(self):
        while self.cursor < len(self.plan.actions) and self.plan.actions[self.cursor]['requestedUs'] <= self.us:
            self.gpio.action(self.plan.actions[self.cursor])
            self.cursor += 1

    def _step(self, uc, address, size, user):
        if self.observer is not None and self.observer.next_us <= self.us:
            self.observer.sample(self)
        if self.time.now >= self.deadline:
            self.stop = 'done'
        elif not self.current and self.pending and not uc.reg_read(self.a.UC_ARM_REG_PRIMASK):
            self.stop = 'irq'
        else:
            require(address in self.plan.image and address+size-1 in self.plan.image,
                    f'PC 进入未装载代码 {address:#010x}')
            if self.instructions % 16384 == 0:
                require(self.instructions < 5000000 and monotonic() < self.wall_limit, '指令或主机时间预算耗尽，采样提前结束')
            self._stimuli()
            if self.trace_start and self.instructions < 2:
                self.log('fetch', pc=address, data=uc.mem_read(address, size).hex(), tick=self.time.now)
            self.instructions += 1
            self.time.advance(min(self.deadline, self.time.now+self.time.unit))
            if self.flash[address-FLASH:address-FLASH+2] != b'\x30\xbf':
                return
            self.stop = 'sleep'
        uc.emu_stop()

    def run(self, detail):
        blob = bytes(self.uc.mem_read(FLASH, self.plan.flash_bytes))
        require(blob == self.flash, 'Flash 装载回读不一致')
        sp, reset = struct.unpack_from('<II', blob)
        self.uc.reg_write(self.a.UC_ARM_REG_SP, sp)
        self.uc.reg_write(self.a.UC_ARM_REG_PC, reset)
        require(self.pc == reset-1 and self.uc.reg_read(self.a.UC_ARM_REG_SP) == sp, 'CPU 复位寄存器不匹配')
        detail.update(sp=sp, reset=reset, pc=self.pc, flashSha256=sha(blob))
        self.log('reset', **detail)
        for pin in self.plan.pulls:
            self.gpio._update(pin)
        while self.time.now < self.deadline:
            self.stop = None
            self.uc.emu_start(self.pc | 1, 0)
            if self.stop == 'return':
                self._leave()
            elif self.stop == 'irq':
                self._enter()
            elif self.stop == 'sleep':
                self.uc.reg_write(self.a.UC_ARM_REG_PC, self.pc+2)
                while not self.pending and self.time.now < self.deadline:
                    t = self.time.next(self.deadline)
                    if self.cursor < len(self.plan.actions):
                        t = min(t, self.plan.actions[self.cursor]['requestedUs']*self.us_unit)
                    if self.observer is not None:
                        t = min(t, self.observer.next_us*self.us_unit)
                    self.time.advance(max(t, self.time.now))
                    if self.observer is not None and self.observer.next_us <= self.us:
                        self.observer.sample(self)
                    self._stimuli()
            elif self.stop != 'done':
                raise Incomplete(f'CPU 提前停机 PC={self.pc:#x}')
        startup = ('fetch',) if self.trace_start else ('port', 'store', 'irq')
        require(self.instructions > 0 and any(e['kind'] in startup for e in self.events), '缺少固件启动标记')
        if self.observer is not None:
            self.observer.sample(self)
        for p in self.plan.watch:
            value, = struct.unpack('<I', self.uc.mem_read(p, 4))
            self.log('ram', address=p, value=value, written=all(i in self.writes for i in range(p, p+4)))
        for device in self.devices:
            if hasattr(device, 'advance'):
                device.advance(self.us, self.time.clock['pclk2Hz'])
            self.events.extend(device.events)
        self.log('end', instructions=self.instructions, pc=self.pc)
        return sorted(self.events, key=lambda e: e['atUs'])
