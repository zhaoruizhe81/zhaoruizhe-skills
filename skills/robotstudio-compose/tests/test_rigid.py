"""独立检验 v3 刚体后端的装配、接触力、自由负载、驱动保护和传动残差。"""

import json
import math
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

try:
    import mujoco as mj
    import numpy as np
except ImportError:
    raise unittest.SkipTest('刚体试验需要 numpy 与 mujoco')

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load
from robotics.assembly import Assembly, matrix
from robotics.rigid import Plant
from robotics.topology_model import Model


def example(key='bench'):
    return load(ROOT / 'examples' / 'rigid' / f'{key}.json')


def build(plan, **kwargs):
    return Plant(Assembly(plan['assembly']), plan['obstacles'], plan['physics'], **kwargs)


def advance(p, plan, steps=None):
    state = p.state()
    for _ in range(steps or plan['steps']):
        if state['failure']:
            break
        state = p.step(plan['efforts'])
    return state


def on(contact, key, field='force'):
    assert key in (contact['a'], contact['b'])
    return np.array(contact[field]) * (1 if contact['b'] == key else -1)


class RigidBody(unittest.TestCase):
    def test_friction_domain_and_static_pair_mixing(self):
        for tiny in (1e-9, math.nextafter(mj.mjMINMU, 0)):
            for obj in ('Shelf', 'Puck', 'obstacle/0'):
                x = example()
                spec = x['physics']
                if obj == 'Shelf':
                    spec['links'][obj] = {'friction': tiny}
                elif obj == 'Puck':
                    spec['loads'][obj]['friction'] = tiny
                else:
                    spec['obstacle_friction'] = {obj: tiny}
                with self.subTest(obj=obj, tiny=tiny), self.assertRaisesRegex(ValueError, '摩擦下限'):
                    build(x)
        for left, right in ((0.8, 0), (0, 0.9), (mj.mjMINMU, 0.5), (0.8, 0.2), (0.4, 0.4)):
            x = example()
            x['obstacles'][0]['pose'] = [0, 0.24, -0.0249, 0, 0, 0]
            spec = x['physics']
            spec.update(obstacle_friction={'obstacle/0': right})
            spec['links']['Shelf'] = {'friction': left}
            spec['loads']['Puck']['pose'][2] = 0.0949
            spec['loads']['Puck']['friction'] = right
            spec['allow'].append(['Shelf', 'obstacle/0'])
            p = build(x)
            mu = min(left, right)
            self.assertEqual(p.model.pair_dim.tolist(), [3 if mu else 1])
            self.assertEqual(p.model.pair_friction[0, :2].tolist(), [mu, mu])
            self.assertIsNone(p.state()['failure'])
            rows = p.state()['contacts']
            for other in ('obstacle/0', 'Puck'):
                self.assertEqual({c['mu'] for c in rows if {c['a'], c['b']} == {'Shelf', other}}, {mu})

    def test_compiled_friction_and_mixing_are_checked_before_contact(self):
        def change(xml):
            root = ET.fromstring(xml)
            root.find(element).set(key, value)
            return ET.tostring(root, encoding='unicode')

        for element, key, value in (('worldbody/geom', 'friction', '0.01 0 0'),
                                    ('worldbody/geom', 'priority', '7'),
                                    ('worldbody/geom', 'condim', '1'),
                                    ('contact/pair', 'friction', '0.6 0.7 0 0 0'),
                                    ('contact/pair', 'condim', '1'),
                                    ('option/flag', 'override', 'enable')):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, '摩擦|覆盖'):
                build(example(), transform=change)

    def test_runtime_contact_must_match_both_tangents_and_declared_cone(self):
        x = example()
        x['physics']['loads']['Block']['friction'] = 0.1
        for field, value in [('geom_friction', [0.2, 0, 0]), ('geom_priority', 0), ('geom_condim', 1)]:
            p = build(x)
            i = p.model.geom('load/Block/0').id
            getattr(p.model, field)[i] = value
            s = p.step(x['efforts'])
            self.assertEqual(s['failure']['code'], 'friction')
            self.assertEqual(s['failure']['mu'], 0.1)
            self.assertEqual(p.step(x['efforts']), s)

        forward = mj.mj_forward

        def change_second_tangent(m, d):
            forward(m, d)
            d.contact[0].friction[1] = 0.9

        p = build(x)
        with patch.object(mj, 'mj_forward', new=change_second_tangent):
            failure = p.step(x['efforts'])['failure']
        self.assertEqual(failure['code'], 'friction')
        self.assertEqual(failure['actual_mu'], [failure['mu'], 0.9])

        def tiny_force(m, d, i, force):
            force[:] = [1e-10, 0, 1e-8, 0, 0, 0]

        p = build(x)
        with patch.object(mj, 'mj_contactForce', new=tiny_force):
            self.assertEqual(p.step(x['efforts'])['failure']['code'], 'friction')

    def test_branched_axes_fixed_tools_and_independent_compound_loads(self):
        x = example()
        a = Assembly(x['assembly'])
        p = build(x, drives=['Shuttle', 'Spin', 'Turn'])
        m, d = p.model, p.data
        self.assertEqual([m.joint(i).name for i in range(3)], ['Turn', 'Spin', 'Shuttle'])
        self.assertEqual(a.names, ['Turn', 'Shuttle', 'Spin'])
        self.assertEqual((m.nu, m.nv, m.neq, m.nmocap), (3, 15, 0, 0))
        self.assertTrue(m.actuator_forcelimited.all() and m.actuator_ctrllimited.all())
        self.assertAlmostEqual(m.body('load/Block').mass[0], 0.32)
        self.assertGreater(m.body('load/Block').ipos[0], 0)
        self.assertAlmostEqual(m.body('link/Spin').inertia[2], 0.5 * 0.3 * 0.025**2)
        self.assertEqual(p.state()['q'], dict(zip(a.names, a.home)))
        for s in (p.state(), advance(p, x)):
            self.assertIsNone(s['failure'])
            _, tools = a.fk([s['q'][k] for k in a.names])
            for key, expected in tools.items():
                np.testing.assert_allclose(matrix(s['tools'][key]), expected, atol=1e-11)
            json.dumps(s, allow_nan=False)
        self.assertEqual(s['effort'], x['efforts'])
        self.assertGreater(s['q']['Shuttle'], 0.15)
        self.assertLess(s['q']['Turn'], 0.1)
        self.assertGreater(s['q']['Spin'], -0.1)
        self.assertAlmostEqual(s['t'], 0.35)
        for key, obj in x['physics']['loads'].items():
            self.assertLess(math.dist(s['loads'][key][:3], obj['pose'][:3]), 1e-5)
            support = sum(on(c, key)[2] for c in s['contacts'] if key in (c['a'], c['b']))
            self.assertAlmostEqual(support, obj['mass'] * 9.81, delta=0.005)
        # 滑台有干摩擦约束，两个工件受支承，均不应计入滑台的接触读数。
        self.assertLess(d.qfrc_constraint[m.jnt_dofadr[m.joint('Shuttle').id]], -0.09)
        self.assertEqual(s['force'], dict.fromkeys(a.names, 0))

    def test_tilted_frames_shuffled_joints_and_custom_transform(self):
        x = example()
        x['assembly']['base'] = [1, 2, 3, 0.6, -0.3, 0.1]
        x['assembly']['links'][2]['origin'][3:] = [0.12, -0.1, 0.2]
        x['physics'].update(loads={}, allow=[])
        x['obstacles'] = []
        a = Assembly(x['assembly'])

        def transform(xml):
            root = ET.fromstring(xml)
            ET.SubElement(root.find('worldbody'), 'site', name='helper')
            ET.SubElement(root.find('equality'), 'joint', joint1='Spin')
            return ET.tostring(root, encoding='unicode')

        p = build(x, transform=transform)
        self.assertIn('helper', p.xml)
        self.assertEqual(mj.MjModel.from_xml_string(p.xml).neq, 1)
        s = advance(p, x, 3)
        self.assertIsNone(s['failure'])
        frames, tools = a.fk([s['q'][k] for k in a.names])
        self.assertEqual(s['tools'].keys(), tools.keys())
        for key, expected in frames.items():
            body = p.data.body(f'link/{key}')
            np.testing.assert_allclose(body.xpos, expected[:3, 3], atol=1e-11)
            np.testing.assert_allclose(body.xmat, expected[:3, :3].ravel(), atol=1e-11)

    def test_tripod_force_balance_real_integration_and_dropped_load(self):
        x = example('tripod')
        p = build(x)
        m, d = p.model, p.data
        self.assertEqual((m.nv, m.neq, m.nmocap, m.nu), (10, 0, 0, 4))
        j = m.joint('load/Slug').id
        self.assertEqual(m.jnt_type[j], mj.mjtJoint.mjJNT_FREE)
        z = m.jnt_dofadr[j] + 2
        self.assertAlmostEqual(p.state()['bias']['Lift'], 0.9 * 9.81)
        step, previous = mj.mj_step, None

        def checked(model, data):
            nonlocal previous
            if previous is not None:
                self.assertEqual(previous, (data.qpos.tolist(), data.qvel.tolist()))
            self.assertFalse(data.qfrc_applied.any() or data.xfrc_applied.any())
            step(model, data)
            previous = data.qpos.tolist(), data.qvel.tolist()

        with patch.object(mj, 'mj_step', new=checked):
            for tick in range(x['steps']):
                s = p.step(x['efforts'])
                self.assertIsNone(s['failure'])
                upward = sum(on(c, 'Slug')[2] for c in s['contacts'])
                self.assertAlmostEqual(upward, 0.15 * (d.qacc[z] + 9.81), delta=1e-6)
                self.assertAlmostEqual(s['force']['Lift'], -upward, delta=1e-6)
                if tick >= 100:
                    for key in 'ABC':
                        self.assertLess(s['force'][key], -3.9)
                    self.assertLess(abs(s['loads']['Slug'][2] - s['tools']['Grip'][2]), 0.0003)
        self.assertGreater(s['loads']['Slug'][2], 0.2)
        shear = sum(on(c, 'Slug', 'friction')[2] for c in s['contacts'])
        self.assertAlmostEqual(shear, 0.15 * 9.81, delta=0.015)
        for c in s['contacts']:
            self.assertEqual(c['mu'], 0.8)
            self.assertLess(math.hypot(*c['friction']), c['normal'] * c['mu'])
        for mu in (0.02, 0):
            x['physics']['loads']['Slug']['friction'] = mu
            p = build(x)
            mid = advance(p, x, 60)
            self.assertTrue(mid['contacts'])
            if not mu:
                self.assertTrue(all(c['friction'] == [0, 0, 0] for c in mid['contacts']))
            s = advance(p, x)
            self.assertEqual(s['failure']['code'], 'contact')
            self.assertEqual({s['failure'][k] for k in ('a', 'b')}, {'Slug', 'obstacle/0'})
            self.assertLess(s['loads']['Slug'][2], 0.06)
            self.assertGreater(s['tools']['Grip'][2], 0.17)

    def test_torque_overload_from_mass_and_measured_motor_mismatch(self):
        x = example()
        p = build(x)
        normal = p.state()['bias']['Turn']
        self.assertLess(abs(normal), 3.5)
        x['physics']['links']['ProbeHead']['mass'] = 2.0
        p = build(x)
        heavy = p.state()['bias']['Turn']
        self.assertLess(heavy, -3.5)
        s = p.step(dict(x['efforts'], Turn=heavy))
        self.assertEqual((s['failure']['code'], s['failure']['joint'], s['t']), ('effort', 'Turn', 0))
        self.assertEqual(s['failure']['command'], heavy)
        self.assertFalse(p.data.ctrl.any())
        s['failure']['code'] = 'changed'
        self.assertEqual(p.step(x['efforts'])['failure']['code'], 'effort')
        self.assertEqual(p.data.time, 0)
        p = build(example())
        p.model.actuator_forcerange[p.model.actuator('Turn').id] = [-1, 1]
        s = p.step(x['efforts'])
        self.assertEqual((s['failure']['code'], s['effort']['Turn']), ('effort', -1))

    def test_hinge_reaction_is_the_moment_of_the_contact_forces(self):
        arm = dict(id='Arm', parent='base', joint='revolute', origin=[0] * 6, axis=[0, 0, 1],
                   speed=2, limits=[-1, 1], shapes=[dict(kind='box', size=[0.16, 0.02, 0.02],
                                                          pose=[0.1, 0, 0, 0, 0, 0])])
        a = Assembly(dict(links=[arm], tools={'Tip': dict(link='Arm', pose=[0.18, 0, 0, 0, 0, 0])}))
        stop = dict(kind='box', size=[0.02, 0.02, 0.03], pose=[0.15, 0.0198, 0, 0, 0, 0])
        spec = dict(motors={'Arm': {'limit': 2, 'frictionloss': 0.05}},
                    obstacle_friction={'obstacle/0': 0}, allow=[['Arm', 'obstacle/0']])
        p = Plant(a, [stop], spec)
        s = p.state()
        self.assertIsNone(s['failure'])
        self.assertTrue(s['contacts'])
        self.assertTrue(all(c['mu'] == 0 for c in s['contacts']))
        torque = sum(np.cross(c['point'], on(c, 'Arm'))[2] for c in s['contacts'])
        self.assertLess(torque, 0)
        self.assertAlmostEqual(s['force']['Arm'], torque)
        self.assertNotAlmostEqual(p.data.qfrc_constraint[0], torque)

    def test_initial_static_parent_and_moving_collisions_latch(self):
        for key in ('Shelf', 'Shuttle', 'Turn'):
            x = example()
            if key == 'Shelf':
                x['obstacles'][0]['pose'] = [0, 0.24, 0.05, 0, 0, 0]
            elif key == 'Shuttle':
                x['obstacles'][0]['pose'][0] = 0.33
            else:
                x['assembly']['links'][2]['origin'][0] = 0.2
            p = build(x)
            s = advance(p, x)
            failure = s['failure']
            self.assertEqual(failure['code'], 'contact')
            self.assertIn(key, [failure['a'], failure['b']])
            self.assertEqual(failure['t'], s['t'])
            if key == 'Shuttle':
                self.assertGreater(s['t'], 0.25)
                self.assertLess(s['force'][key], -1)
            else:
                self.assertEqual(s['t'], 0)
            self.assertEqual(p.step(x['efforts']), s)

    def test_only_explicit_pairs_allowed_and_penetration_bounded(self):
        x = example('tripod')
        x['physics']['allow'].pop()
        s = advance(build(x), x)
        self.assertEqual(s['failure']['code'], 'contact')
        self.assertIn('PadC', (s['failure']['a'], s['failure']['b']))
        x = example('tripod')
        x['physics']['loads']['Slug']['shapes'][0]['size'][0] = 0.032
        s = build(x).state()
        self.assertEqual((s['failure']['code'], s['t']), ('penetration', 0))

    def test_single_step_limit_speed_and_warning(self):
        for code in ('speed', 'limit', 'warning'):
            x = example()
            joint = x['assembly']['links'][1]
            if code == 'speed':
                joint['speed'] = 0.0001
            if code == 'limit':
                joint['limits'][1] = joint['home']
            p = build(x)
            if code == 'warning':
                p.data.warning.number[0] = 1
            s = p.step(x['efforts'])
            self.assertEqual((s['failure']['code'], s['t']), (code, p.dt))
            self.assertEqual(p.step(x['efforts']), s)

    def test_unordered_gears_belt_and_screw_use_real_constraints(self):
        model = Model(load(ROOT / 'examples/topology/transmission.json'))
        a = model.assembly(model.expand(np.array([0.5])))
        spec = {'motors': {'Input': {'limit': 1}}}
        config = dict(transmissions=model.ratios, drives=list(model.drives))
        p = Plant(a, [], spec, **config)
        self.assertEqual((p.model.neq, p.model.nu), (3, 1))
        for _ in range(100):
            s = p.step({'Input': 0.01})
            self.assertIsNone(s['failure'])
            for row in model.ratios:
                dst = row['output']
                expected = row['ratio'] * s['q'][row['input']] + row['offset']
                self.assertAlmostEqual(s['q'][dst], expected, delta=1e-5)
                self.assertEqual(s['effort'][dst], 0)
                self.assertEqual(s['force'][dst], 0)
                self.assertEqual(s['transmission_error'][dst], s['q'][dst] - expected)
        self.assertGreater(s['q']['Feed'], 0.011)
        self.assertTrue(p.data.qfrc_constraint.any())
        strict = Plant(a, [], dict(spec, transmission_tolerance=1e-12), **config)
        self.assertEqual(strict.step({'Input': 0.01})['failure']['code'], 'transmission')
        a.spec['links'][0]['home'] += 0.1
        bad = Plant(Assembly(a.spec), [], spec, **config)
        self.assertEqual(bad.state()['failure']['code'], 'transmission')

    def test_bad_specs_and_partial_efforts_are_rejected(self):
        for update in ({'motors': {}}, {'dt': True}, {'allow': [['*', 'Block']]},
                       {'allow': [['Shelf', 'Puck'], ['Puck', 'Shelf']]},
                       {'allow': [['ProbeHead', 'Spin']]}, {'gravity': [0, 0, math.nan]},
                       {'loads': {'spin': {}}}, {'links': {'Turn': {'mass': -1}}},
                       {'links': {'Turn': {'friction': False}}}, {'cuts': []}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                x = example()
                x['physics'].update(update)
                build(x)
        x = example()
        p = build(x)
        for cmd in ({}, dict(x['efforts'], Spin=True), dict(x['efforts'], Turn=math.inf)):
            with self.assertRaises(ValueError):
                p.step(cmd)
        self.assertEqual(p.data.time, 0)
