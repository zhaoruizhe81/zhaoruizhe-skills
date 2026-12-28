import json
import math
import os
import subprocess
import sys
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / 'examples'
NATIVE = os.getenv('RSQ_TEST_INTEGRATION')
sys.path.insert(0, str(ROOT / 'scripts'))

import checks
import pipeline
from actions import defaults
from compile_plan import PreflightFailure, digest, stage
from planning import load, read_plan, simulate, validate
from replan import replan
from robotics.abb import arm
from trials import attempts


def explicit(name='single'):
    data = load(EX / (name + '.json'))
    tasks = data['tasks'] = {}
    for role, ctrl in data['controllers'].items():
        tasks[role] = dict(ctrl, controller=role, actions=defaults(role))
        del tasks[role]['name']
        data['controllers'][role] = {'name': ctrl['name']}
    return data


def predict(data):
    result = simulate(validate(data, EX, check_schedule=False))
    if result != json.loads(json.dumps(result, allow_nan=False)):
        raise AssertionError('报告写回 JSON 后变形')
    return result


def barrier(data, xyz):
    data['assets']['fixture'] = [20, 20, 20]
    data['layout']['baffle'] = dict(frame='world', asset='fixture', pose=[*xyz, 0])


class Motions(unittest.TestCase):
    def blocked(self, result, code, task, step):
        self.assertEqual(
            (result['ok'], result['status'], result['delivered']), (False, 'blocked', False)
        )
        issue = result['first_unmet']
        self.assertEqual((issue['code'], issue['task'], issue['step']), (code, task, step), issue)
        self.assertTrue(issue['suggestion'])
        self.assertTrue(issue['piece'].startswith('Panel_'))
        return issue

    def test_known_and_unmodeled(self):
        data = load(EX / 'single.json')
        result = predict(data)
        self.assertTrue(result['ok'])
        self.assertEqual(result['status'], 'prechecked')
        self.assertFalse(result['delivered'])
        self.assertGreater(result['coverage']['linear_samples'], 100)
        self.assertGreater(result['coverage']['joint_samples'], 0)
        self.assertEqual(len(result['robots']['pick']['targets']), 4)
        self.assertEqual(result['completed'], 1)
        self.assertTrue(result['pending'])
        self.assertGreater(result['estimate_ms'], result['minimum_ms'])
        data['assets']['arm'] = 'Robots/Unmapped'
        data['process']['clear'] = 3000
        partial = predict(data)
        self.assertFalse(partial['ok'])
        self.assertEqual(partial['first_unmet']['code'], 'unknown_model')
        self.assertFalse(partial['robots']['pick']['modeled'])
        self.assertEqual(partial['coverage']['joint_samples'], 0)
        self.assertTrue(any('Unmapped' in s for s in partial['pending']))

    def test_unreachable_target(self):
        data = load(EX / 'single.json')
        data['process']['clear'] = 3000
        issue = self.blocked(predict(data), 'unreachable', 'pick', 'move.1')
        self.assertEqual((issue['target'], issue['at_mm']), ('j1', [-2150, 0, 3000]))

    def test_line_through_unreachable_region(self):
        data = explicit()
        data['points'] = dict(
            west=dict(frame='picker', xyz=[-1200, 0, 1375]),
            east=dict(frame='picker', xyz=[1200, 0, 1375]),
        )
        data['tasks']['pick']['actions'][1:1] = [
            dict(id='begin', op='joint', point='west', speed=500),
            dict(id='cross', op='linear', point='east', speed=500),
        ]
        model = arm(validate(data, EX), 'pick')
        for x in (-5394.5, -2994.5):
            self.assertEqual(len(model.inverse([x, -16, 1375])), 6)
        issue = self.blocked(predict(data), 'unreachable', 'pick', 'cross')
        self.assertTrue(0 < issue['fraction'] < 1)

    def test_tool_piece_spawn_and_conveyor(self):
        for name, xyz, task, step, kind in (
            ('single', [-1875, 0, 900], 'pick', 'move.5', 'piece'),
            ('single', [-2150, 0, 900], 'pick', 'move.2', 'tool'),
            ('single', [-2150, 0, 550], 'cell', 'take.1', 'piece'),
            ('variant', [1100, 0, 900], 'cell', 'infeed', 'piece'),
        ):
            with self.subTest(xyz=xyz):
                data = load(EX / (name + '.json'))
                barrier(data, xyz)
                issue = self.blocked(predict(data), 'collision', task, step)
                self.assertEqual((issue['kind'], issue['obstacle']), (kind, 'baffle'))
                self.assertEqual(len(issue['at_mm']), 3)

    def test_placed_piece_remains_solid(self):
        data = explicit()
        data['points'] = dict(low=dict(frame='tray', xyz=[0, 0, 150]))
        data['tasks']['pick']['actions'].insert(
            2, dict(id='pierce', op='linear', point='low', speed=200)
        )
        issue = self.blocked(predict(data), 'collision', 'pick', 'pierce')
        self.assertEqual(issue['obstacle'], 'Panel_1')

    def test_transfer_past_parked_nozzle(self):
        data = load(EX / 'mixed.json')
        data['points'] = dict(leave=dict(frame='world', xyz=[0, 0, 900]))
        data['tasks']['spray']['actions'][7:7] = [
            dict(id='over', op='linear', point='leave_clear', speed=200),
            dict(id='park', op='linear', point='leave', speed=200),
        ]
        issue = self.blocked(predict(data), 'collision', 'cell', 'toPick')
        self.assertEqual((issue['piece'], issue['kind']), ('Panel_2', 'nozzle'))
        self.assertAlmostEqual(issue['part_mm'][0], 300)
        self.assertAlmostEqual(issue['segment_ms'], 30 / 2480 * 3300, places=3)

    def test_preposition_does_not_see_the_future_pick_position(self):
        data = load(EX / 'mixed.json')
        data['points'] = dict(low=dict(frame='world', xyz=[-2150, 0, 900]))
        data['process']['travel_ms'][1] = 20000
        pause = dict(id='pause', op='delay', ms=2400)
        data['tasks']['pick']['actions'].insert(
            0,
            dict(
                id='prefetch',
                op='when',
                spray=False,
                actions=[
                    dict(id='down', op='joint', point='low', speed=500),
                    pause,
                    dict(id='up', op='linear', point='pick_clear', speed=500),
                ],
            ),
        )
        for ms in (2400, 2600):
            pause['ms'] = ms
            result = predict(data)
            self.assertTrue(result['ok'], result.get('first_unmet'))

    def test_middle_of_carry_obeys_native_height_envelope(self):
        data = load(EX / 'relay.json')
        data['points'] = dict(low=dict(frame='world', xyz=[-3000, 300, 400]))
        actions = [
            ('joint', 'buffer_clear'),
            ('linear', 'buffer'),
            ('grip', None),
            ('linear', 'buffer_clear'),
            ('joint', 'low_clear'),
            ('linear', 'low'),
            ('linear', 'low_clear'),
            ('joint', 'slot_clear'),
            ('linear', 'slot'),
            ('release', None),
            ('linear', 'slot_clear'),
        ]
        data['tasks']['pick']['actions'][3:4] = [
            dict(id=f'k{i}', op=op, **(dict(point=pt, speed=200) if pt else {}))
            for i, (op, pt) in enumerate(actions)
        ]
        issue = self.blocked(predict(data), 'carry_bounds', 'pick', 'k5')
        self.assertEqual((issue['at_mm'][2], issue['minimum_z_mm']), (400, 590))

    def test_regrip_requires_withdrawal(self):
        data = load(EX / 'relay.json')
        path = [
            ('joint', 'pick_clear'),
            ('linear', 'pick'),
            ('grip', None),
            ('linear', 'pick_clear'),
            ('joint', 'buffer_clear'),
            ('linear', 'buffer'),
            ('release', None),
            ('grip', None),
            ('linear', 'buffer_clear'),
            ('joint', 'slot_clear'),
            ('linear', 'slot'),
            ('release', None),
            ('linear', 'slot_clear'),
        ]
        data['tasks']['pick']['actions'][1:4] = [
            dict(id=f'p{i}', op=op, **(dict(point=pt, speed=200) if pt else {}))
            for i, (op, pt) in enumerate(path)
        ]
        self.blocked(predict(data), 'withdraw', 'pick', 'p7')

    def test_spray_detour(self):
        data = explicit('variant')
        data['points'] = dict(detour=dict(frame='world', xyz=[330, 80, 1245]))
        data['tasks']['spray']['actions'].insert(
            4, dict(id='offLine', op='linear', point='detour', speed=150)
        )
        issue = self.blocked(predict(data), 'spray_path', 'spray', 'offLine')
        self.assertEqual(issue['lateral_mm'], 80)

    def test_duration_lower_bound_and_estimate(self):
        data = load(EX / 'single.json')
        data['cases'][0]['timeout_ms'] = 10000
        issue = self.blocked(predict(data), 'timeout', 'cell', 'take.3')
        self.assertGreater(issue['minimum_ms'], issue['limit_ms'])
        data['cases'][0]['timeout_ms'] = 20000
        risk = predict(data)
        self.assertTrue(risk['ok'])
        self.assertTrue(any(w['code'] == 'time_risk' for w in risk['warnings']))
        self.assertTrue(risk['minimum_ms'] < 20000 < risk['estimate_ms'])

    def test_ready_timeout_after_first_and_subsequent_handoffs(self):
        data = explicit('variant')
        wait = data['tasks']['spray']['actions'][0]
        wait['timeout_ms'] = 100
        self.assertEqual(self.blocked(predict(data), 'timeout', 'spray', 'ready')['piece'], 'Panel_1')
        wait['timeout_ms'] = 3000
        self.assertEqual(self.blocked(predict(data), 'timeout', 'spray', 'ready')['piece'], 'Panel_2')

    def test_redundant_wait_cannot_erase_reset_dependency(self):
        data = load(EX / 'mixed.json')
        steps = data['tasks']['pick']['actions']
        steps[0]['timeout_ms'] = 6000
        original = self.blocked(predict(data), 'timeout', 'pick', 'ready')
        steps.insert(0, dict(id='idle', op='wait', signal='diPart', value=0))
        issue = self.blocked(predict(data), 'timeout', 'pick', 'ready')
        self.assertEqual(issue, original)
        self.assertEqual((issue['piece'], issue['minimum_ms']), ('Panel_2', 10182))
        with self.assertRaisesRegex(ValueError, '等待超时'):
            validate(data, EX)

    def test_unlatched_request_fails_both_lint_and_build(self):
        data = load(EX / 'relay.json')
        data['process']['actions'].insert(0, dict(id='pause', op='delay', ms=1000))
        data['tasks']['pick']['actions'].pop(0)
        with self.assertRaisesRegex(ValueError, '未交接'):
            validate(data, EX)
        self.blocked(predict(data), 'interlock', 'pick', 'toBuffer.3')

    def test_independent_preposition_is_not_a_minimum_wait(self):
        data = explicit('variant')
        moves = data['tasks']['spray']['actions']
        moves[0]['timeout_ms'] = 100
        moves.insert(0, dict(id='preposition', op='joint', point='above', speed=10))
        # The conveyor and an unbounded MoveAbsJ can overlap. Stop after one part.
        data['process']['batches'].pop()
        del data['layout']['right']
        outcome = predict(data)
        self.assertNotEqual(outcome.get('first_unmet', {}).get('step'), 'ready')
        self.assertEqual(outcome['windows'][0]['minimum_ms'], 0)

    def test_reset_deadline_has_its_own_origin(self):
        data = load(EX / 'relay.json')
        data['process']['actions'][0]['timeout_ms'] = 50000
        data['tasks']['pick']['actions'].insert(-1, dict(id='stall', op='delay', ms=52000))
        issue = self.blocked(predict(data), 'timeout', 'cell', 'relayPart.5')
        self.assertEqual(issue['minimum_ms'], 52000)

    def test_branch_and_unaligned_initial_orientation_are_advisory(self):
        data = explicit()
        data['tasks']['pick']['actions'].insert(
            1, dict(id='begin', op='linear', point='pick_clear', speed=200)
        )
        result = predict(data)
        self.assertTrue(
            any(w['code'] == 'orientation' and w['target'] == 'j1' for w in result['warnings'])
        )


