"""P50 原图绑定、载荷路径、轮廓、运动装配、制造反例及归档审计。"""

import math
import sys
import unittest
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / 'examples' / 'fabrication'
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load

if find_spec('numpy'):
    from robotics import fabrication
    from robotics.fabrication_assembly import segment_gap
    from robotics.project import encode, sha


def gear():
    data = load(EXAMPLES / 'feed.json')
    graph = data['topology']
    graph['connections'] = graph['connections'][:2]
    graph['transmissions'] = graph['transmissions'][-1:]
    graph['bodies'] = {k: graph['bodies'][k][:1] for k in ('Pinion', 'Wheel')}
    graph['tools']['Tip']['link'] = 'Wheel'
    graph['drives']['Input'] = dict(law='linear', points=[[0, 0], [.2, .6]])
    data['loads'] = {'Gear': dict(torque_nm=6)}
    del data['shafts']['Belt']
    data['stages'] = {'Gear': data['stages']['Gear']}
    return data


def fixture(graph, p):
    graph['bodies']['Block'] = [dict(kind='box', pose=p + [0] * 3, size=[.004] * 3)]
    graph['connections'].append(dict(id='Clamp', kind='fixed', a=dict(body='base'), b=dict(body='Block')))


@unittest.skipUnless(find_spec('numpy'), '传动校核需要 NumPy')
class Fabrication(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root, self.n = Path(temp.name), 0

    def design(self, data, *failures):
        self.n += 1
        self.out = self.root / f'out{self.n}'
        self.plan = self.root / f'input{self.n}.json'
        if isinstance(data, str):
            self.plan = EXAMPLES / f'{data}.json'
        else:
            self.plan.write_bytes(encode(data))
        result = fabrication.run(self.plan, self.out)
        self.assertEqual(result, load(self.out / 'result.json'))
        self.assertEqual(result['fingerprint'], sha(self.plan.read_bytes()))
        self.assertFalse(result['delivered'] or result['certified'] or result['verified_contacts'])
        self.assertTrue(result['v3_replayed'])
        self.report = load(self.out / 'calculation.json')
        self.assembly = load(self.out / 'assembly.json')
        self.assertEqual(result['pairs'], len(self.assembly['bounds']) + len(self.assembly['mates']))
        self.assertEqual(result['frames'] - 1, self.assembly['intervals'])
        self.assertEqual(result['ok'], not failures, result)
        codes = {r['code'] for r in self.report['issues']}
        self.assertTrue(set(failures) <= codes, codes)
        return result

    def replay(self, result):
        self.assertEqual(fabrication.audit(self.plan, self.out),
                         dict(result, reproduced=True, archived_replay=True))

    @unittest.skipUnless(find_spec('mujoco'), 'P49 机构搜索需要 MuJoCo')
    def test_generated_raw_topology_and_regeneration(self):
        result = self.design('mesh')
        self.assertEqual(result['origin'], 'morphology')
        self.assertEqual((self.out / 'morphology.json').read_bytes(),
                         (ROOT / 'examples/morphology/mesh.json').read_bytes())
        generated = (self.out / 'topology.json').read_bytes()
        self.assertEqual(sha(generated), 'cd19597070951156bf540a4ff60bbe43b2c1900e7b8743c30c8a2d13ccfff863')
        search = load(self.out / 'search.json')
        self.assertEqual(generated, encode(search['candidates'][search['selected']]['topology']))
        self.assertEqual(result['frames'], 91)
        self.assertAlmostEqual(self.assembly['mounts_mm']['J1'][0], 90.)
        self.replay(result)
        data = load(self.plan)
        data['topology_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, '选定拓扑指纹'):
            self.design(data)

    def test_external_original_crossed_belt_in_plane(self):
        result = self.design('crossed', 'belt.crossing')
        self.assertEqual(result['issues'], 1)
        self.assertEqual((self.out / 'topology.json').read_bytes(),
                         (ROOT / 'examples/topology/transmission.json').read_bytes())
        self.assertAlmostEqual(self.assembly['conflicts'][0]['gap_mm'], -1.5)
        self.assertEqual(len(self.assembly['replaced']), 4)
        self.assertTrue(load(self.out / 'motion.json')['ok'])
        belt = self.report['stages']['Belt']['path']
        self.assertAlmostEqual(belt['wrap_rad'][0], math.pi + 2 * math.asin(.48))
        self.assertAlmostEqual(belt['length_mm'], 935.7824933971025)
        self.replay(result)

    def test_feed_hand_calculations_and_multi_stage_drive(self):
        result = self.design('feed')
        self.assertEqual(result['frames'], 241)
        s = self.report['stages']
        self.assertEqual(s['Feed']['nut_center_mm'], [110, 122])
        self.assertEqual(s['Feed']['pitch_mm'], 4.)
        self.assertAlmostEqual(s['Feed']['helix_deg'], math.degrees(math.atan(12 / (22 * math.pi))))
        self.assertAlmostEqual(s['Feed']['input_nmm'], 196 * 11 * math.tan(
            math.atan(12 / (22 * math.pi)) + math.atan(.12 / math.cos(math.pi / 12))))
        self.assertAlmostEqual(s['Belt']['path']['length_mm'], 883.4048778370507)
        for ends in s['Belt']['path']['tangents_mm']:
            (x, y), (u, v) = ends
            self.assertAlmostEqual(math.hypot(x - 90, y), 80)
            self.assertAlmostEqual(math.hypot(u - 340, v), 40)
            self.assertAlmostEqual((x - 90) * (u - x) + y * (v - y), 0.)
        self.assertAlmostEqual(s['Gear']['input_nmm'], s['Feed']['input_nmm'] / (.95 * .97))
        self.assertAlmostEqual(self.report['shafts']['Belt']['travel_rev_h'], 1800)
        wrap = math.pi - 2 * math.asin(40 / (250 - .063))
        self.assertAlmostEqual(s['Belt']['min_wrap_rad'], wrap)
        traction = 2 * s['Belt']['preload_n'][0] * math.tanh(.32 * wrap / 2)
        self.assertAlmostEqual(result['minimum_factor'], traction / s['Belt']['tension_difference_n'])
        self.replay(result)

    def test_profile_formula_analytical_contact_and_tilted_installation(self):
        data = gear()
        data['topology']['base'] = [.12, -.04, .7, .38, -.5, .32]
        self.design(data)
        g = self.report['stages']['Gear']
        self.assertLess(self.assembly['max_port_error_mm'], 1e-8)
        self.assertEqual(len(self.assembly['replaced']), 2)
        self.assertAlmostEqual(g['center_mm'], 90)
        self.assertEqual(g['minimum_teeth'], 18)
        self.assertAlmostEqual(g['limits'][1]['contact_ratio'], 1.6144420916789473)
        self.assertAlmostEqual(g['limits'][0]['tip_clearance_mm'], .687)
        self.assertEqual(g['profile_probe']['depth_mm'], 0)
        alpha = math.radians(20)
        a = g['wheels'][0]
        self.assertAlmostEqual(a['base_radius_mm'], 30 * math.cos(alpha))
        for x, y in a['tooth_mm'][3:16]:
            angle = math.acos(30 * math.cos(alpha) / math.hypot(x, y))
            expected = math.pi / 40 - .2 / 120 + math.tan(alpha) - alpha - math.tan(angle) + angle
            self.assertAlmostEqual(math.atan2(-y, x), expected)

    def test_closed_obj_faces_and_read_back_diameters(self):
        self.design('feed')
        objects, open_edges = {}, set()
        index, first = 0, 1
        for line in (self.out / 'assembly.obj').read_text().splitlines():
            tag, *args = line.split()
            if tag == 'o':
                self.assertFalse(open_edges)
                key, first = args[0], index + 1
                self.assertNotIn(key, objects)
                objects[key] = []
            elif tag == 'v':
                index += 1
                objects[key].append([float(v) for v in args])
            elif tag == 'f':
                face = [int(i) for i in args]
                self.assertTrue(first <= min(face) and max(face) <= index)
                for edge in zip(face, face[1:] + face[:1]):
                    if edge[::-1] in open_edges:
                        open_edges.remove(edge[::-1])
                    else:
                        self.assertNotIn(edge, open_edges)
                        open_edges.add(edge)
        self.assertFalse(open_edges)
        self.assertIn('Belt.belt', objects)
        points = objects['Gear.driver']
        radii = [math.hypot(x, y) for x, y, _ in points]
        self.assertAlmostEqual(min(radii), 7.5)
        self.assertAlmostEqual(max(radii), 33.)
        face = [math.hypot(x, y) for x, y, z in points if z == 10 and math.hypot(x, y) > 8]
        self.assertEqual(sum(a < 32.99 <= b for a, b in zip(face, face[1:] + face[:1])), 20)
        thread = objects['Feed.thread']
        self.assertGreater(len(thread), 20000)
        section = [math.hypot(x - 340, y) for x, y, z in thread if z == 84]
        self.assertAlmostEqual(min(section), 9.75)
        self.assertAlmostEqual(max(section), 12.)
        self.assertEqual(sum(a < 11 <= b for a, b in zip(section, section[1:] + section[:1])), 3)
        svg = (self.out / 'drawing.svg').read_text()
        self.assertIn('3 头', svg)
        self.assertGreater(svg.count('polyline'), 10)

    def test_wrong_centers_missing_clearance_and_wrong_clocking(self):
        data = gear()
        data['topology']['connections'][1]['a']['pose'][0] = .093
        self.design(data, 'gear.center', 'gear.contact_ratio')
        data = gear()
        data['stages']['Gear']['clocking_deg'] = 1.2
        self.design(data, 'gear.backlash', 'gear.profile')
        self.assertGreater(self.report['stages']['Gear']['profile_probe']['depth_mm'], .5)
        data = gear()
        data['stages']['Gear']['backlash_mm'] = .04
        self.design(data, 'gear.backlash')
        result = self.design('undercut', 'gear.undercut')
        self.assertEqual(result['issues'], 1)
        self.assertEqual(result['first_unmet']['limit'], 18)
        self.replay(result)

    def test_fit_shop_overload_and_bearing_life(self):
        data = gear()
        data['shafts']['Input']['shaft_um'] = [5, 8]
        self.design(data, 'fit.clearance', 'shop.precision')
        data = gear()
        data['loads']['Gear']['torque_nm'] = 1100
        result = self.design(data, 'gear.hertz_mpa', 'gear.bending_mpa', 'shaft.von_mises_mpa',
                             'key.shear_mpa', 'bearing.life_h')
        self.replay(result)
        data = gear()
        data['stages']['Gear']['module_mm'] = 2.99
        self.design(data, 'shop.module')

    def test_disconnected_motion_and_adjacent_interference(self):
        data = gear()
        data['topology']['drives']['Input']['points'][-1][1] = 0
        self.design(data, 'motion.stationary')
        data = gear()
        data['topology']['bodies']['Pinion'][0]['pose'][0] = .002
        self.design(data, 'assembly.clearance')
        self.assertNotIn('body.Pinion.0', self.assembly['replaced'])
        data = gear()
        data['shafts']['Gear']['supports_mm'] = [-12, 55]
        self.design(data, 'assembly.clearance')
        self.assertIn(['Gear.driven', 'Gear.left'], [c['pair'] for c in self.assembly['conflicts']])

    def test_mid_interval_sweep_and_linear_slide(self):
        self.assertEqual(segment_gap(0j, 1+1j, 1j, 1+0j), 0.)
        self.assertEqual(segment_gap(0j, 1j, 2+2j, 2+1j), 2.)
        data = gear()
        g = data['topology']
        g['dt'] = .25
        g['drives']['Input']['points'][-1] = [.25, math.tau]
        for row in g['connections']:
            row['speed'] = 30
        g['bodies']['Pinion'].append(dict(kind='cylinder', pose=[.04, 0, .016, 0, 0, 0], size=[.002, .002]))
        fixture(g, [-.04, 0, .016])
        result = self.design(data, 'assembly.clearance')
        self.assertEqual(result['frames'], 2)
        self.assertIn(['body.Block.0', 'body.Pinion.1'], [c['pair'] for c in self.assembly['conflicts']])
        data = load(EXAMPLES / 'feed.json')
        fixture(data['topology'], [.375, 0, .13])
        self.design(data, 'assembly.clearance')
        clash = next(c for c in self.assembly['conflicts'] if c['pair'] == ['body.Block.0', 'body.Table.0'])
        self.assertGreater(clash['interval_s'][0], 1.)

    def test_screw_and_belt_must_physically_reach(self):
        data = load(EXAMPLES / 'feed.json')
        data['stages']['Feed'].update(threads_mm=[80, 132], self_lock=True)
        data['stages']['Belt']['free_mm'] = 890
        data['topology']['connections'][-1]['a']['pose'][1] = .003
        self.design(data, 'screw.overrun', 'screw.backdrive', 'screw.coaxial', 'belt.slack', 'belt.traction_n')
        self.assertAlmostEqual(self.report['stages']['Feed']['worst_s'], 2)

    def test_loads_sum_on_shared_axis(self):
        data = gear()
        g = data['topology']
        g['connections'].append(dict(g['connections'][1], id='Other', b={'body': 'Rotor'},
                                     a=dict(body='base', pose=[-.09, 0, 0, 0, 0, 0])))
        g['bodies']['Rotor'] = [dict(kind='cylinder', size=[.06, .02], pose=[0, 0, .05, 0, 0, 0])]
        g['transmissions'].append(dict(g['transmissions'][0], output='Other'))
        data['shafts']['Other'] = data['shafts']['Gear']
        data['shafts']['Input']['supports_mm'][1] = 80
        data['loads']['Other'] = dict(torque_nm=2)
        data['stages']['Other'] = dict(data['stages']['Gear'], z_mm=50)
        self.design(data)
        self.assertAlmostEqual(self.report['shafts']['Input']['torque_nmm'], 8000 * 1.4 * .5 / .97)

    def test_invalid_bindings_cannot_skip_or_substitute_stages(self):
        for changes in (dict(input='Gear'), dict(teeth=[10, 20]), dict(teeth=[20., 40]),
                        dict(module_mm=True), dict(kind='belt'), dict(safety=3)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                data = gear()
                data['stages']['Gear'].update(changes)
                self.design(data)
        for key, change in (('Belt', dict(crossed=True)), ('Belt', dict(radii_mm=[160, 80])),
                            ('Feed', dict(left_hand=False)), ('Feed', dict(lead_mm=10))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                data = load(EXAMPLES / 'feed.json')
                data['stages'][key].update(change)
                self.design(data)
        data = gear()
        for change in (dict(shafts={}), dict(stages={}), dict(loads={}), dict(material='magic'),
                       dict(process='unknown'), dict(version=True), dict(morphology={}), dict(ok=True)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.design(dict(data, **change))
        data['topology']['connections'][1]['axis'] = [0, 1, 0]
        with self.assertRaisesRegex(ValueError, '平行'):
            self.design(data)
        data['topology'] = load(ROOT / 'examples/topology/fourbar.json')
        with self.assertRaisesRegex(ValueError, '没有可校核的传动'):
            self.design(data)

    def test_reference_bytes_paths_and_rewritten_manifest(self):
        data = gear()
        source = encode(data['topology']) + b'\n'
        ref = self.root / 'raw.json'
        ref.write_bytes(source)
        alias = self.root / 'alias.json'
        alias.symlink_to(ref)
        for path in ('../raw.json', 'alias.json', str(ref), './raw.json', 'raw.json/../raw.json'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.design(dict(data, topology=dict(path=path, sha256=sha(source))))
        data['topology'] = dict(path='raw.json', sha256=sha(source))
        result = self.design(data)
        self.assertEqual((self.out / 'topology.json').read_bytes(), source)
        ref.write_bytes(source + b' ')
        with self.assertRaisesRegex(ValueError, '指纹'):
            fabrication.audit(self.plan, self.out)
        ref.write_bytes(source)
        manifest = self.out / 'manifest.json'
        expected = load(manifest)
        for key in ('kinematics.json', 'calculation.json', 'assembly.obj', 'drawing.svg', 'result.json'):
            path = self.out / key
            original = path.read_bytes()
            path.write_bytes(original + b' ')
            fake = deepcopy(expected)
            fake['files'][key] = sha(path.read_bytes())
            manifest.write_bytes(encode(fake))
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                fabrication.audit(self.plan, self.out)
            path.write_bytes(original)
        manifest.write_bytes(encode(expected))
        self.replay(result)
        self.plan.write_bytes(self.plan.read_bytes() + b' ')
        with self.assertRaisesRegex(ValueError, 'source.json'):
            fabrication.audit(self.plan, self.out)

    def test_missing_extra_symlink_and_existing_output(self):
        self.design(gear())
        with self.assertRaises(ValueError):
            fabrication.run(self.plan, self.out)
        extra = self.out / 'old.json'
        extra.write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError, '多余'):
            fabrication.audit(self.plan, self.out)
        extra.unlink()
        missing = self.out / 'source.json'
        missing.unlink()
        with self.assertRaisesRegex(ValueError, '缺失'):
            fabrication.audit(self.plan, self.out)
        missing.symlink_to(self.plan)
        with self.assertRaisesRegex(ValueError, '普通文件'):
            fabrication.audit(self.plan, self.out)
        bad = self.root / 'duplicate.json'
        bad.write_bytes(b'{"version":1,"version":1}')
        with self.assertRaisesRegex(ValueError, '重复'):
            fabrication.run(bad, self.root / 'unused')
