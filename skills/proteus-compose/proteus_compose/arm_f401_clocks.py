"""STM32F401 clocks at 3.3 V (RM0368 Rev 6, sections 3, 5, 6, 10 and 13)."""
from math import lcm

from .arm_clocks import Clocks, SYSTICK, TIM
from .engine import require

# Integral cycles for whole-MHz HSE crystals and common PLL system clocks.
US = lcm(*range(4, 27), 32, 48, 64, 72, 84)
SECOND = US * 1000000
HSI = 16000000
RCC, FLASH, PWR = 0x40023800, 0x40023C00, 0x40007000
PLLCFGR, CFGR, CIR = RCC+4, RCC+8, RCC+12
AHB1ENR, APB1ENR, APB2ENR = RCC+0x30, RCC+0x40, RCC+0x44
BDCR, CSR, DCKCFGR = RCC+0x70, RCC+0x74, RCC+0x8C
PLL_RESET = 0x24003010
PLL_MASK = 0x2F437FFF  # Bit 29 is set in the reset value and reserved in the HAL.
HSEON, PLLON, PLLSRC = 1 << 16, 1 << 24, 1 << 22
TIMPRE = 1 << 24
PWREN = 1 << 28
CR2, SMCR, DIER, SR, EGR, CCMR1 = (TIM+i for i in (4, 8, 12, 16, 20, 24))
CCER, CNT, PSC, ARR, CCR2 = (TIM+i for i in (32, 36, 40, 44, 56))
_TIMER = {TIM, CR2, SMCR, DIER, SR, EGR, CCMR1, CCER, CNT, PSC, ARR, CCR2}
_GATES = {AHB1ENR: 0x9F, APB1ENR: PWREN | 1, APB2ENR: 0x4110}
_REGISTERS = _TIMER | {RCC, PLLCFGR, CFGR, CIR, *_GATES, BDCR, CSR, DCKCFGR,
                       FLASH, PWR, PWR+4, SYSTICK, SYSTICK+4, SYSTICK+8, SYSTICK+12}


def known(address):
    return address in _REGISTERS


def _pll(reg, hse):
    m, n = reg & 63, (reg >> 6) & 511
    p, q = 2 * (1 + ((reg >> 16) & 3)), (reg >> 24) & 15
    hz = hse if reg & PLLSRC else HSI
    require(2 <= m <= 63 and 192 <= n <= 432 and 2 <= q <= 15, 'F401 PLLM/N/Q 超出范围')
    # Test the ratios before division. A fractional VCO input is legal.
    require(m*1000000 <= hz <= m*2000000, 'F401 PLL VCO 输入应为 1..2 MHz')
    vco = hz*n
    require(m*192000000 <= vco <= m*432000000, 'F401 PLL VCO 输出应为 192..432 MHz')
    require(vco <= m*p*84000000, 'F401 PLL 输出超过 84 MHz')
    require(vco <= m*q*75000000, 'F401 PLLQ 输出超过 75 MHz')  # DS9716, table 41
    require(not vco % (m*p), 'F401 PLL 系统时钟不是整数 Hz')
    return vco//(m*p), vco//(m*q) if not vco % (m*q) else vco/(m*q)


