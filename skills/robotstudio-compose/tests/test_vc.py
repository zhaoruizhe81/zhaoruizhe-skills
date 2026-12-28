import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import checks
import physical
import pipeline
import rapid
from actions import compile_actions, defaults
from compile_plan import digest, poses, stage
from planning import load, read_plan, simulate, validate
from robotics.workcell import load_cell


PLAN = ROOT / 'examples/vc/stack.json'
BRANCH = ['grip_branch', 'diStacked', 'doStackHold', 1300, 'doDeckHold', 500]
WAIT = ['wait', 'diGripReady', 1, 3000]


class GripPlan(unittest.TestCase):
    def test_explicit_transfer_only_adds_settling_before_vacuum_edges(self):
        explicit = compile_actions(read_plan(PLAN))
        raw = load(PLAN)
        raw['tasks']['pick']['actions'] = defaults('pick')
        compact = compile_actions(validate(raw, PLAN.parent))
        self.assertEqual(explicit['points'], compact['points'])
        self.assertEqual(explicit['tasks']['cell'], compact['tasks']['cell'])
        expected = []
        for step in compact['tasks']['pick']:
            if step[:2] == ['set', 'doVac']:
                expected.append(['delay', 250])
            expected.append(step)
        self.assertEqual(explicit['tasks']['pick'], expected)
        self.assertEqual(len(explicit['tasks']['pick']) - len(compact['tasks']['pick']), 4)
        self.assertEqual([explicit['points']['pick'][target] for target in ('j4', 'j5')],
                         [[-4715, -1240, 600], [-4715, -1240, 850]])

    def test_first_run_penetration_still_fails_stack_contact(self):
        p = read_plan(PLAN)
        panels = {f'Panel_{i}': dict(pose=dict(xyz=[-4715, -1240, height], quat=[1, 0, 0, 0]))
                  for i, height in enumerate((600, 850), 1)}
        world = poses(p)
        self.assertEqual(physical.check_stack(p, world, panels)['epsilon_mm'], .01)
        panels['Panel_1']['pose']['xyz'][2] = 599.9820613909612
        with self.assertRaisesRegex(ValueError, r'Panel_1 底面 间距 -0\.0179 mm'):
            physical.check_stack(p, world, panels)

    def test_same_program_decides_twice(self):
        cell = load_cell(PLAN)
        p, ir = cell.prepared
        self.assertEqual([s for s in ir['tasks']['pick'] if s[0] == 'grip_branch'], [BRANCH, BRANCH])
        self.assertEqual(ir['tasks']['pick'].count(WAIT), 2)
        self.assertEqual(ir['tasks']['cell'].count(['sense_stack', 'Stacked']), 2)
        self.assertEqual(len(cell.graph['signals']['signal/Stacked']['readers']), 2)
        self.assertEqual(len(cell.graph['signals']['signal/StackHold']['writers']), 2)
        result = simulate(p)
        self.assertTrue(result['ok'], result.get('first_unmet'))
        self.assertFalse(result['delivered'])
        self.assertEqual([(b['piece'], b['value'], b['output'], b['hold_ms']) for b in result['grip_branches']],
                         [(1, 0, 'DeckHold', 500), (2, 1, 'StackHold', 1300)])
        self.assertEqual([w['minimum_ms'] for w in result['windows'] if w['window'] == 'GripReady'], [150, 150])
        with TemporaryDirectory() as temp:
            out=Path(temp)/'first'
            stage(PLAN,p,out)
            self.assertEqual(load(out/'actions.json'),ir)
            recipe=(out/'Recipe.cs').read_text()
            self.assertEqual(recipe.count('"grip_branch"'),2)
            self.assertIn('sense_stack,Stacked;delay,150;set,GripReady,1;',recipe)

    def test_inputs_are_not_based_on_piece_number(self):
        p=load(ROOT/'examples/dual.json')
        config=load(PLAN)
        p['process']['grip_check']=config['process']['grip_check']
        p['io'].extend(config['io'][3:])
        result=simulate(validate(p,PLAN.parent))
        self.assertTrue(result['ok'],result.get('first_unmet'))
        self.assertEqual([row['value'] for row in result['grip_branches']],[0,0,1,1]*2)

    def test_blocked_permit_or_wrong_branch(self):
        p=read_plan(PLAN)
        blocked=simulate(p,block='GripReady')
        self.assertEqual(blocked['first_unmet']['code'],'timeout')
        self.assertEqual(blocked['first_unmet']['step'],'approach.0')
        self.assertEqual(blocked['first_unmet']['ms'],3000)
        self.assertEqual(blocked['events'],[[1,'PickReady']])
        self.assertEqual([e['value'] for e in blocked['timeline'] if e.get('blocked')],[0])
        for name,piece in [('Stacked',2),('DeckHold',1),('StackHold',2)]:
            with self.subTest(name=name):
                result=simulate(p,block=name)
                self.assertEqual(result['first_unmet']['piece'],f'Panel_{piece}')
                self.assertEqual(result['first_unmet']['signal'],name)
                self.assertNotIn([piece,'PickDone'],result['events'])
                if name=='Stacked':
                    self.assertEqual(result['first_unmet']['step'],'attach.1')
                    self.assertEqual(result['first_unmet']['branch']['output'],'DeckHold')

    def test_too_short_wait_and_long_hold(self):
        for field,value,signal in [('timeout_ms',100,'GripReady'),('stack_ms',60000,'PickDone')]:
            raw=load(PLAN)
            raw['process']['grip_check'][field]=value
            with self.subTest(field=field):
                result=simulate(validate(raw,PLAN.parent,check_schedule=False))
                self.assertEqual(result['first_unmet']['code'],'timeout')
                self.assertEqual(result['first_unmet']['signal'],signal)

    def test_bad_spec(self):
        for mutate in (lambda p:p['io'].pop(), lambda p:p['io'][-1].reverse(),
                       lambda p:p['process'].pop('grip_check'),
                       lambda p:p['tasks']['pick'].update(entry='DIstacked'),
                       lambda p:p['tasks']['pick']['actions'].pop(0),
                       lambda p:p['cases'][0].update(via=['source']),
                       lambda p:p['process']['grip_check'].update(stack_ms=500),
                       lambda p:p['process']['grip_check'].update(deck_ms=0),
                       lambda p:p['process']['grip_check'].update(timeout_ms=0),
                       lambda p:p['process']['grip_check'].update(stacked=True)):
            raw=load(PLAN)
            mutate(raw)
            with self.subTest(mutate=mutate), self.assertRaises(ValueError):
                validate(raw,PLAN.parent)


