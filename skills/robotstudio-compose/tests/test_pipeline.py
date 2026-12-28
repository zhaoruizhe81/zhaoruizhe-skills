import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))

import pipeline
from compile_plan import digest
from evidence import fingerprints
from planning import load


PLAN = ROOT/'examples/single.json'


class Pipeline(unittest.TestCase):
    def test_powershell_5_uses_its_own_modules(self):
        with patch.dict('os.environ', {'PSModulePath': 'pwsh7', 'TEMP': 'kept'}):
            env = pipeline.shell_env(RSQ_PID='1')
            self.assertNotIn('PSMODULEPATH', {k.upper() for k in env})
            self.assertEqual((env['TEMP'], env['RSQ_PID']), ('kept', '1'))
            self.assertEqual(pipeline.os.environ['PSModulePath'], 'pwsh7')

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.out = self.root/'run'

    def report(self):
        return load(self.out/'run.json')

    def test_staged_is_not_delivered_and_cannot_be_reused(self):
        with patch('pipeline.subprocess.run') as process:
            result = pipeline.run(PLAN, self.out)
            with self.assertRaises(FileExistsError):
                pipeline.run(PLAN, self.out)
            process.assert_not_called()
        self.assertEqual(self.report(), result)
        self.assertTrue(result['ok'])
        self.assertEqual(result['status'], 'staged')
        self.assertFalse(result['delivered'])
        self.assertEqual(digest(self.out/'first/plan.json'), digest(PLAN))
        for name, row in result['stages'].items():
            self.assertEqual(row['status'], 'pass' if name in ('preflight', 'generate') else 'pending')

    def test_bad_plan_keeps_preflight_failure(self):
        bad = self.root/'bad.json'
        bad.write_text('{}', encoding='utf-8')
        with self.assertRaises(ValueError):
            pipeline.run(bad, self.out)
        report = self.report()
        self.assertEqual(report['failed'], 'preflight')
        self.assertEqual(report['stages']['preflight']['status'], 'fail')
        self.assertEqual(report['stages']['generate']['status'], 'skipped')
        self.assertFalse((self.out/'first').exists())

    def test_missing_evidence_cannot_use_flat_files_or_pending_manifest(self):
        source = self.root/'source'
        (source/'first').mkdir(parents=True)
        for name in ('first.json', 'first/first.manifest.json.tmp', 'unrelated.rspag'):
            (source/name).touch()
        with patch('pipeline.checks.package') as package, patch('pipeline.subprocess.run') as process:
            report = pipeline.run(PLAN, self.out, evidence=source)
            package.assert_not_called()
            process.assert_not_called()
        self.assertEqual(report, self.report())
        self.assertFalse(report['ok'] or report['delivered'])
        self.assertEqual(report['status'], 'pending')
        for key, file in [('verify', 'SingleMove.rspag'), ('first', 'first/first.manifest.json'),
                          ('first', 'first/first.json'), ('reopened', 'reopened/build.log')]:
            self.assertIn(str(source/file), report['stages'][key]['missing'])
        self.assertFalse((self.out/'delivery.zip').exists())

    @patch('pipeline.sys', platform='win32')
    @patch('pipeline.subprocess.run')
    def test_doctor_failure_stops_before_launch(self, process, _platform):
        process.return_value.returncode = 1
        report = pipeline.run(PLAN, self.out, install=self.root)
        self.assertEqual(process.call_count, 1)
        self.assertIn('-Doctor', process.call_args.args[0])
        self.assertEqual(report['failed'], 'doctor')
        self.assertEqual(report['stages']['first']['status'], 'skipped')
        self.assertFalse(report['ok'] or report['delivered'])

    def test_wait_requires_published_manifest(self):
        directory = self.root/'first'
        directory.mkdir()
        (directory/'first.json').touch()
        (directory/'build.log').write_text('Recorded first')
        tmp = directory/'first.manifest.json.tmp'
        tmp.write_text('{"run":"published"}')
        with self.assertRaisesRegex(TimeoutError, 'first.manifest.json'):
            pipeline._wait(directory, 0)
        with patch('pipeline.time.sleep', side_effect=lambda _: tmp.rename(directory/'first.manifest.json')):
            self.assertEqual(pipeline._wait(directory, float('inf')), {'run': 'published'})

    @patch('pipeline.sys', platform='win32')
    @patch('pipeline._script')
    @patch('pipeline.subprocess.run')
    def test_launch_mismatch_and_failed_close_stop_before_reopening(self, close, script, _platform):
        def launch(folder, install, timeout, doctor=False):
            if doctor:
                return {'launchable': True}
            stage = load(folder/'stage.json')
            record = dict(run=stage['run'], mode='first', pid=123,
                          started='2026-01-01T00:00:00.0000000Z', stage=digest(folder/'stage.json'))
            if mismatch:
                record['run'] = 'other'
            (folder/'launch.json').write_text(json.dumps(record))
            (folder/'first.json').touch()
            (folder/'build.log').touch()
            (folder/'first.manifest.json').write_text(json.dumps(dict(record, workspace=str(folder))))

        script.side_effect = launch
        close.return_value.returncode = 1
        close.return_value.stderr = 'CloseMainWindow failed'
        for mismatch in (True, False):
            with self.subTest(mismatch=mismatch):
                self.out = self.root/str(mismatch)
                with self.assertRaisesRegex(ValueError if mismatch else RuntimeError,
                                            '身份不符' if mismatch else 'CloseMainWindow'):
                    pipeline.run(PLAN, self.out, install=self.root, timeout=1)
                self.assertEqual(close.call_count, 0 if mismatch else 1)
                self.assertEqual(self.report()['stages']['first']['close'], 'skipped' if mismatch else 'fail')
                self.assertFalse((self.out/'reopened').exists())

    def fixture(self):
        source = self.root/'source'
        source.mkdir()
        candidate = source/'SingleMove.rspag'
        candidate.write_bytes(b'fixture')
        meta = dict(ok=True, plan=digest(PLAN), package=digest(candidate), controllers=['PickVC'], parts=1, legacy=False)
        verdict = dict(ok=True)
        for mode in ('first', 'reopened'):
            directory = source/mode
            directory.mkdir()
            trace, log = directory/(mode+'.json'), directory/'build.log'
            trace.write_text('{}')
            log.write_text(mode)
            manifest = dict(meta, mode=mode, run=mode, station='SingleMove', trace=digest(trace), log=digest(log))
            (directory/(mode+'.manifest.json')).write_text(json.dumps(manifest))
            verdict[mode] = dict(ok=True, run=mode, plan=meta['plan'], package=meta['package'],
                                 sha256=manifest['trace'], session=manifest, trace_file=str(trace),
                                 files=fingerprints(trace, mode))
        return source, candidate, meta, verdict

    def test_local_verdict_requires_package_approval(self):
        source, candidate, meta, verdict = self.fixture()
        with (patch('pipeline.checks.verify', return_value=meta) as verify,
              patch('pipeline.checks.accept', side_effect=lambda p, m, t, role: verdict[role]),
              patch('pipeline.checks.diff', return_value=verdict) as diff,
              patch('pipeline.checks.package', wraps=pipeline.checks.package) as package):
            for approved in (False, True):
                with self.subTest(approved=approved):
                    meta['legacy'] = not approved
                    self.out = self.root/str(approved)
                    report = pipeline.run(PLAN, self.out, evidence=source)
                    self.assertEqual(verify.call_args.args[-1], candidate)
                    self.assertEqual(diff.call_args.args[-2:], (source/'first/first.json', source/'reopened/reopened.json'))
                    self.assertEqual(package.call_args.args[-2], candidate)
                    self.assertEqual(self.report(), report)
                    dest = self.out/'delivery.zip'
                    self.assertEqual((report['delivered'], report['ok'], dest.exists()), (approved,)*3)
                    if approved:
                        self.assertEqual(report['stages']['package']['result']['file'], str(dest))
                        with ZipFile(dest) as z:
                            self.assertEqual(z.read(candidate.name), candidate.read_bytes())
                    else:
                        self.assertEqual(report['status'], 'pending')
                        self.assertEqual(report['stages']['package']['status'], 'pending')
                        self.assertTrue(report['stages']['package']['reason'])

    def test_unpublished_archive_is_cleaned_on_change_or_exception(self):
        source, _, meta, verdict = self.fixture()
        original = pipeline.checks.package

        def package(*args):
            result = original(*args)
            self.assertTrue(args[-1].is_file())
            if fault == 'error':
                raise OSError('归档中断')
            if fault == 'conflict':
                (self.out/'delivery.zip').write_bytes(b'other writer')
            else:
                (source/'reopened/reopened.json').write_bytes(b'{ }')
            return result

        with (patch('pipeline.checks.verify', return_value=meta),
              patch('pipeline.checks.accept', side_effect=lambda p, m, t, role: verdict[role]),
              patch('pipeline.checks.diff', return_value=verdict),
              patch('pipeline.checks.package', side_effect=package)):
            for fault, error in [('error', OSError), ('conflict', FileExistsError), ('trace', ValueError)]:
                self.out = self.root/fault
                with self.subTest(fault=fault):
                    with self.assertRaises(error):
                        pipeline.run(PLAN, self.out, evidence=source)
                    expected = {'run.json'}
                    if fault == 'conflict':
                        self.assertEqual((self.out/'delivery.zip').read_bytes(), b'other writer')
                        expected.add('delivery.zip')
                    self.assertEqual({p.name for p in self.out.iterdir()}, expected)
                    self.assertFalse(self.report()['delivered'])


