"""P35. Exercise generation, immutable publication, independent replay and rebinding."""

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / 'examples' / 'skillshelf'
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load

NUMPY = importlib.util.find_spec('numpy') is not None
MUJOCO = NUMPY and importlib.util.find_spec('mujoco') is not None
if NUMPY:
    from robotics import machine, skillshelf
    from robotics.project import encode, file_digest, sha


def pulse(**changes):
    raw = load(EX / 'undetected.json')
    raw['checks'] = load(EX / 'extract.json')['checks']
    return dict(raw, **changes)


def choice_plan():
    plan = load(EX / 'vertical.json')
    plan['inputs'] = {'Select': {'source': 'digital', 'initial': False, 'max_age': 0.1}}
    plan['native_choice'] = {'input': 'Select', 'tick': 3}
    plan['program']['Inspect'] = [{'op': 'delay', 'seconds': 0.03}]
    plan['checks'] = [{'kind': 'duration', 'maximum': 2}]
    return plan


def choice_request(child):
    def expose(channel):
        return {'op': 'call', 'name': 'Expose', 'args': {'channel': channel, 'width': 0.02}}

    plan = choice_plan()
    plan['modules'] = [{'path': 'child/modules/Expose.json', 'sha256': child['module_sha256']}]
    plan['program']['Inspect'].append(
        {
            'op': 'if',
            'signal': 'Select',
            'value': True,
            'then': [expose('HighOnly')],
            'else': [expose('LowOnly')],
        }
    )
    return pulse(
        name='CommonPulse',
        dependencies=[child['lock']['root']],
        steps=[{'op': 'call', 'name': 'Expose', 'args': {'channel': '$channel', 'width': '$width'}}],
        test={'plan': plan, 'args': {'channel': 'Common', 'width': 0.03}},
    )


def choice_motion(low):
    raw = pulse(name='SelectLift')
    raw['test']['plan'] = choice_plan()
    raw['steps'].insert(
        0,
        {
            'op': 'if',
            'signal': 'Select',
            'value': True,
            'then': [{'op': 'joint', 'to': {'Lift': 0.02}}],
            'else': [{'op': 'joint', 'to': {'Lift': low}}],
        },
    )
    return raw


class Requests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.store = self.base / 'store'

    def run_request(self, request, out=None):
        if isinstance(request, str):
            path = EX / (request + '.json')
        else:
            path = self.base / 'request.json'
            path.write_bytes(encode(request))
        return skillshelf.execute(path, self.store, self.base / out if out else None)


