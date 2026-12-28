"""原生布局到世界体积及单段扫掠，不依赖动作调度或原生运行环境。"""

import json
import math
import os
import sys
import unittest
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from planning import read_plan
from robotics.volumes import Scene


def plan(name='single'):
    return read_plan(ROOT / 'examples' / f'{name}.json')


def fixture(p, name, dims, pose, frame='world'):
    p['assets'][name] = dims
    p['layout'][name] = dict(asset=name, frame=frame, pose=pose)


def slab(p, name, x0, x1, y0=-200, y1=200):
    x, y, _ = p['process']['pick']
    top = [x + (x1 + x0) / 2, y + (y1 + y0) / 2, 350, 0]
    fixture(p, name, [x1 - x0, y1 - y0, 350], top)


class LayoutIssues(unittest.TestCase):
    def issues(self, p, *codes):
        scene = Scene(p)
        before = scene.describe()
        result = scene.layout_issues()
        self.assertEqual([row['code'] for row in result], list(codes), result)
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
        self.assertEqual(before, scene.describe())
        for row in result:
            self.assertTrue(row['reason'] and row['suggestion'] and row['objects'])
            self.assertEqual(len(row['at_mm']), 3)
        return result

    def test_native_plans(self):
        for name in ('single', 'relay', 'dual', 'variant', 'shared', 'mixed', 'cad/cad'):
            with self.subTest(name=name):
                self.issues(plan(name))

    @unittest.skipUnless(os.getenv('RSQ_TEST_INTEGRATION'), '需要新版实测目录')
    def test_revised_plan(self):
        self.issues(read_plan(Path(os.environ['RSQ_TEST_INTEGRATION']) / 'revision.json'))

    def test_source_lowered_or_deleted(self):
        p = plan()
        p['layout']['source']['pose'][2] -= 200
        for name, gap in (('source', 200), ('ground', 350)):
            with self.subTest(below=name):
                issue, = self.issues(p, 'unsupported_pick')
                self.assertIs(issue['approximate'], False)
                self.assertEqual(issue['at_mm'], [-2150, 0, 600])
                self.assertAlmostEqual(issue['bottom_z_mm'], 350)
                self.assertAlmostEqual(issue['uncovered_mm2'], 240000)
                self.assertEqual(issue['obstacle'], name)
                self.assertEqual(issue['gap_mm'], gap)
            p['layout'].pop('source', None)

    def test_ground_and_complete_edge_contact(self):
        p = plan()
        p['layout']['source']['pose'][0] += 150
        self.issues(p)
        p['layout']['source']['pose'][0] += 1
        issue, = self.issues(p, 'unsupported_pick')
        self.assertAlmostEqual(issue['uncovered_mm2'], 400)
        self.assertAlmostEqual(issue['uncovered_at_mm'][0], -2449.5)
        del p['layout']['source']
        p['process']['pick'][2] = 250
        self.issues(p)
        p['process']['pick'][2] += 0.0001
        self.issues(p, 'unsupported_pick')

    def test_world_rotated_support_join_and_narrow_gap(self):
        p = plan()
        del p['layout']['source']
        p['frames']['table'] = dict(parent='cell', pose=[2044.5, 16, 100, 37])
        c, s = math.cos(math.radians(37)), math.sin(math.radians(37))
        width, depth = 600 * c + 400 * s, 600 * s + 400 * c
        for name, sign in (('westPad', -1), ('eastPad', 1)):
            fixture(p, name, [width / 2, depth, 350], [sign * width / 4, 0, 250, 0], 'table')
        self.issues(p)
        p['layout']['eastPad']['pose'][0] += 0.01
        issue, = self.issues(p, 'unsupported_pick')
        self.assertAlmostEqual(issue['uncovered_mm2'], 400 * 0.01 / c)
        self.assertEqual(issue['objects'], ['piece', 'westPad', 'eastPad'])
        self.assertIs(issue['approximate'], False)

    def test_rotated_corners_outside_despite_world_bounding_box(self):
        p = plan()
        del p['layout']['source']
        fixture(p, 'diamond', [700, 700, 350], [-2150, 0, 350, 45])
        issue, = self.issues(p, 'unsupported_pick')
        self.assertAlmostEqual(issue['uncovered_mm2'], 2 * (500 - 350 * math.sqrt(2)) ** 2)

    def test_interior_hole_missed_by_corners_and_center(self):
        p = plan()
        del p['layout']['source']
        slab(p, 'west', -300, 35)
        slab(p, 'east', 135, 300)
        slab(p, 'north', 35, 135, 60, 200)
        slab(p, 'south', 35, 135, -200, 20)
        issue, = self.issues(p, 'unsupported_pick')
        self.assertAlmostEqual(issue['uncovered_mm2'], 4000)
        self.assertAlmostEqual(issue['uncovered_at_mm'][0], -2065)
        self.assertAlmostEqual(issue['uncovered_at_mm'][1], 40)
        slab(p, 'inlay', 35, 135, 20, 60)
        self.issues(p)

    def test_overlapping_tops_cannot_double_count_support(self):
        p = plan()
        del p['layout']['source']
        slab(p, 'west', -300, 20)
        slab(p, 'east', -20, 280)
        gap, overlap = self.issues(p, 'unsupported_pick', 'static_overlap')
        self.assertAlmostEqual(gap['uncovered_mm2'], 8000)
        self.assertEqual(overlap['objects'], ['west', 'east'])
        self.assertAlmostEqual(overlap['depth_mm'], 40)

    def test_identical_tables_overlap_even_with_full_pick_support(self):
        p = plan()
        p['layout']['other'] = deepcopy(p['layout']['source'])
        issue, = self.issues(p, 'static_overlap')
        self.assertEqual(issue['objects'], ['source', 'other'])
        self.assertEqual(issue['at_mm'], [-2150, 0, 175])
        self.assertEqual(issue['depth_mm'], 350)
        self.assertIs(issue['approximate'], False)

    def test_step_partial_contact_is_advisory_but_no_support_is_definite(self):
        p = plan('cad/cad')
        p['layout']['source']['pose'][0] += 160
        partial, = self.issues(p, 'unsupported_pick')
        self.assertIs(partial['approximate'], True)
        del p['layout']['source']
        floating, = self.issues(p, 'unsupported_pick')
        self.assertIs(floating['approximate'], False)

    def test_placed_parts_are_not_fixed_supports_or_fixtures(self):
        p = plan()
        del p['layout']['source']
        scene = Scene(p)
        before = scene.layout_issues()
        scene.place('Panel_1', [-2150, 0, 350])
        scene.place('Panel_2', [-4715, -1240, 350])
        self.assertEqual(scene.layout_issues(), before)

    def test_two_yawed_boxes_touch_then_penetrate_on_one_local_axis(self):
        # 仅长条的短轴能分离。对调记录顺序可检出只用单方局部轴的错误。
        angle = math.radians(37)
        rel = math.radians(37 - 13)
        limit = 20 + 15 * (math.cos(rel) + math.sin(rel))
        for reverse in (False, True):
            p = plan()
            fixture(p, 'corner', [30, 30, 80], [0, 0, 800, 13])
            fixture(p, 'rail', [800, 40, 300], [1000, 2000, 800, 37])
            if reverse:
                p['layout'] = dict(reversed(p['layout'].items()))
            for gap in (0.1, 0, -0.0001):
                with self.subTest(reverse=reverse, gap=gap):
                    x = 1000 - (limit + gap) * math.sin(angle)
                    y = 2000 + (limit + gap) * math.cos(angle)
                    p['layout']['corner']['pose'][:2] = [x, y]
                    if gap >= 0:
                        self.issues(p)
                        continue
                    issue, = self.issues(p, 'static_overlap')
                    self.assertIs(issue['approximate'], False)
                    self.assertEqual(set(issue['objects']), {'corner', 'rail'})
                    self.assertAlmostEqual(issue['depth_mm'], -gap)
                    # 偏心相交时，两中心的中点可能落在相交区域外。
                    for name in issue['objects']:
                        cx, cy, _, yaw = p['layout'][name]['pose']
                        w, d, _ = p['assets'][name]
                        u, v, z = issue['at_mm']
                        c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
                        self.assertLess(abs((u - cx) * c + (v - cy) * s), w / 2)
                        self.assertLess(abs((v - cy) * c - (u - cx) * s), d / 2)
                        self.assertAlmostEqual(z, 760)

    def test_stand_top_touch_and_sub_millimetre_depth(self):
        p = plan()
        p['layout']['picker']['pose'][2] = 510
        fixture(p, 'shelf', [400, 400, 100], [-4194.5, -16, 610, 30])
        self.issues(p)
        p['layout']['shelf']['pose'][2] -= 0.0001
        issue, = self.issues(p, 'static_overlap')
        self.assertEqual(issue['objects'], ['picker_stand', 'shelf'])
        self.assertAlmostEqual(issue['depth_mm'], 0.0001)
        self.assertIs(issue['approximate'], False)

    def test_two_robot_stands_touch_then_overlap(self):
        p = plan('dual')
        p['layout']['picker']['pose'] = [900, 950, 100, 37]
        self.issues(p)
        p['layout']['picker']['pose'][0] -= 0.0001
        issue, = self.issues(p, 'static_overlap')
        self.assertEqual(issue['objects'], ['picker_stand', 'sprayer_stand'])
        self.assertEqual(issue['depth_mm'], 0.0001)
        self.assertIs(issue['approximate'], False)

    def test_guide_envelopes_warn_once_per_pair_without_hiding_solids(self):
        p = plan('dual')
        fixture(p, 'platform', [20, 400, 250], [1950, 0, 1025, 0])
        self.issues(p)
        p['assets']['platform'][1] = 550
        p['layout']['platform']['pose'][2] = 775
        issue, = self.issues(p, 'static_overlap')
        self.assertEqual(issue['objects'], ['infeed', 'platform'])
        self.assertIs(issue['approximate'], True)
        fixture(p, 'lip', [20, 40, 100], [1950, 0, 775, 0])
        issues = self.issues(p, *(['static_overlap'] * 3))
        self.assertEqual([i['approximate'] for i in issues], [False, True, True])
        self.assertEqual(issues[0]['objects'], ['platform', 'lip'])


