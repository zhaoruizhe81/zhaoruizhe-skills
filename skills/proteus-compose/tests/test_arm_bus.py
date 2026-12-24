"""只通过 USART1 地址和 GPIO 边沿驱动总线，不读模型内部状态。"""

import json
import unittest
from pathlib import Path

from proteus_compose.arm_bus import Bus, evaluate, validate_rule


SR, DR, BRR, CR1, CR2 = range(0x40013800, 0x40013814, 4)
HZ = 8_000_000
LAB = Path(__file__).resolve().parents[1] / 'examples/stm32/lab'
SCENE = json.loads((LAB / 'bus.json').read_text(encoding='utf-8'))


class Master:
    def __init__(self, bus, start=0):
        self.bus, self.us = bus, start

    def set(self, pin, value):
        self.us += 2
        self.bus.edge(pin, value, self.us)

    def sample(self, pin):
        return self.bus.drive(pin, self.us)

    def start(self):
        self.set('PB7', 1)
        self.set('PB6', 1)
        self.set('PB7', 0)
        self.set('PB6', 0)

    def stop(self):
        self.set('PB7', 0)
        self.set('PB6', 1)
        self.set('PB7', 1)

    def bit(self, level):
        self.set('PB7', level)
        self.set('PB6', 1)
        value = self.sample('PB7')
        self.set('PB6', 0)
        return value

    def send(self, byte, release=1):
        for i in reversed(range(8)):
            self.bit((byte >> i) & 1)
        return self.bit(release) == 0

    def receive(self, last):
        byte = 0
        for _ in range(8):
            byte = byte * 2 + self.bit(None)
        self.bit(int(last))
        return byte

    def spi(self, mode, data, lsb=False):
        idle = int(mode >= 2)
        self.set('PA4', 1)
        self.set('PA5', idle)
        self.set('PA7', 0)
        self.set('PA4', 0)
        result = []
        for byte in data:
            reply = 0
            for i in range(8) if lsb else reversed(range(8)):
                if mode % 2:
                    self.set('PA5', 1 - idle)
                self.set('PA7', (byte >> i) & 1)
                self.set('PA5', idle if mode % 2 else 1 - idle)
                reply |= (self.sample('PA6') or 0) << i
                if not mode % 2:
                    self.set('PA5', idle)
            result.append(reply)
        self.set('PA4', 1)
        return result


def serial(bus, divider=833, control=0x200c):
    bus.write(BRR, 4, divider, 0, HZ)
    bus.write(CR1, 4, control, 0, HZ)
    return bus


