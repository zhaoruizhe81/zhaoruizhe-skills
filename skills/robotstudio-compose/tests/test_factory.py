import copy
import json
import math
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))

import checks
from actions import compile_actions
from cell_watch import inventory
from planning import load, read_plan, simulate, validate
from robotics import abb_sweep, factory
from robotics.factory_dispatch import audit_dispatch, forecast
from robotics.workcell import load_cell

PLAN=ROOT/'examples/factory/dispatch.json'


class FactoryPlan(unittest.TestCase):
    def test_projection(self):
        cell=load_cell(PLAN)
        p,ir=cell.prepared
        self.assertEqual(len(inventory(p)['objects']),27)
        self.assertEqual(len(p['io']),22)
        self.assertEqual(ir['tasks']['spray'][1],['joint','j1',80])
        graph=cell.document['graph']
        task=graph['tasks']['task/cell']['actions'][0]
        self.assertEqual(task['source'],'/process/dispatch/orders/0')
        self.assertEqual(task['args']['travel'],.018)
        self.assertEqual(graph['checks']['check/watch']['metadata']['scope'],'interpolated')
        for field in ('inputs','outputs'):
            side='readers' if field=='inputs' else 'writers'
            self.assertEqual(len(task['refs'][field]),4)
            for key in task['refs'][field]:
                self.assertIn(task['id'],graph['signals'][key][side])

    def test_orders_wiring_and_sweep_required(self):
        for edit in (lambda p:p['process']['dispatch']['orders'].pop(),
                     lambda p:p['process']['dispatch']['orders'][1].update(due_ms=1),
                     lambda p:p['process']['dispatch']['orders'][0].update(due_ms=100),
                     lambda p:p['process']['dispatch'].update(timeout_ms=1000),
                     lambda p:p['process']['dispatch']['shuttle'].update(object='tray'),
                     lambda p:p['layout']['indexer']['pose'].__setitem__(3,90),
                     lambda p:p['watch'].pop('full_cell'),lambda p:p['watch'].pop('continuous'),
                     lambda p:p['io'].pop(),lambda p:p['io'][-1].reverse(),
                     lambda p:p['tasks']['pick'].update(entry='DoPickRequest')):
            raw=load(PLAN)
            edit(raw)
            with self.subTest(edit=edit),self.assertRaises(ValueError):
                validate(raw,PLAN.parent)

    def test_queue_responds_to_arrival_and_priority(self):
        p=read_plan(PLAN)
        spec=p['process']['dispatch']
        order=spec['orders'][0]
        def serve(pick,spray):
            rows=forecast(spec,order,dict(Pick=pick,Spray=spray))['grants']
            self.assertTrue(all(y['grant_ms']-x['release_ms']>=150 for x,y in zip(rows,rows[1:])))
            return [r['role'] for r in rows]
        self.assertEqual(serve(6000,0),['Pick','Spray','Pick','Spray'])
        self.assertEqual(serve(6001,0),['Spray','Pick','Spray','Pick'])
        self.assertEqual(serve(11000,0),['Spray','Spray','Pick','Pick'])
        order['priority']='spray'
        self.assertEqual(serve(0,0)[0],'Spray')
        self.assertEqual(simulate(p)['schedule'][0]['grants'][0]['role'],'Spray')

    def test_prepare_and_recompute(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)/'work'
            result=factory.run(PLAN,root)
            self.assertEqual(result['status'],'staged')
            self.assertFalse(result['delivered'])
            self.assertEqual(len(result['blocked']),8)
            self.assertEqual(result['blocked']['PickGrant']['ms'],30001)
            self.assertEqual([g['role'] for g in result['orders'][1]['grants']],['Spray','Pick','Pick'])
            self.assertTrue(factory.audit(PLAN,root)['replayed'])
            with self.assertRaises(FileExistsError):
                factory.run(PLAN,root)
            path=root/'schedule.json'
            original=path.read_bytes()
            result['orders'][1]['grants'].reverse()
            path.write_text(json.dumps(result),encoding='utf8')
            self.assertFalse(factory.audit(PLAN,root)['ok'])
            path.write_bytes(original)
            (root/'first/CellProcess.cs').write_bytes(b'')
            self.assertFalse(factory.audit(PLAN,root)['ok'])

    def test_impossible_due_keeps_failed_schedule(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)/'work'
            plan=Path(tmp)/'due.json'
            data=load(PLAN)
            data['process']['dispatch']['orders'][0]['due_ms']=100
            plan.write_text(json.dumps(data),encoding='utf8')
            result=factory.run(plan,root)
            self.assertFalse(result['ok'])
            self.assertEqual(result['first_unmet']['window'],'due')
            self.assertFalse((root/'first').exists())
            self.assertEqual(factory.audit(plan,root),dict(result,replayed=True))


