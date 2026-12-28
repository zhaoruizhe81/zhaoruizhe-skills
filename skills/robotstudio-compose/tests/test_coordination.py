"""Multi-arm schedules, failed prefixes and independent evidence checks."""

import sys
import unittest
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load
from robotics import audit, coordination, engine, model, project


def parallel():
    return load(ROOT / 'examples/platform/parallel.json')


def acquire(key, **opts):
    return {'op': 'acquire', 'resource': key, **opts}


def free(key):
    return {'op': 'free', 'resource': key}


def wait(key, timeout=3):
    return {'op': 'wait', 'signal': key, 'value': True, 'timeout': timeout}


def send(key, value=True):
    return {'op': 'set', 'signal': key, 'value': value}


def delay(seconds):
    return {'op': 'delay', 'seconds': seconds}


def schedule(**steps):
    return {
        'version': 2,
        'title': '协调任务',
        'dt': 0.1,
        'timeout': 6,
        'scene': {'size': [4, 4]},
        'robots': {'arm': {'kind': 'gantry', 'pose': [2, 2, 0]}},
        'resources': ['x', 'y', 'z', 'w'],
        'signals': {'x': False, 'y': False},
        'tasks': {k: {'steps': v} for k, v in steps.items()},
        'checks': [{'id': 'time', 'kind': 'duration', 'maximum': 6}],
    }


def reverse_declarations(raw):
    other = deepcopy(raw)
    for data, key in [
        (other, 'tasks'),
        (other, 'robots'),
        (other, 'signals'),
        (other['scene'], 'objects'),
    ]:
        if key in data:
            data[key] = dict(reversed(list(data[key].items())))
    other['resources'].reverse()
    return other


