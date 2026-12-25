import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from proteus_compose import native
from proteus_compose.pipeline import ROOT, EvidenceMissing, digest
from proteus_compose.instruments import load_plan, verify_instrument_sdf

try:
    from PIL import Image
except ImportError:
    Image = None


SCENARIO = ROOT/'examples/stm32f401/native/button.desktop.json'
BUTTON = ROOT/'build/native/button'
F401 = ROOT/'build/stm32f401'
EVIDENCE = BUTTON.parent
EXAMPLE = SCENARIO.parent
PROJECT = 'f401-native.pdsprj'


class Scenario(unittest.TestCase):
    def test_published_design_and_instrument_derivatives(self):
        base = EVIDENCE/'base'
        report = json.loads((EXAMPLE/'evidence/compose.report.json').read_text())
        for name, sha in report['artifacts'].items():
            self.assertEqual(digest(base/name), sha, name)
        self.assertEqual(report['inputs']['manifest'], digest(EXAMPLE/'native.json'))
        verify = json.loads((base/'verify.report.json').read_text())
        self.assertEqual(verify['inputs'], dict(report['inputs'], project=digest(base/PROJECT)))
        self.assertEqual(verify['sdf']['sha256'], digest(base/'f401-native.SDF'))
        self.assertEqual(digest(EXAMPLE/'native.hex'), digest(base/'native.hex'))
        for kind, nets in [('terminal', 93), ('scope', 94)]:
            folder = EVIDENCE/kind
            report = json.loads((folder/'instrument.report.json').read_text())
            plan = EXAMPLE/f'{kind}.json'
            profile = EXAMPLE/f'{kind}.desktop.json'
            sdf = folder/'f401-native.SDF'
            for key, path in [('source',base/PROJECT), ('profile',profile), ('plan',plan),
                              ('sdf',sdf), ('project',folder/PROJECT)]:
                self.assertEqual(digest(path), report[key+'Sha256'])
            self.assertEqual(digest(folder/'native.hex'), digest(base/'native.hex'))
            check = verify_instrument_sdf(sdf, load_plan(plan), design=PROJECT)
            self.assertTrue(check['matched'], check)
            self.assertEqual((check['actualParts'], check['actualNets']), (22, nets))

    def test_reject_ambiguous_steps(self):
        for changes in ({}, {'expect':{'PA0':'H'}}, {'release':[784,293]}, {'press':[-1,10]}, {'click':[5,6]},
                        {'press':[784,293], 'expect':{}}, {'atMs':0}, {'input':{'PC13':'L'},'expect':{'PC13':'L'}}):
            plan = json.loads(SCENARIO.read_text())
            plan['steps'][1] = {'atMs':1900, **changes}
            with self.assertRaises(ValueError):
                native.validate(plan)

    def test_only_last_unambiguous_row(self):
        good = 'ADC=2046 KEY=0 PWM_US=1500 OLED=ADDR_NACK'
        for stale in ['ADC=20 KEY=', 'KEY=0 KEY=1', '???', 'KEY=0#']:
            self.assertEqual(native._serial(good+'\n'+stale), {})
        self.assertEqual(native._serial(good+'\n')['OLED'], 'ADDR_NACK')


