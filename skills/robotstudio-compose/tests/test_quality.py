"""Replay real v4 substeps and independently check the process integrals and failure cases."""

import json
import math
import sys
import unittest
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

if not (find_spec('mujoco') and find_spec('numpy')):
    raise unittest.SkipTest('工艺质量实测需要 numpy 和 mujoco')

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / 'examples' / 'quality'
sys.path.insert(0, str(ROOT / 'scripts'))

from planning import load
from robotics import coupled, quality
from robotics.project import encode, file_digest, sha


def embedded(case):
    raw = load(EX / (case + '.json'))
    path = EX / raw['coupled']['path']
    v4 = raw['coupled'] = load(path)
    if 'path' in v4['mechanism']:
        v4['mechanism'] = load(path.parent / v4['mechanism']['path'])
    return raw


def lines(path):
    with path.open('rb') as stream:
        return [json.loads(line) for line in stream]


def dwell():
    raw = embedded('spray')
    mech = raw['coupled']['mechanism']
    mech['program'] = {'Test': [dict(op='delay', seconds=0.02)]}
    mech['checks'][0]['target'][0] = -0.08
    raw['processes'][0].update(region_m=[-0.081, -0.001, -0.079, 0.001], cells=[2, 2],
                               dry_um=[1, 10], segments=[dict(start=0, end=0.02, flow_ml_s=0.6)])
    return raw


