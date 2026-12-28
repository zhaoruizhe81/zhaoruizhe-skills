import copy
import json
import os
import shutil
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))

import cell_watch
import checks
import pipeline
import rapid
import station
from actions import compile_actions
from compile_plan import digest, stage
from planning import load, read_plan, simulate, validate
from watch import check_watch


PLAN = ROOT/'examples/line/inspection.json'
BRANCH = ['coat_branch','diCoated','doCure',1800,'doBypass',800]
WAIT = ['wait','diCoatReady',1,3000]


class LinePlan(unittest.TestCase):
    def test_two_independent_inputs_and_both_arms(self):
        for reverse in (False,True):
            raw=load(PLAN)
            if reverse:
                raw['process']['batches'].reverse()
            p=validate(raw,PLAN.parent)
            ir=compile_actions(p)
            self.assertEqual(ir['tasks']['cell'].count(['sense_coat','Coated']),2)
            self.assertEqual([s for s in ir['tasks']['pick'] if s==WAIT or s[0]=='coat_branch'],[WAIT,BRANCH]*2)
            result=simulate(p)
            self.assertTrue(result['ok'],result.get('first_unmet'))
            self.assertEqual([b['output'] for b in result['coat_branches']],
                             ['Cure','Bypass'] if reverse else ['Bypass','Cure'])
            self.assertEqual([b['output'] for b in result['grip_branches']],['DeckHold','StackHold'])
            self.assertFalse(result['delivered'])

    def test_preflight_faults(self):
        p=read_plan(PLAN)
        for key,number in [('CoatReady',1),('Cure',2),('Coated',2),('Bypass',1),('StackHold',2)]:
            with self.subTest(key=key):
                result=simulate(p,block=key)
                why=result['first_unmet']
                self.assertFalse(result['ok'])
                self.assertEqual((why['signal'],why['piece']),(key,'Panel_'+str(number)))
                self.assertNotIn([number,'PickDone'],result['events'])
                if key=='CoatReady':self.assertEqual((why['code'],why['limit_ms']),('timeout',3000))
                if key=='Coated':self.assertEqual(why['branch']['output'],'Bypass')

    def test_invalid_measurement_or_wiring(self):
        for change in (lambda p:p['io'].pop(6), lambda p:p['io'][7].reverse(),
                       lambda p:p['io'].append(p['io'][0]), lambda p:p['io'][8].__setitem__(1,'Bypass'),
                       lambda p:p['tasks']['pick'].update(entry='dICoated'),
                       lambda p:p['process']['coat_check'].update(coated_ms=800),
                       lambda p:p['process']['coat_check'].update(bare_ms=100),
                       lambda p:p['process']['coat_check'].update(timeout_ms=50),
                       lambda p:p['layout']['grip'].update(spacer_mm=75),
                       lambda p:p['layout']['nozzle'].update(spacer_mm=-1),
                       lambda p:p['layout'].update(nozzle_spacer=p['layout']['infeed']),
                       lambda p:p['watch'].update(full_cell=False),
                       lambda p:p['assets'].update(arm='Robots/Unknown'),
                       lambda p:p['watch'].update(exclude=[['nozzle','sprayer/Link4']])):
            raw=load(PLAN)
            change(raw)
            with self.subTest(change=change),self.assertRaises(ValueError):
                validate(raw,PLAN.parent)

    def test_inventory_and_compilation(self):
        p=read_plan(PLAN)
        catalog=cell_watch.inventory(p)
        self.assertEqual(len(catalog['objects']),25)
        self.assertIn('picker/LinkD2',catalog['objects'])
        self.assertIn(['nozzle_spacer','sprayer/Link6','flange'],catalog['mates'])
        self.assertNotIn(['nozzle','sprayer/Link6'],[x[:2] for x in catalog['mates']])
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'first'
            stage(PLAN,p,path)
            self.assertEqual(load(path/'actions.json'),compile_actions(p))
            recipe=(path/'Recipe.cs').read_text(encoding='ascii')
            self.assertIn('FullCell=true',recipe)
            self.assertIn('Spacer=0.075',recipe)
            self.assertEqual(recipe.count('sense_coat,Coated'),2)
            self.assertEqual(recipe.count('"coat_branch"'),2)

    def test_decode_both_outputs_and_refuse_mixed_ports(self):
        code='''MODULE PalletCycle
  PROC LoadMain()
    WaitDI diCoatReady,1\\MaxTime:=3;
    IF diCoated=1 THEN
      SetDO doCure,1;
      WaitTime 1.8;
      SetDO doCure,0;
    ELSE
      SetDO doBypass,1;
      WaitTime .8;
      SetDO doBypass,0;
    ENDIF
  ENDPROC
ENDMODULE'''
        pins=('diCoatReady','diCoated','doCure','doBypass','doStackHold')
        eio='EIO_SIGNAL:\n'+''.join(f' -Name "{s}" -SignalType "{s[:2].upper()}"\n' for s in pins)
        source={}
        def read(text):
            modules=[('rapid/task1/progmod/palletcycle.mod',text)]
            return rapid._read_task(modules,rapid._signals(eio),'LoadMain',None,False,source)[0]
        self.assertEqual(read(code),[WAIT,BRANCH])
        self.assertEqual(source['waits'],[{'docure':6,'dobypass':10}])
        self.assertEqual(read(code.replace('1.8;','2.2;'))[1][3],2200)
        for bad in (code.replace('doCure','doStackHold'),code.replace('doCure','doBypass'),
                    code.replace('diCoated=1','diCoated=0'),code.replace('doCure,0','doBypass,0')):
            with self.assertRaises(ValueError):read(bad)


