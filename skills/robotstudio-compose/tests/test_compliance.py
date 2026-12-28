"""标定曲线、分布式柔性夹具、自由工件与源文件逐字节复验。"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    import mujoco as mj
    import numpy as np
except ImportError:
    raise unittest.SkipTest('柔性夹具试验需要 numpy 与 mujoco')

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load
from robotics import compliance
from robotics.project import encode, put, sha

EXAMPLE = ROOT / 'examples/compliance/grip.json'


def fixture(directory, case, change=None):
    directory.mkdir(parents=True, exist_ok=True)
    plan = load(EXAMPLE)
    for key in ('train', 'holdout'):
        ref = plan['calibration'][key]
        blob = (EXAMPLE.parent / ref['path']).read_bytes()
        if case == 'drift' and key == 'holdout':
            curve = json.loads(blob)
            curve['normal'][5]['force_N'] += 0.1
            ref['path'] = 'drift-holdout.json'
            blob = encode(curve)
        elif case == 'stiffer':
            curve = json.loads(blob)
            for row in curve['normal']:
                row['force_N'] += 500 * row['compression_m']
            curve['note'] = '合成曲线，刚度增至 1400 N/m，其余参数保持不变。'
            ref['path'] = 'stiffer-' + ref['path']
            blob = encode(curve)
        ref['sha256'] = sha(blob)
        path = directory / ref['path']
        if not path.exists():
            put(path, blob)
    if case == 'slip':
        plan['experiment']['physics']['loads']['Slug']['friction'] = 0
    elif case == 'drop':
        plan['experiment']['mechanism']['obstacles'][0]['pose'][0] = 0.15
    elif case == 'unload':
        plan['experiment']['physics']['loads']['Slug']['friction'] = 0.02
    elif case == 'overload':
        plan['grip']['max_pad_N'] = 2
    elif case == 'strain':
        plan['grip']['max_strain'] = 0.08
    if change:
        change(plan)
    path = directory / (case + '.json')
    put(path, plan)
    return path


def variants(directory):
    for name in ('slip', 'drop', 'unload', 'strain', 'overload', 'drift', 'stiffer'):
        fixture(directory, name)


class CompliantGripper(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def replay(self, plan):
        out = self.root / 'run'
        result = compliance.run(plan, out)
        self.assertEqual(compliance.audit(plan, out), dict(result, reproduced=True))
        return result, out

    def test_step_response_and_force_balance_across_the_whole_lift(self):
        result, out = self.replay(EXAMPLE)
        self.assertTrue(result['ok'], result['first_unmet'])
        self.assertTrue(result['sweep']['ok'])
        self.assertEqual(result['steps'], result['sweep']['steps'])
        self.assertEqual((out / 'source.json').read_bytes(), EXAMPLE.read_bytes())
        for key in ('train', 'holdout'):
            self.assertEqual((out / (key + '.json')).read_bytes(), (EXAMPLE.parent / (key + '.json')).read_bytes())
        model = mj.MjModel.from_xml_string((out / 'model.xml').read_text())
        self.assertEqual((model.nu, model.nv, model.ntendon, model.nmocap, model.neq), (4, 28, 21, 0, 0))
        self.assertEqual(model.joint('load/Slug').type[0], mj.mjtJoint.mjJNT_FREE)
        layout = load(out / 'layout.json')
        self.assertEqual(len(layout['cells']), 18)
        self.assertEqual(result['compliance']['cells'], layout['cells'])
        self.assertGreaterEqual(result['compliance']['hold_s'], 0.1)
        self.assertEqual(result['calibration']['kind'], 'synthetic')
        fit = load(out / 'fit.json')
        for name, value in dict(stiffness_N_m=900, damping_Ns_m=3, coupling_N_m=180, friction=0.75).items():
            self.assertAlmostEqual(fit['parameters'][name], value)
        self.assertLess(fit['holdout']['normal']['peak_N'], 1e-10)
        suspended = 0
        with (out / 'steps.jsonl').open() as fp:
            for tick, line in enumerate(fp):
                row = json.loads(line)
                state = row['state']
                pad = state['compliance']
                q, v = np.array(pad['compression_m']), np.array(pad['speed_m_s'])
                delta = np.zeros(len(q))
                for i, j in layout['edges']:
                    delta[i] += q[i] - q[j]
                    delta[j] += q[j] - q[i]
                self.assertLess(np.max(abs(pad['passive_N'] + 900*q + 3*v + 180*delta)), 1e-10)
                self.assertLess(max(map(abs, pad['balance_N'])), 1e-6)
                if tick == 0:
                    self.assertFalse(q.any())
                else:
                    self.assertEqual(row['command']['samples']['Finger']['value'], previous['force']['A'])
                previous = state
                if state['t'] >= 0.12:
                    self.assertTrue(all(g['active'] == 6 for g in pad['pads'].values()))
                    self.assertGreater(q[1] - q[0], 0.0003)
                    self.assertGreater(pad['normal_N'][1], pad['normal_N'][0])
                if state['t'] < 0.49:
                    continue
                suspended += 1
                self.assertGreater(pad['lift_m'], 0.029)
                self.assertLess(pad['slip_m'], 0.0001)
                self.assertEqual({c['mu'] for c in state['contacts']}, {0.75})
                self.assertEqual({g for c in state['contacts'] for g in c['geoms'] if g.startswith('cell/')},
                                 set(layout['cells']))
                support = sum(c['friction'][2] * (1 if c['b'] == 'Slug' else -1) for c in state['contacts'])
                self.assertAlmostEqual(support, 0.15 * 9.81, delta=0.01)
                self.assertAlmostEqual(support, -state['force']['Lift'], delta=0.001)
        self.assertEqual(tick, result['steps'])
        self.assertGreater(suspended, 100)

    def test_identical_efforts_change_deflection_and_reactions_with_fitted_stiffness(self):
        def press(path):
            p = compliance.Experiment(path).plant
            step = mj.mj_step
            expected = p.data.qpos.copy(), p.data.qvel.copy()

            def check(model, d):
                np.testing.assert_array_equal(d.qpos, expected[0])
                np.testing.assert_array_equal(d.qvel, expected[1])
                self.assertFalse(d.qfrc_applied.any() or d.xfrc_applied.any())
                step(model, d)
                expected[0][:], expected[1][:] = d.qpos, d.qvel

            with patch.object(mj, 'mj_step', new=check):
                for tick in range(160):
                    u = min(3.5, 0.04 * tick)
                    s = p.step(dict(A=u, B=u, C=u, Lift=7.47522))
                    self.assertIsNone(s['failure'])
            return s

        soft, stiff = press(EXAMPLE), press(fixture(self.root, 'stiffer'))
        self.assertGreater(soft['q']['A'] - stiff['q']['A'], 0.0002)
        self.assertGreater(soft['compliance']['compression_m'][1] - stiff['compliance']['compression_m'][1], 0.0002)
        self.assertGreater(stiff['compliance']['normal_N'][1] - soft['compliance']['normal_N'][1], 0.1)

    def test_one_disturbed_cell_pulls_its_neighbors_and_detects_parameter_drift(self):
        p = compliance.Experiment(EXAMPLE).plant
        j = p.model.joint('cell/A/0/0').id
        p.data.qpos[p.model.jnt_qposadr[j]] = 0.0002
        mj.mj_forward(p.model, p.data)
        for other in ('cell/A/1/0', 'cell/A/0/1', 'cell/A/1/1', 'cell/B/0/0'):
            force = p.data.qfrc_passive[p.model.jnt_dofadr[p.model.joint(other).id]]
            self.assertAlmostEqual(force, 0.036 if other in ('cell/A/1/0', 'cell/A/0/1') else 0)
        p.model.jnt_stiffness[j] *= 2
        bad = p.step(dict(A=0, B=0, C=0, Lift=7.47522))['failure']
        self.assertEqual((bad['code'], bad['field']), ('material', 'spring_error_N'))

    def test_sliding_and_overload_and_overstrain_fail_at_the_plant(self):
        for case, failure in [('slip', 'slip'), ('drop', 'slip'), ('unload', 'grip'),
                              ('overload', 'overload'), ('strain', 'material')]:
            with self.subTest(case=case):
                plan = fixture(self.root, case)
                out = self.root / case
                result = compliance.run(plan, out)
                self.assertFalse(result['ok'])
                self.assertEqual(result['first_unmet']['code'], failure, result['first_unmet'])
                if case == 'unload':
                    self.assertLess(result['first_unmet']['active'], 6)
                else:
                    self.assertGreater(result['first_unmet']['actual'], result['first_unmet']['limit'])
                with (out / 'steps.jsonl').open() as fp:
                    for line in fp:
                        last = json.loads(line)['state']
                self.assertEqual(result['first_unmet'], last['failure'])
                if case == 'slip':
                    self.assertLess(last['loads']['Slug'][2], 0.121)
                    self.assertGreater(last['tools']['Center'][2], 0.121)
                elif case == 'drop':
                    self.assertLess(last['loads']['Slug'][2], 0.119)
                    self.assertGreater(last['tools']['Center'][2], 0.119)

    def test_holdout_drift_is_archived_without_fitting_to_it_or_integrating(self):
        plan = fixture(self.root, 'drift')
        with patch.object(mj, 'mj_step', side_effect=AssertionError('失配时不应积分')):
            result, out = self.replay(plan)
        self.assertFalse(result['ok'])
        self.assertEqual(result['first_unmet']['stage'], 'holdout')
        self.assertEqual(result['calibration']['parameters'], compliance.Experiment(EXAMPLE).fit['parameters'])
        fit = load(out / 'fit.json')
        self.assertTrue(fit['train']['ok'])
        self.assertFalse(fit['holdout']['normal']['ok'])
        self.assertAlmostEqual(fit['holdout']['normal']['peak_N'], 0.1)
        self.assertEqual((out / 'steps.jsonl').stat().st_size, 0)

    def test_negative_or_unresolved_damping_cannot_pass_as_calibration(self):
        for i, damping in enumerate((-0.5, 0.00001)):
            def change(plan):
                curve = load(EXAMPLE.parent / 'train.json')
                for row in curve['normal']:
                    row['force_N'] += (damping - 3) * row['speed_m_s']
                name = f'damping-{i}.json'
                put(self.root / name, curve)
                plan['calibration']['train'] = dict(path=name, sha256=sha(encode(curve)))

            with self.subTest(damping=damping), self.assertRaisesRegex(ValueError, '阻尼|最大响应'):
                compliance.Experiment(fixture(self.root, 'bad-fit-' + str(i), change))

    def test_raw_bytes_and_evidence_must_match(self):
        plan = fixture(self.root, 'overload')
        _, out = self.replay(plan)
        for target in (plan, self.root / 'holdout.json', out / 'steps.jsonl', out / 'model.xml',
                       out / 'train.json', out / 'fit.json', out / 'result.json', out / 'manifest.json'):
            with self.subTest(target=target):
                saved = target.read_bytes()
                target.write_bytes(saved + b' ')
                with self.assertRaises(ValueError):
                    compliance.audit(plan, out)
                target.write_bytes(saved)
        put(out / 'extra.json', {})
        with self.assertRaises(ValueError):
            compliance.audit(plan, out)

    def test_unphysical_or_missing_parameters_and_unidentifiable_curves(self):
        for i, change in enumerate((lambda p: p['grip'].update(max_strain=0.9),
                                    lambda p: p['grip'].update(min_cells=True),
                                    lambda p: p['grip'].pop('min_spread_m'),
                                    lambda p: p['pads'][0].update(grid=[0, 1]),
                                    lambda p: p['pads'][0].update(link='B'),
                                    lambda p: p['experiment']['physics'].update(dt=0.002),
                                    lambda p: p['experiment']['physics'].update(gravity=[0, 0, 0]),
                                    lambda p: p['calibration']['train'].update(path='../train.json'))):
            with self.subTest(i=i), self.assertRaises(ValueError):
                compliance.Experiment(fixture(self.root, 'bad' + str(i), change))
        for i, change in enumerate((lambda b: b['coupon'].update(mass_kg=-0.1),
                                    lambda b: b['normal'][0].update(compression_m=-1e-12),
                                    lambda b: b['sliding'][0].update(normal_N=False),
                                    lambda b: b['sliding'][0].update(normal_N=0.2),
                                    lambda b: b.update(series='synthetic-A'),
                                    lambda b: b['normal'][0].update(speed_m_s=0),
                                    lambda b: b.update(normal=b['normal'][:3]),
                                    lambda b: b.update(normal=[dict(r, neighbor_delta_m=0) for r in b['normal']]))):
            def bad_curve(plan):
                data = load(EXAMPLE.parent / 'holdout.json')
                change(data)
                key = f'bad-{i}.json'
                put(self.root / key, data)
                plan['calibration']['holdout'] = dict(path=key, sha256=sha(encode(data)))

            with self.subTest(curve=i), self.assertRaises(ValueError):
                compliance.Experiment(fixture(self.root, 'curve' + str(i), bad_curve))
