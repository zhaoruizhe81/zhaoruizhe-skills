"""Exercise the F401 register paths without Unicorn, including invalid routes."""
from types import SimpleNamespace
import unittest

from proteus_compose import arm_bus, arm_sensors
from proteus_compose.arm_f401_gpio import F401GPIO
from proteus_compose.engine import Incomplete


PA, PB, PC, PD, PE, PH = (0x40020000 + 0x400 * i for i in (0, 1, 2, 3, 4, 7))
AHB1ENR, EXTICR1, EXTI = 0x40023830, 0x40013808, 0x40013C00
USART, ADC, CCR, HZ = 0x40011000, 0x40012000, 0x40012304, 16_000_000
SWSTART = 1 << 30


class Fixture(unittest.TestCase):
    def setUp(self):
        self.events, self.irqs, self.devices = [], [], []
        self.us = 0
        self.time = SimpleNamespace(r={AHB1ENR: 0x9F})
        self.raise_irq = self.irqs.append
        pads = {f'P{p}{n}' for p in 'ABCDE' for n in range(16)} | {'PH0', 'PH1'}
        self.gpio = F401GPIO(self, SimpleNamespace(pads=pads, pulls={}, matrix=None))

    def log(self, kind, **data):
        self.events.append(dict(atUs=self.us, kind=kind, **data))

    def drive(self, pin, level):
        self.us += 1
        self.gpio.action(dict(pin=pin, drive=level))

    def out(self, port, bit, high):
        self.us += 1
        self.gpio.write(port + 0x18, 1 << (bit if high else bit + 16))


