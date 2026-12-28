"""P54。复算失败反馈、结构迁移与同一时刻的干预证据。"""

import importlib.util
import json
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

if not all(importlib.util.find_spec(name) for name in ('numpy', 'mujoco')):
    raise unittest.SkipTest('策略试验需要 NumPy、MuJoCo')

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / 'examples/invent'
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load
from robotics import invent, invent_program
from robotics.invent_trials import Case, trial
from robotics.project import encode, file_digest, sha


def trace(folder):
    with (folder / 'steps.jsonl').open() as stream:
        return [json.loads(line) for line in stream]


def task(name):
    return load(EX / (name + '.json'))


class Invention(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.output = Path(tmp.name) / 'training'
        cls.result = invent.run(EX / 'transfer.json', cls.output)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.plan = self.root / 'request.json'
        self.out = self.root / 'out'

    def run_case(self, **options):
        spec = dict(version=1, train=[task('slide'), task('lift')], holdout=[task('turret')])
        spec.update(options)
        self.plan.write_bytes(encode(spec))
        return invent.run(self.plan, self.out)

    def test_adaptive_structure_and_matched_feedback_ablation(self):
        result, out = self.result, self.output
        self.assertTrue(result['ok'] and result['invented'], result)
        self.assertFalse(result['physical'])
        self.assertEqual(result['freeze'], file_digest(out / 'freeze.json'))
        self.assertEqual(result['policy'], file_digest(out / 'program.json'))
        self.assertEqual((out / 'source/request.json').read_bytes(), (EX / 'transfer.json').read_bytes())
        self.assertEqual((out / 'source/train-0.json').read_bytes(), (EX / 'slide.json').read_bytes())
        guided, control = [load(out / d / 'search.json') for d in ('guided', 'shuffled')]
        self.assertEqual(guided['trials'], control['trials'])
        self.assertEqual(guided['candidates'][0], control['candidates'][0])
        self.assertNotEqual(guided['updates'][0]['observations'], control['updates'][0]['observations'])
        self.assertGreater(result['control_worst'], 1)
        self.assertLess(result['train_worst'], 1)
        self.assertGreaterEqual(len(guided['updates']), 2)
        for update in guided['updates']:
            self.assertTrue(update['improved'])
            self.assertGreater(update['structures'], len(update['tested']))
            self.assertGreater(update['new_samples'], 0)
            parent = out / 'guided' / f'candidate-{update["parent"]}'
            for failure in update['failures']:
                folder = parent / f'train-{failure["train"]}'
                self.assertEqual(failure['trace'], file_digest(folder / 'steps.jsonl'))
                self.assertEqual(failure['first_unmet'], load(folder / 'result.json')['first_unmet'])
            child = out / 'guided' / f'candidate-{update["selected"]}'
            self.assertEqual(len(load(child / 'program.json')['terms']),
                             1 + len(load(parent / 'program.json')['terms']))
        self.assertTrue(invent.audit(EX / 'transfer.json', out)['reproduced'])
        with self.assertRaisesRegex(ValueError, '已存在'):
            invent.run(EX / 'transfer.json', out)

    def test_one_frozen_program_changes_measured_motion_on_each_unseen_axis(self):
        program = load(self.output / 'program.json')
        self.assertTrue(any(isinstance(t['expr'], dict) and
                            invent_program.leaves(t['expr']) & invent_program.FEEDBACK for t in program['terms']))
        for i, name in enumerate(('turret', 'column')):
            folder = self.output / f'holdout-{i}'
            report = load(folder / 'transfer.json')
            self.assertTrue(report['ok'])
            self.assertEqual(report['policy'], sha(encode(program)))
            self.assertEqual(len(report['challenges']), i + 1)
            self.assertEqual(set(report['comparisons']), {'seed', 'shuffled', 'feedforward'} |
                             {f'omit-{j}' for j in range(len(program['terms']))})
            for row in report['comparisons'].values():
                self.assertFalse(row['ok'])
                self.assertGreater(row['worst'], 1)
            positive = trace(folder / 'positive')[1:]
            case = Case(task(name))
            self.assertEqual(len(positive), (case.n + case.hold) * len(case.goals))
            for j, witness in enumerate(report['challenges']):
                self.assertTrue(witness['causal'] and witness['block_detected'])
                key, tick = witness['axis'], witness['pulse']['tick']
                root = folder / f'axis-{j}'
                closed, opened, disabled = [trace(root / k)[1:] for k in ('closed', 'replay', 'blocked')]
                self.assertEqual(positive[:tick], closed[:tick])
                self.assertEqual(opened[:tick + 1], closed[:tick + 1])
                self.assertNotEqual(closed[tick + 1]['applied'][key], opened[tick + 1]['applied'][key])
                self.assertEqual([r['requested'] for r in opened], [r['requested'] for r in positive[:len(opened)]])
                self.assertEqual(witness['replay_failure']['axis'], key)
                self.assertEqual(witness['block_failure']['axis'], key)
                self.assertTrue(all(r['state']['effort'][key] == 0 for r in disabled))
                self.assertTrue(witness['changed_terms'])
                for row in closed:
                    self.assertEqual(row['state']['effort'][key], row['applied'][key])
                    self.assertLessEqual(abs(row['applied'][key]), case.limits[key])
                    self.assertLessEqual(abs(row['state']['q'][key] - row['reference'][key]['next']),
                                         case.checks[key]['tracking'])

    def test_different_failure_physics_changes_generated_operators_and_transfers(self):
        cases = [task(name) for name in ('slide', 'lift', 'turret', 'column')]
        for c in cases:
            for motor in c['physics']['motors'].values():
                motor['damping'] *= 2
                motor['frictionloss'] = 0
        result = self.run_case(train=cases[:2], holdout=cases[2:])
        self.assertTrue(result['invented'], result)

        def operators(folder):
            return {t['expr']['op'] for t in load(folder / 'program.json')['terms'] if isinstance(t['expr'], dict)}

        self.assertNotEqual(operators(self.output), operators(self.out))
        self.assertFalse(trial(Case(cases[2]), load(self.output / 'program.json'))['result']['ok'])

    def test_held_out_failure_never_retrains_the_controller(self):
        turret = task('turret')
        turret['physics']['motors']['Yaw']['limit'] = 0.001
        for filename in task('transfer')['train']:
            (self.root / filename).write_bytes((EX / filename).read_bytes())
        result = self.run_case(train=task('transfer')['train'], holdout=[turret])
        self.assertFalse(result['invented'])
        self.assertEqual(result['first_unmet']['holdout'], 0)
        self.assertEqual(result['freeze'], self.result['freeze'])
        self.assertEqual(result['policy'], self.result['policy'])
        self.assertGreater(result['transfers'][0]['worst'], 1)

    def test_easy_problem_does_not_certify_the_unmodified_baseline(self):
        tasks = [task(k) for k in ('slide', 'lift', 'turret')]
        for c in tasks:
            limits = next(iter(c['checks'].values()))
            limits.update(tracking=0.008, settled=0.008, velocity=0.08)
        result = self.run_case(train=tasks[:2], holdout=tasks[2:])
        self.assertEqual(result['updates'], 0)
        self.assertFalse(result['invented'])
        self.assertIn('失败改进', result['first_unmet']['reason'])

    def test_failed_budget_replays_but_resealed_steps_do_not(self):
        plan = EX / 'limited.json'
        result = invent.run(plan, self.out)
        self.assertFalse(result['ok'])
        self.assertEqual(result['updates'], 1)
        replay = invent.audit(plan, self.out)
        self.assertTrue(replay['reproduced'])
        self.assertFalse(replay['invented'])
        manifest = load(self.out / 'manifest.json')
        folder = self.out / 'guided/candidate-0/train-0'
        rows = trace(folder)
        rows[12]['state']['q']['Slide'] += 0.1
        (folder / 'steps.jsonl').write_bytes(b''.join(encode(row) + b'\n' for row in rows))
        summary = load(folder / 'result.json')
        summary['trace'] = file_digest(folder / 'steps.jsonl')
        (folder / 'result.json').write_bytes(encode(summary))
        for file in folder.iterdir():
            manifest['files'][file.relative_to(self.out).as_posix()] = file_digest(file)
        (self.out / 'manifest.json').write_bytes(encode(manifest))
        self.assertFalse(invent.audit(plan, self.out)['reproduced'])

    def test_numeric_fields_no_evasive_structural_aliases_or_program_injection(self):
        same = task('slide')
        frame = dict(id='Spacer', parent='base', joint='fixed', origin=[0] * 6,
                     shapes=[dict(kind='box', size=[0.01] * 3, pose=[0, 0, 0.4, 0, 0, 0])])
        same['assembly']['links'][0]['parent'] = 'Spacer'
        same['assembly']['links'].append(frame)
        same['goals'][0]['Slide'] = 0.035
        with self.assertRaisesRegex(ValueError, '未见的运动副结构'):
            self.run_case(holdout=[same], rounds=1)
        for change in ({'rounds': True}, {'width': 0}, {'policy': {}}, {'train': ['../escape.json', {}]},
                       {'train': [task('slide'), task('slide')]}, {'train': [task('lift')]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.run_case(**change)
        slide = task('slide')
        for change in ({'goals': [{}]}, {'physics': {}}, {'program': {}}, {'hold': False},
                       {'checks': {}}, {'goals': [{'Slide': 0.0018}]}, {'steps': 1}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                Case(dict(slide, **change))
        self.assertFalse(self.out.exists())

    def test_recursive_search_uses_failed_transitions_only(self):
        case = Case(task('slide'))
        seed = invent_program.program()
        failure = trial(case, seed)
        positive = trial(case, load(self.output / 'program.json'))
        self.assertEqual(invent_program.observations([positive], False), ([], []))
        samples, targets = invent_program.observations([failure], False)
        self.assertEqual(len(samples), len(failure['rows']))
        changed = deepcopy(failure)
        for row in changed['rows']:
            axis = row['axes']['Slide']
            axis['measured'] = axis['command'] + axis['sample']['acceleration'] - abs(axis['sample']['velocity'])
        _, adjusted = invent_program.observations([changed], False)
        choices = [invent_program.proposals(seed, samples, y, 1, set())[1][0]['policy']
                   for y in (targets, adjusted)]
        self.assertNotEqual(choices[0]['terms'][0]['expr'], choices[1]['terms'][0]['expr'])
        subtree = choices[1]['terms'][0]['expr']
        self.assertEqual(subtree, dict(op='abs', x='velocity'))
        self.assertTrue(any(e.get('x') == subtree for e in invent_program._grow([subtree], samples)
                            if isinstance(e, dict)))
