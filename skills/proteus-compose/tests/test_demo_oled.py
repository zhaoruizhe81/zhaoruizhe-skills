import json
import re
import unittest

from proteus_compose.digital_wave import read_vcd, to_vcd
from scripts.demo_oled import batch, compare, review


MS = 10**9
INIT = bytes.fromhex('78 00 ae d5 80 a8 3f d3 00 40 8d 14 20 02 a1 c8 da 12 81 7f d9 f1 db 40 a4 a6 2e af')
INITIAL = ['M+00000 S+00001', 'E+00001 ALARM', 'GRIP CO F00', 'PRESS K1 MASTER']
MOVED = ['M-00001 S-00002', 'E-00001', 'GRIP CC F00', 'RUNNING']
FONT = dict(zip(' 0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ+-', map(bytes.fromhex, '''
    0000000000 3e5149453e 00427f4000 4261514946 2141454b31 1814127f10
    2745454539 3c4a494930 0171090503 3649494936 064949291e
    7e1111117e 7f49494936 3e41414122 7f4141221c 7f49494941 7f09090901
    3e4149497a 7f0808087f 00417f4100 2040413f01 7f08142241 7f40404040
    7f020c027f 7f0408107f 3e4141413e 7f09090906 3e4151215e 7f09192946
    4649494931 01017f0101 3f4040403f 1f2040201f 3f4038403f 6314081463
    0708700807 6151494543 08083e0808 0808080808
'''.split()), strict=True))


def glyphs(text):
    return b''.join(FONT[c] + b'\0' for c in text)


class Trace:
    def __init__(self):
        self.signals = {name: [[0, '1']] for name in ('SDA', 'SCL', 'CONSOLE1')}
        self.t = 41 * MS

    def edge(self, pin, bit):
        self.t += 10**6
        if self.signals[pin][-1][1] != bit:
            self.signals[pin].append([self.t, bit])

    def send(self, data, nack=-1, stop=True):
        self.edge('SDA', '0')
        self.edge('SCL', '0')
        for i, byte in enumerate(data):
            for bit in f'{byte:08b}{int(i == nack)}':
                self.edge('SDA', bit)
                self.edge('SCL', '1')
                self.edge('SCL', '0')
        if stop:
            self.edge('SDA', '0')
            self.edge('SCL', '1')
            self.edge('SDA', '1')

    def write(self, page, first, pixels, **kwargs):
        x = first * 6
        self.send(bytes([0x78, 0, 0xb0 + page, x & 15, 0x10 + (x >> 4)]))
        self.send(b'\x78\x40' + pixels, **kwargs)

    def partial(self, lines):
        self.send(INIT)
        for i, line in enumerate(lines):
            for part in re.finditer(r'\S+', line):
                self.write(i * 2, part.start(), glyphs(part[0]))

    def uart(self, ms, text):
        rows = self.signals['CONSOLE1']
        t = ms * MS
        for c in text:
            for bit in '0' + f'{ord(c):08b}'[::-1] + '1':
                if bit != rows[-1][1]:
                    rows.append([t, bit])
                t += 10**12 // 9600