class GPIOTests(Fixture):
    def test_reset_clock_holes_and_byte_lanes(self):
        g = self.gpio
        self.assertEqual([g.read(PA + i) for i in (0, 8, 12)], [0xA8000000, 0x0C000000, 0x64000000])
        self.assertEqual([g.read(PB + i) for i in (0, 8, 12)], [0x280, 0xC0, 0x100])
        for port in (PC, PD, PE, PH):
            g.write(port, 1)
            g.write(port + 0x18, 1)
            self.assertEqual(g.read(port + 0x10), 1)
        g.write(PE + 0x14, 0xA5FF, 2)
        g.write(PE + 0x14, 0x3C, 1)
        g.write(PE + 0x1B, 0x80, 1)
        g.write(PE + 0x18, 0x00010001)
        self.assertEqual((g.read(PE + 0x14), g.read(PE + 0x15, 1), g.read(PE + 0x18)), (0x253D, 0x25, 0))
        self.time.r[AHB1ENR] &= ~(1 << 7)
        for addr in (PH, PA + 0x1400, PA + 0x1800, PB + 0x28, PB + 1):
            with self.subTest(addr=addr), self.assertRaises(Incomplete):
                g.write(addr, 3)
            with self.assertRaises(Incomplete):
                g.read(addr)
        with self.assertRaises(Incomplete):
            g.write(PA + 0x10, 0)
        with self.assertRaises(Incomplete):
            g.write(PA + 0x0C, 3)

    def test_preload_open_drain_pull_conflict_and_analog(self):
        g, bit = self.gpio, 1 << 13
        g.write(PC + 0x18, bit)
        self.assertIsNone(g.pad('PC13'))
        g.write(PC + 3, 4, 1)
        self.assertEqual(g.pad('PC13'), 1)
        self.drive('PC13', 0)
        self.assertIsNone(g.pad('PC13'))
        self.assertEqual(g.read(PC + 0x10), 0)
        self.assertFalse(self.events[-1]['known'] & bit)
        g.write(PC + 4, bit)
        self.assertEqual(g.pad('PC13'), 0)
        self.drive('PC13', None)
        self.assertIsNone(g.pad('PC13'))
        g.write(PC + 12, 1 << 26)
        self.assertEqual(g.pad('PC13'), 1)
        g.write(PC + 0x1A, bit, 2)
        self.assertEqual((g.read(PC + 0x14), g.pad('PC13')), (0, 0))
        g.write(PC, 3 << 26)
        self.drive('PC13', 1)
        self.assertEqual(g.read(PC + 0x10), 0)
        self.assertIsNone(g.pad('PC13'))

    def test_config_lock_freezes_selected_fields_only(self):
        g = self.gpio
        g.write(PC, 1 << 26)
        for word in (0x12000, 0x2000, 0x12000):
            g.write(PC + 0x1C, word)
        self.assertEqual(g.read(PC + 0x1C), 0x12000)
        g.write(PC, 1)
        g.write(PC + 8, 0xFFFFFFFF)
        g.write(PC + 0x24, 0xFFFFFFFF)
        g.write(PC + 0x18, 0x2001)
        self.assertEqual(g.read(PC + 8), 0xF3FFFFFF)
        self.assertEqual(g.read(PC + 0x24), 0xFF0FFFFF)
        self.assertEqual(g.read(PC + 0x10), 0x2001)

    def test_exti_mux_trigger_mask_pending_and_input_mode(self):
        g, r = self.gpio, self.time.r
        r[EXTI] = r[EXTI + 12] = 1
        g.write(PA + 12, 1)
        g.write(PB, 1)
        self.drive('PA0', 0)
        self.assertEqual((self.irqs, r[EXTI + 20], self.events[-1]['mode']), ([22], 1, 8))
        g.write(PB + 0x18, 1)
        self.assertEqual(g.pad('PB0'), 1)
        self.drive('PA0', None)
        self.drive('PA0', 0)
        self.assertEqual(self.irqs, [22])
        r[EXTI + 20] = 0  # Machine applies the firmware's write-one-to-clear.
        r[EXTICR1] = 1
        self.drive('PA0', None)
        self.drive('PA0', 0)
        self.assertEqual(self.irqs, [22])
        r[EXTI + 8] = (1 << 7) | (1 << 13)
        r[EXTI] = 1 << 13
        r[EXTICR1 + 12] = 2 << 4
        self.drive('PA7', 0)
        self.drive('PA7', 1)
        self.drive('PC13', 0)
        self.drive('PC13', 1)
        self.assertEqual((self.irqs, self.events[-1]['mode']), ([22, 56], 4))
        r[EXTI] |= 1 << 7
        self.drive('PA7', 0)
        self.drive('PA7', 1)
        self.assertEqual(self.irqs, [22, 56, 39])
        self.assertEqual(r[EXTI + 20], (1 << 13) | (1 << 7))

    def test_only_tim2_ch2_af1_drives_pa1(self):
        g = self.gpio
        g.write(PA + 12, 1 << 2)
        g.write(PA, 2 << 2)
        g.alternate('PA1', 1)
        self.assertIsNone(g.pad('PA1'))
        g.write(PA + 0x20, 1 << 4)
        self.assertEqual(g.pad('PA1'), 1)
        g.alternate('PA1', 0)
        g.write(PA + 0x18, 2)
        self.assertEqual(g.read(PA + 0x10) & 2, 0)
        self.assertEqual(g.read(PA + 0x14), 2)
        g.write(PA + 0x20, 2 << 4)
        g.alternate('PA1', 1)
        self.assertIsNone(g.pad('PA1'))
        self.assertEqual(self.events[-1]['af'], 2)

    def test_matrix_row_is_sampled_through_idr(self):
        g = self.gpio
        g.matrix = dict(rows=['PE15'], columns=['PD2'], keys=[['K']])
        g.write(PD + 12, 1 << 4)
        g.write(PE, 1 << 30)
        g.action(dict(pin='PD2', row='PE15', key='K', drive=None))
        self.assertEqual(g.read(PD + 0x10), 0)
        self.assertEqual(self.events[-1]['known'], 4)
        self.out(PE, 15, 1)
        self.assertEqual(g.read(PD + 0x10), 4)

    def test_pulldown_is_independent_of_odr(self):
        g = self.gpio
        g.write(PA + 12, 2)
        g.write(PA + 0x18, 1)
        self.assertEqual((g.mode('PA0'), g.pad('PA0')), (8, 0))
        self.drive('PA0', 1)
        self.assertEqual(g.read(PA + 0x10) & 1, 1)
        self.drive('PA0', None)
        self.assertEqual(g.pad('PA0'), 0)