@unittest.skipIf(Image is None, 'Pillow required')
class DesktopEvidence(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(SCENARIO.read_text())
        self.trace = json.loads((BUTTON/'native.trace.json').read_text())

    def review(self):
        return native.review(BUTTON, self.plan, self.trace)['exitCode']

    def test_historical_clocks(self):
        images = list((F401/'run').glob('*/screen-*.png'))
        self.assertGreaterEqual(len(images), 40)
        for path in images:
            with Image.open(path) as im:
                self.assertGreaterEqual(native.clock_us(im), 0)
        with self.assertRaises(EvidenceMissing):
            native.clock_us(Image.new('RGB',(820,32)))

    def test_replay_bound_to_source(self):
        with TemporaryDirectory() as tmp:
            p = SimpleNamespace(project=F401/'out/button/button.pdsprj',scenario=SCENARIO,
                                output=Path(tmp)/'one',replay=BUTTON,video=False)
            self.assertEqual(native.run(p)['exitCode'], 0)
            p.output = Path(tmp)/'two'
            p.scenario = Path(tmp)/'other.json'
            p.scenario.write_bytes(SCENARIO.read_bytes()+b' ')
            with self.assertRaises(ValueError):
                native.run(p)

    def test_no_start_incomplete_and_wrong_output(self):
        self.plan['steps'][2]['expect']['PC13']='H'
        self.assertEqual(self.review(), 1)
        self.trace['samples'].pop()
        self.assertEqual(self.review(), 3)
        self.trace['samples'].clear()
        self.assertEqual(self.review(), 3)

    def test_unobserved_input_and_late_action(self):
        self.plan['toleranceMs'] = 110
        self.assertEqual(self.review(), 3)
        self.plan['toleranceMs'] = 350
        self.plan['steps'][2].pop('input')
        self.assertEqual(self.review(), 3)

    def test_wrong_frame_and_false_action(self):
        raw = self.trace['samples'][0]
        for key, value in [('action',{'click':[1,2]}),('atUs',42),('sha256','bad')]:
            old = dict(raw)
            raw[key] = value
            with self.assertRaises(ValueError):
                self.review()
            raw.clear()
            raw.update(old)


@unittest.skipIf(Image is None, 'Pillow required')
class PeripheralEvidence(unittest.TestCase):
    def setUp(self):
        self.root = EVIDENCE/'peripherals'
        self.scenario = EXAMPLE/'peripherals.desktop.json'
        self.plan = json.loads(self.scenario.read_text())
        self.trace = json.loads((self.root/'native.trace.json').read_text())

    def test_uart_protection_and_recovery(self):
        with TemporaryDirectory() as tmp:
            args = SimpleNamespace(project=EVIDENCE/'terminal'/PROJECT, scenario=self.scenario,
                                   output=Path(tmp)/'replay', replay=self.root, video=False)
            result = native.run(args)
        self.assertEqual(result['exitCode'], 0, result)
        self.assertEqual(len(result['samples']), 7)
        rows = [s['uart'] for s in result['samples'] if 'uart' in s]
        self.assertEqual([r['PWM_US'] for r in rows], ['1500','1510','1500','1510'])
        self.assertEqual([r['OLED'] for r in rows], ['ADDR_NACK']*4)

    def test_oled_ack_is_a_separate_failure(self):
        self.plan['steps'][-1]['uart']['OLED'] = 'ACK'
        result = native.review(self.root, self.plan, self.trace)
        self.assertEqual(result['exitCode'], 1)
        self.assertEqual(len(result['mismatches']), 1)

    def test_input_alone_does_not_confirm_protection(self):
        del self.plan['steps'][4]['uart']['PWM_US']
        result = native.review(self.root, self.plan, self.trace)
        self.assertEqual(result['exitCode'], 3)
        self.assertIn('第 5 步缺少对应的输出断言', result['gaps'])

    def test_even_rehashed_uart_text_must_match_pixels(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for path in self.root.glob('*-00.*'):
                shutil.copyfile(path, root/path.name)
            text = root/'uart-00.txt'
            text.write_text(text.read_text().replace('ADDR_NACK', 'ACK'))
            self.trace['samples'][0]['uartText'] = digest(text)
            with self.assertRaisesRegex(ValueError, '串口文本与截图不符'):
                native.review(root, self.plan, self.trace)

    def test_scope_timebases_and_high_pulses(self):
        from scripts.review_scope import measure
        scope = EVIDENCE/'scope'
        for wide, zoom, width in [('Wide', 'Center', 1500), ('High', 'Zoom', 1600)]:
            images = [scope/f'scope{name}.png' for name in (wide, zoom)]
            result = measure(*images)
            self.assertEqual((result['periodUs'], result['frequencyHz']), (20000, 50))
            self.assertEqual((result['highUs'], result['dutyPercent']), (width, width/200))
            with self.assertRaisesRegex(ValueError, '未确认'):
                measure(*reversed(images))
