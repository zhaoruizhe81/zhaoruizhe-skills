import math
import os
import re
import sys
import unittest
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from actions import compile_actions
from planning import load, read_plan
from rapid import read_targets
from robotics.abb import arm


def rotation(quat):
    # Runtime.Pose emits [scalar, x, y, z].
    w, x, y, z = quat
    return [
        [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
        [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
        [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)],
    ]


class ArmChecks(unittest.TestCase):
    def check_pose(self, model, q, xyz, quat=(0, 0, 1, 0)):
        self.assertLess(math.dist(model.forward(q), xyz), 1e-7)
        self.assertLess(max(math.dist(a, b) for a, b in zip(model.rotation(q), rotation(quat))), 1e-9)

    def solve(self, model, xyz, seed=None):
        q = model.inverse(xyz, seed)
        self.assertEqual(len(q), 6)
        self.assertTrue(all(lo <= v <= hi for v, (lo, hi) in zip(q, model.limits)), q)
        self.check_pose(model, q, xyz)
        return q


class Kinematics(ArmChecks):
    def setUp(self):
        self.p = read_plan(ROOT / 'examples/dual.json')
        self.pick = arm(self.p, 'pick')
        self.spray = arm(self.p, 'spray')

    def test_recorded_home_and_moving_poses(self):
        # eight/first/first.json at 0, 14808 and 2856 ms, including nonvertical TCPs.
        for m in (self.pick, self.spray):
            self.assertEqual(m.home, [0, 0, 0, 0, 30, 0])
            self.assertEqual(m.links(m.home)[-1], m.forward(m.home))
        self.check_pose(
            self.pick, self.pick.home, [-2402.910346561912, -16, 1915], [0.5, 0, 0.866025403784439, 0]
        )
        self.check_pose(
            self.spray,
            self.spray.home,
            [350, -215.781341693703, 1319.404501176718],
            [0, 0.707106781186548, 0.707106781186548, 0],
        )
        self.assertLess(
            math.dist(self.spray.links(self.spray.home)[-2], [350, -68.612159321677, 1472.5]), 1e-8
        )
        self.check_pose(
            self.pick,
            [0.047449651, 3.18823774913, -2.14792203169, 0, 35.30888148043, 0.047449651],
            [-2359.92969485233, -14.48069541329, 1857.25471380612],
            [0.451273058903, 0, 0.892385839556, 0.00037372306],
        )
        self.check_pose(
            self.spray,
            [
                0.19844319557,
                0.15483833409,
                -0.63252487593,
                2.84618080828,
                32.92569870542,
                -3.77335508245,
            ],
            [360.387186316625, -208.169793974793, 1316.944109899521],
            [0.017167405093, -0.693003812635, -0.720622802315, -0.012400510432],
        )

    def test_rapid_targets_and_base_yaw(self):
        # PalletCycle.j1 and SprayCycle.j3, then turn the base in a nested frame.
        pick = [0.4484, 30.1289, -20.2979, 0, 80.1690, 0.4484]
        spray = [-30.1039, 12.1063, -7.8846, 54.6925, 113.3524, -109.9903]
        self.assertLess(math.dist(self.solve(self.pick, [-2150, 0, 1375]), pick), 0.0001)
        self.assertLess(math.dist(self.solve(self.spray, [20, 0, 1245]), spray), 0.0001)
        self.p['frames'].update(
            outer=dict(parent='world', pose=[10, 20, 30, 90]),
            inner=dict(parent='outer', pose=[1, 2, 3, 30]),
        )
        self.p['layout']['picker'].update(frame='inner', pose=[0, 0, 0, -80])
        m = arm(self.p, 'pick')
        self.assertEqual(m.links(m.home)[0], [8, 21, 33])
        pick[0] -= 40
        self.assertLess(math.dist(self.solve(m, [2052.5, 37, 1408]), pick), 0.0001)

    def test_shoulder_elbow_and_wrist_branches(self):
        xyz = [-4194.5, 159, 1800]
        for sign in (-1, 1):
            q = self.solve(self.pick, xyz, [90 * sign, 0, 0, 0, 0, 90 * sign])
            self.assertAlmostEqual(q[0], 90 * sign)
        for model, seed in [
            (self.spray, [90, 90, -120, -360, 60, 360]),
            (self.pick, [-10, 35, 34, 180, -21, -190]),
        ]:
            target = model.forward(seed)
            self.assertLess(math.dist(self.solve(model, target, seed), seed), 1e-8)
            self.assertGreater(math.dist(self.solve(model, target), seed), 100)
        # One elbow would require axis 5 = 121 degrees. The other is legal.
        q = [90, 20, -111, 0, 121, 0]
        self.assertLess(self.solve(self.spray, self.spray.forward(q), q)[4], 120)

    def test_singularities(self):
        for seed in (
            [12, 50, 40, 299, 0, -287],
            [12, 50, 40 - 1e-7, 0, 1e-7, 12],
            [12, 50, 40 + 1e-7, 0, -1e-7, 12],
        ):
            q = self.solve(self.pick, self.pick.forward(seed), seed)
            self.assertLess(math.dist(q, seed), 1e-7)
        # The wrist centre is on axis 1. At this yaw, keeping q1=0 violates q5.
        self.p['layout']['sprayer']['pose'][3] = 180
        q = self.solve(arm(self.p, 'spray'), [570.7813416937028, 950, 1700])
        self.assertNotEqual(q[0], 0)
        c = -math.degrees(math.atan2(1142.5, 200))
        self.solve(self.pick, self.pick.forward([0, 85, c, 0, 5 - c, 0]))

    def test_limits_and_workspace(self):
        for seed in ([170, 30, -20, 0, 80, 170], [0, -65, 70, 0, 85, 0], [0, 0, -40, 0, 130, 0]):
            self.assertLess(math.dist(self.solve(self.pick, self.pick.forward(seed), seed), seed), 1e-8)
        for seed in (
            [171, 30, -20, 0, 80, 171],
            [0, -66, 70, 0, 86, 0],
            [0, 0, 71, 0, 19, 0],
            [0, 0, -41, 0, 131, 0],
        ):
            with self.subTest(q=seed), self.assertRaisesRegex(ValueError, '关节限位'):
                self.pick.inverse(self.pick.forward(seed))
        with self.assertRaisesRegex(ValueError, '关节限位'):
            self.spray.inverse(self.spray.forward([90, 51, 76, 0, -97, 0]))
        for m in (self.pick, self.spray):
            with self.assertRaisesRegex(ValueError, '工作空间'):
                m.inverse([0, 0, 10000])
            with self.assertRaises(ValueError):
                m.inverse([1, 2, math.nan])
            with self.assertRaises(ValueError):
                m.inverse([1, 2, 3], [0] * 5)

    def test_unknown_equipment_and_tool_height(self):
        self.p['layout']['grip']['tcp'] = 190
        self.p['assets']['tool'][2] = 190
        m = arm(self.p, 'pick')
        self.assertAlmostEqual(math.dist(m.forward(m.home), self.pick.forward(m.home)), 10)
        self.p['assets'].update(arm='Robots/IRB6700_other', gun='Tools/ECCO_other')
        self.assertIsNone(arm(self.p, 'pick'))
        self.assertIsNone(arm(self.p, 'spray'))
        self.assertIsNone(arm(read_plan(ROOT / 'examples/single.json'), 'spray'))


@unittest.skipUnless(os.getenv('RSQ_TEST_INTEGRATION'), '需要原生包和两轮独立采集')
class NativeKinematics(ArmChecks):
    def cases(self):
        root = Path(os.environ['RSQ_TEST_INTEGRATION'])
        for folder, name in [
            ('one', 'single'),
            ('two', 'variant'),
            ('eight', 'dual'),
            ('shared', 'shared'),
            ('mix', 'mixed'),
            ('w', 'cad/cad'),
            ('relay', 'relay'),
            ('revised', 'revision'),
        ]:
            base = root if folder == 'revised' else ROOT / 'examples'
            yield root / folder, read_plan(base / (name + '.json'))

    def test_recorded_poses(self):
        for folder, p in self.cases():
            models = {role: arm(p, role) for role in p['controllers']}
            for mode in ('first', 'reopened'):
                data = load(folder / mode / (mode + '.json'))
                self.assertTrue(data['complete'])
                for role, m in models.items():
                    robot = p['controllers'][role]['robot']
                    self.assertLess(math.dist(data['history'][0]['joints_deg'][robot], m.home), 1e-8)
                    with self.subTest(case=folder.name, mode=mode, robot=robot):
                        for frame in data['history']:
                            tcp = frame['tcp' if role == 'pick' else 'nozzle']
                            self.check_pose(m, frame['joints_deg'][robot], tcp['xyz'], tcp['quat'])

    def test_controller_limits_and_jointtargets(self):
        for folder, p in self.cases():
            package = folder / (p['name'] + '.rspag')
            points = compile_actions(p)['points']
            targets = read_targets(p, package)
            for role, c in p['controllers'].items():
                m = arm(p, role)
                with ZipFile(package) as z:
                    cfg = z.read(f'Backups/{c["name"]}/SYSPAR/MOC.cfg').decode('ascii')
                block = cfg.split('\nARM:')[1].partition('#')[0]
                axes = re.findall(
                    r'-name "rob(\d+)_(\d+)".*?-upper_joint_bound ([\d.]+).*?'
                    r'-lower_joint_bound (-[\d.]+)',
                    block,
                    re.S,
                )
                bounds = {
                    int(i): (round(math.degrees(float(lo))), round(math.degrees(float(hi))))
                    for task, i, hi, lo in axes
                    if task == c['task'][-1]
                }
                self.assertEqual(bounds, dict(enumerate(m.limits, 1)))
                self.assertEqual(points[role].keys(), targets[role].keys())
                for name, xyz in points[role].items():
                    with self.subTest(case=folder.name, role=role, target=name):
                        measured = targets[role][name]
                        self.assertLess(math.dist(m.forward(measured), xyz), 0.002)
                        q = self.solve(m, xyz)
                        self.assertLess(max(abs(a - b) for a, b in zip(q, measured)), 0.00006)
