import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
from actions import compile_actions, defaults
from compile_plan import digest, stage
from planning import load, read_plan, validate
import replan

EX = ROOT/'examples'


def raised_line(p):
    p['frames']['line']['pose'][2] += 50
    for name in ('infeed', 'outfeed'):
        p['layout'][name]['surface'] += 50
    for point in ('feed', 'paint', 'pick'):
        p['process'][point][2] += 50


def add_pause(p):
    controller = p['controllers']['pick']
    p['controllers'] = {'transport': {'name': controller.pop('name')}}
    task = dict(controller, controller='transport', actions=defaults('pick'))
    p['tasks'] = {'pick': task}
    task['actions'].insert(2, dict(id='pause', op='delay', ms=75))


class Dependencies(unittest.TestCase):
    def compare(self, change, name='dual'):
        path = EX/(name+'.json')
        before, raw = read_plan(path), load(path)
        change(raw)
        after = validate(raw, EX)
        return replan._changes(before, after, compile_actions(before), compile_actions(after))

    def test_base_and_tcp_each_invalidate_ik_with_equal_xyz(self):
        def base(p):
            p['frames']['pedestal'] = dict(parent='world', pose=[0, 0, 15, 0])
            p['layout']['picker']['frame'] = 'pedestal'

        def tcp(p):
            p['assets']['tool'][2] = p['layout']['grip']['tcp'] = 200

        for change, name in [(base, 'picker'), (tcp, 'grip')]:
            with self.subTest(name=name):
                diff = self.compare(change)
                self.assertEqual(diff['affected_roles'], ['pick'])
                self.assertEqual(diff['unchanged_roles'], ['spray'])
                ctrl = diff['controllers']['pick']
                self.assertEqual(ctrl['reasons'], ['layout.'+name])
                self.assertEqual(ctrl['after']['name'], 'PickVC')
                self.assertEqual(ctrl['module'], 'PalletCycle')
                self.assertFalse(ctrl['actions']['changed'])
                self.assertFalse(any(v['xyz_changed'] for v in ctrl['points'].values()))
                self.assertEqual(ctrl['ik']['review'], list(ctrl['points']))
                self.assertEqual(ctrl['ik']['status'], 'pending')
                spray = diff['controllers']['spray']
                self.assertEqual(spray['ik']['review'], [])
                self.assertEqual(spray['ik']['solve_on_build'], ['j1', 'j2', 'j3'])
                self.assertEqual(diff['cell']['linked_roles'], ['pick'])
                self.assertEqual(len(diff['wires']['recheck']), 3)
                self.assertEqual(len(diff['wires']['unchanged']), 6)

    def test_line_links_both_controllers_and_cell(self):
        diff = self.compare(raised_line)
        self.assertEqual(diff['affected_roles'], ['pick', 'spray'])
        self.assertEqual([v['path'] for v in diff['layout']['changed']], ['infeed', 'outfeed'])
        pick = diff['controllers']['pick']['points']
        self.assertEqual([key for key, v in pick.items() if v['xyz_changed']], ['j2'])
        self.assertEqual(pick['j2']['after_mm'], [-2150, 0, 1075])
        self.assertIn('Panel_1/move.2', pick['j2']['after_steps'])
        spray = diff['controllers']['spray']
        self.assertTrue(all(v['xyz_changed'] for v in spray['points'].values()))
        self.assertEqual(spray['module'], 'SprayCycle')
        self.assertEqual(len(diff['wires']['recheck']), 6)
        self.assertEqual(len(diff['cell']['actions']['changed']), 16)
        self.assertEqual(diff['cell']['review_surfaces'], ['infeed', 'outfeed'])
        self.assertEqual(diff['cell']['inputs']['changed'][0]['after'], [1950, 0, 1075])
        self.assertFalse(diff['cell']['panels']['changed'])

    def test_process_timing_rechecks_links_without_changing_motion(self):
        diff = self.compare(lambda p: p['process'].update(travel_ms=[2600, 3300]))
        self.assertEqual(diff['unchanged_roles'], ['pick', 'spray'])
        self.assertFalse(diff['wires']['changed'])
        self.assertEqual(len(diff['wires']['recheck']), 6)
        self.assertEqual(len(diff['cell']['actions']['changed']), 8)

    def test_controller_rename_changes_resolved_wires(self):
        diff = self.compare(lambda p: p['controllers']['spray'].update(name='CoatVC'))
        self.assertEqual(diff['unchanged_roles'], ['pick'])
        self.assertEqual(len(diff['controllers']['spray']['changed_wires']), 3)
        wires = diff['wires']['changed']
        self.assertEqual(wires[0]['before']['target'], 'PaintVC.diPart')
        self.assertEqual(wires[0]['after']['target'], 'CoatVC.diPart')
        self.assertFalse(diff['controllers']['spray']['ik']['review'])

    def test_expanded_steps_use_piece_and_id(self):
        diff = self.compare(add_pause, 'single')
        ctrl = diff['controllers']['pick']
        added = [v for v in ctrl['actions']['changed'] if v['kind'] == 'added']
        self.assertEqual([v['path'] for v in added], ['Panel_1/pause'])
        self.assertEqual(added[0]['after']['instruction'], ['delay', 75])
        self.assertFalse(ctrl['ik']['review'])
        self.assertNotIn('points', ctrl['reasons'])

    def test_optional_spray(self):
        def skip(p):
            p['process']['batches'][1].update(spray=False, color='#D3D3D3')

        diff = self.compare(skip, 'variant')
        rows = diff['controllers']['spray']['actions']['changed']
        self.assertTrue(rows)
        self.assertTrue(all(row['kind'] == 'removed' and row['path'].startswith('Panel_2/') for row in rows))
        self.assertFalse(diff['cell']['panels']['changed'][0]['after']['spray'])
        self.assertFalse(diff['controllers']['pick']['actions']['changed'])


