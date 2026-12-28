import json
import math
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from robotics import mj

try:
    import mujoco
except ImportError:
    mujoco = None


def robot(kind='gantry', pose=(2, 2, 0), tcp=(2, 2, 0.8)):
    return dict(
        kind=kind,
        pose=list(pose),
        tcp=list(tcp),
        height=0.6,
        radius=0.2,
        wheel_radius=0.07,
        wheelbase=0.32,
        links=[0.8, 0.4],
        reach=1.2,
        z_range=[0, 3],
    )


def obj(kind, xyz, size=(0.12, 0.12, 0.2), *, yaw=0, solid=True, motion=()):
    return dict(
        kind=kind, pose=[*xyz, yaw], size=list(size), color='#367f9a', solid=solid, motion=list(motion)
    )


def state(r, q, *, pose=None, tcp=None, wheels=(0, 0)):
    return dict(pose=pose or r['pose'], tcp=tcp or r['tcp'], q=q, wheels=list(wheels))


def plan(robots, **objects):
    return dict(dt=0.1, scene=dict(size=[10, 6], height=3, objects=objects), robots=robots)


def replay(p, *frames):
    result = mj.evaluate(p, dict(frames=list(frames)), mj.xml(p))
    json.dumps(result, allow_nan=False)
    return result


class Generator(unittest.TestCase):
    def test_no_external_input_or_assets(self):
        p = plan({'a': robot(), 'b': robot('mobile')}, crate=obj('box', [5, 2, 0.3]))
        text = mj.xml(p)
        root = ET.fromstring(text)
        self.assertEqual(root.tag, 'mujoco')
        self.assertFalse(any('file' in e.attrib or e.tag == 'include' for e in root.iter()))
        self.assertEqual(text, mj.xml(json.loads(json.dumps(p, sort_keys=True))))
        for other in (text + ' ', '<mujoco><include file="other.xml"/></mujoco>', None):
            with self.assertRaisesRegex(ValueError, 'xml_text'):
                mj.evaluate(p, {}, other)
        p['scene']['objects']['crate']['pose'][0] += 0.1
        with self.assertRaisesRegex(ValueError, 'xml_text'):
            mj.evaluate(p, {}, text)


