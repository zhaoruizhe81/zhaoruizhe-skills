"""The public command, source binding and acquisition boundary without a simulator."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proteus_compose import cli, simulation as sim, ucsim_backend as backend
from proteus_compose.ucsim import Incomplete, parse_vcd


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / 'examples/e1_key'
MANIFEST = EXAMPLE / 'manifest.json'


class Acquisition(unittest.TestCase):
    def test_read_counter_and_missing_sample(self):
        wave = ('$timescale 1ps $end\n$var wire 32 ! sample $end\n$enddefinitions $end\n'
                f'#0\n$dumpvars\nb{0:032b} !\n$end\n#1000000\nb{0x1fd:032b} !\n'
                f'#2000000\nb{0x2fd:032b} !\n#3000000\n')
        self.assertEqual(parse_vcd(wave, 3, ['sample'])['sample'], [[0, '00'], [1, 'FD'], [2, 'FD']])
        with self.assertRaises(Incomplete):
            parse_vcd(wave.replace(f'{0x2fd:032b}', f'{0x3fd:032b}'), 3, ['sample'])

    def test_zero_time_and_batch_drive(self):
        batches = [{'atMs': 0, 'value': 252, 'indices': [0, 1]}, {'atMs': 100, 'value': 254, 'indices': [2]}]
        commands = backend._commands(batches, 300)
        self.assertEqual([s for s in commands if s.startswith(('step', 'set hw'))],
                         ['set hw port[1] 0xfc', 'step 100 ms', 'set hw port[1] 0xfe', 'step 200 ms'])
        spec = {'actions': [{'key': k} for k in ('K1', 'K2', 'K2')]}
        data = {'signals': {'port1_value': [[0, 'FF'], [0, 'FC'], [100003, 'FE']],
                            'port3_value': [[0, 'FF']]}, 'stopUs': [0, 100003, 300004]}
        records = backend._observations(data, ['FC FC FF', 'FE FE FF'], batches, spec['actions'])['actions']
        self.assertTrue(all(a['confirmed'] for a in records))
        self.assertEqual([a['atUs'] for a in records], [0, 0, 100003])
        for reading in ('FF FE FF', 'FE FE FE', 'FE FF FF'):
            events = backend._observations(data, ['FC FC FF', reading], batches, spec['actions'])['actions']
            self.assertFalse(events[-1]['confirmed'])
        data['signals']['port1_value'].pop()
        events = backend._observations(data, ['FC FC FF', 'FE FE FF'], batches, spec['actions'])['actions']
        self.assertFalse(events[-1]['confirmed'])

    def test_all_published_examples_validate(self):
        files = list((EXAMPLE / 'scenarios').glob('*.json'))
        self.assertEqual(len(files), 10)
        for path in files:
            with self.subTest(path=path):
                sim.load_scenario(path, sim.load_manifest(MANIFEST))


class PublicCLI(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.case = self.root / 'hold.json'
        self.spec = {'schemaVersion': 1, 'name': 'hold', 'durationMs': 10, 'actions': [],
                     'expect': [{'signal': 'U1.P3', 'fromMs': 0, 'untilMs': 10, 'holds': 'FF'}]}
        self.case.write_text(json.dumps(self.spec), encoding='utf-8')

    def invoke(self, name, *args, status=0):
        cmd = ['simulate', str(MANIFEST), '--scenario', str(self.case), '-o', str(self.root / name), *map(str, args)]
        with contextlib.redirect_stdout(io.StringIO()) as stdout:
            code = cli.main(cmd)
        result = json.loads(stdout.getvalue())
        self.assertEqual(code, status, result)
        self.assertEqual(result['exitCode'], code)
        return result

    def original(self):
        trace = {'endUs': 10001, 'readWindows': [], 'actions': [], 'reads': [],
                 'signals': {'U1.P1': [[0, 'FF']], 'U1.P3': [[0, 'FF']]}}
        with patch.object(backend, 'identify', return_value={}), patch.object(backend, 'calibrate', return_value={}), \
                patch.object(backend.UcsimEngine, 'capture', return_value=trace):
            return self.invoke('source', '--sim', self.case)

    def test_replay_rejudges_and_requires_same_trace_and_inputs(self):
        initial = self.original()
        directory = self.root / 'source'
        saved = directory / 'simulate.report.json'
        saved.write_text(json.dumps(dict(initial, evaluation={'status': 'fail'})), encoding='utf-8')
        with patch.object(backend, 'identify', side_effect=AssertionError('must not start')):
            result = self.invoke('review', '--replay', directory)
            self.assertEqual(result['evaluation'], initial['evaluation'])
            self.assertEqual(result['checks']['function'], 'untested')
            self.assertEqual(result['checks']['calibration'], 'untested')
            self.invoke('different', '--replay', directory, '--hex', EXAMPLE / 'firmware/constant.hex', status=3)
            self.case.write_text(json.dumps(dict(self.spec, name='change')), encoding='utf-8')
            self.invoke('changed', '--replay', directory, status=3)
            self.case.write_text(json.dumps(self.spec), encoding='utf-8')
            (directory / 'trace.jsonl').write_bytes(b'')
            self.invoke('short', '--replay', directory, status=3)

    def test_no_overwrite_missing_engine_and_invalid_spec(self):
        missing = self.root / 'missing'
        self.invoke('first', '--sim', missing, status=2)
        file = self.root / 'first/simulate.report.json'
        before = file.read_bytes()
        self.invoke('first', '--sim', missing, status=2)
        self.assertEqual(before, file.read_bytes())
        self.case.write_text('{}', encoding='utf-8')
        result = self.invoke('invalid', '--sim', missing, status=1)
        self.assertEqual(result['stage'], 'input')
        self.assertEqual(result['checks']['offlineExecution'], 'untested')