@unittest.skipUnless(os.getenv('RSQ_TEST_INTEGRATION'), '需要 shared 和 w 的原生采集记录')
class NativePipeline(unittest.TestCase):
    cases = [('shared', 'shared.json', 'SharedCell.rspag'), ('w', 'cad/cad.json', 'CadBlock.rspag')]

    def test_unchanged_evidence_publishes_exact_candidate(self):
        for folder, example, name in self.cases:
            with self.subTest(folder=folder), TemporaryDirectory() as tmp:
                source = Path(os.environ['RSQ_TEST_INTEGRATION'])/folder
                out = Path(tmp)/'review'
                report = pipeline.run(ROOT/'examples'/example, out, evidence=source)
                self.assertTrue(report['delivered'], report)
                self.assertEqual({p.name for p in out.iterdir()}, {'run.json', 'delivery.zip'})
                with ZipFile(out/'delivery.zip') as archive:
                    self.assertEqual(archive.read(name), (source/name).read_bytes())

    def test_changes_after_diff_and_after_packaging_block_publication(self):
        for hook, (folder, example, name) in zip(('diff', 'package'), self.cases):
            original = getattr(pipeline.checks, hook)
            for relative in ('reopened/reopened.json', 'first/first.json', 'first/build.log', 'reopened/build.log',
                             'first/first.manifest.json', 'reopened/reopened.manifest.json',
                             'first/launch.json', 'reopened/launch.json', 'first/stage.json', 'reopened/stage.json',
                             name, 'plan.json'):
                with self.subTest(hook=hook, path=relative), TemporaryDirectory() as tmp:
                    source = shutil.copytree(Path(os.environ['RSQ_TEST_INTEGRATION'])/folder, Path(tmp)/'copy')
                    plan, out = source/'plan.json', Path(tmp)/'review'
                    shutil.copyfile(ROOT/'examples'/example, plan)
                    if folder == 'w':
                        shutil.copyfile(ROOT/'examples/cad/block.stp', source/'block.stp')
                    target = source/relative

                    def change_after_check(*args):
                        result = original(*args)
                        self.assertTrue(result['ok'], result)
                        if hook == 'package':
                            self.assertTrue(args[-1].is_file())
                        if relative in ('first/launch.json', 'reopened/stage.json', 'first/build.log'):
                            target.unlink()
                        else:
                            target.write_bytes(b'{}')
                        return result

                    with patch.object(pipeline.checks, hook, change_after_check), self.assertRaises(ValueError):
                        pipeline.run(plan, out, evidence=source)
                    report = load(out/'run.json')
                    self.assertFalse(report['ok'] or report['delivered'])
                    self.assertEqual(report['failed'], 'package')
                    self.assertIn(target.name, report['stages']['package']['reason'])
                    self.assertEqual({p.name for p in out.iterdir()}, {'run.json'})
