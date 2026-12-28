import json
import os
import subprocess
import sys
import unittest
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import checks
import station
from compile_plan import digest, jobs, stage
from compare import compare, svg
from planning import load, read_plan, simulate, validate

EX = ROOT/'examples'


class Plans(unittest.TestCase):
    def setUp(self):
        self.p = read_plan(EX/'dual.json')

    def test_recipes(self):
        with TemporaryDirectory() as d:
            for name, count in [('single',1),('dual',8),('variant',2)]:
                path = EX/(name+'.json')
                p = read_plan(path)
                out = Path(d)/name
                self.assertEqual(stage(path,p,out)['jobs'],count)
                self.assertEqual(sum(e[1]=='placed' for e in simulate(p)['events']),count)
                recipe = (out/'Recipe.cs').read_text()
                self.assertIn(digest(path),recipe)
                for _,_,color in jobs(p):
                    self.assertIn('0xff'+color[1:],recipe)
                with self.assertRaises(FileExistsError):
                    stage(path,p,out)

    def test_blocked(self):
        result = simulate(self.p,'SprayDone')
        self.assertFalse(result['ok'])
        self.assertEqual(result['id'],'Panel_1')
        self.assertEqual(result['events'],[[1,'SprayReady'],[1,'SprayOn']])

    def test_bad_plans(self):
        for field, value, reason in [
            ('frames.line.parent','line','循环'), ('layout.picker.frame','belt','缺少'),
            ('layout.left.grid',[2,1,1],'Panel_3'), ('layout.left.pitch',[590,450],'重叠'),
            ('layout.right.pose',[-4395,-1240,350,0],'Panel_5.*Panel_1'),
            ('layout.infeed.surface',945,'底面'), ('layout.grip.tcp',50,'tcp'),
            ('process.steps',['pick','place'],'死等'), ('cases',[], 'cases')]:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError,reason):
                p = load(EX/'dual.json')
                node = p
                *keys, last = field.split('.')
                for k in keys:
                    node = node[k]
                node[last] = value
                validate(p,EX)

    def test_io(self):
        for kind in ['missing','backwards','duplicate']:
            p = load(EX/'dual.json')
            io = p['io']
            if kind=='missing': io.pop()
            if kind=='backwards': io[0].reverse()
            if kind=='duplicate': io[-1]=io[0]
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError,'io'):
                validate(p,EX)

    def test_no_color_transition(self):
        self.p['process']['batches'][0]['color']='#d3d3d3'
        with self.assertRaisesRegex(ValueError,'底色'):
            validate(self.p,EX)


def fixture(path, *, turn=1, side=1, model='400', rotate=False, mirror=False, view='A'):
    def part(i, parent, name, x, y, a=1, b=0, reflect=1):
        rows = [(a,b,0,0),(-b*reflect,a*reflect,0,0),(0,0,1,0),(x,y,0,1)]
        body = ''
        for key, row in zip('XYZT',rows):
            cols = ''.join(f'<{j} Value="{v}"/>' for j,v in zip('XYZW',row))
            body += f'<Row{key}>{cols}</Row{key}>'
        return f'<Part ID="{i}"><Name Value="{name}"/><Definition DocID="L"/><Parent ID="{parent}"/><Transform>{body}</Transform></Part>'
    group = part(1,0,'assembly',4,3,0,1) if rotate else part(1,0,'assembly',0,0)
    children = part(2,1,'feed',0,0)+part(3,1,'end',2,0)+part(4,1,'arm',3,side,turn,0,-1 if mirror else 1)
    xml = f'<PIMDocument xmlns="urn:abb-robotics-pim" SaveVersion="6.8.0"><ReferencedDocuments><DocRef ID="L" Location="{model}.rslib"/></ReferencedDocuments><Objects>{group}{children}<Camera ID="5"><Name Value="{view}"/></Camera></Objects></PIMDocument>'
    with ZipFile(path,'w') as z:
        z.writestr('PIM.xml',xml)
    return station.inspect(path)


