"""装配与运动学专项。手算坐标独立于逆解回代，不依赖调度或仿真后端。"""

import json
import math
import sys
import unittest
from copy import deepcopy
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from robotics.assembly import Assembly, matrix, pose, validate_shape

PI, HALF = math.pi, math.pi / 2
X, Y, Z = [1, 0, 0], [0, 1, 0], [0, 0, 1]


def box():
    return dict(kind='box', size=[0.02, 0.03, 0.04], pose=[0] * 6)


def fixed(name, parent='base', **kwargs):
    row = dict(id=name, parent=parent, joint='fixed', origin=[0] * 6, shapes=[box()])
    return {**row, **kwargs}


def slide(name, parent='base', axis=X, **kwargs):
    row = fixed(name, parent, joint='prismatic', axis=list(axis), limits=[-1, 1], speed=0.5)
    return {**row, **kwargs}


def turn(name, parent='base', axis=Z, **kwargs):
    row = slide(name, parent, axis, joint='revolute', limits=[-PI, PI], speed=2)
    return {**row, **kwargs}


def tool(link, *offset):
    return dict(link=link, pose=list(offset) if offset else [0] * 6)


def chain(*links, tip=None):
    return dict(links=list(links), tools={'Tip': tool(links[-1]['id'], *(tip or []))})


def fork():
    return dict(
        base=[1, 2, 3, 0, 0, HALF],
        links=[
            slide('Side', 'Yaw', Y, home=-0.2),
            slide('Rail', 'Yaw', origin=[0.2, 0, 0, 0, HALF, 0], limits=[0, 0.6]),
            turn('Yaw', 'Post', origin=[0, 0.2, 0, 0, 0, 0]),
            fixed('Post', origin=[0.4, 0, 0, HALF, 0, 0]),
        ],
        tools={
            'Tip': tool('Rail', 0.1, 0.2, 0.3, 0, 0, -HALF),
            'Camera': tool('Side', 0, 0, 0.2, 0, 0, 0),
            'Datum': tool('Post'),
        },
    )


def close(actual, expected, tol=1e-12):
    np.testing.assert_allclose(actual, expected, rtol=0.0, atol=tol)


class Transforms(unittest.TestCase):
    def test_column_vectors_x_then_y_then_z(self):
        close(
            matrix([1, 2, 3, HALF, 0, HALF]),
            [
                [0, 0, 1, 1],
                [1, 0, 0, 2],
                [0, 1, 0, 3],
                [0, 0, 0, 1],
            ],
        )
        close(matrix([0, 0, 0, 0, HALF, HALF])[:3, :3], [[0, -1, 0], [0, 0, 1], [-1, 0, 0]])

    def test_rigid_round_trip_including_gimbal_lock(self):
        for pitch in (-HALF, HALF, HALF - 1e-10, -HALF - 1e-10, 0.31, 2.8, -3.5):
            with self.subTest(pitch=pitch):
                transform = matrix([1, -2, 3, 0.7, pitch, -1.6])
                result = pose(transform)
                close(matrix(result), transform)
                self.assertEqual(result, pose(transform.tolist()))
                if abs(pitch) == HALF:
                    self.assertEqual(result[3], 0)

    def test_invalid_transform(self):
        bad = [None, [], np.eye(3), np.ones((4, 4), dtype=bool), np.eye(4, dtype=complex)]
        for i, j, value in [
            (0, 0, -1),
            (1, 2, 0.1),
            (3, 3, 0),
            (3, 0, 0.1),
            (2, 3, math.inf),
            (1, 1, True),
            (2, 0, math.nan),
            (0, 3, '1'),
        ]:
            m = np.eye(4).tolist()
            m[i][j] = value
            bad.append(m)
        for m in bad:
            with self.subTest(m=m), self.assertRaises(ValueError):
                pose(m)
        for v in ([0] * 3, [0] * 7, [0] * 5 + [False], [math.nan] * 6, np.zeros((6, 1))):
            with self.subTest(v=v), self.assertRaises(ValueError):
                matrix(v)

    def test_local_origin_then_motion_and_tool(self):
        a = Assembly(fork())
        links, tools = a.fk([HALF, 0.4, 0.3])
        self.assertEqual(list(links), ['base', 'Post', 'Yaw', 'Side', 'Rail'])
        close(links['base'][:3, 3], [1, 2, 3])
        close(links['Post'][:3, 3], [1, 2.4, 3])
        close(links['Yaw'][:3, 3], [1, 2.4, 3.2])
        # 经过基座、立柱、回转和局部安装角后，滑轨局部 +X 朝世界 -X。
        close(links['Rail'], [[-1, 0, 0, 0.7], [0, -1, 0, 2.4], [0, 0, 1, 3.4], [0, 0, 0, 1]])
        close(tools['Tip'], [[0, -1, 0, 0.6], [1, 0, 0, 2.2], [0, 0, 1, 3.7], [0, 0, 0, 1]])
        close(tools['Camera'][:3, 3], [1.2, 2, 3.2])
        close(tools['Datum'], links['Post'])
        links['base'][0, 3] = 99
        self.assertEqual(a.fk(a.home)[0]['base'][0, 3], 1.0)

    def test_arbitrary_axes_by_hand(self):
        # 绕体对角线转 120 度，X、Y、Z 依次映到 Y、Z、X。
        a = Assembly(
            chain(
                turn('Spin', axis=[1 / math.sqrt(3)] * 3),
                slide('Rod', 'Spin', [0.6, -0.8, 0]),
                tip=[0.2, 0, 0, 0, 0, 0],
            )
        )
        links, tools = a.fk([2 * PI / 3, 0.5])
        close(links['Spin'][:3, :3], [[0, 0, 1], [1, 0, 0], [0, 1, 0]])
        close(links['Rod'][:3, 3], [0, 0.3, -0.4])
        close(tools['Tip'][:3, 3], [0, 0.5, -0.4])
        close(a.ik('Tip', [0, 0.5, -0.4, HALF, 0, HALF]), [2 * PI / 3, 0.5], 1e-8)


