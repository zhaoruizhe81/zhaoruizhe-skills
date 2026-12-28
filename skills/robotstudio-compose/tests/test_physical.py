import math
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import physical
from compile_plan import poses
from planning import load


GREY = '#D3D3D3'
BLUE = '#245DB1'


def pose(xyz, quat=(1, 0, 0, 0)):
    return dict(xyz=list(xyz), quat=list(quat))


def panel(number, xyz, color=GREY):
    return dict(id=f'Panel_{number}', pose=pose(xyz), visible=True, color=color)


class Stack(unittest.TestCase):
    def setUp(self):
        self.plan = load(ROOT / 'examples/dual.json')
        self.world = poses(self.plan)
        self.panels = {}
        for i in range(8):
            x, y, z, _ = self.world['left' if i < 4 else 'right']
            item = panel(i+1, [x + (-320 if i % 2 == 0 else 320), y, z + (i % 4 // 2 + 1)*250])
            self.panels[item['id']] = item

    def check(self):
        return physical.check_stack(self.plan, self.world, self.panels)

    def test_vertical_overlap_inside_each_slot_tolerance(self):
        for n, dz in [(0, 14), (2, -14)]:
            actual = self.panels[f'Panel_{n+1}']['pose']
            actual['xyz'][2] += dz
            self.assertLess(physical.slot_error(self.plan, self.world, 'left', n, actual)['error_mm'], 15)
        with self.assertRaisesRegex(ValueError, r'(?=.*Panel_1)(?=.*Panel_3)(?=.*重叠)(?=.*28)'):
            self.check()

    def test_contact_and_roundoff(self):
        self.panels['Panel_1']['pose']['xyz'][2] += .002
        self.panels['Panel_3']['pose']['quat'][0] = -1
        result = self.check()
        self.assertEqual(result['parts'], 8)
        self.assertEqual(result['pairs'], 28)
        self.assertAlmostEqual(result['max_gap_mm'], .002)

    def test_support_and_bounds(self):
        for key, axis, delta, reason in [('Panel_1', 2, -2, '托盘'), ('Panel_3', 2, 2, '层间'),
                                         ('Panel_3', 1, 10, '支撑'), ('Panel_2', 0, 21, '越界')]:
            with self.subTest(key=key, reason=reason), self.assertRaisesRegex(ValueError, reason):
                xyz = self.panels[key]['pose']['xyz']
                xyz[axis] += delta
                try:
                    self.check()
                finally:
                    xyz[axis] -= delta

    def test_world_overlap_across_trays(self):
        self.world['right'][1] = self.world['left'][1] + 399
        for i in range(5, 9):
            self.panels[f'Panel_{i}']['pose']['xyz'][1] = self.world['right'][1]
        with self.assertRaisesRegex(ValueError, r'(?=.*Panel_1)(?=.*Panel_5)(?=.*重叠)'):
            self.check()

    def test_historical_precision_does_not_hide_tilt_or_missing_pose(self):
        self.panels['Panel_1']['pose']['quat'] = [math.cos(.001), math.sin(.001), 0, 0]
        with self.assertRaisesRegex(ValueError, '倾斜'):
            self.check()
        del self.panels['Panel_1']['pose']['quat']
        with self.assertRaisesRegex(ValueError, 'Panel_1'):
            self.check()

    def test_interleaved_batches_share_columns(self):
        self.plan['process']['batches'] = [dict(count=2, tray=tray, color=BLUE)
                                           for tray in ['left', 'right', 'left', 'right']]
        for i in (3, 4):
            a, b = self.panels[f'Panel_{i}'], self.panels[f'Panel_{i+2}']
            a['pose'], b['pose'] = b['pose'], a['pose']
        self.assertEqual(self.check()['contacts'][4]['support'], 'Panel_1')

    def test_rotated_tray_and_actual_corners(self):
        self.plan['process']['batches'] = [dict(tray='left', count=1, color=BLUE)]
        self.plan['layout']['left']['grid'] = [1, 1, 1]
        self.world['left'][3] = 90
        self.plan['assets']['deck'] = [400, 600, 350]
        self.panels = {'Panel_1': panel(1, [-4395, -1240, 600])}
        self.check()
        half = math.radians(.5)
        self.panels['Panel_1']['pose']['quat'] = [math.cos(half), 0, 0, math.sin(half)]
        with self.assertRaisesRegex(ValueError, '越界'):
            self.check()


def trace(via=(), *, spray=None):
    """Each sample is 200 ms. The fixture is independent of production target generation."""
    dual = spray is not None
    number = 2 if spray is False else 1
    color = BLUE if spray else GREY
    item = panel(number, [-300, 0, 100], color)
    p = load(ROOT / 'examples' / ('variant.json' if dual else 'single.json'))
    p['assets']['block'] = [100, 60, 50]
    p['layout']['picker']['pose'] = [-150, -300, 0, 0]
    p['layout']['picker']['frame'] = 'world'
    for name, x in [('tray', -300), ('table1', -100), ('table2', -200)]:
        p['layout'][name] = dict(asset='deck', frame='world', pose=[x, 0, 50, 0])
    p['layout']['tray'].update(grid=[1, 1, 1], pitch=[120, 80])
    batch = dict(color=color, tray='tray', count=1)
    pro = p['process']
    pro.update(pick=[0, 0, 100], clear=200, batches=[batch])
    if via:
        p['cases'][-1]['via'] = list(via)
    if dual:
        pro.update(feed=[600, 0, 100], paint=[400, 0, 100], travel_ms=[1000, 2000], stroke=120, gap=80)
    if spray is False:
        batch['spray'] = False
        pro['batches'].insert(0, dict(color=BLUE, tray='left', count=1))

    frames = []
    tasks = {'PickVC/T_ROB1': 'Started'}
    signals = dict(PickReady=0, Vacuum=0, PickDone=0, CompletedCount=number-1)
    if dual:
        signals.update(SprayReady=0, SprayOn=0, SprayDone=0)
        tasks['PaintVC/T_ROB1'] = 'Started' if spray else 'Stopped'
    nozzle = 460
    shade = GREY

    def sample(x, z=100, tool=(0, 0, 200), **changes):
        signals.update(changes)
        frame = dict(ms=len(frames)*200, id=item['id'], tasks=tasks.copy(), signals=signals.copy(),
                     color=shade, part=pose([x, 0, z]), tool=pose(tool), tcp=pose(tool, [0, 0, 1, 0]))
        if dual:
            frame['nozzle'] = pose([nozzle, 0, 180], [0, 0, 1, 0])
        frames.append(frame)

    if dual:
        for x in range(600, 400, -40):
            sample(x)
        if spray:
            sample(400, SprayReady=1)
            shade = color
            for nozzle in range(460, 339, -30):
                sample(400, SprayOn=1)
            sample(400, SprayOn=0)
            sample(400, SprayDone=1, SprayReady=0)
        else:
            sample(400)
        for x in range(360, 0, -40):
            sample(x, SprayDone=0)
    sample(0, PickReady=1)
    current = 0
    for target in [*via, 'tray']:
        sample(current, tool=(current, 0, 100), Vacuum=1)
        sample(current, 200, (current, 0, 200))
        dest = p['layout'][target]['pose'][0]
        for current in range(current-100, dest-1, -100):
            sample(current, 200, (current, 0, 200))
        sample(current, tool=(current, 0, 100), Vacuum=0)
        sample(current, tool=(current, 0, 200))
        sample(current, tool=(current, 0, 200))
    sample(current, tool=(current, 0, 200), PickDone=1, PickReady=0)
    sample(current, tool=(current, 0, 200), PickDone=0, CompletedCount=number)
    return p, item, frames


def check(p, item, frames, case='release', tray='tray', slot=0, *, legacy=True):
    cases = {c['expect']: c for c in p['cases']}
    return physical.check_piece(p, poses(p), tray, slot, item['color'], item, frames,
                                cases[case], cases['release'], legacy=legacy)


class Transfer(unittest.TestCase):
    def test_done_requires_running_controller_and_hold(self):
        p, item, frames = trace()
        frames[-2]['tasks']['PickVC/T_ROB1'] = 'Stopped'
        with self.assertRaisesRegex(ValueError, 'PickDone.*Stopped'):
            check(p, item, frames)
        frames[-2]['tasks']['PickVC/T_ROB1'] = 'Started'
        frames[-1]['ms'] = frames[-2]['ms'] + 72
        with self.assertRaisesRegex(ValueError, '应答保持过短'):
            check(p, item, frames)

    def test_dotnet_time(self):
        from evidence import started_at
        self.assertEqual(started_at('2026-12-26T18:12:50.1740286Z').microsecond, 174028)
        with self.assertRaises(ValueError):
            started_at('2026-12-99T18:12:50.1740286Z')

    def test_teleport_with_coherent_tool(self):
        p, item, frames = trace()
        for key in ('tool', 'tcp', 'part'):
            frames[3][key]['xyz'][0] += 10000
        with self.assertRaisesRegex(ValueError, '路径'):
            check(p, item, frames)

    def test_follow_distinct_from_path(self):
        p, item, frames = trace()
        frames[3]['part']['xyz'][1] += 40
        with self.assertRaisesRegex(ValueError, '随动'):
            check(p, item, frames)

    def test_synchronous_velocity_and_rotation(self):
        for kind in ('clock', 'rotation'):
            p, item, frames = trace()
            if kind == 'clock':
                for f in frames:
                    f['ms'] *= .8
            else:
                for key in ('part', 'tool'):
                    frames[3][key]['quat'] = [0, 0, 0, 1]
                frames[3]['tcp']['quat'] = [0, 1, 0, 0]
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, '路径'):
                check(p, item, frames)

    def test_direct_and_via(self):
        for via in [(), ('table1',), ('table1', 'table2')]:
            with self.subTest(via=via):
                p, item, frames = trace(via)
                row = check(p, item, frames)
                self.assertEqual([leg['to'] for leg in row['transfers']], [*via, 'tray'])
                self.assertEqual((row['release_count'], row['completed_count']), (len(via)+1, 1))
                self.assertEqual(row['grip_ms'], 200)
                self.assertEqual(row['release_ms'], frames[-5]['ms'])
                self.assertEqual(row['elapsed_ms'], frames[-1]['ms'])

    def test_via_is_mandatory_and_ordered(self):
        p, item, frames = trace()
        p['cases'][-1]['via'] = ['table1']
        with self.assertRaisesRegex(ValueError, 'table1'):
            check(p, item, frames)
        p, item, frames = trace(('table1', 'table2'))
        p['cases'][-1]['via'].reverse()
        with self.assertRaisesRegex(ValueError, 'table2'):
            check(p, item, frames)

    def test_via_failures(self):
        for kind, reason in [('no-release', 'Vacuum'), ('no-clear', '撤离'), ('drift', '移动'),
                             ('substitute', 'Panel_2'), ('early-count', 'CompletedCount'),
                             ('low', '抬升'), ('lost', 'Vacuum'), ('no-count', 'CompletedCount'),
                             ('slide', '移动'), ('missed-grip', '吸附位置')]:
            p, item, frames = trace(('table1',))
            if kind == 'no-release':
                for f in frames[4:7]:
                    f['signals']['Vacuum'] = 1
            if kind == 'no-clear':
                for f in frames[5:7]:
                    for key in ('tcp', 'tool'):
                        f[key]['xyz'][2] = 100
            if kind == 'drift':
                frames[6]['part']['xyz'][1] += 3
            if kind == 'slide':
                for f in frames[5:8]:
                    f['part']['xyz'][1] += 4
            if kind == 'missed-grip':
                for key in ('tool', 'tcp'):
                    frames[7][key]['xyz'][1] += 20
            if kind == 'substitute':
                frames[7]['id'] = 'Panel_2'
            if kind == 'early-count':
                frames[4]['signals']['CompletedCount'] = 1
            if kind == 'low':
                for f in frames[2:4]:
                    for key in ('part', 'tool', 'tcp'):
                        f[key]['xyz'][2] = 110
            if kind == 'lost':
                frames[9]['signals']['Vacuum'] = 0
            if kind == 'no-count':
                frames[-1]['signals']['CompletedCount'] = 0
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, reason):
                check(p, item, frames)


class Paint(unittest.TestCase):
    def test_mixed_batches(self):
        for sprayed in (True, False):
            p, item, frames = trace(spray=sprayed)
            result = check(p, item, frames, 'spray')
            self.assertIs(result['sprayed'], sprayed)
            self.assertEqual(result['travel_ms'], [1000, 2000])
            self.assertEqual(result['elapsed_ms'], 4400 if sprayed else 3000)
            self.assertFalse(result['pending'])
            self.assertEqual(check(p, item, frames)['color'], BLUE if sprayed else GREY)

    def test_skip_still_checks_two_belts_no_paint_or_color(self):
        for kind in ('SprayReady', 'SprayOn', 'SprayDone', 'color', 'feed', 'out'):
            p, item, frames = trace(spray=False)
            if kind == 'color':
                frames[3]['color'] = BLUE
            elif kind == 'feed':
                frames = frames[5:]
            elif kind == 'out':
                frames[8]['part']['xyz'][0] -= 35
            else:
                frames[3]['signals'][kind] = 1
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                check(p, item, frames, 'spray')

    def test_skip_handover_between_samples(self):
        p, item, frames = trace(spray=False)
        del frames[5]
        self.assertEqual(check(p, item, frames, 'spray')['travel_ms'], [1000, 2000])

    def test_exchange_can_finish_before_outfeed(self):
        p, item, frames = trace(spray=True)
        frames[13]['signals']['SprayDone'] = 1
        with self.assertRaisesRegex(ValueError, '复位前提前出料'):
            check(p, item, frames, 'spray', legacy=False)
        frames[13]['signals']['SprayDone'] = 0
        # 新站等 SprayDone 复位再启动滚筒，旧站的滚筒可在 Ready 下降沿启动。
        stop = frames[12]
        frames.insert(13, dict(stop, signals=dict(stop['signals'], SprayDone=0)))
        for i, f in enumerate(frames):
            f['ms'] = i*200
        self.assertEqual(check(p, item, frames, 'spray', legacy=False)['travel_ms'], [1000, 2000])
        frames[12]['signals']['SprayDone'] = 0
        with self.assertRaisesRegex(ValueError, 'SprayDone'):
            check(p, item, frames[:13], 'spray')

    def test_delayed_reset(self):
        p, item, frames = trace(spray=True)
        for f in frames[13:19]:
            f['signals']['SprayDone'] = 1
        with self.assertRaisesRegex(ValueError, 'SprayDone.*复位'):
            check(p, item, frames, 'spray')

    def test_declared_delays_and_sweep_speed(self):
        p, item, frames = trace(spray=True)
        p['controllers']['spray']['actions'] = [
            dict(id='open', op='set', signal='doSpray', value=1),
            dict(id='coat', op='linear', point='end', speed=300),
            dict(id='close', op='set', signal='doSpray', value=0),
            dict(id='done', op='set', signal='doDone', value=1),
            dict(id='hold', op='delay', ms=1000),
            dict(id='reset', op='set', signal='doDone', value=0)]
        p['process']['actions'] = [
            dict(id='feed', op='convey', segment='feed'), dict(id='spray', op='exchange', task='spray'),
            dict(id='dry', op='delay', ms=400), dict(id='out', op='convey', segment='transfer'),
            dict(id='take', op='exchange', task='pick'), dict(id='finish', op='complete')]
        stop = frames[12]
        frames[13:13] = [dict(stop, signals=dict(stop['signals'], SprayDone=int(i < 5))) for i in range(1, 8)]
        for i, f in enumerate(frames):
            f['ms'] = i*200 - min(4, max(0, i-6))*100
        self.assertEqual(check(p, item, frames, 'spray', legacy=False)['travel_ms'], [1000, 2000])

    def test_nozzle_in_rotated_part_frame(self):
        p, item, frames = trace(spray=True)
        root = math.sqrt(.5)
        for f in frames[:23]:
            f['part']['quat'] = [root, 0, 0, root]
            x = f['nozzle']['xyz'][0]
            f['nozzle']['xyz'] = [400, x-400, 180]
        self.assertAlmostEqual(check(p, item, frames, 'spray')['coverage_mm'], 120)

    def test_nozzle_needs_interior_sample(self):
        p, item, frames = trace(spray=True)
        p['process']['stroke'] = 60
        frames[6]['nozzle']['xyz'][0] = 430
        frames[10]['nozzle']['xyz'][0] = 370
        del frames[7:10]
        for f in frames[7:]:
            f['ms'] -= 400
        with self.assertRaisesRegex(ValueError, '途中'):
            check(p, item, frames, 'spray')

    def test_measured_nozzle_and_gun_cannot_disagree(self):
        p, item, frames = trace(spray=True)
        c = math.sqrt(3)/2
        for f in frames:
            x, y, z = f['nozzle']['xyz']
            f['gun'] = pose([x+59/2-204*c, y, z+59*c+204/2], [.5, 0, c, 0])
        self.assertTrue(check(p, item, frames, 'spray')['nozzle_measured'])
        for f in frames:
            f['gun']['xyz'][0] += 1000
        with self.assertRaisesRegex(ValueError, '喷枪'):
            check(p, item, frames, 'spray')

    def test_transport_timing_and_pick_wait(self):
        for kind, reason in [('start', '进料'), ('time', '进料'), ('speed', '速度'), ('out', '出料'),
                             ('handover', '交接|喷涂位'), ('wait', '取件'), ('compressed', '进料')]:
            p, item, frames = trace(spray=True)
            if kind == 'start':
                frames = frames[5:]
            if kind == 'time':
                p['process']['travel_ms'][0] *= 2
            if kind == 'speed':
                frames[2]['part']['xyz'][0] += 35
            if kind == 'out':
                p['process']['travel_ms'][1] *= 2
            if kind == 'handover':
                frames[5]['part']['xyz'][0] += 20
            if kind == 'wait':
                frames[22]['part']['xyz'][0] -= 25
            if kind == 'compressed':
                for i, f in enumerate(frames):
                    f['ms'] = i
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, reason):
                check(p, item, frames, 'spray')

    def test_nozzle_window(self):
        for kind, reason in [('shift', '喷嘴'), ('reverse', '方向'), ('side', '喷嘴'), ('gap', 'gap'),
                             ('short', '覆盖'), ('missing', 'nozzle'), ('backtrack', '方向')]:
            p, item, frames = trace(spray=True)
            on = [f['nozzle']['xyz'] for f in frames if f['signals']['SprayOn']]
            if kind == 'shift':
                for xyz in on:
                    xyz[0] += 1000
            if kind == 'reverse':
                for xyz in on:
                    xyz[0] = 800 - xyz[0]
            if kind == 'side':
                on[2][1] += 50
            if kind == 'gap':
                on[2][2] -= 50
            if kind == 'short':
                for xyz in on:
                    xyz[0] = 400 + (xyz[0]-400) / 2
            if kind == 'missing':
                del frames[8]['nozzle']
            if kind == 'backtrack':
                on[2][0] += 45
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, reason):
                check(p, item, frames, 'spray')