@unittest.skipUnless(NUMPY, '需要 NumPy')
class Preview(Requests):
    def test_kinematic_never_publishes(self):
        raw = pulse(op='test', backend='kinematic')
        result = self.run_request(raw, 'preview')
        self.assertEqual(result['status'], 'logic_only')
        self.assertEqual(result['scope'], 'signals')
        self.assertFalse(result['physical'])
        self.assertFalse((self.base / 'preview/lock.json').exists())
        with self.assertRaisesRegex(ValueError, 'mujoco'):
            self.run_request(dict(raw, op='publish'))
        self.assertFalse(self.store.exists())

    def test_strict_schema_and_paths(self):
        raw = pulse(op='test', backend='kinematic')
        for version in [1, True, '1.2', '01.2.3', 'latest', '2.*', '../1.2.3', '1.0.0\n']:
            with self.subTest(version=version), self.assertRaisesRegex(ValueError, 'version'):
                self.run_request(dict(raw, version=version))
        for changes in [
            {'name': 'Move'},
            {'name': 'a/b'},
            {'tags': ['abc', 'ABC']},
            {'test': {'args': {'width': True, 'channel': 'Q'}}},
            {'params': {'width': 'number', 'channel': 'id'}},
            {'checks': []},
            {'steps': [{'op': 'exec'}]},
            {'certified': True},
            {'dependencies': [{}]},
        ]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.run_request(dict(raw, **changes))
        for path in ['../outside.json', '/outside.json', 'C:/outside.json', 'a\\b.json', './a.json']:
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.run_request(dict(raw, test={'plan': path, 'args': {}}))
        (self.base / 'alias.json').symlink_to(EX / 'vertical.json')
        with self.assertRaisesRegex(ValueError, '符号链接'):
            self.run_request(dict(raw, test={'plan': 'alias.json', 'args': {}}))
        with self.assertRaisesRegex(ValueError, '独立'):
            self.run_request(raw, 'store/sub')
        path = self.base / 'duplicate.json'
        path.write_text('{"op":"test","op":"publish"}')
        with self.assertRaisesRegex(ValueError, '重复'):
            skillshelf.execute(path, self.store)
        self.assertFalse(self.store.exists())

    def test_extraction_requires_a_lossless_typed_substitution(self):
        raw = dict(load(EX / 'extract.json'), backend='kinematic', op='test')
        spec = dict(raw['extract'], plan=load(EX / 'vertical.json'))
        for changes in [
            {'range': [True, 3]},
            {'range': [1, 7]},
            {'range': [2, 2]},
            {'slots': {}},
            {'slots': {'channel': ['0.signal', '2.value'], 'width': ['1.seconds']}},
            {'slots': {'channel': ['0.signal', '0.signal'], 'width': ['1.seconds']}},
            {'slots': {'channel': ['0.signal'], 'width': ['3.seconds']}},
        ]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.run_request(dict(raw, extract=dict(spec, **changes)))
        spec['plan']['program']['Inspect'][4]['signal'] = 'Changed'
        with self.assertRaisesRegex(ValueError, '原始值不一致'):
            self.run_request(dict(raw, extract=spec))


