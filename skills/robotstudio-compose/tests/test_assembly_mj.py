import json
import math
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

try:
    import numpy as np
except ImportError:
    raise unittest.SkipTest('装配需要 numpy')

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from robotics import assembly_mj as backend
from robotics import continuous
from robotics.assembly import Assembly, matrix, pose

try:
    import mujoco as mj
except ImportError:
    mj = None


def box(x=0, width=0.02):
    return {'kind': 'box', 'pose': [x, 0, 0, 0, 0, 0], 'size': [width, 0.02, 0.02]}


def cylinder(x=0):
    return {'kind': 'cylinder', 'pose': [x, 0, 0, 0, 0, 0], 'size': [0.01, 0.04]}


def link(name, parent='base', kind='prismatic', **kwargs):
    row = {'id': name, 'parent': parent, 'joint': kind, 'origin': [0] * 6, 'shapes': [box()]}
    if kind != 'fixed':
        row.update(axis=[1, 0, 0], limits=[-1, 1], speed=2)
    return dict(row, **kwargs)


def assembly(*rows):
    return Assembly({'links': list(rows), 'tools': {'Probe': {'link': rows[-1]['id'], 'pose': [0] * 6}}})


def fork():
    links = [
        link('Tip', 'Slide', 'fixed', origin=[0, 0.15, 0, 0, 0.4, 0.1]),
        link('Mount', kind='fixed', origin=[0, 0.2, 0, 0, -0.2, 0]),
        link(
            'Swing',
            'Mount',
            'revolute',
            origin=[0, 0, 0.4, 0.2, 0.1, 0.3],
            axis=[0.6, 0, -0.8],
            home=0.35,
            shapes=[box(), cylinder(0.1)],
        ),
        link('Peer', origin=[2, 0, 0, 0, 0, 0], home=-0.15),
        link('Slide', 'Swing', origin=[0.7, 0, 0, 0, 0, 0.4], axis=[0, 0, -1], home=0.05),
    ]
    tools = {
        'Probe': {'link': 'Tip', 'pose': [0.04, 0, 0.1, 0.2, 0.5, 0.1]},
        'Dial': {'link': 'Peer', 'pose': [0, 0.01, 0, 0, 0, 0]},
        'Origin': {'link': 'base', 'pose': [0] * 6},
    }
    return Assembly({'base': [0.1, 0.2, 0.3, 0.4, -0.5, 0.6], 'links': links, 'tools': tools})


def trace(*points, dt=0.1):
    return {
        'dt': dt,
        'frames': [{'t': i * dt, 'q': q, 'signals': {}} for i, q in enumerate(points)],
        'events': [],
    }


def replay(a, tr, obs=None, text=None):
    obs = [] if obs is None else obs
    result = backend.evaluate(a, obs, tr, backend.xml(a, obs) if text is None else text)
    json.dumps(result, allow_nan=False)
    return result


class Export(unittest.TestCase):
    def test_local_coordinates_deterministic_and_asset_free(self):
        a = fork()
        with patch.object(a, 'fk', side_effect=AssertionError('导出不能烘焙世界变换')):
            text = backend.xml(a, [cylinder(3)])
        other = Assembly(json.loads(json.dumps(a.spec, sort_keys=True)))
        self.assertEqual(text, backend.xml(other, [cylinder(3)]))
        root = ET.fromstring(text)
        self.assertEqual(root.find('compiler').get('eulerseq'), 'XYZ')
        self.assertEqual(root.find('option/flag').get('filterparent'), 'disable')
        self.assertFalse(any('file' in e.attrib or e.tag == 'include' for e in root.iter()))
        self.assertEqual([e.get('name') for e in root.iter('joint')], ['Swing', 'Slide', 'Peer'])
        self.assertEqual(len(root.findall('.//geom')), 7)
        self.assertEqual(len(root.findall('contact/pair')), 1)
        self.assertEqual(
            list(map(float, root.find('.//geom[@name="obstacle/0"]').get('size').split())),
            [0.01, 0.02],
        )

    def test_reject_bad_shapes_and_external_xml_before_engine(self):
        a = assembly(link('Slider'))
        for obs in [[box()] * 129, [box(float('inf'))], [box(width=False)], [dict(box(), extra=0)]]:
            with self.assertRaises(ValueError):
                backend.xml(a, obs)
        for text in [
            None,
            'bad',
            '<mujoco><include file="x.xml"/></mujoco>',
            '<mujoco><geom file="x" /></mujoco>',
            '<!DOCTYPE x><mujoco/>',
            '<mujoco>' + '<body/>' * 1024 + '</mujoco>',
        ]:
            with self.assertRaisesRegex(ValueError, 'xml_text'):
                backend.evaluate(a, [], {}, text)
        with (
            patch.dict(sys.modules, mujoco=None),
            self.assertRaisesRegex(ValueError, '安装 mujoco'),
        ):
            replay(a, trace([0]))