def tree(cfgr, hse, pllcfgr=PLL_RESET, dckcfgr=0, *, pll_ready=False):
    source = cfgr >> 2 & 3
    require(source < 3 and (cfgr & 3) < 3 and not cfgr & ~0xFCFF
            and not dckcfgr & ~TIMPRE and not pllcfgr & ~PLL_MASK,
            'F401 RCC 时钟源或分频配置未建模')
    require(type(hse) is int and (not hse or 4000000 <= hse <= 26000000), 'F401 HSE 应为 4..26 MHz 或缺失')
    pll, pll48 = _pll(pllcfgr, hse) if source == 2 or pll_ready else (0, 0)
    sysclk = (HSI, hse, pll)[source]
    ahb = (1,)*8 + (2, 4, 8, 16, 64, 128, 256, 512)
    apb = (1, 1, 1, 1, 2, 4, 8, 16)
    div, div1, div2 = ahb[cfgr >> 4 & 15], apb[cfgr >> 10 & 7], apb[cfgr >> 13 & 7]
    hclk = sysclk//div
    require(hclk and not (sysclk % div or hclk % div1 or hclk % div2 or SECOND % hclk),
            'F401 时钟缺失或超出整数时间基准')
    require(hclk//div1 <= 42000000, 'F401 APB1 超过 42 MHz')
    return dict(source=('HSI', 'HSE', 'PLL')[source], sysclkHz=sysclk, hclkHz=hclk,
                pclk1Hz=hclk//div1, pclk2Hz=hclk//div2, pll48Hz=pll48,
                tim2Hz=min(hclk, hclk//div1 * (4 if dckcfgr & TIMPRE else 2)))


class F401Clocks(Clocks):
    known = staticmethod(known)

    def __init__(self, hse, log, irq, alternate):
        self.hse, self.log, self.irq, self.alternate = hse, log, irq, alternate
        self.r = dict.fromkeys(_REGISTERS, 0)
        self.r.update({RCC: 0x83, PLLCFGR: PLL_RESET, CSR: 0x0E000000, PWR: 0x8000,
                       ARR: 0xFFFFFFFF, 0xE000ED00: 0x410FC241, SYSTICK+12: 10500})
        self.now = self.cycles = self.dwt_origin = 0
        self.tick = self.overflow = self.compare = None
        self.tim_start = self.tick_start = 0
        self.active = (0, self.r[ARR], 0)
        self.clock = tree(0, hse)
        self._report_clock()

    @property
    def unit(self):
        return SECOND // self.clock['hclkHz']

    def _report_clock(self):
        self.log('clock', cr=self.r[RCC], cfgr=self.r[CFGR], pllcfgr=self.r[PLLCFGR],
                 dckcfgr=self.r[DCKCFGR], flashAcr=self.r[FLASH], pwrCr=self.r[PWR], **self.clock)

    @staticmethod
    def _operating_point(hclk, flash, pwr):
        require(hclk <= 30000000 * (1 + (flash & 7)), 'F401 FLASH 等待周期不足 (3.3 V)')
        require(pwr & 0x8000 or hclk <= 60000000, 'F401 PWR Scale 3 超过 60 MHz')

    def _configure(self, address, value):
        old = self.r[RCC]
        cr = value if address == RCC else old
        cfg = value if address == CFGR else self.r[CFGR]
        dck = value if address == DCKCFGR else self.r[DCKCFGR]
        require(not cr & ~0x0307FFFB, 'F401 不支持 CSS、PLLI2S 或保留的 RCC_CR 位')
        current, requested = self.r[CFGR] >> 2 & 3, cfg & 3
        require(requested != 3, '非法 F401 RCC 时钟选择')
        # Hardware locks the live source, including the oscillator feeding SYSCLK via PLL.
        pll_input = HSEON if self.r[PLLCFGR] & PLLSRC else 1
        cr = (cr & 0x010500F9) | (1, HSEON, PLLON | pll_input)[current]
        if cr & 1:
            cr |= 2
        if cr & HSEON and self.hse:
            cr |= HSEON << 1
        if cr & PLLON and cr & (pll_input << 1):
            cr |= PLLON << 1
        if cr & (1 << (1, 17, 25)[requested]):
            current = requested
        cfg = (cfg & ~12) | current << 2
        clock = tree(cfg, self.hse, self.r[PLLCFGR], dck, pll_ready=bool(cr & (PLLON << 1)))
        self._operating_point(clock['hclkHz'], self.r[FLASH], self.r[PWR])
        require(self.overflow is None or clock['tim2Hz'] == self.clock['tim2Hz'],
                'TIM2 运行中切换计数时钟尚未建模')
        if self.tick is not None and clock['hclkHz'] != self.clock['hclkHz']:
            # Keep the residual HCLK count, even for the HCLK/8 SysTick source.
            unit = SECOND // clock['hclkHz']
            self.tick = self.now + max(1, (self.tick-self.now)//self.unit)*unit
            self.tick_period = self.tick_period//self.unit*unit
        self.r[RCC], self.r[CFGR], self.r[DCKCFGR] = cr, cfg, dck
        self.r[PWR+4] = 1 << 14 if cr & (PLLON << 1) else 0
        for ready, flag in ((1, 2), (17, 3), (25, 4)):
            if cr & ~old & (1 << ready):
                self.r[CIR] |= 1 << flag
        self.clock = clock
        self._report_clock()

    def _check(self, a):
        if a in _TIMER:
            require(self.r[APB1ENR] & 1, 'TIM2 未开启 APB1 时钟')
        elif a in (PWR, PWR+4):
            require(self.r[APB1ENR] & PWREN, 'PWR 未开启 APB1 时钟')
        elif not known(a):
            # Machine validates SCS, DWT, SYSCFG and EXTI before delegating storage.
            require(not a % 4 and (0x40013808 <= a <= 0x40013814 or 0x40013C00 <= a <= 0x40013C14
                    or 0xE000E100 <= a < 0xE000F000 or a in (0xE0001000, 0xE0001004)),
                    f'未建模 F401 MMIO {a:#010x}')

    def read(self, a):
        self._check(a)
        if a == SYSTICK+8 and self.tick is not None:
            step = self.unit * (1 if self.r[SYSTICK] & 4 else 8)
            left = (self.tick-self.now+step-1)//step
            return 0 if left == self.tick_period//step else left
        return super().read(a)

    def write(self, a, value):
        self._check(a)
        value &= 0xFFFFFFFF
        if a in _TIMER:
            self._write_timer(a, value)
            return
        if a in (RCC, CFGR, DCKCFGR):
            self._configure(a, value)
            return
        if a == PLLCFGR:
            require(not self.r[RCC] & PLLON and not value & ~PLL_MASK,
                    'F401 PLL 已开启或 PLLCFGR 含保留位')
        elif a == CIR:
            require(not value & ~0xFF00FF, '未建模 RCC 时钟中断')
            value = self.r[CIR] & ~(value >> 16)
        elif a == BDCR:
            require(not value, '未建模 LSE/RTC 时钟')
        elif a == CSR:
            require(not value & 0xFFFFFF, '未建模 LSI 时钟')
            value = 0 if value & (1 << 24) else self.r[CSR]
        elif a in _GATES:
            require(not value & ~_GATES[a], f'未建模 F401 时钟门控 {a:#x}={value:#x}')
            require(a != APB1ENR or value & 1 or self.overflow is None, 'TIM2 运行中关闭时钟')
        elif a == FLASH:
            require(not value & ~0x1F07 and (value & 7) <= 5, '未建模 FLASH_ACR 配置')
            self._operating_point(self.clock['hclkHz'], value, self.r[PWR])
        elif a == PWR:
            require(not value & ~0xC100 and value >> 14 in (1, 2), '未建模 PWR_CR 配置')
            require(not self.r[RCC] & PLLON or not (value ^ self.r[PWR]) & 0xC000,
                    '切换 PWR 电压档位前须关闭 PLL')
        elif a == PWR+4:
            require(not value & ~(1 << 14), '未建模 PWR_CSR 配置')
            return
        elif a == SYSTICK:
            old = self.r[a]
            count = self.read(SYSTICK+8)
            self.r[a] = (old & 0x10000) | (value & 7)
            if (old ^ value) & 5:
                self.r[SYSTICK+8] = count
                self._systick()
                if self.tick is not None and count:
                    self.tick = self.now + count*self.unit*(1 if value & 4 else 8)
            return
        elif a == SYSTICK+8:
            self.r[SYSTICK+8] = 0
            self.r[SYSTICK] &= 7
            self._systick()
            return
        elif a in (SYSTICK+12, 0xE000ED00):
            return  # CALIB and CPUID are read-only.
        else:
            super().write(a, value)
            return
        self.r[a] = value

    def _update(self):
        self.r[SR] |= 1
        if self.r[DIER] & 1:
            self.irq(44)

    def _pwm(self):
        self.compare = None
        if self.overflow is not None:
            _, arr, ccr = self.active
            at = self.tim_start + ccr*self.timer_unit
            if self.r[CCER] & 16:
                self.alternate('PA1', int(at > self.now))
            if at > self.now and ccr <= arr:
                self.compare = at

    def _report_timer(self):
        psc, arr, ccr = self.active
        self.log('timer', timer=2, psc=psc, arr=arr, ccr=ccr, tim2Hz=self.clock['tim2Hz'])

    def _start_timer(self, report=True):
        self.overflow = self.compare = None
        if not self.r[TIM] & 1:
            return
        psc, arr, _ = self.active
        require(arr and self.r[CNT] <= arr, 'TIM2 ARR 为零或计数器超出周期')
        self.timer_unit = SECOND // self.clock['tim2Hz'] * (psc+1)
        self.tim_start = self.now - self.r[CNT]*self.timer_unit
        self.overflow = self.tim_start + (arr+1)*self.timer_unit
        self._pwm()
        if report:
            self._report_timer()

    def _reload_timer(self, *, software=False):
        # PSC is always buffered. ARR and CCR2 may also be preloaded by firmware.
        previous = self.active
        self.active = (self.r[PSC], self.r[ARR], self.r[CCR2])
        self.r[CNT] = 0
        if not software or not self.r[TIM] & 4:
            self._update()
        self._start_timer(report=software or previous != self.active)

    def _write_timer(self, a, v):
        old = self.r[a]
        if a == TIM:
            require(not v & ~0x385 and (v & 0x300) != 0x300, 'TIM2 仅支持向上连续计数')
            if (old ^ v) & 1:
                self.r[CNT] = self.read(CNT)
                self.r[TIM] = v
                self._start_timer()
                return
        elif a in (CR2, SMCR):
            require(not v, 'TIM2 仅支持内部时钟和独立计数')
        elif a == DIER:
            require(not v & ~1, 'TIM2 仅支持更新中断')
            if v & ~old & self.r[SR] & 1:
                self.irq(44)
        elif a == SR:
            v &= old
        elif a == EGR:
            require(not v & ~1, 'TIM2 EGR 仅支持 UG')
            if v:
                self._reload_timer(software=True)
            return
        elif a == CCMR1:
            require(not v & ~0x6C00 and (v >> 12 == 6 or not (v >> 12 or self.r[CCER])),
                    'TIM2_CH2 仅支持 PWM1 输出')
        elif a == CCER:
            require(not v or v == 16 and self.r[CCMR1] >> 12 == 6, 'TIM2_CH2 仅支持 PWM1 高有效')
            if old != v:
                self.r[a] = v
                if not v:
                    self.alternate('PA1', None)
                self._pwm()
            return
        elif a == PSC:
            v &= 0xFFFF
        elif a == CNT:
            require(self.overflow is None, 'TIM2 运行中写 CNT 尚未建模')
        elif a == ARR and not self.r[TIM] & 0x80:
            require(self.overflow is None, 'TIM2 运行中改 ARR 需启用预装载')
            self.active = (self.active[0], v, self.active[2])
        elif a == CCR2 and not self.r[CCMR1] & 0x800:
            self.active = (self.active[0], self.active[1], v)
            if self.overflow is not None and old != v:
                self._pwm()
                self._report_timer()
        self.r[a] = v

    def advance(self, deadline):
        while self.now < deadline:
            t = self.next(deadline)
            self.cycles += (t-self.now)//self.unit
            self.now = t
            if t == self.tick:
                self.r[SYSTICK] |= 1 << 16
                divider = 1 if self.r[SYSTICK] & 4 else 8
                self.log('systick', reload=self.tick_period//(self.unit*divider)-1,
                         hclkHz=self.clock['hclkHz'], divider=divider)
                if self.r[SYSTICK] & 2:
                    self.irq(15)
                self._systick()
            if t == self.compare:
                self.compare = None
                self.r[SR] |= 4
                if self.r[CCER] & 16:
                    self.alternate('PA1', 0)
            if t == self.overflow:
                if self.active[2] == 0 or self.active[2] > self.active[1]:
                    self.r[SR] |= 4
                self.log('overflow', timer=2)
                self._reload_timer()
