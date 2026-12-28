"""P44. Exercise discovery, held-out execution and point-specific counterexamples."""

import importlib.util
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / 'examples' / 'mining'
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load

NUMPY = importlib.util.find_spec('numpy') is not None
MUJOCO = NUMPY and importlib.util.find_spec('mujoco') is not None
if NUMPY:
    from robotics import behaviors, machine, mining, mining_patterns, skillshelf
    from robotics.project import encode, file_digest


def fixture(steps):
    plan = load(EX / 'scan.json')
    plan['program'] = {'Act': steps}
    plan['checks'] = [dict(kind='duration', maximum=1)]
    del plan['inputs']
    return plan


def motion(x):
    return fixture([dict(op='joint', to={'Track': x})])


def observed(key):
    plan = fixture([dict(op='wait', signal=key, value=True, timeout=0.06)])
    plan['inputs'] = {key: dict(source='joint', joint='Track', value=0, tolerance=0.0001)}
    return plan


def pulse(key, width):
    steps = [dict(op='set', signal=key, value=True), dict(op='delay', seconds=width),
             dict(op='set', signal=key, value=False)]
    plan = fixture([dict(op='repeat', count=2, steps=steps)])
    plan['checks'] = [dict(kind='pulse', signal=key, count=2, minimum=width)]
    return plan


@unittest.skipUnless(NUMPY, '需要 NumPy')
class Discovery(unittest.TestCase):
    def test_infer_spans_typed_slots_and_tied_values_without_target(self):
        sources = [load(EX / f'{key}.json') for key in ('slide', 'lift')]
        catalog, exports = mining_patterns.discover(sources, 12)
        pattern, = catalog['patterns']
        self.assertEqual(len(exports), 6)
        self.assertEqual([e['span'] for e in pattern['occurrences']], [[1, 7], [0, 6]])
        self.assertEqual(set(pattern['params'].values()), {'id', 'pose', 'positive', 'number'})
        self.assertIn([[3, 'signal'], [5, 'signal']], pattern['slots'].values())
        for example in pattern['occurrences']:
            plan = sources[example['example']]
            task, = example['path']
            lo, hi = example['span']
            self.assertEqual(behaviors.substitute(pattern['template'], example['args']),
                             plan['program'][task][lo:hi])
        target = load(EX / 'scan.json')
        original = deepcopy(catalog)
        matches = mining_patterns.match(catalog, [target])
        self.assertEqual(len(matches), 2)
        self.assertTrue(all(row['novel'] for row in matches))
        target['program']['Inspect'][5]['signal'] = 'Different'
        target['program']['Inspect'][9]['timeout'] = 0.1
        self.assertFalse(mining_patterns.match(catalog, [target]))
        self.assertEqual(catalog, original)

    def test_duplicate_or_renamed_tasks_and_delay_only_are_not_evidence(self):
        original = load(EX / 'scan.json')
        renamed = deepcopy(original)
        renamed['program']['NewTask'] = renamed['program'].pop('Inspect')
        for plans in ([original, renamed], [motion(0), motion(0.0)],
                      [fixture([dict(op='delay', seconds=t)]) for t in (0.1, 0.2)]):
            self.assertFalse(mining_patterns.discover(plans, 12)[1])

    def test_unification_ties_joint_setpoint_to_guard_only_when_all_samples_agree(self):
        def example(x, y):
            return fixture([dict(op='joint', to={'Track': x}),
                            dict(op='guard', joint='Track', value=y, tolerance=0.001)])

        plans = [example(0.01, 0.01), example(0.02, 0.02)]
        catalog = mining_patterns.discover(plans, 12)[0]
        self.assertEqual(len(catalog['patterns'][0]['params']), 1)
        self.assertFalse(mining_patterns.match(catalog, [example(0.03, 0.0301)]))
        plans.append(example(0.04, 0.0401))
        catalog = mining_patterns.discover(plans, 12)[0]
        self.assertEqual(len(catalog['patterns'][0]['params']), 2)
        self.assertEqual(len(mining_patterns.match(catalog, [example(0.03, 0.0301)])), 1)

    def test_repeated_subsequence_outranks_a_single_copy_of_the_whole_task(self):
        plans = [pulse('A', 0.02), pulse('B', 0.03)]
        for p in plans:
            p['program']['Act'] = p['program']['Act'][0]['steps'] * 2
        catalog, _ = mining_patterns.discover(plans, 12)
        pattern, = catalog['patterns']
        self.assertEqual(len(pattern['template']), 3)
        self.assertEqual(len(pattern['occurrences']), 4)


