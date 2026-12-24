import unittest
from pathlib import Path

from proteus_compose.assertions import evaluate
from proteus_compose.manifest import load_manifest
from proteus_compose.peripherals import validate_rule
from proteus_compose.scenario import groups, load_scenario
from proteus_compose.signals import CircuitMap
from proteus_compose.simulation import _project


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples/digital'


class Peripherals(unittest.TestCase):
    def setUp(self):
        self.doc = load_manifest(EXAMPLES / 'outputs/manifest.json')
        self.mapping = CircuitMap(self.doc)
        self.rule = dict(peripheral='indicator', state='on', fromMs=1, untilMs=4)

    def test_examples_are_runnable_scenarios(self):
        for case in ('matrix', 'display', 'outputs'):
            root = EXAMPLES / case
            doc = load_manifest(root / 'manifest.json')
            self.assertTrue(load_scenario(root / 'test.json', doc)['expect'])

    def test_alias_and_module_polarity(self):
        self.doc['peripherals'][0]['active'] = 'high'
        with self.assertRaisesRegex(ValueError, '极性'):
            CircuitMap(self.doc)
        self.doc['modules'][0]['active'] = 'high'
        m = CircuitMap(self.doc)
        self.assertEqual(m.initial['U1.P2'], 0xF7)
        self.assertEqual(m.pin('K1.1'), m.pin('U1.24'))

    def test_only_one_buzzer_and_pwm_pair_can_share(self):
        self.assertEqual(self.mapping.pin('LS1.1'), self.mapping.pin('net:drive'))
        for i in (2, 3):
            self.doc['peripherals'].append(dict(self.doc['peripherals'][i], id='duplicate', pin='U1.P3.0'))
            with self.assertRaisesRegex(ValueError, '重复占用'):
                CircuitMap(self.doc)
            self.doc['peripherals'].pop()

    def test_only_inputs_can_be_driven(self):
        for action in (dict(peripheral='indicator', state='pressed'), dict(pin='U1.P3.0', state='low'),
                       dict(peripheral='missing', state='pressed')):
            with self.assertRaises(ValueError):
                groups(dict(schemaVersion=2, durationMs=5, actions=[dict(action, atMs=1)]), self.doc)

    def test_bad_rule(self):
        for change in (dict(fromMs=True), dict(fromMs=4), dict(untilMs=6), dict(state='pressed'),
                       dict(peripheral='missing'), dict(holds='00')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_rule(self.mapping, dict(self.rule, **change), '/', 5)

    def measure(self, wave, end=5000, rules=None, actions=None):
        spec = dict(actions=actions or [], expect=rules or [self.rule], durationMs=5)
        trace = dict(endUs=end, signals={'U1.P1': wave, 'U1.P2': [[0, 'F7']], 'U1.P3': [[0, 'FF']]},
                     actions=[], readWindows=[], reads=[])
        return evaluate(spec, _project(trace, spec, self.mapping))

    def test_mixed_rules_and_end_excluded(self):
        rules = [self.rule, dict(self.rule, peripheral='trigger', state='pressed'),
                 dict(signal='U1.P1.5', fromMs=1, untilMs=4, holds='00')]
        result = self.measure([[0, 'FF'], [1000, 'DF'], [4000, 'FF']], rules=rules)
        self.assertEqual([r['status'] for r in result['assertions']], ['pass'] * 3)

    def test_first_wrong_level_even_if_short(self):
        result = self.measure([[0, 'DF'], [2300, 'FF'], [2301, 'DF']])
        self.assertEqual(result['status'], 'fail')
        self.assertEqual(result['firstDifference']['atUs'], 2300)
        self.assertEqual(result['firstDifference']['actual'], 'off')

    def test_unknown_truncated_or_unconfirmed(self):
        for wave, end in (([], 5000), ([[0, 'DF']], 3999), ([[0, 'DF'], [1100, 'XX']], 5000)):
            self.assertEqual(self.measure(wave, end)['status'], 'untested')
        action = dict(atMs=1, peripheral='trigger', state='pressed')
        self.assertEqual(self.measure([[0, 'DF']], actions=[action])['status'], 'untested')
