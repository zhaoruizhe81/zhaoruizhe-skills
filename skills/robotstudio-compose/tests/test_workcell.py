"""Portable SI graph, reference integrity and source-preserving changes."""

import importlib.util
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load
from robotics.workcell import load_cell

EX = ROOT / 'examples'
GAUGE = EX / 'mechanisms/gauge.json'
TRANSFER = EX / 'platform/transfer.json'
SINGLE = EX / 'single.json'
HAVE_NUMPY = importlib.util.find_spec('numpy') is not None


class Workcells(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def test_example_roundtrips(self):
        plans = [
            *EX.glob('*.json'),
            EX / 'cad/cad.json',
            *EX.glob('platform/*.json'),
            *EX.glob('platform/p19/*.json'),
        ]
        if HAVE_NUMPY:
            plans.extend([GAUGE, *EX.glob('synthesis/holdout/*/plan.json')])
        for i, path in enumerate(plans):
            raw = load(path)
            if 'controllers' not in raw and raw.get('version') not in (2, 3):
                continue
            with self.subTest(path=path.relative_to(EX)):
                base = load_cell(path)
                folder = self.tmp / str(i)
                saved = base.save(folder)
                self.assertEqual(base.document, saved.document)
                self.assertEqual(
                    load_cell(folder / 'cell.json', fingerprint=base.fingerprint).graph, base.graph
                )
                self.assertEqual(path.read_bytes(), saved.path.read_bytes())
                for key in base.document['inputs']['dependencies']:
                    self.assertEqual(
                        (path.parent / key).read_bytes(), (saved.path.parent / key).read_bytes()
                    )
                self.assertEqual(base.document['units']['angle'], 'rad')
                self.assertTrue(base.graph['tasks'] and base.graph['checks'])
                self.assertTrue(
                    all(
                        len(v['pose']) == 6
                        for v in base.graph['nodes'].values()
                        if v['pose'] is not None
                    )
                )

    def test_platform_order_and_count_referenced_after_edit(self):
        cell = load_cell(TRANSFER)
        self.assertEqual(cell.graph['checks']['check/twice']['args']['op'], 'release')
        self.assertEqual(cell.graph['checks']['check/order']['refs']['before'], 'action/load/8')
        original = cell.graph['tasks']['task/load']['actions'][7]
        new = cell.save(
            self.tmp / 'edit',
            dict(
                fingerprint=cell.fingerprint,
                prepend={'task/load': [dict(op='delay', args=dict(seconds=0.2))]},
            ),
        )
        self.assertEqual(new.graph['checks']['check/order']['refs']['before'], 'action/load/9')
        self.assertEqual(new.graph['tasks']['task/load']['actions'][8]['op'], original['op'])
        self.assertEqual(new.graph['checks']['check/order']['refs']['after'], 'action/unload/4')

    def test_source_binding_visible_and_pinned(self):
        binding = EX / 'platform/handoff-abb.json'
        cell = load_cell(EX / 'platform/handoff.json', binding=binding).save(self.tmp / 'snapshot')
        graph = cell.graph
        self.assertEqual(cell.binding.read_bytes(), binding.read_bytes())
        self.assertAlmostEqual(graph['nodes']['controller/InspectionVC']['pose'][5], math.radians(5))
        self.assertEqual(graph['nodes']['part/casting']['properties']['native_name'], 'piece')
        step = graph['tasks']['task/transfer']['actions'][0]
        self.assertAlmostEqual(
            step['metadata']['native_steps'][0]['target'][2] - step['args']['target'][2], 0.125
        )
        with self.assertRaises(ValueError):
            load_cell(cell.snapshot, binding=binding)
        cell.binding.write_bytes(binding.read_bytes() + b' ')
        with self.assertRaises(ValueError):
            load_cell(cell.snapshot)
        with self.assertRaises(ValueError):
            load_cell(SINGLE, binding=binding)

    def test_fixed_sources_and_fingerprint(self):
        original = load_cell(SINGLE)
        child = original.save(self.tmp / 'child')
        with self.assertRaises(ValueError):
            original.save(self.tmp / 'child')
        with self.assertRaises(ValueError):
            load_cell(child.snapshot, fingerprint='0' * 64)
        child.path.write_bytes(child.path.read_bytes() + b' ')
        with self.assertRaises(ValueError):
            load_cell(child.snapshot)
        with self.assertRaises(ValueError):
            child.save(self.tmp / 'copy')
        child.path.write_bytes(SINGLE.read_bytes())
        doc = load(child.snapshot)
        doc['graph']['nodes']['device/picker']['pose'][0] = 1000
        child.snapshot.write_text(json.dumps(doc))
        with self.assertRaises(ValueError):
            load_cell(child.snapshot)

    def test_replacing_portable_index_with_a_plan_never_bypasses_inputs(self):
        root = self.tmp / 'portable'
        cell = load_cell(SINGLE).save(root)
        cell.path.write_bytes(cell.path.read_bytes() + b' ')
        cell.snapshot.write_bytes(SINGLE.read_bytes())
        for path in (root, cell.snapshot):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, '模型索引'):
                load_cell(path, fingerprint=cell.fingerprint)

    def test_step_dependency_tamper_rejected(self):
        cell = load_cell(EX / 'cad/cad.json').save(self.tmp / 'cad')
        step = next(iter(cell.document['inputs']['dependencies']))
        (cell.path.parent / step).write_bytes(b'changed')
        with self.assertRaises(ValueError):
            load_cell(cell.snapshot)

    @unittest.skipUnless(HAVE_NUMPY, '需要 NumPy')
    def test_sensor_nodes_and_supply_readers(self):
        graph = load_cell(EX / 'control/inspect.json').save(self.tmp / 'inspect').graph
        mass = graph['nodes']['signal/Mass']['properties']
        self.assertIs(mass['initial'], False)
        self.assertEqual(mass['sensor']['threshold'], 2.5)
        self.assertFalse(graph['signals']['signal/Mass']['writers'])
        self.assertTrue(graph['signals']['signal/Mass']['readers'])
        raw = load(EX / 'platform/p19/b.json')
        raw['tasks']['Wash']['steps'][1]['permit'] = 'SupplyEnabled'
        src = self.tmp / 'permit.json'
        src.write_text(json.dumps(raw))
        users = load_cell(src).graph['signals']['signal/SupplyEnabled']['readers']
        self.assertEqual(users.count('action/Wash/2'), 1)

    @unittest.skipUnless(HAVE_NUMPY, '需要 NumPy')
    def test_module_identity_and_control_edges(self):
        cell = load_cell(GAUGE).save(self.tmp / 'gauge')
        self.assertEqual(len(cell.graph['signals']['signal/Acquire']['writers']), 4)
        self.assertIn('module/indexer.json', cell.graph['nodes'])
        self.assertEqual(cell.graph['nodes']['tool/Probe']['parent'], 'link/Slide')
        self.assertEqual(cell.graph['nodes']['link/Slide']['parent'], 'joint/Slide')
        self.assertEqual(cell.graph['nodes']['joint/Slide']['parent'], 'link/Swing')
        self.assertEqual(
            len([c for c in cell.graph['checks'].values() if c['metadata'].get('module') == 'ProbeAt']),
            6,
        )
        module = cell.path.parent / 'indexer.json'
        module.write_bytes(module.read_bytes() + b'\n')
        with self.assertRaises(ValueError):
            load_cell(cell.snapshot)

    def test_read_only_unknown_or_unpinned_edits_are_atomic(self):
        cell = load_cell(SINGLE)
        out = self.tmp / 'refused'
        for change in [
            dict(),
            dict(fingerprint='x'),
            dict(set={'device/fake': {'local_x': 0.777}}),
            dict(set={'device/picker': {'rate': 1}}),
            dict(set={'device/picker': {'local_x': True}}),
            dict(set={'device/picker': {'local_x': float('nan')}}),
            dict(prepend={'task/cell': [dict(op='delay', args={'seconds': 0.2})]}),
            dict(prepend={'task/pick': [dict(op='delay', args={'seconds': 0.0005})]}),
            dict(
                prepend={
                    'task/pick': [dict(op='set', refs={'signal': 'signal/Vacuum'}, args={'value': True})]
                }
            ),
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                cell.save(out, {'fingerprint': cell.fingerprint, **change})
            self.assertFalse(out.exists())

    def test_same_si_change_on_all_bases(self):
        plans = [(SINGLE, 'picker'), (TRANSFER, 'left')]
        if HAVE_NUMPY:
            plans.append((GAUGE, 'SwingGauge'))
        for path, name in plans:
            with self.subTest(name=name):
                cell = load_cell(path)
                key = 'device/' + name
                original = cell.graph['nodes'][key]['pose']
                v = cell.graph['edits'][key]['local_x']['value'] + 0.001
                saved = cell.save(
                    self.tmp / name, dict(fingerprint=cell.fingerprint, set={key: {'local_x': v}})
                )
                self.assertNotEqual(saved.fingerprint, cell.fingerprint)
                self.assertAlmostEqual(saved.graph['nodes'][key]['pose'][0] - original[0], 0.001)
                self.assertEqual(cell.fingerprint, load_cell(path).fingerprint)

    def test_abb_repeated_prepend_and_mm(self):
        cell = load_cell(SINGLE)
        for idx in range(2):
            cell = cell.save(
                self.tmp / str(idx),
                dict(
                    fingerprint=cell.fingerprint,
                    set={'device/picker': {'clear': 1.4}},
                    prepend={'task/pick': [dict(op='delay', args={'seconds': 0.2})]},
                ),
            )
        self.assertEqual(cell.raw['process']['clear'], 1400)
        self.assertEqual([x['ms'] for x in cell.raw['tasks']['pick']['actions'][:2]], [200, 200])
        self.assertEqual(cell.graph['tasks']['task/pick']['actions'][0]['args']['seconds'], 0.2)