class Quality(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def replay(self, case, code=None, *, physical=True):
        if isinstance(case, dict):
            plan = self.root / 'test.json'
            plan.write_bytes(encode(case))
        else:
            plan = EX / (case + '.json')
        folder = self.root / (plan.stem + '-run')
        result = quality.run(plan, folder)
        self.assertEqual(result['ok'], code is None, result['first_unmet'])
        if code:
            self.assertEqual(result['first_unmet']['code'], code)
        self.assertEqual(result['coupled_ok'], physical)
        if physical:
            self.assertTrue(all(row['ok'] for row in result['checks']))
        self.assertEqual(load(folder / 'result.json'), result)
        self.assertEqual(result['trace'], file_digest(folder / 'coupled/steps.jsonl'))
        self.assertEqual(quality.audit(plan, folder), dict(result, reproduced=True))
        return result, folder

    def test_spray_same_volume_different_film_from_measured_tcp(self):
        good, folder = self.replay('spray')
        bad, _ = self.replay('spray-bad', 'dry_um')
        self.assertEqual(good['trace'], bad['trace'])
        a, b = [r['processes'][0]['metrics'] for r in (good, bad)]
        self.assertAlmostEqual(a['sprayed_ml'], 0.768)
        self.assertAlmostEqual(a['sprayed_ml'], b['sprayed_ml'])
        self.assertGreater(a['transferred_dry_mm3'], a['region_mm3'])
        self.assertLess(b['dry_um']['minimum'], 10)
        self.assertGreater(b['dry_um']['maximum'], 70)
        grid = load(folder / 'fields.json')['Primer']['dry_um']
        self.assertAlmostEqual(sum(map(sum, grid)) * 4 / 1000, a['region_mm3'])

        def film(xs):
            def cdf(x):
                return math.erf(x / (0.012 * math.sqrt(2))) / 2

            centers = [(left + right) / 2 for left, right in zip(xs, xs[1:])]
            f = sum(cdf(-0.048 - x) - cdf(-0.05 - x) for x in centers)
            return 1.2 * 0.001 * 0.72 * 0.48 * f * (cdf(-0.006) - cdf(-0.008)) / 0.002**2

        actual = [r['state']['tools']['Gun'][0] for r in lines(folder / 'coupled/steps.jsonl')[:641]]
        planned = [-0.08 + step * 0.00025 for step in range(641)]
        self.assertAlmostEqual(grid[0][0], film(actual), places=9)
        self.assertGreater(abs(grid[0][0] - film(planned)), 0.05)

    def test_beam_obstruction_and_clearance(self):
        raw = dwell()
        raw['coupled']['mechanism']['obstacles'].append(
            dict(kind='cylinder', size=[0.01, 0.005], pose=[-0.08, 0, 0.04, 0, 0, 0]))
        raw['processes'].append(dict(raw['processes'][0], id='Gap', gap_m=[0.2, 0.3]))
        result, _ = self.replay(raw, 'occlusion')
        first, second = result['processes']
        self.assertEqual(first['first_unmet']['actual'], 'obstacle/1')
        self.assertAlmostEqual(first['metrics']['sprayed_ml'], 0.012)
        self.assertEqual(first['metrics']['region_mm3'], 0)
        self.assertEqual(second['first_unmet']['code'], 'gap_m')
        self.assertEqual(second['ranges']['gap_m']['failed'], 21)

    def test_weld_local_heat_and_melting(self):
        good, _ = self.replay('weld')
        bad, folder = self.replay('weld-bad', 'fusion')
        self.assertEqual(good['trace'], bad['trace'])
        metrics = bad['processes'][0]['metrics']
        self.assertAlmostEqual(metrics['arc_J'], 20 * (120 * 0.9 + 90 * 0.3))
        self.assertAlmostEqual(metrics['input_J'], 0.76 * metrics['arc_J'])
        self.assertEqual(metrics['heat_J_mm']['failed_cells'], 0)
        self.assertAlmostEqual(metrics['unfused_mm'], 5)
        field = load(folder / 'fields.json')['Root']
        self.assertAlmostEqual(sum(field['heat_J_mm']) * 0.5, metrics['seam_J'])
        self.assertLess(metrics['seam_J'], metrics['input_J'])
        peak = min(field['peak_J']) / (7800 * 5e-6 * 0.0005)
        self.assertAlmostEqual((peak - 630 * (1780 - 293)) / 270000, min(field['fusion']))
        self.assertEqual((folder / 'segments-0.json').read_bytes(), (EX / 'arc-dip.json').read_bytes())

    def test_equal_arc_energy_with_and_without_cooling_pause(self):
        raw = embedded('weld')
        mech = raw['coupled']['mechanism']
        mech['program'] = {'Dwell': [dict(op='delay', seconds=0.2)]}
        mech['checks'][0]['target'][0] = -0.012
        pulse = dict(start=0, end=0.02, voltage_V=20, current_A=120)
        hot = raw['processes'][0]
        hot.update(seam_m=[-0.0125, 0, -0.0115, 0], cells=1, section_mm2=2, heat_J_mm=[10, 100],
                   tau_s=0.04, segments=[pulse, dict(pulse, start=0.02, end=0.04)])
        raw['processes'].append(dict(hot, id='Cooled', segments=[pulse, dict(pulse, start=0.15, end=0.17)]))
        result, folder = self.replay(raw, 'fusion')
        self.assertTrue(result['processes'][0]['ok'])
        field = load(folder / 'fields.json')
        a, b = field['Root'], field['Cooled']
        self.assertEqual(a['heat_J_mm'], b['heat_J_mm'])
        self.assertEqual((a['fusion'], b['fusion']), ([1.0], [0.0]))
        self.assertAlmostEqual(a['peak_J'][0], a['heat_J_mm'][0] * (1 - math.exp(-1)))
        self.assertAlmostEqual(b['peak_J'][0] / a['peak_J'][0],
                               (1 + math.exp(-0.15 / 0.04)) / (1 + math.exp(-0.02 / 0.04)))

    def test_grind_removal_integral_and_belt_stop(self):
        good, folder = self.replay('grind')
        bad, _ = self.replay('grind-bad', 'removal_um')
        self.assertEqual(good['trace'], bad['trace'])
        a, b = [r['processes'][0]['metrics'] for r in (good, bad)]
        self.assertEqual(a['impulse_Ns'], b['impulse_Ns'])
        self.assertLess(b['removal_um']['maximum'], a['removal_um']['minimum'])
        steps = [r['state'] for r in lines(folder / 'coupled/steps.jsonl')]
        volume = 0
        for i in range(181, 1141):
            delta = steps[i]['tools']['Pad'][0] - steps[i - 1]['tools']['Pad'][0]
            volume += 4e-11 * (-steps[i]['force']['Shoe']) * abs(delta + 2 * 0.001)
        self.assertAlmostEqual(volume * 1e9, a['removed_mm3'])
        self.assertAlmostEqual(a['region_mm3'], a['removal_um']['mean'] * 7 * 12 / 1000)
        evidence = coupled.audit(folder / 'inputs/plan.json', folder / 'coupled')
        self.assertEqual(evidence['trace'], good['trace'])

    def test_grind_pressure_loss_in_traverse_not_end_window(self):
        result, folder = self.replay('grind-slip', 'pressure_loss', physical=False)
        self.assertTrue(all(c['ok'] for c in result['checks']))
        row = result['processes'][0]
        self.assertEqual(row['first_unmet']['code'], 'force_N')
        history = lines(folder / 'history.jsonl')
        self.assertEqual([h['step'] for h in history], list(range(181, 1141)))
        zeros = [r for r in history if r['force_N'] == 0]
        self.assertTrue(zeros)
        self.assertTrue(all(r['removed_mm3'] == 0 for r in zeros))
        self.assertEqual(row['metrics']['zero_force_steps'], len(zeros))
        self.assertEqual(result['first_unmet']['lost'], len(zeros))
        self.assertEqual(zeros[0]['t'], row['first_unmet']['t'])

    def test_assembly_interscan_failure_and_impact(self):
        good, _ = self.replay('assembly')
        bad, folder = self.replay('assembly-bad', 'force_N')
        self.assertAlmostEqual(good['processes'][0]['ranges']['radial_margin_m']['minimum'], 20e-6)
        self.assertEqual(bad['processes'][0]['samples'], 500)
        self.assertAlmostEqual(bad['first_unmet']['t'], 0.214)
        rows = lines(folder / 'history.jsonl')
        self.assertLess(rows[214]['force_N'], 0.02)
        self.assertGreater(rows[215]['force_N'], 3.5)
        self.assertAlmostEqual(rows[-1]['force_N'], 3, delta=0.005)
        self.assertTrue(all(2.85 <= r['force_N'] <= 3.15 for r in rows[160::10]))
        self.assertGreater(bad['processes'][0]['ranges']['peak_N']['maximum'], 12)

    def test_assembly_diametral_stack_radial_offset_and_early_overload(self):
        raw = embedded('assembly')
        pin = raw['processes'][0]
        pin['clearance_m'] = [0.00008, 0.00022]
        raw['processes'].extend([dict(pin, id='Offset', mouth_m=[-0.00003, 0, 0.006]),
                                 dict(pin, id='Loose', bore_m=[0.0101, 0.01021]),
                                 dict(pin, id='Impact', peak_N=10)])
        result, _ = self.replay(raw, 'radial_margin_m')
        good, offset, loose, impact = result['processes']
        self.assertTrue(good['ok'])
        self.assertAlmostEqual(offset['ranges']['radial_margin_m']['minimum'], -1e-5)
        self.assertEqual(loose['first_unmet']['code'], 'clearance_m')
        self.assertEqual(impact['first_unmet']['code'], 'peak_N')
        self.assertLess(impact['first_unmet']['t'], 0.15)

    def test_truncated_step_prefix_and_external_gate_are_binding(self):
        raw = dwell()
        raw['coupled']['sensors'] = {'Encoder': dict(kind='position', axis='Slide',
                                                    faults=[dict(kind='drop', start=13, steps=1)])}
        result, folder = self.replay(raw, 'sensor_failure', physical=False)
        self.assertEqual(result['processes'][0]['first_unmet']['code'], 'incomplete_window')
        self.assertEqual(len(lines(folder / 'history.jsonl')), 13)
        self.assertTrue((folder / 'coupled/stop.json').is_file())

    def test_v4_failure_even_when_quality_is_acceptable(self):
        raw = dwell()
        raw['coupled']['checks'] = [dict(kind='axis', joint='Slide', value=0.1, tolerance=0.001)]
        result, _ = self.replay(raw, 'check', physical=False)
        self.assertTrue(result['processes'][0]['ok'])

    def test_timing_geometry_and_profile_validation(self):
        original = dwell()
        profile = original['processes'][0]['segments'][0]
        for changes in [dict(segments=[]), dict(cells=[True, 2]), dict(tool='Missing'),
                        dict(region_m=[-1, 0, 1, 1]), dict(workpiece='obstacle/1'), dict(transfer=1.01),
                        dict(segments=[dict(profile, flow_ml_s=-1)]), dict(segments=[profile, profile]),
                        dict(segments=[dict(profile, start=0.0005)]), dict(segments=[dict(profile, end=0)]),
                        dict(segments=[dict(profile, speed=1)]), dict(dry_um=[10, 1]), dict(extra=1)]:
            raw = deepcopy(original)
            raw['processes'][0].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                plan = self.root / 'test.json'
                plan.write_bytes(encode(raw))
                quality.run(plan, self.root / 'invalid')
        self.assertFalse((self.root / 'invalid').exists())
        original['processes'][0]['segments'][0]['end'] = 0.021
        self.replay(original, 'incomplete_window')

    def test_external_inputs_pinned_even_when_only_whitespace_changes(self):
        raw = dwell()
        for key, obj in [('cell', raw), ('segments', raw['processes'][0])]:
            field = 'coupled' if key == 'cell' else key
            path = self.root / (key + '.json')
            blob = encode(obj[field])
            path.write_bytes(blob)
            obj[field] = dict(path=path.name, sha256=sha(blob))
        _, folder = self.replay(raw)
        for key in ('segments', 'cell', 'test'):
            path = self.root / (key + '.json')
            original = path.read_bytes()
            path.write_bytes(original + b'\n')
            with self.subTest(key=key), self.assertRaises(ValueError):
                quality.audit(self.root / 'test.json', folder)
            path.write_bytes(original)
        raw['coupled']['path'] = '../cell.json'
        path.write_bytes(encode(raw))
        with self.assertRaisesRegex(ValueError, '相对路径'):
            quality.run(path, self.root / 'invalid')

    def test_reject_changes_including_manifests_steps_and_empty_directories(self):
        _, folder = self.replay(dwell())
        plan = self.root / 'test.json'
        with self.assertRaises(FileExistsError):
            quality.run(plan, folder)
        for name in ('source.json', 'inputs/plan.json', 'manifest.json', 'coupled/steps.jsonl',
                     'coupled/model.xml', 'coupled/manifest.json', 'history.jsonl', 'fields.json', 'result.json'):
            path = folder / name
            data = path.read_bytes()
            mid = len(data) // 2
            path.write_bytes(data[:mid] + b'!' + data[mid+1:])
            with self.subTest(name=name), self.assertRaises(ValueError):
                quality.audit(plan, folder)
            path.write_bytes(data)
        for name in ('extra', 'inputs/extra', 'coupled/extra'):
            path = folder / name
            path.mkdir()
            with self.subTest(name=name), self.assertRaises(ValueError):
                quality.audit(plan, folder)
            path.rmdir()
        path = folder / 'source.json'
        path.unlink()
        with self.assertRaises(ValueError):
            quality.audit(plan, folder)
        path.symlink_to(plan)
        with self.assertRaises(ValueError):
            quality.audit(plan, folder)
