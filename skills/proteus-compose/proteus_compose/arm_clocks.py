"""F103 RCC, SysTick and TIM2. Integer timebase for the 8/36/72 MHz board clocks."""
from .engine import require

US = 72000
SECOND = US * 1000000
RCC = 0x40021000
SYSTICK = 0xE000E010
TIM = 0x40000000


def tree(cfgr, hse):
    source = (cfgr >> 2) & 3
    require(source < 3, 'RCC 时钟源 SWS 无效')
    pll_in = hse // (2 if cfgr & (1 << 17) else 1) if cfgr & (1 << 16) else 4000000
    pll = pll_in * min(16, 2 + ((cfgr >> 18) & 15))
    sysclk = (8000000, hse, pll)[source]
    require(0 < sysclk <= 72000000, '系统时钟超出 F103 规格')
    ahb = (1,)*8 + (2, 4, 8, 16, 64, 128, 256, 512)
    apb = (1, 1, 1, 1, 2, 4, 8, 16)
    div1, div2 = apb[cfgr >> 8 & 7], apb[cfgr >> 11 & 7]
    hclk = sysclk // ahb[cfgr >> 4 & 15]
    require(SECOND % hclk == 0, '时钟超出整数时间基准')
    return dict(source=('HSI', 'HSE', 'PLL')[source], sysclkHz=sysclk, hclkHz=hclk,
                pclk1Hz=hclk//div1, pclk2Hz=hclk//div2, tim2Hz=hclk//div1*(1 if div1 == 1 else 2))


class Clocks:
    def __init__(self, hse, log, irq, alternate):
        self.hse, self.log, self.irq, self.alternate = hse, log, irq, alternate
        self.r = {RCC: 0x83, RCC+4: 0, 0xE000ED00: 0x411FC231, TIM+44: 65535}
        self.clock = tree(0, hse)
        self.now = self.cycles = self.dwt_origin = 0
        self.tick = self.overflow = self.compare = None
        self.tim_start = self.tick_start = 0
        self.log('clock', cr=self.r[RCC], cfgr=0, **self.clock)

    @property
    def unit(self):
        return SECOND // self.clock['hclkHz']

    def next(self, stop):
        return min(t for t in (self.tick, self.overflow, self.compare, stop) if t is not None)

    def advance(self, deadline):
        while self.now < deadline:
            t = self.next(deadline)
            self.cycles += (t-self.now) // self.unit
            self.now = t
            if t == self.tick:
                self.r[SYSTICK] |= 1 << 16
                self.tick_start = t
                self.tick = t + self.tick_period
                self.log('systick', reload=self.r[SYSTICK+4], hclkHz=self.clock['hclkHz'],
                         divider=1 if self.r[SYSTICK] & 4 else 8)
                if self.r[SYSTICK] & 2:
                    self.irq(15)
            if t == self.compare:
                self.compare = None
                self.alternate('PA1', 0)
            if t == self.overflow:
                self.r[TIM+16] = self.r.get(TIM+16, 0) | 1
                self.log('overflow', timer=2)
                if self.r.get(TIM+12, 0) & 1:
                    self.irq(44)
                self._reload_timer()

    def _systick(self):
        self.tick = None
        ctrl = self.r.get(SYSTICK, 0)
        if ctrl & 1:
            reload = self.r.get(SYSTICK+4, 0)
            require(reload > 0, 'SysTick 重装值为零')
            self.tick_period = (reload+1)*self.unit*(1 if ctrl & 4 else 8)
            self.tick_start = self.now
            self.tick = self.now+self.tick_period

    def _reload_timer(self):
        self.compare = self.overflow = None
        ctrl = self.r.get(TIM, 0)
        if not ctrl & 1:
            return
        require(not ctrl & 0x78 and self.r.get(RCC+28, 0) & 1,
                'TIM2 仅支持 APB1 已使能、向上计数的连续模式')
        psc, arr, ccr = (self.r.get(TIM+off, 0) & 65535 for off in (40, 44, 56))
        self.timer_unit = SECOND // self.clock['tim2Hz'] * (psc+1)
        self.tim_start = self.now
        self.overflow = self.now + self.timer_unit*(arr+1)
        if self.r.get(TIM+32, 0) & 16:
            require(self.r.get(TIM+24, 0) >> 12 & 7 == 6 and not self.r[TIM+32] & 32,
                    '仅支持 TIM2_CH2 PWM1 高有效输出')
            self.alternate('PA1', int(ccr > 0))
            if 0 < ccr <= arr:
                self.compare = self.now + ccr*self.timer_unit

    def _switch(self):
        cfg, cr = self.r[RCC+4], self.r[RCC]
        sw = cfg & 3
        require(sw < 3, '非法 RCC 时钟选择')
        if cr & (1 << (1, 17, 25)[sw]):
            cfg = self.r[RCC+4] = cfg & ~12 | sw << 2
        clock = tree(cfg, self.hse)
        require(not self.overflow or clock['tim2Hz'] == self.clock['tim2Hz'],
                'TIM2 运行中切换时钟尚未校准')
        if clock['hclkHz'] != self.clock['hclkHz'] and self.tick is not None:
            # The current down-counter keeps the number of HCLK ticks remaining.
            left = (self.tick-self.now) // self.unit
            self.clock = clock
            self._systick()
            self.tick = self.now+max(1, left)*self.unit
        self.clock = clock
        self.log('clock', cr=cr, cfgr=cfg, **clock)

    def read(self, a):
        if a == 0xE0001004:
            return (self.cycles - self.dwt_origin) & 0xffffffff if self.r.get(0xE0001000, 0) & 1 else 0
        if a == SYSTICK+8 and self.tick:
            return (self.tick-self.now-1)//(self.unit*(1 if self.r[SYSTICK]&4 else 8))
        if a == TIM+36 and self.overflow:
            return (self.now-self.tim_start)//self.timer_unit
        v = self.r.get(a, 0)
        if a == SYSTICK:
            self.r[a] = v & 7
        return v

    def write(self, a, value):
        old = self.r.get(a, 0)
        self.r[a] = value
        if a == RCC:
            v = value & ~0x2020002
            if v & 1:
                v |= 2
            if v & (1 << 16) and self.hse:
                v |= 1 << 17
            if v & (1 << 24) and v & (1 << (17 if self.r[RCC+4] & 65536 else 1)):
                v |= 1 << 25
            self.r[a] = v
            self._switch()
        elif a == RCC+4:
            self.r[a] = (value & ~12) | (old & 12)
            self._switch()
        elif a == 0xE0001004:
            self.dwt_origin = self.cycles-value
        elif a == SYSTICK:
            self.r[a] = value & 7
            self._systick()
        elif a == SYSTICK+4:
            self.r[a] &= 0xffffff
        elif a == SYSTICK+8:
            self.r[SYSTICK] = self.r.get(SYSTICK, 0) & 7
            self._systick()
        elif a == TIM+16:
            self.r[a] &= old
        elif a == TIM or a == TIM+20 and value & 1:
            if a == TIM+20:
                self.r[TIM+16] = self.r.get(TIM+16, 0) | 1
            self._reload_timer()
            if self.overflow:
                self.log('timer', timer=2, psc=self.r.get(TIM+40, 0), arr=self.r[TIM+44],
                         ccr=self.r.get(TIM+56, 0), tim2Hz=self.clock['tim2Hz'])