class BusTests(Fixture):
    def test_over8_brr_tx_rx_and_frame_completion(self):
        bus = arm_bus.Bus(dict(uart=dict(baud=96000, rx=[dict(atUs=200, byte=0xA5)])), f401=True, gpio=self.gpio)
        self.gpio.write(PA, 10 << 18)
        self.gpio.write(PA + 0x24, 0x770)
        self.assertIsNone(bus.read(0x40013800, 4, 0, HZ))
        self.assertFalse(bus.write(USART + 0x1C, 4, 0, 0, HZ))
        self.assertEqual(bus.read(USART, 4, 0, HZ), 0xC0)
        bus.write(USART + 8, 2, 0x147, 0, HZ)  # 20 * 8 + 7 = 167 PCLK2 cycles
        bus.write(USART + 12, 2, 0xA00C, 0, HZ)
        with self.assertRaises(Incomplete):
            bus.write(USART + 4, 1, 0xFF, 0, HZ)
        bus.write(USART + 4, 2, 0x55, 0, HZ)
        self.assertEqual(bus.read(USART, 4, 104, HZ), 0x80)
        self.assertEqual(bus.read(USART, 4, 105, HZ), 0xC0)
        self.assertEqual(bus.read(USART, 4, 305, HZ), 0xE0)
        self.assertEqual(bus.read(USART + 4, 2, 305, HZ), 0xA5)
        rule = dict(type='uart', order='TR', tx=[0x55], rx=[0xA5], baud=96000, baudTolerance=200)
        self.assertEqual(arm_bus.evaluate(rule, bus.events)['status'], 'pass')

    def test_uart_aborted_mux_does_not_complete_frame(self):
        bus = arm_bus.Bus(dict(uart={}), f401=True, gpio=self.gpio)
        self.gpio.write(PA, 2 << 18)
        self.gpio.write(PA + 0x24, 7 << 4)
        bus.write(USART + 8, 4, 160, 0, HZ)
        bus.write(USART + 12, 4, 0x2008, 0, HZ)
        bus.write(USART + 4, 4, 0x55, 0, HZ)
        self.gpio.write(PA, 0)
        with self.assertRaises(Incomplete):
            bus.advance(100, HZ)
        self.assertEqual(bus.events, [])

    def test_uart_invalid_mux_dma_sync_and_reserved_fraction(self):
        self.gpio.write(PA, 2 << 18)
        for af, brr, cr1, cr2, cr3 in ((6, 160, 0x2008, 0, 0), (7, 160, 0x2008, 0, 128),
                                      (7, 160, 0x2008, 0x800, 0), (7, 0x148, 0xA008, 0, 0)):
            self.gpio.write(PA + 0x24, af << 4)
            bus = arm_bus.Bus(dict(uart={}), f401=True, gpio=self.gpio)
            with self.subTest(af=af, brr=brr, cr2=cr2, cr3=cr3), self.assertRaises(Incomplete):
                for offset, value in ((8, brr), (12, cr1), (16, cr2), (20, cr3), (4, 42)):
                    bus.write(USART + offset, 4, value, 0, HZ)
                bus.advance(1000, HZ)
            self.assertFalse(bus.events)

    def address_i2c(self, open_drain=True):
        g = self.gpio
        bus = arm_bus.Bus(dict(i2c=dict(devices={'0x50': {}}), spi=dict(cs='PC5', read=[0x36])), f401=True, gpio=g)
        self.devices.append(bus)
        g.write(PB + 0x18, 0xC0)
        if open_drain:
            g.write(PB + 4, 0xC0)
        g.write(PB, 5 << 12)
        self.out(PB, 7, 0)
        for i in range(8, -1, -1):
            self.out(PB, 6, 0)
            self.out(PB, 7, (0x141 >> i) & 1)  # Address 0x50, write, release for ACK.
            self.out(PB, 6, 1)
        return bus

    def test_push_pull_contention_cannot_prove_ack(self):
        with self.assertRaisesRegex(Incomplete, 'PB7'):
            self.address_i2c(open_drain=False)
        self.assertEqual(self.devices[0].events, [])

    def test_gpio_driven_i2c_ack_and_spi_reply(self):
        g = self.gpio
        bus = self.address_i2c()
        self.assertEqual(g.read(PB + 0x10) & 0xC0, 0x40)
        for bit, level in ((6, 0), (7, 0), (6, 1), (7, 1)):
            self.out(PB, bit, level)
        self.assertEqual(arm_bus.evaluate(dict(type='i2c', address=0x50, acks=[True]), bus.events)['status'], 'pass')
        self.out(PC, 5, 1)
        g.write(PC, 1 << 10)
        g.write(PA, (1 << 10) | (1 << 14))
        self.out(PC, 5, 0)
        reply = 0
        for i in reversed(range(8)):
            self.out(PA, 7, (0x9F >> i) & 1)
            self.out(PA, 5, 1)
            reply = reply * 2 + (g.read(PA + 0x10) >> 6 & 1)
            self.out(PA, 5, 0)
        self.out(PC, 5, 1)
        self.assertEqual(reply, 0x36)
        rule = dict(type='spi', cs='PC5', write=[0x9F], read=[0x36])
        self.assertEqual(arm_bus.evaluate(rule, bus.events)['status'], 'pass')
        with self.assertRaises(ValueError):
            arm_bus.validate_rule(rule)


def analog(channel=0, mv=1650):
    return dict(adc=dict(channel=channel, vrefMv=3300, steps=[dict(atUs=0, mv=mv)]))