class Coordination(unittest.TestCase):
    def execute(self, raw, code=None, block=None):
        p = model.normalize(raw)
        tr = engine.simulate(p, block)
        other = model.normalize(reverse_declarations(raw))
        self.assertEqual(tr, engine.simulate(other, block))
        with (
            patch.object(engine, 'simulate', side_effect=AssertionError),
            patch.object(coordination, 'cycle', side_effect=AssertionError),
        ):
            report = audit.assess(p, tr)
            self.assertEqual(report, audit.assess(other, tr))
        if code:
            issue = tr['failure']
            self.assertEqual(issue['code'], code, issue)
            self.assertEqual(issue['t'], tr['frames'][-1]['t'])
            self.assertFalse(report['ok'])
            self.assertEqual(report['issues'], [issue])
        else:
            self.assertTrue(report['ok'], report['issues'])
        return p, tr, report

    def test_parallel_holds_and_handover(self):
        p, tr, result = self.execute(parallel())
        records = tr['coordination']
        self.assertEqual(result['coordination'], records)
        self.assertEqual(result['metrics']['peak_held'], 2)
        self.assertEqual(result['metrics']['parallel_seconds'], 3.8)
        self.assertEqual(result['metrics']['contested_grants'], 1)
        self.assertEqual(
            records['parallel'],
            [{'start': 0.05, 'end': 3.85, 'holders': {'left': 'part', 'right': 'tray'}}],
        )
        first, second = records['arbitration']
        self.assertEqual(
            first,
            {
                't': 0.7,
                'resource': 'handover',
                'step': 'feed/3',
                'owner': 'feed',
                'contenders': ['feed/3', 'receive/3'],
            },
        )
        self.assertEqual((second['t'], second['owner']), (6.8, 'receive'))
        resource, signal = records['waits']
        self.assertEqual(
            (resource['step'], resource['owner_step'], resource['start'], resource['t']),
            ('receive/3', 'feed/3', 0.65, 6.75),
        )
        self.assertEqual(
            (signal['step'], signal['owner_step'], signal['target']),
            ('feed/9', 'receive/11', 'collected'),
        )
        for state in tr['frames'][1:13]:
            for robot, item in [('left', 'part'), ('right', 'tray')]:
                self.assertEqual(state['robots'][robot]['held'], item)
                self.assertEqual(state['robots'][robot]['tcp'], state['items'][item])
        self.assertTrue(any(f['robots']['right']['held'] == 'part' for f in tr['frames']))
        for edit in [
            lambda t: t.pop('coordination'),
            lambda t: t['coordination']['parallel'][0].update(end=2),
            lambda t: t['coordination']['arbitration'][0]['contenders'].reverse(),
            lambda t: t['coordination']['waits'][0].update(owner_step='feed/2'),
            lambda t: t['frames'][4]['robots']['right'].update(held='part'),
            lambda t: t['frames'][4]['items'].update(tray=[0, 0, 0]),
        ]:
            changed = deepcopy(tr)
            edit(changed)
            self.assertFalse(audit.assess(p, changed)['ok'])

    def test_legacy_single_item_does_not_gain_evidence_fields(self):
        raw = load(ROOT / 'examples/platform/transfer.json')
        _, tr, report = self.execute(raw)
        self.assertNotIn('coordination', tr)
        self.assertNotIn('coordination', report)
        self.assertEqual(report['metrics'], {'duration': 14.95, 'frames': 300, 'devices': 2})

    def test_resource_rings_exclude_tail_and_unrelated_motion(self):
        def visit(a, b):
            return [acquire(a), acquire(b), free(b), free(a)]

        raw = schedule(
            a=[delay(0.1), acquire('y'), free('y')],
            b=visit('x', 'y'),
            c=visit('y', 'x'),
            d=visit('z', 'w'),
            e=visit('w', 'z'),
            moving=[{'op': 'move', 'to': [2.4, 2, 0.55]}],
        )
        raw['tasks']['moving']['robot'] = 'arm'
        p, tr, _ = self.execute(raw, 'deadlock')
        issue = tr['failure']
        self.assertEqual(
            (issue['t'], issue['step'], issue['target'], issue['owner']), (0.2, 'b/2', 'y', 'c')
        )
        self.assertEqual(
            [(e['step'], e['owner_step'], e['resource']) for e in issue['cycle']],
            [('b/2', 'c/1', 'y'), ('c/2', 'b/1', 'x')],
        )
        self.assertEqual(len(tr['coordination']['waits']), 5)
        for edit in [
            lambda t: t['failure']['cycle'].pop(),
            lambda t: t['failure']['cycle'][1].update(owner='d'),
            lambda t: t['failure'].update(t=0.1),
            lambda t: t['failure'].update(code='wait_timeout'),
            lambda t: t['frames'][1]['locks'].update(y='b'),
            lambda t: t['events'].pop(),
        ]:
            changed = deepcopy(tr)
            edit(changed)
            self.assertNotEqual(audit.assess(p, changed)['issues'][0]['code'], 'deadlock')

    def test_signal_resource_cycle_uses_unexecuted_writer(self):
        raw = schedule(
            a=[acquire('x'), wait('x'), free('x')],
            b=[acquire('x'), send('x', False), send('x'), free('x')],
        )
        _, tr, _ = self.execute(raw, 'deadlock')
        self.assertEqual(
            [(e['step'], e['op'], e['owner'], e['owner_step']) for e in tr['failure']['cycle']],
            [('a/2', 'wait', 'b', 'b/3'), ('b/1', 'acquire', 'a', 'a/1')],
        )
        self.assertEqual([e['since'] for e in tr['failure']['cycle']], [0.1, 0.0])
        _, blocked, _ = self.execute(raw, 'wait_timeout', block='x')
        self.assertIsNone(blocked['failure']['owner'])
        self.assertEqual(blocked['failure']['t'], 3.1)
        raw['tasks']['b']['steps'][2] = {'op': 'sample', 'signal': 'x'}
        raw['tasks']['b']['robot'] = 'arm'
        self.execute(raw, 'deadlock')

    def test_signal_ring_self_loop_and_exhausted_writer(self):
        raw = schedule(a=[wait('x'), send('y')], b=[wait('y'), send('x')])
        _, tr, _ = self.execute(raw, 'deadlock')
        self.assertEqual([e['owner_step'] for e in tr['failure']['cycle']], ['b/2', 'a/2'])
        _, tr, _ = self.execute(schedule(a=[wait('x'), send('x')]), 'deadlock')
        self.assertEqual(len(tr['failure']['cycle']), 1)
        for steps in [[send('x', False), wait('x')], [wait('x'), send('x', False)], [wait('x')]]:
            _, tr, _ = self.execute(schedule(a=steps), 'wait_timeout')
            self.assertIsNone(tr['failure']['owner'])

    def test_acyclic_chain_and_release_visibility(self):
        raw = schedule(
            a=[acquire('x'), wait('y'), free('x')],
            b=[acquire('x'), free('x')],
            c=[delay(0.2), send('y')],
        )
        raw['tasks']['c']['start'] = 0.35
        _, tr, _ = self.execute(raw)
        events = {e['step']: e['t'] for e in tr['events'] if e['kind'] == 'finish'}
        self.assertEqual(
            (events['c/2'], events['a/2'], events['a/3'], events['b/1']), (0.7, 0.8, 0.9, 1.0)
        )
        self.assertEqual(tr['frames'][9]['locks'], {})
        self.assertEqual(tr['coordination']['waits'][1]['owner_step'], 'c/2')
        # The signal was already high. A late wait completion cannot be justified by the producer.
        raw['signals']['y'] = True
        changed = deepcopy(tr)
        for f in changed['frames']:
            f['signals']['y'] = True
        self.assertEqual(
            audit.assess(model.normalize(raw), changed)['issues'][0]['code'], 'coordination'
        )

    def test_lexical_arbitration_and_same_tick_timeout(self):
        visit = [acquire('x'), free('x')]
        raw = schedule(**{'a-b': deepcopy(visit), 'a': deepcopy(visit)})
        p, tr, _ = self.execute(raw)
        self.assertEqual(tr['frames'][1]['locks']['x'], 'a')
        # Swap both event streams and all lock owners. Mutual exclusion alone would pass.
        swap = {'a': 'a-b', 'a-b': 'a'}
        for e in tr['events']:
            e['task'] = swap[e['task']]
            e['step'] = e['task'] + '/' + e['step'].split('/')[1]
        for f in tr['frames']:
            if 'x' in f['locks']:
                f['locks']['x'] = swap[f['locks']['x']]
        issue = audit.assess(p, tr)['issues'][0]
        self.assertEqual((issue['code'], issue['step'], issue['t']), ('coordination', 'a/1', 0.1))
        raw['tasks']['a-b']['steps'][0]['timeout'] = 0.1
        _, tr, _ = self.execute(raw, 'wait_timeout')
        issue = tr['failure']
        self.assertEqual((issue['waiter'], issue['owner_step'], issue['t']), ('a-b', 'a/1', 0.1))

    def test_queue_changes_owner_and_reaches_global_deadline(self):
        visit = [acquire('x'), free('x')]
        raw = schedule(a=visit, b=visit, c=visit)
        _, tr, _ = self.execute(raw)
        rows = [e for e in tr['coordination']['waits'] if e['waiter'] == 'c']
        self.assertEqual(
            [(r['owner'], r['start'], r['t']) for r in rows], [('a', 0.0, 0.2), ('b', 0.2, 0.4)]
        )
        raw['tasks']['b']['steps'] = [acquire('x'), delay(1), free('x')]
        raw['tasks']['c']['start'] = 0.1
        raw['timeout'] = 0.5
        p, tr, _ = self.execute(raw, 'deadline')
        issue = tr['failure']
        self.assertEqual(issue['waiting'], ['b/2', 'c/1'])
        (edge,) = issue['dependencies']
        self.assertEqual(
            (edge['step'], edge['owner_step'], edge['resource'], edge['t']),
            ('c/1', 'b/1', 'x', 0.5),
        )
        edge['owner'] = 'a'
        self.assertEqual(audit.assess(p, tr)['issues'][0]['code'], 'coordination')

    def test_unreleased_item_identifies_grip(self):
        raw = parallel()
        raw['tasks']['receive']['steps'].pop()
        p = model.normalize(raw)
        issue = audit.assess(p, engine.simulate(p))['issues'][0]
        self.assertEqual(
            (issue['code'], issue['step'], issue['owner'], issue['item']),
            ('unfinished', 'receive/8', 'receive', 'part'),
        )

    def test_payload_conflicts_and_release_frame(self):
        raw = parallel()
        a, b = raw['tasks']['feed'], raw['tasks']['receive']
        claim = {'op': 'grip', 'item': 'part'}
        drop = {'op': 'release', 'item': 'part'}
        raw['checks'] = [{'id': 'time', 'kind': 'duration', 'maximum': 30}]
        for first, second, code, t in [
            ([claim, drop], [claim], 'occupied', 0.05),
            ([claim, drop], [delay(0.05), claim], 'occupied', 0.1),
            ([claim, drop], [drop], 'release_empty', 0.05),
            ([claim, {'op': 'grip', 'item': 'tray'}], [delay(1)], 'occupied', 0.1),
        ]:
            a['steps'], b['steps'] = first, second
            p, tr, _ = self.execute(raw, code)
            issue = tr['failure']
            self.assertEqual(
                (issue['owner'], issue['owner_robot'], issue['owner_step'], issue['t']),
                ('feed', 'left', 'feed/1', t),
            )
            issue['owner_robot'] = 'right'
            self.assertEqual(audit.assess(p, tr)['issues'][0]['code'], 'coordination')
        a['steps'], b['steps'] = [delay(1)], [claim]
        self.execute(raw, 'grip_miss')

    def test_failed_run_keeps_reproducible_evidence_only(self):
        raw = schedule(a=[wait('x'), send('y')], b=[wait('y'), send('x')])
        src = project.encode(raw)
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / 'fault'
            project.run(raw, src, out, 'kinematic')
            result = project.audit_path(src, raw, out, 'kinematic')
            self.assertTrue(result['reproduced'])
            self.assertFalse(result['ok'])
            self.assertEqual(result['attempts'][0]['first_unmet']['code'], 'deadlock')
            self.assertFalse((out / 'project.zip').exists())

    def roundtrip(self, mode):
        raw = parallel()
        src = project.encode(raw)
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / 'dual'
            result = project.run(raw, src, out, mode)
            self.assertTrue(result['ok'], result['attempts'])
            audited = project.audit_path(src, raw, out / 'project.zip', mode)
            self.assertTrue(audited['reproduced'])
            self.assertEqual(audited['verdict']['metrics']['peak_held'], 2)
            if mode == 'mujoco':
                physical = load(out / 'pass-0/mujoco.json')
                self.assertTrue(physical['ok'])
                self.assertFalse(physical['contacts'])
                self.assertGreater(physical['held_items']['substeps'], 0)
                frame = physical['samples'][6]
                for robot, item in [('left', 'part'), ('right', 'tray')]:
                    self.assertTrue(audit.near(frame['robots'][robot]['tcp'], frame['items'][item]))

    def test_kinematic_archive(self):
        self.roundtrip('kinematic')

    @unittest.skipUnless(find_spec('mujoco'), '未安装 MuJoCo')
    def test_mujoco_archive(self):
        self.roundtrip('mujoco')
