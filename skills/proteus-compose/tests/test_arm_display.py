"""手写 I²C 写事务和 E 脉冲，独立核对显示场景的点阵与两行文本。"""

import json
import unittest
from pathlib import Path

from proteus_compose.arm_bus import Bus
from proteus_compose.arm_display import evaluate, validate_rule


SAMPLE = Path(__file__).resolve().parents[1] / 'examples/stm32/lab/displays.json'
SCENARIO = json.loads(SAMPLE.read_text(encoding='utf-8'))
RULES = {r['type']: r for r in SCENARIO['expect']}
OLED, LCD = RULES['ssd1306'], RULES['lcd1602']


def write(at, *data):
    return dict(kind='i2c', atUs=at, address=0x3C, write=list(data), read=[])


def arrow():
    return [write(100, 0, 0xAE, 0xA8, 63, 0xDA, 0x12, 0x8D, 0x14, 0x20, 2,
                  0xA0, 0xC0, 0xA4, 0xA6, 0xB2, 12, 0x13),
            write(200, 0x40, 128, 64, 32, 16, 9, 5, 3, 15), write(300, 0, 0xAF)]


def gpio(at, pin, level):
    return dict(kind='gpio', atUs=at, pin=pin, level=level)


def strobes():
    # 每条记录是 E 上升沿的时间、RS、D7..4 值。先发 4 个单脉冲，再发双脉冲。
    pulses = [(41000, 0, 3), (46000, 0, 3), (46120, 0, 3), (46200, 0, 2)]
    for at, byte in [(46300, 0x28), (46400, 8), (46500, 1), (48500, 6), (48600, 12)]:
        pulses.extend([(at, 0, byte >> 4), (at + 8, 0, byte & 15)])
    for at, address, text in [(48700, 0x80, b'STM32F103'), (49700, 0xC0, b'LCD 4-bit')]:
        pulses.extend([(at, 0, address >> 4), (at + 8, 0, address & 15)])
        for byte in text:
            at += 100
            pulses.extend([(at, 1, byte >> 4), (at + 8, 1, byte & 15)])
    return pulses


def trace(pulses):
    events = [gpio(0, 'PA1', 0)]
    levels = {}
    for at, rs, nibble in pulses:
        for i, pin in enumerate(('PA2', 'PA3', 'PA4', 'PA5', 'PA0')):
            bit = rs if i == 4 else (nibble >> i) & 1
            if levels.get(pin) != bit:
                events.append(gpio(at - 2, pin, bit))
                levels[pin] = bit
        events.extend([gpio(at, 'PA1', 1), gpio(at + 2, 'PA1', 0)])
    return events