class NativeVolumes(unittest.TestCase):
    def test_world_snapshot_and_support_faces(self):
        p = plan('relay')
        original = deepcopy(p)
        scene = Scene(p)
        report = scene.describe()
        self.assertEqual(json.loads(json.dumps(report, allow_nan=False)), report)
        self.assertEqual(report['units'], dict(length='m', angle='rad'))
        self.assertEqual(report['robots']['picker']['pose'], [-4.1945, -0.016, 0, 0])
        self.assertEqual(report['movers']['tool']['size'], [0.45, 0.3, 0.18])
        objects = {obj['name']: obj for obj in report['objects']}
        self.assertEqual(set(objects), {'source', 'buffer', 'tray'})
        for name, x, y in [('source', -2150, 0), ('buffer', -4427, 1237), ('tray', -4715, -1240)]:
            with self.subTest(name=name):
                self.assertEqual(objects[name]['pose'], [x / 1000, y / 1000, 0.175, 0])
                start = [x, y, 1000]
                self.assertIsNone(scene.sweep('piece', start, [x, y, 600]))
                hit = scene.sweep('piece', start, [x, y, 599])
                self.assertEqual(hit['obstacle'], name)
                self.assertAlmostEqual(hit['fraction'], 400 / 401)
                self.assertAlmostEqual(hit['at_mm'][2], 600)
                self.assertIs(hit['approximate'], False)
        self.assertEqual(scene.describe(), report)
        objects['tray']['pose'][0] = 0
        self.assertNotEqual(scene.describe(), report)
        self.assertEqual(p, original)

    def test_thin_baffle_between_clear_endpoints_in_both_directions(self):
        p = plan()
        fixture(p, 'far', [2, 40, 100], [9100, 0, 1030, 0])
        fixture(p, 'foil', [0.02, 30, 100], [2876.125, 0, 1030, 0])
        scene = Scene(p)
        a, b = [0, 0, 1000], [10000, 0, 1000]
        for pt in (a, b):
            self.assertIsNone(scene.sweep('nozzle', pt, pt))
        forward = scene.sweep('nozzle', a, b)
        self.assertEqual(forward['obstacle'], 'foil')
        self.assertIs(forward['approximate'], False)
        self.assertAlmostEqual(forward['fraction'], 2876.115 / 10000)
        self.assertAlmostEqual(forward['at_mm'][0], 2876.115)
        backward = scene.sweep('nozzle', b, a)
        self.assertEqual(backward['obstacle'], 'far')
        self.assertAlmostEqual(backward['at_mm'][0], 9101)
        self.assertEqual(scene.sweep('link', a, b), dict(forward, approximate=True))
        self.assertIsNone(scene.sweep('link', a, b, certain_only=True))

    def test_tool_and_piece_extend_in_opposite_directions(self):
        p = plan()
        fixture(p, 'high', [20, 20, 40], [1000, 159, 1175, 0])
        fixture(p, 'low', [20, 20, 40], [1500, 209, 780, 0])
        scene = Scene(p)
        a, b = [0, 0, 1000], [2000, 0, 1000]
        self.assertIsNone(scene.sweep('nozzle', a, b))
        for kind, name, x, tangent in [('piece', 'low', 1190, 1030), ('tool', 'high', 765, 955)]:
            with self.subTest(kind=kind):
                hit = scene.sweep(kind, a, b)
                self.assertEqual(hit['obstacle'], name)
                self.assertAlmostEqual(hit['at_mm'][0], x)
                self.assertEqual(hit['at_mm'][2], 1000)
                self.assertIsNone(scene.sweep(kind, [0, 0, tangent], [2000, 0, tangent]))

    def test_yawed_fixture_requires_both_sets_of_horizontal_axes(self):
        p = plan()
        p['frames']['outer'] = dict(parent='world', pose=[1000, 500, 100, 90])
        p['frames']['inner'] = dict(parent='outer', pose=[300, 100, 50, -22])
        fixture(p, 'tilted', [800, 20, 300], [0, 0, 350, -31], 'inner')
        scene = Scene(p)
        angle = math.radians(37)
        c, s = math.cos(angle), math.sin(angle)
        obj = next(o for o in scene.describe()['objects'] if o['name'] == 'tilted')
        self.assertEqual(obj['pose'], [0.9, 0.8, 0.35, angle])

        def along_normal(d):
            return [900 - d * s, 800 + d * c, 400]

        # 沿挡板短轴逼近，世界轴包围盒会过早报碰。
        edge = 10 + 300 * s + 200 * c
        a, b = along_normal(1000), along_normal(-1000)
        self.assertIsNone(scene.sweep('piece', a, along_normal(edge)))
        self.assertAlmostEqual(scene.sweep('piece', a, b)['fraction'], (1000 - edge) / 2000)
        self.assertAlmostEqual(scene.sweep('nozzle', a, b)['fraction'], 0.495)
        # 在挡板最右角外擦过，仅沿挡板局部轴膨胀会误报。
        x, y = 900 + 400 * c + 10 * s + 300, 800 + 400 * s - 10 * c
        self.assertIsNone(scene.sweep('piece', [x, y - 20, 400], [x, y + 20, 400]))
        self.assertEqual(scene.sweep('piece', [x - 1, y, 400], [x, y, 400])['fraction'], 0)

    def test_open_intervals_require_simultaneous_xyz_overlap(self):
        p = plan()
        fixture(p, 'brick', [100] * 3, [150, 150, 200, 0])
        scene = Scene(p)
        for a, b in [
            ([0, 0, 150], [300, 150, 150]),
            ([0, 150, 0], [300, 150, 150]),
            ([100, 150, 150], [0, 150, 150]),
            ([100, 150, 150], [100, 150, 150]),
        ]:
            with self.subTest(a=a, b=b):
                self.assertIsNone(scene.sweep('nozzle', a, b))
        hit = scene.sweep('nozzle', [0, 150, 0], [300, 150, 151])
        self.assertAlmostEqual(hit['fraction'], 100 / 151)
        inside = [150] * 3
        self.assertEqual(scene.sweep('nozzle', inside, inside)['fraction'], 0)
        self.assertAlmostEqual(scene.sweep('nozzle', [100, 150, 150], inside)['fraction'], 0)

    def test_placed_piece_stack_and_side_interference(self):
        scene = Scene(plan())
        scene.place('Panel_1', [1000, 0, 600])
        self.assertIsNone(scene.sweep('tool', [1000, 0, 900], [1000, 0, 600]))
        self.assertIsNone(scene.sweep('piece', [1000, 0, 900], [1000, 0, 850]))
        for kind, y, z, x in [('piece', 400, 600, 400), ('tool', 350, 550, 475)]:
            with self.subTest(kind=kind):
                self.assertIsNone(scene.sweep(kind, [0, y, z], [2000, y, z]))
                hit = scene.sweep(kind, [0, y - 1, z], [2000, y - 1, z])
                self.assertEqual(hit['obstacle'], 'Panel_1')
                self.assertAlmostEqual(hit['at_mm'][0], x)
                self.assertIs(hit['approximate'], False)
        scene.place('Panel_1', [2500, 0, 600])
        self.assertIsNone(scene.sweep('piece', [0, 0, 600], [1500, 0, 600]))
        scene.remove('Panel_1')
        self.assertIsNone(scene.sweep('piece', [0, 0, 600], [3500, 0, 600]))

    def test_guide_surface_contact_and_risk_envelopes(self):
        p = plan('dual')
        scene = Scene(p)
        pro = p['process']
        self.assertIsNone(scene.sweep('piece', pro['feed'], pro['paint']))
        self.assertIsNone(scene.sweep('piece', pro['paint'], pro['pick']))
        self.assertIsNone(scene.sweep('piece', pro['pick'], [-2150, 0, 1375]))
        self.assertIsNone(scene.sweep('nozzle', [-2150, 0, 775], [1950, 0, 775]))
        self.assertIsNone(scene.sweep('nozzle', [480, 0, 1000], [480, 0, 0]))
        for kind, a, b, name in [
            ('piece', pro['pick'], [-2150, 0, 1015], 'outfeed'),
            ('nozzle', [1950, 0, 900], [1950, 280, 900], 'infeed'),
        ]:
            hit = scene.sweep(kind, a, b)
            self.assertEqual(hit['obstacle'], name)
            self.assertIs(hit['approximate'], True)
            self.assertIsNone(scene.sweep(kind, a, b, certain_only=True))

    def test_certain_only_finds_first_solid_beyond_guide_warning(self):
        p = plan('dual')
        fixture(p, 'later', [100, 20, 100], [1950, 850, 950, 0])
        fixture(p, 'baffle', [100, 20, 100], [1950, 610, 950, 0])
        scene = Scene(p)
        a, b = [1950, 0, 900], [1950, 1000, 900]
        warning = scene.sweep('nozzle', a, b)
        self.assertEqual(warning['obstacle'], 'infeed')
        self.assertIs(warning['approximate'], True)
        self.assertAlmostEqual(warning['fraction'], 0.2)
        certain = scene.sweep('nozzle', a, b, certain_only=True)
        self.assertEqual(certain['obstacle'], 'baffle')
        self.assertIs(certain['approximate'], False)
        self.assertAlmostEqual(certain['fraction'], 0.6)
        self.assertAlmostEqual(certain['at_mm'][1], 600)
        self.assertEqual(scene.sweep('nozzle', a, b, certain_only=False), warning)
        with self.assertRaises(TypeError):
            scene.sweep('nozzle', a, b, True)

    def test_convey_hits_baffle_at_the_leading_edge(self):
        p = plan('shared')
        fixture(p, 'stopper', [1, 50, 50], [1200, 180, 850, 0])
        hit = Scene(p).sweep('piece', p['process']['feed'], p['process']['paint'])
        self.assertEqual(hit['obstacle'], 'stopper')
        self.assertIs(hit['approximate'], False)
        self.assertAlmostEqual(hit['at_mm'][0], 1500.5)

    def test_stand_stays_world_aligned_and_unknown_library_is_pending(self):
        p = plan('dual')
        p['layout']['sprayer']['pose'][3] = 45
        fixture(p, 'spare', 'Equipment/Unknown', [350, 950, 500, 0])
        scene = Scene(p)
        self.assertIn('spare', ' '.join(scene.describe()['pending']))
        a, b = [620, 1220, 500], [620, 1220, 255]
        self.assertIsNone(scene.sweep('tool', a, b))
        hit = scene.sweep('tool', a, [620, 1220, 200])
        self.assertEqual(hit['obstacle'], 'sprayer_stand')
        self.assertIs(hit['approximate'], False)
        self.assertAlmostEqual(hit['at_mm'][2], 255)

    def test_step_bounds_remain_advisory_when_placed_or_moving(self):
        p = plan('cad/cad')
        scene = Scene(p)
        a, b = [-2150, 0, 600], [-2150, 0, 590]
        self.assertIs(scene.sweep('piece', a, b)['approximate'], True)
        self.assertIsNone(scene.sweep('piece', a, b, certain_only=True))
        scene.place('Panel_1', a)
        self.assertIs(scene.sweep('tool', a, b)['approximate'], True)
        self.assertIsNone(scene.sweep('tool', a, b, certain_only=True))
        end = [-2150, 0, 300]
        self.assertIs(scene.sweep('tool', b, end)['approximate'], True)
        certain = scene.sweep('tool', b, end, certain_only=True)
        self.assertEqual(certain['obstacle'], 'source')
        scene.remove('Panel_1')
        self.assertEqual(scene.sweep('tool', b, end), certain)
        p['assets']['tool'] = dict(p['assets']['block'], size=[450, 300, 180])
        step_tool = Scene(p)
        self.assertIs(step_tool.sweep('tool', b, end)['approximate'], True)
        self.assertIsNone(step_tool.sweep('tool', b, end, certain_only=True))

    def test_invalid_kind_and_points(self):
        scene = Scene(plan())
        with self.assertRaises(ValueError):
            scene.sweep('unknown', [0] * 3, [1] * 3)
        for xyz in ([1, 2], [1, 2, math.nan], [True, 2, 3], [3, math.inf, 5]):
            with self.subTest(xyz=xyz), self.assertRaises(ValueError):
                scene.sweep('tool', [0] * 3, xyz)
