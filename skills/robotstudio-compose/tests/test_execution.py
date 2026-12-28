"""Exercise the same edit and execution contract on all three source families."""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load
from robotics.execution import execute
from robotics.workcell import load_cell

EX = ROOT / 'examples'
SINGLE = EX / 'single.json'
TRANSFER = EX / 'platform/transfer.json'
GAUGE = EX / 'mechanisms/gauge.json'
MJ = importlib.util.find_spec('mujoco') is not None
NUMPY = importlib.util.find_spec('numpy') is not None


def interference(in_frame):
    stop = {'kind': 'box', 'pose': [0, 0, 0.1, 0, 0, 0], 'size': [0.02] * 3}
    rack = dict(
        id='Rack',
        joint='fixed',
        parent='base',
        origin=[0] * 6,
        shapes=[dict(kind='box', pose=[0] * 6, size=[0.2, 0.1, 0.02])],
    )
    if in_frame:
        rack['shapes'].append(stop)
    carriage = dict(
        id='X',
        joint='prismatic',
        parent='Rack',
        origin=[0] * 6,
        axis=[1, 0, 0],
        limits=[-0.1, 0.1],
        speed=0.1,
        home=-0.05,
        shapes=[stop],
    )
    return dict(
        version=3,
        name='LinearStage',
        dt=0.05,
        assembly=dict(links=[rack, carriage], tools={'Tip': dict(link='X', pose=stop['pose'])}),
        obstacles=[] if in_frame else [stop],
        program={'Slide': [dict(op='joint', to={'X': 0.05})]},
        checks=[dict(kind='at', tool='Tip', target=[0.05, 0, 0.1], tolerance=0.0001)],
    )


