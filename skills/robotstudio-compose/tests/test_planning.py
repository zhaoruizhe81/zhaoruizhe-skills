import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
from planning import load, validate, simulate
from actions import compile_actions, defaults
from capabilities import capabilities


class PlanGuards(unittest.TestCase):
    def test_ignored_fields_and_impossible_times(self):
        original = load(ROOT/'examples/dual.json')
        for path, value in [
            (('controllers','pick','entry'), 'IF'), (('layout','left','tcp'), 50),
            (('layout','picker','grid'), [2,1,1]), (('cases',0,'mm'), 1),
            (('cases',0,'deg'), 1), (('cases',0,'timeout_ms'), 1),
            (('frames','line','pose',2), -945), (('process','feed',0), 450),
            (('process','pick',0), 250), (('layout','right','asset'), 'arm'),
        ]:
            plan = copy.deepcopy(original)
            node = plan
            for key in path[:-1]:
                node = node[key]
            node[path[-1]] = value
            if path[-1] == 'grid':
                node['pitch'] = [640,450]
            with self.subTest(path=path), self.assertRaises(ValueError):
                validate(plan,ROOT/'examples')


class Orchestration(unittest.TestCase):
    def setUp(self):
        p=self.plan=load(ROOT/'examples/variant.json')
        p['tasks']={}
        for role,c in list(p['controllers'].items()):
            name=c.pop('name')
            del p['controllers'][role]
            p['controllers'][name]={'name':name}
            p['tasks'][role]=dict(c,controller=name,actions=defaults(role))

    def check(self):
        return validate(self.plan,ROOT/'examples')

    def test_waits_and_faults(self):
        p=self.check()
        for fault,signal in [('handoff','transfer'),('late-reset','SprayDone'),('vacuum-loss','Vacuum')]:
            r=simulate(p,fault=fault)
            with self.subTest(fault=fault):
                self.assertFalse(r['ok'])
                self.assertEqual(r['waiting'],signal)
                self.assertEqual(r['first_unmet']['piece'],'Panel_1')
                self.assertTrue(r['first_unmet']['step'])
        self.assertEqual(simulate(p,'SprayDone')['waiting_task'],'cell')
        self.plan['tasks']['spray']['actions'][0]['timeout_ms']=100
        with self.assertRaisesRegex(ValueError,'等待超时'):self.check()

    def test_mapping_and_reset(self):
        self.plan['tasks']['spray']['controller']='PickVC'
        with self.assertRaisesRegex(ValueError,'未绑定任务'):self.check()
        self.plan['tasks']['spray']['controller']='PaintVC'
        self.plan['tasks']['pick']['actions'].pop()
        with self.assertRaisesRegex(ValueError,'PickDone'):self.check()

    def test_custom_point_repeat_and_integral_floats(self):
        self.plan['points']={'rest':dict(frame='left',xyz=[0,0,1000])}
        acts=self.plan['tasks']['pick']['actions']
        acts.insert(1,dict(id='prepare',op='repeat',count=2.0,actions=[
            dict(id='toRest',op='joint',point='rest',speed=500.0),dict(id='wait',op='delay',ms=10.0)]))
        ir=compile_actions(self.check())
        self.assertEqual(ir['points']['pick']['j1'],[-4395,-1240,1350])
        self.assertEqual(ir['steps']['pick'][3],[1,'prepare.2.toRest'])
        self.assertIs(type(ir['tasks']['pick'][1][2]),int)
        self.assertIn('repeat',capabilities()['capabilities'])
        self.plan['cases'][1]['timeout_ms']=1
        with self.assertRaisesRegex(ValueError,'超时'):self.check()

    def test_incomplete_actions(self):
        acts=self.plan['tasks']['spray']['actions']
        del acts[1:7]
        with self.assertRaisesRegex(ValueError,'未完成'):self.check()
