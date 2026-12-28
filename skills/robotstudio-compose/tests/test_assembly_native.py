"""Raw RobotStudio 6.08 measurements and independent import of a mechanism package."""

import importlib.util
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load

NUMPY = importlib.util.find_spec('numpy') is not None
MJ = importlib.util.find_spec('mujoco') is not None
if NUMPY:
    from robotics import assembly_native as native
    from robotics import machine
    from robotics.project import encode, file_digest, sha

RECORDS = os.environ.get('RSQ_TEST_ASSEMBLY')
PLAN = ROOT / 'examples' / 'mechanisms' / 'gauge.json'


@unittest.skipUnless(NUMPY, '需要 NumPy')
class Staging(unittest.TestCase):
    def test_precheck_and_empty_output(self):
        raw = load(PLAN)
        args = SimpleNamespace(command='build', install=None, plan=PLAN)
        with tempfile.TemporaryDirectory() as directory:
            args.out = Path(directory) / 'first'
            with patch.object(native, '_precheck', side_effect=ValueError('collision')):
                with self.assertRaisesRegex(ValueError, 'collision'):
                    native.dispatch(args, raw, PLAN.read_bytes())
            self.assertFalse(args.out.exists())
            a, p, tr, payload = native.prepare(raw, PLAN.read_bytes(), PLAN.parent)
            staged = native.stage(args.out, PLAN.read_bytes(), payload)
            self.assertFalse(staged['delivered'])
            self.assertEqual(staged['recipe'], file_digest(args.out / 'recipe.json'))
            self.assertIn('RSQ_Hold', (args.out / 'Contract.cs').read_text())
            self.assertEqual(
                [x['q'] for x in load(args.out / 'recipe.json')['frames']],
                [x['q'] for x in tr['frames']],
            )
            with self.assertRaises(FileExistsError):
                native.stage(args.out, PLAN.read_bytes(), payload)

    def test_clock_and_program_limits(self):
        raw = load(PLAN)
        raw.update(dt=0.005)
        with self.assertRaisesRegex(ValueError, '10 ms'):
            native.prepare(raw, encode(raw), PLAN.parent)
        raw = load(PLAN)
        raw['checks'][-1]['maximum'] = 1
        with self.assertRaisesRegex(ValueError, '预检'):
            native.prepare(raw, encode(raw), PLAN.parent)


