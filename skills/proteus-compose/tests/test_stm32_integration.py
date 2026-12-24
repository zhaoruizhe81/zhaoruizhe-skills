"""STM32 program selection, distinct rails and independent native round trips."""
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts'), str(ROOT / 'vendor/proteus-auto')]

from core.lib_scanner import DEFAULT_LIB_DIR
from core.sdf_verifier import _arm_actual
from proteus_compose.arm_image import load_arm_image
from proteus_compose.circuit import build_circuit
from proteus_compose.manifest import load_manifest
from proteus_compose.pipeline import firmware
from proteus_compose.readback import check_project
from proteus_compose.simulation import simulate
from proteus_compose.stm32 import power_script

EXAMPLES = ROOT / 'examples/stm32'


class ArmExamples(unittest.TestCase):
    def test_build_outputs_match_flash_bytes(self):
        folder = EXAMPLES / 'firmware'
        for app in ('button', 'blink', 'hse_blink'):
            log = folder / ('build_hse.txt' if app == 'hse_blink' else 'build.txt')
            images = [load_arm_image(p.read_bytes(), p.suffix) for p in folder.glob(app + '.*')
                      if p.suffix in ('.axf', '.elf', '.hex')]
            self.assertEqual(len(images), 1 if app == 'hse_blink' else 3)
            for image in images:
                self.assertEqual(image, images[0])
                data = bytes(image[0x08000000 + i] for i in range(len(image)))
                self.assertIn(hashlib.sha256(data).hexdigest().upper(), log.read_text(encoding='utf8'))

    def test_firmware_is_relative_and_architecture_specific(self):
        for name in ('bare', 'board', 'bare_blink', 'board_blink', 'hse'):
            path = EXAMPLES / (name + '.json')
            doc = load_manifest(path)
            self.assertEqual(firmware(path, doc), EXAMPLES / doc['mcu']['firmware'])
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'board.json'
            doc['mcu']['firmware'] = 'board.hex'
            for data in (None, b'', (ROOT / 'examples/e1_key/firmware/e1_key.hex').read_bytes()):
                if data is not None:
                    source.with_suffix('.hex').write_bytes(data)
                with self.assertRaisesRegex(ValueError, '/mcu/firmware'):
                    firmware(source, doc)

    def test_8051_backend_does_not_claim_arm_execution(self):
        with tempfile.TemporaryDirectory() as temp:
            args = SimpleNamespace(manifest=EXAMPLES / 'bare.json', output=Path(temp) / 'run')
            report = simulate(args, engine=object())
            self.assertEqual(report['exitCode'], 3)
            self.assertEqual(report['checks']['offlineExecution'], 'untested')

    def test_rail_identity_and_wrong_wire(self):
        raw = dict(nets={'a': [('VCC/VDD', 'PR', ''), ('U1', 'PP', 'VDD')],
                         'b': [('+5V', 'PR', ''), ('R3', 'PS', '1')],
                         'c': [('U1', 'IO', 'PA0-WKUP'), ('K1', 'PS', '2')]}, parts={'U1', 'R3', 'K1'})
        sdf = SimpleNamespace(**raw)
        _, correct = _arm_actual(sdf)
        self.assertIn(frozenset({('@RAIL', '3V3'), ('U1', 'VDD')}), correct)
        self.assertIn(frozenset({('@RAIL', '5V'), ('R3', '1')}), correct)
        sdf.nets['c'][0] = ('U1', 'IO', 'PA1')
        _, wrong = _arm_actual(sdf)
        self.assertEqual(correct - wrong, {frozenset({('U1', 'PA0-WKUP'), ('K1', '2')})})
        self.assertEqual(wrong - correct, {frozenset({('U1', 'PA1'), ('K1', '2')})})
        sdf.nets['a'] += sdf.nets.pop('b')
        self.assertNotEqual(_arm_actual(sdf)[1], wrong)
        self.assertIn(b'{VDD=VCC/VDD}', power_script())
        self.assertIn(b'{VCC=+5V}', power_script())

    @unittest.skipUnless((Path(DEFAULT_LIB_DIR) / 'CM3_STM32.LIB').is_file(), '缺少 STM32 真库')
    def test_real_wiring_and_roundtrip_reject_pa1(self):
        from core.dsn_builder import DsnBuilder
        from proteus_compose.snapshots import electrical
        for name in ('bare', 'board', 'hse'):
            doc = load_manifest(EXAMPLES / (name + '.json'))
            sch, origins = build_circuit(doc)
            parts = electrical(doc, sch, origins)['components']
            pins = parts['U1']['pins']
            self.assertEqual(pins['VBAT']['net'], '3V3')
            self.assertEqual(pins['VDD']['net'], '3V3')
            self.assertEqual(pins['VSS']['net'], 'GND')
            self.assertEqual('SYSY' in parts, name == 'hse')
            self.assertEqual('SYSR' in parts, name != 'board')
            if name == 'board':
                continue
            self.assertEqual(pins['VDD']['numbers'], ['24', '36', '48'])
            self.assertEqual(pins['VSS']['numbers'], ['23', '35', '47'])
            self.assertNotIn('PC0', pins)
            if name == 'hse':
                self.assertIn('5V', {pin['net'] for pin in parts['R3']['pins'].values()})
                continue
            with tempfile.TemporaryDirectory() as temp:
                project = Path(temp) / 'bare.pdsprj'
                sch.layout_and_route()
                DsnBuilder().build_pdsprj(sch, project)
                check_project(project, sch)
                key = next(net for net in doc['nets'] if isinstance(net, dict) and net['name'] == 'key')
                key['pins'][-1] = 'U1.PA1'
                changed, _ = build_circuit(doc)
                with self.assertRaisesRegex(ValueError, '工程回读不符') as error:
                    check_project(project, changed)
                self.assertIn('U1.PA0', str(error.exception))
                self.assertIn('U1.PA1', str(error.exception))
