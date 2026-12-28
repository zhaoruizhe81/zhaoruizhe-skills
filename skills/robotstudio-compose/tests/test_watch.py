import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from watch import check_watch, validate_watch


def fixture():
    p = dict(layout=dict(picker={}, tray={}, sprayer={}, piece={}),
             controllers=dict(pick=dict(robot='picker'), spray=dict(robot='sprayer')),
             watch=dict(pairs=[['picker', 'tray'], ['sprayer', 'picker']], max_step_deg=5, max_gap_ms=50))
    # Start, four Tick events and Stop. Keep both observations at each coincident boundary.
    w = dict(source='Simulator.Tick', near_miss=0, pairs=[['picker', 'tray'], ['sprayer', 'picker']],
             checks=[6, 6], hits=[0, 0], collisions=[[], []], errors=[], overflow_ms=None,
             ticks=4, start_ms=0, end_ms=100, ms=[0, 0, 20, 50, 100, 100],
             joints_deg=dict(picker=[[0] * 6, '=', [1] * 6, '=', [6] * 6, '='],
                             sprayer=[[3] * 6, '=', '=', [0] * 6, '=', '=']))
    history = [dict(ms=ms, joints_deg=dict(picker=[pick] * 6, sprayer=[spray] * 6))
               for ms, pick, spray in [(0, 0, 3), (45, 1, 3), (100, 6, 0)]]
    return p, dict(watch=w, history=history)