class BusTests(unittest.TestCase):
    def check(self, rule, events, status='pass', kind=None):
        before = json.dumps([rule, events], allow_nan=False)
        result = evaluate(rule, events)
        self.assertEqual(json.dumps([rule, events]), before)
        self.assertEqual(result, json.loads(json.dumps(result, allow_nan=False)))
        self.assertEqual(result['status'], status, result)
        if kind:
            self.assertEqual(result['firstDifference']['kind'], kind, result)
            return result['firstDifference']
        self.assertIsNone(result['firstDifference'])

    def test_scene_response_and_replay(self):
        bus = serial(Bus(SCENE['bus']))
        bus.write(DR, 4, 0x55, 10, HZ)
        bus.write(DR, 4, 1, 15, HZ)
        self.assertEqual(bus.read(SR, 4, 6041, HZ), 0xc0)
        self.assertEqual(bus.read(SR, 4, 6042, HZ), 0xe0)
        reply = bus.read(DR, 4, 6043, HZ)
        self.assertEqual(reply, 0xa5)
        bus.write(DR, 4, reply ^ 255, 6045, HZ)
        m = Master(bus, 7100)
        m.start()
        self.assertTrue(m.send(0xa0))
        self.assertTrue(m.send(0x12))
        m.start()
        self.assertTrue(m.send(0xa1))
        self.assertEqual((m.receive(False), m.receive(True)), (0xbe, 0xef))
        m.stop()
        self.assertEqual(m.spi(0, [0x9f, 0]), [0x36, 0xc3])
        times = [e['atUs'] for e in bus.events]
        self.assertEqual(times[:4], [1052, 2093, 6042, 7087])
        self.assertEqual(times, sorted(times))
        replay = json.loads(json.dumps(bus.events))
        uart, i2c, spi = SCENE['expect'][:3]
        for rule in (uart, i2c, spi):
            self.check(rule, replay)
        self.check(i2c | dict(address=81), replay, 'fail', 'address')
        self.check(i2c | dict(directions='WW'), replay, 'fail', 'directions')
        self.check(i2c | dict(restarts=0), replay, 'fail', 'restarts')
        self.check(i2c | dict(acks=[True] * 5), replay, 'fail', 'acks')
        diff = self.check(i2c | dict(read=[0xbe, 0xee]), replay, 'fail', 'read')
        self.assertEqual(diff['atUs'], replay[4]['byteUs'][4])
        self.check(spi | dict(mode=1), replay, 'fail', 'mode')
        self.check(spi | dict(bitOrder='lsb'), replay, 'fail', 'bitOrder')
        self.check(spi | dict(cs='PB1'), replay, 'fail', 'cs')
        self.check(spi | dict(write=[0x9e, 0]), replay, 'fail', 'write')
        self.check(spi | dict(read=[0x36, 0]), replay, 'fail', 'read')
        self.check(uart | dict(order='TRTT'), replay, 'fail', 'order')
        self.check(uart | dict(baudTolerance=3), replay, 'fail', 'baud')
        self.check(uart | dict(frame='7E1'), replay, 'fail', 'frame')
        self.check(uart | dict(timeoutUs=3949), replay)
        diff = self.check(uart | dict(timeoutUs=3948), replay, 'fail', 'timeoutUs')
        self.assertEqual(diff['atUs'], 6041)
        diff = self.check(uart | dict(tx=[85, 2, 90]), replay, 'fail', 'tx')
        self.assertEqual((diff['byteIndex'], diff['atUs'], diff['actual']), (1, 2093, 1))
        self.assertIsNone(self.check(uart, replay[:3], 'fail', 'tx')['actual'])

    def test_uart_holding_register_completion_and_clock(self):
        bus = Bus({})
        self.assertIsNone(bus.read(0x40012400, 4, 0, HZ))
        self.assertFalse(bus.write(SR + 0x1c, 4, 12, 0, HZ))
        self.assertEqual(bus.read(SR, 4, 0, HZ), 0xc0)
        bus.write(DR, 4, 55, 0, HZ)
        serial(bus, divider=80)
        self.assertEqual(bus.read(BRR, 2, 0, HZ), 80)
        bus.write(DR, 1, 0x12, 1, HZ)
        self.assertEqual(bus.read(SR, 2, 2, HZ), 0x80)
        bus.write(DR, 2, 0x34, 3, HZ)
        self.assertEqual(bus.read(SR, 2, 100, HZ), 0)
        self.assertEqual(bus.events, [])
        self.assertEqual(bus.read(SR, 4, 101, HZ), 0x80)
        self.assertEqual(bus.read(SR, 4, 201, HZ), 0xc0)
        bus.write(DR, 4, 0x56, 202, HZ // 2)
        bus.advance(402, HZ // 2)
        self.assertEqual([e['byte'] for e in bus.events], [0x12, 0x34, 0x56])
        self.assertEqual([e['baud'] for e in bus.events], [100000, 100000, 50000])
        self.assertEqual(bus.events[-1]['atUs'], 402)
        bus.write(DR, 4, 77, 403, HZ)
        bus.write(CR1, 4, 0, 404, HZ)
        bus.advance(600, HZ)
        self.assertEqual(len(bus.events), 3)

    def test_uart_rx_overrun_and_sr_dr_clear(self):
        config = dict(baud=100000, rx=[dict(atUs=1, byte=18), dict(atUs=101, byte=52)])
        bus = serial(Bus(dict(uart=config)), divider=80)
        bus.advance(201, HZ)
        self.assertEqual(bus.read(DR, 1, 201, HZ), 18)
        self.assertEqual(bus.read(SR, 1, 202, HZ), 0xc8)
        bus.read(DR, 4, 203, HZ)
        self.assertEqual(bus.read(SR, 4, 204, HZ), 0xc0)
        diff = self.check(dict(type='uart', rx=[18, 52]), bus.events, 'fail', 'error')
        self.assertEqual(diff['actual'], 'ORE')

    def test_uart_timeout_needs_coverage_for_a_missing_reply(self):
        rule = dict(type='uart', tx=[1, 3], rx=[2], order='TRT', timeoutUs=250)
        bus = serial(Bus({}), divider=80)
        bus.write(DR, 4, 1, 5, HZ)
        bus.advance(500, HZ)
        self.check(rule, [*bus.events, dict(kind='end', atUs=354)], 'untested')
        diff = self.check(rule, [*bus.events, dict(kind='end', atUs=355)], 'fail', 'timeoutUs')
        self.assertEqual((diff['atUs'], diff['missing']), (355, 'rx'))
        self.check(rule, [dict(kind='end', atUs=249)], 'untested')
        diff = self.check(rule, [dict(kind='end', atUs=500)], 'fail', 'timeoutUs')
        self.assertEqual((diff['atUs'], diff['missing']), (250, 'tx'))

    def test_uart_parity_frame_and_baud_faults(self):
        config = dict(baud=100000, frame='8E2', rx=[dict(atUs=2, byte=0xa5, parityError=True)])
        bus = serial(Bus(dict(uart=config)), divider=80, control=0x340c)
        bus.write(CR2, 4, 2 << 12, 0, HZ)
        bus.write(DR, 4, 0x1ff, 1, HZ)
        self.assertEqual(bus.read(SR, 4, 121, HZ), 0xc0)
        self.assertEqual(bus.read(SR, 4, 122, HZ), 0xe1)
        self.assertEqual(bus.read(DR, 4, 123, HZ), 0xa5)
        self.assertEqual(bus.read(SR, 4, 124, HZ), 0xc0)
        self.assertEqual((bus.events[0]['frame'], bus.events[0]['byte']), ('8E2', 255))
        self.assertEqual(self.check(dict(type='uart'), bus.events, 'fail', 'error')['actual'], 'PE')
        for divider, ctrl, error in ((100, 0x200c, 'FE'), (80, 0x2008, 'receiverDisabled')):
            bus = serial(Bus(dict(uart=dict(baud=100000, rx=[dict(atUs=10, byte=9)]))), divider, ctrl)
            bus.advance(110, HZ)
            self.assertEqual(bus.events[0]['error'], error)
            self.assertEqual(bus.read(SR, 4, 110, HZ), 0xe2 if error == 'FE' else 0xc0)

    def test_i2c_oled_release_ack_and_wrong_address(self):
        bus = Bus(dict(i2c=dict(devices={'0x3C': {}})))
        m = Master(bus)
        for command in (0xae, 0xaf):
            m.start()
            for byte in (0x78, 0, command):
                self.assertTrue(m.send(byte, None))
            m.stop()
        self.assertEqual(m.sample('PB7'), 1)
        self.assertEqual(len(bus.events), 2)
        self.check(dict(type='i2c', address=60, index=1, write=[0, 0xaf]), bus.events)
        m.start()
        self.assertFalse(m.send(0x7a))
        m.stop()
        self.check(dict(type='i2c', address=61, acks=[False]), bus.events)
        self.check(dict(type='i2c', address=61), bus.events, 'fail', 'acks')
        m.start()
        m.send(0x78, 0)
        m.stop()
        self.check(dict(type='i2c', address=60, index=2), bus.events, 'fail', 'error')

    def test_i2c_partial_byte_and_missing_stop_are_not_successes(self):
        bus = Bus(dict(i2c=dict(devices={'0x3C': {}})))
        rule = dict(type='i2c', address=60)
        m = Master(bus)
        m.start()
        self.assertTrue(m.send(0x78))
        self.check(rule, bus.events, 'untested')
        m.bit(0)
        m.bit(1)
        m.stop()
        self.assertEqual(self.check(rule, bus.events, 'fail', 'error')['actual'], 'incompleteByte')

    def test_spi_clock_modes_bit_orders_and_select(self):
        for mode in range(4):
            for order in ('msb', 'lsb'):
                with self.subTest(mode=mode, order=order):
                    config = dict(mode=mode, bitOrder=order, read=[0x4b, 0x81])
                    bus = Bus(dict(spi=config))
                    m = Master(bus)
                    self.assertIsNone(m.sample('PA6'))
                    reply = m.spi(mode, [0x96, 0xa1], order == 'lsb')
                    self.assertEqual(reply, [0x4b, 0x81])
                    self.assertIsNone(m.sample('PA6'))
                    self.check(dict(type='spi', write=[0x96, 0xa1], **config), bus.events)
                    self.assertEqual(bus.events[0]['observedPhase'], mode % 2)
        for mode in (1, 2):
            bus = Bus(dict(spi=dict(mode=0)))
            Master(bus).spi(mode, [0x55])
            diff = self.check(dict(type='spi', mode=0), bus.events, 'fail', 'error')
            self.assertEqual(diff['actual'], 'clockPhase' if mode == 1 else 'clockPolarity')
        bus = Bus(dict(spi={}))
        m = Master(bus)
        for pin, level in [('PA4', 0), ('PA7', 1), ('PA5', 1), ('PA4', 1)]:
            m.set(pin, level)
        self.assertEqual(self.check(dict(type='spi'), bus.events, 'fail', 'error')['actual'], 'incompleteSelect')

    def test_missing_samples_and_invalid_devices(self):
        for kind in ('uart', 'spi', 'i2c'):
            self.check(dict(type=kind), [], 'untested')
        self.assertEqual(Bus(SCENE['bus']).pins, {'PA4', 'PA5', 'PA6', 'PA7', 'PA9', 'PA10', 'PB6', 'PB7'})
        for config in (dict(i2c=dict(devices={'0x80': {}})), dict(spi=dict(mode=4)),
                       dict(i2c=dict(devices={}), spi=dict(mosi='PB7')), dict(spi=dict(read=[256])),
                       dict(uart={}, spi=dict(miso='PA10')), dict(spi=dict(sck='PC5')),
                       dict(uart=dict(baud=0)), dict(uart=dict(rx=[dict(atUs=1, byte=1)] * 2))):
            with self.subTest(config=config), self.assertRaises(ValueError):
                Bus(config)

    def test_rule_validation(self):
        for rule in (dict(type='uart', tx=['55']), dict(type='uart', timeoutUs=-1),
                     dict(type='uart', baudTolerance=1), dict(type='uart', order='TX'),
                     dict(type='spi', mode=True), dict(type='spi', bitOrder='reverse'),
                     dict(type='i2c', acks=[1]), dict(type='i2c', address=128),
                     dict(type='i2c', index=-1), dict(type='i2c', directions='read')):
            with self.subTest(rule=rule), self.assertRaisesRegex(ValueError, '/expect/1/'):
                validate_rule(rule, '/expect/1')
            self.check(rule, [], 'fail', 'rule')