class DemoOledTest(unittest.TestCase):
    def test_dynamic_vcd_and_uart(self):
        t = Trace()
        t.uart(1, 'MASTER READY UART\r\n@PC 08000100\r\n')
        t.uart(40, '|'.join(INITIAL) + '\r\n')
        t.partial(INITIAL)
        first = t.t
        t.uart(240, '|'.join(MOVED) + '|G#+00001\r\n')
        t.t = 244 * MS
        for row, col, text in ((0, 1, '-'), (0, 6, '1'), (0, 9, '-'), (0, 14, '2'),
                               (1, 1, '-'), (1, 8, '     '), (2, 6, 'C'), (3, 0, 'RUNNING        ')):
            t.write(2 * row, col, glyphs(text))
        t.uart(440, '|'.join(MOVED) + '|G#+00001\r\n')
        signals, _, _ = read_vcd(to_vcd(t.signals, 0, 600 * MS))
        r = review(signals)
        self.assertEqual(r['errors'], [])
        self.assertEqual(r['firstCompletePs'], first)
        self.assertEqual(r['firstMatchedPs'], first)
        self.assertEqual(r['firstLines'], INITIAL)
        self.assertEqual(r['lastLines'], MOVED)
        self.assertEqual(r['matched'], 3)
        self.assertEqual([s['field'] for s in r['signChanges']], ['master', 'slave', 'error'])
        self.assertEqual([c['row'] for c in r['tailClears']], [1, 3])
        a, b, held = r['snapshots']
        self.assertEqual(a['grip'], 'CO')
        self.assertLess(a['matchPs'], a['endPs'])
        self.assertEqual((b['master'], b['slave'], b['error'], b['grip']), (-1, -2, -1, 'CC'))
        self.assertEqual(b['marker'], 'G#+00001')
        self.assertEqual(b['matchPs'], t.t)
        self.assertEqual(b['lagPs'], t.t - 240 * MS)
        self.assertEqual(held['lagPs'], 0)
        self.assertEqual(json.loads(json.dumps(r)), r)

    def test_full_screen_and_negative_controls(self):
        full, partial, nack = Trace(), Trace(), Trace()
        full.send(INIT)
        for page in range(8):
            line = '' if page % 2 else INITIAL[page // 2]
            full.write(page, 0, glyphs(line).ljust(128, b'\0'))
            if page == 6:
                complete = full.t
        partial.partial(INITIAL)
        nack.send(b'\x78', nack=0)
        cases = batch(dict(full=full.signals, partial=partial.signals, nack=nack.signals, quiet={}))
        f = cases['full']
        self.assertEqual(f['firstCompletePs'], complete)
        self.assertEqual(f['firstFullScreenPs'], full.t)
        self.assertEqual(f['fullScreens'], 1)
        self.assertEqual(f['bytes'], len(INIT) + 8 * (5 + 130))
        self.assertEqual(f['ack'], f['bytes'])
        self.assertEqual(f['errors'], [])
        self.assertLess(compare(f, cases['partial'])['delta']['bytes'], 0)
        self.assertIsNone(compare(f, cases['nack'])['delta']['firstCompletePs'])
        self.assertEqual(cases['nack']['nack'], 1)
        self.assertEqual(cases['nack']['ack'], 0)
        self.assertIn('NACK', cases['nack']['errors'][0])
        self.assertEqual(cases['quiet']['transactions'], [])
        self.assertIsNone(cases['quiet']['firstCompletePs'])

    def test_incomplete_failed_or_corrupt_last_write_never_commits(self):
        for failure, options in (('truncated', {'stop': False}), ('nack', {'nack': 7}), ('corrupt', {})):
            with self.subTest(failure=failure):
                t = Trace()
                t.partial(INITIAL)
                before = t.t
                pixels = glyphs('-')
                if failure == 'corrupt':
                    pixels = pixels[:-1] + b'\x01'
                t.write(0, 1, pixels, **options)
                result = review(t.signals)
                self.assertEqual(result['firstCompletePs'], before)
                self.assertEqual(result['lastLines'], INITIAL)
                self.assertEqual(result['signChanges'], [])
                last = result['transactions'][-1]
                self.assertEqual(last['endPs'], t.t)
                self.assertEqual(last['bytes'], 8)
                self.assertTrue(last['errors'])
                self.assertEqual(last['stop'], options.get('stop', True))
                if failure == 'truncated':
                    self.assertEqual(result['tail']['stage'], 'data')

    def test_retry_after_nack_and_pending_location(self):
        t = Trace()
        t.send(b'\x78', nack=0)
        t.uart(40, '|'.join(INITIAL) + '\r\n')
        t.uart(540, '|'.join(INITIAL) + '\r\n')
        t.t = 541 * MS
        t.partial(INITIAL)
        complete = t.t
        t.send(b'\x78\x00\xb4\x04\x12')
        r = review(t.signals)
        self.assertEqual(r['nack'], 1)
        self.assertEqual(r['firstCompletePs'], complete)
        self.assertEqual([s['matchPs'] for s in r['snapshots']], [None, complete])
        self.assertEqual(r['tail'], dict(stage='awaitData', page=4, x=36, endPs=t.t))

    def test_console_alone_is_not_a_display(self):
        t = Trace()
        t.uart(40, '|'.join(INITIAL) + '\r\n')
        r = review({'CONSOLE1': t.signals['CONSOLE1']})
        self.assertEqual(r['bytes'], 0)
        self.assertIsNone(r['firstCompletePs'])
        self.assertIsNone(r['snapshots'][0]['oledLines'])
        self.assertEqual(r['matched'], 0)

    def test_stale_tail_and_late_match(self):
        t = Trace()
        short = [*INITIAL[:3], 'WAIT']
        t.partial(INITIAL)
        t.uart(40, '|'.join(short) + '\r\n')
        t.write(6, 0, glyphs('WAIT'))
        t.uart(240, '|'.join(short) + '\r\n')
        t.t = 255 * MS
        t.write(6, 4, glyphs(' ' * 11))
        result = review(t.signals)
        a, b = result['snapshots']
        self.assertIsNone(a['matchPs'])
        self.assertEqual(a['oledLines'][3], 'WAITS K1 MASTER')
        self.assertEqual(b['matchPs'], t.t)
        self.assertEqual(result['tailClears'][0]['endPs'], t.t)
        self.assertFalse(result['updates'][-2]['valid'])

    def test_link_loss_and_partial_uart(self):
        t = Trace()
        lines = ['M-00012 S------', 'E------', 'GRIP X- F3-', 'CHECK LINK']
        t.uart(40, '|'.join(lines) + '\r\n')
        t.uart(240, 'M+00000 S+0')
        t.partial(lines)
        r = review(t.signals)
        self.assertEqual(r['matched'], 1)
        self.assertEqual(len(r['snapshots']), 1)
        self.assertIsNone(r['snapshots'][0]['slave'])
        self.assertIsNone(r['snapshots'][0]['error'])
        self.assertTrue(r['uartTail'].startswith('M+00000'))
