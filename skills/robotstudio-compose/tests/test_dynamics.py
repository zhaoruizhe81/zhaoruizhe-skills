"""双指试验的力学反例、独立逐步判据与重放证据。"""

import hashlib
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    import numpy as np
except ImportError:
    raise unittest.SkipTest('动力学装配需要 numpy')

try:
    import mujoco as mj
except ImportError:
    mj = None

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load
from robotics import dynamics, dynamics_checks, dynamics_model
from robotics.assembly import Assembly

EXAMPLES = ROOT / 'examples' / 'dynamics'
PLAN = EXAMPLES / 'transfer.json'


def simulate(raw):
    p = dynamics_model.resolve(raw)
    xml = dynamics_model.xml(p, dynamics_model.assembly(p))
    return dynamics_checks.evaluate(p, dynamics._simulate(mj, p, xml))


def trace(out):
    with (out / 'trace.jsonl').open('rb') as fp:
        for line in fp:
            yield json.loads(line)


class Parameters(unittest.TestCase):
    def test_invalid_data_and_unreachable_commands(self):
        for obj, field, value in [
            (None, 'version', True),
            (None, 'gravity', 0),
            (None, 'gravity', math.inf),
            ('part', 'mass', False),
            ('part', 'goal', [0, 0, 0.075, 0]),
            ('part', 'start', [0, 0, 0.05, 2]),
            ('part', 'trajectory', []),
            ('gripper', 'gap', 0.04),
            ('gripper', 'friction', -0.5),
            ('gripper', 'stroke', 0.05),
            ('supports', 'target', {}),
            ('control', 'limit', [5] * 4),
            ('control', 'lift', 0.25),
            ('control', 'seconds', {'open': 0.1003}),
            ('control', 'dt', 0.00025),
            ('assembly', 'masses', [1, 2, 3]),
            ('checks', 'min_normal', 0),
        ]:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                raw = load(PLAN)
                (raw[obj] if obj else raw)[field] = value
                dynamics_model.resolve(raw)

    def test_duplicate_keys_do_not_start_a_run(self):
        with tempfile.TemporaryDirectory() as folder:
            plan, out = Path(folder) / 'x.json', Path(folder) / 'case'
            plan.write_bytes(b'{"mass":1,"mass":2}')
            with self.assertRaisesRegex(ValueError, '重复字段'):
                dynamics.run(plan, out)
            self.assertFalse(out.exists())