class Execution(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = Path(d.name)

    def cli(self, *args, code=0):
        proc = subprocess.run(
            [sys.executable, '-B', ROOT / 'scripts/rsq.py', *args],
            cwd=self.d,
            text=True,
            encoding='utf-8',
            capture_output=True,
        )
        self.assertEqual(proc.returncode, code, proc.stderr or proc.stdout[:500])
        return json.loads(proc.stderr if code == 2 else proc.stdout)

    def test_discover_model_edit_and_existing_commands(self):
        desc = self.cli('discover', '--unified')
        self.assertEqual(set(desc['families']), {'platform', 'assembly', 'abb', 'coupled'})
        info = self.cli('model', TRANSFER, '--out', 'model')
        change = dict(
            fingerprint=info['fingerprint'],
            prepend={'task/load': [dict(op='delay', args={'seconds': 0.2})]},
        )
        (self.d / 'edit.json').write_text(json.dumps(change))
        new = self.cli('model', 'model', '--changes', 'edit.json', '--out', 'new')
        self.assertNotEqual(new['fingerprint'], info['fingerprint'])
        self.cli('execute', 'new', '--fingerprint', info['fingerprint'], code=2)
        result = self.cli('execute', 'new/cell.json', '--fingerprint', new['fingerprint'])
        self.assertEqual(self.cli('simulate', 'new'), result['result'])
        self.assertEqual(self.cli('lint', 'new')['plan'], result['plan'])
        self.assertEqual(result['model'], new['fingerprint'])
        self.assertFalse(result['delivered'])
        self.cli('model', 'model', '--changes', 'edit.json', code=2)
        self.cli('execute', 'model', '--report', 'model/report.json', code=2)
        self.assertFalse((self.d / 'model/report.json').exists())

    def test_delay_across_three_backends(self):
        cases = [(SINGLE, 'pick'), (TRANSFER, 'load')]
        if NUMPY:
            cases.append((GAUGE, 'Gate'))
        for path, task in cases:
            with self.subTest(task=task):
                cell = load_cell(path)
                changes = dict(
                    fingerprint=cell.fingerprint,
                    prepend={'task/' + task: [dict(op='delay', args={'seconds': 0.2})]},
                )
                prefix = cell.save(self.d / task, changes)
                one = execute(cell)
                two = execute(prefix)
                metric = 'estimated_duration_s' if cell.family == 'abb' else 'duration_s'
                self.assertTrue(one['ok'] and two['ok'])
                self.assertAlmostEqual(two['summary'][metric] - one['summary'][metric], 0.2)
                self.assertEqual(one['summary']['actions'] + 1, two['summary']['actions'])
                self.assertEqual(two['summary']['checks'], one['summary']['checks'])

    def test_compiler_does_not_execute_mutable_cache(self):
        cell = load_cell(TRANSFER)
        cell.prepared[0]['tasks']['load']['steps'].clear()
        result = execute(cell, action='compile', out=self.d / 'compiled')
        self.assertEqual(result['status'], 'compiled')
        self.assertEqual((self.d / 'compiled/plan.json').read_bytes(), TRANSFER.read_bytes())
        self.assertTrue(load(self.d / 'compiled/resolved.json')['tasks']['load']['steps'])
        cell.graph['checks'].clear()
        with self.assertRaises(ValueError):
            execute(cell)

    def test_route_constraints_before_output(self):
        out = self.d / 'bad'
        for path, options in [
            (SINGLE, dict(backend='mujoco')),
            (SINGLE, dict(action='run', out=out)),
            (SINGLE, dict(action='stage', install=self.d, out=out)),
            (TRANSFER, dict(action='stage', out=out)),
            (TRANSFER, dict(action='audit')),
            (TRANSFER, dict(action='run', backend='robotstudio', evidence=self.d, out=out)),
            (TRANSFER, dict(action='lint', retry=True)),
            (TRANSFER, dict(block='missing')),
            (SINGLE, dict(action='preflight', project=self.d)),
            (SINGLE, dict(action='audit', backend='offline', evidence=self.d, out=out)),
        ]:
            with self.subTest(options=options), self.assertRaises(ValueError):
                execute(path, **options)
            self.assertFalse(out.exists())

    def test_failure_and_pending(self):
        failed = execute(EX / 'dual.json', block='SprayDone')
        self.assertFalse(failed['ok'] or failed['delivered'])
        self.assertEqual(failed['first_unmet']['piece'], 'Panel_1')
        self.assertEqual(failed['first_unmet']['signal'], 'SprayDone')
        self.assertEqual(failed['status'], 'blocked')
        evidence = self.d / 'empty'
        evidence.mkdir()
        missing = execute(SINGLE, action='audit', evidence=evidence, out=self.d / 'failed')
        self.assertEqual(missing['status'], 'pending')
        self.assertTrue(missing['pending'])
        self.assertFalse(missing['ok'] or missing['delivered'])
        self.assertFalse((self.d / 'failed/delivery.zip').exists())
        stage = execute(SINGLE, action='stage', out=self.d / 'first')
        self.assertTrue(stage['ok'] and stage['pending'])
        self.assertEqual(stage['status'], 'staged')
        self.assertFalse(stage['delivered'])

    def test_platform_execution_replay_and_failed_run(self):
        cell = load_cell(TRANSFER).save(self.d / 'model')
        out = self.d / 'run'
        run = execute(cell, action='run', out=out)
        self.assertTrue(run['delivered'])
        for source in (out, out / 'project.zip'):
            verified = execute(self.d / 'model', action='audit', project=source)
            self.assertTrue(verified['result']['reproduced'])
            self.assertEqual(run['model'], verified['model'])
            self.assertEqual(run['summary'], verified['summary'])
            self.assertEqual(verified['backend'], 'kinematic')
        with self.subTest('mismatched source'):
            wrong = execute(EX / 'platform/crossing.json', action='audit', project=out / 'project.zip')
            self.assertFalse(wrong['ok'] or wrong['delivered'])
            self.assertTrue(wrong['first_unmet'])
        failed = execute(EX / 'platform/crossing.json', action='run', out=self.d / 'crossing')
        self.assertFalse(failed['delivered'])
        self.assertTrue(failed['first_unmet'])
        recovered = execute(
            EX / 'platform/crossing.json', action='run', out=self.d / 'replanned', retry=True
        )
        self.assertTrue(recovered['delivered'])
        self.assertEqual(len(recovered['result']['attempts']), 2)

    @unittest.skipUnless(NUMPY, '需要 NumPy')
    def test_kinematic_assembly_remains_preview_in_archive(self):
        model = load_cell(GAUGE).save(self.d / 'model')
        preview = execute(model, action='run', backend='kinematic', out=self.d / 'preview')
        proof = execute(model, action='audit', project=self.d / 'preview/project.zip')
        for result in (preview, proof):
            self.assertEqual(result['status'], 'preview')
            self.assertTrue(result['ok'] and result['pending'])
            self.assertFalse(result['delivered'] or result['summary']['verified_contacts'])
        blocked = execute(model, block='Permit')
        self.assertTrue(blocked['first_unmet'])
        self.assertFalse(blocked['ok'])

    @unittest.skipUnless(MJ, '需要 MuJoCo')
    def test_adjacent_and_external_fixtures_block_all_delivery_paths(self):
        for parent in (True, False):
            path = self.d / f'{parent}.json'
            path.write_text(json.dumps(interference(parent)))
            out = self.d / f'run-{parent}'
            stage = self.d / f'first-{parent}'
            cell = load_cell(path)
            run = execute(cell, action='run', out=out)
            self.assertEqual(run['backend'], 'mujoco')
            for result in [
                run,
                execute(cell, action='preflight'),
                execute(cell, action='audit', project=out),
                execute(cell, action='stage', out=stage),
                execute(cell, action='audit', evidence=out, out=self.d / f'check-{parent}'),
            ]:
                self.assertFalse(result['ok'] or result['delivered'])
                self.assertEqual(result['first_unmet']['code'], 'contact')
                self.assertAlmostEqual(result['first_unmet']['t'], 0.3083333333)
            self.assertFalse((out / 'project.zip').exists() or stage.exists())
            self.assertFalse((self.d / f'check-{parent}/delivery.zip').exists())

    @unittest.skipUnless(MJ, '需要 MuJoCo')
    def test_contact_precedes_a_wrong_final_pose_everywhere(self):
        raw = interference(True)
        raw['checks'][0]['target'][0] = 0.04
        path = self.d / 'dual-fault.json'
        path.write_text(json.dumps(raw))
        failed = self.d / 'failed'
        results = [
            execute(path, action='preflight'),
            execute(path, action='run', out=failed),
            execute(path, action='audit', project=failed),
            execute(path, action='stage', out=self.d / 'stage'),
            execute(path, action='audit', evidence=failed, out=self.d / 'review'),
        ]
        for result in results:
            self.assertFalse(result['ok'] or result['delivered'])
            self.assertEqual(result['first_unmet']['code'], 'contact')
            self.assertAlmostEqual(result['first_unmet']['t'], 0.3083333333)
        self.assertFalse((self.d / 'stage').exists())
        self.assertEqual(load(self.d / 'review/run.json')['status'], 'failed')

    @unittest.skipUnless(
        MJ
        and all(os.getenv(k) for k in ('RSQ_TEST_INTEGRATION', 'RSQ_TEST_BRIDGE', 'RSQ_TEST_ASSEMBLY')),
        '需要三类原生证据',
    )
    def test_pending_and_truncated_evidence_across_families(self):
        for plan, origin, binding in (
            (SINGLE, Path(os.environ['RSQ_TEST_INTEGRATION']) / 'one', None),
            (
                EX / 'platform/handoff.json',
                Path(os.environ['RSQ_TEST_BRIDGE']),
                EX / 'platform/handoff-abb.json',
            ),
            (GAUGE, Path(os.environ['RSQ_TEST_ASSEMBLY']) / 'gauge', None),
        ):
            model = load_cell(plan, binding=binding)
            evidence = self.d / model.family
            package = next(origin.glob('*.rspag'))
            evidence.mkdir()
            shutil.copyfile(package, evidence / package.name)
            for label, expected in (('missing', 'pending'), ('truncated', 'failed')):
                if label == 'truncated':
                    with (evidence / package.name).open('r+b') as handle:
                        handle.truncate(512)
                    for mode in ('first', 'reopened'):
                        (evidence / mode).mkdir()
                        for file in (origin / mode).iterdir():
                            if file.is_file() and file.suffix in ('.log', '.json'):
                                shutil.copyfile(file, evidence / mode / file.name)
                out = self.d / (model.family + '-' + label)
                result = execute(model, action='audit', evidence=evidence, out=out)
                self.assertEqual(result['status'], expected, result['first_unmet'])
                self.assertFalse(result['ok'] or result['delivered'])
                self.assertTrue(result['first_unmet']['reason'])
                target = out / 'native' if binding else out
                saved = load(target / 'run.json')
                self.assertEqual(saved['status'], expected)
                self.assertEqual(saved['first_unmet'], result['first_unmet'])
                self.assertFalse((target / 'delivery.zip').exists())

    @unittest.skipUnless(os.getenv('RSQ_TEST_INTEGRATION'), '需要 ABB 实测')
    def test_abb_restored_model_against_native_measurements(self):
        cell = load_cell(SINGLE).save(self.d / 'model')
        evidence = Path(os.environ['RSQ_TEST_INTEGRATION']) / 'one'
        preview = execute(cell, action='preflight', candidate=evidence / 'SingleMove.rspag')
        self.assertTrue(preview['result']['package'])
        proof = execute(cell, action='audit', evidence=evidence, out=self.d / 'verified')
        self.assertTrue(proof['delivered'] and proof['pending'])
        self.assertAlmostEqual(proof['summary']['reopened_s'], 27.552)
        changed = cell.save(
            self.d / 'changed', dict(fingerprint=cell.fingerprint, set={'device/picker': {'clear': 1.4}})
        )
        wrong = execute(changed, action='audit', evidence=evidence, out=self.d / 'wrong')
        self.assertFalse(wrong['ok'] or wrong['delivered'])
        self.assertFalse((self.d / 'wrong/delivery.zip').exists())

    @unittest.skipUnless(os.getenv('RSQ_TEST_ASSEMBLY') and MJ, '需要机构实测及 MuJoCo')
    def test_assembly_restored_model_against_two_sessions(self):
        cell = load_cell(GAUGE).save(self.d / 'model')
        evidence = Path(os.environ['RSQ_TEST_ASSEMBLY']) / 'gauge'
        proof = execute(cell, action='audit', evidence=evidence, out=self.d / 'verified')
        self.assertTrue(proof['delivered'] and proof['summary']['verified_contacts'])
        self.assertEqual(proof['summary']['first_s'], 8.15)
        self.assertEqual(proof['summary']['reopened_s'], 8.15)

    @unittest.skipUnless(os.getenv('RSQ_TEST_BRIDGE'), '需要双端实测')
    def test_bound_platform_restores_mapping_and_cross_checks(self):
        cell = load_cell(EX / 'platform/handoff.json', binding=EX / 'platform/handoff-abb.json').save(
            self.d / 'bound'
        )
        proof = execute(
            cell.snapshot, action='audit', evidence=os.environ['RSQ_TEST_BRIDGE'], out=self.d / 'proof'
        )
        self.assertTrue(proof['delivered'])
        self.assertTrue(proof['summary']['binding_verified'])
        self.assertEqual(proof['backend'], 'robotstudio')
        self.assertEqual(len(proof['result']['checks']), 12)
        self.assertEqual(proof['summary']['reopened_s'], 28.008)
        execute(cell, action='run', out=self.d / 'simulated')
        sim = execute(cell, action='audit', project=self.d / 'simulated/project.zip')
        self.assertTrue(sim['ok'])
        self.assertFalse(sim['summary']['binding_verified'])
        self.assertIn('设备绑定', ' '.join(sim['pending']))
