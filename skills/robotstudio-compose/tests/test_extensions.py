import copy
import json
import os
import shutil
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import checks
from compile_plan import stage, digest
from probe import probe
from replan import replan
from planning import load, physical_port, read_plan, simulate, validate


class Extensions(unittest.TestCase):
    def test_controller_sharing(self):
        path=ROOT/'examples/shared.json'
        p=read_plan(path)
        self.assertEqual(physical_port(p,'spray.diPart'),'SharedVC.diPaint')
        self.assertEqual(physical_port(p,'spray.doDone'),'SharedVC.doPaintDone')
        self.assertEqual(physical_port(p,'pick.doDone'),'SharedVC.doDone')
        self.assertEqual(simulate(p)['completed'],2)
        with tempfile.TemporaryDirectory() as d:
            stage(path,p,Path(d)/'out')
            recipe=(Path(d)/'out/Recipe.cs').read_text()
            self.assertIn('Shared=true',recipe)
            self.assertEqual(recipe.count('"SharedVC"'),1)
        for field,value in [('task','T_ROB1'),('entry','PickMain'),('controller','lost'),
                            ('entry','diPaint'),('entry','DoPaintDone')]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                doc=load(path)
                doc['tasks']['spray'][field]=value
                validate(doc,path.parent)

    def test_cad_watch(self):
        path=ROOT/'examples/cad/cad.json'
        p=read_plan(path)
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'out'
            stage(path,p,out)
            self.assertEqual((out/'Assets/piece.stp').read_bytes(),(path.parent/'block.stp').read_bytes())
            self.assertIn('Watch=true',(out/'Recipe.cs').read_text())
        for field,value in [('pairs',[['piece','tray']]),('pairs',[['picker','tray'],['tray','picker']]),
                            ('max_step_deg',0),('max_gap_ms',501)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                doc=load(path)
                doc['watch'][field]=value
                validate(doc,path.parent)
        doc=load(path)
        doc['layout']['tray']['asset']='block'
        with self.assertRaisesRegex(ValueError,'STEP'): validate(doc,path.parent)
        doc=load(path)
        doc['assets']['block']['sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'指纹'): validate(doc,path.parent)


@unittest.skipUnless(os.getenv('RSQ_TEST_INTEGRATION'),'需要实测站副本与两轮采集')
class NativeExtensions(unittest.TestCase):
    def audit(self,example,directory):
        root=Path(os.environ['RSQ_TEST_INTEGRATION'])/directory
        plan=ROOT/'examples'/example
        p=read_plan(plan)
        package=root/(p['name']+'.rspag')
        meta=checks.verify(plan,p,package)
        self.assertTrue(simulate(p,candidate=package)['ok'])
        replay=root/'reopened/reopened.json'
        audit=checks.diff(p,meta,root/'first/first.json',replay)
        self.assertTrue(audit['ok'],audit['first_unmet'])
        return p,meta,audit,load(replay)

    def test_step_and_watch(self):
        p,meta,audit,data=self.audit('cad/cad.json','w')
        for mode in ('first','reopened'):
            self.assertEqual(audit[mode]['watch']['collisions'],0)
            self.assertGreater(audit[mode]['watch']['ticks'],100)
        for fault in ('size_mm','top_mm','watch'):
            damaged=copy.deepcopy(data)
            if fault=='watch':del damaged['watch']
            else:damaged['geometry']['Panel_1'][fault][2]+=1
            with self.subTest(fault=fault),tempfile.TemporaryDirectory() as d:
                file=Path(d)/'reopened.json'
                file.write_text(json.dumps(damaged),encoding='utf8')
                report=checks.accept(p,meta,file)
                self.assertFalse(report['ok'])
                self.assertIn('watch' if fault=='watch' else 'STEP',report['first_unmet']['reason'])

    def test_shared_motion(self):
        p,meta,audit,data=self.audit('shared.json','shared')
        self.assertEqual(meta['controllers'],['SharedVC'])
        self.assertEqual(set(data['history'][0]['tasks']),{'SharedVC/T_ROB1','SharedVC/T_ROB2'})
        self.assertEqual(audit['reopened']['completed'],2)

    def test_recomputed_station(self):
        root=Path(os.environ['RSQ_TEST_INTEGRATION']).resolve()
        source=root/'one/SingleMove.rspag'
        revised=root/'revision.json'
        preview=replan(ROOT/'examples/single.json',source,revised)
        self.assertEqual(preview['status'],'preview')
        self.assertEqual({item['path'] for item in preview['layout']['changed']},{'grip','tray','picker'})
        self.assertFalse(preview['wires']['changed'])
        p,meta,audit,_=self.audit(revised,'revised')
        self.assertNotEqual(meta['package'],preview['sha256']['candidate'])
        self.assertEqual(meta['plan'],preview['sha256']['revised'])
        old=preview['source_verification']['joint_targets']['pick']
        new=meta['joint_targets']['pick']
        self.assertEqual(set(old),set(new))
        self.assertEqual(set(new),{'j1','j2','j3','j4'})
        self.assertEqual(set(preview['controllers']['pick']['ik']['solve_on_build']),set(new))
        for key in new:
            self.assertNotEqual(old[key],new[key])
        self.assertEqual(p['layout']['grip']['tcp'],190)
        for mode in ('first','reopened'):
            self.assertEqual(audit[mode]['completed'],1)
            x=load(root/'one'/mode/(mode+'.json'))['panels'][0]['pose']['xyz'][0]
            point=load(root/'revised'/mode/(mode+'.json'))['panels'][0]['pose']['xyz']
            self.assertAlmostEqual(point[0]-x,25,delta=.01)
            for actual,goal in zip(point,[-4690,-1240,600]):
                self.assertAlmostEqual(actual,goal,delta=.01)

    def test_interrupted_run_never_delivers(self):
        root=Path(os.environ['RSQ_TEST_INTEGRATION'])/'eight'
        plan=ROOT/'examples/dual.json'
        candidate=root/'TwoBatches.rspag'
        p=read_plan(plan)
        meta=checks.verify(plan,p,candidate)
        audit=checks.diff(p,meta,root/'first/first.json',root/'failed/reopened.json')
        self.assertTrue(audit['first']['ok'])
        self.assertFalse(audit['ok'])
        self.assertEqual(audit['reopened']['completed'],5)
        self.assertEqual(audit['first_unmet']['piece'],'Panel_6')
        self.assertIn('SprayDone',audit['first_unmet']['reason'])
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'archive.zip'
            result=checks.package(p,meta,audit,candidate,out)
            self.assertEqual(result['first_unmet'],audit['first_unmet'])
            self.assertFalse(out.exists())

    def test_session_and_export(self):
        root=Path(os.environ['RSQ_TEST_INTEGRATION'])/'shared'
        candidate=root/'SharedCell.rspag'
        plan=ROOT/'examples/shared.json'
        p=read_plan(plan)
        meta=checks.verify(plan,p,candidate)
        with tempfile.TemporaryDirectory() as d:
            trace=Path(d)/'reopened.json'
            for file in ('launch.json','stage.json','reopened.manifest.json','build.log','reopened.json'):
                shutil.copyfile(root/'reopened'/file,Path(d)/file)
            audit=checks.diff(p,meta,root/'first/first.json',trace)
            self.assertTrue(audit['ok'],audit['first_unmet'])
            for key in ('launch.json','stage.json'):
                with self.subTest(key=key):
                    shutil.copyfile(root/'first'/key,Path(d)/key)
                    report=checks.accept(p,meta,trace)
                    self.assertFalse(report['ok'])
                    self.assertIn('会话',report['first_unmet']['reason'])
                    shutil.copyfile(root/'reopened'/key,Path(d)/key)
            log=Path(d)/'build.log'
            log.write_bytes(log.read_bytes().replace(b'sprayer=T_ROB2',b'sprayer=T_ROB1'))
            file=Path(d)/'reopened.manifest.json'
            file.write_text(json.dumps(dict(load(file),log=digest(log))),encoding='utf8')
            self.assertIn('MultiMove',checks.accept(p,meta,trace)['first_unmet']['reason'])
            for key in ('build.log','reopened.manifest.json'):
                shutil.copyfile(root/'reopened'/key,Path(d)/key)
            trace.write_bytes(trace.read_bytes()+b' ')
            with self.assertRaisesRegex(ValueError,'采集文件变化'):
                checks.package(p,meta,audit,candidate,Path(d)/'bad.zip')
            self.assertFalse((Path(d)/'bad.zip').exists())
            bad=copy.deepcopy(meta)
            bad['joint_targets']['pick']['j1'][0]+=1
            self.assertIn('关节目标',checks.accept(p,bad,root/'first/first.json')['first_unmet']['reason'])

    def test_static_probe(self):
        root=Path(os.environ['RSQ_TEST_INTEGRATION'])/'static'
        args=(root/'first/Output/StaticProbe.rspag',root/'changes.json',root.parent/'staticb/candidate.rspag')
        evidence=root/'verified'
        report=probe(*args,evidence=evidence)
        self.assertTrue(report['ok'],report)
        self.assertEqual({r['name'] for r in report['objects']},{'Label','Bench'})
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)/'copy'
            shutil.copytree(evidence,folder)
            for field in ('Bench','Label','pid','run','sha256','stationPath'):
                data=load(evidence/'result.json')
                if field in ('Bench','Label'):
                    next(r for r in data['objects'] if r['name']==field)['world'][3][0]+=0.01
                else:data[field]=0 if field=='pid' else 'other'
                (folder/'result.json').write_text(json.dumps(data),encoding='utf8')
                with self.subTest(field=field):self.assertFalse(probe(*args,evidence=folder)['ok'])

    def test_static_patch(self):
        root=Path(os.environ['RSQ_TEST_INTEGRATION'])/'static'
        before,after=(load(root/k/'result.json') for k in ('first','reopened'))
        self.assertTrue(before['ok'] and after['ok'])
        self.assertNotEqual(before['sha256'],after['sha256'])
        a,b=({o['name']:o['world'] for o in s['objects']} for s in (before,after))
        self.assertEqual(a['Bench'],b['Bench'])
        self.assertEqual(a['Label'][3],b['Label'][3])
        self.assertAlmostEqual(a['Label'][0][1],.5)
        self.assertAlmostEqual(b['Label'][0][1],-2**-.5)
        self.assertAlmostEqual(b['Label'][0][0],2**-.5)
