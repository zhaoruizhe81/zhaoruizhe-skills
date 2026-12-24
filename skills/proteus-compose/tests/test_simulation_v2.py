import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from proteus_compose.manifest import load_manifest
from proteus_compose.scenario import groups, load_scenario
from proteus_compose.signals import CircuitMap
from proteus_compose.simulation import _project, simulate


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'
REMAP = EXAMPLES / 'remap'


class FixtureEngine:
    capabilities = dict(engine='fixture', profiles=['at89c51'], clockHz=12000000,
                        clocksPerCycle=12, programBytes=4096, ports=['P0', 'P1', 'P2', 'P3'])

    def identify(self, executable):
        return {'name': 'fixture'}

    def calibrate(self, out):
        return {'fixture': True}

    def capture(self, plan, out, detail):
        self.plan = plan
        signals = {port: [[0, 'FF']] for port in plan.ports}
        signals['U5.P1'] += [[5002, 'DF'], [15002, 'FF']]
        signals['U5.P2'] += [[5000, 'F7'], [15000, 'FF']]
        return dict(endUs=plan.duration_ms * 1000, signals=signals, reads=[], readWindows=[],
                    actions=[dict(a, atUs=a['atMs'] * 1000, port='U5.P2', confirmed=True)
                             for a in plan.actions])


class SimulationV2(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.args = SimpleNamespace(manifest=REMAP / 'manifest.json', scenario=REMAP / 'press.json',
                                    output=self.root / 'live', sim=None, hex=None, replay=None, electrical=None)
        self.manifest = load_manifest(self.args.manifest)
        self.spec = load_scenario(self.args.scenario, self.manifest)

    def test_physical_and_named_aliases(self):
        mapping = CircuitMap(self.manifest)
        for names, number in [(('U5.P2.3', 'U5.24', 'U5.P2.3/A11', 'K1.1'), 24),
                              (('net:mirror', 'U5.P1.5', 'U5.6', 'D1.K'), 6)]:
            pins = {mapping.pin(k) for k in names}
            self.assertEqual(len(pins), 1)
            self.assertEqual(pins.pop().number, number)
        for invalid in ('U5.P2.3/A10', 'U5.40', 'U5.P3.8', 'D1.A', 'net:other'):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                mapping.pin(invalid)

    def test_batching_and_untouched_bits(self):
        spec = load_scenario(REMAP / 'pins.json', self.manifest)
        spec['actions'].insert(1, dict(atMs=0, pin='U5.P2.7', state='low'))
        events = groups(spec, self.manifest)
        self.assertEqual(events[0], dict(atMs=0, port='U5.P2', mask=136, value=119, indices=[0, 1]))
        self.assertEqual([(x['port'], x['value']) for x in events[1:]],
                         [('U5.P3', 253), ('U5.P2', 127), ('U5.P3', 255)])

    def test_alias_conflict_and_duplicate_state(self):
        for t in (5, 6):
            spec = dict(self.spec, actions=[self.spec['actions'][0], dict(atMs=t, pin='U5.24', state='low')])
            with self.assertRaisesRegex(ValueError, '/actions/1'):
                groups(spec, self.manifest)

    def test_pull_down_on_reset(self):
        self.manifest['modules'][0]['active'] = 'high'
        events = groups(self.spec, self.manifest)
        self.assertEqual([(e['atMs'], e['value'], e['indices']) for e in events],
                         [(0, 247, []), (5, 255, [0]), (15, 247, [1])])

    def test_mixed_versions_blocked(self):
        with self.assertRaisesRegex(ValueError, '版本'):
            load_scenario(EXAMPLES / 'e1_key/scenarios/k2.json', self.manifest)

    def test_bad_byte_not_zero_or_high_and_wrong_port_read(self):
        trace = dict(signals={'U5.P1': [[0, 'FF'], [4, 'FE'], [6, '1FF'], [8, '00']]},
                     actions=[dict(port='U5.P2')], readWindows=[[0, 10]])
        projected = _project(trace, {'expect': [{'signal': 'D1.K'}]}, CircuitMap(self.manifest))
        self.assertEqual(projected['signals']['D1.K'], [[0, '01'], [6, None], [8, '00']])
        self.assertFalse(projected['readWindows'])
        self.assertNotIn('D1.K', trace['signals'])

    def test_backend_boundary_and_offline_replay(self):
        engine = FixtureEngine()
        live = simulate(self.args, engine=engine)
        self.assertEqual(live['exitCode'], 0, live)
        self.assertEqual(engine.plan.ports, {f'U5.P{i}': f'P{i}' for i in range(4)})
        self.assertEqual(engine.plan.drives, groups(self.spec, self.manifest))
        self.args.replay = self.args.output
        self.args.output = self.root / 'replay'
        with patch.object(engine, 'identify', side_effect=AssertionError('复判启动了引擎')):
            replay = simulate(self.args, engine=engine)
        self.assertEqual(replay['exitCode'], 0, replay)
        self.assertEqual(live['evaluation'], replay['evaluation'])
        self.args.output = self.root / 'wrong'
        self.args.scenario = REMAP / 'pins.json'
        self.assertEqual(simulate(self.args, engine=engine)['exitCode'], 3)

    def test_unsupported_capabilities(self):
        engine = FixtureEngine()
        engine.capabilities = dict(engine.capabilities, ports=['P1', 'P3'])
        with patch.object(engine, 'identify', side_effect=AssertionError('不匹配时启动了引擎')):
            self.assertEqual(simulate(self.args, engine=engine)['exitCode'], 3)

    def test_logic_without_mcu(self):
        self.args.manifest = EXAMPLES / 'counter/manifest.json'
        result = simulate(self.args, engine=FixtureEngine())
        self.assertEqual(result['exitCode'], 3)
        self.assertIn('纯逻辑', result['reason'])
