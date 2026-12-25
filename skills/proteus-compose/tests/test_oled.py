"""原生 OLED 的电源轨、固件身份和启动波形。"""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'vendor/proteus-auto'))
from core.sdf_verifier import NetlistMismatchError, _arm_actual, parse_sdf_file
from proteus_compose.digital_wave import read_vcd
from proteus_compose.erc import check
from proteus_compose.inspection import _nets
from proteus_compose.manifest import load_manifest
from proteus_compose.manifest_v2 import validate_v2
from proteus_compose.signals import CircuitMap
from proteus_compose.stm32 import power_script
from scripts.review_oled import decode, verify


EXAMPLE = ROOT / 'examples/stm32f401/oled'
BASE = ROOT / 'build/oled'
CAPTURE = BASE / 'capture'
PROJECT = BASE / 'f401-oled.pdsprj'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


class PowerTests(unittest.TestCase):
    def test_defaults_and_alias(self):
        manifest = load_manifest(EXAMPLE / 'oled.json')
        manifest['nets'].remove(['VCC', 'OLED1.VCC'])
        manifest['power_pins'] = ['OLED1.VCC']
        for rail in ('3V3', '5V', None):
            if rail:
                manifest['vccRail'] = rail
            else:
                del manifest['vccRail']
            validate_v2(manifest, EXAMPLE)
            nets = CircuitMap(manifest).nets
            self.assertEqual(next(n.supply for n in nets if 'OLED1.VCC' in n.pins), rail or '5V')
            self.assertEqual(next(n.supply for n in nets if 'M1.VCC' in n.pins), '5V')
        self.assertIn(b'{VCC=+5V}', power_script())
        with ZipFile(PROJECT) as z:
            self.assertEqual(z.read('SCRIPTS/PWRRAILS.DAT'), power_script('3V3'))

    def test_conflicting_rails(self):
        manifest = read(EXAMPLE / 'oled.json')
        with self.assertRaisesRegex(ValueError, 'vccRail'):
            validate_v2(dict(manifest, vccRail='3.3V'), EXAMPLE)
        with self.assertRaisesRegex(ValueError, '仅支持 STM32'):
            validate_v2({k: v for k, v in manifest.items() if k != 'mcu'}, EXAMPLE)
        manifest['nets'].append(['VCC', '5V'])
        with self.assertRaisesRegex(ValueError, '短接'):
            validate_v2(manifest, EXAMPLE)

    def test_hidden_power_override(self):
        row = dict(ref='U1', kind='component', properties={'VDD': 'VCC'},
                   pins=[dict(name='VDD', role='hiddenPower', type='POWER', wireOffset=None)])
        self.assertEqual(_nets([row], {}, {'VCC': '3V3', 'VDD': 'other'})[0]['rail'], '3V3')
        with self.assertRaisesRegex(ValueError, '未知隐藏引脚'):
            _nets([row], {}, {'VDD': '3V3'})

    def test_snapshot_and_terminal_regressions(self):
        doc = read(BASE / 'f401-oled.electrical.json')
        rails = {n['supply']: n for n in doc['nets'] if n['supply']}
        self.assertIn('OLED1.VCC', rails['3V3']['pins'])
        self.assertIn('VCC', rails['3V3']['aliases'])
        self.assertNotIn('VCC', rails['5V']['aliases'])
        self.assertFalse([i for i in check(doc)['issues'] if i['severity'] != 'untested'])
        del doc['components']['U1']['properties']['VDD']
        doc['components']['PWR1']['properties']['LABEL'] = 'VDD'
        self.assertEqual({i['rule'] for i in check(doc)['issues'] if i['severity'] == 'error'},
                         {'STM32.VDD_BINDING', 'NET.SUPPLY_LABEL'})

    def test_native_exports(self):
        result = read(BASE / 'verify.report.json')
        self.assertEqual((result['exitCode'], result['erc']['errors']), (0, 0))
        self.assertEqual(result['inputs'], dict(project=digest(PROJECT), firmware=digest(EXAMPLE / 'native.hex'),
                                                manifest=digest(EXAMPLE / 'oled.json')))
        for name, value in read(BASE / 'f401-oled.report.json')['artifacts'].items():
            self.assertEqual(digest(BASE / name), value, name)
        path = BASE / 'f401-oled.SDF'
        self.assertEqual(result['sdf']['sha256'], digest(path))
        sdf = parse_sdf_file(path)
        parts, nets = _arm_actual(sdf, '3V3')
        self.assertEqual(len(parts), 21)
        self.assertTrue(any({('U1', 'VDD'), ('OLED1', 'VCC'), ('@RAIL', '3V3')} <= n for n in nets))
        entries = next(rows for rows in sdf.nets.values() if any(p[:2] == ('VCC', 'PT') for p in rows))
        entries.append(('VDD', 'PT', ''))
        with self.assertRaises(NetlistMismatchError):
            _arm_actual(sdf, '3V3')


class OledBootTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.channels, _, _ = read_vcd((CAPTURE / 'wave.vcd').read_text(encoding='utf-8'))
        cls.frames = decode(cls.channels)

    def test_complete_write(self):
        result = verify(self.frames)
        self.assertEqual((result['transactions'], result['acknowledgedBytes'], result['clearedPages']), (24, 1515, 8))

    def test_replay_from_raw(self):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp) / 'replay'
            p = subprocess.run([sys.executable, '-S', 'prq.py', 'wave', str(PROJECT), '--plan',
                                str(EXAMPLE / 'wave.json'), '--replay', str(CAPTURE), '-o', str(dest)],
                               cwd=ROOT, capture_output=True, timeout=30)
            self.assertEqual(p.returncode, 0, p.stdout[-800:] + p.stderr[-800:])
            self.assertEqual(digest(dest / 'wave.vcd'), digest(CAPTURE / 'wave.vcd'))

    def test_ack_must_be_low(self):
        for bad in ('1', 'x', 'z'):
            channels = deepcopy(self.channels)
            ninth = [t for t, x in channels['SCL'][1:] if x == '1'][8]
            rows = channels['SDA']
            rows.insert(next(i for i, (t, _) in enumerate(rows) if t > ninth), [ninth - 1, bad])
            with self.assertRaisesRegex(ValueError, 'NACK' if bad == '1' else '未知'):
                decode(channels)

    def test_clearing_and_rightmost_letter(self):
        for index, offset, reason in [(0, 0, '初始化'), (16, 129, '清屏'), (18, 122, '文字'),
                                      (20, 125, '文字'), (22, 126, '文字'), (23, 2, '开屏')]:
            frames = self.frames.copy()
            frames[index] = bytearray(frames[index])
            frames[index][offset] ^= 1
            with self.assertRaisesRegex(ValueError, reason):
                verify(frames)

    def test_truncation(self):
        with self.assertRaisesRegex(ValueError, 'STOP'):
            decode(dict(self.channels, SDA=self.channels['SDA'][:-1]))
        with self.assertRaisesRegex(ValueError, '事务'):
            verify(self.frames[:-1])
        frames = self.frames.copy()
        frames[22] = frames[22][:-28]
        with self.assertRaisesRegex(ValueError, '文字'):
            verify(frames)