class WatchPlan(unittest.TestCase):
    def test_optional(self):
        validate_watch({})
        self.assertIsNone(check_watch({}, {}))
        self.assertIsNone(check_watch({}, {'watch': None}))
        with self.assertRaises(ValueError):
            validate_watch({'watch': None})

    def test_required_fields_and_limits(self):
        p, _ = fixture()
        validate_watch(p)
        for key in p['watch']:
            spec = p['watch'].copy()
            del spec[key]
            with self.subTest(missing=key), self.assertRaisesRegex(ValueError, key):
                validate_watch(dict(p, watch=spec))
        with self.assertRaises(ValueError):
            validate_watch(dict(p, watch=dict(p['watch'], other=True)))
        for key in ('max_gap_ms', 'max_step_deg'):
            for value in (0, -1, True, '5', None, float('nan'), float('inf'), 10**400):
                with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, key):
                    validate_watch(dict(p, watch=dict(p['watch'], **{key: value})))

    def test_layout_names_and_unordered_duplicates(self):
        p, _ = fixture()
        for pairs in ([], None, ['picker', 'tray'], [['picker']], [['picker', 'tray', 'sprayer']],
                      [['picker', 'piece']], [['Panel_1', 'picker']], [['picker', []]], [['picker', 'picker']],
                      [['picker', 'tray']] * 2, [['picker', 'tray'], ['tray', 'picker']]):
            with self.subTest(pairs=pairs), self.assertRaisesRegex(ValueError, 'pairs'):
                validate_watch(dict(p, watch=dict(p['watch'], pairs=pairs)))

    def test_schema_bounds(self):
        p, _ = fixture()
        pairs = [['picker', f'tray{i}'] for i in range(33)]
        p['layout'].update({b: {} for a, b in pairs})
        p['watch'].update(pairs=pairs[:32], max_step_deg=180, max_gap_ms=500.0)
        validate_watch(p)
        for change in (dict(pairs=pairs), dict(max_step_deg=180.01), dict(max_gap_ms=501), dict(max_gap_ms=1.5)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_watch(dict(p, watch=dict(p['watch'], **change)))


class WatchTrace(unittest.TestCase):
    def test_measured_limits_include_equal_thresholds(self):
        p, data = fixture()
        result = check_watch(p, data)
        self.assertEqual(result['scope'], 'sampled')
        self.assertEqual(result['pairs'], p['watch']['pairs'])
        self.assertEqual((result['start_ms'], result['end_ms'], result['max_gap_ms']), (0, 100, 50))
        self.assertEqual((result['ticks'], result['samples'], result['checks'], result['collisions']), (4, 6, 12, 0))
        self.assertEqual(result['peak_joint_step_deg'], {'picker': 5, 'sprayer': 3})

    def test_single_task_binding(self):
        p, data = fixture()
        p['tasks'] = {'pick': dict(robot='picker', controller='VC')}
        p['controllers'] = {'VC': dict(name='PickVC')}
        del data['watch']['joints_deg']['sprayer']
        for frame in data['history']:
            del frame['joints_deg']['sprayer']
        self.assertEqual(check_watch(p, data)['peak_joint_step_deg'], {'picker': 5})

    def test_one_collision_anywhere_fails_even_at_duplicate_time(self):
        for i in range(2):
            for ms in (0, 20, 100):
                p, data = fixture()
                w = data['watch']
                w['hits'][i] = 1
                w['collisions'][i].append(ms)
                pair = '/'.join(w['pairs'][i])
                with self.subTest(pair=pair, ms=ms), self.assertRaisesRegex(ValueError, f'{pair}.*{ms} ms.*碰撞'):
                    check_watch(p, data)

    def test_dropped_hits_or_pair_checks(self):
        for key, value in [('checks', [6, 5]), ('checks', [True, 6]), ('hits', [0, 1]),
                           ('collisions', [[20], []]), ('pairs', [['picker', 'tray'], ['picker', 'sprayer']]),
                           ('source', 'history'), ('near_miss', 0.1), ('near_miss', False)]:
            p, data = fixture()
            data['watch'][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                check_watch(p, data)

    def test_exception_and_budget_exhaustion(self):
        p, data = fixture()
        w = data['watch']
        w['errors'] = [dict(ms=20, source='sprayer', message='read failed')]
        with self.assertRaisesRegex(ValueError, 'sprayer.*20 ms.*read failed'):
            check_watch(p, data)
        w.update(overflow_ms=0, errors=[], ticks=300000)
        with self.assertRaisesRegex(ValueError, '超限.*0 ms'):
            check_watch(p, data)
        w.update(hits=[1, 2], collisions=[[20], [100]])
        with self.assertRaisesRegex(ValueError, 'picker/tray.*20 ms.*sprayer/picker.*100 ms.*碰撞.*超限'):
            check_watch(p, data)

    def test_raw_trace_requires_all_channels(self):
        p, data = fixture()
        for key in data['watch']:
            w = data['watch'].copy()
            del w[key]
            with self.subTest(missing=key), self.assertRaises(ValueError):
                check_watch(p, dict(data, watch=w))
        for partial in (None, {}, {'watch': None}, data['watch'], {'watch': data['watch']}):
            with self.subTest(partial=partial), self.assertRaises(ValueError):
                check_watch(p, partial)

    def test_history_coverage_and_clock(self):
        p, data = fixture()
        for history in ([], [{}], [{'ms': True}], [{'ms': 0}, {'ms': 101}], [{'ms': 50}, {'ms': 25}]):
            with self.subTest(history=history), self.assertRaisesRegex(ValueError, 'history'):
                check_watch(p, dict(data, history=history))
        for change in [dict(ms=[1, 1, 20, 50, 100, 100], start_ms=1), dict(start_ms=5), dict(end_ms=90),
                       dict(ms=[0, 0, 20, 49.9, 100, 100]), dict(ms=[0, 0, 70, 50, 100, 100]),
                       dict(ms=[0, 0, None, 50, 100, 100]), dict(ms=[0] * 6, end_ms=0), dict(ticks=3),
                       dict(ticks=0, ms=[0, 100]), dict(ticks=True, ms=[0, 50, 100])]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                check_watch(p, dict(data, watch=dict(data['watch'], **change)))

    def test_joint_readings_required_for_each_robot_and_step(self):
        for value in ('=', [], [1] * 7, [False] * 6, [float('inf')] * 6, [float('nan')] * 6, None):
            p, data = fixture()
            data['watch']['joints_deg']['sprayer'][0] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'sprayer'):
                check_watch(p, data)
        for key in ('missing', 'extra', 'short'):
            p, data = fixture()
            joints = data['watch']['joints_deg']
            if key == 'missing':
                del joints['picker']
            elif key == 'extra':
                joints['unknown'] = joints['picker']
            else:
                joints['picker'].pop()
            with self.subTest(key=key), self.assertRaises(ValueError):
                check_watch(p, data)

    def test_transient_joint_excursion_and_full_turn(self):
        for value in (5.00001, -360):
            p, data = fixture()
            data['watch']['joints_deg']['picker'][2][-1] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'picker J6.*20 ms'):
                check_watch(p, data)

    def test_frozen_tick_column_for_either_robot(self):
        for robot in ('picker', 'sprayer'):
            p, data = fixture()
            samples = data['watch']['joints_deg'][robot]
            samples[1:] = ['='] * (len(samples) - 1)
            with self.subTest(robot=robot), self.assertRaisesRegex(ValueError, f'history.*{robot}'):
                check_watch(p, data)

    def test_history_requires_a_complete_snapshot_at_every_time(self):
        for q in (None, '=', [True] * 6, [0] * 5, [float('nan')] * 6):
            p, data = fixture()
            data['history'][1]['joints_deg']['picker'] = q
            with self.subTest(q=q), self.assertRaisesRegex(ValueError, r'history\[1\].*picker'):
                check_watch(p, data)
        for field in ('joints_deg', 'sprayer'):
            p, data = fixture()
            frame = data['history'][1]
            if field == 'joints_deg':
                del frame['joints_deg']
            else:
                del frame['joints_deg']['sprayer']
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, r'history\[1\]'):
                check_watch(p, data)

    def test_order_of_reads_and_coincident_boundary_samples(self):
        p, data = fixture()
        samples = data['watch']['joints_deg']['picker']
        samples[:] = [[-1] * 6, [0] * 6, [1] * 6, [2] * 6, [6] * 6, [7] * 6]
        # At 20 ms the main reader can see either side of the simulator update.
        for pick in (0, 1 + 1e-8, 2):
            data['history'][1] = dict(ms=20, joints_deg=dict(picker=[pick] * 6, sprayer=[3] * 6))
            with self.subTest(pick=pick):
                check_watch(p, data)
        # A match elsewhere in the allowed time gap, or assembled axis by axis, is insufficient.
        for q in ([-1] * 6, [0, 1, 2, 1, 0, 1], [1.01] * 6):
            data['history'][1]['joints_deg']['picker'] = q
            with self.subTest(q=q), self.assertRaisesRegex(ValueError, r'history\[1\].*picker.*20 ms'):
                check_watch(p, data)

    def test_history_endpoints_and_repeated_ms_are_not_skipped(self):
        for index in (0, 1, 2, 3):
            p, data = fixture()
            data['history'].insert(2, dict(ms=45, joints_deg=dict(picker=[1] * 6, sprayer=[0] * 6)))
            check_watch(p, data)
            data['history'][index]['joints_deg']['sprayer'][5] += 0.25
            with self.subTest(index=index), self.assertRaisesRegex(ValueError, rf'history\[{index}\].*sprayer.*J6'):
                check_watch(p, data)

    def test_coincident_reads_cannot_reverse_tick_order(self):
        p, data = fixture()
        data['watch']['ms'][2:4] = [50, 50]
        data['history'][1:2] = [dict(ms=50, joints_deg=dict(picker=[1] * 6, sprayer=[q] * 6))
                                for q in (3, 0)]
        check_watch(p, data)
        data['history'][1:3] = data['history'][2:0:-1]
        with self.assertRaisesRegex(ValueError, r'history\[2\].*sprayer.*50 ms'):
            check_watch(p, data)


@unittest.skipUnless(os.getenv('RSQ_TEST_INTEGRATION'), '需要两轮 Tick 实测记录')
class NativeWatch(unittest.TestCase):
    def test_native_and_frozen(self):
        from planning import load
        plan = load(ROOT / 'examples/cad/cad.json')
        root = Path(os.environ['RSQ_TEST_INTEGRATION']) / 'w'
        for mode in ('first', 'reopened'):
            with self.subTest(mode=mode):
                data = load(root / mode / (mode + '.json'))
                self.assertGreater(check_watch(plan, data)['peak_joint_step_deg']['picker'], 0)
                samples = data['watch']['joints_deg']['picker']
                samples[1:] = ['='] * (len(samples) - 1)
                with self.assertRaisesRegex(ValueError, 'history.*picker'):
                    check_watch(plan, data)