@unittest.skipUnless(mujoco, '需要可选依赖 mujoco')
class Replay(unittest.TestCase):
    def test_standalone_reset_and_integrated_mixed_motion(self):
        half = math.pi / 2
        m = robot('mobile', [1, 1, 0], [1.1, 1, 0.5])
        g = robot('gantry', [4, 2, half], [4.25, 2.5, 0.7])
        a = robot('arm', [7, 2, 0], [7.8, 2.4, 0.45])
        p = plan(
            dict(m=m, g=g, a=a),
            payload=obj('item', m['tcp'], solid=False),
            shade=obj('fixture', [4, 2, 0.3], solid=False),
        )
        model = mujoco.MjModel.from_xml_string(mj.xml(p))
        data = mujoco.MjData(model)
        mujoco.mj_forward(model, data)
        self.assertEqual((model.nq, model.nsite, model.ncam, model.nlight), (14, 3, 2, 2))
        for rid, r in p['robots'].items():
            self.assertLess(math.dist(data.site(f'robot/{rid}/tcp').xpos, r['tcp']), 1e-12)
        first = dict(
            m=state(m, [0.1, 0, 0.5]), g=state(g, [0.5, -0.25, 0.7]), a=state(a, [0, half, 0.45])
        )
        last = dict(
            m=state(m, [0.2, 0, 0.6], pose=[1.2, 1.3, half], tcp=[1.2, 1.5, 0.6], wheels=[4, 5]),
            g=state(g, [0.75, 0.1, 0.3], tcp=[3.9, 2.75, 0.3]),
            a=state(a, [half, 0, 1.2], tcp=[7, 3.2, 1.2]),
        )
        frames = []
        for t, rows in [(0, first), (0.1, last)]:
            rows['m']['held'] = 'payload'
            frames.append(dict(t=t, robots=rows, items={'payload': rows['m']['tcp']}))
        result = replay(p, *frames)
        self.assertTrue(result['ok'], result)
        self.assertEqual((result['frames'], result['steps']), (2, 10))
        self.assertEqual(result['version'], mujoco.__version__)
        self.assertLess(result['max_tcp_error'], 1e-12)
        self.assertLess(result['max_joint_error'], 1e-12)
        end = result['samples'][-1]
        self.assertAlmostEqual(end['engine_time'], 0.1)
        self.assertLess(math.dist(end['robots']['m']['wheels'], [4, 5]), 1e-12)
        self.assertEqual(end['items']['payload'], last['m']['tcp'])
        self.assertLess(math.dist(end['robots']['a']['q'], [half, 0, 1.2]), 1e-12)

    def test_tcp_mismatch_and_contact_use_engine_site(self):
        r = robot()
        f = dict(t=0, robots={'r': state(r, [0.25, 0, 0.8])})
        result = replay(plan({'r': r}), f)
        self.assertFalse(result['ok'])
        self.assertEqual(result['contacts'], [])
        self.assertAlmostEqual(result['max_tcp_error'], 0.25)
        self.assertEqual(result['samples'][0]['robots']['r']['tcp'], [2.25, 2, 0.8])
        hit = replay(plan({'r': r}, bar=obj('cylinder', [2.25, 2, 0.8])), f)
        self.assertEqual(hit['contacts'][0]['geoms'], ['robot/r/tcp', 'object/bar'])
        f['robots']['r']['tcp'] = [2.25, 2, 0.8]
        hit = replay(plan({'r': r}, bar=obj('box', [2.25, 2, 0.8])), f)
        self.assertEqual(hit['max_tcp_error'], 0)
        self.assertFalse(hit['ok'])

    def test_base_against_rotated_box_and_between_frame_cylinder(self):
        for kind in ('gantry', 'mobile'):
            with self.subTest(kind=kind):
                r = robot(kind)
                rows = {'r': state(r, [0, 0, 0.8])}
                start, end = dict(t=0, robots=rows), dict(t=0.1, robots=rows)
                box = obj('wall', [2.32, 2, 0.25], [0.1, 0.36, 0.4])
                p = plan({'r': r}, wall=box)
                self.assertTrue(replay(p, start)['ok'])
                box['pose'][3] = math.pi / 2
                hit = replay(p, start, end)
                self.assertFalse(hit['ok'])
                self.assertEqual(len(hit['contacts']), 1)
                c = hit['contacts'][0]
                self.assertEqual((c['objects'], c['t'], c['end']), (['r', 'wall'], 0, 0.1))
                self.assertAlmostEqual(c['distance'], -0.06, places=5)
                path = [[0, 3, 2], [0.04, 3, 2], [0.043, 2, 2], [0.046, 3, 2]]
                obstacle = obj('cylinder', [3, 2, 0.3], motion=path)
                hit = replay(plan({'r': r}, moving=obstacle), start, end)
                self.assertFalse(hit['ok'])
                self.assertEqual(hit['contacts'][0]['t'], 0.043)
                self.assertEqual(hit['contacts'][0]['geoms'], ['robot/r/base', 'object/moving'])

    def test_mobile_crosses_moving_box_with_clear_endpoints(self):
        r = robot('mobile', [1, 2, 0], [1, 2, 0.8])
        p = plan(
            {'r': r}, cross=obj('obstacle', [1.5, 1.5, 0.3], motion=[[0, 1.5, 1.5], [0.1, 1.5, 2.5]])
        )
        first = state(r, [0, 0, 0.8])
        last = state(r, [0, 0, 0.8], pose=[2, 2, 0], tcp=[2, 2, 0.8], wheels=[14, 14])
        result = replay(p, dict(t=0, robots={'r': first}), dict(t=0.1, robots={'r': last}))
        self.assertFalse(result['ok'])
        self.assertEqual(len(result['contacts']), 1)
        c = result['contacts'][0]
        self.assertEqual(c['objects'], ['r', 'cross'])
        self.assertTrue(0 < c['t'] <= 0.05 <= c['end'] < 0.1)
        self.assertLess(result['max_tcp_error'], 1e-12)

    def test_robot_pairs_and_room_boundaries(self):
        for kinds in [('gantry', 'gantry'), ('gantry', 'mobile'), ('mobile', 'mobile')]:
            with self.subTest(kinds=kinds):
                a = robot(kinds[0])
                b = robot(kinds[1], [2.3, 2, 0], [2.3, 2, 0.8])
                rows = dict(a=state(a, [0, 0, 0.8]), b=state(b, [0, 0, 0.8]))
                result = replay(plan(dict(a=a, b=b)), dict(t=0, robots=rows))
                self.assertFalse(result['ok'])
                self.assertEqual(set(result['contacts'][0]['objects']), {'a', 'b'})
        r = robot('mobile', [0.2, 2, 0], [0.2, 2, 0])
        row = state(r, [0, 0, 0])
        self.assertTrue(replay(plan({'r': r}), dict(t=0, robots={'r': row}))['ok'])
        row['pose'][0] = row['tcp'][0] = 0.1
        result = replay(plan({'r': r}), dict(t=0, robots={'r': row}))
        self.assertEqual(result['contacts'][0]['objects'], ['r', 'boundary/xmin'])

    def test_opposing_tcp_contact_at_endpoint_and_between_frames(self):
        left = robot('gantry', [1, 2, 0], [1.5, 2, 1])
        right = robot('gantry', [3, 2, 0], [2.5, 2, 1])
        p = plan(dict(left=left, right=right))

        def frame(t, x, dz=0):
            a = state(left, [x - 1, 0, 1], tcp=[x, 2, 1])
            b = state(right, [1 - x, 0, 1 + dz], tcp=[4 - x, 2, 1 + dz])
            return dict(t=t, robots=dict(left=a, right=b))

        for x, time in [(2, 0.1), (2.5, 0.05)]:
            with self.subTest(x=x):
                result = replay(p, frame(0, 1.5), frame(0.1, x))
                self.assertFalse(result['ok'])
                self.assertEqual(len(result['contacts']), 1)
                c = result['contacts'][0]
                self.assertEqual(set(c['geoms']), {'robot/left/tcp', 'robot/right/tcp'})
                self.assertAlmostEqual(c['deepest_t'], time)
                self.assertAlmostEqual(c['distance'], -0.01)
        self.assertTrue(replay(p, frame(0, 1.5, 0.011), frame(0.1, 2.5, 0.011))['ok'])

    def test_tcp_hits_only_the_other_base(self):
        for first in ('gantry', 'mobile'):
            for second in ('gantry', 'mobile'):
                with self.subTest(first=first, second=second):
                    a = robot(first, [1, 2, 0], [1, 2, 0.3])
                    b = robot(second, [2, 2, 0], [2, 2, 0.3])
                    p = plan(dict(a=a, b=b))
                    rows = dict(a=state(a, [0, 0, 0.3]), b=state(b, [0, 0, 0.3]))
                    self.assertTrue(replay(p, dict(t=0, robots=rows))['ok'])
                    rows['a'] = state(a, [0.9, 0, 0.3], tcp=[1.9, 2, 0.3])
                    hit = replay(p, dict(t=0, robots=rows))
                    self.assertFalse(hit['ok'])
                    self.assertEqual(len(hit['contacts']), 1)
                    self.assertEqual(set(hit['contacts'][0]['geoms']), {'robot/a/tcp', 'robot/b/base'})

    def test_arm_substep_linear_reference_and_arc(self):
        r = robot('arm', [2, 2, 0], [2.6, 2, 1])
        r.update(links=[1, 0.5], reach=1.5)
        p = dict(plan({'r': r}), dt=1.0)
        elbow = math.acos(0.6**2 - 1.25)
        shoulder = -math.atan2(0.5 * math.sin(elbow), 1 + 0.5 * math.cos(elbow))

        def frame(t, angle, op):
            tcp = [2 + 0.6 * math.cos(angle), 2 + 0.6 * math.sin(angle), 1]
            row = state(r, [shoulder + angle, elbow, 1], tcp=tcp)
            return dict(t=t, robots={'r': dict(row, op=op, step='job/1')})

        start = frame(0, 0, 'idle')
        hit = replay(p, start, frame(1, math.pi, 'move'))
        self.assertFalse(hit['ok'])
        self.assertLess(hit['max_tcp_error'], 1e-12)
        self.assertEqual(hit['contacts'], [])
        diag = hit['arm_substeps']
        self.assertEqual(diag['count'], 99)
        self.assertAlmostEqual(diag['max_deviation'], 0.6)
        self.assertAlmostEqual(diag['peak']['t'], 0.5)
        self.assertEqual(diag['first_unreachable']['robot'], 'r')
        self.assertLess(diag['first_unreachable']['radius'], 0.5)
        for deviation, expected in [(0.00099, True), (0.001, True), (0.00101, False)]:
            with self.subTest(deviation=deviation):
                angle = 2 * math.acos(1 - deviation / 0.6)
                check = replay(dict(p, dt=0.01), start, frame(0.01, angle, 'path'))
                self.assertIs(check['ok'], expected)
                self.assertAlmostEqual(check['arm_substeps']['max_deviation'], deviation)
                self.assertIsNone(check['arm_substeps']['first_unreachable'])
        arc = replay(p, start, frame(1, math.pi / 2, 'arc'), frame(2, math.pi, 'arc'))
        self.assertTrue(arc['ok'])
        self.assertEqual(arc['arm_substeps']['count'], 0)

    def test_rigid_payload_and_unmodified_endpoint_evidence(self):
        r = robot('arm', [2, 2, 0], [3, 2, 1])
        r.update(links=[0.75, 0.75], reach=1.5)
        part = obj('item', [3, 2, 1], solid=False, yaw=0.2)
        p = dict(plan({'r': r}, part=part), dt=1.0)
        bend = math.acos(2 / 3)

        def frame(t, op, angle, xyz):
            tcp = [2 + math.cos(angle), 2 + math.sin(angle), 1]
            row = state(r, [angle - bend, 2 * bend, 1], tcp=tcp)
            row.update(op=op, held='part' if op not in ('release', 'idle') else None)
            return dict(t=t, robots={'r': row}, items={'part': xyz})

        idle = frame(0, 'idle', 0, [3, 2, 1])
        grip = frame(1, 'grip', 0, [3, 2, 1])
        move = frame(2, 'move', math.pi / 2, [2, 3, 1])
        release = frame(3, 'release', math.pi / 2, [2, 3, 1])
        result = replay(p, idle, grip, move, release)
        self.assertFalse(result['ok'])
        self.assertAlmostEqual(result['arm_substeps']['max_deviation'], 1 - math.sqrt(0.5))
        peak = result['arm_substeps']['peak']
        self.assertAlmostEqual(peak['t'], 1.5)
        self.assertEqual(peak['item_xyz'], peak['tcp'])
        self.assertEqual(result['held_items']['substeps'], 198)
        self.assertEqual(result['held_items']['max_substep_error'], 0)
        self.assertLess(result['held_items']['max_endpoint_error'], 1e-12)
        self.assertAlmostEqual(result['samples'][-1]['item_yaw']['part'], 0.2 + math.pi / 2)
        arc = frame(2, 'arc', math.pi / 2, [2, 3, 1])
        self.assertTrue(replay(p, idle, grip, arc, release)['ok'])
        for i in (1, 2, 3):
            with self.subTest(frame=i):
                frames = [idle, grip, arc, release]
                bad = [*frames[i]['items']['part'][:2], 1.02]
                frames[i] = dict(frames[i], items={'part': bad})
                hit = replay(p, *frames)
                self.assertFalse(hit['ok'])
                self.assertAlmostEqual(hit['held_items']['max_endpoint_error'], 0.02)
                self.assertEqual(hit['held_items']['worst_endpoint']['t'], i)
                self.assertEqual(hit['samples'][i]['items']['part'], bad)

    def test_both_arm_links_hit_only_external_solids(self):
        r = robot('arm', [2, 2, 0], [3.2, 2, 0.9])
        start = dict(t=0, robots={'r': state(r, [0, 0, 0.9])})
        for link, kind, x in [('link1', 'box', 2.5), ('link2', 'cylinder', 3.0)]:
            with self.subTest(link=link):
                post = obj(kind, [x, 2, 0.6])
                p = plan({'r': r}, post=post)
                hit = replay(p, start)
                self.assertFalse(hit['ok'])
                self.assertEqual(len(hit['contacts']), 1)
                self.assertEqual(hit['contacts'][0]['geoms'], [f'robot/r/{link}', 'object/post'])
                post['solid'] = False
                self.assertTrue(replay(p, start)['ok'])
        # Both the wrist and the base overlap their own link capsules.
        close = state(r, [0, 0, 0.632], tcp=[3.2, 2, 0.632])
        self.assertTrue(replay(plan({'r': r}), dict(t=0, robots={'r': close}))['ok'])
        moving = obj('box', [2.5, 1.5, 0.6], motion=[[0, 2.5, 1.5], [0.1, 2.5, 2.5]])
        hit = replay(plan({'r': r}, moving=moving), start, dict(start, t=0.1))
        self.assertFalse(hit['ok'])
        self.assertTrue(0 < hit['contacts'][0]['t'] < 0.1)
        self.assertEqual(hit['contacts'][0]['geoms'], ['robot/r/link1', 'object/moving'])

    def test_base_yaw_wrap_and_fixed_mount(self):
        r = robot('mobile', [2, 2, math.pi], [1, 2, 0.8])
        a = dict(t=0, robots={'r': state(r, [1, 0, 0.8])})
        b = dict(t=0.1, robots={'r': state(r, [1, 0, 0.8], pose=[2, 2, -math.pi])})
        self.assertTrue(replay(plan({'r': r}, post=obj('box', [3, 2, 0.8])), a, b)['ok'])
        r['kind'] = 'gantry'
        b['robots']['r']['pose'][0] += 0.1
        result = replay(plan({'r': r}), a, b)
        self.assertFalse(result['ok'])
        self.assertAlmostEqual(result['max_pose_error'], 0.1)

    def test_incomplete_or_nonfinite_evidence(self):
        r = robot()
        p = plan({'r': r})
        f = dict(t=0, robots={'r': state(r, [0, 0, 0.8])})
        with self.assertRaisesRegex(ValueError, 'frames'):
            replay(p)
        with self.assertRaisesRegex(ValueError, r'frames\[1\].t'):
            replay(p, f, f)
        with self.assertRaisesRegex(ValueError, 'dt'):
            replay(p, f, dict(f, t=0.2))
        f['robots']['r']['q'][0] = math.nan
        with self.assertRaisesRegex(ValueError, 'robots.r.q'):
            replay(p, f)
