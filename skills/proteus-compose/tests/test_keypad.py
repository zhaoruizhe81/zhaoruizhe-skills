import unittest
from copy import deepcopy
from pathlib import Path

from proteus_compose import keypad
from proteus_compose.engine import Incomplete
from proteus_compose.manifest import load_manifest
from proteus_compose.scenario import groups
from proteus_compose.signals import CircuitMap
from proteus_compose.simulation import _match_actions
from proteus_compose.ucsim import ports


EXAMPLE = Path(__file__).resolve().parents[1] / 'examples/digital/matrix/manifest.json'


def key(name, at=1, state='pressed'):
    return dict(atMs=at, peripheral='pad', key=name, state=state)


class Matrix(unittest.TestCase):
    def setUp(self):
        self.doc = load_manifest(EXAMPLE)
        mapping = CircuitMap(self.doc)
        self.layout = keypad.layout(mapping.devices['pad'], mapping)

    def events(self, *actions):
        return groups(dict(schemaVersion=2, actions=list(actions), durationMs=10), self.doc)

    def test_shared_row_and_release(self):
        batches = self.events(key('4'), key('5'), key('4', 2, 'released'), key('5', 3, 'released'))
        self.assertEqual(batches[0]['indices'], [0, 1])
        self.assertEqual([b['matrixMasks'] for b in batches], [[32, 32, 0, 0], [0, 32, 0, 0], [0]*4])
        self.assertEqual(self.events(key('0'), key('C'))[0]['matrixMasks'], [144, 0, 0, 0])

    def test_conflict_unknown_and_ghost_keys(self):
        for seq in ([key('0'), key('1'), key('4')], [key('0'), key('0', 2)],
                    [key('0'), key('0', 1, 'released')], [key('A', 1, 'released')], [key('G')],
                    [dict(pin='U1.P1.3', state='low', atMs=2)]):
            with self.subTest(seq=seq), self.assertRaises(ValueError):
                self.events(*seq)

    def test_layout_catches_aliases_and_mixed_ports(self):
        for ep in ('U1.P1.4', 'U1.P3.0'):
            self.doc['peripherals'][0]['columns'][0] = ep
            with self.subTest(ep=ep), self.assertRaises(ValueError):
                CircuitMap(self.doc)

    def test_grid_and_rule(self):
        d = self.doc['peripherals'][0]
        for names in (['Z'], ['1', '1'], '0'):
            with self.assertRaises(ValueError):
                keypad.validate_rule(d, dict(peripheral='pad', fromMs=1, untilMs=2, pressedKeys=names), '/')
        d['keys'][0][1] = '0'
        with self.assertRaises(ValueError):
            keypad.validate_device(d, '/')

    def test_scan_settling_missing_row_and_wrong_column(self):
        d = dict(rows=['a', 'b'], columns=['x'], keys=[['A'], ['B']])
        waves = {'a': [[0, 0], [6, 1]], 'b': [[0, 1], [6, 0]], 'x': [[0, 1], [1, 0], [7, 1]]}
        rule = dict(pressedKeys=['A'])
        self.assertEqual(keypad.evaluate(d, rule, 0, 10, waves)['status'], 'pass')
        self.assertEqual(keypad.evaluate(d, rule, 0, 7, waves)['status'], 'untested')
        waves['x'].insert(2, [4, 1])
        diff = keypad.evaluate(d, rule, 0, 10, waves)['firstDifference']
        self.assertEqual((diff['atUs'], diff['key']), (4, 'A'))

    def test_real_column_feedback_required(self):
        trace = dict(endUs=4000, actions=[dict(key('5'), atUs=1000)], signals={
            'U1.P1': [[0, 'FF'], [1050, 'DF'], [1051, 'DD']],
            'matrix.external': [[0, 'FF'], [1051, 'FD']], 'matrix.latch': [[0, 'FF'], [1051, 'DF']]})
        keypad.confirm(trace, self.layout)
        self.assertEqual(trace['actions'][0]['sampleUs'], 1051)
        for name, levels in [('matrix.latch', []), ('matrix.latch', [[0, 'DD']]),
                             ('matrix.external', [[0, 'FF']]), ('matrix.external', [[0, 'XX']]),
                             ('U1.P1', [[0, 'FF'], [1050, 'DF']])]:
            bad = deepcopy(trace)
            bad['signals'][name] = levels
            keypad.confirm(bad, self.layout)
            self.assertFalse(bad['actions'][0]['confirmed'])
            self.assertNotIn('sampleUs', bad['actions'][0])

    def test_release_before_scan_cannot_claim_later_press(self):
        trace = dict(endUs=4000, actions=[dict(key('0'), atUs=1000),
                     dict(key('0', 2, 'released'), atUs=2000), dict(key('0', 3), atUs=3000)],
                     signals={'U1.P1': [[0, 'FF'], [3010, 'EE']],
                              'matrix.external': [[0, 'FF'], [3010, 'FE']], 'matrix.latch': [[0, 'FF'], [3010, 'EF']]})
        keypad.confirm(trace, self.layout)
        self.assertEqual([a['confirmed'] for a in trace['actions']], [False, False, True])

    def test_other_action_or_time_is_not_evidence(self):
        for action in (dict(key('1'), atUs=1000), dict(key('5'), atUs=2000), dict(key('5'), atUs=True)):
            with self.assertRaises(Incomplete):
                _match_actions([key('5')], dict(endUs=4000, actions=[action]))

    def test_ucsim_printable_preview_and_read_order(self):
        rows = ['0x01 000000ff . Outside value of port pins (int, RW)',
                '0x02 00000077 w Value of the port (int, RO)',
                '0x03 0000007e ~ Value of output register (int, RW)']
        self.assertEqual(ports('\n'.join(rows)), ['FF 77 7E'])
        for broken in (rows[1:], reversed(rows), [rows[0], rows[0], rows[2]]):
            with self.assertRaises(Incomplete):
                ports('\n'.join(broken))