class DisplayTests(unittest.TestCase):
    def check(self, rule, events, status='pass', kind=None):
        report = evaluate(rule, events)
        self.assertEqual(report['status'], status, report)
        self.assertEqual(json.loads(json.dumps(report, allow_nan=False)), report)
        if status == 'fail':
            diff = report['firstDifference']
            self.assertEqual(diff['kind'], kind, report)
            self.assertTrue({'atUs', 'expected', 'actual'} <= diff.keys())
            return diff
        self.assertIsNone(report['firstDifference'])
        if status == 'untested':
            self.assertTrue(report['reason'])
        return report['actual']

    def test_shared_trace_and_json_replay(self):
        events = arrow() + trace(strobes())[1:]
        raw = json.dumps([RULES, events])
        oled = self.check(OLED, events)
        self.assertEqual((oled['page'], oled['column'], oled['writes']), (2, 60, 8))
        self.assertEqual(oled['pixels'], [[60, 23], [61, 22], [62, 21], [63, 20],
                                          [64, 16], [64, 19], [65, 16], [65, 18],
                                          [66, 16], [66, 17], [67, 16], [67, 17], [67, 18], [67, 19]])
        lcd = self.check(LCD, events)
        self.assertEqual(lcd['lines'], ['STM32F103', 'LCD 4-bit'])
        self.assertEqual(lcd['commands'], [0x28, 8, 1, 6, 12, 0x80, 0xC0])
        self.assertEqual((lcd['cursor'], lcd['pulses']), (0x49, 54))
        self.assertEqual(lcd['bootWaitUs'], [41000, 4998, 118, 78])
        self.assertEqual(lcd['minEnableHighUs'], 2)
        self.assertEqual(lcd['minClearHomeWaitUs'], 1990)
        self.assertEqual(lcd['minInstructionWaitUs'], 90)
        self.assertEqual(json.dumps([RULES, events]), raw)
        rules, replay = json.loads(raw)
        self.assertEqual(self.check(rules['ssd1306'], replay), oled)
        self.assertEqual(self.check(rules['lcd1602'], replay), lcd)

    def test_wrong_page_low_column_and_high_column(self):
        for index, code, pos in [(-3, 0xB3, [3, 60]), (-2, 13, [2, 61]), (-1, 0x12, [2, 44])]:
            with self.subTest(code=code):
                events = arrow()
                events[0]['write'][index] = code
                diff = self.check(OLED, events, 'fail', 'pageColumn')
                self.assertEqual((diff['atUs'], diff['expected'], diff['actual']), (200, [2, 60], pos))

    def test_open_drain_bus_and_byte_timestamp(self):
        bus = Bus(SCENARIO['bus'])
        us = 0

        def edge(pin, level):
            nonlocal us
            bus.edge(pin, level, us)
            us += 5

        for transaction in arrow():
            edge('PB7', 0)
            edge('PB6', 0)
            for byte in [0x78, *transaction['write']]:
                for i in range(7, -1, -1):
                    edge('PB7', byte >> i & 1)
                    edge('PB6', 1)
                    edge('PB6', 0)
                edge('PB7', 1)
                edge('PB6', 1)
                self.assertEqual(bus.drive('PB7', us), 0)
                edge('PB6', 0)
            edge('PB7', 0)
            edge('PB6', 1)
            edge('PB7', 1)
        self.assertEqual([len(e['acks']) for e in bus.events], [18, 10, 3])
        self.check(OLED, bus.events)
        event = bus.events[1]
        for x in range(8):
            for y in range(8):
                data = event['write'].copy()
                data[x + 1] ^= 1 << y
                stream = [bus.events[0], dict(event, write=data), bus.events[2]]
                diff = self.check(OLED, stream, 'fail', 'pixel')
                self.assertEqual((diff['atUs'], diff['column'], diff['y']),
                                 (event['byteUs'][x + 2], 60 + x, 16 + y))

    def test_pixel_location_and_missing_column_even_when_expected_blank(self):
        events = arrow()
        events[1]['write'][5] ^= 4
        diff = self.check(OLED, events, 'fail', 'pixel')
        self.assertEqual(diff, dict(atUs=200, kind='pixel', page=2, column=64, y=18, expected=0, actual=1))
        blank = dict(OLED, bitmap=[row + '.' for row in OLED['bitmap']])
        diff = self.check(blank, arrow(), 'fail', 'pixel')
        self.assertEqual((diff['column'], diff['actual']), (68, None))

    def test_control_byte_chaining_split_commands_and_overwrite(self):
        events = arrow()
        events.insert(0, dict(write(1, 0), address=0x44))
        payload = events[1]['write']
        events[1:2] = [write(100, *payload[:7]), write(150, 0, *payload[7:])]
        events += [write(350, 0x80, 0x0C, 0x80, 0x13, 0x40, 0),
                   write(400, 0x80, 0x0C, 0x40, 128)]
        self.assertEqual(self.check(OLED, events)['writes'], 10)
        diff = self.check(OLED, events[:-1], 'fail', 'pixel')
        self.assertEqual((diff['atUs'], diff['column'], diff['y']), (350, 60, 23))

    def test_bad_initialization_control_direction_ack_and_address(self):
        for patch, kind in [(dict(read=[1]), 'direction'), (dict(acks=[True, False]), 'ack'),
                            (dict(stop=False), 'stop'), (dict(error='sdaNotReleased'), 'i2c'),
                            (dict(write=[1, 0xAF]), 'control'), (dict(write=[0x80, 0xAE]), 'controlPayload'),
                            (dict(write=[0, 0xAE, 0x20, 0]), 'initParameter'),
                            (dict(write=[0, 0xAE, 0x8D, 0x10]), 'initParameter'),
                            (dict(write=[0, 0xAE, 0xAF]), 'init'), (dict(write=[0, 0xAE, 0xA7]), 'command')]:
            with self.subTest(patch=patch):
                events = arrow()
                events[0].update(patch)
                self.check(OLED, events, 'fail', kind)
        self.check(OLED, arrow()[:2], 'fail', 'displayOn')
        self.check(OLED, [dict(write(20, 0), address=61)], 'fail', 'i2cAddress')

    def test_lcd_wrong_initialization_and_swapped_nibbles(self):
        pulses = strobes()
        pulses[3] = (46200, 0, 3)
        self.check(LCD, trace(pulses), 'fail', 'initNibble')
        for index, kind in [(4, 'initCommand'), (16, 'character')]:
            pulses = strobes()
            t, rs, hi = pulses[index]
            u, _, lo = pulses[index + 1]
            pulses[index:index + 2] = [(t, rs, lo), (u, rs, hi)]
            diff = self.check(LCD, trace(pulses), 'fail', kind)
            self.assertEqual(diff['atUs'], u + 2)
            if kind == 'character':
                self.assertEqual((diff['address'], diff['expected'], diff['actual']), (0, 'S', '5'))

    def test_lcd_missing_enable_and_wrong_rs(self):
        # 只删除 E 脉冲，仍保留该半字节的所有 RS 和数据线变化。
        events = trace(strobes())
        for t, _, _ in strobes():
            omit = [e for e in events if e['pin'] != 'PA1' or e['atUs'] not in (t, t + 2)]
            report = evaluate(LCD, omit)
            self.assertEqual(report['status'], 'fail', (t, report))
            if t in (48808, 50608):
                self.assertEqual(report['firstDifference']['kind'], 'waitUs' if t == 48808 else 'nibble')
        self.check(LCD, events[:-1], 'fail', 'enable')
        events.insert(-2, gpio(50607, 'PA0', 0))
        self.check(LCD, events, 'fail', 'rs')

    def test_lcd_command_waits_and_enable_width(self):
        for index, minimum in [(0, 40001), (1, 4101), (2, 101), (6, 37), (10, 1520)]:
            with self.subTest(index=index):
                pulses = strobes()
                t, rs, nibble = pulses[index]
                prev = pulses[index - 1][0] + 2 if index else 0
                pulses[index] = prev + minimum, rs, nibble
                self.check(LCD, trace(pulses))
                pulses[index] = prev + minimum - 1, rs, nibble
                diff = self.check(LCD, trace(pulses), 'fail', 'waitUs')
                self.assertEqual((diff['pulse'], diff['expected'], diff['actual']), (index, minimum, minimum - 1))
        events = trace(strobes())
        events[-1]['atUs'] = events[-2]['atUs']
        self.check(LCD, events, 'fail', 'enableHighUs')

    def test_lcd_cursor_display_off_and_clear(self):
        pulses = strobes()
        pulses[35] = (49708, 0, 1)  # DDRAM 0x41，第二行偏移一格
        diff = self.check(LCD, trace(pulses), 'fail', 'character')
        self.assertEqual((diff['row'], diff['column'], diff['address']), (1, 0, 0x40))
        pulses = strobes() + [(50700, 0, 0), (50708, 0, 8)]
        self.check(LCD, trace(pulses), 'fail', 'displayOn')
        pulses[-1] = (50708, 0, 1)
        self.assertEqual(self.check(dict(LCD, lines=['', '']), trace(pulses))['cursor'], 0)

    def test_incomplete_or_unknown_samples_are_untested(self):
        for rule in (OLED, LCD):
            self.check(rule, [], 'untested')
        self.check(OLED, [write(10, 0, None)], 'untested')
        self.check(OLED, [dict(write(10, 0), acks=[True])], 'untested')
        for pin in ('PA0', 'PA1', 'PA4'):
            events = trace(strobes())
            events.insert(-1, gpio(50609, pin, None))
            self.check(LCD, events, 'untested')

    def test_invalid_rule_cannot_pass_vacuously(self):
        for rule in [dict(OLED, page=True), dict(OLED, column=125), dict(OLED, bitmap=[''] * 8),
                     dict(OLED, bitmap=['..'] * 7 + ['.#.']), dict(LCD, rs='PA1'),
                     dict(LCD, rs='PC11'), dict(LCD, data='PA3'), dict(LCD, lines=['A' * 17, '']),
                     dict(LCD, lines=['']), dict(LCD, mode='8bit')]:
            with self.subTest(rule=rule):
                with self.assertRaisesRegex(ValueError, '/expect/0'):
                    validate_rule(rule, '/expect/0')
                self.check(rule, [], 'fail', 'rule')
