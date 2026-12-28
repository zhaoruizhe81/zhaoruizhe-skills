"""Focused v2 payload checks, using measured traces from the ordinary controller."""

import math
import sys
import unittest
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load
from robotics import audit, engine, model, payload


def example(name):
    return load(ROOT / 'examples' / 'platform' / f'{name}.json')


def obj(kind, x, y, z, size, yaw=0, **extra):
    return dict(kind=kind, pose=[x, y, z, yaw], size=size, **extra)


def transport(z=0.5):
    objects = {'part': obj('item', 1, 2, z, [0.2, 0.2, 0.1])}
    if z > 0.05:
        objects['table'] = obj('fixture', 5, 2, (z - 0.05) / 2, [0.6, 0.6, z - 0.05])
    steps = [
        dict(op='grip', item='part'),
        dict(op='move', to=[5, 2, z]),
        dict(op='release', item='part'),
    ]
    return dict(
        version=2,
        title='单周期搬运',
        dt=1,
        timeout=10,
        scene=dict(size=[6, 5], objects=objects),
        robots=dict(R=dict(kind='gantry', pose=[3, 4, 0], tcp=[1, 2, z], reach=4, speed=4)),
        tasks=dict(job=dict(robot='R', steps=steps)),
        checks=[dict(id='done', kind='count', op='release', exact=1)],
    )


def aisle(hold=False):
    """The two P29 gate plans differ only in the order of delay and release."""
    wait = dict(op='delay', seconds=7)
    drop = dict(op='release', item='cargo')
    return dict(
        version=2,
        title='Released cargo in aisle',
        dt=0.1,
        timeout=20,
        scene=dict(size=[6, 5], objects=dict(cargo=obj('item', 3, 3, 0.1, [0.3, 0.4, 0.2]))),
        robots=dict(
            Crane=dict(kind='gantry', pose=[3, 3.5, 0], tcp=[3, 3, 0.1], speed=1, reach=2),
            Cart=dict(kind='mobile', pose=[1, 2.3, 0], speed=1, radius=0.25, height=0.55),
        ),
        tasks=dict(
            Drop=dict(robot='Crane', steps=[
                dict(op='grip', item='cargo'),
                dict(op='move', to=[3, 2, 0.1]),
                *([wait, drop] if hold else [drop, wait]),
            ]),
            Drive=dict(robot='Cart', start=3, steps=[dict(op='navigate', goal=[5, 2.3, 0])]),
        ),
        checks=[
            dict(id='end', kind='placed', item='cargo', at=[3, 2, 0.1], tolerance=0.001),
            dict(id='done', kind='count', op='release', exact=1),
        ],
    )


