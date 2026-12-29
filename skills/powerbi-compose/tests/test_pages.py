import json
import shutil
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from scripts.pbip.fingerprints import digest_file
from scripts.pbip.delivery import pack, unpack, audit
from scripts.pbip.page_driver import check_png, _guard
from scripts.pbip.pages import capture_pages, load_plan, _number
from scripts.pbip.spec import _load_spec
from scripts.pbip.verify import verify_model
from scripts.pbipgen import build


EXAMPLE = Path(__file__).resolve().parents[1] / 'examples/multitable'


def image(tone, solid=False):
    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data))
    first = bytes([tone]) * 96
    pixels = (b'\0' + first + (first if solid else bytes([255]) * 96)) * 40
    header = struct.pack('>IIBBBBB', 64, 40, 8, 2, 0, 0, 0)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header) + chunk(b'IDAT', zlib.compress(pixels)) + chunk(b'IEND', b'')


class PageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.pbix = self.root / '报表 1.2.pbix'
        self.out = self.root / 'pages'
        self.log = self.out / 'observations.json'
        self.plan = EXAMPLE / 'pages.json'
        self.config = EXAMPLE / 'checks.json'
        self.spec = EXAMPLE / 'spec.json'
        _, spec = _load_spec(self.spec)
        build(spec, self.root)
        self.source = self.root / 'MultiTableDemo.Report'
        self.page = self.source / 'definition/pages/p1'
        self.legend = []
        for i, file in enumerate(sorted(self.page.glob('visuals/*/visual.json'))):
            node = json.loads(file.read_text(encoding='utf-8'))
            self.legend.append(dict(id=node['name'], index=i, type=node['visual']['visualType']))
        self.index = {v['id']: v['index'] for v in self.legend}
        self.archive()
        self.tabs = [dict(name='第 1 页', hidden=False, index=0)]
        ctx = patch('scripts.pbip.pages.desktop_copy')
        self.launch = ctx.start()
        self.addCleanup(ctx.stop)
        self.driver = self.launch.return_value.__enter__.return_value
        self.driver.pages.return_value = self.tabs
        self.driver.frame.side_effect = self.frame
        self.states = {None: ('78.46 千', '351', 1), '旗舰': ('27.46 千', '120', 2),
                       '标准': ('51 千', '231', 3), '': ('78,460', '351', 1)}

    def archive(self):
        with ZipFile(self.pbix, 'w') as z:
            z.writestr('DataModel', b'test')
            for path in self.source.rglob('*.json'):
                z.write(path, 'Report/' + path.relative_to(self.source).as_posix())

    def frame(self, tab, path, action, index):
        if action is not None:
            self.assertEqual(index, self.index['sl_category'])
        amount, qty, tone = self.states[action]
        path.write_bytes(image(tone))
        reads = [dict(index=self.index['sl_category'], selected=[action] if action else [])]
        for k, value in [('c_qty', qty), ('c_total', amount)]:
            reads.append(dict(index=self.index[k], kind='card', values=[dict(value=value)]))
        detail = [dict(index=v['index'], errors=[], scroll=False, cut=[], cells=['区域',amount],
                       rows=[dict(headers=[], values=[1], total=False)]) for v in self.legend]
        return tab['name'], dict(size=[64, 40], legend=self.legend, detail=detail), reads

    def capture(self):
        return capture_pages(self.pbix, self.out, plan=self.plan, spec=self.spec)

    def verify(self):
        def query(path, checks, env):
            env['desktopVersion'] = 'test'
            return [{'name': c['name'], 'columns': list(c['expected'][0]), 'rows': c['expected']} for c in checks]
        with patch('scripts.pbip.verify._query', side_effect=query):
            return verify_model(self.pbix, self.config, self.root / 'capture.json', observations=self.log)

    def test_full_grid_pack_and_replay_in_new_directory(self):
        def frame(*args, full):
            self.assertEqual(full, ['mx_region'])
            display, shot, reads = self.frame(*args)
            grid = shot['detail'][self.index['mx_region']]
            grid.update(scroll=True, views=[dict(height=3, width=1, cells=[
                [1, 1, '区域', False], [2, 1, grid['cells'][1], False]]),
                dict(height=3, width=1, cells=[[3, 1, '南', False]])])
            return display, shot, reads

        self.driver.frame.side_effect = frame
        src = self.root / 'config'
        src.mkdir()
        plan = json.loads(self.plan.read_bytes())
        plan['fullTables'] = ['p1/mx_region']
        self.plan = src / 'plan.json'
        self.plan.write_text(json.dumps(plan))
        self.capture()
        cfg = json.loads(self.config.read_bytes())
        cfg.pop('spec', None)
        cfg.pop('requirements', None)
        cfg.update(pagePlan='plan.json', workbook='../book.xlsx')
        book = self.root / 'book.xlsx'
        book.write_bytes(b'workbook')
        self.config = src / 'checks.json'
        self.config.write_text(json.dumps(cfg))
        result = self.verify()
        self.assertTrue(result['passed'], result.get('pages'))
        self.assertEqual(result['pages']['fullTables'], ['p1/mx_region'])
        self.assertNotIn('visibleOnly', result['pages'])
        options = dict(pbix=self.pbix, checks=self.config, capture=self.root/'capture.json', observations=self.log)
        archive = self.root/'bundle.zip'
        with self.assertRaisesRegex(ValueError, 'include-data'):
            pack(archive, **options)
        self.assertTrue(pack(archive, include_data=True, **options)['passed'])
        book.unlink()
        shutil.rmtree(src)
        dest = self.root/'other'
        self.assertTrue(unpack(archive, out=dest)['passed'])
        self.assertTrue((dest/'inputs/pagePlan.json').exists())
        (dest/'inputs/workbook.xlsx').write_bytes(b'changed')
        self.assertFalse(audit(dest)['passed'])

    def test_no_body_or_only_totals_cannot_pass(self):
        from scripts.pbip.pages import page_issues
        doc = self.capture()
        data = doc['pageEvidence']['frames'][0]['detail']['mx_region']
        data['rows'][0]['total'] = True
        self.assertIn('数据行', str(page_issues(doc, self.out, self.pbix)))
        del data['rows']
        data['cells'] = ['区域', '金额']
        self.assertIn('数据行', str(page_issues(doc, self.out, self.pbix)))
        data['index'] = 999
        self.assertIn('编号', str(page_issues(doc, self.out, self.pbix)))

    def test_actual_values_by_id_clear_and_missing_png_does_not_erase_dax(self):
        before = digest_file(self.pbix)
        doc = self.capture()
        self.assertEqual(doc['pageEvidence']['errors'], [])
        self.assertEqual([s['actual']['p1/c_total'] for s in doc['steps']], [78460, 27460, 51000, 78460])
        self.assertEqual(digest_file(self.pbix), before)
        self.assertEqual(self.verify()['summary']['通过'], 14)
        for mutation in ('missing', 'replaced'):
            path = self.out / '002.png'
            if mutation == 'missing':
                path.unlink()
            else:
                path.write_bytes(image(19))
            r = verify_model(self.pbix, self.config, observations=self.log, evidence=self.root / 'capture.json')
            self.assertFalse(r['passed'])
            self.assertEqual(r['summary']['需人工确认'], 8)
            self.assertEqual(r['pages']['status'], '待验')
            self.assertEqual(len(r['checks']), 3)
            self.assertTrue(all(c['passed'] for c in r['checks']))

    def test_wrong_page_and_occupied_directory(self):
        self.tabs[0]['name'] = '另一页'
        self.assertIn('页签', str(self.capture()['pageEvidence']['errors']))
        self.driver.frame.assert_not_called()
        self.assertRaises(FileExistsError, self.capture)

    def test_wrong_image_tab_and_stale_visual_index(self):
        def stale(*args):
            _, shot, reads = self.frame(*args)
            return '另一页', shot, reads
        self.driver.frame.side_effect = stale
        self.assertIn('截图页错误', str(self.capture()['pageEvidence']['errors']))
        self.driver.frame.side_effect = self.frame
        self.out = self.root / 'stale'
        self.log = self.out / 'observations.json'
        doc = self.capture()
        doc['pageEvidence']['frames'][1]['visualIndex'].pop('c_qty')
        self.log.write_text(json.dumps(doc), encoding='utf-8')
        report = self.verify()
        self.assertIn('视觉索引', str(report['pages']['errors']))
        self.assertEqual(report['summary']['通过'], 6)

    def test_broken_pbix_retains_diagnostic_without_launch(self):
        self.pbix.write_bytes(b'broken')
        result = self.capture()
        self.assertIn('BadZipFile', str(result['pageEvidence']['errors']))
        self.assertEqual(json.loads(self.log.read_text(encoding='utf-8')), result)
        self.launch.assert_not_called()

    def test_missing_page_does_not_start_desktop(self):
        data = json.loads(self.spec.read_text(encoding='utf-8'))
        data['pages'].append(dict(name='missing'))
        self.spec = self.root / 'spec.json'
        self.spec.write_text(json.dumps(data))
        self.assertEqual(self.capture()['pageEvidence']['pages'][-1]['status'], '缺失')
        self.launch.assert_not_called()

    def test_hidden_page_optional_and_duplicate_image_rejected(self):
        page = shutil.copytree(self.page, self.page.parent / 'p2')
        for file, extra in [(page / 'page.json', dict(name='p2', displayName='隐藏', visibility='HiddenInViewMode')),
                            (page.parent / 'pages.json', dict(pageOrder=['p1', 'p2']))]:
            node = json.loads(file.read_text(encoding='utf-8'))
            file.write_text(json.dumps({**node, **extra}))
        self.archive()
        self.tabs.append(dict(index=1, name='隐藏', hidden=True))
        result = capture_pages(self.pbix, self.out)['pageEvidence']
        self.assertFalse(result['errors'])
        self.assertEqual(result['pages'][1]['status'], '跳过')
        plan = self.root / 'hidden.json'
        plan.write_text('{"includeHidden":["p2"]}')
        result = capture_pages(self.pbix, self.root / 'both', plan=plan)['pageEvidence']
        self.assertIn('重复画面', str(result['errors']))

    def test_wrong_clear_and_wrong_selection_fail_even_before_dax(self):
        self.states[''] = ('27.46 千', '120', 4)
        self.assertIn('未恢复', str(self.capture()['pageEvidence']['errors']))
        def wrong(*args):
            display, shot, reads = self.frame(*args)
            reads[0]['selected'] = ['其他']
            return display, shot, reads
        self.driver.frame.side_effect = wrong
        self.out = self.root / 'other'
        self.assertIn('选中项', str(self.capture()['pageEvidence']['errors']))

    def test_failed_driver_keeps_diagnostics_and_dax(self):
        self.driver.frame.side_effect = RuntimeError('画布未稳定')
        self.assertIn('画布未稳定', str(self.capture()['pageEvidence']['errors']))
        report = self.verify()
        self.assertFalse(report['passed'])
        self.assertEqual(report['summary']['通过'], 6)
        self.assertEqual(len(report['pending']), 8)

    def test_ambiguous_visual_or_page_names_are_rejected(self):
        self.legend[0]['id'] = self.legend[1]['id']
        self.assertIn('标识', str(self.capture()['pageEvidence']['errors']))
        self.assertRaises(ValueError, _number, '1,23 千')
        self.assertEqual(_number('12.3%'), .123)
        plan = self.root / 'bad.json'
        data = load_plan(self.plan)
        data['sequence']['select'].append('初始')
        plan.write_text(json.dumps(data))
        self.assertRaises(ValueError, load_plan, plan)

    def test_reject_pure_color_corruption_and_wrong_dimensions(self):
        try:
            import PIL.Image
        except ImportError:
            self.skipTest('像素检测随 Windows 采集端安装 Pillow')
        file = self.root / 'shot.png'
        for n in (0, 128, 255):
            file.write_bytes(image(n, solid=True))
            self.assertRaisesRegex(ValueError, '纯色', check_png, file, [64, 40])
        file.write_bytes(image(4))
        check_png(file, [64, 40])
        self.assertRaisesRegex(ValueError, '尺寸', check_png, file, [40, 64])
        file.write_bytes(image(4)[:45])
        with self.assertRaises((ValueError, OSError)):
            check_png(file, [64, 40])

    def test_guard_must_see_settled_unblocked_correct_tab(self):
        from unittest.mock import MagicMock
        session, package = MagicMock(), MagicMock()
        with patch.dict('sys.modules', {'pbidriver': package}):
            cli = package.cli
            session.report.evaluate.return_value = True
            self.assertRaisesRegex(ValueError, '模态弹窗', _guard, session)
            session.report.evaluate.return_value = False
            cli.settle.return_value = {'settled': False}
            self.assertRaisesRegex(ValueError, '未稳定', _guard, session)
            cli.settle.return_value = {'settled': True}
            cli.collect_alerts.return_value = {'dialogs': [{'text': '加载'}]}
            self.assertRaisesRegex(ValueError, '弹窗', _guard, session)
            cli.collect_alerts.return_value = {}
            session.report.evaluate.side_effect = [False, True, False, False, [{'index': 1, 'selected': True}]]
            self.assertRaisesRegex(ValueError, '加载指示', _guard, session)
            self.assertRaisesRegex(ValueError, '选中页', _guard, session, 0)