@unittest.skipUnless(mj, '动力学试验需要 mujoco')
class Mechanics(unittest.TestCase):
    def test_nonzero_home_v3_geometry_and_real_actuation(self):
        raw = load(PLAN)
        raw['part'].update(
            start=[0.24, 0.04, 0.095, 0.5],
            goal=[0, 0, 0.075, -0.2],
            mass=0.32,
            size=[0.046, 0.052, 0.05],
        )
        raw['supports'] = {
            'source': {
                'pose': [0.24, 0.04, 0.035, 0.5],
                'size': [0.15, 0.14, 0.07],
                'friction': 0.6,
            },
            'target': {'pose': [0, 0, 0.025, -0.2], 'size': [0.11, 0.15, 0.05], 'friction': 0.5},
        }
        raw['gravity'] = 3.72
        raw['assembly']['size'] = [0.14, 0.15, 0.03]
        raw['control']['seconds'] = {'carry': 0.9}
        raw['gripper']['size'] = [0.032, 0.011, 0.032]
        p = dynamics_model.resolve(raw)
        a = dynamics_model.assembly(p)
        xml = dynamics_model.xml(p, a)
        m = mj.MjModel.from_xml_string(xml)
        d = mj.MjData(m)
        mj.mj_forward(m, d)
        self.assertEqual((m.neq, m.ntendon, m.nmocap, m.nu, m.nv), (0, 0, 0, 6, 12))
        self.assertEqual(m.jnt_type[6], mj.mjtJoint.mjJNT_FREE)
        self.assertEqual(m.body('part').mass[0], 0.32)
        self.assertFalse(m.body_gravcomp.any())
        self.assertTrue(m.actuator_forcelimited.all())
        np.testing.assert_array_equal(m.opt.gravity, [0, 0, -3.72])
        np.testing.assert_array_equal(m.actuator_trnid[:, 0], range(6))
        np.testing.assert_allclose(m.actuator_forcerange[:, 1], [45, 40, 35, 1, 5, 5])
        links, tools = a.fk(a.home)
        for key in a.names:
            np.testing.assert_allclose(d.body(key).xpos, links[key][:3, 3], atol=1e-12)
            np.testing.assert_allclose(d.body(key).xmat, links[key][:3, :3].ravel(), atol=1e-12)
        np.testing.assert_allclose(d.site('Grip').xpos, tools['Grip'][:3, 3], atol=1e-12)

        step, previous, calls = mj.mj_step, None, 0

        def advance(m, d):
            nonlocal previous, calls
            if previous is not None:
                self.assertEqual((d.qpos.tolist(), d.qvel.tolist()), previous)
            self.assertFalse(d.qfrc_applied.any() or d.xfrc_applied.any())
            self.assertEqual(int(m.opt.disableflags) & int(mj.mjtDisableBit.mjDSBL_CONSTRAINT), 0)
            step(m, d)
            calls += 1
            previous = d.qpos.tolist(), d.qvel.tolist()

        with patch.object(mj, 'mj_step', new=advance):
            result = simulate(raw)
        self.assertTrue(result['ok'], result['first_unmet'])
        self.assertEqual(calls, 2800)
        self.assertAlmostEqual(result['mean_carry_friction_z'], 3.72 * 0.32, delta=0.01)
        self.assertAlmostEqual(result['support_z']['target'], 3.72 * 0.32, places=4)

    def test_lost_grasp_is_measured_under_unchanged_motion_commands(self):
        for case in ('low-friction', 'weak-drive', 'overload'):
            with self.subTest(case=case):
                raw = load(EXAMPLES / f'{case}.json')
                original = dynamics._commands(dynamics_model.resolve(load(PLAN)))
                variant = dynamics._commands(dynamics_model.resolve(raw))
                self.assertTrue(all(a == b for a, b in zip(original, variant, strict=True)))
                result = simulate(raw)
                self.assertFalse(result['ok'])
                for key in ('lift', 'slip', 'airborne', 'friction_z', 'transfer', 'target_support'):
                    self.assertFalse(result['checks'][key]['ok'], key)
                self.assertAlmostEqual(result['peak_force']['Left'], raw['control']['limit'][4])
                self.assertAlmostEqual(result['weight'], raw['part']['mass'] * raw['gravity'])
                self.assertLess(
                    math.dist(result['final_part'][:3], raw['part']['start'][:3]), 0.001
                )

    def test_zero_friction_short_stroke_and_underpowered_lift(self):
        raw = load(PLAN)
        raw['gripper']['friction'] = 0
        result = simulate(raw)
        self.assertEqual(result['mean_carry_friction_z'], 0)
        self.assertFalse(result['checks']['lift']['ok'])
        raw = load(PLAN)
        raw['gripper']['stroke'] = 0.009
        self.assertFalse(simulate(raw)['checks']['Right_normal']['ok'])
        raw = load(PLAN)
        raw['control']['limit'][2] = 10
        result = simulate(raw)
        self.assertEqual(result['peak_force']['Z'], 10)
        self.assertGreater(result['saturated_steps']['Z'], 0)
        self.assertFalse(result['checks']['lift']['ok'])

    def test_unloaded_target_falls_freely_after_real_transfer(self):
        plan = EXAMPLES / 'no-support.json'
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / 'run'
            result = dynamics.run(plan, out)
            self.assertEqual(result['status'], 'failed')
            self.assertEqual(result['first_unmet']['code'], 'target_support')
            for key in ('lift', 'transfer', 'carry_load', 'released'):
                self.assertTrue(result['checks'][key]['ok'])
            self.assertEqual(result['support_z']['target'], 0)
            last = None
            for row in trace(out):
                if row['phase'] == 'rest':
                    self.assertFalse(row['contacts'])
                    if last:
                        self.assertAlmostEqual((row['twist'][2] - last) / 0.001, -9.81, places=6)
                    last = row['twist'][2]
            self.assertLess(last, -5)
            self.assertEqual(dynamics.audit(plan, out), dict(result, reproduced=True))