class Backup(unittest.TestCase):
    program=r'''MODULE PalletCycle
        PROC LayerMain()
            WaitDI diGripReady,1\MaxTime:=3;
            SetDO doVac,1;
            IF diStacked=1 THEN
                SetDO doStackHold,1;
                WaitTime 1.300;
                SetDO doStackHold,0;
            ELSE
                SetDO doDeckHold,1;
                WaitTime .5;
                SetDO doDeckHold,0;
            ENDIF
        ENDPROC
    ENDMODULE'''
    eio='EIO_SIGNAL:\n'+''.join(f' -Name "{name}" -SignalType "{name[:2].upper()}"\n'
                                for name in ('diGripReady','diStacked','doStackHold','doDeckHold','doVac'))

    def decode(self, program, eio=None, ports=None):
        modules=[('rapid/task1/progmod/palletcycle.mod',program)]
        signals=rapid._signals(eio or self.eio)
        return rapid._read_task(modules,signals,'LayerMain',ports,False)[0]

    def test_read_arms_and_timeout_from_module_only(self):
        want=[WAIT,['set','doVac',1],BRANCH]
        self.assertEqual(self.decode(self.program.upper(),self.eio.lower()),want)
        changed=self.program.replace(':=3',':=2').replace('1.300','1.51').replace('.5;', '.351;')
        actual=self.decode(changed)
        self.assertEqual((actual[0][3],actual[2][3],actual[2][5]),(2000,1510,351))

    def test_reject_malformed_or_unwired_arms(self):
        for before,after in [('=1 THEN','=0 THEN'),('ELSE','ELSEIF TRUE THEN'),
                             ('ENDIF',''),('doDeckHold,0','doVac,0'),
                             ('SetDO doStackHold,1;','! SetDO doStackHold,1;'),
                             ('doDeckHold','doStackHold'),('WaitTime .5;', 'WaitTime .5; Stop;')]:
            with self.subTest(before=before),self.assertRaises(ValueError):
                self.decode(self.program.replace(before,after))
        for eio in (self.eio.replace('doDeckHold','spare'),self.eio.replace('"DI"','"DO"')):
            with self.assertRaises(ValueError):
                self.decode(self.program,eio)


