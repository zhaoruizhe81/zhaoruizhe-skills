"""Agent contracts and integration tests for arbitrary v2 robot plans."""

import hashlib
import json
import math
import shutil
import subprocess
import sys
import unittest
import zipfile
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from planning import load
from robotics import audit, catalog, engine, geometry, model, project

ROOT = Path(__file__).resolve().parents[1]


def example(name):
    return load(ROOT / 'examples' / 'platform' / f'{name}.json')


def simple():
    return dict(
        version=2,
        title='任意名称',
        dt=0.1,
        timeout=5,
        scene=dict(size=[4, 4]),
        robots=dict(R=dict(kind='gantry', pose=[2, 2, 0])),
        signals=dict(go=False),
        tasks=dict(
            producer=dict(steps=[dict(op='set', signal='go', value=True)]),
            consumer=dict(
                robot='R',
                steps=[
                    dict(op='wait', signal='go', value=True, timeout=1),
                    dict(op='sample', distance=2.5),
                ],
            ),
        ),
        checks=[dict(id='checked', kind='signal', signal='go', value=True)],
    )


class Platform(unittest.TestCase):
    def test_discovery_and_expansion(self):
        from jsonschema import Draft202012Validator

        Draft202012Validator.check_schema(catalog.discover(full=True)['schema'])
        self.assertNotIn('navigate', catalog.discover(kind='arm')['actions'])
        self.assertIn('via', catalog.discover('arc')['actions']['arc']['parameters']['required'])
        with self.assertRaises(ValueError):
            catalog.register('arc', '重复', {})
        raw = simple()
        raw['tasks']['consumer']['steps'] += [
            dict(op='repeat', count=3, steps=[dict(op='delay', seconds=0.2)])
        ]
        p = model.normalize(raw)
        self.assertEqual(len(p['tasks']['consumer']['steps']), 5)
        tr = engine.simulate(p)
        self.assertEqual(tr['frames'][-1]['t'], 0.9)
        self.assertAlmostEqual(tr['samples'][0]['depth'], 2)
        self.assertTrue(audit.assess(p, tr)['ok'])

    def test_reject_plan_mistakes(self):
        for key, val in [
            ('frames', {'A': dict(parent='A', pose=[0] * 4)}),
            ('version', 3),
            ('seed', True),
            ('policy', 1),
            ('signals', {}),
            ('strategies', [{'checks': []}]),
            ('strategies', [dict(starts={'missing': 0})]),
            ('checks', []),
        ]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                model.normalize(dict(simple(), **{key: val}))
        for row in [
            dict(op='set', signal='go', value=True),
            dict(op='navigate', goal=[0, 0, 0]),
            dict(op='grip', item='no'),
            dict(op='free', resource='no'),
            dict(op='magic'),
        ]:
            raw = simple()
            raw['tasks']['consumer']['steps'].append(row)
            with self.subTest(row=row), self.assertRaises(ValueError):
                model.normalize(raw)

    def test_frame_rotation_and_kinematics(self):
        raw = example('transfer')
        raw['frames']['B'] = dict(parent='nest', pose=[1, 0, 0.1, math.pi / 2])
        p = model.normalize(raw)
        self.assertTrue(audit.near(p['frames']['B'], [3, 3, 0.1, math.pi]))
        r = p['robots']['left']
        q = geometry.joints(r, r['pose'], [2.4, 1.5, 0.5])
        self.assertTrue(audit.near(geometry.forward(r, r['pose'], q), [2.4, 1.5, 0.5]))
        for pt in [[2, 2, 0.5], [5, 1, 0.5], [2.4, 1.5, 10]]:
            with self.assertRaises(ValueError):
                geometry.joints(r, r['pose'], pt)

    def test_same_frame_signals_and_reordering(self):
        raw = simple()
        tr = engine.simulate(model.normalize(raw))
        raw['tasks'] = dict(reversed(list(raw['tasks'].items())))
        self.assertEqual(tr, engine.simulate(model.normalize(raw)))
        self.assertEqual(
            next(e['t'] for e in tr['events'] if e['op'] == 'wait' and e['kind'] == 'finish'), 0.2
        )
        self.assertEqual(engine.simulate(model.normalize(raw), 'go')['failure']['code'], 'wait_timeout')

    def test_contention_and_deadlock(self):
        raw = simple()
        raw['resources'] = ['lake', 'dock']

        def visit(a, b):
            return dict(
                steps=[
                    dict(op='acquire', resource=a, timeout=0.7),
                    dict(op='acquire', resource=b, timeout=0.3),
                    dict(op='free', resource=b),
                    dict(op='free', resource=a),
                ]
            )

        raw['tasks'] = {'z': visit('dock', 'lake'), 'a': visit('lake', 'dock')}
        raw['checks'] = [dict(id='all', kind='count', op='acquire', exact=4)]
        issue = engine.simulate(model.normalize(raw))['failure']
        self.assertEqual((issue['target'], issue['owner']), ('dock', 'z'))
        raw['tasks']['z'] = visit('lake', 'dock')
        p = model.normalize(raw)
        tr = engine.simulate(p)
        self.assertEqual(tr['frames'][1]['locks'], {'lake': 'a'})
        self.assertTrue(audit.assess(p, tr)['ok'])

    def test_short_excursion_collision(self):
        raw = simple()
        raw['scene']['objects'] = {
            'box': dict(
                kind='box',
                pose=[1, 2, 0.3, 0.4],
                size=[0.1, 0.3, 0.4],
                motion=[[0, 1, 2], [0.01, 2, 2], [0.04, 1, 2]],
            )
        }
        p = model.normalize(raw)
        t = engine.simulate(p)
        self.assertEqual(t['failure']['code'], 'collision')
        self.assertEqual(t['failure']['t'], 0.1)

    def test_raw_evidence_detects_edited_frames(self):
        p = model.normalize(example('transfer'))
        trace = engine.simulate(p)
        self.assertTrue(audit.assess(p, trace)['ok'])
        for edit in [
            lambda t: t['frames'].pop(10),
            lambda t: t['events'].pop(),
            lambda t: t['frames'][4].update(t=0.001),
            lambda t: t['frames'][12]['robots']['left']['q'].__setitem__(0, 0.1),
            lambda t: t['frames'][45]['items']['part'].__setitem__(2, -1),
            lambda t: t['frames'][40]['locks'].clear(),
            lambda t: t['frames'][1]['signals'].update(loaded=True),
        ]:
            mutated = deepcopy(trace)
            edit(mutated)
            self.assertFalse(audit.assess(p, mutated)['ok'])

    @unittest.skipUnless(find_spec('numpy'), '激光和剂量复算需要 NumPy')
    def test_interior_processing(self):
        p = model.normalize(example('interior'))
        t = engine.simulate(p)
        v = audit.assess(p, t)
        self.assertTrue(v['ok'], v['issues'])
        self.assertAlmostEqual(v['surfaces']['coat/4']['area'], 6.966, places=5)
        self.assertGreater(t['navigation'][0]['metrics']['scan_stops'], 0)
        altered = deepcopy(t)
        altered['navigation'][0]['scans'][-1]['pose'][0] += 1.0
        self.assertFalse(audit.assess(p, altered)['ok'])
        altered = deepcopy(t)
        altered['navigation'][0]['map']['data'] = [-1] * len(altered['navigation'][0]['map']['data'])
        self.assertFalse(audit.assess(p, altered)['ok'])
        altered['navigation'][0]['scans'].pop(1)
        self.assertFalse(audit.assess(p, altered)['ok'])
        altered = deepcopy(t)
        next(f['robots']['carrier'] for f in altered['frames'] if f['robots']['carrier']['tool'])[
            'axis'
        ] = [0, 0, 1]
        self.assertFalse(audit.assess(p, altered)['ok'])
        for f in t['frames']:
            f['robots']['carrier']['tool'] = False
        self.assertFalse(audit.assess(p, t)['ok'])

    def test_sensor_out_of_range(self):
        raw = simple()
        raw['robots']['R']['sensors'] = {'range': 0.2}
        raw['signals']['near'] = False
        raw['tasks']['consumer']['steps'][1].update(signal='near', distance=0.5)
        raw['tasks']['consumer']['steps'].append(dict(op='wait', signal='near', value=True, timeout=0.2))
        t = engine.simulate(model.normalize(raw))
        self.assertFalse(t['samples'][0]['hit'])
        self.assertFalse(t['samples'][0]['switch'])
        self.assertEqual(t['failure']['code'], 'wait_timeout')

    def test_colliding_tools_and_arms(self):
        p = simple()
        p['robots'] = {
            k: dict(kind='gantry', pose=[x, 2, 0], tcp=[x, 2, 1], reach=3)
            for k, x in [('a', 1), ('b', 3)]
        }
        p['tasks'] = {
            k: dict(robot=k, steps=[dict(op='move', to=[x, 2, 1], speed=20)])
            for k, x in [('a', 3), ('b', 1)]
        }
        self.assertEqual(engine.simulate(model.normalize(p))['failure']['objects'][-1], 'tcp-tcp')
        p['robots'] = dict(r=dict(kind='arm', pose=[2, 2, 0], tcp=[2.6, 2, 1], links=[1, 0.5]))
        p['tasks'] = dict(a=dict(robot='r', steps=[dict(op='move', to=[1.4, 2, 1], speed=15)]))
        self.assertEqual(engine.simulate(model.normalize(p))['failure']['code'], 'infeasible')
        p['robots']['r']['tcp'] = [3.5, 2, 1]
        p['scene']['objects'] = dict(post=dict(kind='box', pose=[2.5, 2, 0.55, 0], size=[0.1, 0.1, 0.2]))
        self.assertEqual(engine.simulate(model.normalize(p))['failure']['objects'][-1], 'link')

    def test_coarse_arc_still_checks_obstacles(self):
        p = simple()
        p.update(dt=1, timeout=100)
        p['robots']['R']['tcp'] = [3, 2, 1]
        p['tasks']['consumer']['steps'] = [dict(op='arc', via=[2, 3, 1], to=[1, 2, 1], speed=1.6)]
        p['scene']['objects'] = dict(
            post=dict(kind='box', pose=[2.707, 2.707, 1, 0], size=[0.1, 0.1, 0.2])
        )
        self.assertEqual(engine.simulate(model.normalize(p))['failure']['objects'], ['R', 'post', 'tcp'])

    def test_reject_old_arc_chords_and_reversal(self):
        cmd = dict(op='arc', via=[2, 3, 1], to=[1, 2, 1], speed=1.6)
        points = [[2 + math.cos(i * math.pi / 50), 2 + math.sin(i * math.pi / 50), 1] for i in range(51)]
        audit.check_curve(points, cmd, self.assertTrue, 1)
        with self.assertRaisesRegex(AssertionError, '弓高'):
            audit.check_curve(points[::25], cmd, self.assertTrue, 1)
        with self.assertRaisesRegex(AssertionError, '反向'):
            audit.check_curve(points[:15] + points[13:], cmd, self.assertTrue, 1)
        with self.assertRaisesRegex(AssertionError, '速度'):
            audit.check_curve(points, cmd, self.assertTrue, 0.01)

    def test_occluded_tool(self):
        p = simple()
        p['scene']['objects'] = dict(guard=dict(kind='box', pose=[2.45, 2, 0.7, 0], size=[0.6, 1, 0.05]))
        p['surfaces'] = dict(
            floor=dict(origin=[2.3, 1.85, 0.5], u=[1, 0, 0], v=[0, 1, 0], size=[0.3, 0.3])
        )
        p['tasks']['consumer']['steps'] = [
            dict(op='scan', surface='floor', gap=0.4, width=0.25, speed=1)
        ]
        p['robots']['R']['tcp'] = [2, 2, 0.9]
        p = model.normalize(p)
        issue = audit.assess(p, engine.simulate(p))['issues'][0]
        self.assertEqual((issue['code'], issue['object']), ('occlusion', 'guard'))