class Stations(unittest.TestCase):
    def test_alignment(self):
        with TemporaryDirectory() as d:
            a = fixture(Path(d)/'a.rslib')
            b = fixture(Path(d)/'b.rsstn',rotate=True,view='B')
            self.assertEqual(station.find(station.one(b),'@4')['xyz'],[3000,6000,0])
            r = compare(a,b,['arm'],['feed','end'])
            self.assertTrue(r['ok'])
            self.assertTrue(compare(a,b,['arm'],['assembly'])['ok'])
            self.assertEqual(r['rows'][0]['reference']['past_end_mm'],1000)
            svg(r,Path(d)/'diff.svg')
            self.assertIn('参考站',(Path(d)/'diff.svg').read_text(encoding='utf8'))

    def test_direction_model_and_mirror(self):
        with TemporaryDirectory() as d:
            a = fixture(Path(d)/'ref.rsstn')
            for opt, key in [({'turn':-1},'opposite'),({'side':-1},'side_swap'),({'model':'chain'},'model_changed'),({'mirror':True},None)]:
                b = fixture(Path(d)/'b.rsstn',**opt)
                r = compare(a,b,['arm'],['feed','end'])
                self.assertFalse(r['ok'])
                if key: self.assertTrue(r['rows'][0][key])

    def test_unsafe_members(self):
        with TemporaryDirectory() as d:
            f = Path(d)/'x.rspag'
            with ZipFile(f,'w') as z: z.writestr('../bad','')
            with self.assertRaisesRegex(ValueError,'ZIP'): station.inspect(f)
            with self.assertRaisesRegex(ValueError,'DTD'): station.xml(b'<!DOCTYPE bad><x/>')


@unittest.skipUnless(os.getenv('RSQ_TEST_NATIVE'),'需要独立运行记录')
class Playback(unittest.TestCase):
    def bundle(self, name='dual'):
        d = Path(os.environ['RSQ_TEST_NATIVE'])/name
        src = EX/(name+'.json')
        p = read_plan(src)
        return d,p,checks.verify(src,p,d/(p['name']+'.rspag'))

    def test_runs(self):
        for name in ('single','dual','variant'):
            with self.subTest(name=name), TemporaryDirectory() as tmp:
                d,p,meta = self.bundle(name)
                result = checks.diff(p,meta,d/'first.json',d/'reopened.json')
                self.assertTrue(result['ok'],[c for r in ('first','reopened') for c in result[r]['checks'] if c['status']!='pass'][:1])
                target=Path(tmp)/'old.zip'
                self.assertTrue(meta['legacy'])
                self.assertFalse(checks.package(p,meta,result,d/(p['name']+'.rspag'),target)['ok'])
                self.assertFalse(target.exists())

    def test_negative_traces(self):
        d,p,meta = self.bundle()
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/'bad.json'
            for kind in ('wire','floating','duplicate','color','stopped','gap','turn','incomplete','premature','early_reset'):
                data = load(d/'first.json')
                for f in data['history']:
                    if kind=='wire': f['signals']['SprayDone']=0
                    if kind=='floating': f['tool']['xyz'][2]+=100
                    if kind=='stopped': f['tasks']={}
                    if kind=='turn' and f['signals']['Vacuum']: f['part']['quat']=[0,1,0,0]
                if kind=='gap': del data['history'][3:9]
                if kind=='premature': data['history'][2]['color']=data['panels'][0]['color']
                if kind=='early_reset':
                    active=[f for f in data['history'] if f['id']=='Panel_1' and f['signals']['PickReady']]
                    for f in active[-3:]: f['signals']['PickReady']=0
                if kind=='incomplete': data['complete']=False
                if kind=='duplicate': data['panels'][1]['pose']=data['panels'][0]['pose']
                if kind=='color': data['panels'][0]['color']='#FFFFFF'
                out.write_text(json.dumps(data))
                with self.subTest(kind=kind):
                    r=checks.accept(p,meta,out)
                    self.assertFalse(r['ok'])
                    self.assertTrue(r['first_unmet'])
                    if kind=='gap': self.assertIn('采样间隔',r['first_unmet']['reason'])
                    if kind=='turn': self.assertIn('姿态',r['first_unmet']['reason'])
            data = load(d/'first.json')
            data['mode']='reopened'
            out.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,'复用'): checks.diff(p,meta,d/'first.json',out)
            data['run']=str(uuid.uuid4())
            data['history'][0]['ms']+=1
            out.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,'复用'): checks.diff(p,meta,d/'first.json',out)
            data['package']='0'*64
            out.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,'指纹'): checks.accept(p,meta,out)

    def test_no_archive_and_same_cause(self):
        d,p,meta=self.bundle()
        with TemporaryDirectory() as tmp:
            out=Path(tmp)/'reopened.json'
            target=Path(tmp)/'delivery.zip'
            data=load(d/'reopened.json')
            for frame in data['history']:
                frame['signals']['SprayDone']=0
            out.write_text(json.dumps(data))
            def cli(cmd,*args):
                proc=subprocess.run([sys.executable,'-B',ROOT/'scripts/rsq.py',cmd,EX/'dual.json',
                                     d/(p['name']+'.rspag'),d/'first.json',out,*args],capture_output=True)
                self.assertEqual(proc.returncode,1,proc.stderr)
                return json.loads(proc.stdout)['first_unmet']
            failure=cli('diff')
            self.assertIn('SprayDone',failure['reason'])
            self.assertEqual(failure,cli('package','--out',target))
            self.assertFalse(target.exists())