class DecisionSamples(unittest.TestCase):
    def setUp(self):
        self.p=read_plan(PLAN)
        self.xyz=[-4715,-1240,600]
        self.panels={'Panel_1':dict(pose=dict(xyz=self.xyz))}
        self.frames=[]
        for i in range(21):
            signals=dict(GripReady=int(2<=i<19),Stacked=int(1<=i<19),DeckHold=0,StackHold=int(4<=i<17))
            self.frames.append(dict(ms=100*i,signals=signals,tcp=dict(xyz=[-2150,0,600]),part=dict(xyz=[-2150,0,600])))
        self.frames[2]['supports']={'Panel_1':dict(visible=True,xyz=self.xyz.copy())}

    def check(self):
        slot=dict(tray='tray',layer=2,expected_mm=[0,0,500])
        return physical._grip_decision(self.p,poses(self.p),slot,self.frames,2,self.panels,1,19,4,18)

    def test_support_and_pulse(self):
        result=self.check()
        self.assertEqual((result['support'],result['value'],result['output'],result['hold_ms']),
                         ('Panel_1',1,'StackHold',1300))

    def test_held_at_pick_and_one_branch_only(self):
        for i,key,value,reason in [(16,'StackHold',0,'时长'),(14,'StackHold',0,'重复'),
                                   (5,'DeckHold',1,'分支'),(13,'Stacked',0,'重复'),(19,'GripReady',1,'复位')]:
            with self.subTest(key=key,index=i):
                s=self.frames[i]['signals']
                previous=s[key]
                s[key]=value
                with self.assertRaisesRegex(ValueError,reason):
                    self.check()
                s[key]=previous
        self.frames[6]['tcp']['xyz'][2]+=3
        with self.assertRaisesRegex(ValueError,'提前起升'):
            self.check()

    def test_snapshot_must_match_real_prior_panel(self):
        self.frames[2]['supports']['Panel_1']['xyz'][0]+=50
        with self.assertRaisesRegex(ValueError,'末态'):
            self.check()
        del self.frames[2]['supports']
        with self.assertRaisesRegex(ValueError,'快照'):
            self.check()