class Bundle(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / 'evidence'

    @unittest.skipUnless(find_spec('numpy'), '导航需要 NumPy')
    def test_retry_with_frozen_goal(self):
        raw = example('crossing')
        src = project.encode(raw)
        v = project.run(raw, src, self.out, 'kinematic', retry=True)
        self.assertEqual([r['ok'] for r in v['attempts']], [False, True])
        self.assertEqual(v['attempts'][0]['first_unmet']['code'], 'collision')
        old = load(self.out / 'pass-0/resolved.json')
        new = load(self.out / 'pass-1/resolved.json')
        self.assertEqual(old['checks'], new['checks'])
        self.assertEqual(new['tasks']['north']['start'], 2)
        self.assertTrue(project.validate_bundle(src, raw, self.out)['ok'])
        with self.assertRaises(FileExistsError):
            project.run(raw, src, self.out, 'kinematic')

    def test_fail_closed(self):
        raw = simple()
        raw['checks'][0]['value'] = False
        src = project.encode(raw)
        v = project.run(raw, src, self.out, 'kinematic')
        self.assertFalse(v['ok'])
        self.assertTrue(v['reproduced'])
        self.assertFalse((self.out / 'project.zip').exists())

    def test_export_failure_never_publishes(self):
        raw = simple()
        with patch.object(project, 'pack', side_effect=OSError('disk full')), self.assertRaises(OSError):
            project.run(raw, project.encode(raw), self.out, 'kinematic')
        self.assertEqual(load(self.out / 'run.json')['status'], 'error')
        self.assertFalse((self.out / 'project.zip').exists())

    def test_round_trip_archive(self):
        raw = simple()
        src = project.encode(raw)
        result = project.run(raw, src, self.out, 'kinematic')
        archive = Path(result['package'])
        self.assertTrue(project.audit_path(src, raw, archive)['ok'])
        with zipfile.ZipFile(archive, 'a') as z:
            z.writestr('../extra.json', '{}')
        with self.assertRaisesRegex(ValueError, '未知路径'):
            project.audit_path(src, raw, archive)

    @unittest.skipUnless(
        all(find_spec(s) for s in ('PIL', 'numpy', 'docx'))
        and shutil.which('ffmpeg')
        and shutil.which('ffprobe'),
        '媒体导出依赖未齐',
    )
    def test_edited_movie_and_report(self):
        from robotics.draw import Text

        try:
            Text()
        except ValueError as exc:
            self.skipTest(str(exc))
        raw = simple()
        src = project.encode(raw)
        project.run(raw, src, self.out, 'kinematic', media=True)
        movie = self.out / 'run.mp4'
        backup = movie.read_bytes()
        m = load(self.out / 'run.json')
        frames = str(m['media']['frames'])
        subprocess.run(
            [
                'ffmpeg',
                '-y',
                '-loglevel',
                'error',
                '-f',
                'lavfi',
                '-i',
                'color=s=1440x810:r=12',
                '-frames:v',
                frames,
                '-c:v',
                'libx264',
                str(movie),
            ],
            check=True,
        )
        m['files']['run.mp4'] = project.file_digest(movie)
        with self.assertRaisesRegex(ValueError, '视频第'):
            project.validate_bundle(src, raw, self.out, candidate=m)
        movie.write_bytes(backup)
        from docx import Document

        file = self.out / 'report.docx'
        doc = Document(file)
        doc.add_paragraph('伪造结果')
        doc.save(file)
        m['files'] = project.contents(self.out)
        with self.assertRaisesRegex(ValueError, '报告正文'):
            project.validate_bundle(src, raw, self.out, candidate=m)

    def test_changed_after_run_and_relabelled(self):
        raw = simple()
        src = project.encode(raw)
        project.run(raw, src, self.out, 'kinematic')
        k = 'pass-0/trace.json'
        t = load(self.out / k)
        t['frames'][1]['robots']['R']['axis'] = [1, 0, 0]
        (self.out / k).write_bytes(project.encode(t))
        with self.assertRaisesRegex(ValueError, '清单'):
            project.validate_bundle(src, raw, self.out)
        manifest = load(self.out / 'run.json')
        manifest['files'][k] = hashlib.sha256(project.encode(t)).hexdigest()
        (self.out / 'run.json').write_bytes(project.encode(manifest))
        with self.assertRaisesRegex(ValueError, '复放不符'):
            project.validate_bundle(src, raw, self.out)

    def test_public_cli(self):
        for args, code in [
            (['discover', 'sample'], 0),
            (['compile', 'examples/platform/transfer.json', '--out', str(self.out)], 0),
            (['simulate', 'examples/platform/transfer.json', '--block', 'loaded'], 1),
            (['run', 'examples/single.json', '--out', str(self.out), '--backend', 'kinematic'], 2),
        ]:
            cp = subprocess.run(
                [sys.executable, '-B', 'scripts/rsq.py', *args], cwd=ROOT, capture_output=True
            )
            self.assertEqual(cp.returncode, code, cp.stderr)
            self.assertEqual(json.loads(cp.stderr if code == 2 else cp.stdout)['ok'], code == 0)
