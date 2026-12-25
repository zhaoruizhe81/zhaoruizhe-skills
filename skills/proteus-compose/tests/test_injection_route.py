"""在真实工程的内存副本中接线、序列化并独立回读，不启动 Proteus。"""

from argparse import Namespace
from collections import defaultdict
from dataclasses import replace
import struct
import unittest

from proteus_compose import injection_binary, inspection, instrument_data as native
from proteus_compose.injection_route import _Grid, _Pin, _Trial, make_router
from proteus_compose.instruments import DEVICES, Instrument, load_plan
from proteus_compose.pipeline import ROOT, digest


BUILD = ROOT / 'build'
BASE = BUILD / 'native/base/f401-native.pdsprj'
KEY = BUILD / '220/e1_key.pdsprj'
COUNTER = BUILD / 'general/out/counter/counter.pdsprj'
MATRIX = BUILD / 'digital/out/matrix/matrix.pdsprj'
BOARD = BUILD / 'stm32/out/board/board.pdsprj'
BLINK = BUILD / 'stm32/out/board_blink/board_blink.pdsprj'
COMBINED = BUILD / 'execution-tools/combined/f401-native.pdsprj'


def instrument(ref='OSC', kind='oscilloscope', **pins):
    mapping = dict.fromkeys(DEVICES[kind][2])
    mapping.update((name, tuple(ep.split('.', 1))) for name, ep in pins.items())
    return Instrument(ref, kind, mapping, {}, None)


def rows(result):
    return result['components'] + result['terminals'] + result['generators']


def groups(endpoints):
    by_net = defaultdict(set)
    for pin, net in endpoints.items():
        by_net[net].add(pin)
    return {frozenset(pins) for pins in by_net.values()}


