import json
import subprocess
import sys
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
PLAN = ROOT / 'examples/control/inspect.json'
INPUTS = PLAN.with_name('samples.json')
HAS_NUMPY = find_spec('numpy') is not None
HAS_MJ = find_spec('mujoco') is not None
if HAS_NUMPY:
    from robotics import feedback
    from robotics.project import encode


def samples():
    return json.loads(INPUTS.read_bytes())


@unittest.skipUnless(HAS_NUMPY, '需要 NumPy')
class SensorCycle(unittest.TestCase):
    def drive(self, records):
        ctl = feedback.Session.open(PLAN)
        data = feedback._schedule(records)
        output = []
        while ctl.trace is None:
            output.append(ctl.step(data.get(ctl.tick, [])))
        return ctl, output

    def test_new_reading_at_decision_time(self):
        rows = samples()
        high, commands = self.drive(rows)
        self.assertTrue(high.trace['ok'])
        self.assertTrue(commands[-1]['outputs']['Heavy'])
        self.assertAlmostEqual(max(r['q'][0] for r in commands), 0.06)
        self.assertTrue(high.trace['frames'][9]['inputs']['AtGate']['high'])
        self.assertTrue(high.trace['frames'][-1]['inputs']['Returned']['high'])
        self.assertEqual(high.trace['events'][1]['start'], 3)
        self.assertFalse(high.trace['frames'][7]['signals']['Mass'])
        rows[1]['samples'][0]['value'] = 2.4
        low, other = self.drive(rows)
        self.assertTrue(low.trace['ok'])
        self.assertEqual(commands[:3], other[:3])
        self.assertTrue(other[-1]['outputs']['Light'])
        self.assertAlmostEqual(min(r['q'][0] for r in other), -0.04)
        with self.assertRaisesRegex(ValueError, '结束'):
            low.step()

    def test_timeout_stops_before_further_output(self):
        ctl, output = self.drive(samples()[:3])
        self.assertTrue(any(r['outputs']['Heavy'] for r in output))
        self.assertTrue(output[-1]['stopped'])
        self.assertFalse(any(output[-1]['outputs'].values()))
        self.assertEqual(output[-2]['q'], output[-1]['q'])
        self.assertEqual(ctl.trace['first_unmet']['task'], 'input')
        self.assertIn('超时', ctl.trace['first_unmet']['reason'])

    def test_bad_input_is_not_a_branch(self):
        for change in (
            dict(seq=-1),
            dict(seq=True),
            dict(t=0.101),
            dict(signal='AtGate'),
            dict(value=1),
            dict(extra=True),
        ):
            with self.subTest(change=change):
                rows = samples()
                rows[0]['samples'][0].update(change)
                ctl, out = self.drive(rows)
                self.assertFalse(ctl.trace['ok'])
                self.assertEqual(out[-1]['tick'], 2)
                self.assertEqual(ctl.trace['events'], [])
        ctl = feedback.Session.open(PLAN)
        packet = [dict(signal='Mass', seq=5, value=3, t=0)]
        ctl.step(packet)
        self.assertIn('乱序', ctl.step(packet)['failure']['reason'])

    def test_stale_state_is_copied(self):
        session = feedback.Session.open(PLAN)
        session.state['q'][0] = 8
        reply = session.step()
        reply['outputs']['Heavy'] = True
        self.assertEqual(session.state['q'], [0.0])
        self.assertFalse(session.state['signals']['Heavy'])

    def test_read_deadline_and_work_deadline(self):
        for clock in (dict(read=0.06, ready=0.061), dict(read=0.01, ready=0.06)):
            ctl = feedback.Session.open(PLAN)
            r = feedback._cycle(ctl, True, 0, [], clock=clock)
            self.assertTrue(r['command']['stopped'])
            self.assertEqual(len(ctl.trace['frames']), 1)
            self.assertIn('截止', ctl.trace['first_unmet']['reason'])

    def test_realtime_sample_age_expires_at_read_or_before_commit(self):
        plan = json.loads(PLAN.read_bytes())
        plan['dt'] = 0.2
        plan['inputs'] = {'Mass': dict(plan['inputs']['Mass'], max_age=0.05)}
        plan['program'] = {
            'Weigh': [
                {
                    'op': 'if',
                    'signal': 'Mass',
                    'value': True,
                    'then': [dict(op='set', signal='Heavy', value=True)],
                    'else': [dict(op='set', signal='Light', value=True)],
                }
            ]
        }
        plan['checks'] = [dict(kind='signal', signal='Heavy', value=True)]
        for read, ready, stamp, stopped in (
            (0.101, 0.103, 0, True),
            (0.04, 0.051, 0, True),
            (0.04, 0.05, 0, False),
            (0.101, 0.105, 0.09, False),
        ):
            with self.subTest(read=read, ready=ready, stamp=stamp):
                ctl = feedback.Session(*feedback.machine.resolve(plan, PLAN.parent)[:2])
                packet = [dict(signal='Mass', seq=0, t=stamp, value=2.8)]
                reply = feedback._cycle(ctl, True, 0, packet, clock=dict(read=read, ready=ready))[
                    'command'
                ]
                self.assertIs(reply['stopped'], stopped)
                self.assertIs(reply['outputs']['Heavy'], not stopped)
                if stopped:
                    self.assertIn('Mass 输入超时', reply['failure']['reason'])
                    self.assertEqual(ctl.trace['events'], [])
                    self.assertEqual(ctl.tick, 1)
                    self.assertFalse(any(reply['outputs'].values()))

    def test_wrong_cycle_order_is_rejected(self):
        with self.assertRaises(ValueError):
            feedback._schedule(samples()[::-1])
        with self.assertRaises(ValueError):
            feedback._schedule([dict(tick=True, samples=[])])


