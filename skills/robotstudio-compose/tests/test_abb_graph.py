import json
import math
import os
import sys
import unittest
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / 'examples'
sys.path.insert(0, str(ROOT / 'scripts'))

from actions import compile_actions
from planning import load, validate
from robotics.abb_graph import project
from robotics.object_graph import Graph
from robotics.workcell import amend, load_cell

EXAMPLES = {
    'single': 'one',
    'dual': 'eight',
    'variant': 'two',
    'shared': 'shared',
    'mixed': 'mix',
    'relay': 'relay',
    'cad/cad': 'w',
}


def projected(raw, base=EX):
    plan = validate(raw, base, check_schedule=False)
    graph = Graph(raw)
    project(graph, plan, compile_actions(plan))
    return graph.finish()


def quaternion(pose):
    # Compare Rz @ Ry @ Rx to RobotStudio's scalar-first quaternion, up to sign.
    sx, sy, sz = (math.sin(r / 2) for r in pose[3:])
    cx, cy, cz = (math.cos(r / 2) for r in pose[3:])
    return [
        cx * cy * cz + sx * sy * sz,
        sx * cy * cz - cx * sy * sz,
        cx * sy * cz + sx * cy * sz,
        cx * cy * sz - sx * sy * cz,
    ]


class ABBGraph(unittest.TestCase):
    def test_production_line_branch_and_watch(self):
        graph = load_cell(EX / 'line/inspection.json').graph
        branch = graph['tasks']['task/pick']['actions'][2]
        self.assertEqual(branch['op'], 'coat_branch')
        self.assertEqual(branch['metadata']['label'], 'approach.0.2')
        self.assertEqual(branch['refs']['signal'], 'signal/Coated')
        self.assertEqual(branch['refs']['outputs'], ['signal/Cure', 'signal/Bypass'])
        self.assertTrue(graph['checks']['check/watch']['args']['full_cell'])
        nozzle = graph['nodes']['tool/nozzle']['properties']
        self.assertAlmostEqual(nozzle['local_pose'][2], 0.279)
        self.assertEqual(nozzle['mount'], [0, 0, 0.075, 0, 0, 0])
        spacer = graph['nodes'][nozzle['spacer']]
        self.assertEqual(spacer['parent'], 'device/sprayer')
        self.assertEqual(spacer['properties']['supports'], 'tool/nozzle')
        self.assertEqual(spacer['properties']['size'], [0.026, 0.026, 0.075])
        self.assertEqual(spacer['properties']['local_pose'][2], 0.0375)

    def test_projection_follows_the_expanded_program(self):
        for name in EXAMPLES:
            with self.subTest(example=name):
                cell = load_cell(EX / (name + '.json'))
                raw = cell.raw
                p, ir = cell.prepared
                before = deepcopy((raw, p, ir))
                graph = Graph(raw)
                project(graph, p, ir)
                data = graph.finish()
                self.assertEqual((raw, p, ir), before)
                self.assertEqual(cell.graph, json.loads(json.dumps(data, allow_nan=False)))
                self.assertIsNone(data['clock']['step'])
                self.assertIsNone(data['clock']['timeout'])
                self.assertEqual(data['clock']['cell_step'], 0.025)
                self.assertIsNone(data['tasks']['task/cell']['device'])
                self.assertEqual(len(data['signals']), len(p['io']))
                for role, lines in ir['tasks'].items():
                    rows = data['tasks']['task/' + role]['actions']
                    self.assertEqual(len(rows), len(lines))
                    for i, (row, line, step) in enumerate(
                        zip(rows, lines, ir['steps'][role], strict=True), 1
                    ):
                        self.assertEqual(row['id'], f'action/{role}/{i}')
                        meta = row['metadata']
                        self.assertEqual([meta['piece'], meta['label']], step)
                        self.assertEqual(meta['source_op'], line[0])
                        if line[0] in ('joint', 'linear'):
                            self.assertEqual(row['op'], 'move')
                            self.assertEqual(
                                row['args'],
                                dict(
                                    mode=line[0],
                                    speed=line[2] / 1000,
                                    target=[v / 1000 for v in ir['points'][role][line[1]]],
                                ),
                            )
                            self.assertEqual(
                                row['refs']['tool'], 'tool/' + p['controllers'][role]['tool']
                            )
                        if row['op'] in ('move', 'grip', 'release', 'convey', 'complete'):
                            self.assertEqual(row['refs']['part'], f'part/Panel_{step[0]}')
                        if line[0] in ('set', 'wait'):
                            self.assertIs(row['args']['value'], bool(line[2]))
                            self.assertIn(row['refs']['signal'], data['signals'])
                for table in (data['nodes'], data['tasks'], graph.actions, data['checks']):
                    for key, obj in table.items():
                        if key == 'frame/world':
                            continue
                        current = raw
                        for part in obj['source'].split('/')[1:]:
                            current = current[int(part) if isinstance(current, list) else part]
                        self.assertIsNotNone(current, key)
                for edits in data['edits'].values():
                    for edit in edits.values():
                        self.assertNotIn(edit['path'][0], ('cases', 'watch'))

    def test_controller_instances_and_ports(self):
        for name, pick, spray, source in [
            ('dual', 'PickVC', 'PaintVC', 'controllers'),
            ('mixed', 'MixedPickVC', 'MixedPaintVC', 'tasks'),
            ('shared', 'SharedVC', 'SharedVC', 'tasks'),
        ]:
            with self.subTest(name=name):
                graph = projected(load(EX / (name + '.json')))
                nodes, tasks = graph['nodes'], graph['tasks']
                same = pick == spray
                self.assertEqual(
                    {n['name'] for n in nodes.values() if n['kind'] == 'controller'}, {pick, spray}
                )
                for role, vc, robot in [('pick', pick, 'picker'), ('spray', spray, 'sprayer')]:
                    task = tasks['task/' + role]
                    self.assertEqual(task['device'], 'device/' + robot)
                    self.assertEqual(task['source'], f'/{source}/{role}')
                    self.assertEqual(task['properties']['controller'], 'controller/' + vc)
                    rapid = 'T_ROB2' if same and role == 'spray' else 'T_ROB1'
                    self.assertEqual(task['properties']['rapid_task'], rapid)
                self.assertEqual(
                    nodes['signal/PickDone']['properties']['physical_port'], pick + '.doDone'
                )
                ready, done = (nodes[f'signal/Spray{s}']['properties'] for s in ('Ready', 'Done'))
                self.assertEqual(ready['physical_port'], spray + ('.diPaint' if same else '.diPart'))
                self.assertEqual(done['physical_port'], spray + ('.doPaintDone' if same else '.doDone'))
                self.assertEqual(ready['station_port'], 'SprayPalletProcess.SprayReady')
                self.assertEqual((ready['direction'], done['direction']), ('DI', 'DO'))
                self.assertIs(done['initial'], False)

    def test_selective_paint_and_handshakes(self):
        graph = projected(load(EX / 'shared.json'))
        self.assertEqual(graph['nodes']['controller/SharedVC']['source'], '/controllers/unit')
        tasks = graph['tasks']
        self.assertEqual(tasks['task/spray']['properties']['entry'], 'PaintMain')
        self.assertEqual({a['metadata']['piece'] for a in tasks['task/spray']['actions']}, {2})
        cells = tasks['task/cell']['actions']
        self.assertEqual(
            cells[0]['args'], dict(start=[1.95, 0, 1.025], target=[0.33, 0, 1.025], seconds=2.5)
        )
        self.assertEqual(cells[1]['args']['seconds'], 3.3)
        self.assertEqual(cells[2]['args'], dict(value=False, timeout=90))
        paint = next(a for a in cells if a['metadata']['label'] == 'ifPainted.paint.1')
        self.assertEqual(paint['source'], '/process/actions/1/actions/0')
        self.assertEqual(paint['args'], dict(value=False, timeout=40))
        self.assertEqual(paint['refs']['signal'], 'signal/SprayDone')
        self.assertEqual(len(graph['signals']['signal/SprayDone']['readers']), 3)
        self.assertEqual(len(graph['signals']['signal/SprayDone']['writers']), 2)
        self.assertEqual(len(graph['signals']['signal/Vacuum']['writers']), 4)
        check = graph['checks']['check/selective-paint']
        self.assertEqual(check['refs']['parts'], ['part/Panel_1', 'part/Panel_2'])
        self.assertEqual(check['args']['tolerance'], 0.015)
        self.assertEqual(check['args']['stroke'], 0.62)
        self.assertEqual(graph['nodes']['part/Panel_1']['properties']['spray'], False)
        self.assertEqual(graph['nodes']['part/Panel_2']['properties']['target_color'], '#518917')

    def test_tcp_and_geometry_datums(self):
        nodes = projected(load(EX / 'shared.json'))['nodes']
        self.assertEqual(nodes['device/sprayer']['pose'], [0.35, 0.95, 0.255, 0, 0, -math.pi / 2])
        self.assertEqual(nodes['fixture/sprayer_stand']['pose'], [0.35, 0.95, 0.255, 0, 0, 0])
        self.assertEqual(nodes['fixture/sprayer_stand']['properties']['size'], [0.55, 0.55, 0.255])
        self.assertEqual(nodes['fixture/infeed']['pose'], [2.0015, 0, 0.945, 0, 0, math.pi])
        self.assertEqual(nodes['fixture/infeed']['properties']['surface'], 0.775)
        self.assertEqual(nodes['part/Panel_1']['datum'], 'top')
        self.assertEqual(nodes['part/Panel_1']['pose'], [1.95, 0, 1.025, 0, 0, 0])
        grip = nodes['tool/grip']
        self.assertEqual((grip['datum'], grip['parent']), ('tcp', 'device/picker'))
        self.assertEqual(grip['properties']['local_pose'], [0, 0, 0.18, 0, 0, 0])
        self.assertEqual(grip['properties']['mount'], [0, 0, 0.18, 0, math.pi, 0])
        nozzle = nodes['tool/nozzle']
        self.assertEqual(nozzle['properties']['local_pose'], [0.059, 0, 0.204, 0, math.pi / 3, 0])
        self.assertLess(math.dist(grip['pose'][:3], [-2.402910346561912, -0.016, 1.915]), 1e-12)
        self.assertLess(
            math.dist(nozzle['pose'][:3], [0.35, -0.215781341693703, 1.319404501176718]), 1e-12
        )
        self.assertAlmostEqual(nodes['device/picker']['properties']['home'][4], math.pi / 6)
        self.assertAlmostEqual(nodes['device/sprayer']['properties']['limits'][0][1], math.pi)

    def test_unknown_kinematics_leave_tcp_unlocated(self):
        raw = load(EX / 'dual.json')
        raw['assets'].update(arm='Robots/Unknown', gun='Tools/Unknown')
        nodes = projected(raw)['nodes']
        self.assertIsNone(nodes['tool/grip']['pose'])
        self.assertIsNone(nodes['tool/nozzle']['pose'])
        self.assertIsNone(nodes['tool/nozzle']['properties']['local_pose'])
        self.assertEqual(nodes['tool/grip']['properties']['local_pose'][2], 0.18)

    def test_nested_frames_and_custom_point(self):
        raw = load(EX / 'relay.json')
        raw['frames'].update(
            inner=dict(parent='outer', pose=[250, 400, 100, -90]),
            outer=dict(parent='world', pose=[1000, 2000, 300, 90]),
        )
        raw['layout']['picker'].update(frame='inner', pose=[300, 50, 80, -90])
        raw['points'] = dict(approach=dict(frame='picker', xyz=[30, 100, 40]))
        rows = raw['tasks']['pick']['actions']
        rows[0]['timeout_ms'] = 1205
        rows.insert(1, dict(id='approach', op='joint', point='approach', speed=250))
        graph = projected(raw)
        nodes = graph['nodes']
        self.assertLess(math.dist(nodes['frame/inner']['pose'], [0.6, 2.25, 0.4, 0, 0, 0]), 1e-12)
        self.assertEqual(nodes['frame/inner']['parent'], 'frame/outer')
        self.assertEqual(nodes['device/picker']['parent'], 'frame/inner')
        self.assertEqual(
            nodes['device/picker']['properties']['local_pose'], [0.3, 0.05, 0.08, 0, 0, -math.pi / 2]
        )
        self.assertLess(
            math.dist(nodes['device/picker']['pose'], [0.9, 2.3, 0.48, 0, 0, -math.pi / 2]), 1e-12
        )
        target = [1, 2.27, 0.52]
        self.assertLess(math.dist(nodes['frame/point.approach']['pose'][:3], target), 1e-12)
        steps = graph['tasks']['task/pick']['actions']
        self.assertEqual(steps[0]['args']['timeout'], 1.205)
        self.assertLess(math.dist(steps[1]['args']['target'], target), 1e-12)
        self.assertEqual(steps[1]['refs']['point'], 'frame/point.approach')
        self.assertEqual(graph['edits']['action/pick/2']['speed']['value'], 0.25)
        self.assertEqual(graph['edits']['frame/point.approach']['local_y']['value'], 0.1)

    def test_rotated_tray_continues_across_batches(self):
        raw = load(EX / 'dual.json')
        raw['layout']['left']['pose'][3] = 90
        first = raw['process']['batches'][0]
        raw['process']['batches'][:1] = [dict(first, count=2), dict(first, count=2, color='#223344')]
        nodes = projected(raw)['nodes']
        self.assertEqual(nodes['fixture/left']['properties']['pitch'], [0.64, 0.45])
        third = nodes['part/Panel_3']
        self.assertEqual(third['source'], '/process/batches/1')
        self.assertEqual(third['properties']['slot'], 3)
        self.assertEqual(third['properties']['target'], [-4.395, -1.56, 0.85])
        self.assertEqual(third['properties']['target_color'], '#223344')
        self.assertFalse(third['properties']['initially_visible'])
        self.assertEqual(nodes['part/Panel_5']['properties']['slot'], 1)

    def test_relay_sources_and_edit_paths(self):
        raw = load(EX / 'relay.json')
        graph = projected(raw)
        rows = graph['tasks']['task/pick']['actions']
        vacuum = [a for a in rows if a['op'] in ('grip', 'release')]
        self.assertEqual([a['op'] for a in vacuum], ['grip', 'release'] * 2)
        self.assertEqual(
            vacuum[0]['refs'], dict(signal='signal/Vacuum', tool='tool/grip', part='part/Panel_1')
        )
        self.assertEqual(vacuum[1]['source'], '/tasks/pick/actions/1')
        self.assertNotIn(rows[1]['id'], graph['edits'])
        pauses = [a for a in rows if a['metadata']['label'].endswith('.pause')]
        self.assertEqual([a['source'] for a in pauses], ['/tasks/pick/actions/2/actions/0'] * 2)
        check = graph['checks']['check/relay']
        self.assertEqual(check['refs']['via'], ['fixture/buffer'])
        self.assertEqual(
            check['args'], dict(tolerance=0.01, angle_tolerance=math.radians(2), timeout=100)
        )
        edits = graph['edits']
        self.assertEqual(edits['device/picker']['local_yaw']['path'], ['layout', 'picker', 'pose', 3])
        self.assertEqual(edits['device/picker']['local_yaw']['source_unit'], 'deg')
        self.assertEqual(
            edits['device/picker']['clear'],
            dict(path=['process', 'clear'], unit='m', source_unit='mm', value=1.375),
        )
        self.assertEqual(edits['frame/cell']['local_z']['path'], ['frames', 'cell', 'pose', 2])
        for pause in pauses:
            path = ['tasks', 'pick', 'actions', 2, 'actions', 0, 'ms']
            self.assertEqual(
                edits[pause['id']]['seconds'], dict(path=path, unit='s', source_unit='ms', value=0.5)
            )

    def test_edit_and_reproject(self):
        cell = load_cell(EX / 'relay.json')
        source = '/tasks/pick/actions/2/actions/0'
        rows = cell.graph['tasks']['task/pick']['actions']
        a, b = [row['id'] for row in rows if row['source'] == source]
        changes = {
            'device/picker': dict(local_yaw=math.pi / 180, local_x=0.02, local_z=0.01, clear=1.4),
            a: dict(seconds=0.125),
        }
        revised = amend(cell, dict(fingerprint=cell.fingerprint, set=changes))
        self.assertEqual(revised['layout']['picker']['pose'], [20, 0, 10, 1])
        self.assertAlmostEqual(revised['process']['clear'], 1400, places=9)
        graph = projected(revised)
        self.assertEqual(
            graph['nodes']['fixture/picker_stand']['properties']['size'], [0.55, 0.55, 0.01]
        )
        updated = graph['tasks']['task/pick']['actions']
        self.assertEqual(
            [x['args']['seconds'] for x in updated if x['source'] == source], [0.125, 0.125]
        )
        self.assertAlmostEqual(updated[1]['args']['target'][2], 1.4, places=12)
        for rejected in (
            {'check/relay': dict(timeout=120)},
            {a: dict(seconds=0.1), b: dict(seconds=0.2)},
        ):
            with self.assertRaises(ValueError):
                amend(cell, dict(fingerprint=cell.fingerprint, set=rejected))
        cell.check_inputs()

    def test_legacy_and_explicit_binding_have_equivalent_instructions(self):
        cell = load_cell(EX / 'dual.json')
        delay = dict(op='delay', args=dict(seconds=0.125))
        revised = amend(cell, dict(fingerprint=cell.fingerprint, prepend={'task/pick': [delay]}))
        graph = projected(revised)
        for key, task in cell.graph['tasks'].items():
            if key == 'task/cell':
                continue
            updated = graph['tasks'][key]
            self.assertEqual(task['properties'], updated['properties'])
            self.assertEqual(task['source'], '/controllers/' + task['name'])
            self.assertEqual(updated['source'], '/tasks/' + task['name'])
            prefix = [x for x in updated['actions'] if x['metadata']['label'] == 'prefix1']
            self.assertEqual(len(prefix), 8 if key == 'task/pick' else 0)
            self.assertTrue(all(x['args'] == delay['args'] for x in prefix))
            fields = ('op', 'args', 'refs')
            old = [[x[k] for k in fields] for x in task['actions']]
            new = [
                [x[k] for k in fields] for x in updated['actions'] if x['metadata']['label'] != 'prefix1'
            ]
            self.assertEqual(old, new)
        cell.check_inputs()

    def test_step_geometry_and_watch(self):
        raw = load(EX / 'cad/cad.json')
        graph = projected(raw, EX / 'cad')
        part = graph['nodes']['part/Panel_1']
        info = part['properties']
        self.assertEqual(
            (info['shape'], info['step'], info['size']), ('step', 'block.stp', [0.6, 0.4, 0.25])
        )
        self.assertEqual(info['sha256'], raw['assets']['block']['sha256'])
        self.assertEqual(part['pose'], [-2.15, 0, 0.6, 0, 0, 0])
        watch = graph['checks']['check/watch']
        self.assertEqual(watch['args'], dict(max_step=math.radians(5), max_gap=0.05))
        self.assertEqual(watch['refs']['pair_1'], ['device/picker', 'fixture/tray'])
        self.assertEqual(watch['refs']['pair_2'], ['tool/grip', 'fixture/source'])
        self.assertEqual(watch['metadata']['scope'], 'sampled')
        self.assertTrue(graph['checks'].keys().isdisjoint(graph['edits']))

    @unittest.skipUnless(os.getenv('RSQ_TEST_INTEGRATION'), '需要实测站包与两轮采集')
    def test_recorded_station_tasks_wires_tcp_and_slots(self):
        from station import inspect, one

        for name, folder in EXAMPLES.items():
            with self.subTest(example=name):
                path = EX / (name + '.json')
                raw = load(path)
                graph = projected(raw, path.parent)
                nodes = graph['nodes']
                directory = Path(os.environ['RSQ_TEST_INTEGRATION']) / folder
                station = one(inspect(directory / (raw['name'] + '.rspag')))
                tasks = [t for t in graph['tasks'].values() if t['device']]
                expected = []
                for task in tasks:
                    props = task['properties']
                    expected.append(
                        dict(
                            controller=nodes[props['controller']]['name'],
                            name=props['rapid_task'],
                            entry=props['entry'],
                            active=True,
                            auto=True,
                        )
                    )
                    robot, tool = nodes[task['device']]['name'], nodes[props['tool']]['name']
                    self.assertIn(
                        (robot, tool), [(a['robot'], a['tool']) for a in station['attachments']]
                    )
                self.assertCountEqual(expected, station['tasks'])
                wires = []
                for key in graph['signals']:
                    p = nodes[key]['properties']
                    pair = [p['station_port'], p['physical_port']]
                    wires.append(pair if p['direction'] == 'DI' else pair[::-1])
                self.assertCountEqual(wires, station['wires'])
                release = next(c for c in graph['checks'].values() if c['kind'] == 'release')
                for mode in ('first', 'reopened'):
                    trace = load(directory / mode / (mode + '.json'))
                    self.assertTrue(trace['complete'])
                    frame = trace['history'][0]
                    for task in tasks:
                        tcp = frame['tcp' if task['name'] == 'pick' else 'nozzle']
                        pose = nodes[task['properties']['tool']]['pose']
                        self.assertLess(math.dist(pose[:3], [v / 1000 for v in tcp['xyz']]), 1e-9)
                        q = quaternion(pose)
                        self.assertLess(
                            min(math.dist(tcp['quat'], x) for x in (q, [-v for v in q])), 1e-9
                        )
                    self.assertCountEqual(
                        release['refs']['parts'], ['part/' + row['id'] for row in trace['panels']]
                    )
                    for row in trace['panels']:
                        part = nodes['part/' + row['id']]['properties']
                        actual = [v / 1000 for v in row['pose']['xyz']]
                        self.assertLessEqual(
                            math.dist(part['target'], actual), release['args']['tolerance']
                        )
                        self.assertEqual(part['target_color'], row['color'])