@unittest.skipUnless(os.getenv('RSQ_TEST_VC'),'需要 LayerTransfer 原生站、首跑和独立复开记录')
class NativeDecision(unittest.TestCase):
    def test_package_and_both_runs(self):
        root=Path(os.environ['RSQ_TEST_VC'])
        candidate=root/'LayerTransfer.rspag'
        p=read_plan(PLAN)
        meta,actual=checks.verify(PLAN,p,candidate,include_ir=True)
        self.assertEqual(meta['grip_program'],[WAIT,BRANCH]*2)
        self.assertEqual(actual['tasks'],compile_actions(p)['tasks'])
        result=simulate(p,candidate=candidate)
        self.assertTrue(result['ok'],result.get('first_unmet'))
        self.assertEqual([b['output'] for b in result['grip_branches']],['DeckHold','StackHold'])
        blocked=simulate(p,candidate=candidate,block='Stacked')
        self.assertEqual(blocked['first_unmet']['piece'],'Panel_2')
        self.assertEqual(blocked['first_unmet']['branch']['output'],'DeckHold')
        result=checks.diff(p,meta,root/'first/first.json',root/'reopened/reopened.json')
        self.assertTrue(result['ok'],result['first_unmet'])
        for mode in ('first','reopened'):
            stack=result[mode]['stack']
            self.assertEqual(stack['epsilon_mm'],.01)
            self.assertLessEqual(stack['max_gap_mm'],.01)
            rows=[row['measured']['grip_branch'] for row in result[mode]['checks']]
            self.assertEqual([(row['support'],row['output']) for row in rows],
                             [('tray','DeckHold'),('Panel_1','StackHold')])
            self.assertEqual([row['wait_line'] for row in rows],[21,43])
            for row in rows:
                self.assertEqual(row['pointer_task'],'LayerVC/T_ROB1')
                self.assertLessEqual(row['on_ms'],row['pointer_ms'])
                self.assertLess(row['pointer_ms'],row['off_ms'])

    def test_forged_pointer_with_recomputed_trace_digest(self):
        root=Path(os.environ['RSQ_TEST_VC'])
        p=read_plan(PLAN)
        meta=checks.verify(PLAN,p,root/'LayerTransfer.rspag')
        key='LayerVC/T_ROB1'
        for change in ('missing','entry','module','task','error','future','stale','clock','columns','unused',
                       'different_hold','other_instruction'):
            with self.subTest(change=change),TemporaryDirectory() as tmp:
                folder=Path(tmp)
                for name in ('stage.json','launch.json','build.log','first.manifest.json'):
                    shutil.copyfile(root/'first'/name,folder/name)
                data=load(root/'first/first.json')
                observed={int(f['pointers'][key].split(',',1)[0][7:]):f['pointers'][key]
                          for f in data['history'] if key in f['pointers']}
                for f in data['history']:
                    if change=='missing':
                        f.pop('pointers')
                        continue
                    value=f['pointers'].get(key,'')
                    if change=='other_instruction' and value==observed[25]:
                        f['pointers'][key]=observed[11]
                    if not value.startswith('Range=(21,'):
                        continue
                    if change=='entry':f['pointers'][key]=value.replace('LayerMain','OtherMain')
                    if change=='module':f['pointers'][key]=value.replace('PalletCycle','OtherCycle')
                    if change=='task':f['pointers']={'LayerVC/T_ROB2':value}
                    if change=='error':f['pointers'][key]='ERROR lost connection'
                    if change=='future':f['pointer_ms']=f['ms']+24
                    if change=='stale':f['pointer_ms']=0
                    if change=='clock':f['pointer_ms']+=1
                    if change=='columns':f['pointers'][key]=value.replace('(21,7)','(21,8)')
                    if change=='unused':f['pointers'][key]=value.replace('(21,','(17,')
                    if change=='different_hold':f['pointers'][key]=value.replace('(21,','(43,')
                trace=folder/'first.json'
                trace.write_text(json.dumps(data),encoding='utf-8')
                record=folder/'first.manifest.json'
                record.write_text(json.dumps(dict(load(record),trace=digest(trace))),encoding='utf-8')
                result=checks.accept(p,meta,trace)
                self.assertFalse(result['ok'])
                self.assertRegex(result['first_unmet']['reason'],r'指针|pointer_ms|pointers')
                if change=='other_instruction':self.assertIn('回退',result['first_unmet']['reason'])

    def test_each_required_session_file_blocks_delivery_on_its_own(self):
        root=Path(os.environ['RSQ_TEST_VC'])
        p=read_plan(PLAN)
        candidate=root/'LayerTransfer.rspag'
        meta=checks.verify(PLAN,p,candidate)
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)/'records'
            folder.mkdir()
            shutil.copyfile(candidate,folder/candidate.name)
            for mode in ('first','reopened'):
                shutil.copytree(root/mode,folder/mode)
            first,reopened=folder/'first/first.json',folder/'reopened/reopened.json'
            for mode in ('first','reopened'):
                for name in ('stage.json','launch.json'):
                    with self.subTest(mode=mode,name=name):
                        missing=folder/mode/name
                        missing.unlink()
                        verdict=checks.diff(p,meta,first,reopened)
                        self.assertFalse(verdict['ok'] or verdict[mode]['ok'])
                        self.assertEqual(verdict['first_unmet']['missing'],[str(missing)])
                        self.assertTrue(verdict['reopened' if mode=='first' else 'first']['ok'])
                        archive=Path(tmp)/'bad.zip'
                        self.assertFalse(checks.package(p,meta,verdict,candidate,archive)['ok'])
                        self.assertFalse(archive.exists())
                        review=Path(tmp)/(mode+'-'+name)
                        result=pipeline.run(PLAN,review,evidence=folder)
                        self.assertEqual((result['status'],result['delivered']),('pending',False))
                        self.assertEqual(result['stages'][mode]['missing'],[str(missing.resolve())])
                        self.assertFalse((review/'delivery.zip').exists())
                        shutil.copyfile(root/mode/name,missing)

    def test_missing_session_files_require_explicit_read_only_replay(self):
        root=Path(os.environ['RSQ_TEST_VC'])
        candidate=root/'LayerTransfer.rspag'
        p=read_plan(PLAN)
        meta=checks.verify(PLAN,p,candidate)
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            for mode in ('first','reopened'):
                (folder/mode).mkdir()
                for name in ('build.log',mode+'.json',mode+'.manifest.json'):
                    shutil.copyfile(root/mode/name,folder/mode/name)
            first,reopened=folder/'first/first.json',folder/'reopened/reopened.json'
            result=checks.diff(p,meta,first,reopened)
            for mode in ('first','reopened'):
                self.assertFalse(result[mode]['ok'])
                self.assertEqual(result[mode]['first_unmet']['status'],'pending')
                self.assertEqual({Path(k).name for k in result[mode]['missing']},{'launch.json','stage.json'})
            result=checks.diff(p,meta,first,reopened,historical=True)
            self.assertTrue(result['ok'] and result['historical'])
            out=folder/'bad.zip'
            self.assertFalse(checks.package(p,meta,result,candidate,out)['ok'])
            self.assertFalse(out.exists())
            for op,extra,code in [('accept',[],1),('accept',['--historical'],0),
                                  ('diff',[],1),('diff',['--historical'],0),
                                  ('package',['--out',out],1),('package',['--out',out,'--historical'],2)]:
                args=[sys.executable,'-B',ROOT/'scripts/rsq.py',op,PLAN,candidate,first]
                if op!='accept':args.append(reopened)
                proc=subprocess.run([*args,*extra],capture_output=True)
                self.assertEqual(proc.returncode,code,(op,extra,proc.stderr))
                if code==0:
                    self.assertTrue(json.loads(proc.stdout)['historical'])
                self.assertFalse(out.exists())
            # Historical mode tolerates absence only. A conflicting record still fails.
            shutil.copyfile(root/'reopened/launch.json',first.parent/'launch.json')
            self.assertFalse(checks.accept(p,meta,first,historical=True)['ok'])

    def test_inactive_first_arm_is_still_verified(self):
        root=Path(os.environ['RSQ_TEST_VC'])
        p=read_plan(PLAN)
        with TemporaryDirectory() as tmp:
            altered=Path(tmp)/'changed.rspag'
            count=0
            with ZipFile(root/'LayerTransfer.rspag') as saved, ZipFile(altered,'w') as copy:
                for name in saved.namelist():
                    data=saved.read(name)
                    if name.lower().endswith('/progmod/palletcycle.mod'):
                        data,count=re.subn(rb'(SetDO\s+doStackHold\s*,\s*1\s*;\s*WaitTime\s+)[0-9.]+',
                                           rb'\g<1>2.3',data,count=1,flags=re.IGNORECASE)
                    copy.writestr(name,data)
            self.assertEqual(count,1)
            programs=rapid.read_programs(p,altered)['pick']
            self.assertEqual([s[3] for s in programs if s[0]=='grip_branch'],[2300,1300])
            with self.assertRaisesRegex(ValueError,'LayerMain.*grip_branch'):
                checks.verify(PLAN,p,altered)

    def test_wrong_native_pulse_or_support_fails_before_manifest_check(self):
        root=Path(os.environ['RSQ_TEST_VC'])
        p=read_plan(PLAN)
        meta=checks.verify(PLAN,p,root/'LayerTransfer.rspag')
        for mode,reason in [('first','快照与已落件末态不符'),('reopened','握持分支')]:
            with self.subTest(mode=mode), TemporaryDirectory() as tmp:
                data=load(root/mode/f'{mode}.json')
                for frame in data['history']:
                    if mode=='first' and frame.get('supports'):
                        frame['supports']['Panel_1']['xyz'][2]-=50
                    if mode=='reopened' and frame['signals']['StackHold']:
                        frame['signals']['DeckHold']=1
                trace=Path(tmp)/f'{mode}.json'
                trace.write_text(json.dumps(data),encoding='utf8')
                result=checks.accept(p,meta,trace)
                self.assertFalse(result['ok'])
                self.assertEqual(result['first_unmet']['piece'],'Panel_2')
                self.assertIn(reason,result['first_unmet']['reason'])