class Payload(unittest.TestCase):
    def run_plan(self, raw):
        p = model.normalize(raw)
        tr = engine.simulate(p)
        self.assertNotIn('failure', tr, tr.get('failure'))
        return payload.assess(p, tr)

    def issue(self, raw, code='payload_collision', obstacle='stop'):
        rows = self.run_plan(raw)
        self.assertEqual(len(rows), 1, rows)
        row = rows[0]
        self.assertEqual(row['code'], code, row)
        self.assertEqual(row['obstacle'], obstacle, row)
        self.assertTrue({'detail', 'item', 't', 'step', 'robot', 'at'} <= row.keys())
        return row

    def test_existing_examples_and_read_only(self):
        for name in ('transfer', 'parallel', 'handoff', 'p19/a', 'p19/b', 'p19/c', 'p19/d'):
            with self.subTest(name=name):
                p = model.normalize(example(name))
                tr = engine.simulate(p)
                self.assertNotIn('failure', tr, tr.get('failure'))
                original = deepcopy((p, tr))
                self.assertEqual(payload.assess(p, tr), [])
                self.assertEqual((p, tr), original)

    def test_transfer_inherits_arm_yaw_and_reports_before_tcp_stop(self):
        for y in (2.33, 2.30):
            with self.subTest(y=y):
                raw = example('transfer')
                raw['scene']['objects']['stop'] = obj('box', 3.8, y, 0.8, [0.02] * 3)
                p = model.normalize(raw)
                tr = engine.simulate(p)
                if y == 2.3:
                    self.assertEqual(tr['failure']['code'], 'collision')
                else:
                    self.assertNotIn('failure', tr)
                row, = payload.assess(p, {'frames': tr['frames']})
                context = row['item'], row['obstacle'], row['step']
                self.assertEqual(context, ('part', 'stop', 'unload/6'))
                self.assertEqual(row['code'], 'payload_collision')
                self.assertLess(row['t'], tr['frames'][-1]['t'])
                self.assertAlmostEqual(row['yaw'], -2.3475973785561846)

    def test_transfer_needs_support_on_both_releases(self):
        for name, step, t in [('buffer', 'load/5', 5.75), ('receiver', 'unload/9', 14.95)]:
            with self.subTest(name=name):
                raw = example('transfer')
                del raw['scene']['objects'][name]
                row = self.issue(raw, 'unsupported_release', 'ground')
                self.assertEqual((row['t'], row['step'], row['gap']), (t, step, 0.46))

    def test_thin_obstacle_crossed_strictly_between_frames(self):
        raw = transport()
        objects = raw['scene']['objects']
        objects['part']['size'][0] = 0.001
        objects['stop'] = obj('obstacle', 1.577, 2.075, 0.5, [0.0001] * 3)
        row = self.issue(raw)
        self.assertAlmostEqual(row['t'], 1 + (1.577 - 0.00055 - 1) / 4)
        self.assertLess(abs(row['at'][0] - 1.577), 0.00055)
        objects['stop']['solid'] = False
        self.assertEqual(self.run_plan(raw), [])

    def test_simultaneous_projection_overlap_and_tangency(self):
        raw = transport()
        objects = raw['scene']['objects']
        objects['stop'] = obj('wall', 2, 2.12, 0.5, [0.6, 0.04, 0.1])
        self.assertEqual(self.run_plan(raw), [])
        objects['stop']['pose'][1] -= 1e-5
        self.issue(raw)
        # The box crosses the same XY region only after clearing the top in Z.
        raw['tasks']['job']['steps'][1]['to'][2] = 1.65
        raw['tasks']['job']['steps'].insert(2, dict(op='move', to=[5, 2, 1.5]))
        raw['robots']['R']['speed'] = 5
        objects['table']['pose'][2] += 1
        self.assertEqual(self.run_plan(raw), [])

    def test_world_frame_size_yaw_and_cylinder_corner(self):
        raw = transport()
        objects = raw['scene']['objects']
        raw['frames'] = dict(local=dict(pose=[1, 2, 0, math.pi / 2]))
        objects['part'] = obj('item', 0, 0, 0.5, [0.6, 0.04, 0.1], frame='local')
        objects['stop'] = obj('cylinder', 0.95, 2.34, 0.5, [0.1] * 3)
        self.assertEqual(self.run_plan(raw), [])  # 30-40-50 mm at the rotated corner
        objects['stop']['pose'][1] -= 1e-5
        row = self.issue(raw)
        self.assertEqual(row['t'], 0)  # already intruding before the pickup
        self.assertAlmostEqual(row['yaw'], math.pi / 2)

    def test_motion_knot_during_hold_and_after_release(self):
        for t, x in ((1.19101, 1.76404), (2.381, 5), (3.313, 5)):
            with self.subTest(t=t):
                raw = transport()
                raw['tasks']['job']['steps'].append(dict(op='delay', seconds=1))
                raw['scene']['objects']['stop'] = obj(
                    'fixture', x, 3, 0.5, [0.0001] * 3,
                    motion=[[0, x, 3], [t - 1e-6, x, 3], [t, x, 2.08], [t + 1e-6, x, 3]],
                )
                row = self.issue(raw)
                self.assertLessEqual(abs(t - row['t']), 1e-6)
                if t > 3:
                    self.assertEqual(row['released_at'], 3)

    def test_arm_joint_interpolation_reaches_beyond_endpoint_chord(self):
        raw = transport(0.3)
        raw['robots']['R'] = dict(
            kind='arm', pose=[2, 2, 0], links=[0.75, 0.75], tcp=[3, 2, 0.3],
        )
        angle = 0.06
        x, y = 2 + math.cos(angle), 2 + math.sin(angle)
        raw['tasks']['job']['steps'][1]['to'] = [x, y, 0.3]
        objects = raw['scene']['objects']
        objects['part'] = obj('item', 3, 2, 0.3, [0.0001, 0.0001, 0.1])
        objects['table']['pose'][:2] = [x, y]
        mid = [2 + math.cos(angle / 2), 2 + math.sin(angle / 2)]
        objects['stop'] = obj('item', *mid, 0.3, [0.0001] * 3)
        tip = self.issue(raw, obstacle='R')
        self.assertEqual((tip['item'], tip['component']), ('stop', 'tcp'))
        # Raise the neighbour above the tip sphere to isolate the payload sweep.
        objects['stop']['pose'][2] = 0.335
        row = self.issue(raw)
        self.assertAlmostEqual(row['t'], 1.5, delta=0.002)
        objects['stop']['pose'][:2] = [(x + 3) / 2, (y + 2) / 2]
        self.assertEqual(self.run_plan(raw), [])

    def test_mobile_offset_turn_between_clear_endpoints(self):
        raw = transport()
        raw['robots']['R'].update(kind='mobile', pose=[3, 2, 0], tcp=[4, 2, 0.5], turn_rate=2)
        raw['tasks']['job']['steps'][1] = dict(op='navigate', goal=[3, 2, math.pi / 2])
        objects = raw['scene']['objects']
        objects['part'] = obj('item', 4, 2, 0.5, [0.6, 0.001, 0.1])
        objects['table']['pose'][:2] = [3, 3]
        angle = 0.4123
        x, y = 3 + 1.2 * math.cos(angle), 2 + 1.2 * math.sin(angle)
        objects['stop'] = obj('cylinder', x, y, 0.5, [0.001] * 3)
        row = self.issue(raw)
        self.assertAlmostEqual(row['yaw'], angle, delta=0.001)
        self.assertAlmostEqual(row['t'], 1 + angle / (math.pi / 2), delta=0.001)
        # This point lies on the chord, well inside the path of the rotating part.
        objects['stop']['pose'][:2] = [3.5, 2.5]
        objects['stop']['solid'] = False
        objects['stop']['kind'] = 'item'
        objects['part']['size'][0] = 0.2
        self.assertEqual(self.run_plan(raw), [])

    def test_persistent_tangent_around_post(self):
        raw = transport(1)
        raw['robots']['R'].update(kind='mobile', pose=[3, 2, 0], tcp=[4, 2, 1], turn_rate=2)
        raw['tasks']['job']['steps'][1] = dict(op='navigate', goal=[3, 2, math.pi / 2])
        objects = raw['scene']['objects']
        objects['part'] = obj('item', 4, 2, 1, [0.66, 0.2, 0.1])
        objects['table']['pose'][:2] = [3, 3]
        objects['stop'] = obj('cylinder', 3, 2, 1, [1.34, 1.34, 0.1])
        self.assertEqual(self.run_plan(raw), [])
        objects['stop']['size'][:2] = [1.340002] * 2
        self.issue(raw)

    def test_neighbour_and_concurrent_items(self):
        raw = transport()
        objects = raw['scene']['objects']
        objects['neighbour'] = obj('item', 3, 2.18, 0.5, [0.2] * 3)
        self.issue(raw, obstacle='neighbour')
        objects['table'] = obj('box', 3, 2.1, 0.225, [4.6, 1, 0.45])
        objects['neighbour'] = obj('item', 5, 2.18, 0.5, [0.2, 0.2, 0.1])
        raw['robots']['S'] = dict(raw['robots']['R'], pose=[3, 0.5, 0], tcp=[5, 2.18, 0.5])
        raw['tasks']['second'] = dict(robot='S', steps=[
            dict(op='grip', item='neighbour'), dict(op='move', to=[1, 2.18, 0.5]),
            dict(op='release', item='neighbour'),
        ])
        row, = self.run_plan(raw)
        self.assertEqual({row['item'], row['obstacle']}, {'part', 'neighbour'})
        self.assertEqual({row['robot'], row['other_robot']}, {'R', 'S'})
        self.assertAlmostEqual(row['t'], 1.475)
        objects['neighbour']['pose'][1] = raw['robots']['S']['tcp'][1] = 2.2
        raw['tasks']['second']['steps'][1]['to'][1] = 2.2
        self.assertEqual(self.run_plan(raw), [])

    def test_simultaneous_grips_compare_both_committed_positions(self):
        raw = transport(0.05)
        raw['checks'][0]['exact'] = 2
        objects = raw['scene']['objects']
        objects['tray'] = obj('item', 1, 2.2005, 0.05, [0.2, 0.2, 0.1])
        raw['robots']['R']['tcp'][1] = 2.0007
        raw['robots']['S'] = dict(raw['robots']['R'], pose=[3, 1, 0], tcp=[1, 2.2012, 0.05])
        for task, rid, key in [('job', 'R', 'part'), ('other', 'S', 'tray')]:
            raw['tasks'][task] = dict(robot=rid, steps=[
                dict(op='grip', item=key), dict(op='release', item=key),
            ])
        # Comparing just the first snap with the old neighbour would give a false overlap.
        self.assertEqual(self.run_plan(raw), [])
        raw['robots']['S']['tcp'][1] = 2.2
        row, = self.run_plan(raw)
        self.assertEqual((row['t'], row['robot'], row['other_robot']), (1, 'S', 'R'))
        self.assertEqual((row['item'], row['obstacle']), ('tray', 'part'))
        objects['tray']['pose'][1] = 2.1995
        initial, = self.run_plan(raw)
        self.assertEqual((initial['t'], initial['step']), (0, 'initial'))

    def test_two_free_items_keep_their_own_release_and_first_witness(self):
        raw = transport(0.05)
        raw['checks'][0]['exact'] = 2
        objects = raw['scene']['objects']
        objects['alpha'] = obj('item', 1, 3, 0.05, [0.2, 0.2, 0.1])
        raw['robots']['S'] = dict(raw['robots']['R'], pose=[3, 1, 0], tcp=[1, 3, 0.05])
        raw['tasks']['job']['steps'].append(dict(op='delay', seconds=2))
        raw['tasks']['second'] = dict(robot='S', start=1, steps=[
            dict(op='grip', item='alpha'), dict(op='move', to=[5, 3, 0.05]),
            dict(op='release', item='alpha'), dict(op='delay', seconds=1),
        ])
        for end, expected in [(4.75, 'part'), (4.5, 'alpha'), (4.25, 'alpha')]:
            with self.subTest(end=end):
                for key, y, stop in [('part', 2.08, 4.5), ('alpha', 3.08, end)]:
                    objects[key + 'Stop'] = obj(
                        'box', 5.5, y, 0.05, [0.02] * 3,
                        motion=[[0, 5.5, y], [4, 5.5, y], [stop, 5, y]],
                    )
                row = self.issue(raw, obstacle=expected + 'Stop')
                self.assertEqual(row['item'], expected)
                context = ('R', 'job/3', 3, 2) if expected == 'part' else ('S', 'second/3', 4, 3)
                self.assertEqual((row['robot'], row['step'], row['released_at'], row['at'][1]), context)
                self.assertAlmostEqual(row['t'], 4 + 0.78 * (min(end, 4.5) - 4))
                reverse = deepcopy(raw)
                for parent, name in [(reverse, 'robots'), (reverse, 'tasks'), (reverse['scene'], 'objects')]:
                    parent[name] = dict(reversed(list(parent[name].items())))
                self.assertEqual(self.run_plan(reverse), [row])

    def test_concurrent_robot_and_room(self):
        raw = transport()
        raw['robots']['S'] = dict(kind='gantry', pose=[3, 3, 0], tcp=[3, 2.104, 0.5])
        self.assertEqual(self.issue(raw, obstacle='S')['component'], 'tcp')
        raw['robots']['S'].update(pose=[3, 2.3, 0], tcp=[3, 3, 0.8])
        self.assertEqual(self.issue(raw, obstacle='S')['component'], 'base')
        del raw['robots']['S']
        raw['scene']['size'][0] = 5.1
        self.assertEqual(self.run_plan(raw), [])
        raw['scene']['size'][0] -= 0.001
        self.issue(raw, obstacle='boundary')

    def test_support_material_height_and_footprint(self):
        self.assertEqual(self.run_plan(transport(0.05)), [])
        raw = transport()
        table = raw['scene']['objects']['table']
        for kind in ('box', 'fixture', 'cylinder'):
            table['kind'] = kind
            self.assertEqual(self.run_plan(raw), [])
        for kind in ('obstacle', 'wall'):
            table['kind'] = kind
            self.issue(raw, 'unsupported_release', 'ground')
        table.update(kind='fixture', solid=False)
        self.issue(raw, 'unsupported_release', 'ground')
        table.update(solid=True)
        table['pose'][2] -= 0.0001
        self.assertAlmostEqual(self.issue(raw, 'unsupported_release', 'table')['gap'], 0.0001)
        table['pose'] = [5.26, 2.26, 0.225, math.pi / 4]
        self.issue(raw, 'unsupported_release', 'ground')
        table['kind'] = 'cylinder'
        self.issue(raw, 'unsupported_release', 'ground')
        table['pose'] = [5, 2, 0.2251, 0]
        self.issue(raw, obstacle='table')

    def test_sliding_support_disappears_between_frames(self):
        raw = transport()
        table = raw['scene']['objects']['table']
        raw['tasks']['job']['steps'].append(dict(op='delay', seconds=1))
        table['motion'] = [[0, 5, 2], [3.12, 5, 2], [3.125, 5, 3], [3.13, 5, 2]]
        row = self.issue(raw, 'unsupported_release', 'ground')
        self.assertEqual((row['released_at'], row['step']), (3, 'job/3'))
        self.assertTrue(3.12 < row['t'] < 3.13)
        table['motion'][2][2] = 2.25
        self.assertEqual(self.run_plan(raw), [])

    def test_two_rails_may_span_a_gap_but_must_have_contact_area(self):
        raw = transport()
        objects = raw['scene']['objects']
        objects['table'] = obj('fixture', 5, 2.08, 0.225, [0.4, 0.04, 0.45])
        objects['rail'] = obj('box', 5, 1.92, 0.225, [0.04, 0.4, 0.45], math.pi / 2)
        self.assertEqual(self.run_plan(raw), [])
        objects['rail']['pose'][1] = 1.88
        self.issue(raw, 'unsupported_release', 'ground')

    def test_circular_support_caps_and_tangent_only(self):
        raw = transport()
        objects = raw['scene']['objects']
        objects['table'] = obj('cylinder', 4.87, 2, 0.225, [0.08, 0.08, 0.45])
        objects['column'] = obj('cylinder', 5.13, 2, 0.225, [0.08, 0.08, 0.45])
        self.assertEqual(self.run_plan(raw), [])
        objects['column']['pose'][0] = 5.14
        self.issue(raw, 'unsupported_release', 'ground')

    def test_grip_snap_begins_at_commit(self):
        raw = transport()
        objects = raw['scene']['objects']
        objects['part']['pose'][1] = 1.9995
        objects['stop'] = obj('box', 1, 2.1098, 0.5, [0.02] * 3)
        self.assertEqual(self.issue(raw)['t'], 1)
        objects['stop']['motion'] = [[0, 1, 2.1098], [0.99, 1, 2.1098], [1, 1, 2.5]]
        self.assertEqual(self.run_plan(raw), [])

    def test_gate_drop_and_hold_have_identical_cart_intrusion(self):
        traces = []
        for hold in (False, True):
            p = model.normalize(aisle(hold))
            tr = engine.simulate(p)
            report = audit.assess(p, tr)
            self.assertFalse(report['ok'])
            row, = report['issues']
            self.assertEqual((row['code'], row['item']), ('payload_collision', 'cargo'))
            self.assertEqual((row['obstacle'], row['component']), ('Cart', 'base'))
            self.assertEqual((row['step'], row['obstacle_step']), ('Drop/3', 'Drive/1'))
            self.assertEqual(row.get('released_at'), None if hold else 1.2)
            self.assertAlmostEqual(row['t'], 5 - 0.15 - math.sqrt(0.25**2 - 0.1**2))
            self.assertEqual(len(tr['frames']), 83)
            traces.append([(f['items'], f['robots']['Cart']['pose']) for f in tr['frames']])
        self.assertEqual(*traces)

    def test_cart_grazes_released_cargo_while_crane_waits_at_centre(self):
        raw = aisle()
        raw['robots']['Cart']['pose'][1] = 2.45
        raw['tasks']['Drive']['steps'][0]['goal'][1] = 2.45
        p = model.normalize(raw)
        report = audit.assess(p, engine.simulate(p))
        self.assertTrue(report['ok'], report['issues'])

    def test_cart_before_grip_never_gripped_and_tangent(self):
        raw = aisle()
        raw['scene']['objects']['cargo']['pose'][1] = 2
        raw['tasks']['Drop'].update(start=7, steps=[
            dict(op='move', to=[3, 2, 0.1]),
            dict(op='grip', item='cargo'),
            dict(op='release', item='cargo'),
        ])
        row = self.issue(raw, obstacle='Cart')
        self.assertEqual((row['component'], row['step']), ('base', 'Drive/1'))
        self.assertNotIn('released_at', row)
        del raw['tasks']['Drop'], raw['robots']['Crane']
        raw['checks'].pop()
        self.assertEqual(self.issue(raw, obstacle='Cart')['t'], row['t'])
        raw['robots']['Cart']['pose'][1] = 2.45
        raw['tasks']['Drive']['steps'][0]['goal'][1] = 2.45
        self.assertEqual(self.run_plan(raw), [])

    def test_released_item_is_still_solid_to_its_own_machine(self):
        raw = transport(0.05)
        raw['robots']['R'].update(kind='mobile', pose=[1, 2.5, 0], turn_rate=2)
        raw['tasks']['job']['steps'] = [
            dict(op='grip', item='part'),
            dict(op='release', item='part'),
            dict(op='move', to=[1, 2.5, 0.8]),
            dict(op='navigate', goal=[1, 2, 0]),
        ]
        row = self.issue(raw, obstacle='R')
        self.assertEqual((row['released_at'], row['component'], row['obstacle_step']), (2, 'base', 'job/4'))

    def test_carried_part_crosses_own_base_and_another_moving_tip(self):
        raw = transport()
        raw['robots']['R']['pose'] = [3, 2, 0]
        row = self.issue(raw, obstacle='R')
        self.assertEqual((row['component'], row['step']), ('base', 'job/2'))
        self.assertAlmostEqual(row['t'], 1 + (2 - 0.1 - 0.25) / 4)
        raw['robots']['R']['pose'] = [3, 4, 0]
        # The two tool spheres stay 35 mm apart, but S cuts the upper half of the part.
        raw['robots']['S'] = dict(kind='gantry', pose=[3, 1.1, 0], tcp=[3, 1.5, 0.535], speed=1)
        raw['tasks']['cross'] = dict(robot='S', start=1, steps=[dict(op='move', to=[3, 2.5, 0.535])])
        row = self.issue(raw, obstacle='S')
        self.assertEqual((row['component'], row['obstacle_step']), ('tcp', 'cross/1'))
        self.assertAlmostEqual(row['t'], 1.5 - 0.105 / 4)
        raw['tasks']['cross']['start'] = 2
        self.assertEqual(self.run_plan(raw), [])

    def test_retract_and_regrip_do_not_excuse_separate_crossings(self):
        raw = transport()
        steps = raw['tasks']['job']['steps']
        steps.extend([dict(op='move', to=[5, 2, 0.8]), dict(op='move', to=[5, 2, 0.5])])
        row = self.issue(raw, obstacle='R')
        self.assertEqual((row['component'], row['obstacle_step']), ('tcp', 'job/5'))
        steps.extend([dict(op='grip', item='part'), dict(op='release', item='part')])
        self.assertEqual(self.run_plan(raw), [])
        steps.insert(4, dict(op='path', points=[
            [4.8, 2, 0.52], [5.2, 2, 0.52], [5, 2, 0.8],
        ]))
        row = self.issue(raw, obstacle='R')
        self.assertEqual((row['released_at'], row['obstacle_step']), (3, 'job/5'))

    def test_turn_leaves_and_reenters_during_pickup_or_withdrawal_tick(self):
        for approaching in (False, True):
            with self.subTest(approaching=approaching):
                raw = transport(1)
                objects = raw['scene']['objects']
                objects['part'] = obj('item', 4, 2, 1, [3.2, 0.2, 0.1], -math.pi / 4)
                objects['table']['pose'][0] = 4
                raw['robots']['R'].update(
                    kind='mobile', pose=[3, 2, math.pi if approaching else 0],
                    tcp=[2 if approaching else 4, 2, 1], turn_rate=4,
                )
                turn = dict(op='navigate', goal=[3, 2, 0 if approaching else math.pi])
                steps = raw['tasks']['job']['steps']
                steps.pop(1)
                steps.insert(0 if approaching else 2, turn)
                # In the box axes the tool has y = sin(theta + pi/4) - sqrt(1/2).
                row = self.issue(raw, obstacle='R')
                self.assertEqual(row['component'], 'tcp')
                angle = 3 * math.pi / 4 - math.asin(math.sqrt(0.5) + (-0.105 if approaching else 0.105))
                self.assertAlmostEqual(row['t'], 1 - angle / math.pi if approaching else 2 + angle / math.pi)
                objects['part']['size'][0] = 0.2
                self.assertEqual(self.run_plan(raw), [])

    def test_controller_stopped_at_initial_pose_still_checks_free_part(self):
        raw = transport()
        raw['robots']['R'].update(pose=[1, 2, 0], tcp=[1, 2, 1])
        raw['scene']['objects']['stop'] = obj(
            'box', 1, 2, 1, [0.1] * 3, motion=[[0, 1, 2], [1, 2, 2]],
        )
        p = model.normalize(raw)
        tr = engine.simulate(p)
        self.assertEqual((tr['failure']['code'], len(tr['frames'])), ('collision', 1))
        row, = payload.assess(p, tr)
        self.assertEqual((row['item'], row['component'], row['t']), ('part', 'base', 0))

    def test_unclaimed_item_and_stationary_or_moving_equipment(self):
        raw = transport()
        raw['tasks']['job']['steps'] = [dict(op='delay', seconds=1)]
        raw['checks'] = [dict(id='time', kind='duration', maximum=2)]
        row = self.issue(raw, obstacle='R')
        self.assertEqual((row['component'], row['t']), ('tcp', 0))
        raw['robots']['R']['tcp'][2] = 1
        raw['scene']['objects']['stop'] = obj(
            'fixture', 1, 3, 0.5, [0.001] * 3,
            motion=[[0, 1, 3], [0.423, 1, 3], [0.424, 1, 2], [0.425, 1, 3]],
        )
        row = self.issue(raw)
        self.assertTrue(0.423 < row['t'] < 0.424)

    def test_idle_arm_link_corner_tangency_and_intrusion(self):
        raw = transport()
        raw['robots']['R'] = dict(kind='arm', pose=[2, 2, 0], links=[1, 1], tcp=[4, 2, 1])
        raw['tasks']['job']['steps'] = [dict(op='delay', seconds=1)]
        raw['checks'] = [dict(id='time', kind='duration', maximum=2)]
        part = raw['scene']['objects']['part']
        for x, z, link in ((2.5, 0.55, 'link1'), (3.5, 0.59, 'link2')):
            part['pose'] = [x, 2.124, z + 0.082, 0]
            self.assertEqual(self.run_plan(raw), [])  # 24-32-40 mm
            part['pose'][1] -= 1e-6
            row = self.issue(raw, obstacle='R')
            self.assertEqual((row['component'], row['t']), (link, 0))

    def test_carried_part_crosses_another_arms_link(self):
        raw = transport()
        raw['robots']['S'] = dict(kind='arm', pose=[3, 1, 0], links=[1, 1], tcp=[3, 3, 1])
        row = self.issue(raw, obstacle='S')
        self.assertEqual((row['component'], row['robot']), ('link1', 'R'))
        self.assertAlmostEqual(row['t'], 1.5 - 0.14 / 4)
        raw['robots']['S']['height'] = 0.59
        self.assertEqual(self.run_plan(raw), [])

    def test_own_link_exemption_ends_at_release_even_on_last_frame(self):
        raw = transport(0.3)
        raw['timeout'] = 30
        raw['robots']['R'] = dict(kind='arm', pose=[2, 2, 0], links=[0.75, 0.75], tcp=[3, 2, 0.3])
        objects = raw['scene']['objects']
        objects['part']['pose'][0] = 3
        objects['table'] = obj('fixture', 3, 2.6, 0.25, [0.4, 0.4, 0.5])
        steps = raw['tasks']['job']['steps']
        steps[1]['to'] = [3, 2.6, 0.55]
        steps.insert(1, dict(op='move', to=[3, 2, 0.55]))
        row = self.issue(raw, obstacle='R')
        self.assertEqual((row['component'], row['step'], row['t']), ('link2', 'job/4', row['released_at']))
        steps.append(dict(op='delay', seconds=1))
        self.assertEqual(self.run_plan(raw), [row])

    def test_rotating_arm_link_crosses_idle_part_between_frames(self):
        raw = transport()
        raw['robots']['R'] = dict(
            kind='arm', pose=[2, 2, 0], links=[1, 1], tcp=[4, 2, 1], radius=0.005,
        )
        target = [2 + 2 * math.cos(0.02), 2 + 2 * math.sin(0.02), 1]
        raw['tasks']['job']['steps'] = [dict(op='move', to=target)]
        raw['checks'] = [dict(id='time', kind='duration', maximum=2)]
        x, y = 2 + 0.5 * math.cos(0.01), 2 + 0.5 * math.sin(0.01)
        raw['scene']['objects']['part'] = obj('item', x, y, 0.55, [0.0001] * 3)
        row = self.issue(raw, obstacle='R')
        self.assertEqual(row['component'], 'link1')
        self.assertTrue(0.4 < row['t'] < 0.5)
