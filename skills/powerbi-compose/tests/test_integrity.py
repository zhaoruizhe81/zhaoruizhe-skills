import json
import shutil
import tempfile
import unittest
from datetime import datetime
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import Mock, patch

from scripts.pbip.excel import import_excel
from scripts.pbip.extend import extend, _check_graph
from scripts.pbip.grid import verify_grid
from scripts.pbip.inspection import inspect_structure
from scripts.pbip.page_detail import validate_detail, verify_detail
from scripts.pbip.page_driver import Driver
from scripts.pbip.project import build
from scripts.pbip.readback import check
from scripts.pbip.recalc import recalculate
from scripts.pbip.spec import _load_spec
from scripts.pbip.verify import _load_checks, _result, verify_model


def write(path, data):
    path.write_text(json.dumps(data), encoding='utf-8')
    return path


class IntegrityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def test_existing_relationship_and_different_entry_name(self):
        _, spec = _load_spec(Path(__file__).resolve().parents[1]/'examples/multitable/spec.json')
        build(spec, self.root)
        entry = (self.root/'MultiTableDemo.pbip').rename(self.root/'改名.pbip')
        doc = json.loads(entry.read_bytes())
        doc['artifacts'][0]['report']['path'] = '.\\MultiTableDemo.Report'
        write(entry, doc)
        self.assertFalse(inspect_structure(entry)['errors'])
        duplicate = {**spec['relationships'][2], 'name':'alias'}
        delta = write(self.root/'delta.json', {'relationships':[duplicate]})
        dest = self.root/'new'
        with self.assertRaisesRegex(ValueError, '端点重复'):
            extend(entry, delta, dest)
        self.assertFalse(dest.exists())
        write(delta, {'tables':[dict(name='新增', columns=[dict(name='数', type='int')], rows=[{'数':1}])]})
        extend(entry, delta, dest)
        self.assertTrue((dest/'MultiTableDemo.SemanticModel/definition/tables/新增.tmdl').exists())
        self.assertFalse((self.root/'MultiTableDemo.SemanticModel/definition/tables/新增.tmdl').exists())
        self.assertFalse(inspect_structure(dest/entry.name)['errors'])

    def test_merged_filter_paths(self):
        def edge(a, b, **opts):
            return {'name':a+b, 'from':(b,a), 'to':(a,'id'), **opts}
        base = [edge('A','B',both=True), edge('B','C')]
        _check_graph(base+[edge('A','C',inactive=True)])
        for extra in (edge('C','A'), edge('A','C')):
            with self.assertRaisesRegex(ValueError, '第二条'):
                _check_graph(base+[extra])

    def test_old_root_only_equivalent_for_same_file_and_same_m(self):
        src = self.root/'新目录'
        shutil.copytree(Path(__file__).resolve().parents[1]/'examples/sales', src)
        spec = src/'spec.json'
        build(_load_spec(spec)[1], self.root)
        table = self.root/'SalesDemo.SemanticModel/definition/tables/Sales.tmdl'
        old = self.root/'旧目录'
        try:
            old.symlink_to(src, target_is_directory=True)
        except OSError:
            self.skipTest('当前用户没有目录链接权限')
        alias = table.read_text(encoding='utf-8').replace(str(src), str(old))
        self.assertIn(str(old), alias)
        table.write_text(alias, encoding='utf-8')
        entry = self.root/'SalesDemo.pbip'
        self.assertEqual(check(entry,spec), ([],8))
        table.write_text(alias.replace('Csv.Document','Csv.Other'), encoding='utf-8')
        self.assertTrue(check(entry,spec)[0])
        old.unlink()
        shutil.copytree(src,old)
        table.write_text(alias,encoding='utf-8')
        self.assertTrue(check(entry,spec)[0])

    def test_empty_only_for_declared_filtered_steps_and_exact_headers(self):
        matrix = dict(page='p', visual='m', slicers={'a':'甲','b':'乙'}, expect=['7'])
        rule = dict(steps=['选择 A'], headers=['产品','数量'])
        plan = dict(matrix=matrix, expectedEmpty={'t':rule})
        validate_detail(plan)
        page = dict(page='p', visuals={'m':'pivotTable','t':'tableEx'})
        empty = dict(cells=['产品','数量'], rows=[], errors=[], cut=[], scroll=False)
        row = dict(headers=[], values=[2], total=False)
        actual = dict(empty, cells=['产品','数量','7'], rows=[row])

        def check(step, table):
            frame = dict(step=step, action=None, selected={'a':['甲'],'b':[]}, detail={'m':actual,'t':table})
            verify_detail(frame, page, plan, matrix, frame['selected'].copy(), {})

        check('选择 A', empty)
        check('初始', actual)
        for step, table in [('选择 A', actual), ('选择 A', dict(empty,cells=['产品'])),
                            ('清除 A', empty), ('初始', dict(actual, rows=[dict(row,total=True)])),
                            ('初始', dict(actual,cells=['产品','数量','选择行']))]:
            with self.assertRaises(ValueError):
                check(step, table)
        for invalid in (dict(plan, fullTables=['p/t']), dict(plan, expectedEmpty={'m':rule}),
                        dict(plan, expectedEmpty={'t':dict(rule,steps=['初始'])})):
            with self.assertRaises(ValueError):
                validate_detail(invalid)

    def test_grid_holes_conflicts_and_clipping(self):
        first = dict(height=3,width=1,cells=[[1,1,'列',False],[2,1,'甲',False]])
        def verify(tail):
            return verify_grid(dict(cells=['列','甲'], views=[first, dict(first,cells=tail)]))
        self.assertEqual(verify([[3,1,'乙',False]])[3,1], '乙')
        for tail in ([[2,1,'甲',False]], [[2,1,'乙',False]], [[3,1,'乙',True]], [[4,1,'乙',False]]):
            with self.assertRaises(ValueError):
                verify(tail)

    @patch('scripts.pbip.page_driver.time.sleep')
    def test_startup_retries_are_bounded_and_do_not_repeat_owner_errors(self, sleep):
        process = Mock()
        process.poll.return_value = None
        driver = Driver(process,1,None)
        driver._pages = Mock(side_effect=[ConnectionResetError(),TimeoutError(),['page']])
        self.assertEqual(driver.pages(), ['page'])
        self.assertEqual(driver.startup_retries, ['ConnectionResetError','TimeoutError'])
        for exc, count in ((TimeoutError,3), (ValueError,1)):
            driver._pages = Mock(side_effect=exc)
            with self.assertRaises(exc):
                driver.pages()
            self.assertEqual(driver._pages.call_count, count)

    def test_amount_and_ratio_tolerances_and_replay(self):
        query = dict(name='q',dax='DAX',expected=[dict(amount=1e9,ratio=0.1)],
                     columnTolerance=dict(amount=dict(absTol=0.005),ratio=dict(relTol=0.01)))
        raw = dict(name='q',columns=['amount','ratio'],rows=[dict(amount=1e9+1,ratio=0.1005)])
        self.assertFalse(_result(query,raw,False)['passed'])
        raw['rows'][0]['amount'] = 1e9+0.005
        saved = _result(query,raw,False)
        self.assertTrue(_result(query,saved,True)['passed'])
        saved['columnTolerance'] = {}
        with self.assertRaises(ValueError):
            _result(query,saved,True)
        for rule in ({'unknown':{'absTol':0}}, {'amount':{}}, {'amount':{'relTol':1}}):
            query['columnTolerance'] = rule
            with self.assertRaises(ValueError):
                _load_checks(write(self.root/'checks.json',dict(checks=[query])))

    @unittest.skipUnless(find_spec('openpyxl'), '需 openpyxl')
    def test_excel_import_trace_recalc_and_stale_evidence(self):
        from openpyxl import Workbook
        book = Workbook()
        sheet = book.active
        sheet.title = '销售'
        sheet.append(['说明'])
        sheet.append(['日期','收入'])
        sheet.append([datetime(2026,1,1),12.55])
        sheet.append([])
        sheet.append([datetime(2026,1,2),0.45])
        dim = book.create_sheet('目标')
        dim.append(['值'])
        dim.append([20])
        path = self.root/'数据.xlsx'
        book.save(path)
        mapping = dict(workbook=path.name,tables=[dict(name='T',sheet='销售',header=2,columns=[
            dict(source='收入',name='amount',type='double'),dict(source='日期',name='day',type='date')]),
            dict(name='D',sheet='目标',columns=[dict(source='值',name='target',type='int')])])
        spec = write(self.root/'mapping.json',mapping)
        out = self.root/'csv'
        self.assertEqual(import_excel(spec,out)['rows'], {'T':2,'D':1})
        self.assertIn('12.55,2026-01-01',(out/'001.csv').read_text(encoding='utf-8-sig'))
        plan = write(self.root/'plan.json',dict(queries=dict(q=dict(table='T',values=dict(n=dict(sum='amount'))))))
        query = dict(name='q',dax='DAX',expected=[dict(n=13.0)],columnTolerance=dict(n=dict(absTol=0.005)))
        cfg = write(self.root/'checks.json',dict(workbook=path.name,checks=[query]))
        pbix = self.root/'report.pbix'
        pbix.write_bytes(b'report')
        capture = self.root/'capture.json'
        def query_data(path,checks,meta):
            meta['desktopVersion'] = 'test'
            return [dict(name='q',columns=['n'],rows=[dict(n=13.004)])]
        with patch('scripts.pbip.verify._query',side_effect=query_data):
            self.assertTrue(verify_model(pbix,cfg,capture)['passed'])
        def compare():
            return recalculate(spec,plan,checks=cfg,pbix=pbix,capture=capture)
        result = compare()
        self.assertTrue(result['passed'],result['errors'])
        self.assertEqual(result['excel']['T']['sourceRows'],[3,5])
        self.assertIn('销售 第 5 行',str(result['queries']))
        dim['A2'] = 21
        book.save(path)
        self.assertEqual(compare()['desktop']['status'],'证据无效')
        sheet['B3'] = '=1+2'
        book.save(path)
        with self.assertRaisesRegex(ValueError,'B3'):
            import_excel(spec,self.root/'bad')
        self.assertFalse((self.root/'bad').exists())
        sheet['A2'] = '收入'
        book.save(path)
        with self.assertRaisesRegex(ValueError,'重名'):
            import_excel(spec,self.root/'bad')