class SensorTests(Fixture):
    def test_software_start_common_clock_smpr1_and_eoc(self):
        cfg = analog(15, 0)
        cfg['adc']['steps'].extend([dict(atUs=33, mv=1650), dict(atUs=34, mv=3300)])
        with self.assertRaises(ValueError):
            arm_sensors.Sensors(cfg)
        model = arm_sensors.Sensors(cfg, f401=True, gpio=self.gpio)
        self.gpio.write(PC, 3 << 10)
        hz = 84_000_000
        for addr in (ADC + 0x50, 0x40012400, CCR - 4, CCR + 4):
            self.assertIsNone(model.read(addr, 4, 0, hz))
            self.assertFalse(model.write(addr, 4, 0, 0, hz))
        with self.assertRaises(Incomplete):
            model.write(CCR + 2, 2, 1, 0, hz)
        model.write(CCR, 4, 1 << 16, 0, hz)
        self.assertEqual(model.read(CCR + 2, 1, 0, hz), 1)
        model.write(ADC + 12, 4, 7 << 15, 0, hz)
        model.write(ADC + 0x34, 4, 15, 0, hz)
        model.write(ADC + 8, 4, 1, 0, hz)
        model.write(ADC + 8, 4, 1, 5, hz)
        self.assertFalse(model.events)
        model.write(ADC + 8, 4, SWSTART | 1, 10, hz)
        self.assertEqual(model.read(ADC + 8, 4, 10, hz), 1)
        self.assertEqual(model.read(ADC, 4, 33, hz), 16)
        self.assertEqual(model.read(ADC, 4, 34, hz), 18)
        self.assertEqual(model.read(ADC + 0x4C, 2, 34, hz), 2048)
        self.assertEqual(model.read(ADC, 4, 34, hz), 16)
        self.assertEqual(model.events[0]['adcHz'], 21_000_000)
        rule = dict(type='adc', bits=12, channel=15, vrefMv=3300,
                    samples=[dict(fromUs=33, untilUs=34, mv=1650, value=2048)])
        self.assertEqual(arm_sensors.evaluate(rule, model.events)['status'], 'pass')

    def test_resolution_alignment_channel8_and_smpr2(self):
        self.gpio.write(PB, 3)
        for res, expected in enumerate((0xFFF0, 0xFFC0, 0xFF00, 0xFC)):
            model = arm_sensors.Sensors(analog(8, 3300), f401=True, gpio=self.gpio)
            model.write(ADC + 4, 4, res << 24, 0, HZ)
            model.write(ADC + 0x34, 4, 8, 0, HZ)
            model.write(ADC + 0x10, 4, 5 << 24, 0, HZ)
            model.write(ADC + 8, 4, 0x801, 0, HZ)
            model.write(ADC + 8, 4, SWSTART | 0x801, 5, HZ)
            with self.subTest(res=res):
                self.assertEqual(model.read(ADC + 0x4C, 4, 25, HZ), expected)
                self.assertEqual(model.events[-1]['sampleUs'], 19)
                self.assertEqual(model.events[-1]['bits'], 12 - 2 * res)

    def test_adc_invalid_modes_and_unwired_input_leave_no_success(self):
        for offset, value in ((4, 1 << 8), (8, 3), (8, 0x101), (8, 1 << 22), (8, 1 << 28),
                              (0x2C, 1 << 20), (0x34, 16), (0x34, 1), (0x304, 1)):
            model = arm_sensors.Sensors(analog(), f401=True)
            with self.subTest(offset=offset, value=value), self.assertRaises(Incomplete):
                model.write(ADC + offset, 4, value, 0, HZ)
                model.write(ADC + 8, 4, 1, 0, HZ)
                model.write(ADC + 8, 4, 1 | SWSTART, 5, HZ)
            self.assertFalse(model.events)
        for gpio, hz in ((self.gpio, HZ), (None, 84_000_000)):
            model = arm_sensors.Sensors(analog(), f401=True, gpio=gpio)
            model.write(ADC + 8, 4, 1, 0, hz)
            with self.assertRaises(Incomplete):
                model.write(ADC + 8, 4, 1 | SWSTART, 5, hz)

    def test_one_wire_and_dht_input_release(self):
        config = dict(ds18b20=dict(pin='PE0', temperatureC=20), dht11=dict(pin='PE1', temperatureC=20, humidityPct=50))
        model = arm_sensors.Sensors(config, f401=True, gpio=self.gpio)
        self.devices.append(model)
        self.gpio.write(PE, 5)
        self.us = 480
        self.gpio.write(PE, 4)
        self.us += 50
        self.assertEqual(self.gpio.read(PE + 16) & 1, 0)
        self.us = 19_000
        self.gpio.write(PE, 0)
        self.us += 50
        self.assertEqual(self.gpio.read(PE + 16) & 3, 1)
        self.assertEqual([e['op'] for e in model.events], ['reset', 'presence', 'start', 'edge'])
