import json
import sys
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from robotics import batch


class Batch(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.lock = self.root / 'lock'
        self.plans = self.root / 'plans'
        self.plans.mkdir()
        self.suite = self.root / 'suite.json'
        self.brief = self.root / 'brief.md'
        self.rules = self.root / 'rules.json'
        clause = '验收 home：轴 Feed 末位=0.016±0.0001米。'
        self.brief.write_text(f'领域：topology\n{clause}\n', encoding='utf8')
        self.rules.write_text(
            json.dumps(
                dict(version=1, domain='topology', requirements=[dict(id='home', line=2, source=clause)])
            )
        )
        self.suite.write_text(
            json.dumps(
                dict(
                    version=1,
                    cases=[dict(id=k, brief='brief.md', rules='rules.json') for k in ('a', 'b')],
                )
            )
        )

    def submit(self, key, ver, data):
        path = self.plans / key / str(ver) / 'plan.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def test_empty_and_invalid_keep_denominator(self):
        lock = batch.freeze(self.suite, self.lock)
        self.submit('b', 0, b'{}')
        result = batch.run(self.lock, self.plans, self.root / 'empty', fingerprint=lock['fingerprint'])
        self.assertEqual(result['total'], 2)
        self.assertEqual(result['final_rate'], 0)
        self.assertEqual(result['outcomes'], dict(missing=1, execution_error=1))

    def test_lock_and_submissions_are_checked(self):
        key = batch.freeze(self.suite, self.lock)['fingerprint']
        self.submit('a', 1, b'{}')
        with self.assertRaisesRegex(ValueError, '连续编号'):
            batch.run(self.lock, self.plans, self.root / 'gap', fingerprint=key)
        with self.assertRaisesRegex(ValueError, '指纹'):
            batch.run(self.lock, self.plans, self.root / 'invalid', fingerprint='fake')
        (self.lock / 'a' / 'brief.md').write_bytes(b'')
        with self.assertRaisesRegex(ValueError, '不一致'):
            batch.run(self.lock, self.plans, self.root / 'bad', fingerprint=key)

    def test_bad_case_ids_and_escapes(self):
        data = json.loads(self.suite.read_bytes())
        for fields in (dict(id='a'), dict(id='..'), dict(brief='../brief.md')):
            copy = json.loads(json.dumps(data))
            copy['cases'][1].update(fields)
            self.suite.write_text(json.dumps(copy))
            with self.assertRaises(ValueError):
                batch.freeze(self.suite, self.root / str(len(list(self.root.iterdir()))))

    @unittest.skipUnless(find_spec('numpy'), '需要 NumPy')
    def test_late_first_submission_does_not_inflate_the_first_round(self):
        key = batch.freeze(self.suite, self.lock)['fingerprint']
        first = batch.run(self.lock, self.plans, self.root / 'first', fingerprint=key)
        self.assertEqual(first['missing_first'], 2)
        self.submit('a', 0, (ROOT / 'examples/topology/transmission.json').read_bytes())
        for start, end in [('first', 'second'), ('second', 'third')]:
            result = batch.run(
                self.lock,
                self.plans,
                self.root / end,
                fingerprint=key,
                prior=self.root / start / 'batch.json',
            )
            self.assertEqual((result['first'], result['final'], result['late_submissions']), (0, 1, 1))
            self.assertEqual(result['missing_first'], 2)

    @unittest.skipUnless(find_spec('numpy'), '需要 NumPy')
    def test_original_attempt_cannot_disappear_on_retry(self):
        data = (ROOT / 'examples/topology/transmission.json').read_bytes()
        key = batch.freeze(self.suite, self.lock)['fingerprint']
        a = self.submit('a', 0, b'{}')
        self.submit('b', 0, data)
        original = batch.run(self.lock, self.plans, self.root / 'first', fingerprint=key)
        self.assertEqual(original['first'], 1, original)
        self.submit('a', 1, data)
        result = batch.run(
            self.lock,
            self.plans,
            self.root / 'retry',
            fingerprint=key,
            prior=self.root / 'first/batch.json',
        )
        self.assertEqual((result['first'], result['final'], result['revisions']), (1, 2, 1))
        a.write_bytes(data)
        with self.assertRaisesRegex(ValueError, '交卷或结论'):
            batch.run(
                self.lock,
                self.plans,
                self.root / 'replaced',
                fingerprint=key,
                prior=self.root / 'first/batch.json',
            )

    @unittest.skipUnless(find_spec('mujoco'), '需要 MuJoCo')
    def test_cross_domain_batch_and_pending(self):
        key = batch.freeze(ROOT / 'examples/suite.json', self.lock)['fingerprint']
        for k, plan in [
            ('sort', 'control/inspect'),
            ('lift', 'dynamics/transfer'),
            ('closure', 'topology/coupled'),
        ]:
            self.submit(k, 0, (ROOT / 'examples' / f'{plan}.json').read_bytes())
        result = batch.run(self.lock, self.plans, self.root / 'run', fingerprint=key)
        self.assertEqual((result['total'], result['pending'], result['first']), (3, 1, 2), result)
        self.assertFalse(result['ok'])
        self.assertEqual(result['cases'][0]['status'], 'covered_passed')