@unittest.skipUnless(MUJOCO, '需要 NumPy 与 MuJoCo')
class Mining(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.out = self.base / 'out'

    def run_case(self, train, target, *required):
        self.request = self.base / 'request.json'
        self.request.write_bytes(encode(dict(train=train, targets=[target], require=required)))
        return mining.run(self.request, self.out)

    def test_four_kinds_held_out_twice_replay_and_standalone_binding(self):
        result = mining.run(EX / 'discover.json', self.out)
        self.assertTrue(result['certified'], result)
        self.assertFalse(result['physical'])
        self.assertEqual(result['kinds'], ['composition', 'control', 'motion', 'perception'])
        self.assertEqual(result['lock_sha256'], file_digest(self.out / 'lock.json'))
        self.assertTrue(mining.audit(EX / 'discover.json', self.out)['reproduced'])
        target = self.out / 'targets-0'
        proof = load(target / 'certification.json')
        self.assertEqual([len(proof[k]) for k in ('invocations', 'faults')], [12, 12])
        positive = load(target / 'default/positive/trace.json')
        self.assertEqual(positive['frames'], load(target / 'default/original.json')['frames'])
        for row in proof['invocations']:
            folder = target / 'default' / f'fault-{row["site"]}'
            fault = load(folder / 'fault.json')
            self.assertTrue(fault['ok'] and load(folder / 'mujoco.json')['ok'])
            self.assertEqual(fault['task'], 'Inspect')
            self.assertEqual(fault['site'], row['site'])
            if not row['leaf']:
                self.assertEqual(fault['witness']['source'], 'handoff')
                self.assertTrue(fault['controller_checks_ok'])
                self.assertEqual(len(row['children']), 5)
                self.assertEqual(fault['witness']['failure']['actual'], row['gaps'][-1]['expected'] + 1)
            elif row['kind'] == 'control':
                self.assertNotEqual(row['effect']['before'], row['effect']['after'])
                self.assertEqual(fault['mutation']['injected']['point'], row['site'])
            elif row['kind'] == 'perception':
                self.assertEqual(fault['witness']['failure']['action']['point'], row['site'])
            else:
                self.assertEqual(set(row['effect']['displacement']), {'Track'})
                self.assertEqual(fault['witness']['failure']['check']['kind'], 'at')
        fresh = self.base / 'fresh'
        bound = skillshelf.execute(EX / 'reuse.json', self.out, fresh)
        self.assertTrue(bound['certified'] and bound['retested'])
        self.assertEqual(bound['faults'], 6)
        generated = load(fresh / 'plan.json')
        self.assertEqual([s['op'] for s in generated['program']['Stamp']], ['delay', 'call', 'joint'])
        assembly, plan, _ = machine.resolve(generated, fresh)
        self.assertTrue(machine.simulate(assembly, plan, 'mujoco')[0]['ok'])
        self.assertEqual(generated['checks'], load(EX / 'reuse.json')['test']['plan']['checks'])
        with self.assertRaisesRegex(ValueError, '已存在'):
            mining.run(EX / 'discover.json', self.out)

    def test_standalone_position_switch_and_unrelated_task_timeout(self):
        a, b = observed('First'), observed('Second')
        target = observed('Third')
        target['program']['Act'].append(dict(op='set', signal='Done', value=True))
        target['program']['Watch'] = [dict(op='wait', signal='Done', value=True, timeout=0.03)]
        result = self.run_case([a, b], target, 'perception')
        self.assertFalse(result['ok'])
        self.assertEqual(result['first_unmet']['task'], 'Act')
        folder = self.out / 'targets-0/default/fault-1'
        self.assertEqual(load(folder / 'verdict.json')['first_unmet']['task'], 'Watch')
        self.assertIsNone(load(folder / 'fault.json')['witness'])
        self.assertTrue(load(self.out / 'train-0/certification.json')['ok'])

    def test_later_failure_does_not_substitute_for_action_failure(self):
        result = mining.run(EX / 'later.json', self.out)
        self.assertFalse(result['certified'])
        self.assertEqual(result['first_unmet']['site'], 2)
        self.assertFalse((self.out / 'lock.json').exists())
        folder = self.out / 'targets-0/default/fault-2'
        self.assertIsNone(load(folder / 'fault.json')['witness'])
        verdict = load(folder / 'verdict.json')
        self.assertTrue(verdict['checks'][0]['ok'])
        self.assertEqual(verdict['first_unmet']['action']['point'], 4)
        audit = mining.audit(EX / 'later.json', self.out)
        self.assertTrue(audit['reproduced'])
        self.assertFalse(audit['ok'])
        with self.assertRaisesRegex(ValueError, '未认证'):
            skillshelf.execute(EX / 'reuse.json', self.out, self.base / 'bad')

    def test_zero_displacement_does_not_borrow_motion_from_parallel_axis(self):
        target = motion(0)
        target['program']['Feed'] = [dict(op='joint', to={'Belt': 0.06})]
        result = self.run_case([motion(0.01), motion(0.02)], target, 'motion')
        self.assertFalse(result['ok'])
        self.assertEqual(result['first_unmet']['task'], 'Act')
        self.assertIn('实测效果', result['first_unmet']['reason'])

    def test_identical_dormant_branch_is_not_covered_by_the_other_site(self):
        target = observed('Contact')
        step, = target['program']['Act']
        target['program']['Act'] = [dict(op='if', signal='Contact', value=True,
                                        then=[step], **{'else': [step]})]
        result = self.run_case([observed('A'), observed('B')], target)
        self.assertFalse(result['ok'])
        self.assertEqual(result['first_unmet']['missing'], [2])
        self.assertTrue(load(self.out / 'targets-0/default/fault-1/fault.json')['ok'])

    def test_native_choice_exercises_both_motion_sites_and_replays_the_selected_arm(self):
        target = motion(0.04)
        target['inputs'] = {'Choose': dict(source='digital', initial=False, max_age=0.1)}
        target['native_choice'] = dict(input='Choose', tick=3)
        target['program']['Act'] = [dict(op='delay', seconds=0.03),
                                    dict(op='if', signal='Choose', value=True,
                                         then=target['program']['Act'],
                                         **{'else': motion(0.03)['program']['Act']})]
        result = self.run_case([motion(0.01), motion(0.02)], target, 'motion')
        self.assertTrue(result['ok'], result)
        proof = load(self.out / 'targets-0/certification.json')
        self.assertEqual([(r['branch'], r['site']) for r in proof['faults']], [('low', 2), ('high', 1)])

    def test_control_only_repeated_pulse_sites_are_independent(self):
        result = self.run_case([pulse('A', 0.01), pulse('B', 0.02)], pulse('C', 0.03), 'control')
        self.assertTrue(result['ok'], result)
        target = self.out / 'targets-0'
        proof = load(target / 'certification.json')
        starts = [r for r in proof['invocations'] if r.get('effect', {}).get('after')]
        self.assertEqual(len(starts), 2)
        fault = load(target / 'default' / f'fault-{starts[1]["site"]}' / 'trace.json')
        self.assertTrue(fault['frames'][starts[0]['end']]['signals']['C'])
        self.assertFalse(fault['frames'][starts[1]['end']]['signals']['C'])

    def test_unchanged_level_is_not_control(self):
        def set_high(key):
            return fixture([dict(op='set', signal=key, value=True)])

        target = set_high('C')
        target['program']['Act'] *= 2
        result = self.run_case([set_high('A'), set_high('B')], target)
        self.assertFalse(result['ok'])
        self.assertIn('实测效果', result['first_unmet']['reason'])

    def test_guard_covering_entire_joint_travel_has_no_discriminating_effect(self):
        def guard(x):
            return fixture([dict(op='guard', joint='Track', value=x, tolerance=1)])

        result = self.run_case([guard(0.01), guard(0.02)], guard(0.03), 'perception')
        self.assertFalse(result['certified'])
        self.assertIn('实测效果', result['first_unmet']['reason'])

    def test_guard_exactly_covering_decimal_endpoint_has_no_discriminating_effect(self):
        def guard(x):
            plan = fixture([dict(op='guard', joint='Track', value=x, tolerance=0.3)])
            plan['assembly']['links'][0]['limits'] = [0, 0.4]
            return plan

        result = self.run_case([guard(0.02), guard(0.04)], guard(0.1), 'perception')
        self.assertFalse(result['certified'])
        self.assertEqual(result['first_unmet']['project'], 'targets-0')
        self.assertIn('实测效果', result['first_unmet']['reason'])

    def test_failed_contact_during_injected_output_prevents_certification(self):
        def signal(key):
            return fixture([dict(op='set', signal=key, value=True)])

        target = signal('C')
        target['program']['Act'].append(dict(op='if', signal='C', value=True,
                                              then=[dict(op='delay', seconds=0.01)],
                                              **{'else': motion(0.08)['program']['Act']}))
        target['obstacles'] = [dict(kind='box', size=[0.02] * 3, pose=[0.2, 0.04, 0, 0, 0, 0])]
        result = self.run_case([signal('A'), signal('B')], target)
        self.assertFalse(result['ok'])
        self.assertFalse(result['first_unmet']['geometry'])
        self.assertTrue(load(self.out / 'targets-0/certification.json')['positive'])

    def test_sensor_bound_to_an_output_cannot_impersonate_a_position_measurement(self):
        result = self.run_case([observed('A'), observed('B')], observed('C'), 'perception')
        self.assertTrue(result['ok'], result)
        plan = fixture([dict(op='set', signal='Produced', value=True)])
        request = self.base / 'rebind.json'
        request.write_bytes(encode(dict(op='reuse', test=dict(plan=plan, args={'signal1': 'Produced'}))))
        bound = skillshelf.execute(request, self.out, self.base / 'reject')
        self.assertFalse(bound['certified'])
        self.assertFalse((self.base / 'reject/binding.json').exists())

    def test_no_held_out_generalization_if_only_name_changed(self):
        result = self.run_case([motion(0.01), motion(0.02)], dict(motion(0.01), name='NewName'))
        self.assertFalse(result['certified'])
        self.assertIn('已有实参', result['first_unmet']['reason'])

    def test_novelty_compares_one_export_across_sensor_shapes_and_unselected_windows(self):
        def both(suffix):
            plan = observed('Axis' + suffix)
            key = 'Tool' + suffix
            plan['inputs'][key] = dict(source='tool', tool='Reader', target=[0.2, 0, 0.04],
                                       tolerance=0.0001)
            plan['program']['SenseTool'] = observed(key)['program']['Act']
            return plan

        train = [both('A'), both('B')]
        result = self.run_case(train, observed('ToolA'), 'perception')
        self.assertFalse(result['certified'])
        self.assertFalse((self.out / 'lock.json').exists())
        self.assertEqual(len(result['roots']), 1)
        self.assertIn('已有实参', result['first_unmet']['reason'])
        self.assertFalse(load(self.out / 'matches.json')[0]['novel'])
        self.assertTrue(mining.audit(self.request, self.out)['reproduced'])
        # Only one tool switch remains. Its shape no longer even yields a pattern.
        catalog, exports = mining_patterns.discover([train[0], observed('AxisB')], 12)
        self.assertEqual(len(catalog['patterns']), 1)
        self.assertEqual(len(exports), 1)
        rows = mining_patterns.match(catalog, [observed('ToolA'), observed('Fresh')])
        self.assertEqual([row['novel'] for row in rows], [False, True])

    def test_training_module_in_a_skipped_program_still_counts_as_seen(self):
        hidden = self.base / 'existing.json'
        body = dict(params={}, steps=motion(0.03)['program']['Act'],
                    checks=[dict(kind='axis', joint='Track', value=0.03, tolerance=0.0001)])
        hidden.write_bytes(encode(dict(version=1, exports={'Existing': body})))
        caller = fixture([dict(op='call', name='Existing', args={})])
        caller['modules'] = [dict(path=hidden.name, sha256=file_digest(hidden))]
        result = self.run_case([motion(0.01), motion(0.02), caller], motion(0.03))
        self.assertTrue(result['projects'][2]['skipped'])
        self.assertFalse(result['certified'])
        self.assertIn('已有实参', result['first_unmet']['reason'])
        self.assertFalse(load(self.out / 'matches.json')[0]['novel'])

    def test_resealed_forgery_and_wrong_external_pin(self):
        result = self.run_case([motion(0.01), motion(0.02)], motion(0.03))
        self.assertTrue(result['ok'])
        request = self.base / 'rebind.json'
        request.write_bytes(encode(dict(op='reuse', test={}, lock_sha256='0' * 64)))
        with self.assertRaisesRegex(ValueError, '锁指纹'):
            skillshelf.execute(request, self.out, self.base / 'wrong')
        key = 'targets-0/default/fault-1/fault.json'
        item = self.out / key
        item.write_bytes(encode(dict(load(item), witness=None)))
        lock = load(self.out / 'lock.json')
        lock['files'][key] = file_digest(item)
        (self.out / 'lock.json').write_bytes(encode(lock))
        result['lock_sha256'] = file_digest(self.out / 'lock.json')
        (self.out / 'mining.json').write_bytes(encode(result))
        self.assertFalse(mining.audit(self.request, self.out)['reproduced'])
        with self.assertRaisesRegex(ValueError, '重放'):
            skillshelf.execute(request, self.out, self.base / 'tampered')

    def test_strict_request_and_paths(self):
        for extra in ({'slots': {}}, {'width': True}, {'require': ['unknown']},
                      {'train': ['../escape.json', 'lift.json']}, {'targets': []}):
            request = self.base / 'request.json'
            request.write_bytes(encode(dict(load(EX / 'discover.json'), **extra)))
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                mining.run(request, self.out)
