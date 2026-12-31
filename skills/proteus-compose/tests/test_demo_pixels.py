"""D08 原生位图和时钟复核。反例仅在内存中修改。"""

import json
from pathlib import Path
import unittest

try:
    from PIL import Image
except ImportError:
    Image = None

from scripts.demo_pixels import _clock, _compare, _lines, audit


ROOT = Path(__file__).resolve().parents[1] / 'build/demo/sequence'
SHOTS = ROOT / 'screenshots'


@unittest.skipIf(Image is None, '原图复判需要 Pillow')
class DemoPixelsTest(unittest.TestCase):
    def test_paused_clock_bus_uart_and_all_four_lines(self):
        result = audit(ROOT)
        self.assertEqual(result['errors'], [])
        self.assertEqual((result['status'], result['matched']), ('pass', 12))
        self.assertEqual(json.loads(json.dumps(result)), result)
        frames = result['frames']
        # 独立目读原始 PAUSED 栏。1 秒后为 HH:MM:SS.ffffff。
        self.assertEqual([f['actualNs'] for f in frames], [
            168892225, 341714483, 553546684, 742546684, 920614010, 1320003000,
            2321731000, 2530619000, 2743077000, 2957574000, 3331564000, 3546904000,
        ])
        self.assertEqual([f['resolutionNs'] for f in frames], [1] * 5 + [1000] * 7)
        self.assertEqual(frames[0]['requestedPs'], 160_000_000_000)
        self.assertEqual(frames[5]['lines'], ['M+00052 S+00050', 'E-00002', 'GRIP CC F00', 'G ENDS LOOP'])
        self.assertEqual(frames[6]['lines'][:2], ['M-00052 S-00050', 'E+00002'])
        self.assertEqual(frames[7]['lines'][2:], ['GRIP CC F21', 'CHECK K6'])
        for frame in frames:
            with self.subTest(frame=frame['name']):
                self.assertEqual(len(frame['lines']), 4)
                self.assertEqual(frame['lines'], frame['busLines'])
                self.assertEqual(frame['lines'], frame['uartLines'])
                self.assertLess(frame['requestedPs'], frame['actualPs'])
                self.assertLess(frame['busEndPs'], frame['actualPs'])
                self.assertLess(frame['uartEndPs'], frame['actualPs'])

    def test_clock_must_be_paused_and_digits_must_be_legible(self):
        with Image.open(SHOTS / 'clock-master.png') as clock:
            invalid = clock.copy()
            invalid.paste('white', (0, 0, 50, 15))
            with self.assertRaisesRegex(ValueError, 'PAUSED'):
                _clock(invalid)
            clock.paste('white', (61, 0, 67, 15))
            with self.assertRaisesRegex(ValueError, '数字'):
                _clock(clock)

    def test_unreadable_glyph_and_stray_pixels(self):
        with Image.open(SHOTS / 'master.png') as image:
            # 抹掉 M 左上角完整发光点，保留无法匹配的字模，避免回填总线文字。
            image.paste('black', (779, 799, 782, 802))
            self.assertTrue(_lines(image)[0].startswith('?-00001'))
            image.putpixel((779, 799), (255, 255, 255))
            with self.assertRaisesRegex(ValueError, '点阵'):
                _lines(image)
        with Image.open(SHOTS / 'master.png') as image:
            image.paste('white', (1101, 799, 1103, 802))
            with self.assertRaisesRegex(ValueError, '行尾'):
                _lines(image)


class DemoPixelTimingTest(unittest.TestCase):
    def test_no_lookup_in_future_and_no_forced_match_during_refresh(self):
        old = ['M+00052 S+00050', 'E-00002', 'GRIP CC F00', 'G ENDS LOOP']
        new = ['M-00052 S-00050', 'E+00002', 'GRIP CC F00', 'G ENDS LOOP']
        trace = dict(
            updates=[dict(endPs=5, lines=old, valid=True), dict(endPs=40, lines=new, valid=True)],
            snapshots=[dict(startPs=1, endPs=8, lines=old, marker=None),
                       dict(startPs=20, endPs=50, lines=new, marker=None)],
            transactions=[dict(startPs=30, endPs=40, kind='data')],
        )
        early = _compare(trace, new, 12, 1)
        self.assertEqual(early['status'], 'fail')
        self.assertEqual(early['uartLines'], old)
        self.assertEqual(early['busLines'], old)
        partial = _compare(trace, [new[0], *old[1:]], 35, 1)
        self.assertEqual(partial['status'], 'transient')
        self.assertTrue(partial['busWriting'] and partial['uartSending'])
        self.assertFalse(partial['busMatch'] or partial['uartMatch'])
        sending = _compare(trace, new, 45, 1)
        self.assertEqual(sending['status'], 'transient')
        self.assertTrue(sending['busMatch'])
        self.assertFalse(sending['uartMatch'])
        self.assertEqual(_compare(trace, new, 60, 1)['status'], 'pass')