class Geometry(unittest.TestCase):
    def test_box_interval_and_grazing(self):
        p=read_plan(PLAN)
        def box(key,x,y,travel):
            dims=p['assets'][p['layout'][key]['asset']]
            origin=[x-dims[0]/2,y-dims[1]/2,0]
            aabb=[origin,[v+s for v,s in zip(origin,dims)]]
            samples=[[origin[0]+dx,*origin[1:],1,0,0,0] for dx in (0,travel)]
            return abb_sweep.Body(p,key,{key:[x,y,dims[2],0]},samples,aabb,2)
        a=box('indexer',0,0,18)
        for y in (0,63):
            self.assertEqual(abb_sweep.slab(a,box('guard',9,y,0),0),[1/3,2/3])
        self.assertIsNone(abb_sweep.slab(a,box('guard',9,63.1,0),0))
        self.assertIsNone(abb_sweep.slab(a,box('guard',9,0,18),0))
        fixed,plate=box('indexer',0,0,0),box('guard',3,0,0)
        self.assertEqual(abb_sweep.slab(fixed,plate,0),[0,1])
        with self.assertRaisesRegex(ValueError,'箱体间距不符'):
            abb_sweep._box_gaps(fixed,plate,[1,1],['indexer','guard'])

    def test_rotating_body_and_short_arc(self):
        c=math.sqrt(.5)
        q=[0,0,0,1,0,0,0]
        r=[0,0,0,-c,0,0,-c]
        self.assertLess(math.dist(abb_sweep.spin(q,r),(0,0,math.pi/2)),1e-14)
        body=abb_sweep.Body({},'rotor',{},[q,r],[[-1,-1,-1],[1,1,1]],2)
        self.assertGreaterEqual(abb_sweep.corners(None,body,0),math.hypot(1,1)*math.pi/2)
        self.assertEqual(abb_sweep.relative(body,body,0),0)
        with self.assertRaises(ValueError):
            abb_sweep.spin(q,[0,0,0,0,1,0,0])

    def test_distance_runs(self):
        valid=[[0,1],[2,-1],[3,5]]
        self.assertEqual(abb_sweep._clearance(valid,[[2,3]],4,'test'),[1,1,-1,5])
        for records in ([],[[1,2]],[[0,50001]],[[0,True]],[[0,2],[1,2]],[[0,2],[5,1]],valid):
            with self.assertRaises(ValueError):
                abb_sweep._clearance(records,[],4,'test')