@unittest.skipUnless(mj, '动力学复验需要 mujoco')
class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.out = Path(temp.name) / 'transfer'
        cls.result = dynamics.run(PLAN, cls.out)

    def test_support_grip_load_and_release_replay(self):
        r = self.result
        self.assertTrue(r['ok'], r['first_unmet'])
        self.assertEqual((r['status'], r['frames'], r['version']), ('passed', 2601, mj.__version__))
        self.assertEqual((self.out / 'plan.json').read_bytes(), PLAN.read_bytes())
        self.assertEqual(
            Assembly(load(self.out / 'assembly.json')).names, list(dynamics_model.AXES)
        )
        self.assertEqual(r['peak_force']['Right'], 5)
        self.assertGreater(r['saturated_steps']['Left'], 0)
        self.assertAlmostEqual(r['mean_carry_friction_z'], r['weight'], delta=0.01)
        self.assertAlmostEqual(r['support_z']['target'], r['weight'], places=4)
        self.assertGreater(r['checks']['transfer']['actual'], 0.25)
        self.assertLess(r['checks']['slip']['actual'], 0.001)
        self.assertLess(r['checks']['force_balance']['actual'], 1e-5)
        self.assertEqual(dynamics.audit(PLAN, self.out), dict(r, reproduced=True))
        with self.assertRaises(FileExistsError):
            dynamics.run(PLAN, self.out)

    def test_independent_checks_catch_one_step_errors_despite_good_endpoints(self):
        p = load(self.out / 'resolved.json')

        def changed():
            for row in trace(self.out):
                if row['tick'] == 1000:
                    del row['contacts']['Left']
                if row['tick'] == 1200:
                    row['part'][0] += 0.005
                if row['tick'] == 1300:
                    row['force'][2] += 1
                if row['tick'] == 1400:
                    row['contacts']['Right']['friction'][2] = 0
                    row['contacts']['Left']['friction'][2] = 0
                if row['tick'] == 2510:
                    row['contacts']['target']['friction'][2] = self.result['weight']
                if row['tick'] == 2550:
                    row['part'][3:] = [0, 1, 0, 0]
                yield row

        result = dynamics_checks.evaluate(p, changed())
        self.assertEqual(result['final_part'], self.result['final_part'])
        for key in (
            'Left_normal',
            'force_balance',
            'integration',
            'slip',
            'drive_error',
            'friction_z',
            'target_support',
            'target_angle',
        ):
            self.assertFalse(result['checks'][key]['ok'], key)
        p['checks']['min_lift'] = 0.15
        self.assertFalse(dynamics_checks.evaluate(p, trace(self.out))['checks']['lift']['ok'])

    def test_reject_changed_source_model_summary_and_extra_files(self):
        other = self.out.parent / 'different.json'
        other.write_bytes(PLAN.read_bytes() + b' ')
        with self.assertRaisesRegex(ValueError, 'plan.json'):
            dynamics.audit(other, self.out)
        extra = self.out / 'extra'
        extra.touch()
        self.addCleanup(extra.unlink)
        with self.assertRaisesRegex(ValueError, '多余'):
            dynamics.audit(PLAN, self.out)

    def test_reject_model_and_summary_even_if_the_trace_is_intact(self):
        for key in ('model.xml', 'assembly.json', 'resolved.json', 'verdict.json'):
            path = self.out / key
            old = path.read_bytes()
            try:
                path.write_bytes(old + b' ')
                with self.assertRaisesRegex(ValueError, key):
                    dynamics.audit(PLAN, self.out)
            finally:
                path.write_bytes(old)

    def test_reject_edited_force_even_with_recalculated_manifest(self):
        path = self.out / 'trace.jsonl'
        verdict = self.out / 'verdict.json'
        self.addCleanup(verdict.write_bytes, verdict.read_bytes())
        with path.open('r+b') as fp:
            first = fp.readline()
            offset = first.index(b'"force":[') + len(b'"force":[')
            fp.seek(offset)
            self.assertEqual(fp.read(1), b'0')
            fp.seek(offset)
            fp.write(b'9')
            fp.seek(0)
            digest = hashlib.sha256()
            for block in iter(lambda: fp.read(65536), b''):
                digest.update(block)
            forged = load(verdict)
            forged['files'][path.name] = digest.hexdigest()
            verdict.write_bytes(dynamics._encode(forged))
            try:
                with self.assertRaisesRegex(ValueError, 'trace.jsonl'):
                    dynamics.audit(PLAN, self.out)
            finally:
                fp.seek(offset)
                fp.write(b'0')
