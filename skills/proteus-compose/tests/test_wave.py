"""Exercise native copies and event archives without starting Proteus."""

from bisect import bisect_right
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from proteus_compose.cli import main
from proteus_compose.digital_wave import read_vcd
from proteus_compose.instruments import read_json
from proteus_compose.pipeline import ROOT, digest
from proteus_compose.wave import MODEL, MODEL_SHA256


ARCHIVE = ROOT / 'build/wave'
PLANS = ROOT / 'examples/wave'
PROJECTS = {
    'counter': ROOT / 'build/general/out/counter/counter.pdsprj',
    'e1_key': ROOT / 'build/220/e1_key.pdsprj',
    'board_blink': ROOT / 'build/stm32/out/board_blink/board_blink.pdsprj',
    'f401': ROOT / 'build/native/base/f401-native.pdsprj',
    'combined': ROOT / 'build/execution-tools/combined/f401-native.pdsprj',
}


class WaveTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def cli(self, *args, code=0):
        with redirect_stdout(StringIO()) as stdout:
            actual = main(list(map(str, args)))
        data = json.loads(stdout.getvalue())
        self.assertEqual((actual, data['exitCode']), (code, code), data.get('error'))
        if 'reportPath' in data:
            self.assertEqual(read_json(data['reportPath']), data)
        if code:
            self.assertTrue(data['diagnostics'])
        return data

    def replay(self, name, *, folder=None, plan=None, out=None, code=0):
        folder = folder or ARCHIVE / name
        out = out or self.root / name
        paths = [*folder.iterdir(), PROJECTS[name], plan or PLANS / f'{name}.json']
        signatures = {p: digest(p) for p in paths if p.is_file()}
        data = self.cli('wave', paths[-2], '--plan', paths[-1], '--replay', folder, '-o', out, code=code)
        self.assertEqual(signatures, {p: digest(p) for p in signatures})
        if code:
            self.assertFalse((out / 'wave.vcd').exists())
            return data
        self.assertEqual(data['source'], 'replay')
        self.assertEqual(data['stage'], 'complete')
        self.assertEqual(Path(data['reportPath']), out / 'wave.report.json')
        for key in ('nativeSdf', 'execution', 'capture', 'function'):
            self.assertEqual(data['checks'][key], 'untested')
        for key in ('sdfComparison', 'readback', 'waveform'):
            self.assertEqual(data['checks'][key], 'pass')
        vcd = out / 'wave.vcd'
        self.assertEqual(digest(vcd), digest(folder / 'wave.vcd'))
        self.assertEqual(data['traceSha256'], digest(vcd))
        signals, start, end = read_vcd(vcd.read_text(encoding='utf-8'))
        summary = data['result']['summary']
        self.assertEqual((start, end), (summary['startPs'], summary['endPs']))
        return signals, summary['channels']

    def test_counter_separate_groups_and_narrow_reset(self):
        self.assertEqual(digest(MODEL), MODEL_SHA256)
        signals, stats = self.replay('counter')
        self.assertEqual((stats['clock']['frequencyHz'], stats['clock']['dutyPercent']), (2, 50))
        self.assertEqual(signals['clock'][1], [250_000_000_000, '1'])
        self.assertEqual(signals['q0'][1][0] - signals['clock'][1][0], 13_000)
        self.assertEqual(signals['reset_n'][1:], [[3_250_000_023_000, '0'], [3_250_000_052_000, '1']])

    def test_eight_active_low_leds_in_order(self):
        signals, _ = self.replay('e1_key')
        previous = 0
        for i in range(1, 9):
            rows = signals[f'led{i}_n']
            self.assertEqual([v for t, v in rows], ['1', '0', '1'])
            self.assertGreater(rows[1][0], previous)
            previous = rows[2][0]

    def test_board_window_and_hidden_rail(self):
        signals, stats = self.replay('board_blink')
        self.assertEqual(signals['ground'], [[100_000_000_000, '0']])
        self.assertEqual(signals['supply'], [[100_000_000_000, '1']])
        self.assertEqual(stats['ground']['lowPs'], 1_500_000_000_000)
        self.assertEqual(stats['led_n']['periodPs'], 500_000_000_000)

    def test_f401_pwm_uart_and_ninth_bit(self):
        signals, stats = self.replay('f401')
        pwm = stats['pwm']
        self.assertEqual((pwm['initial'], pwm['cycleCount'], pwm['periodPs'], pwm['highWidthPs']),
                         ('z', 16, 19_999_000_000, 1_500_000_000))
        self.assertAlmostEqual(pwm['dutyPercent'], 150_000 / 19_999)
        # Decode the measured line at the centres of independent 9600 8N1 frames.
        times, levels = zip(*signals['tx'])
        message = bytearray()
        stop = 0
        for i, t in enumerate(times):
            if not i or levels[i-1:i+1] != ('1', '0') or t < stop:
                continue
            bits = ''.join(levels[bisect_right(times, t + (2*b+1)*10**12 // 19200) - 1] for b in range(10))
            self.assertEqual(bits[0] + bits[-1], '01')
            message.append(int(bits[1:9][::-1], 2))
            stop = t + 19*10**12 // 19200
        self.assertEqual(bytes(message), b'F401 NATIVE HSI16\r\n')
        times, levels = zip(*signals['sda'])
        edges = [t for t, v in signals['scl'][1:] if v == '1']
        self.assertEqual(''.join(levels[bisect_right(times, t)-1] for t in edges[:9]), '011110001')
        self.assertEqual(edges[8], 120_211_888_210)

    def test_injected_copies_match_four_reopened_native_netlists(self):
        for name, parts, nets in [('counter', 5, 10), ('e1_key', 30, 50), ('combined', 24, 94), ('i2c', 23, 94)]:
            with self.subTest(name=name):
                src = PROJECTS['f401' if name == 'i2c' else name]
                plan = (ROOT / 'examples/stm32f401/native/i2c.json' if name == 'i2c'
                        else PLANS / f'{name}.inject.json')
                folder = ARCHIVE / f'{name}-injection'
                sdf = folder / src.with_suffix('.SDF').name
                native = read_json(folder / 'instrument.report.json')
                self.assertEqual(native['checks']['nativeSdf'], 'pass')
                self.assertTrue(native['result']['sdfBound'])
                self.assertEqual(native['result']['sdfSha256'], digest(sdf))
                self.assertEqual(native['result']['projectSha256'], digest(folder / src.name))
                self.assertEqual(native['inputs'], {'project': digest(src), 'plan': digest(plan)})
                data = self.cli('instrument', 'inject', src, '--plan', plan, '--sdf', sdf, '-o', self.root / name)
                self.assertEqual(data['checks']['nativeSdf'], 'untested')
                self.assertEqual(data['checks']['sdfComparison'], 'pass')
                self.assertEqual(data['result']['instruments'], native['result']['instruments'])
                after = data['result']['after']
                self.assertEqual((after['components'], after['nets']), (parts, nets))

    def test_missing_or_truncated_group_is_incomplete_even_with_matching_hash(self):
        for fault in ('absent', 'noEnd', 'overflow', 'missingVcd'):
            with self.subTest(fault=fault):
                folder = shutil.copytree(ARCHIVE / 'counter', self.root / fault)
                raw = folder / 'group-01.raw'
                if fault == 'absent':
                    raw.unlink()
                elif fault == 'missingVcd':
                    (folder / 'wave.vcd').unlink()
                else:
                    raw.write_bytes(raw.read_bytes().split(b'END ')[0] + (b'OVERFLOW\n' if fault == 'overflow' else b''))
                    path = folder / 'wave.report.json'
                    receipt = read_json(path)
                    receipt['binding']['raw'][raw.name] = digest(raw)
                    path.write_text(json.dumps(receipt), encoding='utf-8')
                data = self.replay('counter', folder=folder, out=self.root / (fault + '-out'), code=3)
                self.assertEqual(data['checks']['waveform'], 'untested')

    def test_inconsistent_evidence_never_publishes_a_trace(self):
        for fault in ('raw', 'extra', 'vcd', 'sdf', 'firmware', 'origin', 'model', 'capture', 'binding', 'summary', 'pins'):
            with self.subTest(fault=fault):
                folder = shutil.copytree(ARCHIVE / 'f401', self.root / fault)
                path = folder / 'wave.report.json'
                receipt = read_json(path)
                result = receipt['result']
                if fault == 'sdf':
                    sdf = folder / 'f401-native.SDF'
                    sdf.write_bytes(sdf.read_bytes().replace(b'PRQGROUP=0', b'PRQGROUP=1'))
                    receipt['binding']['sdfSha256'] = digest(sdf)
                elif fault == 'origin':
                    receipt['source'] = 'replay'
                elif fault == 'capture':
                    receipt['checks']['capture'] = 'untested'
                elif fault == 'model':
                    receipt['binding']['modelSha256'] = '0' * 64
                elif fault == 'binding':
                    result['sdfBound'] = False
                elif fault == 'summary':
                    result['summary']['channels']['pwm']['edgeCount'] += 1
                elif fault == 'pins':
                    result['instruments'][0]['targets']['A']['endpoint'] = 'U1.PA3'
                else:
                    names = dict(raw='group-00.raw', extra='group-02.raw', vcd='wave.vcd', firmware='native.hex')
                    with (folder / names[fault]).open('ab') as stream:
                        stream.write(b'\n')
                path.write_text(json.dumps(receipt), encoding='utf-8')
                data = self.replay('f401', folder=folder, out=self.root / (fault + '-out'), code=1)
                if fault == 'sdf':
                    self.assertEqual(data['checks']['sdfComparison'], 'fail')

    def test_bad_plan_or_wrong_source(self):
        plan = self.root / 'plan.json'
        for value in ({'channels': {}}, {'startPs': True}, {'endPs': 0}, {'endPs': 1.2},
                      {'channels': {'clock': '@LOCAL.X'}}, {'channels': {' x': 'NET_0001'}}, {'moddll': 'test'}):
            with self.subTest(value=value):
                plan.write_text(json.dumps(read_json(PLANS / 'counter.json') | value), encoding='utf-8')
                data = self.replay('counter', plan=plan, code=1)
                self.assertEqual(data['stage'], 'plan')
        data = self.replay('counter', folder=ARCHIVE / 'f401', code=1)
        self.assertEqual(data['stage'], 'binding')

    def test_normal_instruments_do_not_accept_model_override(self):
        data = read_json(PLANS / 'counter.inject.json')
        data['instruments'][0]['config']['MODDLL'] = MODEL.name
        plan = self.root / 'plan.json'
        plan.write_text(json.dumps(data), encoding='utf-8')
        out = self.root / 'instrument'
        self.cli('instrument', 'inject', PROJECTS['counter'], '--plan', plan, '-o', out, code=1)
        self.assertFalse(out.exists())
