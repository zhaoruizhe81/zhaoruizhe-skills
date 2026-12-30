"""J4 · 从独立生成的 OSCL/OSDA 边沿复判，故障样本也须保留观测值。"""

import json
from pathlib import Path
import unittest

from proteus_compose.joint_display import review_display


FONT = Path(__file__).resolve().parents[1] / 'build/stm32f401/joint-servo/src/font.h'
INIT = bytes([120, 0, 174, 213, 128, 168, 63, 211, 0, 64, 141, 20, 32, 2, 161,
              200, 218, 18, 129, 127, 217, 241, 219, 64, 164, 166, 46, 175])
GLYPHS = dict(zip(' -01238ACDEGKNOPRSTU', map(bytes.fromhex, (
    '0000000000', '0808080808', '3e5149453e', '00427f4000', '4261514946', '2141454b31',
    '3649494936', '7e1111117e', '3e41414122', '7f4141221c', '7f49494941', '3e4149497a', '7f08142241',
    '7f0408107f', '3e4141413e', '7f09090906', '7f09192946', '4649494931', '01017f0101',
    '3f4040403f')), strict=True))
FIRST = ['POS -1000 SET -1000', 'TURN -3 DEG 80', 'EE OK REC 0', 'RUN ADC 3300']
SHORT = 'POS 0 SET 0'


def pixels(text):
    return b'\x78\x40' + b''.join(GLYPHS[c] + b'\x00' for c in text).ljust(128, b'\x00')


class Bus:
    def __init__(self):
        self.scl = [[0, '1']]
        self.sda = [[0, '1']]
        self.t = 0

    def set(self, line, bit):
        self.t += 1000
        if line[-1][1] != bit:
            line.append([self.t, bit])

    def send(self, data, *, nack=None, stop=True):
        self.set(self.sda, '1')
        self.set(self.scl, '1')
        self.set(self.sda, '0')
        start = self.t
        self.set(self.scl, '0')
        for i, byte in enumerate(data):
            for bit in f'{byte:08b}{int(nack == i)}':
                self.set(self.sda, bit)
                self.set(self.scl, '1')
                self.set(self.scl, '0')
        if stop:
            self.set(self.sda, '0')
            self.set(self.scl, '1')
            self.set(self.sda, '1')
        return start

    def row(self, page, text):
        start = self.send([120, 0, 176 + page, 0, 16])
        self.send(pixels(text))
        return start, self.t

    def refresh(self):
        self.send(INIT)
        for i, text in enumerate(FIRST):
            self.row(i * 2, text)
        self.row(0, SHORT)
        return self.row(6, 'RUN ADC 3200')

    def review(self):
        return review_display({'OSCL': self.scl, 'OSDA': self.sda}, FONT)