@unittest.skipUnless(os.getenv('RSQ_TEST_LINE_COLLISION'),'需要喷枪与 Link4 干涉的原生站')
class NativeInterference(unittest.TestCase):
    def test_both_sessions_intersect_at_start(self):
        root=Path(os.environ['RSQ_TEST_LINE_COLLISION'])
        p=read_plan(root/'plan.json')
        meta=checks.verify(root/'plan.json',p,root/'FinishLine.rspag')
        for mode in ('first','reopened'):
            path=root/mode/(mode+'.json')
            data=load(path)
            cell=data['watch']['cell']
            idx=cell['pairs'].index(['nozzle','sprayer/Link4'])
            self.assertEqual(cell['contacts'][idx],[[0,len(data['watch']['ms'])]])
            with self.assertRaisesRegex(ValueError,'nozzle ↔ sprayer/Link4 在 0 ms'):
                cell_watch.audit(p,data,meta['cell_inventory'])
            self.assertFalse(checks.accept(p,meta,path)['ok'])


@unittest.skipUnless(os.getenv('RSQ_TEST_LINE'),'需要 FinishLine 首跑和独立复开')
class NativeLine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=Path(os.environ['RSQ_TEST_LINE'])
        cls.candidate=cls.root/'FinishLine.rspag'
        cls.p=read_plan(PLAN)
        cls.meta,cls.actual=checks.verify(PLAN,cls.p,cls.candidate,include_ir=True)
        cls.first=load(cls.root/'first/first.json')

    def test_raw_package_both_sessions_and_archive(self):
        self.assertEqual(self.meta['wires'],14)
        self.assertEqual(self.meta['coat_program'],[WAIT,BRANCH]*2)
        self.assertEqual(self.actual['tools']['spray']['xyz_mm'],[59,0,279])
        self.assertEqual(self.actual['tasks'],compile_actions(self.p)['tasks'])
        self.assertTrue(simulate(self.p,candidate=self.candidate)['ok'])
        with TemporaryDirectory() as tmp:
            out=Path(tmp)/'review'
            result=pipeline.run(PLAN,out,evidence=self.root)
            self.assertTrue(result['delivered'],result.get('failed'))
            with ZipFile(out/'delivery.zip') as z:
                self.assertEqual(z.read(self.candidate.name),self.candidate.read_bytes())
        for mode in ('first','reopened'):
            report=result['stages'][mode]['result']
            self.assertFalse(report['historical'])
            full=report['watch']['full_cell']
            self.assertEqual((len(full['objects']),full['pairs'],full['checks']),(25,300,300*full['samples']))
            self.assertFalse(full['continuous'] or full['interpolated'] or full['collisions'])
            self.assertGreater(full['raw_contacts'],0)
            self.assertEqual(sum(r['hits'] for r in full['contacts']),full['raw_contacts'])
            self.assertIn('between-sample collision',report['pending'])
            self.assertIn('continuous joints',report['pending'])
            rows=[r['measured'] for r in report['checks'] if r['expect']['expect']=='release']
            for key,expected in [('coat_branch',[('Bypass',17),('Cure',49)]),
                                 ('grip_branch',[('DeckHold',31),('StackHold',63)])]:
                self.assertEqual([(v[key]['output'],v[key]['wait_line']) for v in rows],expected)

    def test_station_link_and_mount_mismatches(self):
        raw=station.one(station.inspect(self.candidate))
        for mutation in ('missing_link','wrong_offset','extra_object','wrong_flange','shift_both','shift_grip'):
            s=copy.deepcopy(raw)
            if mutation=='wrong_offset':
                next(a for a in s['attachments'] if a['tool']=='nozzle')['offset'][3][0]-=.01
            if mutation=='shift_both':
                for a in s['attachments']:
                    if a['robot']=='sprayer':a['offset'][3][0]+=.01
            if mutation=='shift_grip':station.find(s,'grip')['world'][3][0]+=.01
            if mutation=='missing_link':
                s['objects'].remove(next(o for o in s['objects'] if o['type']=='MechanismLinkInstance' and o['name']=='LinkD1'))
            if mutation=='extra_object':s['objects'].append(dict(station.find(s,'tray'),name='barrier'))
            if mutation=='wrong_flange':s['attachments'][0]['source']='0'
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):cell_watch.inventory(self.p,s)

    def test_full_stream_is_required_and_recomputed(self):
        for change in ('missing','sensor','link','pair','checks','hits','range','tally','visible','vacuum','position',
                       'feed','after_drop','time','self','environment','wrong_piece','tool','spacer','robot'):
            data=copy.deepcopy(self.first)
            w=data['watch']
            c=w['cell']
            if change=='missing':w.pop('cell')
            if change=='sensor':c['exclude_invisible']=True
            if change=='link':c['objects'].remove('picker/LinkD2')
            if change=='pair':c['pairs'][-1]=c['pairs'][0]
            if change=='checks':c['checks'][0]-=1
            if change=='hits':c['hits'][0]+=1
            if change=='range':c['contacts'][0].append([1,4])
            if change=='tally':c['contact_counts'][-1]+=1
            if change=='visible':c['visible'][0]=2
            if change=='vacuum':c['vacuum'][0]=1
            if change=='position':c['xyz_mm']['Panel_1'][-1]=[0,0,0]
            if change=='feed':c['xyz_mm']['Panel_1'][3][1]+=50
            if change=='after_drop':
                drop=c['vacuum'].index(0,c['vacuum'].index(1))
                c['xyz_mm']['Panel_1'][drop+4]=[0,0,0]
            if change=='time':w['ms'][3]+=1
            bad={'self':['picker/Link1','picker/Link6'], 'environment':['outfeed','sprayer/Link3'],
                 'wrong_piece':['Panel_1','grip'], 'tool':['nozzle','sprayer/Link4'],
                 'spacer':['nozzle_spacer','sprayer/Link5'], 'robot':['picker/Base','sprayer/Link6']}
            if change in bad:
                j=c['pairs'].index(bad[change])
                c['contacts'][j].append([len(w['ms'])-1,len(w['ms'])])
                c['hits'][j]+=1
                c['contact_counts'][-1]+=1
            with self.subTest(change=change),self.assertRaisesRegex(ValueError,'未许可碰撞' if change in bad else 'full_cell'):
                check_watch(self.p,data,catalog=self.meta['cell_inventory'])

    def test_color_pulse_and_async_query_forgery(self):
        for change,reason in [('sensor','检色快照'),('identity','检色快照'),('output','检色分支'),
                              ('pulse','时长'),('stamp','pointer_ms'),('query','pointer_query_ms')]:
            with self.subTest(change=change),TemporaryDirectory() as tmp:
                path=Path(tmp)
                data=copy.deepcopy(self.first)
                h=data['history']
                snap=next(f['inspection'] for f in h if f.get('inspection'))
                if change=='sensor':snap['rgb']=0
                if change=='identity':snap['id']='Panel_2'
                active=[f for f in h if f['signals']['Cure']]
                if change=='output':
                    for f in active:f['signals']['Bypass']=1
                if change=='pulse':
                    # Reuse a real task refresh so the first failure isolates pulse duration.
                    cutoff=max(f['ms'] for f in active if f['ms']==f['task_ms'])
                    for f in active:
                        if f['ms']>=cutoff:f['signals']['Cure']=0
                if change=='stamp':
                    stamp=next(f['pointer_ms'] for f in h if f['pointer_ms'] is not None)
                    for f in h:
                        if f['pointer_ms']==stamp:f['pointer_ms']+=24
                if change=='query':h[0].pop('pointer_query_ms')
                for filename in ('stage.json','launch.json','build.log'):
                    shutil.copyfile(self.root/'first'/filename,path/filename)
                trace=path/'first.json'
                trace.write_text(json.dumps(data),encoding='utf-8')
                source=load(self.root/'first/first.manifest.json')
                (path/'first.manifest.json').write_text(json.dumps(dict(source,trace=digest(trace))),encoding='utf-8')
                report=checks.accept(self.p,self.meta,trace)
                self.assertFalse(report['ok'])
                self.assertIn(reason,report['first_unmet']['reason'])
