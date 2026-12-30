import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts import review_joint as joint


class JointEvidenceTests(unittest.TestCase):
    def test_archive(self):
        result = joint.review()
        self.assertEqual(len(result['builds']), 8)
        self.assertEqual(result['terminal']['actualNets'], 97)
        self.assertEqual(result['motion']['edges'], 2181)
        self.assertEqual(result['memory']['session']['restoredPosition'], -83)
        self.assertFalse(result['memory']['session']['reopenHasRecord'])
        self.assertEqual(result['frames']['pixels'], 'untested')
        self.assertEqual(
            [r['text'] for r in result['frames']['firstRow']][-2:], ['POS -171 SET 0', 'POS -141 SET 0']
        )

    def test_signature_and_input(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            for name in ('term.json', 'Joint.hex', 'board.json'):
                (path / name).write_bytes((joint.EXAMPLE / name).read_bytes())
            (path / 'Servo.pdsprj').write_bytes((joint.DATA / 'j1/out/Servo.pdsprj').read_bytes())
            with patch.object(joint, 'EXAMPLE', path), self.assertRaisesRegex(ValueError, '注入报告'):
                joint.terminal()
        s = joint.read_vcd((joint.DATA / 'motion1/capture/wave.vcd').read_text(encoding='ascii'))[0]
        for channel in ('HOME', 'RX', 'MAX', 'MIN'):
            with self.subTest(channel=channel), self.assertRaisesRegex(ValueError, channel):
                joint.check_inputs({**s, channel: s[channel][:-1]}, 'motion')

    def test_baseline_does_not_substitute_for_fault(self):
        groups = {
            name + '1': joint.read_vcd(
                (joint.DATA / (name + '1') / 'capture/wave.vcd').read_text(encoding='ascii')
            )[0]
            for name in joint.COMPAT
        }
        for name in ('hal1', 'strcmp1', 'cache1'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                joint.compatibility({**groups, name: groups['original1']})

    @unittest.skipUnless(find_spec('PIL'), '需要 Pillow')
    def test_shortened_line_clears_last_column(self):
        from PIL import Image

        original = joint.DATA / 'frames/view/frame-16.png'
        joint.pixels(original, 'POS -171 SET 0')
        with TemporaryDirectory() as tmp, Image.open(original) as image:
            changed = Path(tmp) / 'changed.png'
            gray = image.convert('L')
            gray.putpixel((round(820 + 2.68 * 127), 620), 255)
            gray.save(changed)
            with self.assertRaisesRegex(ValueError, '尾列'):
                joint.pixels(changed, 'POS -171 SET 0')