@unittest.skipUnless(MUJOCO, '需要 NumPy 与 MuJoCo')
class Shelf(Requests):
    def test_native_choice_publish_verify_and_bind_branch_specific_outputs(self):
        request = choice_request(self.run_request(pulse(), 'child'))
        published = self.run_request(request, 'choice')
        self.assertEqual(published['status'], 'published')
        self.assertEqual(published['root_calls'], 2)
        self.assertEqual(published['invocations'], 6)
        self.assertEqual(published['scope'], 'signals')
        self.assertEqual(published['blocks'], ['Common', 'HighOnly', 'LowOnly'])
        proof = load(self.base / 'choice/certification.json')
        sites = proof['invocations']
        parents = [s for s in sites if s['module'] == 'CommonPulse']
        self.assertEqual([s['branch'] for s in parents], ['low', 'high'])
        self.assertEqual(parents[0]['site'], parents[1]['site'])
        self.assertEqual([s['parent'] for s in sites if s['parent']], [s['site'] for s in parents])
        for tag, expected in [
            ('positive', [True, True]),
            ('negative-0', [False, False]),
            ('negative-1', [True, False]),
            ('negative-2', [False, True]),
        ]:
            results = []
            for branch in ('low', 'high'):
                folder = self.base / 'choice' / tag / branch
                results.append(load(folder / 'verdict.json')['ok'])
                self.assertTrue(load(folder / 'mujoco.json')['ok'])
            self.assertEqual(results, expected, tag)
        verified = self.run_request({'op': 'verify', 'lock': published['lock']})
        self.assertEqual(verified['sha256'], published['sha256'])
        request['test']['args']['channel'] = 'Rebound'
        bound = self.run_request(
            {'op': 'bind', 'lock': published['lock'], 'test': request['test']}, 'target'
        )
        self.assertEqual(bound['status'], 'bound')
        self.assertEqual(bound['blocks'], ['HighOnly', 'LowOnly', 'Rebound'])
        self.assertEqual(
            load(self.base / 'target/plan.json')['native_choice'], {'input': 'Select', 'tick': 3}
        )

    def test_native_choice_motion_counted_per_branch(self):
        for low in (0, 0.01):
            with self.subTest(low=low):
                result = self.run_request(dict(choice_motion(low), op='test'))
                self.assertEqual(result['scope'], 'motion_mujoco' if low else 'signals')
                self.assertEqual(result['root_calls'], 2)
                moving = ['low', 'high'] if low else ['high']
                self.assertEqual(result['moving_calls'], [{'branch': b, 'site': 1} for b in moving])

    def test_native_choice_rejects_wrong_branch_and_missing_local_failure(self):
        certify = machine.certify

        def damaged(*args):
            result = certify(*args)
            out = args[3]
            folder = out / 'negative-0/high'
            target = folder / filename
            if filename == 'trace.json':
                target.write_bytes((out / 'negative-0/low/trace.json').read_bytes())
            else:
                verdict = load(target)
                verdict['checks'] = [c for c in verdict['checks'] if 'site' not in c]
                target.write_bytes(encode(verdict))
            result['files'][target.relative_to(out).as_posix()] = file_digest(target)
            (out / 'certification.json').write_bytes(encode(result))
            return result

        for filename, error in [('trace.json', '选择输入与分支不符'), ('verdict.json', '局部检出记录')]:
            with self.subTest(filename=filename), patch.object(machine, 'certify', damaged):
                with self.assertRaisesRegex(ValueError, error):
                    self.run_request(choice_motion(0.01))
                self.assertFalse(self.store.exists())

    def test_native_choice_contact_in_one_negative_blocks_publication(self):
        raw = pulse()
        plan = raw['test']['plan'] = choice_plan()
        plan['native_choice']['tick'] = 4
        plan['obstacles'] = [{'kind': 'box', 'size': [0.02] * 3, 'pose': [0.1, 0.2, 0.04, 0, 0, 0]}]
        raw['steps'][1] = {
            'op': 'if',
            'signal': 'Select',
            'value': True,
            'then': [
                {
                    'op': 'if',
                    'signal': '$channel',
                    'value': True,
                    'then': [{'op': 'delay', 'seconds': '$width'}],
                    'else': [{'op': 'joint', 'to': {'Lift': 0.05}}],
                }
            ],
            'else': [{'op': 'delay', 'seconds': 0.08}],
        }
        rejected = self.run_request(raw, 'blocked')
        self.assertTrue(rejected['positive'])
        self.assertFalse(rejected['ok'])
        self.assertEqual(rejected['first_unmet']['code'], 'contact')
        self.assertEqual(rejected['first_unmet']['branch'], 'high')
        self.assertEqual(rejected['first_unmet']['blocked'], 'Exposed')
        self.assertTrue(load(self.base / 'blocked/negative-0/low/mujoco.json')['ok'])
        self.assertFalse(load(self.base / 'blocked/negative-0/high/mujoco.json')['ok'])
        self.assertFalse(self.store.exists())

    def test_cli_ready_inputs_discovery_and_roundtrip(self):
        result = self.run_request('publish', 'copy')
        self.assertEqual(result['scope'], 'motion_mujoco')
        self.assertEqual(result['status'], 'published')
        self.assertEqual(result['moving_calls'], [1])
        self.assertEqual(result['root_calls'], 1)
        self.assertFalse(result['physical'])
        folder = Path(result['record'])
        self.assertEqual(result['sha256'], file_digest(folder / 'release.json'))
        self.assertEqual(result['lock_sha256'], file_digest(folder / 'lock.json'))
        self.assertEqual(
            (folder / 'source/request.json').read_bytes(), (EX / 'publish.json').read_bytes()
        )
        cases = load(folder / 'cases.json')
        for case in [cases['positive'], *cases['negatives']]:
            cmd = [sys.executable, '-B', ROOT / 'scripts/rsq.py', *case['argv']]
            proc = subprocess.run(cmd, cwd=folder, capture_output=True, text=True, check=False)
            self.assertEqual(proc.returncode, 0 if case['expect_ok'] else 1, proc.stderr)
            self.assertIs(json.loads(proc.stdout)['ok'], case['expect_ok'])
        self.assertEqual(self.run_request('discover')['abilities'][0]['sha256'], result['sha256'])
        self.assertEqual(self.run_request({'op': 'discover', 'query': '不存在'})['count'], 0)
        verified = self.run_request('verify', 'replay')
        self.assertTrue(verified['reproduced'])
        self.assertEqual(verified['sha256'], result['sha256'])
        self.assertEqual(skillshelf._inventory(folder), skillshelf._inventory(self.base / 'replay'))
        self.assertEqual(skillshelf._inventory(folder), skillshelf._inventory(self.base / 'copy'))

    def test_bind_different_assembly_retains_checks_and_retests(self):
        source = EX / 'vertical.json'
        before = source.read_bytes()
        first = self.run_request('publish')
        with patch.object(machine, 'certify', wraps=machine.certify) as calls:
            bound = self.run_request('bind', 'target')
        self.assertEqual(calls.call_count, 2)
        self.assertTrue(bound['retested'])
        self.assertEqual(bound['status'], 'bound')
        self.assertEqual(bound['blocks'], ['Exposed'])
        self.assertNotEqual(bound['plan'], first['plan'])
        self.assertNotEqual(bound['certification'], first['certification'])
        self.assertEqual(bound['lock'], first['lock'])
        target = self.base / 'target'
        self.assertEqual(before, source.read_bytes())
        self.assertEqual(before, (target / 'source/plan.json').read_bytes())
        new, old = load(target / 'plan.json'), load(source)
        step = new['program']['Inspect'][1]
        self.assertEqual(step['name'], 'SpotAt')
        old['program']['Inspect'][1:5] = [step]
        self.assertEqual(new.pop('modules')[0]['sha256'], first['module_sha256'])
        self.assertEqual(old, new)
        with self.assertRaisesRegex(ValueError, '已存在'):
            self.run_request('bind', 'target')
        bad = load(EX / 'bind.json')
        bad['test']['plan'] = load(source)
        bad['test']['args']['point'] = [0.1, 0.2, 0.07]
        failed = self.run_request(bad, 'miss')
        self.assertFalse(failed['ok'])
        self.assertEqual(failed['first_unmet']['check']['kind'], 'interlock')
        self.assertFalse((self.base / 'miss/binding.json').exists())
        self.assertFalse((self.base / 'miss/lock.json').exists())
        bad['test']['args']['point'] = [0.1, 0.2, 0.08]
        bad['test']['plan']['obstacles'] = [
            {'kind': 'box', 'size': [0.02] * 3, 'pose': [0.1, 0.2, 0.04, 0, 0, 0]}
        ]
        hit = self.run_request(bad, 'hit')
        self.assertFalse(hit['ok'])
        self.assertEqual(hit['first_unmet']['code'], 'contact')
        self.assertEqual(self.run_request('verify')['sha256'], first['sha256'])

    def test_extract_snapshot_and_nested_output_coverage(self):
        original = self.base / 'vertical.json'
        original.write_bytes((EX / 'vertical.json').read_bytes())
        single = self.run_request(load(EX / 'extract.json'))
        self.assertEqual(single['origin'], 'extract')
        self.assertEqual(single['scope'], 'signals')
        self.assertEqual(single['moving_calls'], [])
        self.assertFalse(single['physical'])
        self.assertEqual(original.read_bytes(), (EX / 'vertical.json').read_bytes())
        original.unlink()
        paired = self.run_request('dependent')
        self.assertEqual(paired['lock']['dependencies'], [single['lock']['root']])
        self.assertEqual(paired['blocks'], ['CameraA', 'CameraB'])
        self.assertEqual(paired['invocations'], 3)
        self.assertEqual(paired['negatives'], 2)
        self.assertEqual(paired['scope'], 'signals')
        certificate = load(Path(paired['record']) / 'certification.json')
        self.assertEqual(
            [r['detected'] for r in certificate['invocations']],
            [['CameraA'], ['CameraB'], ['CameraA', 'CameraB']],
        )
        lock = paired['lock']
        (self.base / 'pin.json').write_bytes(encode(lock))
        args = [{'left': 'A', 'right': 'B', 'width': 0.04}, {'left': 'C', 'right': 'D', 'width': 0.02}]
        req = {
            'op': 'bind',
            'lock': 'pin.json',
            'lock_sha256': paired['lock_sha256'],
            'test': {'args': args},
        }
        bound = self.run_request(req, 'pair')
        self.assertEqual(bound['root_calls'], 2)
        self.assertEqual(bound['blocks'], ['A', 'B', 'C', 'D'])
        self.assertEqual(bound['scope'], 'signals')
        self.assertEqual(bound['invocations'], 6)
        with self.assertRaisesRegex(ValueError, '锁指纹'):
            self.run_request(dict(req, lock_sha256='0' * 64), 'wrong')
        with self.assertRaisesRegex(ValueError, '依赖锁'):
            self.run_request({'op': 'verify', 'lock': dict(lock, dependencies=[])})
        with self.assertRaisesRegex(ValueError, '发布指纹'):
            self.run_request(dict(lock['root'], op='verify', sha256='0' * 64))

    def test_no_inherited_certificate_or_overwrite(self):
        first = self.run_request('extract')
        snapshot = skillshelf._inventory(self.store)
        for raw in ['extract', pulse(version='1.0.0'), pulse(name='EXPOSE', version='1.0.0')]:
            with self.assertRaisesRegex(ValueError, '已存在'):
                self.run_request(raw)
        result = self.run_request('undetected', 'failed')
        self.assertTrue(result['positive'])
        self.assertFalse(result['ok'])
        self.assertEqual(result['first_unmet']['detected'], [])
        self.assertFalse((self.base / 'failed/release.json').exists())
        self.assertEqual(snapshot, skillshelf._inventory(self.store))
        with self.assertRaisesRegex(ValueError, '记录缺失'):
            self.run_request({'op': 'verify', 'name': 'Expose', 'version': '1.0.1'})
        second = self.run_request(pulse())
        self.assertNotEqual(second['sha256'], first['sha256'])
        self.assertEqual(
            self.run_request({'op': 'verify', 'lock': first['lock']})['sha256'], first['sha256']
        )
        self.assertEqual(self.run_request({'op': 'discover', 'name': 'Expose'})['count'], 2)

    def test_transitive_dependencies_conflicts_missing_and_unpinned_calls(self):
        one = self.run_request('extract')
        pair = self.run_request('dependent')
        args = {'left': '$left', 'right': '$right', 'width': '$width'}
        outer = dict(
            load(EX / 'dependent.json'),
            name='Outer',
            dependencies=[pair['lock']['root']],
            steps=[{'op': 'call', 'name': 'PairedExposure', 'args': args}],
        )
        published = self.run_request(outer)
        self.assertEqual(published['lock']['dependencies'], [one['lock']['root'], pair['lock']['root']])
        two = self.run_request(pulse())
        self.assertEqual(
            self.run_request({'op': 'verify', 'lock': published['lock']})['status'], 'verified'
        )
        for dependencies in [
            [],
            [pair['lock']['root']] * 2,
            [pair['lock']['root'], two['lock']['root']],
            [dict(pair['lock']['root'], sha256=two['sha256'])],
            [dict(pair['lock']['root'], version='9.9.9')],
        ]:
            with self.subTest(dependencies=dependencies), self.assertRaises(ValueError):
                self.run_request(dict(outer, version='1.1.0', dependencies=dependencies))
        (Path(one['record']) / 'modules/Expose.json').unlink()
        with self.assertRaisesRegex(ValueError, '重放'):
            self.run_request({'op': 'bind', 'lock': published['lock'], 'test': outer['test']}, 'missing')
        self.assertFalse((self.base / 'missing').exists())

    def test_altered_evidence_and_resealed_manifest_rejected(self):
        first = self.run_request(pulse())
        record = Path(first['record'])
        verify = {'op': 'verify', 'name': first['name'], 'version': first['version']}
        for member in [
            'modules/Expose.json',
            'positive/trace.json',
            'negative-0/mujoco.json',
            'plan.json',
            'cases.json',
            'source/request.json',
            'lock.json',
            'release.json',
        ]:
            item = record / member
            saved = item.read_bytes()
            item.write_bytes(saved + b' ')
            with self.subTest(member=member), self.assertRaisesRegex(ValueError, '重放'):
                self.run_request(verify)
            item.write_bytes(saved)
        extra = record / 'run.json'
        extra.touch()
        with self.assertRaisesRegex(ValueError, '重放'):
            self.run_request({'op': 'discover'})
        extra.unlink()
        extra.symlink_to(record / 'plan.json')
        with self.assertRaisesRegex(ValueError, '非法记录'):
            self.run_request(verify)
        extra.unlink()
        proof_path, release_path = record / 'certification.json', record / 'release.json'
        proof, manifest = load(proof_path), load(release_path)
        proof['invocations'][0]['detected'] = []
        proof_path.write_bytes(encode(proof))
        manifest['files'][proof_path.name] = manifest['certification']['certification'] = file_digest(
            proof_path
        )
        release_path.write_bytes(encode(manifest))
        lock = load(record / 'lock.json')
        lock['root']['sha256'] = sha(encode(manifest))
        (record / 'lock.json').write_bytes(encode(lock))
        with self.assertRaisesRegex(ValueError, '重放'):
            self.run_request({'op': 'verify', 'lock': lock})

    def test_no_laundering_by_another_task_or_a_dormant_output(self):
        raw = pulse()
        raw['steps'].append(
            {
                'op': 'if',
                'signal': '$channel',
                'value': True,
                'then': [{'op': 'set', 'signal': 'Hidden', 'value': True}],
                'else': [{'op': 'delay', 'seconds': 0.02}],
            }
        )
        report = self.run_request(raw)
        self.assertFalse(report['ok'])
        self.assertEqual(report['blocks'], ['Exposed', 'Hidden'])
        plan = load(EX / 'vertical.json')
        plan['program']['Other'] = [{'op': 'set', 'signal': 'Hidden', 'value': True}]
        raw['test'] = {'plan': plan, 'task': 'Inspect', 'range': [2, 5], 'args': raw['test']['args']}
        with self.assertRaisesRegex(ValueError, '多任务'):
            self.run_request(raw)
        del plan['program']['Other']
        plan['program']['Other'] = [{'op': 'joint', 'to': {'Lift': 0.02}}]
        plan['program']['Inspect'] = [{'op': 'delay', 'seconds': 0.1}]
        plan['checks'] = [{'kind': 'duration', 'maximum': 1}]
        req = pulse(test={'plan': plan, 'task': 'Inspect', 'range': [0, 1], 'args': raw['test']['args']})
        result = self.run_request(req)
        self.assertEqual(result['scope'], 'signals')
        self.assertFalse(result['moving_calls'])

    def test_mid_publish_changes_or_interruption_leave_no_release(self):
        certify = machine.certify

        def changed(*args):
            result = certify(*args)
            (self.base / 'request.json').write_bytes(b'{}')
            return result

        with patch.object(machine, 'certify', changed), self.assertRaisesRegex(ValueError, '输入变化'):
            self.run_request(pulse())
        with patch.object(Path, 'rename', side_effect=OSError('disk full')), self.assertRaises(OSError):
            self.run_request(pulse())
        self.assertFalse(list(self.store.iterdir()))
        self.assertEqual(self.run_request(pulse())['status'], 'published')