@unittest.skipUnless(mj, '需要可选依赖 mujoco')
class Engine(unittest.TestCase):
    def test_nonzero_home_and_forked_joint_order(self):
        a = fork()
        self.assertEqual(a.names, ['Swing', 'Peer', 'Slide'])
        obs = [dict(cylinder(5), pose=[3, 4, 1, 0.3, 0.4, -0.2])]
        text = backend.xml(a, obs)
        model = mj.MjModel.from_xml_string(text)
        data = mj.MjData(model)
        mj.mj_forward(model, data)
        links, tools = a.fk(a.home)
        for k, w in links.items():
            np.testing.assert_allclose(data.body(f'link/{k}').xpos, w[:3, 3], atol=1e-12)
        for k, w in tools.items():
            np.testing.assert_allclose(data.site(k).xmat, w[:3, :3].ravel(), atol=1e-12)
        tr = trace(a.home, [0.45, -0.10, 0.01], [0.30, -0.13, 0.05])
        for f in tr['frames']:
            f['tools'] = {k: pose(w) for k, w in a.fk(f['q'])[1].items()}
        r = replay(a, tr, obs, text)
        self.assertTrue(r['ok'], r['first_unmet'])
        self.assertIsNone(r['first_unmet'])
        self.assertEqual(r['version'], mj.__version__)
        self.assertEqual([r['joints'][k]['qpos'] for k in a.names], [0, 2, 1])
        self.assertEqual(r['joints']['Swing']['axis'], [0.6, 0, -0.8])
        self.assertEqual(r['joints']['Slide']['limits'], [-1, 1])
        self.assertEqual(r['joints']['Peer']['speed'], 2)
        self.assertEqual((r['frames'], r['steps']), (3, 20))
        self.assertAlmostEqual(r['terminal']['engine_time'], 0.2)
        self.assertLess(max(row['error'] for row in r['peaks'].values()), 1e-12)
        for key, group in zip(('links', 'tools'), a.fk(tr['frames'][-1]['q'])):
            for name, mat in group.items():
                np.testing.assert_allclose(r['terminal'][key][name], mat.ravel(), atol=1e-12)
        self.assertEqual(replay(a, tr, obs, text), r)

    def test_xml_compiled_names_axis_limits_shapes_and_collision_masks(self):
        a = assembly(link('X', shapes=[cylinder()]))
        text = backend.xml(a, [])
        for path, attr, value, field in [
            ('flag', 'filterparent', 'enable', 'option.disableflags'),
            ('joint', 'name', 'Y', 'joint.names'),
            ('joint', 'axis', '0 1 0', 'X.axis'),
            ('joint', 'type', 'hinge', 'X.type'),
            ('joint', 'ref', '0.01', 'X.home'),
            ('joint', 'range', '-1 2', 'X.limits'),
            ('joint', 'user', '0.1', 'X.speed'),
            ('joint', 'limited', 'false', 'X.limited'),
            ('site', 'name', 'Other', 'site.names'),
            ('body', 'name', 'Wrong', 'body.names'),
            ('geom', 'size', '0.01 0.04', 'shape/X/0.size'),
            ('geom', 'contype', '0', 'shape/X/0.filter'),
            ('geom', 'name', 'Hide', 'geom.names'),
        ]:
            with self.subTest(field=field):
                root = ET.fromstring(text)
                root.find('.//' + path).set(attr, value)
                r = replay(a, trace([0]), text=ET.tostring(root, encoding='unicode'))
                self.assertFalse(r['ok'])
                self.assertEqual(r['first_unmet']['field'], field)
                self.assertEqual(r['steps'], 0)

    def test_pose_tamper_uses_engine_world_data_even_without_motion(self):
        a = assembly(link('X'))
        obs = [box(2)]
        text = backend.xml(a, obs)
        for path, attr, value, code, name in [
            ('frame', 'pos', '0.01 0 0', 'link_position', 'X'),
            ('frame', 'euler', '0.1 0 0', 'link_rotation', 'X'),
            ('site', 'pos', '0 0.1 0', 'tool_position', 'Probe'),
            ('site', 'euler', f'0 {math.pi} 0', 'tool_rotation', 'Probe'),
            ('geom[@name="shape/X/0"]', 'euler', '0.3 0 0', 'geom_rotation', 'shape/X/0'),
            ('geom[@name="obstacle/0"]', 'pos', '0 0 0', 'geom_position', 'obstacle/0'),
        ]:
            with self.subTest(code=code):
                root = ET.fromstring(text)
                root.find('.//' + path).set(attr, value)
                r = replay(a, trace([0]), obs, ET.tostring(root, encoding='unicode'))
                first = r['first_unmet']
                self.assertFalse(r['ok'])
                self.assertEqual((first['code'], first['name'], first['frame']), (code, name, 0))
                self.assertNotEqual(first['actual'], first['expected'])
                if code == 'tool_position':
                    self.assertAlmostEqual(r['terminal']['tools']['Probe'][7], 0.1)
                if code == 'geom_position':
                    self.assertEqual(r['contacts'][0]['kind'], 'obstacle')
        tr = trace([0], [0.04])
        tr['frames'][0]['tools'] = {'Probe': [0] * 6}
        tr['frames'][1]['tools'] = {'Probe': [0] * 6}
        r = replay(a, tr)
        self.assertEqual(r['first_unmet']['code'], 'trace_tool_position')
        self.assertAlmostEqual(r['terminal']['tools']['Probe'][3], 0.04)

    def test_integrates_every_substep_without_resetting_drift(self):
        a = assembly(link('X'))
        original = mj.mj_step
        samples = []

        def step(model, data):
            samples.append((float(data.qpos[0]), float(data.qvel[0])))
            original(model, data)
            if len(samples) == 1:
                data.qpos[0] += 0.01

        with patch.object(mj, 'mj_step', side_effect=step):
            r = replay(a, trace([0], [0.004], [0.002], dt=0.004))
        self.assertEqual(r['steps'], 4)
        np.testing.assert_allclose(samples, [[0, 1], [0.012, 1], [0.014, -0.5], [0.013, -0.5]])
        first = r['first_unmet']
        self.assertEqual((first['code'], first['frame'], first['substep']), ('joint', 1, 1))
        self.assertAlmostEqual(first['t'], 0.002)
        self.assertAlmostEqual(r['max_joint_error'], 0.01)
        self.assertAlmostEqual(r['max_tcp_error'], 0.01)
        self.assertAlmostEqual(r['terminal']['links']['X'][3], 0.012)

    def test_transient_contact_and_return_with_clear_frame_ends(self):
        a = assembly(link('X', home=-0.05, shapes=[cylinder()]))
        for obstacle in [box(), cylinder()]:
            with self.subTest(kind=obstacle['kind']):
                r = replay(a, trace(a.home, [0.05], a.home), [obstacle])
                self.assertFalse(r['ok'])
                self.assertEqual(r['steps'], 40)
                self.assertEqual(r['contact_count'], 2)
                self.assertEqual(r['first_unmet']['code'], 'contact')
                self.assertEqual(r['first_unmet']['frame'], 1)
                for i, row in enumerate(r['contacts']):
                    self.assertEqual(row['geoms'], ['obstacle/0', 'shape/X/0'])
                    self.assertTrue(i * 0.1 < row['t'] <= row['deepest_t'] <= row['end'] < (i + 1) * 0.1)
                    self.assertEqual(len(row['point']), 3)
                    self.assertAlmostEqual(row['distance'], -0.02, places=4)
                self.assertLess(r['max_joint_error'], 1e-12)
                self.assertAlmostEqual(r['terminal']['q'][0], -0.05)

    def test_revolute_full_turn_can_hit_far_side(self):
        a = assembly(
            link('Swing', kind='revolute', axis=[0, 0, 1], limits=[0, 7], speed=70, shapes=[box(0.3)])
        )
        r = replay(a, trace([0], [math.tau]), [box(-0.3)])
        self.assertFalse(r['ok'])
        self.assertAlmostEqual(r['deepest']['deepest_t'], 0.05)
        self.assertAlmostEqual(r['terminal']['q'][0], math.tau)
        self.assertGreaterEqual(r['steps'], 315)

    def test_welded_and_fitted_pairs_do_not_hide_siblings_or_grandparent(self):
        rows = [
            link('Plinth', kind='fixed'),
            link('A', 'Plinth'),
            link('Bracket', 'A', 'fixed'),
            link('B', 'Bracket', shapes=[box(1)]),
            link('Pad', 'B', 'fixed', shapes=[box(1)]),
        ]
        r = replay(assembly(*rows), trace([0, 0]))
        self.assertTrue(r['ok'])
        self.assertEqual(r['exemptions']['same_rigid']['A'], ['shape/A/0', 'shape/Bracket/0'])
        self.assertEqual(len(r['exemptions']['initial_overlap']), 2)
        self.assertEqual(r['adjacent_pairs'], 6)
        rows[-1]['shapes'] = [box()]
        r = replay(assembly(*rows), trace([0, 0]))
        self.assertEqual(r['contact_count'], 1)
        self.assertEqual(r['contacts'][0]['geoms'], ['shape/Pad/0', 'shape/Plinth/0'])
        self.assertEqual(r['contacts'][0]['kind'], 'self')
        a = assembly(link('A'), link('Fixed', 'A', 'fixed', shapes=[box(1)]), link('B', shapes=[box(1)]))
        self.assertEqual(
            replay(a, trace([0, 0]))['first_unmet']['geoms'], ['shape/B/0', 'shape/Fixed/0']
        )

    def test_mount_clear_at_home_hits_stop_just_like_external_obstacle(self):
        stop = dict(box(), pose=[0, 0, 0.1, 0, 0, 0])
        rail = box(width=0.2)
        slide = link('Carriage', 'Frame', home=-0.05, speed=0.1, shapes=[stop])
        tr = trace(*[[-0.05 + i * 0.005] for i in range(21)], dt=0.05)
        for attached in (False, True):
            with self.subTest(attached=attached):
                base = link('Frame', kind='fixed', shapes=[rail, stop] if attached else [rail])
                r = replay(assembly(base, slide), tr, [] if attached else [stop])
                self.assertFalse(r['ok'])
                first = r['first_unmet']
                self.assertEqual(first['kind'], 'adjacent' if attached else 'obstacle')
                self.assertIn('shape/Frame/1' if attached else 'obstacle/0', first['geoms'])
                self.assertEqual((first['frame'], first['substep']), (7, 1))
                self.assertAlmostEqual(first['t'], 0.3 + 0.05 / 6)
                self.assertAlmostEqual(r['deepest']['deepest_t'], 0.5)
                self.assertAlmostEqual(r['deepest']['distance'], -0.02)
                self.assertEqual(r['exemptions']['initial_overlap'], [])

    def test_only_the_fitted_shape_pair_is_exempt_across_welds(self):
        # 两个都能动的刚体，挡块和触头分别装在两侧的固定延伸件上。
        stop = dict(box(), pose=[0, 0, 0.1, 0, 0, 0])
        a = assembly(
            link('Drive', kind='revolute', axis=[0, 0, 1], shapes=[box(width=0.2)]),
            link('EndStop', 'Drive', 'fixed', shapes=[stop]),
            link('Follower', 'Drive', home=-0.05),
            link('Contact', 'Follower', 'fixed', shapes=[stop]),
        )
        r = replay(a, trace(a.home, [0.1, 0.05]))
        self.assertEqual(r['candidate_pairs'], 4)
        self.assertEqual(r['contact_count'], 1)
        self.assertEqual(r['first_unmet']['joint'], 'Follower')
        self.assertEqual(r['first_unmet']['geoms'], ['shape/Contact/0', 'shape/EndStop/0'])
        self.assertEqual(r['first_unmet']['allowed_depth'], 0)
        fits = r['exemptions']['initial_overlap']
        self.assertEqual(len(fits), 1)
        self.assertEqual(fits[0]['geoms'], ['shape/Drive/0', 'shape/Follower/0'])
        self.assertAlmostEqual(fits[0]['initial_depth'], 0.02)
        self.assertIsNone(fits[0]['released_t'])

    def test_initial_penetration_allows_no_growth_beyond_one_micrometre(self):
        for left, right, method in [
            (box, box, 'mujoco'),
            (box, cylinder, 'aligned_box_cylinder'),
            (cylinder, box, 'aligned_box_cylinder'),
            (cylinder, cylinder, 'parallel_cylinders'),
        ]:
            a = assembly(
                link('Frame', kind='fixed', shapes=[left(0.015)]),
                link('Slide', 'Frame', shapes=[right()]),
            )
            for delta in (0.99e-6, 1e-6, 1.01e-6, 0.01):
                with self.subTest(left=left.__name__, right=right.__name__, delta=delta):
                    r = replay(a, trace(a.home, [delta]))
                    self.assertIs(r['ok'], delta <= 1e-6)
                    (fit,) = r['exemptions']['initial_overlap']
                    self.assertEqual(fit['method'], method)
                    self.assertAlmostEqual(fit['initial_depth'], 0.005, places=12)
                    self.assertAlmostEqual(fit['peak_depth'], 0.005 + delta, places=12)
                    if not r['ok']:
                        self.assertAlmostEqual(r['first_unmet']['allowed_depth'], 0.005, places=12)
                        self.assertAlmostEqual(r['deepest']['added_depth'], delta, places=12)
        # 初始穿入不足阈值时不再叠加一份豁免量。
        a = assembly(
            link('Frame', kind='fixed', shapes=[box(0.02 - 0.9e-6)]),
            link('Slide', 'Frame'),
        )
        r = replay(a, trace(a.home, [0.2e-6]))
        self.assertFalse(r['ok'])
        self.assertEqual(r['exemptions']['initial_overlap'], [])
        self.assertEqual(r['first_unmet']['allowed_depth'], 0)

    def test_one_fit_deepens_while_a_deeper_fit_recedes(self):
        a = assembly(
            link('Frame', kind='fixed', shapes=[box(0.015), box(-0.01)]),
            link('Slide', 'Frame'),
        )
        r = replay(a, trace(a.home, [0.002]))
        self.assertFalse(r['ok'])
        self.assertEqual(len(r['exemptions']['initial_overlap']), 2)
        self.assertEqual(r['contact_count'], 1)
        self.assertEqual(r['first_unmet']['geoms'], ['shape/Frame/0', 'shape/Slide/0'])
        self.assertAlmostEqual(r['first_unmet']['added_depth'], 0.0002)
        self.assertAlmostEqual(r['deepest']['added_depth'], 0.002)
        self.assertAlmostEqual(r['deepest']['distance'], -0.007)

    def test_separation_ends_initial_exemption(self):
        a = assembly(link('Bed', kind='fixed'), link('Slide', 'Bed'))
        r = replay(a, trace(a.home, [0.04], [0.01]))
        self.assertFalse(r['ok'])
        self.assertEqual(r['first_unmet']['frame'], 2)
        self.assertEqual(r['first_unmet']['allowed_depth'], 0)
        self.assertAlmostEqual(r['exemptions']['initial_overlap'][0]['released_t'], 0.05)
        self.assertAlmostEqual(r['deepest']['distance'], -0.01)

    def test_axial_slide_in_rotated_sleeve_remains_fitted(self):
        rod = dict(cylinder(), size=[0.008, 0.22], pose=[0, 0, 0, 0, math.pi / 2, 0])
        sleeve = dict(box(), size=[0.03, 0.07, 0.04])
        a = Assembly(
            {
                'base': [0.2, 0.1, 0.3, 0.4, -0.5, 0.6],
                'links': [
                    link('Sleeve', kind='fixed', shapes=[sleeve]),
                    link('Rod', 'Sleeve', shapes=[rod]),
                ],
                'tools': {'Probe': {'link': 'Rod', 'pose': [0] * 6}},
            }
        )
        r = replay(a, trace(a.home, [-0.07], [0.07]))
        self.assertTrue(r['ok'], r['first_unmet'])
        (fit,) = r['exemptions']['initial_overlap']
        self.assertEqual(fit['method'], 'aligned_box_cylinder')
        self.assertAlmostEqual(fit['initial_depth'], 0.028)
        self.assertAlmostEqual(fit['peak_depth'], 0.028)
        self.assertGreater(fit['raw_peak_depth'], 0)
        self.assertEqual(r['contacts'], [])

    def test_cylinder_enters_box_corner_and_pushes_against_end_faces(self):
        corner = assembly(
            link('Block', kind='fixed'),
            link('Rod', 'Block', origin=[0.015, 0.015, 0, 0, 0, 0], shapes=[cylinder()]),
        )
        r = replay(corner, trace(corner.home, [-0.002]))
        self.assertAlmostEqual(r['deepest']['allowed_depth'], 0.01 - math.hypot(0.005, 0.005))
        self.assertAlmostEqual(r['deepest']['distance'], math.hypot(0.003, 0.005) - 0.01)
        for stop, z in [(box(), 0.025), (cylinder(), 0.035)]:
            with self.subTest(stop=stop['kind']):
                rod = dict(cylinder(), pose=[0, 0, z, 0, math.pi, 0])
                a = assembly(
                    link('Stop', kind='fixed', shapes=[stop]),
                    link('Rod', 'Stop', axis=[0, 0, -1], shapes=[rod]),
                )
                r = replay(a, trace(a.home, [0.002]))
                self.assertAlmostEqual(r['deepest']['allowed_depth'], 0.005)
                self.assertAlmostEqual(r['deepest']['added_depth'], 0.002)

    def test_rotating_child_can_hit_its_own_parent(self):
        a = assembly(
            link('Stand', kind='fixed', shapes=[box(-0.1)]),
            link(
                'Pivot',
                'Stand',
                'revolute',
                axis=[0, 0, 1],
                limits=[0, 7],
                speed=70,
                shapes=[box(0.1)],
            ),
        )
        r = replay(a, trace(a.home, [math.tau]))
        self.assertFalse(r['ok'])
        self.assertEqual(r['first_unmet']['kind'], 'adjacent')
        self.assertAlmostEqual(r['deepest']['deepest_t'], 0.05)

    def test_static_obstacle_pair_and_one_micrometre_threshold(self):
        a = assembly(
            link('Post', kind='fixed', shapes=[box(width=0.1)]), link('X', 'Post', shapes=[box(2)])
        )
        for depth in [0, 0.99e-6, 1e-6, 1.01e-6]:
            obs = [box(0.1 - depth, 0.1)]
            self.assertIs(replay(a, trace([0]), obs)['ok'], depth <= 1e-6)
        obs = [box()]
        r = replay(a, trace([0]), obs)
        self.assertEqual(r['first_unmet']['geoms'], ['obstacle/0', 'shape/Post/0'])
        root = ET.fromstring(backend.xml(a, obs))
        root.remove(root.find('contact'))
        r = replay(a, trace([0]), obs, ET.tostring(root, encoding='unicode'))
        self.assertEqual(r['first_unmet']['field'], 'contact.pair.count')
        r = replay(a, trace([0]), [box(3), box(3)])
        self.assertTrue(r['ok'])
        self.assertEqual(r['exemptions']['obstacle_group'], ['obstacle/0', 'obstacle/1'])

    def test_contact_evidence_is_bounded(self):
        a = assembly(link('X'))
        r = replay(a, trace([0]), [box(0.015)] * 40 + [box()])
        self.assertEqual(len(r['contacts']), 32)
        self.assertEqual(r['contact_count'], 41)
        self.assertEqual(r['deepest']['geoms'][0], 'obstacle/40')

    def test_full_depth_and_pose_and_pair_budgets(self):
        rows = [
            link(
                f'L{i}',
                f'L{i - 1}' if i else 'base',
                'fixed' if i < 32 else 'prismatic',
                origin=[0.1, 0, 0, 0, 0, 0],
            )
            for i in range(44)
        ]
        a = assembly(*rows)
        r = replay(a, trace(a.home))
        self.assertTrue(r['ok'], r['first_unmet'])
        self.assertEqual(len(r['terminal']['links']), 45)
        self.assertAlmostEqual(r['terminal']['tools']['Probe'][3], 4.4)
        self.assertEqual(r['candidate_pairs'], 32 * 12 + 66)
        self.assertEqual(r['adjacent_pairs'], 32 + 11)
        with self.assertRaisesRegex(ValueError, '世界位姿'):
            replay(a, trace(a.home, a.home, dt=1000))
        with self.assertRaisesRegex(ValueError, '候选碰撞对'):
            # 46001 次采样，漏掉相邻的 43 对时会错误放行。
            replay(a, trace(a.home, a.home, dt=460))

    def test_only_interpolated_reference_is_wrong(self):
        a = assembly(link('X'))
        original = a.fk

        def perturbed(q):
            links, tools = original(q)
            if 0.001 < q[0] < 0.003:
                tools['Probe'][1, 3] += 0.01
            return links, tools

        with patch.object(a, 'fk', side_effect=perturbed):
            r = replay(a, trace([0], [0.004], dt=0.002))
        self.assertFalse(r['ok'])
        self.assertAlmostEqual(r['first_unmet']['engine_time'], 0.001)
        self.assertAlmostEqual(r['peaks']['tool_position']['actual'][1], 0)
        self.assertAlmostEqual(r['max_tcp_error'], 0.01)
        self.assertAlmostEqual(r['terminal']['tools']['Probe'][3], 0.004)

    def test_invalid_evidence_and_resource_limits(self):
        a = assembly(link('X'))
        for bad in [
            trace(),
            trace([], dt=1),
            trace([0], dt=False),
            trace([0], dt=0),
            trace([math.inf]),
            trace([True]),
            trace([10**400]),
            trace([0, 0]),
            {'dt': 0.1, 'frames': [{'t': 0, 'q': [0]}] * 100002},
            {'dt': 0.1, 'frames': [{'t': 0, 'q': [0]}, {'t': 0.12, 'q': [0]}]},
            {'dt': 0.1, 'frames': [{'t': 0, 'q': [0], 'tools': {}}]},
        ]:
            with self.assertRaises(ValueError):
                replay(a, bad)
        with self.assertRaisesRegex(ValueError, '积分子步'):
            replay(a, trace([0], [0], dt=3000))
        self.assertEqual(replay(a, trace([0], [1.1]))['first_unmet']['code'], 'limit')
        self.assertEqual(replay(a, trace([0], [0.3]))['first_unmet']['code'], 'speed')
        self.assertEqual(replay(a, trace([0.1]))['first_unmet']['code'], 'joint')


