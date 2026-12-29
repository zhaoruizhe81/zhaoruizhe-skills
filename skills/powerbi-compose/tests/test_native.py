import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.pbip import native
from scripts.pbip.page_detail import matrix_states, validate_detail, verify_detail
from scripts.pbip.verify import verify_model


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding='utf-8')


class NativeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.entry = self.root / '原件.pbip'
        self.report = self.root / 'One.Report'
        self.model = self.root / 'Other.SemanticModel'
        self.definition = self.model / 'definition'
        self.definition.mkdir(parents=True)
        self.out = self.root / '新 目录.1'
        write(self.entry, {'artifacts':[{'report':{'path':self.report.name}}]})
        write(self.report/'definition.pbir', {'datasetReference':{'byPath':{'path':'../'+self.model.name}}})
        self.rel = {'from':'订单[编号]', 'to':'客户[编号]', 'active':False}
        self.tom = {'tables':[{'name':'订单', 'errors':[], 'partitions':[{'state':'Ready'}]}],
                    'relationships':[self.rel.copy()]}

    def test_project_copy_and_endpoints(self):
        write(self.model/'.pbi/cache.abf', {})
        src = self.definition/'expressions.tmdl'
        before = '\ufeffexpression FilePath = "old" meta [IsParameterQuery=true]\r\n'
        src.write_bytes(before.encode())
        (self.definition/'relationships.tmdl').write_text(
            "relationship r\n\tfromColumn: '订单'.'编号'\n\ttoColumn: '客户'.'编号'\n\tisActive: false\n", encoding='utf8')
        paths = native.project_files(self.entry, self.out)
        native.copy_project(self.entry, self.out, paths, self.root/'新 数据.xlsx')
        self.assertEqual(src.read_bytes(), before.encode())
        copy = self.out / src.relative_to(self.root)
        self.assertEqual(copy.read_bytes(), before.replace('old',str(self.root/'新 数据.xlsx')).encode())
        self.assertFalse((self.out/self.model.name/'.pbi').exists())
        self.assertEqual(native.declared(self.out/self.entry.name), {'relationships':[self.rel]})

    def test_unsafe_project_paths(self):
        from scripts.pbip.pipeline import run
        out = self.model / 'test-output'
        result = run(self.entry, out, export=True)
        self.assertFalse(out.exists())
        self.assertEqual(result['failedStep'], 'preflight')
        missing = run(self.entry, self.out, export=True, source_file=self.root/'missing.xlsx')
        self.assertEqual(missing['category'], '数据源')
        with self.assertRaises(ValueError):
            native.project_files(self.entry, self.report/'out')
        for name in ('../../Other.SemanticModel', '../C:/Other.SemanticModel', 'Other.SemanticModel'):
            write(self.report/'definition.pbir', {'datasetReference':{'byPath':{'path':name}}})
            with self.assertRaises(ValueError):
                native.project_files(self.entry, self.out)

    def test_tom_errors_do_not_depend_on_refresh_dialog(self):
        contract = {'relationships':[self.rel]}
        self.assertEqual(native.model_errors(self.tom, contract), [])
        self.tom['relationships'][0]['active'] = True
        table = self.tom['tables'][0]
        table['partitions'][0]['state'] = 'NoData'
        table['errors'].append({'name':'错误列', 'error':'syntax'})
        errors = native.model_errors(self.tom, contract)
        self.assertEqual(len(errors), 3)
        self.assertEqual({native.category(e) for e in errors}, {'关系','DAX 编译','加载或刷新'})

    def test_replay_checks_raw_model_workbook_and_column_order(self):
        src, cfg, book, capture = (self.root/n for n in ('A.pbix','checks.json','input.xlsx','capture.json'))
        src.write_bytes(b'original')
        book.write_bytes(b'data')
        write(cfg, {'workbook':book.name,'modelContract':{'relationships':[self.rel]},
                    'checks':[{'name':'n','dax':'EVALUATE T','expected':[{'n':1,'m':None}], 'columnOrder':['n','m']}]})
        def query(file, checks, info):
            info.update(desktopVersion='2.155',model=self.tom)
            return [{'name':'n','columns':['n','m'],'rows':[{'n':1,'m':None}]}]
        with patch('scripts.pbip.verify._query', side_effect=query):
            report = verify_model(src, cfg, capture)
        self.assertTrue(report['passed'], report)
        def replay():
            write(capture, report)
            return verify_model(src, cfg, None, evidence=capture)
        self.assertTrue(replay()['passed'])
        self.tom['relationships'].clear()
        self.assertIn('关系缺失',replay()['modelErrors'][0])
        self.tom['relationships'].append(self.rel)
        report['checks'][0]['columns'].reverse()
        self.assertIn('列顺序',replay()['checks'][0]['errors'][0])
        report['checks'][0]['columns'].reverse()
        book.write_bytes(b'changed')
        self.assertFalse(replay()['passed'])

    def test_matrix_needs_two_selections_and_restore(self):
        seq = {'page':'p','visual':'m','slicers':{'a':'A','b':'B'},'expect':['136','2']}
        plan = {'matrix':seq}
        validate_detail(plan)
        selected = {'a':[],'b':[]}
        previous = {}
        for (_, action), cells, a, b in zip(matrix_states(seq), [['initial'],['A'],['136','2'],['A'],['wrong']],
                                           [0,1,1,1,0], [0,0,1,0,0]):
            frame = dict(action=action, selected={'a':['A']*a,'b':['B']*b},
                         detail={'m':dict(errors=[],scroll=False,cut=[],cells=cells)})
            args = (frame,{'page':'p'},plan,seq,selected,previous)
            if cells == ['wrong']:
                with self.assertRaisesRegex(ValueError,'清除'):
                    verify_detail(*args)
            else:
                verify_detail(*args)

    def test_scroll_and_forecast_need_visible_evidence(self):
        with self.assertRaisesRegex(ValueError, '可见单元格'):
            verify_detail({}, {'page':'p', 'visuals':{'v':'tableEx'}}, {'visibleOnly':['p/v']}, None, {}, {})
        data = dict(errors=[],scroll=True,cut=[],interval=False,forecast=['M0L1L2'])
        plan = {'forecasts':['p/v']}
        args = ({'detail':{'v':data}}, {'page':'p','forecast':{'v':{'ForecastLength':'2D'}}},plan,None,{}, {})
        with self.assertRaisesRegex(ValueError,'人工'):
            verify_detail(*args)
        plan['visibleOnly'] = ['p/v']
        with self.assertRaisesRegex(ValueError,'区间'):
            verify_detail(*args)
        data['interval'] = True
        verify_detail(*args)