@unittest.skipUnless(os.getenv('RSQ_TEST_NATIVE'), '需要三份已存原生包')
class ReplanPackages(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root/'new'
        self.revised = self.root/'revised.json'

    def source(self, name):
        path = EX/(name+'.json')
        package = Path(os.environ['RSQ_TEST_NATIVE'])/name/(load(path)['name']+'.rspag')
        return path, package

    def save(self, p):
        self.revised.write_text(json.dumps(p, sort_keys=True), encoding='utf-8')

    def test_binding_precedes_revised_and_noop(self):
        plan, candidate = self.source('single')
        self.save(load(plan))
        self.assertNotEqual(digest(plan), digest(self.revised))
        with patch.object(replan.compile_plan, 'stage') as generate:
            for same in (plan, self.revised):
                r = replan.replan(plan, candidate, same, self.out)
                self.assertTrue(r['ok'])
                self.assertEqual(r['status'], 'unchanged')
                self.assertFalse(r['fields']['changed'])
                self.assertFalse(self.out.exists())
            for src, pkg in ((self.revised, candidate), (plan, self.source('dual')[1])):
                r = replan.replan(src, pkg, self.root/'absent.json', self.out)
                self.assertFalse(r['ok'] or r['delivered'])
                self.assertEqual(r['status'], 'blocked')
                self.assertTrue(r['blockers'])
                self.assertFalse(self.out.exists())
            generate.assert_not_called()

    def test_real_preview_and_tray_stage(self):
        plan, candidate = self.source('dual')
        revised = load(plan)
        revised['layout']['left']['pose'][0] += 25
        self.save(revised)
        sources = dict(plan=digest(plan), candidate=digest(candidate), revised=digest(self.revised))
        preview = replan.replan(plan, candidate, self.revised)
        self.assertEqual(list(self.root.iterdir()), [self.revised])
        self.assertEqual(preview['status'], 'preview')
        self.assertEqual(preview['fields']['changed'], [dict(path='layout.left.pose[0]', kind='changed', before=-4395, after=-4370)])
        report = replan.replan(plan, candidate, self.revised, self.out)
        self.assertEqual(load(self.out/'replan.json'), report)
        self.assertTrue(report['ok'])
        self.assertEqual(report['status'], 'staged')
        self.assertFalse(report['delivered'])
        self.assertTrue(report['pending'])
        self.assertEqual(report['sha256'], sources)
        self.assertEqual(report['controllers'], preview['controllers'])
        self.assertEqual(report['unchanged_roles'], ['spray'])
        targets = report['controllers']['pick']['points']
        self.assertEqual([k for k, row in targets.items() if row['xyz_changed']], ['j3', 'j4', 'j5', 'j6', 'j7', 'j8'])
        first = self.out/'first'
        self.assertEqual(load(first/'stage.json')['run'], report['stage']['run'])
        self.assertEqual(report['stage']['mode'], 'first')
        self.assertEqual(report['stage']['package'], '')
        self.assertFalse((first/'candidate.rspag').exists())
        self.assertEqual(digest(first/'plan.json'), sources['revised'])
        self.assertEqual(load(first/'actions.json')['points']['pick']['j4'], [-4690, -1240, 600])
        self.assertEqual(report['stage']['sha256']['Recipe.cs'], digest(first/'Recipe.cs'))
        self.assertEqual(digest(plan), sources['plan'])
        self.assertEqual(digest(candidate), sources['candidate'])
        with self.assertRaises(FileExistsError):
            replan.replan(plan, candidate, self.revised, self.out)

    def test_controller_removed_and_explicit_task_stage(self):
        plan, candidate = self.source('variant')
        p = load(EX/'single.json')
        add_pause(p)
        self.save(p)
        report = replan.replan(plan, candidate, self.revised, self.out)
        self.assertEqual(report['status'], 'staged')
        self.assertEqual(report['controllers']['spray']['ik']['status'], 'removed')
        self.assertEqual(report['controllers']['spray']['ik']['solve_on_build'], [])
        self.assertEqual([row['kind'] for row in report['wires']['changed']], ['removed']*3)
        self.assertIn('tasks', [v['path'] for v in report['fields']['changed']])
        actions = load(self.out/'first/actions.json')
        self.assertEqual(set(actions['tasks']), {'cell', 'pick'})
        self.assertIn(['delay', 75], actions['tasks']['pick'])

    def test_invalid_revised_and_corrupt_stage_leave_no_output(self):
        plan, candidate = self.source('single')
        self.save({})
        with self.assertRaises(ValueError):
            replan.replan(plan, candidate, self.revised, self.out)
        self.assertFalse(self.out.exists())
        p = load(plan)
        p['layout']['grip']['tcp'] = p['assets']['tool'][2] = 200
        self.save(p)

        def corrupt(path, data, dest):
            meta = stage(path, data, dest)
            (dest/'actions.json').write_text('{}', encoding='utf-8')
            return meta

        with patch.object(replan.compile_plan, 'stage', side_effect=corrupt), self.assertRaisesRegex(ValueError, '动作'):
            replan.replan(plan, candidate, self.revised, self.out)
        self.assertEqual(list(self.root.iterdir()), [self.revised])

    def test_package_changes_during_stage(self):
        plan, original = self.source('single')
        candidate = self.root/'copy.rspag'
        candidate.write_bytes(original.read_bytes())
        p = load(plan)
        p['layout']['picker']['pose'][3] = 10
        self.save(p)

        def replace(path, data, dest):
            meta = stage(path, data, dest)
            candidate.write_bytes(b'replaced')
            return meta

        with patch.object(replan.compile_plan, 'stage', side_effect=replace), self.assertRaisesRegex(ValueError, 'candidate'):
            replan.replan(plan, candidate, self.revised, self.out)
        self.assertFalse(self.out.exists())