class InjectionRouteTests(unittest.TestCase):
    def extract(self, project):
        report = {}
        self.assertEqual(inspection.execute(Namespace(command='extract', project=project), report), 0)
        return report['result']

    def check_stream(self, files, after):
        dsn = files['ROOT.DSN']
        scan, sheet, _, _ = injection_binary._read(dsn, files['ROOT.CDB'])
        objects = injection_binary._objects(dsn, scan, sheet)
        tips = {(row['dsnOffset'], pin['slot']): native._point(*pin['tip'])
                for row in rows(after) for pin in row['pins'] if pin['role'] == 'visible'}
        first, ready = {}, []
        for obj in objects:
            if obj.points:
                self.assertEqual(ready.pop(0), (obj.offset, obj.points[0], obj.points[-1]))
                continue
            self.assertFalse(ready, '导线必须紧随第二次引用它的图元，按引脚槽序输出')
            for slot, ptr in enumerate(obj.pointers):
                if ptr:
                    tip = struct.unpack_from('<ii', obj.body, 1) if obj.body[0] == 1 else tips[obj.offset, slot]
                    if ptr in first:
                        ready.append((ptr, first.pop(ptr), tip))
                    else:
                        first[ptr] = tip
        self.assertFalse(first or ready)

    def check_paths(self, before, after):
        def spans(data):
            for wire in data['wires']:
                for a, b in zip(wire['points'], wire['points'][1:]):
                    self.assertNotEqual(a[0] == b[0], a[1] == b[1], (a, b))
                    axis = 0 if a[1] == b[1] else 1
                    yield (axis, a[1 - axis]), sorted((a[axis], b[axis]))

        lines = defaultdict(list)
        for line, (a, b) in spans(after):
            for start, end in lines[line]:
                self.assertFalse(a < end and b > start, f'同向重叠 {line} {(a, b)} {(start, end)}')
            lines[line].append((a, b))
        for line, (a, b) in spans(before):
            cursor = a
            for start, end in sorted(lines[line]):
                if start <= cursor < end:
                    cursor = end
            self.assertGreaterEqual(cursor, b, f'原导线缺失 {line} {(a, b)}')

    def route(self, project, *instruments, positions=None):
        before = self.extract(project)
        files, members = inspection._archive(project)
        router = make_router(before, positions or {})

        def checked(objects, *args):
            router(objects, *args)
            self.assertEqual(len(objects), len({obj.offset for obj in objects if obj.offset}))
            original = {row['dsnOffset'] for row in rows(before)}
            self.assertTrue(all(obj.offset < 0 or obj.offset in original for obj in objects if obj.pins))

        output = injection_binary.inject(files, list(instruments), checked)
        after = inspection._inspect(project, output, members, detailed=True)
        self.assertTrue(after['complete'], after['omissions'])
        self.assertEqual(digest(project), before['source']['sha256'])
        self.check_stream(output, after)
        self.check_paths(before, after)
        expected = {(row['ref'], p['name']): p['net'] for row in rows(before) for p in row['pins']}
        old = before['terminals']
        self.assertEqual([(t['ref'], t['position'], t['properties']) for t in old],
                         [(t['ref'], t['position'], t['properties']) for t in after['terminals'][:len(old)]])
        rails = {('@RAIL', net['rail']): net['id'] for net in before['nets'] if net['rail']}
        added = after['terminals'][len(old):]
        needed = {target for inst in instruments for target in inst.pins.values() if target and target[0] == '@RAIL'}
        self.assertCountEqual((t['properties']['LABEL'] for t in added),
                              ('VDD' if name == 'VCC/VDD' else '' for _, name in needed))
        for terminal in added:
            label = terminal['properties']['LABEL'] or 'GND'
            expected[terminal['ref'], terminal['device']] = rails['@RAIL', before['power']['bindings'][label]]
        for inst, new in zip(instruments, after['components'][len(before['components']):]):
            self.assertEqual(new['device'], DEVICES[inst.kind][0])
            if positions and inst.ref in positions:
                self.assertEqual(new['position'], positions[inst.ref])
            for name, target in inst.pins.items():
                key = new['ref'], name
                if target is None:
                    expected[key] = key
                elif target[0] == '@LOCAL':
                    expected[key] = target
                elif target[0] == '@RAIL':
                    expected[key] = rails[target]
                else:
                    expected[key] = expected[target]
        actual = {(row['ref'], p['name']): p['net'] for row in rows(after) for p in row['pins']}
        self.assertEqual(groups(actual), groups(expected))
        return before, after

    def test_original_plans_at_new_positions(self):
        for name in ('terminal', 'scope', 'i2c-only'):
            with self.subTest(plan=name):
                plan = load_plan(ROOT / f'examples/stm32f401/native/{name}.json')
                self.route(BASE, *plan.instruments)

    def test_only_existing_pin_to_junction_links_may_have_zero_length(self):
        point = (0, 0)
        for key, points in ((-1, (point, point)), (1, (point, point, (1, 0))), (1, (point, (1, 1)))):
            with self.subTest(key=key, points=points), self.assertRaisesRegex(ValueError, '非正交或零长度'):
                _Grid([], [native._wire(key, points)], [])

        wire = native._wire(1, (point, point))
        pins = [_Pin(i, 0, point, 'U') for i in (2, 3)]
        for body in (b'\x10', struct.pack('<Bii', 1, *point)):
            ends = [native._Object(i, body, (1,)) for i in (2, 3)]
            with self.subTest(body=body), self.assertRaisesRegex(ValueError, '导线端点或引用异常'):
                _Trial([*ends, wire], pins, []).ordered()

    def test_both_ends_of_horizontal_and_vertical_wires_including_power_terminal(self):
        for pins in (('RV1.2', 'PWR10.POWER', 'RV1.3', 'U1.PA0'), ('PWR10.POWER', 'RV1.2', 'U1.PA0', 'RV1.3')):
            with self.subTest(pins=pins):
                before, after = self.route(BASE, instrument(**dict(zip('ABCD', pins))))
                self.assertEqual(before['counts']['nets'], after['counts']['nets'])
                new = after['junctions'][len(before['junctions']):]
                self.assertTrue(any(x == -22 and 26 < y < 28 for x, y in (j['position'] for j in new)))
                self.assertTrue(any(y == 23 and -20 < x < 14 for x, y in (j['position'] for j in new)))

    def test_reuse_fourth_slot_on_matrix_branch(self):
        before, after = self.route(MATRIX, instrument(A='K3.2'), positions={'OSC': [-18, 14]})
        self.assertEqual(after['counts']['junctions'], before['counts']['junctions'])
        self.assertEqual(after['counts']['wires'], before['counts']['wires'] + 1)
        self.assertIn([-33, 17], [j['position'] for j in after['junctions'] if len(j['wireOffsets']) == 4])

    def test_fractional_coordinates_and_unused_pin(self):
        before, after = self.route(BASE, instrument(C='U1.PA3'), positions={'OSC': [5.125, 16.125]})
        self.assertEqual(after['counts']['wires'], before['counts']['wires'] + 1)
        self.assertEqual(after['wires'][-1]['points'][-1], [-1.875, 15.125])

    def test_other_packages_bus_channels_and_singletons(self):
        for project, pins in ((KEY, ('U1.P1.0', 'K1.1', 'U1.P0.0/AD0', 'U1.P3.1/TXD')),
                              (COUNTER, ('U2:A.A', 'U1.Q1', 'DISP1.D2', 'U1.Q3')),
                              (BOARD, ('U1.PB12', 'U1.PB13', 'U1.PB14', 'U1.PB15'))):
            with self.subTest(project=project):
                self.route(project, instrument(**dict(zip('ABCD', pins))))

    def test_saved_instruments_with_two_slots_on_one_wire(self):
        self.route(COMBINED, instrument(A='$IVIRTUAL TERMINAL#0016.RTS', B='$II2C DEBUGGER#0017.TRIG',
                                        C='U1.PA2', D='OLED1.SDA'))

    def test_new_rail_terminal_is_reused_and_hidden_slots_stay_empty(self):
        for project, rail, ref, label, hidden in ((KEY, 'VCC/VDD', 'PWR14', 'VDD', 'VCC'),
                                                  (BLINK, 'GND', 'GND1', '', 'VSS')):
            with self.subTest(project=project):
                target = '@RAIL.' + rail
                scope = instrument(A=target, D=target)
                vt = instrument('VT', 'virtualTerminal', RXD=target, RTS='@LOCAL.IO', CTS='@LOCAL.IO')
                before, after = self.route(project, scope, vt)
                net = next(n for n in before['nets'] if n['rail'] == rail)
                self.assertFalse(net['wireOffsets'])
                self.assertEqual(after['power'], before['power'])
                terminal = after['terminals'][-1]
                self.assertEqual((terminal['ref'], terminal['properties']['LABEL']), (ref, label))
                self.assertTrue(terminal['pins'][0]['wireOffset'])
                mcu = next(c for c in after['components'] if c['ref'] == 'U1')
                self.assertIsNone(next(pin for pin in mcu['pins'] if pin['name'] == hidden)['wireOffset'])
                self.assertEqual(next(n for n in after['nets'] if n['rail'] == rail)['terminals'], [ref])

    def test_physical_terminals_and_separate_power_bindings(self):
        before, after = self.route(BASE, instrument(A='PWR1.POWER', B='GND1.GROUND'))
        self.assertEqual(len(before['terminals']), len(after['terminals']))
        _, after = self.route(KEY, instrument(A='@RAIL.VCC/VDD', B='@RAIL.GND', C='PWR1.POWER', D='GND1.GROUND'))
        pins = after['instruments'][-1]['pins']
        self.assertNotEqual(pins['A'], pins['C'])
        self.assertEqual(pins['B'], pins['D'])

    def test_invalid_rail_or_conflicting_binding_is_rejected_before_wiring(self):
        with self.assertRaisesRegex(ValueError, '电源轨'):
            self.route(KEY, instrument(A='@RAIL.OTHER'))
        original = self.extract(KEY)
        original['power']['bindings']['VDD'] = '+5V'
        files, _ = inspection._archive(KEY)
        with self.assertRaisesRegex(ValueError, '绑定'):
            injection_binary.inject(files, [instrument(A='@RAIL.VCC/VDD')], make_router(original, {}))

    def test_multiple_instruments_cross_local_labels_and_repeated_taps(self):
        vt = instrument('VT', 'virtualTerminal', RXD='U1.PA2', TXD='U1.PA3', RTS='@LOCAL.A', CTS='@LOCAL.B')
        debugger = instrument('BUS', 'i2cDebugger', SDA='R4.2', SCL='OLED1.SCL', TRIG='@LOCAL.A')
        scope = instrument(A='@LOCAL.B', B='@LOCAL.A', C='U1.PA2', D='U1.PB6')
        _, result = self.route(BASE, vt, debugger, scope)
        positions = {tuple(row['position']) for row in result['components'][-3:]}
        self.assertEqual(len(positions), 3)

    def test_automatic_first_instrument_reserves_the_next_fixed_position(self):
        auto = instrument(A='U1.PA2')
        fixed = instrument('FIXED', B='U1.PA6')
        _, result = self.route(BASE, auto, fixed, positions={'FIXED': [6, 16]})
        first, second = result['components'][-2:]
        self.assertNotEqual(first['position'], second['position'])

    def test_hidden_unbonded_invalid_and_overlapping_requests(self):
        for target in ('U1.VDD', 'U1.VDDA', 'U1.BAD'):
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, '可见针脚'):
                self.route(BASE, instrument(B=target))
        for at in ([16, 24], [-8, 23], [0, float('nan')], [0, 10**10], [True, 2], [0]):
            with self.subTest(at=at), self.assertRaisesRegex(ValueError, '位置'):
                self.route(BASE, instrument(A='U1.PA0'), positions={'OSC': at})
        with self.assertRaisesRegex(ValueError, '重叠'):
            self.route(BASE, instrument(A='U1.PA2'), instrument('OSC2', B='U1.PA3'),
                       positions={'OSC': [5, 16], 'OSC2': [5, 16]})

    def test_failed_channel_does_not_commit_earlier_splits_or_reserve_ref(self):
        before = self.extract(COUNTER)
        sheet = native._sheet(native._archive(COUNTER)[1])
        original = [replace(obj) for obj in sheet.objects]
        device = sheet.devices['$IOSCILLOSCOPE'][1]
        router = make_router(before, {'OSC': [34, 19]})
        # D 针正对显示器右边界。A 可接，试布 D 失败后仍应能按同一位号单独接 A。
        with self.assertRaisesRegex(ValueError, '布线失败'):
            router(sheet.objects, instrument(A='U1.Q0', D='U1.Q1'), device, 5)
        self.assertEqual(original, sheet.objects)
        router(sheet.objects, instrument(A='U1.Q0'), device, 5)
        self.assertGreater(len(sheet.objects), len(original))
