import json
import os
import shutil
import sys
import tempfile
import unittest
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
PLAN = ROOT / 'examples/mechanisms/diverter.json'
SOURCE = PLAN.read_bytes()
RECORDS = os.environ.get('RSQ_TEST_ADAPTIVE')
HAS_NP = find_spec('numpy') is not None
if HAS_NP:
    from robotics import assembly_evidence as evidence
    from robotics import assembly_native as native
    from robotics import machine
    from robotics.project import encode, file_digest


@unittest.skipUnless(HAS_NP, '需要 NumPy')
class BranchProgram(unittest.TestCase):
    def test_selection_keeps_a_common_physical_prefix(self):
        _, _, _, payload = native.prepare(json.loads(SOURCE), SOURCE, PLAN.parent)
        recipe = json.loads(payload)
        low, high = recipe['frames'], recipe['choice']['high']
        self.assertEqual(low[:7], high[:7])
        self.assertNotEqual(low[7]['q'], high[7]['q'])
        self.assertTrue(high[-1]['signals']['Accepted'])
        self.assertTrue(low[-1]['signals']['Reject'])
        self.assertNotIn('PartOK', low[0]['signals'])

    def test_invalid_control_shapes(self):
        for mistake in ('wrong_tick', 'twice', 'no_change', 'no_choice', 'write_input'):
            raw = json.loads(SOURCE)
            steps = raw['program']['Sort']
            if mistake == 'wrong_tick':
                raw['native_choice']['tick'] = 5
            if mistake == 'twice':
                steps.append(deepcopy(steps[1]))
            if mistake == 'no_change':
                steps[1]['else'] = deepcopy(steps[1]['then'])
            if mistake == 'no_choice':
                del raw['native_choice']
            if mistake == 'write_input':
                steps.append(dict(op='set', signal='PartOK', value=True))
            with self.subTest(mistake=mistake), self.assertRaises(ValueError):
                native.prepare(raw, encode(raw), PLAN.parent)

    @unittest.skipUnless(find_spec('mujoco'), '需要 MuJoCo')
    def test_failure_before_input_keeps_the_measured_prefix(self):
        raw = json.loads(SOURCE)
        raw['program']['Sort'].insert(1, dict(op='guard', joint='Slide', value=0.15, tolerance=0.0001))
        a, p, tr, _ = native.prepare(raw, encode(raw), PLAN.parent, defer_review=True)
        self.assertFalse(tr['ok'])
        self.assertEqual(tr['first_unmet']['t'], 0.3)
        with self.assertRaises(native.PrecheckFailure) as caught:
            native._precheck(a, p, tr)
        self.assertEqual(caught.exception.verdict['first_unmet']['action']['op'], 'guard')

    @unittest.skipUnless(find_spec('mujoco'), '需要 MuJoCo')
    def test_unselected_path_still_requires_clearance(self):
        raw = json.loads(SOURCE)
        raw['obstacles'] = [dict(kind='box', pose=[0.45, 0.50, 0.1, 0, 0, 0], size=[0.02, 0.02, 0.02])]
        a, p, tr, _ = native.prepare(raw, encode(raw), PLAN.parent)
        self.assertTrue(native._precheck(a, p, {k: v for k, v in tr.items() if k != 'alternate'})['ok'])
        with self.assertRaises(native.PrecheckFailure):
            native._precheck(a, p, tr)
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / 'bad'
            report = machine.run(raw, encode(raw), PLAN.parent, out, 'mujoco')
            self.assertFalse(report['delivered'])
            self.assertEqual(report['failed_branch'], 'high')
            self.assertTrue(report['branches']['low']['ok'])
            self.assertFalse((out / 'project.zip').exists())
            replay = machine.audit(raw, encode(raw), PLAN.parent, out)
            self.assertTrue(replay['reproduced'])
            self.assertEqual(replay['first_unmet']['code'], 'contact')

    @unittest.skipUnless(find_spec('mujoco'), '需要 MuJoCo')
    def test_offline_archive_replays_both_input_sequences(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / 'work'
            raw = json.loads(SOURCE)
            self.assertTrue(machine.run(raw, SOURCE, PLAN.parent, out, 'mujoco')['delivered'])
            for arm, level in [('low', False), ('high', True)]:
                trace = json.loads((out / arm / 'trace.json').read_bytes())
                self.assertTrue(trace['frames'][1]['signals']['PartOK'])
                self.assertIs(trace['frames'][6]['signals']['PartOK'], level)
                self.assertTrue(json.loads((out / arm / 'mujoco.json').read_bytes())['ok'])
            self.assertTrue(machine.audit(raw, SOURCE, PLAN.parent, out / 'project.zip')['delivered'])


@unittest.skipUnless(HAS_NP and RECORDS, '需要 RSQ_TEST_ADAPTIVE 和 NumPy')
class NativeChoice(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(RECORDS) / 'sort'
        cls.a, cls.p, cls.tr, blob = native.prepare(json.loads(SOURCE), SOURCE, PLAN.parent)
        cls.meta = native.verify(cls.root / 'PartDiverter.rspag', blob)

    def test_same_package_two_inputs(self):
        runs = []
        for mode, n, level in [('first', 65, True), ('reopened', 55, False)]:
            path = self.root / mode / (mode + '.json')
            r = evidence.accept(self.a, self.p, self.tr, SOURCE, self.meta, path, mode)
            self.assertTrue(r['ok'], r.get('first_unmet'))
            self.assertEqual(r['choice'], dict(input='PartOK', tick=6, high=level))
            self.assertEqual(r['frames'], n)
            self.assertEqual(r['guard_samples'], 1)
            runs.append(r['session'])
        evidence.independent(*runs)

    def test_relabelled_branch_tampered_di_or_outputs(self):
        orig = json.loads((self.root / 'reopened/reopened.json').read_bytes())
        for change in ('label', 'input', 'strobe', 'output', 'tick', 'q'):
            copy = deepcopy(orig)
            if change == 'label':
                copy['choice']['high'] = True
            if change == 'input':
                copy['frames'][6]['inputs']['PartOK'] = True
            if change == 'strobe':
                copy['frames'][3]['inputs']['PartOK'] = False
            if change == 'output':
                copy['frames'][-1]['signals']['Accepted'] = True
            if change == 'tick':
                copy['choice']['tick'] = 5
            if change == 'q':
                copy['frames'][7]['q'][0] *= -1
            with self.subTest(change=change), self.assertRaises(ValueError):
                evidence._frames(self.a, self.p, self.tr, copy)

    def test_log_must_agree_with_the_latch_even_if_rehashed(self):
        with tempfile.TemporaryDirectory() as folder:
            copied = shutil.copytree(self.root / 'reopened', Path(folder) / 'reopened')
            path = copied / 'build.log'
            lines = path.read_bytes().splitlines(keepends=True)
            selected = lines[-2]
            self.assertIn(b'"high":false', selected)
            for replacement in (b'', selected + selected, selected.replace(b'false', b'true')):
                with self.subTest(replacement=replacement):
                    path.write_bytes(b''.join(lines[:-2]) + replacement + lines[-1])
                    m = copied / 'reopened.manifest.json'
                    m.write_bytes(encode(dict(json.loads(m.read_bytes()), log=file_digest(path))))
                    r = evidence.accept(
                        self.a, self.p, self.tr, SOURCE, self.meta, copied / 'reopened.json', 'reopened'
                    )
                    self.assertFalse(r['ok'])
                    self.assertIn('分支日志', r['first_unmet']['reason'])