@unittest.skipUnless(os.getenv('RSQ_TEST_FACTORY'),'需要 ManifoldLine 双轮原生证据')
class NativeFactory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=Path(os.environ['RSQ_TEST_FACTORY'])
        cls.p=read_plan(PLAN)
        cls.path=cls.root/'first/first.json'
        cls.data=load(cls.path)
        cls.meta=checks.verify(PLAN,cls.p,cls.root/'ManifoldLine.rspag')

    def test_same_package_two_sessions(self):
        result=factory.audit(PLAN,self.root)
        self.assertTrue(result['ok'],result.get('first_unmet'))
        self.assertFalse(result['delivered'])
        self.assertNotEqual(result['first']['session']['pid'],result['reopened']['session']['pid'])
        for mode in ('first','reopened'):
            row=result[mode]
            self.assertEqual(len(row['files']),5)
            self.assertIn('actual RobotWare path between samples',row['pending'])
            cell=row['watch']['full_cell']
            self.assertTrue(cell['continuous'])
            self.assertEqual(cell['pairs'],351)
            sweep=cell['sweep']
            self.assertEqual(sweep['unresolved']+sweep['collisions'],0)
            self.assertEqual(sweep['pair_intervals'],351*(cell['samples']-1))
            self.assertEqual(sum(sweep['methods'].values())+sum(sweep['exclusions'].values()),sweep['pair_intervals'])
            self.assertIn('corners',sweep['methods'])
            dispatch=row['dispatch']
            self.assertGreater(dispatch['concurrent_motion_ms'],0)
            self.assertEqual((dispatch['preemptions'],dispatch['pulses']),(2,7))
            self.assertEqual([[g['role'] for g in order['grants']] for order in dispatch['orders']],
                             [['Pick','Spray','Pick','Spray'],['Spray','Pick','Pick']])
            self.assertTrue(all(o['slack_ms']>=0 for o in dispatch['orders']))
        left,right=(result[mode]['watch']['full_cell']['sweep']['initial_aabb_mm']
                    for mode in ('first','reopened'))
        self.assertEqual(set(left),set(inventory(self.p)['objects']))
        self.assertTrue(all(math.dist(a,b)<.001 for key in left for a,b in zip(left[key],right[key])))

    def test_rapid_backup_and_clock(self):
        actual=checks.from_package(self.p,self.root/'ManifoldLine.rspag',compile_actions(self.p))
        self.assertEqual(actual['tasks'],compile_actions(self.p)['tasks'])
        self.assertEqual(len(self.meta['pointer_sources']['PrimePaintVC/T_ROB1']['flow_lines']),3)
        self.assertEqual(len(self.meta['pointer_sources']['PrimePickVC/T_ROB1']['flow_lines']),4)

    def test_feedback_faults(self):
        for edit in (lambda p:p['orders'][0].update(priority='spray'),
                     lambda p:p['orders'][1].update(due_ms=65500),
                     lambda p:p.update(quantum_ms=850),lambda p:p.update(join_ms=2500)):
            p=copy.deepcopy(self.p)
            edit(p['process']['dispatch'])
            with self.assertRaises(ValueError):
                audit_dispatch(p,self.data,self.meta)
        meta=copy.deepcopy(self.meta)
        meta['pointer_sources']['PrimePaintVC/T_ROB1']['flow_lines'][0]+=1
        with self.assertRaisesRegex(ValueError,'WaitTime'):
            audit_dispatch(self.p,self.data,meta)
        data=copy.deepcopy(self.data)
        data['watch']['cell']['sweep']['signals']['SprayFlow'][3]=1
        with self.assertRaisesRegex(ValueError,'边沿'):
            audit_dispatch(self.p,data,self.meta)

    def test_missing_or_frozen_geometry(self):
        from cell_watch import audit
        stationary=self.data['watch']['cell']['pairs'].index(['guard','infeed'])
        for edit in (lambda s:s['poses'].pop('picker/LinkD2'),
                     lambda s:s['poses']['picker/LinkD2'][0].__setitem__(1,50),
                     lambda s:s['gaps_um'].pop(),
                     lambda s:s['gaps_um'][stationary].append([1,14000]),
                     lambda s:s['poses']['indexer'].__setitem__(1,'='),
                     lambda s:s['initial_aabb_mm']['guard'][1].__setitem__(1,-430),
                     lambda s:s['initial_aabb_mm']['Panel_1'][1].__setitem__(0,2100),
                     lambda s:s['initial_aabb_mm']['infeed'][0].__setitem__(1,-100),
                     lambda s:s.update(signals=[]),
                     lambda s:s['signals']['PickGrant'].__setitem__(-1,1),
                     lambda s:s['poses']['sprayer/Link4'][0].__setitem__(1,0)):
            data=copy.deepcopy(self.data)
            edit(data['watch']['cell']['sweep'])
            with self.assertRaisesRegex(ValueError,'continuous'):
                audit(self.p,data,self.meta['cell_inventory'])


@unittest.skipUnless(os.getenv('RSQ_TEST_FACTORY_COLLISION'),'需要原生拨片穿越挡板记录')
class Intertick(unittest.TestCase):
    def test_only_between_observations(self):
        root=Path(os.environ['RSQ_TEST_FACTORY_COLLISION'])
        plan=root/'plan.json'
        self.assertEqual(plan.read_bytes(),PLAN.read_bytes().replace(b'[2140,',b'[2109,'))
        data=load(root/'first/first.json')
        cell=data['watch']['cell']
        pair=['guard','indexer']
        self.assertEqual(cell['hits'][cell['pairs'].index(pair)],0)
        result=factory.audit(plan,root)
        self.assertFalse(result['ok'])
        self.assertIn('session',result['first'])
        sweep=result['first']['watch']['full_cell']['sweep']
        self.assertEqual(result['first_unmet']['kind'],'collision')
        self.assertEqual(len(sweep['problem_spans']),2)
        self.assertEqual(sweep['collisions'],2)
        self.assertEqual(sweep['unresolved'],0)
        for hit in sweep['problems']:
            self.assertEqual(hit['pair'],pair)
            self.assertEqual(hit['gaps_um'],[6000,6000])
            self.assertEqual(hit['fraction'],[1/3,2/3])
            self.assertEqual(hit['ms'][1]-hit['ms'][0],24)


@unittest.skipUnless(os.getenv('RSQ_TEST_FACTORY_FAST'),'需要原生高速进位记录')
class Unresolved(unittest.TestCase):
    def test_fast_approach_keeps_near_wrist_unresolved(self):
        root=Path(os.environ['RSQ_TEST_FACTORY_FAST'])
        result=factory.audit(root/'plan.json',root)
        self.assertFalse(result['ok'])
        self.assertEqual(result['first_unmet']['kind'],'unresolved')
        self.assertEqual(result['first_unmet']['pair'],['sprayer/Link4','sprayer/Link6'])
        sweep=result['first']['watch']['full_cell']['sweep']
        self.assertGreater(sweep['unresolved'],0)
        self.assertEqual(sweep['collisions'],0)
        self.assertEqual(sum(span['stop']-span['start'] for span in sweep['problem_spans']),sweep['unresolved'])
