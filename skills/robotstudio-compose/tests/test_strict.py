"""Strict acceptance must bind the entire experiment, including unscored samples."""

import math
import os
import shutil
import sys
import tempfile
import unittest
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load
from robotics import batch, strict
from robotics.project import encode, put, sha

EX = ROOT / 'examples/strict'
PLANS = {
    'vent': EX / 'answer/plan.json',
    'feed': ROOT / 'examples/topology/transmission.json',
    'lift': ROOT / 'examples/dynamics/transfer.json',
}
PHYSICS = find_spec('numpy') is not None and find_spec('mujoco') is not None


@unittest.skipUnless(find_spec('numpy'), '冻结严格题单需要 NumPy')
class Strict(unittest.TestCase):
    def setUp(self):
        if keep := os.getenv('RSQ_TEST_STRICT_OUT'):
            self.root = Path(keep).resolve() / self._testMethodName
            self.root.mkdir(parents=True)
        else:
            td = tempfile.TemporaryDirectory()
            self.addCleanup(td.cleanup)
            self.root = Path(td.name)
        self.source = self.root / 'questions'
        self.source.mkdir()
        for path in EX.iterdir():
            if path.is_file():
                put(self.source / path.name, path.read_bytes())
        self.lock = self.root / 'lock'
        self.answers = self.root / 'answers'
        self.answers.mkdir()
        self.out = self.root / 'first'

    def issue(self, *keys, hidden=True):
        rows = [r for r in load(EX / 'suite.json')['cases'] if not keys or r['id'] in keys]
        if not hidden:
            for row in rows:
                row.pop('hidden', None)
        path = self.source / 'default.json'
        put(path, {'cases': rows})
        frozen = batch.freeze(path, self.lock)
        self.assertEqual(frozen['format'], 'rsq.batch/2')
        self.fp = frozen['fingerprint']
        self.assertEqual(self.fp, sha((self.lock / 'lock.json').read_bytes()))
        put(self.root / 'issued.json', frozen)

    def submit(self, key, version=0, raw=None):
        folder = self.answers / key / str(version)
        folder.mkdir(parents=True)
        put(folder / 'plan.json', PLANS[key].read_bytes() if raw is None else raw)
        return folder

    def grade(self):
        return batch.run(self.lock, self.answers, self.out, fingerprint=self.fp)

    def replay(self, key, version=0, **kwargs):
        return strict.judge(
            self.lock,
            key,
            self.answers / key / str(version),
            self.out / key / str(version) / 'run',
            fingerprint=self.fp,
            **kwargs,
        )

    def test_default_strict_isolation_and_bytes(self):
        self.issue('vent')
        public = self.lock / 'public/vent'
        self.assertEqual(
            {p.name for p in public.iterdir()}, {'brief.md', 'engineering.json', 'inputs.json'}
        )
        for path in public.iterdir():
            self.assertNotIn(b'59.9', path.read_bytes())
        self.assertEqual(batch._verify(self.lock, self.fp)[0]['trials'], 3)
        for relative in (
            'public/vent/engineering.json',
            'public/vent/inputs.json',
            'public/vent/brief.md',
            'private/vent/hidden.json',
            'private/vent/rules.json',
            'private/vent/contract.json',
            'private/suite.json',
        ):
            with self.subTest(path=relative):
                folder = self.root / relative.replace('/', '_')
                shutil.copytree(self.lock, folder)
                path = folder / relative
                path.write_bytes(path.read_bytes() + b'\n')
                with self.assertRaises(ValueError):
                    batch._verify(folder, self.fp)
        put(public / 'extra.json', [])
        with self.assertRaisesRegex(ValueError, '目录成员'):
            self.grade()

    def test_old_manifest_keeps_its_version_and_layout(self):
        frozen = batch.freeze(ROOT / 'examples/suite.json', self.lock)
        self.assertEqual(frozen['format'], 'rsq.batch/1')
        self.assertEqual(frozen['fingerprint'], sha((self.lock / 'lock.json').read_bytes()))
        self.assertEqual(
            {p.name for p in self.lock.iterdir()}, {'lock.json', 'sort', 'lift', 'closure'}
        )
        self.assertEqual(batch._verify(self.lock, frozen['fingerprint']), frozen['cases'])
        self.assertFalse(
            strict.judge(
                self.lock, 'sort', self.answers, self.out, fingerprint=frozen['fingerprint']
            )['reproduced']
        )

    def test_fixed_geometry_defaults_and_external_limits(self):
        from robotics import strict_dynamics, strict_topology

        lift = load(EX / 'lift.json')
        lift.pop('control')
        lift.pop('checks')
        frozen = strict_dynamics.compile_spec(lift, [], None, [])
        self.assertEqual(frozen['checks']['max_slip'], 0.004)
        self.assertEqual(frozen['control'], {'dt': 0.001, 'limit': [45, 40, 35, 1, 5]})
        plan = load(PLANS['feed'])
        feed = load(EX / 'feed.json')
        feed['fixed'] = {k: plan[k] for k in ('connections', 'tools', 'bodies', 'dt', 'drives')}
        hidden = load(EX / 'drive.json')
        frozen = strict_topology.compile_spec(feed, [], None, hidden)
        self.assertEqual(frozen['fixed'], feed['fixed'])
        self.assertFalse(frozen['transmissions']['Gear']['internal'])
        feed['fixed']['bodies']['Table'][0]['size'][1] = -0.05
        with self.assertRaises(ValueError):
            strict_topology.compile_spec(feed, [], None, hidden)

    def test_invalid_contracts_fail_closed(self):
        suite = load(EX / 'suite.json')
        c, d, t = suite['cases']
        vent = load(EX / 'vent.json')
        feed = load(EX / 'feed.json')
        for n, (row, field, data) in enumerate(
            [
                (c, 'engineering', None),
                (c, 'hidden', None),
                (c, 'hidden', []),
                (c, 'hidden', [{'branch': 'open', 'value': 60}]),
                (c, 'hidden', [{'branch': 'none', 'value': 30}]),
                (c, 'hidden', [{'branch': 'open', 'value': 42, 'tick': 1}]),
                (c, 'hidden', [{'branch': 'open', 'value': 30}, {'branch': 'open', 'value': 30.0}]),
                (c, 'engineering', dict(vent, effects={})),
                (
                    c,
                    'engineering',
                    dict(
                        vent,
                        effects={
                            'open': [{'tick': 1, 'output': 'Fan', 'low': False, 'high': True}]
                        },
                    ),
                ),
                (
                    c,
                    'engineering',
                    dict(
                        vent,
                        effects={
                            'open': [{'tick': 2, 'output': 'Temp', 'low': False, 'high': True}]
                        },
                    ),
                ),
                (
                    c,
                    'engineering',
                    dict(
                        vent,
                        effects={
                            'open': [
                                {
                                    'tick': 2,
                                    'axis': 'Gate',
                                    'low': 0,
                                    'high': 0.01,
                                    'tolerance': 0.01,
                                }
                            ]
                        },
                    ),
                ),
                (
                    c,
                    'inputs',
                    [{'tick': 1, 'samples': [{'signal': 'Temp', 'seq': 0, 't': 0.1, 'value': 75}]}],
                ),
                (d, 'hidden', [{'checks': {'max_slip': 0.01}}]),
                (d, 'hidden', [{'mass': 0.22}]),
                (d, 'hidden', [{'mass': 0.21}, {'mass': 0.21, 'friction': 0.8}]),
                (
                    t,
                    'engineering',
                    dict(feed, fixed={'dt': 0.05, 'drives': load(EX / 'drive.json')[0]['drives']}),
                ),
                (t, 'engineering', dict(feed, drives=['Input', 'Feed'])),
                (
                    t,
                    'engineering',
                    dict(feed, transmissions=[dict(feed['transmissions'][0], teeth=[1.0, 2])]),
                ),
                (t, 'hidden', [{'drives': {}}]),
            ]
        ):
            with self.subTest(case=n):
                item = dict(row)
                if data is None:
                    item.pop(field)
                else:
                    item[field] = f'wrong-{n}.json'
                    put(self.source / item[field], data)
                path = self.source / f'suite-{n}.json'
                put(path, {'version': 2, 'cases': [item]})
                with self.assertRaises(ValueError):
                    batch.freeze(path, self.root / f'lock-{n}')

    @unittest.skipUnless(PHYSICS, '需要 MuJoCo')
    def test_examples_and_read_only_replay(self):
        self.issue()
        for key in PLANS:
            self.submit(key)
        result = self.grade()
        self.assertTrue(result['ok'], result)
        for key, count in [('vent', 3), ('lift', 2), ('feed', 2)]:
            saved = load(self.out / key / '0/score.json')
            self.assertEqual(len(saved['trials']), count)
            replay = self.replay(key, submission_sha256=saved['submission_sha256'])
            self.assertEqual(saved, replay, replay.get('first_unmet'))
            put(self.out / key / '0/independent.json', replay)
        contact = load(self.out / 'feed/0/run/test-001/contact.json')
        self.assertTrue(contact['ok'] and contact['steps'] > contact['frames'])
        self.assertFalse(self.replay('vent', submission_sha256='0' * 64)['reproduced'])
        self.assertFalse(
            strict.judge(
                self.lock,
                'vent',
                self.answers / 'vent/0',
                self.out / 'vent/0/run',
                fingerprint='a' * 64,
            )['reproduced']
        )
        for key, file in [
            ('feed', 'base/contact.json'),
            ('lift', 'test-001/plan.json'),
            ('vent', 'test-001/inputs.json'),
        ]:
            damaged = self.root / f'damaged-{key}'
            shutil.copytree(self.out / key / '0/run', damaged)
            path = damaged / file
            path.write_bytes(path.read_bytes() + b'\n')
            result = strict.judge(
                self.lock, key, self.answers / key / '0', damaged, fingerprint=self.fp
            )
            self.assertFalse(result['reproduced'])
            put(self.root / f'damaged-{key}.json', result)

    @unittest.skipUnless(PHYSICS, '需要 MuJoCo')
    def test_same_trace_relaxed_limits_and_same_gain(self):
        self.issue('lift', 'feed', hidden=False)
        lift = load(PLANS['lift'])
        lift['checks']['max_slip'] = 0.005
        self.submit('lift', raw=lift)
        feed = load(PLANS['feed'])
        feed['transmissions'][2]['teeth'] = [10, 20]
        self.submit('feed', raw=feed)
        result = self.grade()
        self.assertEqual(result['first'], 0)
        failures = {row['id']: row['attempts'][0]['failed'] for row in result['cases']}
        self.assertEqual(
            failures, {'lift': ['rig.checks.max_slip'], 'feed': ['topology.transmissions']}
        )

    @unittest.skipUnless(PHYSICS, '需要 MuJoCo')
    def test_hidden_drive_cannot_replace_an_incompatible_mechanism(self):
        self.issue('feed')
        feed = load(PLANS['feed'])
        feed['transmissions'] = []
        original = feed['drives']['Input']
        for name, gain, bias in [
            ('Gear', -0.5, 0),
            ('Belt', 1, 0),
            ('Feed', 0.012 / math.tau, 0.01),
        ]:
            feed['drives'][name] = dict(
                original, points=[[t, gain * q + bias] for t, q in original['points']]
            )
        self.submit('feed', raw=feed)
        duplicate = dict(load(PLANS['feed']), drives=load(EX / 'drive.json')[0]['drives'])
        self.submit('feed', 1, duplicate)
        result = self.grade()
        self.assertEqual(
            [a['failed'] for a in result['cases'][0]['attempts']],
            [
                ['topology.drives', 'topology.transmissions', 'test-001/topology.drives'],
                ['test-001/topology.distinct'],
            ],
        )
        for i in range(2):
            score = self.replay('feed', i)
            self.assertEqual(score['status'], 'requirements_failed')
            self.assertFalse(score['trials'][1]['executed'])
            self.assertEqual(score, load(self.out / 'feed' / str(i) / 'score.json'))

    @unittest.skipUnless(PHYSICS, '需要 MuJoCo')
    def test_branch_must_cause_required_actuator_effect(self):
        self.issue('vent')
        for i in range(3):
            raw = load(PLANS['vent'])
            step = raw['program']['Vent'][1]
            if i == 0:
                step['else'] = deepcopy(step['then'])
            elif i == 1:
                # A real response, but it comes from a different read hidden in both arms.
                another = deepcopy(step)
                step['then'] = step['else'] = [another]
            else:
                # Passing the same actuator program through a delay must fail even
                # when the digital output at the named observation tick changes.
                step['else'] = [{'op': 'delay', 'seconds': 0.05}, *step['then']]
            self.submit('vent', i, raw)
        first = self.grade()
        self.assertEqual(first['final'], 0)
        for i in range(3):
            score = load(self.out / 'vent' / str(i) / 'score.json')
            self.assertEqual(score['status'], 'requirements_failed')
            self.assertTrue(score['trials'][0]['ok'])
            bad = score['first_unmet']
            self.assertEqual(bad['id'], 'test-001/cause.open.0.Fan')
            if i == 1:
                self.assertFalse(bad['actual']['hidden'])
                self.assertTrue(bad['actual']['forced'])
            if i == 2:
                self.assertFalse(bad['actual']['path_changed'])
                self.assertNotEqual(bad['actual']['base'], bad['actual']['hidden'])
        self.assertEqual(
            first,
            batch.run(
                self.lock,
                self.answers,
                self.root / 'second',
                fingerprint=self.fp,
                prior=self.out / 'batch.json',
            ),
        )

    @unittest.skipUnless(PHYSICS, '需要 MuJoCo')
    def test_parallel_decoy_and_relaxed_control_limits(self):
        self.issue('vent')
        raw = load(PLANS['vent'])
        raw['program']['Actuator'] = deepcopy(raw['program']['Vent'])
        step = raw['program']['Vent'][1]
        step['then'] = step['else'] = [{'op': 'delay', 'seconds': 0.05}]
        self.submit('vent', raw=raw)
        raw = load(PLANS['vent'])
        raw['inputs']['Temp']['threshold'] = 61
        raw['checks'][0]['maximum'] = 0.35
        self.submit('vent', 1, raw)
        self.assertEqual(self.grade()['final'], 0)
        first = self.replay('vent')
        self.assertTrue(first['reproduced'] and first['plan_ok'])
        self.assertFalse(first['first_unmet']['actual']['hidden'])
        self.assertTrue(first['first_unmet']['actual']['forced'])
        second = self.replay('vent', 1)
        self.assertEqual(
            {r['id'].split('/')[-1] for r in second['results'] if not r['ok']},
            {'control.checks', 'control.inputs'},
        )

    @unittest.skipUnless(PHYSICS, '需要 MuJoCo')
    def test_hidden_run_still_enforces_duration(self):
        self.issue('vent')
        raw = load(PLANS['vent'])
        raw['program']['Vent'][1]['else'][1]['seconds'] = 0.25
        self.submit('vent', raw=raw)
        self.assertFalse(self.grade()['ok'])
        score = self.replay('vent')
        self.assertTrue(score['reproduced'] and score['trials'][0]['ok'])
        self.assertEqual(score['status'], 'project_failed')
        self.assertEqual(score['first_unmet']['id'], 'test-001/project.replay')
        self.assertEqual(score['first_unmet']['actual']['check']['kind'], 'duration')

    @unittest.skipUnless(PHYSICS, '需要 MuJoCo')
    def test_module_and_parent_fit_are_audited(self):
        self.issue('vent')
        raw = load(PLANS['vent'])
        export = {'params': {}, 'steps': raw['program']['Vent'], 'checks': raw['checks']}
        module = encode({'version': 1, 'exports': {'Actuate': export}})
        raw['program']['Vent'] = [{'op': 'call', 'name': 'Actuate', 'args': {}}]
        raw['modules'] = [{'path': 'actuator.json', 'sha256': sha(module)}]
        folder = self.submit('vent', raw=raw)
        put(folder / 'actuator.json', module)
        fixed = {
            'id': 'Mount',
            'parent': 'base',
            'joint': 'fixed',
            'origin': [-0.004, 0, 0.1, 0, 0, 0],
            'shapes': deepcopy(raw['assembly']['links'][0]['shapes']),
        }
        raw['assembly']['links'].append(fixed)
        put(self.submit('vent', 1, raw) / 'actuator.json', module)
        result = self.grade()
        self.assertEqual((result['first'], result['final']), (1, 0), result)
        self.assertTrue(self.replay('vent')['ok'])
        overlap = self.replay('vent', 1)
        self.assertTrue(overlap['plan_ok'])
        self.assertEqual(overlap['first_unmet']['id'], 'geometry.contact')
        self.assertAlmostEqual(overlap['first_unmet']['actual'][0]['initial_depth'], 0.004)
        altered = self.root / 'altered'
        shutil.copytree(folder, altered)
        (altered / 'actuator.json').write_bytes(module + b'\n')
        result = strict.judge(
            self.lock, 'vent', altered, self.out / 'vent/0/run', fingerprint=self.fp
        )
        self.assertIn('模块', result['first_unmet']['detail'])

    @unittest.skipUnless(PHYSICS, '需要 MuJoCo')
    def test_valid_replays_with_other_inputs_or_project_do_not_count(self):
        from robotics import feedback

        self.issue('vent')
        attempt = self.submit('vent')
        self.assertTrue(self.grade()['ok'])
        plan = attempt / 'plan.json'
        run = self.out / 'vent/0/run'
        other = self.root / 'other.json'
        rows = load(run / 'test-001/inputs.json')
        rows[0]['samples'][0]['value'] = 59.8
        put(other, rows)
        directory = run / 'test-001/records'
        directory.rename(self.root / 'first-records')
        self.assertTrue(feedback.run(plan, directory, inputs=other)['ok'])
        self.assertTrue(feedback.audit(plan, directory)['reproduced'])
        verdict = self.replay('vent')
        self.assertFalse(verdict['reproduced'])
        self.assertIn('实际输入与冻结序列', verdict['first_unmet']['detail'])
        put(self.root / 'wrong-input.json', verdict)
        plan.write_bytes(encode(load(plan)))
        self.assertIn('binding.json', self.replay('vent')['first_unmet']['detail'])