class Validation(unittest.TestCase):
    def test_normalization_order_indices_and_isolation(self):
        spec = fork()
        before = deepcopy(spec)
        a = Assembly(spec)
        self.assertEqual(spec, before)
        self.assertEqual(a.names, ['Yaw', 'Side', 'Rail'])
        self.assertEqual(a.home, [0, -0.2, 0])
        self.assertEqual(a.speeds, [2, 0.5, 0.5])
        self.assertEqual(a.limits, [[-PI, PI], [-1, 1], [0, 0.6]])
        self.assertEqual(a.indices('Tip'), [0, 2])
        self.assertEqual(a.indices('Camera'), [0, 1])
        self.assertEqual(a.indices('Datum'), [])
        a.indices('Tip').clear()
        self.assertEqual(a.indices('Tip'), [0, 2])
        self.assertNotIn('home', a.spec['links'][0])
        self.assertEqual(a.spec['links'][1]['home'], 0.0)
        spec['links'][0]['shapes'][0]['size'][0] = 42
        spec['tools']['Tip']['pose'][0] = 42
        self.assertEqual(a.spec, Assembly(before).spec)
        self.assertEqual(a.spec, Assembly(json.loads(json.dumps(a.spec, allow_nan=False))).spec)

    def test_maximum_sizes_and_stable_order(self):
        spec = chain(*(fixed(f'F{i}') for i in range(32)), *(slide(f'A{i}') for i in range(12)))
        spec['links'][0]['shapes'] = [box() for _ in range(16)]
        spec['tools'] = {f'T{i}': tool(f'A{i}') for i in range(12)}
        a = Assembly(spec)
        self.assertEqual(a.names, [f'A{i}' for i in range(12)])
        self.assertEqual(a.indices('T11'), [11])
        self.assertEqual(a.spec['base'], [0.0] * 6)
        self.assertEqual(len(a.fk(a.home)[0]), 45)
        for bad in (
            chain(*(slide(f'A{i}') for i in range(13))),
            chain(*(fixed(f'F{i}') for i in range(33)), slide('S')),
            dict(spec, tools={**spec['tools'], 'More': tool('A0')}),
            chain(slide('S', shapes=[box()] * 17)),
            chain(fixed('F')),
        ):
            with self.assertRaises(ValueError):
                Assembly(bad)

    def test_fields_and_bad_references(self):
        spec = chain(slide('Rail'))
        for bad in (
            None,
            [],
            {},
            dict(spec, extra=0),
            dict(spec, links=[]),
            dict(spec, links={}),
            dict(spec, tools={}),
            dict(spec, tools=[]),
            dict(spec, base=[0, 0, 0]),
            dict(spec, tools={'Tip': tool('rail')}),
            dict(spec, tools={'rail': tool('Rail')}),
            dict(spec, tools={'Tip': tool('Rail'), 'TIP': tool('Rail')}),
            dict(spec, tools={'Tip': dict(tool('Rail'), extra=[])}),
            dict(spec, tools={'Tip': {'link': 'Rail'}}),
            dict(spec, tools={'Tip': 0}),
            dict(spec, tools={'Tip': tool('Rail', 1, 2, 3)}),
            dict(spec, tools={'!': tool('Rail')}),
            chain(slide('S', 'missing')),
            chain(slide('S', 'S')),
            chain(fixed('Ground'), slide('S', 'F'), fixed('F', 'S')),
            chain(slide('S'), slide('s')),
            chain(slide('S'), fixed('S')),
            chain(slide('S'), fixed('F', home=0)),
            chain(slide('S'), fixed('F', axis=Z)),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                Assembly(bad)
        for name in ('base', 'Base', 'R\n', 'X-Y', '1A', '', '轴', 'x' * 32, None):
            with self.subTest(name=name), self.assertRaises(ValueError):
                Assembly(dict(spec, links=[slide(name)]))

    def test_joint_contract(self):
        for key in ('origin', 'id', 'parent', 'joint', 'limits', 'speed', 'axis', 'shapes'):
            spec = chain(slide('Rail'))
            del spec['links'][0][key]
            with self.subTest(missing=key), self.assertRaises(ValueError):
                Assembly(spec)
        for change in (
            dict(axis=[1, 1, 0]),
            dict(axis=[0] * 3),
            dict(axis=[1, 0]),
            dict(axis=(1, 0, 0)),
            dict(limits=[1, 2]),
            dict(limits=[1, 0]),
            dict(limits=[0, 0]),
            dict(limits=[0]),
            dict(home=1.1),
            dict(speed=0),
            dict(speed=-1),
            dict(joint='ball'),
            dict(origin=[0] * 5),
            dict(other=0),
            dict(shapes=[]),
            dict(shapes=[{}]),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                Assembly(chain({**slide('R'), **change}))
        a = Assembly(chain(slide('R', axis=[0.707107, 0.707107, 0], limits=[1, 2], home=2)))
        self.assertAlmostEqual(math.hypot(*a.spec['links'][0]['axis']), 1, places=15)
        self.assertEqual(Assembly(a.spec).spec, a.spec)

    def test_shapes(self):
        cyl = dict(kind='cylinder', size=[0.1, 0.5], pose=[1, 0, 1, HALF, 0, 0])
        for obj in (box(), cyl):
            self.assertEqual(validate_shape(obj), obj)
            self.assertIsNot(validate_shape(obj)['size'], obj['size'])
        for bad in (
            None,
            {},
            dict(box(), kind='sphere'),
            dict(box(), kind='cylinder'),
            dict(cyl, kind='box'),
            dict(cyl, size=[0, 1]),
            dict(box(), size=[1, 1, -1]),
            dict(cyl, pose=[0, 0, 1]),
            dict(cyl, radius=1),
            dict(kind='cylinder', size=[1, 2]),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_shape(bad)

    def test_reject_non_numbers_and_nonfinite_values(self):
        for value in (True, False, None, '1', math.inf, -math.inf, math.nan, 10**400):
            for path in (
                ('base', 0),
                ('links', 0, 'axis', 1),
                ('links', 0, 'limits', 1),
                ('links', 0, 'home'),
                ('links', 0, 'speed'),
                ('links', 0, 'origin', 4),
                ('links', 0, 'shapes', 0, 'size', 0),
                ('links', 0, 'shapes', 0, 'pose', 0),
                ('tools', 'Tip', 'pose', 3),
            ):
                spec = fork()
                obj = spec
                for key in path[:-1]:
                    obj = obj[key]
                obj[path[-1]] = value
                with self.subTest(path=path, value=value), self.assertRaises(ValueError):
                    Assembly(spec)

    def test_reject_invalid_runtime_inputs(self):
        a = Assembly(chain(slide('R')))
        for values in (
            [],
            [0, 0],
            [False],
            [np.bool_(False)],
            ['0'],
            [math.nan],
            [math.inf],
            [10**400],
            [1.00001],
            [-1.01],
            [None],
            [[0]],
            0,
            '0',
            {},
        ):
            with self.subTest(values=values), self.assertRaises(ValueError):
                a.fk(values)
            with self.subTest(seed=values), self.assertRaises(ValueError):
                a.ik('Tip', [0, 0, 0], values)
        for target in (None, 0, [], [0] * 4, [0, 0, False], [math.nan, 0, 0], [0] * 5 + [math.inf]):
            with self.subTest(target=target), self.assertRaises(ValueError):
                a.ik('Tip', target)
        for name in ('tip', 'R', [], None):
            with self.assertRaises(ValueError):
                a.indices(name)
            with self.assertRaises(ValueError):
                a.ik(name, [0, 0, 0])

    def test_finite_inputs_but_overflowing_transform(self):
        far = [1e308, 0, 0, 0, 0, 0]
        a = Assembly(chain(slide('A', origin=far), tip=far))
        with self.assertRaises(ValueError):
            a.fk(a.home)
        with self.assertRaises(ValueError):
            a.ik('Tip', [0, 0, 0])


class Inverse(unittest.TestCase):
    def reached(self, a, target, seed=None, name='Tip'):
        q = a.ik(name, target, seed)
        self.assertIsInstance(q, list)
        self.assertEqual(len(q), len(a.names))
        self.assertTrue(all(lo <= x <= hi for x, (lo, hi) in zip(q, a.limits)))
        tcp = a.fk(q)[1][name]
        if len(target) == 3:
            close(tcp[:3, 3], target, 1e-9)
        else:
            close(tcp, matrix(target), 1e-9)
        self.assertEqual(a.ik(name, target, q), q)
        return q

    def test_shared_and_unrelated_axes(self):
        a = Assembly(fork())
        for target in ([0.6, 2.2, 3.7], [0.6, 2.2, 3.7, 0, 0, HALF]):
            seed = [0.1, -0.123, 0.2]
            q = self.reached(a, target, seed)
            self.assertEqual(seed, [0.1, -0.123, 0.2])
            self.assertEqual(q[1], seed[1])
            close(q, [HALF, -0.123, 0.3], 1e-8)
        self.assertEqual(a.ik('Tip', target)[1], a.home[1])
        self.assertEqual(a.ik('Datum', [1, 2.4, 3], seed), seed)
        with self.assertRaises(ValueError):
            a.ik('Datum', [0, 0, 0])

    def test_rotated_cartesian_and_unreachable_orientation(self):
        spec = chain(slide('A'), slide('B', 'A', Y), slide('C', 'B', Z), tip=[0, 0, 0.3, 0, HALF, 0])
        spec['base'] = [1, 2, 3, 0, 0, HALF]
        a = Assembly(spec)
        q = self.reached(a, np.array([1.3, 2.4, 2.3, 0, HALF, HALF]), np.zeros(3))
        close(q, [0.4, -0.3, -1])
        with self.assertRaises(ValueError):
            a.ik('Tip', [1.3, 2.4, 2.3, 0, 0, 0])
        with self.assertRaises(ValueError):
            a.ik('Tip', [1, 2, 4.301])

    def test_rank_deficient_slides_and_active_limit(self):
        a = Assembly(chain(slide('A', limits=[0, 0.1]), slide('B', 'A', limits=[0, 1])))
        close(self.reached(a, [0.7, 0, 0]), [0.1, 0.6])
        close(self.reached(a, [0.3, 0, 0], [0.05, 0.2]), [0.075, 0.225])
        for target in ([0.3, 0.01, 0], [1.101, 0, 0], [-0.01, 0, 0]):
            with self.assertRaises(ValueError):
                a.ik('Tip', target)

    def test_polar_from_zero_radius_and_repeated_solve(self):
        a = Assembly(chain(turn('Yaw'), slide('R', 'Yaw', limits=[0, 1]), slide('H', 'R', Z)))
        for x, y, z in ((0, 0.8, 0.3), (-1, 0, -1), (-0.3, -0.4, 0), (0.3, -0.4, 0.1)):
            close(self.reached(a, [x, y, z]), [math.atan2(y, x), math.hypot(x, y), z], 1e-8)
        q = self.reached(a, [0, 0, 0.4], [1.2, 0, 0.1])
        close(q, [1.2, 0, 0.4], 1e-8)
        target = [-0.5, 0, 0.6, 0, 0, PI]
        q = self.reached(a, target)
        for _ in range(50):
            self.assertEqual(a.ik('Tip', target, q), q)
        with self.assertRaises(ValueError):
            a.ik('Tip', [-0.4, 0, 0, 0, 0, HALF])

    def test_signed_radial_slide_crosses_origin_without_half_turn(self):
        a = Assembly(chain(turn('Yaw'), slide('R', 'Yaw')))
        q = [HALF, 0.2]
        for radius in (0.1, 0.0, -0.1, -0.2, 0.1):
            q = self.reached(a, [0, radius, 0], q)
            close(q, [HALF, radius])

    def test_oblique_swivel_and_shift_with_lateral_offset(self):
        # 平移方向与回转到 TCP 的连线不重合，单纯按极角对准会留有横向误差。
        a = Assembly(
            chain(turn('Spin', axis=[0.6, 0, 0.8]), slide('S', 'Spin', Y), tip=[0.2, 0, -0.3, 0, 0, 0])
        )
        for desired in ([0.8, 0.3], [1.5, -0.3], [-1.2, 0.9]):
            goal = pose(a.fk(desired)[1]['Tip'])
            self.reached(a, goal[:3])
            self.reached(a, goal)

    def test_half_turn_and_nearest_equivalent_within_limits(self):
        a = Assembly(chain(turn('Spin', axis=X, limits=[-PI, 0])))
        close(self.reached(a, [0, 0, 0, PI, 0, 0]), [-PI])
        self.assertEqual(self.reached(a, [0, 0, 0], [-0.9]), [-0.9])
        for target in ([0, 0, 0, 0.1, 0, 0], [0.1, 0, 0]):
            with self.assertRaises(ValueError):
                a.ik('Tip', target)
        b = Assembly(chain(turn('Spin', limits=[-7, 7]), tip=[1, 0, 0, 0, 0, 0]))
        close(self.reached(b, [1, 0, 0], [6.1]), [math.tau])
        close(self.reached(b, [1, 0, 0], [-6.1]), [-math.tau])

    def test_straight_arm_singular_seed_and_elbow_choice(self):
        a = Assembly(
            chain(
                turn('Shoulder'),
                turn('Elbow', 'Shoulder', origin=[1, 0, 0, 0, 0, 0]),
                tip=[1, 0, 0, 0, 0, 0],
            )
        )
        q = self.reached(a, [1, 0, 0])
        self.assertEqual(q, a.ik('Tip', [1, 0, 0]))
        for sign in (-1, 1):
            q = self.reached(a, [1, 0, 0], [-sign * 0.4, sign])
            close(q, [-sign * PI / 3, sign * 2 * PI / 3], 1e-8)
        self.reached(a, [0, 0, 0])
        with self.assertRaises(ValueError):
            a.ik('Tip', [2.01, 0, 0])

    def test_non_coplanar_chain_with_offsets(self):
        spec = chain(
            turn('J1'),
            turn('J2', 'J1', Y, origin=[0.2, 0, 0.3, 0, 0, 0]),
            turn('J3', 'J2', Y, origin=[0.7, 0, 0, 0, 0, 0]),
            fixed('Wrist', 'J3', origin=[0.4, 0.1, 0, 0.2, -0.1, 0.4]),
            turn('J4', 'Wrist', X),
            turn('J5', 'J4', Y),
            turn('J6', 'J5', X),
            tip=[0.1, 0, 0.1, 0.1, -0.2, 0.3],
        )
        spec['base'] = [-1.2, 0.6, 1, 0.5, -0.3, 0.4]
        a = Assembly(spec)
        q = a.home
        for row in (
            [0.3, -0.2, 0.7, -0.6, 0.35, 0.4],
            [0.35, -0.28, 0.75, -0.62, 0.4, 0.5],
            [-1.2, 0.4, -1.6, 1.7, -1.5, 1.8],
        ):
            goal = pose(a.fk(row)[1]['Tip'])
            self.reached(a, goal[:3])
            q = self.reached(a, goal, q)


if __name__ == '__main__':
    unittest.main()