class PreflightFiles(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / 'bad.json'
        data = load(EX / 'single.json')
        data['process']['clear'] = 3000
        self.path.write_text(json.dumps(data), encoding='utf8')

    def test_stage_and_run_do_not_launch(self):
        with self.assertRaises(PreflightFailure) as raised:
            stage(self.path, read_plan(self.path), self.root / 'build')
        self.assertFalse((self.root / 'build').exists())
        with patch('pipeline.sys.platform', 'win32'), patch('pipeline.subprocess.run') as launch:
            run = pipeline.run(self.path, self.root / 'trial', install='unused')
            launch.assert_not_called()
        self.assertEqual(run, load(self.root / 'trial/run.json'))
        self.assertEqual(run['failed'], 'preflight')
        self.assertEqual(run['first_unmet'], raised.exception.report['first_unmet'])
        self.assertEqual(run['stages']['generate']['status'], 'skipped')
        self.assertEqual([p.name for p in (self.root / 'trial').iterdir()], ['run.json'])

    def test_try_only_supplied_heights(self):
        original = self.path.read_bytes()
        out = self.root / 'try'
        result = attempts(self.path, out, [3000, 2100, 600, 1375, 1500])
        self.assertEqual(result, load(out / 'run.json'))
        self.assertFalse(result['delivered'])
        self.assertEqual(
            [r['status'] for r in result['attempts']], ['blocked', 'blocked', 'invalid', 'prechecked', 'prechecked']
        )
        self.assertEqual(result['selected'], 'pass-3/plan.json')
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual((out / 'pass-0/plan.json').read_bytes(), original)
        for record in result['attempts']:
            self.assertEqual(digest(out / record['plan']), record['sha256'])
            self.assertEqual(digest(out / record['report']), record['report_sha256'])
            current = load(out / record['plan'])
            current['process']['clear'] = 3000
            self.assertEqual(current, json.loads(original))
        self.assertFalse((out / 'pass-5').exists())
        with self.assertRaises(FileExistsError):
            attempts(self.path, out)
        for bad in [[math.nan], [0], [100] * 17]:
            with self.assertRaises(ValueError):
                attempts(self.path, self.root / 'invalid', bad)

    def test_invalid_station_never_stages(self):
        for i, code in enumerate(['unsupported_pick', 'unsupported_pick', 'static_overlap', 'unknown_model']):
            data = load(EX / 'single.json')
            layout = data['layout']
            if i == 0:
                del layout['source']
            elif i == 1:
                layout['source']['pose'][2] -= 200
            elif i == 2:
                layout['other'] = layout['source']
            else:
                data['assets']['arm'] = 'Robots/Unmapped'
                data['process']['clear'] = 3000
            self.path.write_text(json.dumps(data), encoding='utf8')
            with self.subTest(i=i), self.assertRaises(PreflightFailure) as raised:
                stage(self.path, read_plan(self.path), self.root / str(i))
            self.assertEqual(raised.exception.report['first_unmet']['code'], code)
            self.assertFalse((self.root / str(i)).exists())

    def test_time_risk_is_not_a_winner(self):
        data = load(EX / 'single.json')
        data['cases'][0]['timeout_ms'] = 20000
        self.path.write_text(json.dumps(data), encoding='utf8')
        only = attempts(self.path, self.root / 'only')
        self.assertEqual((only['status'], only['selected'], only['ok']), ('review', None, False))
        self.assertEqual(only['first_unmet']['code'], 'time_risk')
        out = self.root / 'try'
        result = attempts(self.path, out, [900, 800, 900])
        self.assertEqual([x['eligible'] for x in result['attempts']], [False, True, True])
        self.assertEqual(result['selected'], 'pass-2/plan.json')
        for trial in result['attempts']:
            self.assertEqual(load(out / trial['plan'])['cases'], data['cases'])

    def test_search_four_parameters_and_preserve_the_job(self):
        data = explicit()
        data['points'] = {'approach': dict(frame='world', xyz=[-2150,0,1375])}
        data['tasks']['pick']['actions'].insert(1, dict(id='first', op='joint', point='approach', speed=200))
        self.path.write_text(json.dumps(data), encoding='utf8')
        search = self.root / 'options.json'
        search.write_text(json.dumps(dict(clear=[900], bases={'picker': [[10,10,0,2]]},
                                          points={'approach': [[-2150,0,1200]]},
                                          speeds={'pick/first': [500]})), encoding='utf8')
        out = self.root / 'try'
        report = self.root / 'summary.json'
        cmd = [sys.executable, '-B', ROOT/'scripts/rsq.py', 'preflight', self.path, '--search', search,
               '--out',out,'--report',report]
        run = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        result = load(report)
        self.assertEqual(len(result['attempts']),16)
        self.assertEqual(result['score'], min(x['score'] for x in result['attempts'] if x['eligible']))
        self.assertEqual(len(result['attempts'][-1]['changes']),4)
        for trial in result['attempts']:
            plan = load(out / trial['plan'])
            self.assertEqual(plan['cases'], data['cases'])
            self.assertEqual(plan['process']['pick'], data['process']['pick'])
            self.assertEqual(plan['layout']['tray'], data['layout']['tray'])
        for bad in [{'cases': []}, {'bases': {'tray': [[0,0,0,0]]}}, {'points': {'fake': [[0,1,2]]}},
                    {'speeds': {'pick/move':[500]}}, {'clear': list(range(1,17)),
                                                     'speeds':{'pick/first':list(range(1,17))}}]:
            search.write_text(json.dumps(bad))
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                attempts(self.path, self.root / 'no', search=search)
            self.assertFalse((self.root / 'no').exists())

    def test_step_copy_is_reusable(self):
        out = self.root / 'try'
        result = attempts(EX / 'cad/cad.json', out)
        selected = out / result['selected']
        self.assertEqual(read_plan(selected), read_plan(EX / 'cad/cad.json'))
        stage(selected, read_plan(selected), self.root / 'next')
        self.assertEqual(load(self.root / 'next/preflight.json')['plan'], digest(selected))

    def test_cli_exit_codes_and_reports(self):
        for command in ('build', 'doctor', 'preflight', 'run', 'simulate'):
            folder = self.root / command
            report = folder.with_suffix('.json')
            args = ['--out', folder] if command != 'simulate' else []
            process = subprocess.run(
                [
                    sys.executable,
                    '-B',
                    ROOT / 'scripts/rsq.py',
                    command,
                    self.path,
                    *args,
                    '--report',
                    report,
                ],
                capture_output=True,
                text=True,
            )
            with self.subTest(command=command):
                self.assertEqual(process.returncode, 1, process.stderr)
                self.assertEqual(load(report)['first_unmet']['code'], 'unreachable')
                self.assertEqual(folder.exists(), command in ('run', 'preflight'))
                self.assertFalse((folder / 'run.ps1').exists())


@unittest.skipUnless(NATIVE, '需要新版实测目录')
class PackagePreflight(unittest.TestCase):
    root = Path(NATIVE or '.')
    source = root / 'one/SingleMove.rspag'

    def test_native_baselines(self):
        for name, folder in [
            ('single', 'one'),
            ('dual', 'eight'),
            ('variant', 'two'),
            ('relay', 'relay'),
            ('mixed', 'mix'),
            ('shared', 'shared'),
            ('cad/cad', 'w'),
            ('revision', 'revised'),
        ]:
            path = (self.root if name == 'revision' else EX) / (name + '.json')
            p = read_plan(path)
            package = self.root / folder / (p['name'] + '.rspag')
            meta, ir = checks.verify(path, p, package, include_ir=True)
            from preflight import evaluate

            offline = simulate(p)
            measured = evaluate(p, ir)
            with self.subTest(name=name):
                self.assertFalse(meta['legacy'])
                self.assertTrue(offline['ok'] and measured['ok'], measured.get('first_unmet'))
                self.assertEqual(offline['events'], measured['events'])
                self.assertEqual(offline['minimum_ms'], measured['minimum_ms'])
                self.assertEqual(measured['kind'], 'candidate')
                for role, robot in measured['robots'].items():
                    self.assertTrue(robot['modeled'])
                    self.assertEqual(robot['rapid_tcp']['xyz_mm'], robot['tcp']['xyz_mm'])
                    predicted = offline['robots'][role]['targets']
                    self.assertEqual(predicted.keys(), robot['targets'].keys())
                    for target, actual in robot['targets'].items():
                        for q, expected in zip(actual['joints_deg'], predicted[target]['joints_deg']):
                            self.assertAlmostEqual(q, expected, delta=0.00006, msg=f'{role} {target}')
                    self.assertTrue(
                        all(
                            t['source'] == 'RAPID' and t['error_mm'] < 0.01
                            for t in robot['targets'].values()
                        )
                    )
                for mode in ('first', 'reopened'):
                    trace = load(self.root / folder / mode / (mode + '.json'))
                    self.assertLessEqual(measured['minimum_ms'], trace['history'][-1]['ms'])
                    # The recorded count increase ends the current part's handshakes.
                    previous, observed = {}, []
                    for frame in trace['history']:
                        number = int(frame['id'].removeprefix('Panel_'))
                        for signal, value in frame['signals'].items():
                            if value > previous.get(signal, 0):
                                observed.append([number, 'placed' if signal == 'CompletedCount' else signal])
                        previous = frame['signals']
                    self.assertEqual(observed, [event[:2] for event in offline['events']], mode)

    def test_package_joint_and_tool_operands(self):
        p = read_plan(EX / 'single.json')
        for code, before, after in [
            ('target_mismatch', b'30.1289', b'33.1289'),
            ('axis_limit', b'30.1289', b'120.0000'),
            ('tool_mismatch', b'180.0000', b'190.0000'),
            (
                'tool_mismatch',
                b'1.00000000,0.00000000,0.00000000,0.00000000',
                b'0.00000000,1.00000000,0.00000000,0.00000000',
            ),
        ]:
            with self.subTest(code=code), TemporaryDirectory() as tmp:
                modified = Path(tmp) / 'altered.rspag'
                with ZipFile(self.source) as original, ZipFile(modified, 'w') as dest:
                    for item in original.infolist():
                        data = original.read(item)
                        if item.filename.endswith('PalletCycle.mod'):
                            self.assertIn(before, data)
                            data = data.replace(before, after, 1)
                        dest.writestr(item, data)
                report = simulate(p, candidate=modified)
                self.assertEqual(report['first_unmet']['code'], code)
                self.assertEqual(report['first_unmet']['step'], 'move.1')
                if code == 'tool_mismatch':
                    with self.assertRaisesRegex(ValueError, 'TCP'):
                        checks.verify(EX / 'single.json', p, modified)

    def test_candidate_out_of_plane_base_and_incomplete_tool(self):
        def replace(data, member, change):
            buffer = BytesIO()
            with ZipFile(BytesIO(data)) as src, ZipFile(buffer, 'w') as out:
                self.assertIn(member, src.namelist())
                for item in src.infolist():
                    value = src.read(item)
                    out.writestr(item, change(value) if item.filename == member else value)
            return buffer.getvalue()

        def tilt(data):
            index = data.index(b'<MechanismInstance ID="967"')
            start = data.index(b'<RowY>', index)
            end = data.index(b'<RowT>', start)
            return (
                data[:start]
                + b'<RowY><X Value="0" /><Y Value="0" /><Z Value="1" /><W Value="0" /></RowY>'
                b'<RowZ><X Value="0" /><Y Value="-1" /><Z Value="0" /><W Value="0" /></RowZ>'
                + data[end:]
            )

        p = read_plan(EX / 'single.json')
        for member, change, reason in [
            ('Stations/SingleMove.rsstn', lambda b: replace(b, 'PIM.xml', tilt), '基座旋转矩阵'),
            (
                'Backups/PickVC/RAPID/TASK1/PROGMOD/PalletCycle.mod',
                lambda b: b.replace(b'[2,[0,0,90],[1,0,0,0],0,0,0]', b'[]'),
                '完整载荷',
            ),
        ]:
            with self.subTest(member=member), TemporaryDirectory() as tmp:
                modified = Path(tmp) / 'invalid.rspag'
                modified.write_bytes(replace(self.source.read_bytes(), member, change))
                with self.assertRaisesRegex(ValueError, reason):
                    checks.verify(EX / 'single.json', p, modified)
                with self.assertRaisesRegex(ValueError, reason):
                    checks.verify(EX / 'single.json', p, modified, include_ir=True)
                with self.assertRaisesRegex(ValueError, reason):
                    simulate(p, candidate=modified)

    def test_existing_evidence_is_not_predicted(self):
        with (
            TemporaryDirectory() as tmp,
            patch('preflight.evaluate', side_effect=AssertionError('unexpected prediction')),
        ):
            result = pipeline.run(EX / 'single.json', Path(tmp) / 'run', evidence=self.root / 'one')
            self.assertTrue(result['delivered'])

    def test_replan_does_not_generate_unreachable_revision(self):
        with TemporaryDirectory() as tmp:
            doc = load(EX / 'single.json')
            doc['process']['clear'] = 3000
            revised = Path(tmp) / 'unreachable.json'
            revised.write_text(json.dumps(doc), encoding='utf8')
            out = Path(tmp) / 'rebuild'
            result = replan(EX / 'single.json', self.source, revised, out)
            self.assertEqual(result['status'], 'blocked')
            self.assertEqual(result['first_unmet']['code'], 'unreachable')
            self.assertFalse(out.exists())
