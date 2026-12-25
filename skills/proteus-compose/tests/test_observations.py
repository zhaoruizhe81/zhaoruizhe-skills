import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from proteus_compose import observations
from proteus_compose.pipeline import EvidenceMissing, ROOT, digest, dump
from proteus_compose.snapshots import read_json

try:
    from PIL import Image
except ImportError:
    Image = None


BASE = ROOT / 'build/native'
BUTTON = BASE / 'button'
UART = BASE / 'peripherals'
SCOPE = BASE / 'scope'
EXAMPLE = ROOT / 'examples/stm32f401/native'
PROJECT = ROOT / 'build/stm32f401/out/button/button.pdsprj'


def parse(*args):
    parser = argparse.ArgumentParser()
    observations.register(parser.add_subparsers(dest='command', required=True))
    return parser.parse_args(['trace', *map(str, args)])


class TraceFixture(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.trace = self.root / 'native.trace.json'
        self.report = {}

    def review(self, *args, code=0):
        result = observations.execute(parse(*args), self.report)
        self.assertEqual(result, code, self.report)
        self.assertFalse(self.report['result']['continuous'])
        json.dumps(self.report, allow_nan=False)
        events = self.report['result']['events']
        for event in events:
            self.assertEqual(event['timeUnit'], 'us')
            self.assertTrue(event['source'])
            for proof in event['evidence'].values():
                path = Path(self.report['result']['record']) / proof['file']
                self.assertEqual(digest(path), proof['sha256'])
        return events

    def copy(self, root, *names):
        for name in names:
            shutil.copyfile(root / name, self.root / name)


class TraceTests(TraceFixture):
    def test_registration_and_mismatched_inputs(self):
        args = parse(BUTTON, '-o', self.root / 'events.json')
        self.assertEqual((args.command, args.record, args.output), ('trace', BUTTON, self.root / 'events.json'))
        for opt, path in [('--scenario', EXAMPLE / 'peripherals.desktop.json'),
                          ('--project', BASE / 'terminal/f401-native.pdsprj')]:
            with self.subTest(option=opt), self.assertRaisesRegex(ValueError, opt):
                self.review(BUTTON, opt, path)
        self.copy(PROJECT.parent, PROJECT.name)
        shutil.copyfile(SCOPE / 'native.hex', self.root / 'button.hex')
        with self.assertRaisesRegex(ValueError, 'firmware'):
            self.review(BUTTON, '--project', self.root / PROJECT.name)

    def test_bad_project_is_input_error_even_if_rehashed(self):
        bad = self.root / 'bad.pdsprj'
        bad.write_bytes(b'bad zip')
        trace = read_json(BUTTON / self.trace.name)
        trace['inputs']['project'] = digest(bad)
        dump(self.trace, trace)
        with self.assertRaisesRegex(ValueError, '工程'):
            self.review(self.root)

    def test_missing_clock_and_unexpected_evidence(self):
        trace = read_json(BUTTON / self.trace.name)
        del trace['samples'][1]['afterUs']
        dump(self.trace, trace)
        with self.assertRaisesRegex(EvidenceMissing, 'afterUs'):
            self.review(self.trace)
        trace['samples'][0]['uartText'] = 'unexpected'
        dump(self.trace, trace)
        with self.assertRaisesRegex(ValueError, '采样类型'):
            self.review(self.trace)


@unittest.skipIf(Image is None, 'Pillow required')
class ScreenEvidenceTests(TraceFixture):
    def test_gpio_is_sampled_before_each_action(self):
        output = self.root / 'events.json'
        events = self.review(BUTTON / self.trace.name, '--project', PROJECT,
                             '--scenario', EXAMPLE / 'button.desktop.json', '--output', output)
        self.assertFalse(output.exists())  # Only the outer CLI publishes the report.
        self.assertEqual(self.report['inputs']['record'], digest(BUTTON / self.trace.name))
        self.assertEqual(len(events), 12)
        for pin in ('PA0', 'PC13'):
            rows = [e for e in events if e.get('pin') == pin]
            self.assertEqual([e['atUs'] for e in rows], [1250000, 2000000, 2750000, 3700000, 4450000])
            self.assertEqual([e['value'] for e in rows], ['H', 'H', 'L', 'L', 'H'])
        actions = [e for e in events if e['kind'] == 'action']
        self.assertEqual([e['action'] for e in actions], [{'press': [784, 293]}, {'release': [784, 293]}])
        self.assertEqual([e['afterUs'] for e in actions], [2100000, 3750000])

    def test_uart_fields_are_terminal_text_not_measured_pulses(self):
        events = self.review(UART)
        self.assertEqual([e['kind'] for e in events], ['uart', 'action'] * 3 + ['uart'])
        rows = events[::2]
        self.assertEqual([e['atUs'] for e in rows], [1305398, 2838380, 4317130, 5849201])
        self.assertEqual([e['afterUs'] for e in rows], [1412697, 2883676, 4367130, 5905201])
        for field, expected in [('ADC', ['2047', '2088', '2088', '2088']), ('KEY', ['0', '0', '1', '0']),
                                ('PWM_US', ['1500', '1510', '1500', '1510']), ('OLED', ['ADDR_NACK'] * 4)]:
            self.assertEqual([e['fields'][field] for e in rows], expected)
        for event in rows:
            self.assertEqual(event['fieldUnits']['PWM_US'], 'us')
            self.assertEqual(set(event['evidence']), {'frame', 'after', 'uartText', 'uartImage'})

    def test_no_cached_report_or_invented_samples_after_truncation(self):
        self.copy(BUTTON, 'native.report.json', 'native.trace.json')
        with self.assertRaisesRegex(EvidenceMissing, 'frame-00.png'):
            self.review(self.root)
        trace = read_json(self.trace)
        trace['samples'].clear()
        trace.pop('video')
        dump(self.trace, trace)
        self.assertEqual(self.review(self.root, code=3), [])
        self.assertTrue(self.report['gaps'])

    def test_rehashed_blank_clock_and_wrong_timestamp(self):
        self.copy(BUTTON, 'frame-00.png')
        trace = read_json(BUTTON / self.trace.name)
        trace['samples'][0]['atUs'] += 1
        dump(self.trace, trace)
        with self.assertRaisesRegex(ValueError, '仿真时间'):
            self.review(self.root)
        trace['samples'][0]['atUs'] -= 1
        path = self.root / 'frame-00.png'
        Image.new('RGB', (1920, 1032)).save(path)
        trace['samples'][0]['sha256'] = digest(path)
        dump(self.trace, trace)
        with self.assertRaisesRegex(EvidenceMissing, 'ANIMATING'):
            self.review(self.root)

    def test_wrong_assertion_preserves_actual_levels(self):
        self.copy(BUTTON, *(p.name for p in BUTTON.glob('*.png')), 'run.mp4')
        plan = read_json(EXAMPLE / 'button.desktop.json')
        plan['steps'][2]['expect']['PC13'] = 'H'
        scenario = self.root / 'wrong.desktop.json'
        dump(scenario, plan)
        trace = read_json(BUTTON / self.trace.name)
        trace['inputs']['scenario'] = digest(scenario)
        dump(self.trace, trace)
        events = self.review(self.root, code=1)
        self.assertEqual([e['value'] for e in events if e.get('pin') == 'PC13' and e['sampleIndex'] == 2], ['L'])
        self.assertEqual(len(self.report['mismatches']), 1)

    def test_rehashed_uart_text_must_agree_with_image(self):
        self.copy(UART, 'frame-00.png', 'after-00.png', 'uart-00.png')
        text = self.root / 'uart-00.txt'
        text.write_bytes((UART / text.name).read_bytes().replace(b'ADDR_NACK', b'ACK'))
        trace = read_json(UART / self.trace.name)
        trace['samples'][0]['uartText'] = digest(text)
        dump(self.trace, trace)
        with self.assertRaisesRegex(ValueError, '串口文本与截图不符'):
            self.review(self.root)

    def test_paired_scope_screens_have_no_absolute_time(self):
        events = self.review(SCOPE)
        self.assertEqual([e['highUs'] for e in events], [1500, 1600])
        self.assertEqual([e['dutyPercent'] for e in events], [7.5, 8])
        for e in events:
            self.assertEqual((e['kind'], e['pin'], e['channel'], e['atUs']), ('pwm', 'U1.PA6', 'A', None))
            self.assertEqual((e['periodUs'], e['frequencyHz']), (20000, 50))
            self.assertEqual(e['usPerPixel'], {'wide': 125, 'zoom': 25})
            self.assertEqual(len(e['spansPx']['wide']), 5)
        self.assertTrue(self.report['result']['wiring']['matched'])

    def test_missing_and_cross_paired_scope_images(self):
        self.copy(SCOPE, 'instrument.report.json', 'f401-native.pdsprj', 'native.hex', 'f401-native.SDF',
                  'scopeWide.png', 'scopeCenter.png', 'scopeHigh.png')
        with self.assertRaisesRegex(EvidenceMissing, 'scopeZoom.png'):
            self.review(self.root)
        self.assertEqual(self.report['result']['events'], [])
        shutil.copyfile(SCOPE / 'scopeCenter.png', self.root / 'scopeZoom.png')
        with self.assertRaisesRegex(ValueError, 'scopeZoom.png'):
            self.review(self.root)

    def test_new_scope_record_checks_timebase_and_recomputes_sdf(self):
        plan = EXAMPLE / 'scope.json'
        paths = dict(project=SCOPE / 'f401-native.pdsprj', firmware=SCOPE / 'native.hex',
                     plan=plan, sdf=SCOPE / 'f401-native.SDF')
        self.copy(SCOPE, 'f401-native.pdsprj', 'native.hex', 'f401-native.SDF', 'scopeWide.png', 'scopeCenter.png')
        wide, zoom = [dict(file=name, sha256=digest(SCOPE / name)) for name in ('scopeWide.png', 'scopeCenter.png')]
        trace = dict(version=1, inputs={k: digest(v) for k, v in paths.items()}, samples=[dict(wide=wide, zoom=zoom)])
        path = self.root / 'scope.trace.json'
        dump(path, trace)
        self.assertEqual(self.review(path, '--plan', plan)[0]['highUs'], 1500)
        trace['samples'] = [dict(wide=zoom, zoom=wide)]
        dump(path, trace)
        with self.assertRaisesRegex(ValueError, '未确认'):
            self.review(self.root)
        trace['samples'] = [dict(wide=wide, zoom=zoom)]
        sdf = self.root / paths['sdf'].name
        for before, after in [(b'U1,IO,PA6', b'U1,IO,PX6'), (b'CHAINV=FALSE', b'CHAINV=TRUE')]:
            sdf.write_bytes(paths['sdf'].read_bytes().replace(before, after))
            trace['inputs']['sdf'] = digest(sdf)
            dump(path, trace)
            with self.subTest(after=after), self.assertRaisesRegex(ValueError, '接线'):
                self.review(self.root)
