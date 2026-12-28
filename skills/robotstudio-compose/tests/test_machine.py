"""End-to-end v3 project, module and candidate selection checks."""

import importlib.util
import json
import math
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load

HAVE_NUMPY = importlib.util.find_spec('numpy') is not None
if HAVE_NUMPY:
    from robotics import machine
    from robotics.project import encode, file_digest, sha

PLAN = ROOT / 'examples' / 'mechanisms' / 'gauge.json'
REQUEST = ROOT / 'examples' / 'synthesis'


@unittest.skipUnless(HAVE_NUMPY, '需要 NumPy')
class Machine(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.d = Path(self.temp.name)
        self.raw = load(PLAN)
        self.source = PLAN.read_bytes()

    def cli(self, *args, code=0):
        call = subprocess.run(
            [sys.executable, '-B', ROOT / 'scripts' / 'rsq.py', *args],
            capture_output=True,
            text=True,
            cwd=self.d,
            encoding='utf8',
        )
        self.assertEqual(call.returncode, code, call.stderr or call.stdout[:500])
        return json.loads(call.stderr if code == 2 else call.stdout)

    def test_compile_and_discover(self):
        info = self.cli('discover', '--kind', 'assembly', '--module', PLAN.parent / 'indexer.json')
        self.assertEqual(info['modules'][0]['sha256'], self.raw['modules'][0]['sha256'])
        out = self.d / 'compile'
        self.assertEqual(self.cli('compile', PLAN, '--out', out)['status'], 'compiled')
        self.assertEqual(
            (out / 'indexer.json').read_bytes(), (PLAN.parent / 'indexer.json').read_bytes()
        )
        self.assertIn('Probe', (out / 'model.xml').read_text())
        self.assertFalse((out / 'project.zip').exists())
        self.assertEqual(self.cli('lint', out / 'plan.json')['joints'], ['Swing', 'Slide'])
        self.assertFalse(self.cli('simulate', PLAN, '--block', 'Permit', code=1)['ok'])

    def test_run_and_original_bytes(self):
        out = self.d / 'project'
        result = machine.run(self.raw, self.source, PLAN.parent, out, 'kinematic')
        self.assertEqual(result['status'], 'preview')
        self.assertFalse(result['delivered'])
        self.assertTrue(result['pending'])
        archive = out / 'project.zip'
        self.assertEqual(result['sha256'], file_digest(archive))
        for path in (out, archive):
            proof = machine.audit(self.raw, self.source, PLAN.parent, path)
            self.assertTrue(proof['reproduced'])
            self.assertFalse(proof['delivered'])
            self.assertEqual(proof['status'], 'preview')
        with self.assertRaises(ValueError):
            machine.audit(self.raw, self.source + b' ', PLAN.parent, archive)
        with self.assertRaises(ValueError):
            machine.audit(self.raw, self.source, PLAN.parent, archive, 'mujoco')
        with self.assertRaises(FileExistsError):
            machine.run(self.raw, self.source, PLAN.parent, out, 'kinematic')
        alternate = self.d / 'changed.zip'
        with zipfile.ZipFile(archive) as z:
            rows = {k: z.read(k) for k in z.namelist()}
        tr = json.loads(rows['trace.json'])
        tr['frames'][10]['signals']['Acquire'] = True
        rows['trace.json'] = encode(tr)
        m = json.loads(rows['run.json'])
        m['files']['trace.json'] = sha(rows['trace.json'])
        rows['run.json'] = encode(m)
        with zipfile.ZipFile(alternate, 'w') as z:
            for key, blob in rows.items():
                z.writestr(key, blob)
        self.assertFalse(self.cli('audit', PLAN, alternate, code=1)['reproduced'])
        (out / 'other').touch()
        with self.assertRaises(ValueError):
            machine.audit(self.raw, self.source, PLAN.parent, out)

    def test_failed_program_retains_no_package(self):
        out = self.d / 'failed'
        self.raw['checks'][0]['targets'][0][0] += 0.1
        source = encode(self.raw)
        result = machine.run(self.raw, source, PLAN.parent, out, 'kinematic')
        self.assertEqual(result['status'], 'failed')
        self.assertFalse((out / 'project.zip').exists())
        proof = machine.audit(self.raw, source, PLAN.parent, out)
        self.assertTrue(proof['reproduced'])
        self.assertFalse(proof['ok'])

    def test_module_fixture_must_fail_its_own_contract(self):
        out = self.d / 'good'
        report = self.cli('certify', PLAN, '--block', 'Acquire', '--backend', 'kinematic', '--out', out)
        self.assertFalse(report['certified'])
        self.assertEqual(report['status'], 'logic_only')
        self.assertTrue(report['positive'])
        self.assertEqual(report['local_checks'], {'ProbeAt': 6})
        self.assertEqual(report['negatives'][0]['detected_by'], ['ProbeAt'])
        self.assertEqual(report, load(out / 'certification.json'))
        self.assertTrue(load(out / 'positive' / 'verdict.json')['ok'])
        self.assertFalse(load(out / 'negative-0' / 'verdict.json')['ok'])
        for signal in ('Permit', 'Fault'):
            bad = self.cli(
                'certify',
                PLAN,
                '--block',
                signal,
                '--backend',
                'kinematic',
                '--out',
                self.d / signal,
                code=1,
            )
            self.assertEqual(bad['undetected'], ['ProbeAt'])

    @unittest.skipUnless(importlib.util.find_spec('mujoco'), '需要 MuJoCo')
    def test_block_detected_by_module_cannot_mask_collision(self):
        raw = load(ROOT / 'examples/control/inspect.json')
        del raw['inputs']
        mod = dict(
            params={},
            checks=[dict(kind='signal', signal='Enable', value=True)],
            steps=[
                dict(op='set', signal='Enable', value=True),
                {
                    'op': 'if',
                    'signal': 'Enable',
                    'value': True,
                    'then': [dict(op='delay', seconds=0.05)],
                    'else': [dict(op='joint', to={'Ram': 0.06})],
                },
            ],
        )
        blob = encode(dict(version=1, exports={'StopOnFault': mod}))
        (self.d / 'fixture.json').write_bytes(blob)
        raw.update(
            modules=[dict(path='fixture.json', sha256=sha(blob))],
            obstacles=[dict(kind='box', size=[0.01] * 3, pose=[0.06, 0, 0.1, 0, 0, 0])],
            checks=[dict(kind='duration', maximum=3)],
            program={'Test': [dict(op='call', name='StopOnFault', args={})]},
        )
        (self.d / 'plan.json').write_bytes(encode(raw))
        r = self.cli(
            'certify', self.d / 'plan.json', '--block', 'Enable', '--out', self.d / 'proof', code=1
        )
        self.assertTrue(r['positive'])
        self.assertFalse(r['certified'])
        self.assertEqual(r['negatives'][0]['detected_by'], ['StopOnFault'])
        self.assertEqual(r['first_unmet']['code'], 'contact')
        self.assertEqual(r['first_unmet']['blocked'], 'Enable')

    def test_unexercised_export(self):
        mod = load(PLAN.parent / 'indexer.json')
        mod['exports']['Another'] = mod['exports']['ProbeAt']
        (self.d / 'indexer.json').write_bytes(encode(mod))
        self.raw['modules'][0]['sha256'] = sha(encode(mod))
        result = machine.certify(
            self.raw, encode(self.raw), self.d, self.d / 'cases', 'kinematic', ['Acquire']
        )
        self.assertFalse(result['ok'])
        self.assertEqual(result['unexercised'], ['Another'])

    def certification_case(self, exports, program, name='fault'):
        code = encode(dict(version=1, exports=exports))
        (self.d / 'indexer.json').write_bytes(code)
        self.raw['modules'][0]['sha256'] = sha(code)
        self.raw.update(program=program, checks=[dict(kind='duration', maximum=6)])
        return machine.certify(self.raw, encode(self.raw), self.d, self.d / name, 'kinematic', ['Fired'])

    def test_another_tasks_pulse_is_observation_only(self):
        idle = dict(
            params={},
            steps=[dict(op='delay', seconds=0.4)],
            checks=[dict(kind='pulse', signal='Fired', count=1, minimum=0.1)],
        )
        other = [
            dict(op='set', signal='Fired', value=True),
            dict(op='delay', seconds=0.1),
            dict(op='set', signal='Fired', value=False),
        ]
        result = self.certification_case(
            {'First': idle}, {'Arm': [dict(op='call', name='First', args={})], 'Other': other}
        )
        self.assertTrue(result['positive'])
        self.assertFalse(result['ok'])
        self.assertEqual(result['invocations'][0]['observed'], ['Fired'])
        self.assertEqual(result['negatives'][0]['detected_by'], [])

    def test_repeated_call_must_own_its_own_edge(self):
        high = dict(op='set', signal='Fired', value=True)
        low = dict(op='set', signal='Fired', value=False)
        call = dict(op='call', name='Fire', args={})
        export = dict(params={}, steps=[high], checks=[dict(kind='signal', signal='Fired', value=True)])
        report = self.certification_case({'Fire': export}, {'Arm': [call, call, low, call, low]})
        self.assertTrue(report['positive'])
        self.assertFalse(report['ok'])
        rows = report['invocations']
        self.assertEqual(len({r['site'] for r in rows}), 3)
        self.assertEqual([r['detected'] for r in rows], [['Fired'], [], ['Fired']])
        self.assertEqual(report['first_unmet']['site'], rows[1]['site'])

    def test_repeat_and_unrolled_writes_have_the_same_distinct_sites(self):
        def set_signal(key, value):
            return dict(op='set', signal=key, value=value)

        high = set_signal('Fired', True)
        low = set_signal('Fired', False)
        gate = dict(
            op='if',
            signal='Fired',
            value=True,
            then=[set_signal('Gate', True)],
            **{'else': [set_signal('Gate', False)]},
        )
        cycle = dict(
            op='if',
            signal='Gate',
            value=True,
            then=[high, dict(op='delay', seconds=0.05), gate, low],
            **{'else': [dict(op='delay', seconds=0.2)]},
        )
        check = dict(kind='pulse', signal='Fired', count=2, minimum=0.1)
        program = {'Arm': [set_signal('Gate', True), dict(op='call', name='Fire', args={})]}
        ids = []
        for name, steps in [
            ('repeat', [dict(op='repeat', count=2, steps=[cycle])]),
            ('unrolled', [cycle, cycle]),
        ]:
            export = dict(params={}, steps=steps, checks=[check])
            report = self.certification_case({'Fire': export}, program, name)
            self.assertTrue(report['positive'])
            self.assertFalse(report['ok'])
            self.assertEqual(report['negatives'][0]['detected_by'], [])
            ids.append(report['invocations'][0]['outputs']['Fired'])
        self.assertEqual(len(set(ids[0])), 2)
        self.assertEqual(ids[0], ids[1])

    def test_nested_calls_and_condition_keep_identity(self):
        action = dict(op='set', signal='Fired', value=True)
        check = dict(kind='signal', signal='Fired', value=True)
        child = dict(params={}, steps=[action], checks=[check])
        conditional = dict(
            op='if',
            signal='Fired',
            value=False,
            then=[dict(op='call', name='Child', args={})],
            **{'else': [dict(op='delay', seconds=0.1)]},
        )
        outer = dict(params={}, steps=[conditional], checks=[check])
        result = self.certification_case(
            {'Child': child, 'Parent': outer}, {'Arm': [dict(op='call', name='Parent', args={})]}
        )
        self.assertTrue(result['ok'], result)
        rows = {c['module']: c for c in result['invocations']}
        self.assertEqual(rows['Child']['parent'], rows['Parent']['site'])

    def test_module_cannot_certify_an_out_and_back_motion_during_a_hold(self):
        self.raw['assembly']['links'][1].update(limits=[-0.1, 6.4], speed=26)
        self.raw.update(
            dt=0.25,
            program={'Arm': [dict(op='call', name='IndexAndCheck', args={})]},
            checks=[dict(kind='axis', joint='Swing', value=math.tau, tolerance=0.00001)],
        )
        for orient in (False, True):
            offset = 0 if orient else 0.38
            self.raw['assembly']['links'][2]['origin'][0] = offset
            goal = [0.2 + offset, 0.1, 0.25] + ([0, 0, 0] if orient else [])
            export = dict(
                params={},
                steps=[
                    dict(op='set', signal='Clamp', value=True),
                    dict(op='joint', to={'Swing': math.tau}),
                    dict(op='set', signal='Clamp', value=False),
                ],
                checks=[
                    dict(kind='interlock', signal='Clamp', tool='Probe', target=goal, tolerance=1e-4)
                ],
            )
            code = encode(dict(version=1, exports={'IndexAndCheck': export}))
            (self.d / 'indexer.json').write_bytes(code)
            self.raw['modules'][0]['sha256'] = sha(code)
            result = machine.certify(
                self.raw, encode(self.raw), self.d, self.d / str(orient), 'kinematic', ['Clamp']
            )
            self.assertFalse(result['positive'])
            self.assertEqual(result['status'], 'failed')
            self.assertEqual(result['first_unmet']['module'], 'IndexAndCheck')
            self.assertAlmostEqual(result['first_unmet']['actual'], math.pi if orient else 0.76)
            self.assertEqual(result['first_unmet']['worst_at'], 0.375)
            self.assertFalse(result['negatives'])

    def test_candidate_audit_and_altered_search(self):
        req = REQUEST / 'sector.json'
        out = self.d / 'choices'
        summary = machine.design(req, out, 'kinematic')
        self.assertEqual(summary['topology'], 'RPP')
        self.assertTrue(machine.audit_design(req, out, fingerprint=file_digest(req))['reproduced'])
        self.assertFalse(machine.audit_design(req, out, fingerprint='0' * 64)['ok'])
        (out / 'search.json').write_bytes((out / 'search.json').read_bytes() + b' ')
        self.assertFalse(machine.audit_design(req, out)['ok'])
        with self.assertRaisesRegex(ValueError, 'mujoco'):
            machine.design(REQUEST / 'strip.json', self.d / 'unchecked', 'kinematic')

    def test_new_behavior_must_preserve_design_and_meet_request(self):
        request = REQUEST / 'sector.json'
        selected = self.d / 'search'
        machine.design(request, selected, 'kinematic')
        raw = load(selected / 'plan.json')
        plan = self.d / 'alternate.json'
        script = raw['program']['Process']
        action = dict(
            params={},
            steps=script[1:4],
            checks=[dict(kind='pulse', signal='Stamp', count=1, minimum=0.15)],
        )
        data = encode(dict(version=1, exports={'StampOnce': action}))
        (self.d / 'stamp.json').write_bytes(data)
        raw['modules'] = [dict(path='stamp.json', sha256=sha(data))]
        script[1:4] = [dict(op='call', name='StampOnce', args={})]
        plan.write_bytes(encode(raw))
        verified = machine.audit_design(request, selected, control=plan)
        self.assertTrue(verified['ok'], verified.get('first_unmet'))
        self.assertEqual(verified['control'], file_digest(plan))
        self.assertNotEqual(verified['control'], verified['plan'])
        self.assertEqual(verified['modules'], {'stamp.json': sha(data)})
        # The generic plan checks counts and dwell minima, but the request fixes the stamp locations.
        script[1], script[2] = script[2], script[1]
        plan.write_bytes(encode(raw))
        bad = machine.audit_design(request, selected, control=plan)
        self.assertTrue(bad['execution']['ok'])
        self.assertFalse(bad['independent']['ok'])
        self.assertFalse(bad['ok'])
        raw['checks'][0]['tolerance'] = 0.2
        plan.write_bytes(encode(raw))
        self.assertIn(
            '只允许改', machine.audit_design(request, selected, control=plan)['first_unmet']['reason']
        )

    def test_unsolved_keeps_rejections(self):
        out = self.d / 'impossible'
        req = REQUEST / 'impossible.json'
        summary = machine.design(req, out, 'kinematic')
        self.assertIsNone(summary['selected'])
        self.assertEqual(summary['status'], 'unsolved')
        self.assertFalse((out / 'plan.json').exists())
        self.assertTrue(
            all(not row['ok'] and row['first_unmet'] for row in load(out / 'search.json')['candidates'])
        )
        audited = machine.audit_design(req, out)
        self.assertTrue(audited['reproduced'])
        self.assertFalse(audited['solution'])