@unittest.skipUnless(RECORDS and NUMPY, '需要 RSQ_TEST_ASSEMBLY 及 NumPy')
class NativeMechanism(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(RECORDS) / 'gauge'
        cls.package = cls.root / 'SwingGauge.rspag'
        cls.source = PLAN.read_bytes()
        cls.a, cls.p, cls.tr, cls.payload = native.prepare(load(PLAN), cls.source, PLAN.parent)
        cls.meta = native.verify(cls.package, cls.payload)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def accept(self, path, mode):
        return native.accept(self.a, self.p, self.tr, self.source, self.meta, path, mode)

    def options(self, evidence):
        return SimpleNamespace(
            install=None, evidence=evidence, plan=PLAN, backend=None, out=self.d / 'proof', timeout=None
        )

    def test_measured_two_sessions(self):
        result = native.run(self.options(self.root), self.a, self.p, self.tr, self.source, self.payload)
        self.assertTrue(result['delivered'], result.get('first_unmet'))
        for stage in result['stages'].values():
            proof = stage['proof']
            self.assertEqual(
                (proof['frames'], proof['duration'], proof['guard_samples']), (164, 8.15, 2)
            )
            self.assertEqual(len(proof['checks']), 12)
            self.assertLess(max(proof['peaks'].values()), 1e-8)
        with zipfile.ZipFile(result['archive']['path']) as z:
            self.assertEqual(set(z.namelist()), {'SwingGauge.rspag', '打开说明.txt'})
            self.assertEqual(sha(z.read(self.package.name)), self.meta['package'])

    def test_trajectory_tampering_even_after_rehashing(self):
        mode = 'reopened'
        tr = load(self.root / mode / (mode + '.json'))
        dest = self.d / mode
        shutil.copytree(self.root / mode, dest)
        path = dest / 'reopened.json'
        manifest = dest / 'reopened.manifest.json'
        m = load(manifest)
        for key in (
            'types',
            'limits',
            'index',
            'ms',
            'q',
            'signals',
            'tools',
            'links',
            'guards',
            'readback',
            'name',
        ):
            data = deepcopy(tr)
            f = data['frames'][50]
            if key == 'types':
                data[key].reverse()
            if key == 'limits':
                data[key][0][0] -= 1
            if key == 'index':
                f[key] -= 1
            if key == 'ms':
                f[key] += 3
            if key == 'q':
                f[key][0] += 0.02
            if key == 'signals':
                f[key]['Fault'] = True
            if key in ('tools', 'links'):
                next(iter(f[key].values()))[3] += 0.001
            if key in ('guards', 'readback'):
                guards = next(row['guards'] for row in data['frames'] if row['guards'])
                if key == 'guards':
                    guards.clear()
                else:
                    guards[0]['actual'] += 0.1
            if key == 'name':
                data[key] += '2'
            path.write_bytes(encode(data))
            manifest.write_bytes(encode(dict(m, trace=file_digest(path))))
            with self.subTest(field=key):
                rejected = self.accept(path, mode)
                self.assertFalse(rejected['ok'])
                self.assertNotIn('摘要', rejected['first_unmet']['reason'])

    def test_no_publish_on_reused_launch(self):
        evidence = self.d / 'evidence'
        shutil.copytree(self.root, evidence)
        shutil.copyfile(evidence / 'first' / 'launch.json', evidence / 'reopened' / 'launch.json')
        args = self.options(evidence)
        result = native.run(args, self.a, self.p, self.tr, self.source, self.payload)
        self.assertFalse(result['ok'])
        self.assertEqual(result['first_unmet']['stage'], 'reopened')
        self.assertFalse((args.out / 'delivery.zip').exists())
        self.assertEqual(load(args.out / 'run.json')['status'], 'failed')

    def test_reopen_uses_only_packaged_driver(self):
        stage = native.stage(self.d / 'clean', self.source, self.payload, self.package)
        self.assertEqual(stage['component'], self.meta['component'])
        self.assertEqual(file_digest(self.d / 'clean' / 'candidate.rspag'), file_digest(self.package))
        names = {f.name for f in (self.d / 'clean').iterdir()}
        self.assertFalse(
            names & {'Builder.cs', 'AssemblyProcess.dll', 'recipe.json', 'AssemblyProcess.cs'}
        )
        with self.assertRaises(ValueError):
            native.verify(self.package, self.payload + b' ')

    def test_process_and_directory_reuse(self):
        first = self.accept(self.root / 'first' / 'first.json', 'first')['session']
        second = self.accept(self.root / 'reopened' / 'reopened.json', 'reopened')['session']
        native.independent(first, second)
        for key in ('run', 'started', 'workspace'):
            with self.subTest(field=key), self.assertRaises(ValueError):
                native.independent(first, dict(second, **{key: first[key]}))

    @unittest.skipUnless(MJ, '需要 MuJoCo')
    def test_independent_tasks_against_real_observations(self):
        for key, topology in [('strip', 'XYZ'), ('sector', 'RPP')]:
            request = ROOT / 'examples' / 'synthesis' / (key + '.json')
            with self.subTest(request=key):
                machine.design(request, self.d / key, 'mujoco')
                result = machine.audit_design(
                    request,
                    self.d / key,
                    backend='mujoco',
                    fingerprint=file_digest(request),
                    evidence=Path(RECORDS) / key,
                )
                self.assertEqual(result['status'], 'verified', result.get('first_unmet'))
                self.assertEqual(result['topology'], topology)
                for proof in result['native'].values():
                    self.assertTrue(proof['task']['ok'])