class DisplayTests(unittest.TestCase):
    def test_cached_refresh_and_startup(self):
        bus = Bus()
        bus.set(bus.scl, '0')
        bus.set(bus.sda, '0')
        bus.set(bus.scl, '1')
        bus.sda.append([bus.t, '1'])
        startup = bus.t
        start, end = bus.refresh()
        result = json.loads(json.dumps(bus.review()))
        self.assertEqual(result['errors'], [])
        self.assertTrue(all(result['checks'].values()))
        self.assertEqual(result['completedTransactions'], 13)
        self.assertEqual(result['startupStopPs'], startup)
        self.assertEqual(result['acknowledgedBytes'], 28 + 6 * 135)
        self.assertIsNone(result['tail'])
        a, b, c = result['frames']
        self.assertEqual(a['lines'], FIRST)
        self.assertTrue(b['shortened'])
        self.assertEqual(b['lines'], [SHORT, *FIRST[1:]])
        self.assertTrue(c['skipped'])
        self.assertEqual(c['lines'], [SHORT, *FIRST[1:3], 'RUN ADC 3200'])
        row = result['rows'][-1]
        self.assertEqual((row['startPs'], row['endPs'], row['page']), (start, end, 6))
        self.assertEqual(c['endPs'], end)

    def test_startup_pulse_is_not_an_interior_transfer(self):
        bus = Bus()
        bus.set(bus.sda, '0')
        bus.set(bus.sda, '1')
        bus.refresh()
        self.assertEqual(bus.review()['errors'], [])
        bus.set(bus.sda, '0')
        bus.set(bus.sda, '1')
        self.assertFalse(bus.review()['checks']['protocol'])

    def test_missing_channels_and_static_screen(self):
        bus = Bus()
        bus.send(INIT)
        for i, text in enumerate(FIRST):
            bus.row(i * 2, text)
        result = bus.review()
        self.assertTrue(result['errors'])
        self.assertTrue(result['checks']['fourRows'])
        self.assertFalse(result['checks']['continuous'])
        self.assertFalse(result['checks']['longToShort'])
        result = review_display({'SCL': bus.scl, 'SDA': bus.sda}, FONT)
        self.assertTrue(result['errors'])
        self.assertEqual(result['rows'], [])

    def test_init_and_addressing(self):
        for init, setup, header in (
                (INIT[:-1], '7800b00010', '7840'), (INIT, '7800b10010', '7840'),
                (INIT, '7800b00110', '7840'), (INIT, '7800b00011', '7840'),
                (INIT, '7900b00010', '7840'), (INIT, '7800b00010', '7940'),
                (INIT, '7800b00010', '7800'), (INIT, '7800b20010', '7840')):
            with self.subTest(init=init, setup=setup, header=header):
                bus = Bus()
                bus.send(init)
                bus.send(bytes.fromhex(setup))
                bus.send(bytes.fromhex(header) + pixels(SHORT)[2:])
                result = bus.review()
                self.assertFalse(result['checks']['protocol'])
                self.assertEqual(result['rows'][0]['text'], SHORT)

    def test_nack_and_repeated_start(self):
        for phase, index in ((0, 0), (0, 27), (1, 1), (2, 0), (2, 1), (2, 129), (3, None)):
            with self.subTest(phase=phase, index=index):
                bus = Bus()
                for i, data in enumerate([INIT, [120, 0, 176, 0, 16], pixels(SHORT)]):
                    bus.send(data, nack=index if i == phase else None, stop=(i, phase) != (1, 3))
                result = bus.review()
                self.assertFalse(result['checks']['protocol'])
                self.assertIn('NACK' if phase != 3 else 'START', ' '.join(result['errors']))

    def test_width_glyph_spacing_and_stale_tail(self):
        data = pixels(SHORT)
        for bad in [data[:-1], data + b'\x00', data[:2] + b'\xff' + data[3:],
                    data[:7] + b'\x01' + data[8:], data[:-1] + b'\x40',
                    data[:74] + pixels(FIRST[0])[74:]]:
            with self.subTest(bad=bad.hex()):
                bus = Bus()
                bus.send(INIT)
                bus.row(0, FIRST[0])
                bus.send([120, 0, 176, 0, 16])
                bus.send(bad)
                result = bus.review()
                self.assertFalse(result['checks']['protocol'])
                self.assertFalse(result['rows'][-1]['valid'])
                self.assertEqual(result['rows'][-1]['raw'], bad.hex())
                self.assertIsNone(result['tail'])

    def test_duplicate_after_another_page(self):
        bus = Bus()
        bus.refresh()
        bus.row(0, SHORT)
        result = bus.review()
        self.assertIn('重复写', result['errors'][0])
        self.assertFalse(result['checks']['cache'])
        self.assertTrue(result['checks']['protocol'])
        self.assertEqual(result['rows'][-1]['text'], SHORT)

    def test_missing_transfer_resynchronizes_on_next_setup(self):
        for missing in ('setup', 'data'):
            with self.subTest(missing=missing):
                bus = Bus()
                bus.send(INIT)
                if missing == 'setup':
                    bus.send(pixels(SHORT))
                else:
                    bus.send([120, 0, 176, 0, 16])
                bus.row(2, FIRST[1])
                result = bus.review()
                self.assertFalse(result['checks']['protocol'])
                self.assertTrue(result['rows'][-1]['valid'])
                self.assertEqual(result['rows'][-1]['text'], FIRST[1])

    def test_no_skipped_pages_or_shrink(self):
        bus = Bus()
        bus.send(INIT)
        for i, text in enumerate([SHORT, 'TURN 0 DEG 0', *FIRST[2:]]):
            bus.row(i * 2, text)
        bus.row(0, FIRST[0])
        bus.row(2, FIRST[1])
        result = bus.review()
        self.assertTrue(result['checks']['continuous'])
        self.assertFalse(result['checks']['partialUpdate'])
        self.assertFalse(result['checks']['longToShort'])

    def test_only_open_suffix_excluded(self):
        bus = Bus()
        bus.refresh()
        bus.send([120, 0, 178, 0, 16])
        self.assertEqual(bus.review()['tail']['stage'], 'awaitData')
        bus.send(pixels('TURN 0 DEG 0')[:40], stop=False)
        result = bus.review()
        self.assertEqual(result['errors'], [])
        self.assertEqual(result['tail']['page'], 2)
        self.assertEqual(result['tail']['stage'], 'data')
        self.assertEqual(len(result['rows']), 6)
        self.assertEqual(result['frames'][-1]['lines'][1], FIRST[1])
        self.assertEqual(result['completedTransactions'], 14)
        bus = Bus()
        bus.refresh()
        bus.send([120, 0, 176], nack=1, stop=False)
        result = bus.review()
        self.assertEqual(result['tail']['stage'], 'setup')
        self.assertIn('NACK', result['errors'][0])

    def test_no_stop_even_after_128_columns_is_not_a_completed_row(self):
        bus = Bus()
        bus.send(INIT)
        for i, text in enumerate(FIRST):
            bus.row(i * 2, text)
        bus.send([120, 0, 176, 0, 16])
        bus.send(pixels(SHORT), stop=False)
        result = bus.review()
        self.assertFalse(result['checks']['longToShort'])
        self.assertEqual(len(result['rows']), 4)
        self.assertEqual(result['frames'][0]['lines'], FIRST)
        self.assertEqual(result['tail']['bytes'], pixels(SHORT).hex())

    def test_malformed_tail_and_incomplete_initialization(self):
        bus = Bus()
        bus.send(INIT[:4], stop=False)
        result = bus.review()
        self.assertEqual(result['tail']['stage'], 'init')
        self.assertFalse(result['checks']['initialization'])
        bus = Bus()
        bus.refresh()
        bus.send([120, 0, 177], stop=False)
        result = bus.review()
        self.assertIn('前缀异常', result['errors'][0])
        self.assertFalse(result['checks']['protocol'])
