"""Re-read the two 8.17 MSAA captures without access to a Windows desktop."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from proteus_compose.cli import main
from proteus_compose.native import program_file
from proteus_compose.pipeline import ROOT, EvidenceMissing, digest
from proteus_compose.probe import decode

DATA = ROOT / 'build/execution-tools'
PLAN = ROOT / 'examples/stm32f401/native/i2c-only.json'


class PassiveProbeTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root/'source'
        shutil.copytree(DATA/'probe', self.source)
        self.rows = json.loads((self.source/'probe.trace.json').read_bytes())['rows']

    def replay(self, code=0, *flags, dest='review'):
        out = self.root/dest
        args = ['probe', str(self.source/'f401-native.pdsprj'), '--plan', str(PLAN),
                '--replay', str(self.source), '-o', str(out), *flags]
        with redirect_stdout(StringIO()) as text:
            actual = main(args)
        report = json.loads(text.getvalue())
        self.assertEqual((actual, report['exitCode']), (code, code), report.get('error'))
        self.assertEqual(report, json.loads((out/'probe.report.json').read_bytes()))
        return report

    def test_capture_and_assertion_have_separate_verdicts(self):
        before = {p.name: digest(p) for p in self.source.iterdir()}
        observed = self.replay()
        event, = observed['result']['events']
        self.assertEqual((event['summary'], event['address7'], event['direction']), ('S 78 N P', 60, 'write'))
        self.assertEqual(event['pins'], {'SCL': 'U1.PB6', 'SDA': 'U1.PB7'})
        self.assertFalse(event['addressAck'])
        self.assertEqual([b['sda'] for b in event['bytes'][0]['bits']], [0,1,1,1,1,0,0,0,1])
        self.assertEqual((event['atUs'], event['endUs']), (120034, 120242))
        self.assertFalse(observed['result']['continuous'])
        checked = self.replay(1, '--expect-ack', dest='checked')
        self.assertEqual(checked['checks'], {'nativeSdf':'pass', 'transaction':'pass', 'ack':'fail'})
        diagnostic, = checked['diagnostics']
        self.assertEqual((diagnostic['code'], diagnostic['object'], diagnostic['actual']),
                         ('ASSERT.MISMATCH','SDA','NACK'))
        self.assertEqual(diagnostic['evidence']['firstDifference']['atUs'], 120212)
        self.assertEqual(before, {p.name: digest(p) for p in self.source.iterdir()})

    def test_independent_ack_record(self):
        event = decode(json.loads((DATA/'ack/measured.json').read_bytes()))
        self.assertEqual([b['value'] for b in event['bytes']], [0x78,0,0xae,0xd5,0x80,0xa8])
        self.assertTrue(all(b['ack'] and len(b['bits']) == 9 and b['bits'][8]['sda'] == 0 for b in event['bytes']))

    def test_incomplete_samples_never_pass(self):
        for n in (0, 1, 4, 11, 12, 13, 14):
            with self.subTest(at=n), self.assertRaises(EvidenceMissing):
                decode(self.rows[:n])
        for n in (3, 5, 11):
            with self.subTest(missing=n), self.assertRaises(EvidenceMissing):
                decode(self.rows[:n]+self.rows[n+1:])

    def test_contradictory_aggregate_clock_or_wire_value(self):
        for pos, a, b in [(0, '78 N','79 N'), (3, '120.054','120.001'), (6,'120.114','120.060'),
                          (5,'SDA=1 (WHI)','SDA=0 (WLO)'), (11,'(WHI)','(WLO)'),
                          (11,'SDA=1 (WHI)','SDA=0 (SLO)'), (14,'120.242','120.299')]:
            rows = [r.copy() for r in self.rows]
            rows[pos]['text'] = rows[pos]['text'].replace(a, b)
            with self.subTest(row=pos), self.assertRaises(ValueError):
                decode(rows)

    def test_replay_binds_original_artifacts_and_transaction_number(self):
        self.replay(1, '--transaction', '1', dest='wrongindex')
        for filename in ('f401-native.SDF','instrument.png','probe.trace.json','native.hex'):
            file = self.source/filename
            raw = file.read_bytes()
            with self.subTest(file=filename):
                file.write_bytes(raw + b' ')
                report = self.replay(1, dest=filename)
                self.assertNotEqual(report['checks'].get('transaction'), 'pass')
                file.write_bytes(raw)

    def test_missing_originals_are_not_a_nack(self):
        (self.source/'instrument.png').unlink()
        report = self.replay(3, '--expect-ack')
        self.assertEqual(report['status'], 'untested')
        self.assertEqual(report['diagnostics'][0]['code'], 'EVIDENCE.MISSING')

    def test_firmware_must_be_a_unique_adjacent_program(self):
        project = self.root/'bad.pdsprj'
        (self.root/'native.hex').write_bytes(b'example')
        for contents in (None, b'{PROGRAM=../native.hex}', b'{PROGRAM=Z:\\native.hex}',
                         b'{PROGRAM=native.hex}{PROGRAM=native.hex}'):
            with ZipFile(project, 'w') as archive:
                archive.writestr('ROOT.DSN' if contents else 'other', contents or b'')
            with self.subTest(payload=contents), self.assertRaises(ValueError):
                program_file(project)