@unittest.skipUnless(HAS_MJ and HAS_NUMPY, '需要 MuJoCo')
class Online(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dest = Path(tmp.name) / 'out'

    def test_recompute_commands_and_inputs(self):
        result = feedback.run(PLAN, self.dest, inputs=INPUTS)
        self.assertTrue(result['ok'])
        self.assertEqual(dict(result, reproduced=True), feedback.audit(PLAN, self.dest))
        file = self.dest / 'samples.json'
        data = json.loads(file.read_bytes())
        data['records'][3]['samples'][0]['value'] = 1.5
        file.write_bytes(encode(data))
        with self.assertRaisesRegex(ValueError, '输出不一致'):
            feedback.audit(PLAN, self.dest)

    def test_recorded_stop_and_clock_tampering(self):
        result = feedback.run(PLAN, self.dest)
        self.assertFalse(result['ok'])
        self.assertTrue(feedback.audit(PLAN, self.dest)['reproduced'])
        file = self.dest / 'samples.json'
        data = json.loads(file.read_bytes())
        data['records'][1]['clock']['read'] = -0.1
        file.write_bytes(encode(data))
        with self.assertRaisesRegex(ValueError, '单调时钟'):
            feedback.audit(PLAN, self.dest)

    def test_realtime_deadline_reproduces(self):
        with patch.object(feedback.time, 'monotonic', side_effect=[1.0, 1.0, 1.09, 1.1]):
            report = feedback.run(PLAN, self.dest, inputs=INPUTS, realtime=True)
        self.assertEqual(report['missed'], 1)
        self.assertTrue(feedback.audit(PLAN, self.dest)['reproduced'])

    def test_interactive_feedback(self):
        proc = subprocess.Popen(
            [
                sys.executable,
                '-B',
                ROOT / 'scripts/rsq.py',
                'control',
                PLAN,
                '--out',
                self.dest,
                '--stream',
                '--report',
                self.dest.parent / 'report.json',
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding='utf-8',
        )
        with proc:
            try:
                n = 0
                while True:
                    message = json.loads(proc.stdout.readline())
                    self.assertEqual(message['tick'], n)
                    t = message['state']['t']
                    samples_ = [
                        dict(signal=key, t=t, value=raw, seq=n)
                        for key, raw in (('Present', n >= 1), ('Mass', 2.3 if n > 0 else 4.5))
                    ]
                    print(json.dumps(dict(tick=n, samples=samples_)), file=proc.stdin, flush=True)
                    output = json.loads(proc.stdout.readline())
                    if output['done']:
                        break
                    n += 1
                self.assertTrue(output['outputs']['Light'])
                self.assertFalse(output['outputs']['Heavy'])
                self.assertEqual(proc.wait(timeout=15), 0, proc.stderr.read())
            finally:
                if proc.poll() is None:
                    proc.kill()
        self.assertTrue(feedback.audit(PLAN, self.dest)['ok'])

    def test_truncated_or_ambiguous_input_stops_and_replays(self):
        for n, packet in enumerate(
            ('', '{"tick":1,"samples":[]}\n', '{"tick":1,"tick":0,"samples":[]}\n')
        ):
            directory = self.dest / str(n)
            proc = subprocess.run(
                [
                    sys.executable,
                    '-B',
                    ROOT / 'scripts/rsq.py',
                    'control',
                    PLAN,
                    '--out',
                    directory,
                    '--stream',
                ],
                input=packet,
                capture_output=True,
                text=True,
                encoding='utf-8',
                timeout=15,
            )
            self.assertEqual(proc.returncode, 1, proc.stderr)
            query, command, result = map(json.loads, proc.stdout.splitlines())
            self.assertEqual(query['type'], 'sample')
            self.assertTrue(command['stopped'])
            self.assertFalse(any(command['outputs'].values()))
            self.assertEqual(result['type'], 'result')
            self.assertEqual(result['status'], 'stopped')
            self.assertTrue(feedback.audit(PLAN, directory)['reproduced'])

    def test_uncommitted_late_decision_is_not_reported(self):
        session = feedback.Session.open(PLAN)
        rows = feedback._schedule(samples())
        for tick in range(3):
            session.step(rows.get(tick, []))
        r = feedback._cycle(session, True, 0, rows[3], clock={'read': 0.151, 'ready': 0.20})
        self.assertTrue(r['command']['stopped'])
        self.assertFalse(any(e['op'] == 'if' for e in session.trace['events']))
        self.assertEqual(session.trace['frames'][-1]['q'], [0.0])
