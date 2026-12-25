"""The CLI contract includes error paths, on-disk receipts and legacy verdicts."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from proteus_compose.cli import main
from proteus_compose.pipeline import ROOT, digest


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def invoke(self, expected, *argv):
        with redirect_stdout(StringIO()) as text:
            code = main(list(map(str, argv)))
        report = json.loads(text.getvalue())
        self.assertEqual((code, report['exitCode']), (expected, expected), report.get('error'))
        self.assertEqual(report['status'], ('pass','fail','untested','untested')[expected])
        self.assertEqual(report['protocolVersion'], 1)
        self.assertTrue(report['stage'])
        if code:
            self.assertTrue(report['diagnostics'])
        for d in report['diagnostics']:
            self.assertTrue({'code','message','stage','severity','object','expected','actual','evidence'} <= d.keys())
        return report

    def test_legacy_success_and_argument_failure(self):
        ok = self.invoke(0, 'validate', ROOT/'examples/e1_key/manifest.json', '--syntax-only')
        self.assertEqual(ok['checks']['syntax']['status'], 'pass')
        self.assertEqual(ok['diagnostics'], [])
        for args in [[], ['device'], ['search','STM32','--offset','bad'], ['instrument','unknown']]:
            with self.subTest(args=args):
                r = self.invoke(1, *args)
                self.assertEqual(r['diagnostics'][0]['code'], 'CLI.ARGUMENT')

    def test_environment_not_mistaken_for_no_matches(self):
        out = self.work/'missing.json'
        report = self.invoke(2, 'search', 'STM32', '--library', self.work/'missing', '-o', out)
        self.assertEqual(json.loads(out.read_bytes()),report)
        self.assertEqual(report['diagnostics'][0]['code'], 'LIBRARY.UNAVAILABLE')
        self.assertNotIn('result', report)

    def test_reports_cannot_clobber_another_file(self):
        path = ROOT/'build/native/base/f401-native.pdsprj'
        out = self.work/'inspect.json'
        result = self.invoke(0, 'inspect', path, '-o', out)
        before = digest(out)
        self.assertEqual(json.loads(out.read_bytes()),result)
        rejected = self.invoke(1, 'extract', path, '-o', out)
        self.assertEqual(rejected['diagnostics'][0]['code'], 'OUTPUT.EXISTS')
        self.assertEqual(digest(out),before)

    def test_recover_existing_instrument_and_native_verdicts(self):
        for path in ('terminal/instrument.report.json', 'peripherals/native.report.json'):
            src = ROOT/'build/native'/path
            original = digest(src)
            result = self.invoke(0, 'diagnose', src)
            self.assertEqual(result['inputs']['report'], original)
            self.assertEqual(digest(src),original)
            self.assertEqual(result['result']['protocolVersion'],1)

    def test_legacy_mismatch_survives_normalization(self):
        src = self.work/'old.json'
        src.write_text(json.dumps(dict(command='simulate', exitCode=1, checks={'offlineFunction':'fail'},
                                      evaluation={'firstDifference': {'signal':'U1.P3','expected':'FE','actual':'FF'}})))
        out = self.work/'normalized.json'
        r = self.invoke(1, 'diagnose',src, '-o',out)
        self.assertEqual(json.loads(out.read_bytes()),r)
        diagnostic, = r['diagnostics']
        self.assertEqual((diagnostic['code'],diagnostic['object'],diagnostic['actual']),
                         ('ASSERT.MISMATCH','U1.P3','FF'))
        self.assertEqual(self.invoke(1, 'diagnose',out)['diagnostics'],r['diagnostics'])

    def test_malformed_report_is_not_evidence(self):
        src = self.work/'bad.json'
        for change in [dict(protocolVersion=True),dict(protocolVersion=2),dict(exitCode=False),
                       dict(checks=[]),dict(command=''),dict(evaluation=['bad']),dict(exitCode=8),
                       dict(protocolVersion=1, stage='x', diagnostics=[{}], status='fail')]:
            with self.subTest(change=change):
                src.write_text(json.dumps({'command':'simulate','exitCode':1, **change}))
                self.assertNotIn('result',self.invoke(1,'diagnose',src))

    def test_simulation_error_stdout_matches_saved_receipt(self):
        out = self.work/'run'
        r = self.invoke(1, 'simulate', ROOT/'examples/e1_key/manifest.json',
                        '--scenario',self.work/'missing.json','-o',out)
        self.assertEqual(json.loads((out/'simulate.report.json').read_bytes()),r)

    def test_missing_observation_is_not_a_failed_assertion(self):
        report = self.invoke(3,'trace',self.work)
        self.assertEqual(report['diagnostics'][0]['code'],'EVIDENCE.MISSING')
        self.assertEqual(report['result']['events'],[])
