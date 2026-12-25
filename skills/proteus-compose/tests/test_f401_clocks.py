"""Register-level STM32F401 startup and timer tests, independent of Unicorn."""
import unittest

from proteus_compose.arm_f401_clocks import (
    AHB1ENR, APB1ENR, APB2ENR, ARR, CCER, CCMR1, CCR2, CFGR, CIR, CNT, DCKCFGR,
    DIER, EGR, F401Clocks, FLASH, HSEON, PLLCFGR, PLLON, PLLSRC, PSC, PWR, PWREN,
    RCC, SECOND, SR, SYSTICK, TIM, TIMPRE, US, known, tree,
)
from proteus_compose.engine import Incomplete


def pll(m=8, n=336, p=4, q=7, source=PLLSRC):
    return m | n << 6 | (p//2-1) << 16 | source | q << 24


class F401ClockTests(unittest.TestCase):
    def model(self, hse=8000000):
        self.events, self.irqs, self.edges = [], [], []
        m = F401Clocks(hse, lambda kind, **kw: self.events.append(dict(kind=kind, **kw)),
                       self.irqs.append, lambda pin, v: self.edges.append((m.now//US, pin, v)))
        return m

    def locked(self, hse=8000000, vos=0x8000):
        m = self.model(hse)
        m.write(APB1ENR, PWREN)
        m.write(PWR, vos)
        if hse:
            m.write(RCC, m.read(RCC) | HSEON)
        m.write(PLLCFGR, pll(hse//1000000 if hse else 16, source=PLLSRC if hse else 0))
        m.write(RCC, m.read(RCC) | PLLON)
        self.assertTrue(m.read(RCC) & 1 << 25)
        self.assertTrue(m.read(PWR+4) & 1 << 14)
        return m

    def test_reset_hsi_and_direct_hse(self):
        for mhz in range(4, 27):
            with self.subTest(mhz=mhz):
                m = self.model(mhz*1000000)
                self.assertEqual((m.read(RCC), m.read(PLLCFGR), m.read(CFGR)), (0x83, 0x24003010, 0))
                self.assertEqual((m.clock['source'], m.unit*16), ('HSI', US))
                self.assertEqual(m.read(0xE000ED00) >> 4 & 0xFFF, 0xC24)
                m.write(CFGR, 1)
                self.assertEqual(m.read(CFGR), 1)
                m.write(RCC, m.read(RCC) | HSEON)
                self.assertEqual((m.clock['source'], m.unit*mhz, m.read(CFGR)), ('HSE', US, 5))
                m.write(RCC, 0)
                self.assertEqual(m.read(RCC) & 0x30003, 0x30000)

    def test_hal_pll_startup_and_readback(self):
        for hse in (0, 8000000, 25000000):
            with self.subTest(hse=hse):
                m = self.locked(hse)
                m.write(FLASH, 0x702)
                # HAL temporarily divides both APB clocks by 16 across the switch.
                for value in (7 << 10, 0xFC00, 0xFC02, 0xF002, 0x1002):
                    m.write(CFGR, value)
                self.assertEqual(m.read(CFGR), 0x100A)
                self.assertEqual(m.unit*84000000, SECOND)
                self.assertEqual(m.clock, dict(source='PLL', sysclkHz=84000000, hclkHz=84000000,
                                 pclk1Hz=42000000, pclk2Hz=84000000, tim2Hz=84000000, pll48Hz=48000000))
                self.assertEqual(self.events[-1]['pllcfgr'], m.read(PLLCFGR))
                self.assertTrue(m.read(CIR) & (1 << 4))
                m.write(CIR, 0xFF0000)
                self.assertEqual(m.read(CIR), 0)
                with self.assertRaises(Incomplete):
                    m.write(PLLCFGR, pll(8, 288))
                m.write(RCC, 1)
                self.assertTrue(m.read(RCC) & 1 << 25)
                m.write(CFGR, 0)
                m.write(RCC, 0x83)
                self.assertEqual((m.clock['source'], m.read(PWR+4)), ('HSI', 0))

    def test_missing_hse_cannot_forge_ready_or_switch_status(self):
        m = self.model(0)
        m.write(PLLCFGR, pll())
        m.write(RCC, 0x03030083)
        m.write(CFGR, 0x100A)
        self.assertEqual(m.read(RCC) & 0x02020000, 0)
        self.assertEqual((m.clock['source'], m.read(CFGR) & 15), ('HSI', 2))
        self.assertEqual(m.clock['pll48Hz'], 0)

    def test_pll_and_prescalers_use_exact_ratios(self):
        # 8/6 MHz cannot be rounded before multiplying by 252.
        reg = pll(m=6, n=252)
        cfgr = 8 | (5 << 10) | (6 << 13)
        clk = tree(cfgr, 8000000, reg)
        self.assertEqual((clk['pclk1Hz'], clk['pclk2Hz'], clk['tim2Hz']), (21000000, 10500000, 42000000))
        self.assertEqual(tree(cfgr, 8000000, reg, TIMPRE)['tim2Hz'], 84000000)
        self.assertEqual(tree(8 | 8 << 4, 8000000, reg)['tim2Hz'], 42000000)
        for p, hz in ((6, 56000000), (8, 42000000)):
            self.assertEqual(tree(cfgr, 8000000, pll(p=p))['sysclkHz'], hz)
        for bad in (pll(m=0), pll(m=3), pll(m=9), pll(n=168), pll(n=433), pll(m=4),
                    pll(p=2), pll(q=1), pll(q=4), pll(m=7, n=232)):
            with self.subTest(reg=hex(bad)), self.assertRaises(Incomplete):
                tree(cfgr, 8000000, bad)

    def test_invalid_operating_point_does_not_commit_switch(self):
        m = self.locked()
        m.write(FLASH, 1)
        with self.assertRaisesRegex(Incomplete, 'FLASH'):
            m.write(CFGR, 0x1002)
        m.write(FLASH, 2)
        with self.assertRaisesRegex(Incomplete, 'APB1'):
            m.write(CFGR, 2)
        self.assertEqual(m.read(CFGR), 0)
        m.write(CFGR, 0x1002)
        with self.assertRaisesRegex(Incomplete, 'FLASH'):
            m.write(FLASH, 0)
        m = self.locked(vos=0x4000)
        m.write(FLASH, 2)
        with self.assertRaisesRegex(Incomplete, 'Scale 3'):
            m.write(CFGR, 0x1002)

    def test_whitelist_and_clock_gates(self):
        m = self.model()
        for a in (RCC, PLLCFGR, CFGR, AHB1ENR, APB1ENR, APB2ENR, PWR, PWR+4, FLASH, TIM, CCR2):
            self.assertTrue(known(a) and F401Clocks.known(a))
        for a in (RCC+1, RCC+0x18, RCC+0x80, TIM+0x30, TIM+0x50, PWR+8, FLASH+4, 0x40021000):
            with self.subTest(address=hex(a)):
                self.assertFalse(known(a))
                with self.assertRaises(Incomplete):
                    m.write(a, 1)
                with self.assertRaises(Incomplete):
                    m.read(a)
        for a in (TIM, ARR, PWR, PWR+4):
            with self.assertRaisesRegex(Incomplete, 'APB1'):
                m.read(a)
            with self.assertRaisesRegex(Incomplete, 'APB1'):
                m.write(a, 1)
        for a, v in ((RCC, 1 << 26), (CFGR, 3), (DCKCFGR, 1), (RCC+0x70, 1),
                     (AHB1ENR, 0x20), (APB2ENR, 1 << 11)):
            with self.subTest(address=hex(a)), self.assertRaises(Incomplete):
                m.write(a, v)
        for a, v in ((AHB1ENR, 0x9F), (APB1ENR, PWREN | 1), (APB2ENR, 0x4110),
                     (0x40013808, 2), (0x40013C00, 1), (0xE000ED88, 0xF00000)):
            m.write(a, v)
            self.assertEqual(m.read(a), v)

    def test_systick_preserves_remaining_clocks_and_countflag(self):
        m = self.model()
        m.write(SYSTICK+12, 0)
        self.assertEqual(m.read(SYSTICK+12), 10500)
        m.write(SYSTICK+4, 0xFF000000 | 1999)
        m.write(SYSTICK+8, 42)
        m.write(SYSTICK, 3)
        self.assertEqual(m.read(SYSTICK+8), 0)
        m.advance(500*US)
        self.assertEqual(m.read(SYSTICK+8), 1000)
        m.write(RCC, 0x10083)
        m.write(CFGR, 1)
        m.write(SYSTICK+4, 999)
        m.advance(1499*US)
        self.assertFalse(self.irqs)
        m.advance(1500*US)
        self.assertEqual(self.irqs, [15])
        self.assertEqual(self.events[-1]['reload'], 1999)
        self.assertEqual((m.read(SYSTICK), m.read(SYSTICK)), (0x10003, 3))
        m.advance(2500*US)
        self.assertEqual(self.events[-1]['reload'], 999)
        m.write(SYSTICK+8, 0)
        self.assertEqual(m.read(SYSTICK), 3)

    def test_systick_interrupt_mask_and_dwt_preserve_counter_phase(self):
        m = self.model()
        m.write(0xE0001000, 1)
        m.write(0xE0001004, 0xFFFFFFF0)
        m.write(SYSTICK+4, 15999)
        m.write(SYSTICK, 7)
        m.advance(500*US)
        m.write(SYSTICK, 5)
        self.assertEqual(m.read(0xE0001004), 7984)
        m.advance(1000*US)
        self.assertFalse(self.irqs)
        self.assertEqual(m.read(SYSTICK), 0x10005)
        m.advance(1250*US)
        m.write(SYSTICK, 7)
        m.advance(2000*US)
        self.assertEqual(self.irqs, [15])

    def test_firmware_startup_pwm_and_systick(self):
        m = self.locked(25000000)
        for a, v in ((SYSTICK+4, 15999), (SYSTICK, 7), (FLASH, 0x602), (CFGR, 0x1000),
                     (CFGR, 0x1002), (SYSTICK, 0), (APB1ENR, PWREN | 1), (TIM, 0x80),
                     (PSC, 83), (ARR, 999), (CCMR1, 0x6800), (CCR2, 250), (EGR, 1)):
            m.write(a, v)
        self.assertEqual((m.read(EGR), m.read(SR), m.tick), (0, 1, None))
        for a, v in ((SR, 0xFFFFFFFE), (DIER, 1), (CCER, 16), (TIM, 0x81),
                     (SYSTICK+4, 83999), (SYSTICK+8, 0), (SYSTICK, 7)):
            m.write(a, v)
        self.assertEqual(m.next(SECOND), 250*US)
        m.advance(999*US)
        self.assertEqual(m.read(CNT), 999)
        self.assertFalse(self.irqs)
        m.advance(2000*US)
        self.assertEqual(self.irqs, [15, 44, 15, 44])
        self.assertEqual(self.edges, [(0, 'PA1', 1), (250, 'PA1', 0), (1000, 'PA1', 1),
                                      (1250, 'PA1', 0), (2000, 'PA1', 1)])
        self.assertEqual(sum(e['kind'] == 'overflow' for e in self.events), 2)
        self.assertEqual(m.cycles, 168000)
        with self.assertRaisesRegex(Incomplete, 'TIM2'):
            m.write(CFGR, 0x1402)
        with self.assertRaisesRegex(Incomplete, 'TIM2'):
            m.write(APB1ENR, PWREN)

    def test_tim2_width_and_shadow_updates(self):
        m = self.model()
        for a, v in ((APB1ENR, 1), (TIM, 0x84), (PSC, 0x10000), (ARR, 79999), (CCMR1, 0x6800),
                     (CCR2, 72000), (EGR, 1), (CCER, 16), (TIM, 0x81)):
            m.write(a, v)
        self.assertEqual((m.read(PSC), m.read(SR)), (0, 0))  # URS suppresses UIF on UG.
        m.advance(4200*US)
        self.assertEqual(m.read(CNT), 67200)
        m.write(CCR2, 16000)
        m.write(PSC, 1)
        m.write(ARR, 39999)
        m.advance(7100*US)
        self.assertEqual(self.edges, [(0, 'PA1', 1), (4500, 'PA1', 0), (5000, 'PA1', 1), (7000, 'PA1', 0)])
        self.assertEqual(m.next(SECOND), 10000*US)
        self.assertEqual(m.read(SR) & 5, 5)
        m.write(CCER, 0)
        m.write(TIM, 0)
        self.assertIsNone(self.edges[-1][2])
        self.assertEqual(m.next(SECOND), SECOND)

    def test_prescaler_loads_at_update_and_compare_flag_does_not_need_output(self):
        m = self.model()
        for a, v in ((APB1ENR, 1), (PSC, 15), (ARR, 1599), (CCMR1, 0x6000), (CCR2, 400), (TIM, 1)):
            m.write(a, v)
        m.advance(25*US)
        self.assertEqual(m.read(SR), 4)
        self.assertFalse(self.edges)
        m.advance(100*US)
        self.assertEqual(m.read(SR), 5)
        self.assertEqual(m.overflow, 1700*US)
        self.assertEqual([e['psc'] for e in self.events if e['kind'] == 'timer'], [0, 15])

    def test_unmodelled_timer_modes_are_not_accepted(self):
        m = self.model()
        m.write(APB1ENR, 1)
        for a, v in ((TIM, 0x11), (TIM, 0x21), (TIM+8, 7), (CCER, 16), (CCMR1, 0x7000),
                     (CCER, 32), (DIER, 4), (EGR, 2)):
            with self.subTest(register=hex(a), value=v), self.assertRaises(Incomplete):
                m.write(a, v)
        self.assertFalse(self.edges)


if __name__ == '__main__':
    unittest.main()
