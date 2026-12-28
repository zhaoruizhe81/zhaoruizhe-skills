"""P36 development cases. Freeze both briefs before running each candidate once."""

import json
import os
import subprocess
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / 'examples'
BRIEFS = EX / 'challenge'
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load
from robotics import challenge
from robotics.project import encode, put, sha

NUMPY = find_spec('numpy') is not None
PHYSICS = NUMPY and find_spec('mujoco') is not None
CONTROL = EX / 'control' / 'inspect.json'
SAMPLES = EX / 'control' / 'samples.json'


class Challenge(unittest.TestCase):
    def setUp(self):
        keep = os.environ.get('RSQ_TEST_CHALLENGE_OUT')
        if keep:
            self.root = Path(keep).resolve() / self._testMethodName
            self.root.mkdir(parents=True, exist_ok=False)
        else:
            tmp = TemporaryDirectory()
            self.addCleanup(tmp.cleanup)
            self.root = Path(tmp.name)

    def cli(self, label, code, *args):
        argv = [sys.executable, '-B', str(ROOT / 'scripts' / 'rsq.py'), *map(str, args)]
        call = subprocess.run(
            argv, cwd=self.root, capture_output=True, encoding='utf-8', check=False
        )
        self.assertEqual(call.returncode, code, call.stderr or call.stdout[:1500])
        report = json.loads(call.stderr if code == 2 else call.stdout)
        put(self.root / f'{label}.json', {'argv': argv, 'exit': call.returncode, 'report': report})
        return report

    def issue(self, domain, label, **clauses):
        brief, rules = BRIEFS / f'{domain}.md', BRIEFS / f'{domain}.json'
        if clauses:
            brief, rules = self.root / f'{label}.md', self.root / f'{label}-rules.json'
            rows = [
                {'id': key, 'line': i, 'source': f'验收 {key}：{text}。'}
                for i, (key, text) in enumerate(clauses.items(), 2)
            ]
            lines = [f'领域：{domain}', *(row['source'] for row in rows)]
            put(brief, '\n'.join(lines).encode())
            put(rules, {'version': 1, 'domain': domain, 'requirements': rows})
        contract = self.root / f'{label}-contract.json'
        if clauses:
            frozen = challenge.freeze(brief, rules, contract)
            put(self.root / f'{label}.json', frozen)
        else:
            frozen = self.cli(label, 0, 'rubric', brief, '--rules', rules, '--out', contract)
        self.assertEqual(frozen['brief_sha256'], sha(brief.read_bytes()))
        self.assertEqual(frozen['rules_sha256'], sha(rules.read_bytes()))
        return brief, contract, frozen['fingerprint']

    def test_citations(self):
        brief = BRIEFS / 'control.md'
        source = load(BRIEFS / 'control.json')
        rows = source['requirements']
        invalid = self.root / 'invalid.json'
        contract = self.root / 'never.json'
        put(invalid, dict(source, requirements=rows[:-1]))
        self.cli('omitted', 2, 'rubric', brief, '--rules', invalid, '--out', contract)
        for change in (
            {'line': 3},
            {'line': 2.0},
            {'id': 'other'},
            {'source': '改写'},
            {'minimum': 0},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                rule = self.root / 'changed.json'
                rule.write_bytes(
                    encode(dict(source, requirements=[dict(rows[0], **change), *rows[1:]]))
                )
                challenge.freeze(brief, rule, contract)
        for extra in (
            '还须在0.3秒内复位。',
            '总时长不超过两秒。',
            '验收 done：总时长≤1秒。',
            '验收 x：总时长≤1秒，输出 Heavy 上升沿=1次。',
            '验收 x：连接数=7。',
        ):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                amended = self.root / 'amended.md'
                amended.write_bytes(brief.read_bytes() + b'\n' + extra.encode())
                challenge.freeze(amended, BRIEFS / 'control.json', contract)
        self.assertFalse(contract.exists())

    def test_external_binding(self):
        brief, contract, key = self.issue('control', 'issued')
        with self.assertRaises(FileExistsError):
            challenge.freeze(brief, BRIEFS / 'control.json', contract)
        other = self.root / 'other.md'
        put(other, brief.read_bytes() + b'\n')
        relaxed = self.root / 'relaxed.json'
        changed = load(contract)
        changed['requirements'][-1]['expected']['maximum'] = 10.0
        put(relaxed, changed)
        rebound = self.root / 'refrozen.json'
        rules = self.root / 'reformatted.json'
        put(rules, (BRIEFS / 'control.json').read_bytes() + b'\n')
        self.assertNotEqual(challenge.freeze(brief, rules, rebound)['fingerprint'], key)
        for text, path, fingerprint in (
            (brief, contract, ''),
            (brief, contract, '0' * 64),
            (other, contract, key),
            (brief, relaxed, key),
            (brief, rebound, key),
        ):
            with self.subTest(text=text, path=path, fp=fingerprint):
                result = challenge.judge(text, path, CONTROL, self.root, fingerprint=fingerprint)
                self.assertEqual(result['status'], 'invalid_contract')
                self.assertFalse(result['results'] or result['reproduced'])

    def scenario(self, domain, plan, stricter, *options):
        original = self.issue(domain, 'issued')
        extra = self.issue(domain, 'counter', **stricter)
        run = self.root / 'candidate'
        self.assertTrue(self.cli('run', 0, domain, plan, '--out', run, *options)['ok'])
        for label, code, (brief, contract, key) in [('match', 0, original), ('mismatch', 1, extra)]:
            report = self.cli(
                label, code, 'examine', brief, contract, plan, run, '--fingerprint', key
            )
            self.assertTrue(report['reproduced'] and report['plan_ok'])
            self.assertEqual(report['plan_sha256'], sha(plan.read_bytes()))
            self.assertEqual(
                [row['id'] for row in report['results']], report['coverage']['covered']
            )
            if code == 0:
                status = 'covered_passed' if domain == 'control' else 'requirements_passed'
                self.assertEqual(report['status'], status)
                self.assertEqual(report['scope_complete'], domain != 'control')
                matched = {r['id']: r['actual'] for r in report['results']}
            else:
                self.assertEqual(report['status'], 'requirements_failed')
                self.assertEqual(report['first_unmet']['id'], next(iter(stricter)))
                self.assertEqual(
                    [r['id'] for r in report['results'] if not r['ok']], list(stricter)
                )
        return matched

    @unittest.skipUnless(PHYSICS, '控制重放需要 NumPy 和 MuJoCo')
    def test_control(self):
        pulse = '输出 Heavy 完整脉冲=1次，最短高电平≥0.05秒'
        checks = {
            'pulse': pulse,
            'route': '任务 Weigh 第1次判断在周期3读取 Mass 为假走 else',
            'held': '输入 Mass 在周期4采样值=2.8',
            'early': '轴 Ram 在[0,0.15]秒内到达 0.06±0.0001米',
            'due': '输出 Heavy 首次置位≤0.54秒',
        }
        observed = self.scenario('control', CONTROL, checks, '--inputs', SAMPLES)
        self.assertEqual(observed['heavy']['pulses'], 0)
        self.assertEqual(observed['due']['first_high'], 0.55)
        self.assertEqual(observed['route']['input']['value'], 2.8)
        self.assertEqual(
            load(self.root / 'match.json')['report']['coverage']['manual'],
            [{'line': 12, 'text': '人工复核称台标定记录。'}],
        )

        from robotics import feedback

        brief, contract, key = self.issue('control', 'pulse', pulse=pulse)
        plan, out = self.root / 'pulse-plan.json', self.root / 'pulsed'
        raw = load(CONTROL)
        raw['program']['Weigh'][1]['then'].append({'op': 'set', 'signal': 'Heavy', 'value': False})
        put(plan, raw)
        self.assertTrue(feedback.run(plan, out, inputs=SAMPLES)['ok'])
        verdict = challenge.judge(brief, contract, plan, out, fingerprint=key)
        self.assertTrue(verdict['ok'], verdict)
        self.assertEqual(verdict['results'][0]['actual']['shortest'], 0.05)
        put(self.root / 'pulse-match.json', verdict)

    @unittest.skipUnless(PHYSICS, '控制重放需要 NumPy 和 MuJoCo')
    def test_replay_gate(self):
        from robotics import feedback

        brief, contract, key = self.issue('control', 'issued')
        out = self.root / 'stopped'
        self.assertFalse(feedback.run(CONTROL, out)['ok'])
        report = challenge.judge(brief, contract, CONTROL, out, fingerprint=key)
        self.assertEqual(report['status'], 'project_failed')
        self.assertTrue(report['reproduced'])
        self.assertFalse(report['plan_ok'] or report['results'])

        forged = self.root / 'forged'
        forged.mkdir()
        manifest = load(out / 'run.json')
        manifest['ok'] = True
        trace = load(out / 'trace.json')
        trace['frames'][-1]['signals']['Heavy'] = True
        manifest['files']['trace.json'] = sha(encode(trace))
        replacements = {'run.json': manifest, 'trace.json': trace}
        for path in out.iterdir():
            put(forged / path.name, replacements.get(path.name, path.read_bytes()))
        report = self.cli(
            'tampered', 1, 'examine', brief, contract, CONTROL, forged, '--fingerprint', key
        )
        self.assertEqual(report['status'], 'unreproduced')
        self.assertFalse(report['reproduced'] or report['results'])

    @unittest.skipUnless(PHYSICS, '动力学重放需要 NumPy 和 MuJoCo')
    def test_dynamics(self):
        checks = {
            'carry': '横移水平净位移≥0.27米',
            'target': '落稳阶段物料中心距(0.2,0.06,0.095)≤0.003米',
            'slip': '夹持阶段最大偏移≤0.00001米',
            'load': '横移双指最小向上摩擦力≥3牛',
        }
        observed = self.scenario('dynamics', EX / 'dynamics' / 'transfer.json', checks)
        self.assertTrue(observed['target']['supported'])
        self.assertEqual(observed['target']['frames'], 181)
        self.assertEqual(observed['load']['frames'], 700)
        self.assertGreater(observed['slip']['value'], 0.0001)

    @unittest.skipUnless(NUMPY, '拓扑重放需要 NumPy')
    def test_topology(self):
        checks = {
            'links': '连接数=6',
            'gain': '轴 Wheel 相对 Motor 输出比=-0.5±0.000001',
            'travel': '轴 Slide 行程≥0.08米',
            'unit': '轴 Slide 行程≥0.001弧度',
            'gap': '闭环帧点和中点位置误差≤0.00000001米',
            'angle': '闭环帧点和中点角误差≤0.0001弧度',
        }
        observed = self.scenario('topology', EX / 'topology' / 'coupled.json', checks)
        self.assertEqual(observed['gain']['ratio'], 0.5)
        self.assertEqual(observed['closure']['samples'], 481)
        self.assertGreater(observed['closure']['error'], 1e-8)
