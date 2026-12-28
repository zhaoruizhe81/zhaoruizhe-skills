"""Optional retrospective regression. Both original directories are strictly read-only."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load
from robotics import batch, strict
from robotics.project import encode, put, sha

BLIND = os.getenv('RSQ_TEST_STRICT_BLIND')
REVIEW = os.getenv('RSQ_TEST_STRICT_REVIEW')
LEGACY = '2b538a973a4b684b99e1fd5998362ac388e6fdb195c80be227589c8577ad77cf'

# Written independently of the candidate reader. These additions were not part of the old seal.
ENGINEERING = {
    'c_vent': {
        'dt': 0.04,
        'timeout': 1.2,
        'inputs': {'Temp': {'source': 'analog', 'initial': 22, 'threshold': 60, 'max_age': 1}},
        'checks': [
            {'kind': 'pulse', 'signal': 'Fan', 'count': 1, 'minimum': 0.4},
            {'kind': 'axis', 'joint': 'Louver', 'value': 0.12, 'tolerance': 0.002},
            {'kind': 'signal', 'signal': 'Stable', 'value': True},
            {'kind': 'duration', 'maximum': 1.04},
        ],
        'effects': {
            'open': [
                {'output': 'Fan', 'tick': 3, 'high': True, 'low': False},
                {'axis': 'Louver', 'tick': 10, 'high': 0.72, 'low': 0.12, 'tolerance': 0.002},
            ],
            'trim': [{'output': 'Fan', 'tick': 15, 'high': True, 'low': False}],
        },
    },
    'd_span': {
        'gravity': 9.81,
        'stroke_min': 0.018,
        'part': {
            'mass': 0.22,
            'size': [0.06, 0.05, 0.05],
            'start': [0.185, 0.035, 0.106, 0],
            'goal': [-0.145, -0.105, 0.072, 0],
        },
        'gripper': {
            'mass': 0.05,
            'size': [0.05, 0.012, 0.036],
            'friction': 0.8,
            'gap': 0.08,
            'stroke': 0.025,
        },
        'supports': {
            'source': {
                'size': [0.12, 0.12, 0.04],
                'pose': [0.185, 0.035, 0.061, 0],
                'friction': 0.6,
            },
            'target': {
                'size': [0.12, 0.12, 0.04],
                'pose': [-0.145, -0.105, 0.027, 0],
                'friction': 0.6,
            },
        },
        'checks': {'min_normal': 0.65, 'min_lift': 0.078, 'position': 0.0025, 'max_slip': 0.004},
    },
    't_split': {
        'connections': {
            'Drive': ['revolute', 'base', 'Pinion'],
            'Counter': ['revolute', 'base', 'Jackshaft'],
            'Arbor': ['revolute', 'base', 'TwinScrew'],
            'Left': ['prismatic', 'base', 'LeftJaw'],
            'Right': ['prismatic', 'base', 'RightJaw'],
        },
        'drives': ['Drive'],
        'tolerance': 0.00008,
        'transmissions': [
            {'kind': 'gear', 'input': 'Drive', 'output': 'Counter', 'teeth': [24, 40]},
            {'kind': 'belt', 'input': 'Counter', 'output': 'Arbor', 'radii': [0.04, 0.02]},
            {
                'kind': 'screw',
                'input': 'Arbor',
                'output': 'Left',
                'lead': 0.01884955592153876,
                'left_hand': True,
            },
            {'kind': 'screw', 'input': 'Arbor', 'output': 'Right', 'lead': 0.012566370614359173},
        ],
    },
}


@unittest.skipUnless(BLIND and REVIEW, '需设置 RSQ_TEST_STRICT_BLIND 和 RSQ_TEST_STRICT_REVIEW')
class HistoricReview(unittest.TestCase):
    def cli(self, label, expected, *args):
        argv = [sys.executable, '-B', str(ROOT / 'scripts/rsq.py'), *map(str, args)]
        completed = subprocess.run(
            argv, cwd=ROOT, capture_output=True, encoding='utf-8', check=False
        )
        report = json.loads(completed.stderr if completed.returncode == 2 else completed.stdout)
        put(
            self.root / f'{label}.json',
            {'argv': argv, 'exit': completed.returncode, 'report': report},
        )
        self.assertEqual(completed.returncode, expected, report)
        return report

    def test_originals_and_four_false_positives(self):
        if keep := os.getenv('RSQ_TEST_STRICT_OUT'):
            self.root = Path(keep).resolve() / 'review'
            self.root.mkdir(parents=True)
        else:
            td = tempfile.TemporaryDirectory()
            self.addCleanup(td.cleanup)
            self.root = Path(td.name)
        blind, review = Path(BLIND).resolve(), Path(REVIEW).resolve()
        before = batch._verify(blind / 'lock', LEGACY)
        old = self.cli(
            'legacy-issued',
            0,
            'batch-lock',
            blind / 'questions/suite.json',
            '--out',
            self.root / 'legacy-lock',
        )
        self.assertEqual(old['fingerprint'], LEGACY)
        self.assertEqual(old['cases'], before)
        src = self.root / 'suite'
        src.mkdir()
        cases = []
        for key, spec in ENGINEERING.items():
            case = {
                'id': key,
                'brief': key + '.md',
                'rules': key + '.rules.json',
                'engineering': key + '.json',
            }
            if key == 'c_vent':
                case.update(inputs='samples.json', hidden='private.json')
                put(src / case['inputs'], (blind / 'lock/c_vent/inputs.json').read_bytes())
                put(
                    src / case['hidden'],
                    [{'branch': 'open', 'value': 48.25}, {'branch': 'trim', 'value': 76.5}],
                )
            for k, filename in (('brief', 'brief.md'), ('rules', 'rules.json')):
                put(src / case[k], (blind / 'lock' / key / filename).read_bytes())
            put(src / case['engineering'], spec)
            cases.append(case)
        put(src / 'suite.json', {'version': 2, 'cases': cases})
        lock = self.root / 'lock'
        issued = self.cli('issued', 0, 'batch-lock', src / 'suite.json', '--out', lock)
        fp = issued['fingerprint']
        results = {}
        for label, source, status in [('original', blind, 0), ('negative', review, 1)]:
            submissions, out = self.root / (label + '-answers'), self.root / label
            plans = {f'{key}/0': source / 'answers' / key / '0/plan.json' for key in ENGINEERING}
            if status:
                plans['t_split/1'] = review / 'overlap/plan.json'
            else:
                plans['d_span/1'] = blind / 'answers/d_span/1/plan.json'
            for name, path in plans.items():
                (submissions / name).mkdir(parents=True)
                put(submissions / name / 'plan.json', path.read_bytes())
            result = self.cli(
                label + '-command',
                status,
                'batch',
                lock,
                submissions,
                '--fingerprint',
                fp,
                '--out',
                out,
            )
            self.assertEqual(result['first'], 0 if status else 2, result)
            self.assertEqual(result['final'], 0 if status else 3, result)
            for name, path in plans.items():
                saved = load(out / name / 'score.json')
                self.assertEqual(saved['plan_sha256'], sha(path.read_bytes()))
                score = strict.judge(
                    lock,
                    name.split('/')[0],
                    submissions / name,
                    out / name / 'run',
                    fingerprint=fp,
                    submission_sha256=saved['submission_sha256'],
                )
                put(out / name / 'independent.json', score)
                self.assertEqual(encode(saved), encode(score), score.get('first_unmet'))
                initial_slip = not status and name == 'd_span/0'
                self.assertTrue(score['reproduced'])
                self.assertEqual(score['plan_ok'], not initial_slip)
                self.assertEqual(
                    score['status'],
                    'project_failed'
                    if initial_slip
                    else 'requirements_failed'
                    if status
                    else 'requirements_passed',
                )
                results[label, name] = score

        def bad(name):
            return [r for r in results['negative', name]['results'] if not r['ok']]

        self.assertEqual(
            [c['id'] for c in bad('d_span/0')],
            ['rig.checks.max_slip', 'measured.slip', 'measured.arrival_xy'],
        )
        self.assertEqual(
            results['original', 'd_span/0']['trials'][0]['trace_sha256'],
            results['negative', 'd_span/0']['trials'][0]['trace_sha256'],
        )
        self.assertEqual({c['id'].split('.')[1] for c in bad('c_vent/0')}, {'open', 'trim'})
        self.assertTrue(all(c['kind'] == 'counterfactual' for c in bad('c_vent/0')))
        self.assertEqual(
            [c['id'] for c in bad('t_split/0')], ['topology.drives', 'topology.transmissions']
        )
        self.assertEqual([c['id'] for c in bad('t_split/1')], ['geometry.contact'])
        hit = bad('t_split/1')[0]['actual']['first_unmet']
        self.assertEqual((hit['frame'], hit['distance']), (0, -0.006))
        self.assertEqual(before, batch._verify(blind / 'lock', LEGACY))