@unittest.skipUnless(os.getenv('RSQ_TEST_NATIVE'), '需要独立运行记录')
class NativePhysical(unittest.TestCase):
    def load_run(self, name, mode):
        p = load(ROOT / 'examples' / (name + '.json'))
        data = load(Path(os.environ['RSQ_TEST_NATIVE']) / name / (mode + '.json'))
        return p, {row['id']: row for row in data['panels']}, data['history']

    def test_all_historical_records(self):
        for name in ('single', 'dual', 'variant'):
            for mode in ('first', 'reopened'):
                with self.subTest(name=name, mode=mode):
                    p, panels, history = self.load_run(name, mode)
                    physical.check_stack(p, poses(p), panels)
                    index = 0
                    for batch in p['process']['batches']:
                        for slot in range(batch['count']):
                            index += 1
                            item = panels[f'Panel_{index}']
                            frames = [f for f in history if f['id'] == item['id']]
                            for case in p['cases']:
                                row = check(p, item, frames, case['expect'], batch['tray'], slot)
                                self.assertLessEqual(row['elapsed_ms'], case['timeout_ms'])
                                if case['expect'] == 'spray':
                                    self.assertIn('nozzle', str(row['pending']))

    def test_historical_counterexamples(self):
        for kind, reason in [('feed', '进料'), ('clock', '进料'), ('gun', '喷嘴|喷枪'),
                             ('reverse', '方向'), ('deviate', '喷嘴|喷枪'), ('jump', '路径')]:
            p, panels, history = self.load_run('dual', 'first')
            item = panels['Panel_1']
            frames = [f for f in history if f['id'] == item['id']]
            on = [f['gun']['xyz'] for f in frames if f['signals']['SprayOn']]
            if kind == 'feed':
                for f in frames:
                    if f['signals']['SprayReady']:
                        break
                    f['part']['xyz'] = p['process']['paint'][:]
            if kind == 'clock':
                for f in history:
                    f['ms'] *= 1163 / 299520
            if kind == 'gun':
                for f in frames:
                    f['gun']['xyz'][0] += 1000
            if kind == 'reverse':
                for xyz in on:
                    xyz[0] = -xyz[0]
            if kind == 'deviate':
                on[len(on)//2][1] += 100
            if kind == 'jump':
                held = [f for f in frames if f['signals']['Vacuum']]
                for key in ('part', 'tool', 'tcp'):
                    held[len(held)//2][key]['xyz'][0] += 10000
            case = 'release' if kind == 'jump' else 'spray'
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, reason):
                check(p, item, frames, case, 'left')

    def test_historical_stack_overlap(self):
        p, panels, _ = self.load_run('dual', 'first')
        panels['Panel_1']['pose']['xyz'][2] += 14
        panels['Panel_3']['pose']['xyz'][2] -= 14
        with self.assertRaisesRegex(ValueError, r'Panel_1.*Panel_3.*重叠'):
            physical.check_stack(p, poses(p), panels)