@unittest.skipUnless(mj, '需要可选依赖 mujoco')
class Continuous(unittest.TestCase):
    def test_foil_through_external_and_parent_stop_on_failed_prefix(self):
        foil = box(width=0.001)
        stop = box(0.0025, 0.001)
        for attached in (False, True):
            with self.subTest(attached=attached):
                bed = link('Bed', kind='fixed', shapes=[stop] if attached else [box(2)])
                a = assembly(bed, link('Slide', 'Bed', home=-0.05, shapes=[foil]))
                obstacles = [] if attached else [stop]
                tr = dict(trace(a.home, [0], [0.05], dt=0.05), ok=False, first_unmet={'t': 0.1})
                r = replay(a, tr, obstacles)
                self.assertFalse(r['ok'])
                self.assertEqual((r['steps'], r['contact_count']), (20, 1))
                first = r['first_unmet']
                self.assertEqual(first['code'], 'contact')
                self.assertEqual(first['kind'], 'adjacent' if attached else 'obstacle')
                self.assertEqual(first['method'], 'continuous_sat')
                self.assertAlmostEqual(first['t'], 0.0525)
                self.assertAlmostEqual(first['engine_time'], first['t'])
                self.assertAlmostEqual(first['distance'], -0.001)
                np.testing.assert_allclose(first['interval'], [0.051501, 0.053499], atol=2e-12, rtol=0)
                self.assertEqual((first['frame'], first['substep']), (2, 1))
                self.assertAlmostEqual(r['terminal']['q'][0], 0.05)
                for length in (1, 2):
                    short = replay(a, dict(tr, frames=tr['frames'][:length]), obstacles)
                    self.assertTrue(short['ok'])
                    self.assertEqual(short['steps'], 10 * (length - 1))
                    self.assertIsNone(short['first_unmet'])

    def test_tiny_skew_boxes_cross_off_midpoint_and_respect_tolerance(self):
        tiny = dict(box(), size=[50e-6, 60e-6, 70e-6], pose=[0, 0, 0, 0.4, -0.7, 0.8])
        a = assembly(link('Track', axis=[0.6, 0, 0.8], shapes=[tiny]))
        target = dict(tiny, pose=[0.6 * 0.00167, 0, 0.8 * 0.00167, -0.8, 0.5, 1.2])
        tr = trace(a.home, [0.01], dt=0.01)
        r = replay(a, tr, [target])
        self.assertEqual(r['steps'], 2)
        self.assertAlmostEqual(r['first_unmet']['t'], 0.00167)
        self.assertEqual(r['first_unmet']['method'], 'continuous_sat')
        self.assertEqual(r, replay(a, tr, [target]))
        cube = dict(box(), size=[50e-6] * 3)
        a = assembly(link('Track', shapes=[cube]))
        for depth in (0.99e-6, 1e-6, 1.01e-6):
            stop = dict(cube, pose=[0.00167, 50e-6 - depth, 0, 0, 0, 0])
            self.assertIs(replay(a, tr, [stop])['ok'], depth <= 1e-6)

    def test_skew_rod_edge_cross_product_is_the_only_separating_axis(self):
        rod = dict(box(), size=[0.12, 0.0006, 0.0006])
        angles = [0.4, 0.6, 0.9]
        rotation = matrix([0, 0, 0, *angles])[:3, :3]
        normal = np.cross([1, 0, 0], rotation[:, 0])
        normal /= np.linalg.norm(normal)
        offset = 0.00095 * normal
        axes = np.vstack((np.eye(3), rotation.T))
        half = np.array(rod['size']) / 2
        self.assertTrue(np.all(np.abs(axes @ offset) < (np.abs(axes) + np.abs(axes @ rotation)) @ half))
        self.assertGreater(normal @ offset, (np.abs(normal) + np.abs(normal @ rotation)) @ half)
        a = assembly(link('Rod', home=-0.0025, shapes=[rod]))
        r = replay(a, trace(a.home, [0.0025], dt=0.01), [dict(rod, pose=[*offset.tolist(), *angles])])
        self.assertTrue(r['ok'], r['first_unmet'])

    def test_two_moving_branches_with_rotating_common_parent(self):
        a = assembly(
            link('Table', kind='revolute', axis=[0, 0, 1], shapes=[box(2)]),
            link('Left', 'Table', home=-0.00137, shapes=[box(width=0.0001)]),
            link('Right', 'Table', axis=[-1, 0, 0], home=-0.00137, shapes=[box(width=0.0001)]),
        )
        r = replay(a, trace(a.home, [0.02, 0.00863, 0.00863], dt=0.01))
        first = r['first_unmet']
        self.assertEqual(first['kind'], 'self')
        self.assertEqual(first['method'], 'continuous_sat')
        self.assertAlmostEqual(first['t'], 0.00137)
        self.assertEqual(first['geoms'], ['shape/Left/0', 'shape/Right/0'])

    def test_fitted_pair_deepens_and_releases_within_one_step(self):
        a = assembly(
            link('Guide', kind='fixed', shapes=[box(0.0008, 0.001)]),
            link('Slide', 'Guide', shapes=[box(width=0.001)]),
        )
        r = replay(a, trace(a.home, [0.01], dt=0.01))
        first = r['first_unmet']
        self.assertEqual(first['joint'], 'Slide')
        self.assertAlmostEqual(first['allowed_depth'], 0.0002)
        self.assertAlmostEqual(first['added_depth'], 0.0008)
        self.assertEqual(r['contact_count'], 1)
        (fit,) = r['exemptions']['initial_overlap']
        self.assertAlmostEqual(fit['released_t'], 0.005)
        self.assertAlmostEqual(fit['peak_depth'], 0.001)
        self.assertAlmostEqual(fit['peak_t'], first['t'])

    def test_rotating_fit_can_leave_but_not_return_across_one_substep(self):
        # 触头绕半径 0.8 m 的圆弧转动，在零角与导板相距 20 µm，±0.01 rad 均穿入。
        guide = dict(box(0.79798), size=[0.002, 0.2, 0.01])
        for tip in (dict(box(0.8), size=[0.002, 0.002, 0.01]), dict(cylinder(0.8), size=[0.001, 0.01])):
            with self.subTest(tip=tip['kind']):
                a = assembly(
                    link('Guide', kind='fixed', shapes=[guide]),
                    link('Rotor', 'Guide', 'revolute', axis=[0, 0, 1], home=-0.01, shapes=[tip]),
                )
                clear = replay(a, trace(a.home, [0.0], dt=0.02))
                self.assertTrue(clear['ok'], clear['first_unmet'])
                self.assertIsNotNone(clear['exemptions']['initial_overlap'][0]['released_t'])
                r = replay(a, trace(a.home, [0.03], dt=0.02))
                (fit,) = r['exemptions']['initial_overlap']
                self.assertAlmostEqual(fit['released_t'], 0.005)
                first = r['first_unmet']
                self.assertEqual(first['code'], 'contact')
                self.assertEqual(first['allowed_depth'], 0)
                self.assertAlmostEqual(first['t'], 0.01)
                self.assertAlmostEqual(-first['distance'], fit['initial_depth'])

    def test_thin_parallel_cylinders_cross_or_miss_in_a_single_substep(self):
        pin = dict(cylinder(), size=[0.00002, 0.001])
        a = assembly(link('Pin', shapes=[pin]))
        tr = trace(a.home, [0.01], dt=0.01)
        for y in (0, 0.000041):
            stop = dict(pin, pose=[0.0017, y, 0, 0, math.pi, 0])
            r = replay(a, tr, [stop])
            if y:
                self.assertTrue(r['ok'], r['first_unmet'])
            else:
                self.assertEqual(r['first_unmet']['method'], 'adaptive')
                self.assertAlmostEqual(r['first_unmet']['t'], 0.0017, delta=0.00004)

    def _arc(self, shape, gap=0.0):
        shape = dict(shape, pose=[0.8, 0, 0, *shape['pose'][3:]])
        a = assembly(link('Swing', kind='revolute', axis=[0, 0, 1], shapes=[shape]))
        angle = 0.00637
        target = [(0.8 + gap) * math.cos(angle), (0.8 + gap) * math.sin(angle), 0, 0, 0, 0]
        return replay(a, trace(a.home, [0.04], dt=0.02), [dict(box(), size=[40e-6] * 3, pose=target)])

    def test_rotating_thin_box_and_cylinders_hit_between_samples(self):
        for shape in (
            dict(box(), size=[40e-6] * 3),
            dict(cylinder(), size=[20e-6, 0.001]),
            dict(cylinder(), size=[20e-6, 0.0002], pose=[0, 0, 0, 0.5, 0.8, 0.3]),
        ):
            with self.subTest(shape=shape):
                r = self._arc(shape)
                self.assertEqual(r['steps'], 2)
                self.assertEqual(r['first_unmet']['method'], 'adaptive')
                self.assertLess(abs(r['first_unmet']['t'] - 0.003185), 0.00004)
                self.assertTrue(self._arc(shape, 0.001)['ok'])

    def test_multiple_rotations_and_extension_follow_the_arc_not_the_chord(self):
        tip = dict(box(0.8), size=[8e-6] * 3)
        a = assembly(
            link('BaseTurn', kind='revolute', axis=[0, 0, 1], shapes=[box(-2)]),
            link('Wrist', 'BaseTurn', 'revolute', axis=[0, 1, 0], shapes=[box(-1)]),
            link('Reach', 'Wrist', shapes=[tip]),
        )
        end = np.array([0.04, 0.032, 0.009])
        at = 0.137
        position = (a.fk(end * at)[0]['Reach'] @ matrix(tip['pose']))[:3, 3]
        stop = dict(tip, pose=[*position.tolist(), 0, 0, 0])
        r = replay(a, trace(a.home, end.tolist(), dt=0.02), [stop])
        self.assertEqual(r['steps'], 2)
        self.assertEqual(r['first_unmet']['method'], 'adaptive')
        self.assertAlmostEqual(r['first_unmet']['t'], 0.02 * at, delta=5e-6)

    def test_unresolved_bounds_fail_closed_without_inventing_contact(self):
        for limit in ('_MAX_DEPTH', '_MAX_NODES'):
            with self.subTest(limit=limit), patch.object(continuous, limit, 0):
                r = self._arc(dict(box(), size=[40e-6] * 3))
                self.assertFalse(r['ok'])
                self.assertEqual(r['first_unmet']['code'], 'ccd_unresolved')
                self.assertEqual(r['first_unmet']['interval'], [0.0, 0.01])
                self.assertEqual(r['contacts'], [])
                self.assertEqual(r['terminal']['q'], [0.04])
