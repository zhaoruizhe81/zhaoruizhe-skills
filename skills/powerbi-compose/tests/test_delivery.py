import json
import shutil
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

from scripts.pbip.delivery import audit, pack, unpack
from scripts.pbip.fingerprints import fingerprint
from scripts.pbip.project import build
from scripts.pbip.readback import check
from scripts.pbip.spec import _load_spec
from scripts.pbip.verify import verify_model


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root / '原目录'
        shutil.copytree(Path(__file__).resolve().parents[1] / 'examples/sales', self.src)
        self.spec = self.src / 'spec.json'
        build(_load_spec(self.spec)[1], self.src)
        self.entry = self.src / 'SalesDemo.pbip'
        self.table = Path('SalesDemo.SemanticModel/definition/tables/Sales.tmdl')
        self.zip = self.root / '交接.zip'
        self.out = self.root / '新 目录.1'
        self.local = self.root / '本地 工作.2'
        self.pbix = self.src / 'SalesDemo.pbix'
        report = self.src / 'SalesDemo.Report'
        with ZipFile(self.pbix, 'w') as z:
            z.writestr('DataModel', b'test')
            for f in report.rglob('*.json'):
                z.write(f, 'Report/' + f.relative_to(report).as_posix())

    def evidence(self):
        cfg = self.src / 'checks.json'
        cfg.write_text(json.dumps({'spec': 'spec.json', 'checks': [
            {'name': '数量', 'dax': 'EVALUATE ROW("n",1813)', 'expected': [{'n': 1813}]}]}))
        capture = self.src / 'capture.json'

        def query(pbix, checks, meta):
            meta['desktopVersion'] = 'test'
            return [{'name': '数量', 'columns': ['n'], 'rows': [{'n': 1813}]}]

        with patch('scripts.pbip.verify._query', side_effect=query):
            report = verify_model(self.pbix, cfg, capture)
        self.assertTrue(report['passed'])
        run = self.src / 'run.json'
        run.write_text(json.dumps({'mode': 'verify', 'runVersion': 1, 'endedAt': 'test',
                                   'files': {**report['files'], 'verify': fingerprint(capture)}}))
        return dict(run=run, checks=cfg, spec=self.spec, include_data=True)

    def test_move_without_original_replay_and_rebind(self):
        options = self.evidence()
        original = (self.src / self.table).read_bytes()
        before = fingerprint(self.pbix)
        result = pack(self.zip, project=self.entry, **options)
        self.assertTrue(result['passed'], result)
        self.src.rename(self.root / '旧源已移走')
        result = unpack(self.zip, out=self.out, local=self.local)
        self.assertTrue(result['recheck']['passed'], result)
        self.assertEqual(result['csv']['data/sales.csv'], ['Sales'])
        self.assertEqual(fingerprint(self.out / 'report/SalesDemo.pbix'), before)
        self.assertEqual((self.out / 'project' / self.table).read_bytes(), original)
        self.assertIn(str((self.out / 'inputs/data/sales.csv').resolve()),
                      (self.local / self.table).read_text(encoding='utf8'))
        self.assertEqual(check(self.local / self.entry.name, self.out / 'inputs/spec.json'), ([], 8))
        build(_load_spec(self.out / 'inputs/spec.json')[1], self.local)
        self.assertTrue(audit(self.out)['passed'])

    def test_incomplete_csv_and_changed_pbix(self):
        self.assertTrue(pack(self.zip, **self.evidence())['passed'])
        unpack(self.zip, out=self.out)
        csv = self.out / 'inputs/data/sales.csv'
        csv.unlink()
        report = audit(self.out, local=self.local)
        self.assertIn('影响刷新表 Sales', str(report['errors']))
        self.assertFalse(self.local.exists())
        shutil.copyfile(self.src / 'data/sales.csv', csv)
        pbix = self.out / 'report/SalesDemo.pbix'
        with ZipFile(pbix, 'a') as z:
            z.writestr('Changed', b'changed')
        self.assertIn('SHA-256', str(audit(self.out)['errors']))
        # 即便替换交付清单中的摘要，原始采集报告仍须独立拒绝新文件。
        manifest = self.out / 'manifest.json'
        data = json.loads(manifest.read_text(encoding='utf8'))
        data['files']['report/SalesDemo.pbix'] = fingerprint(pbix)
        manifest.write_text(json.dumps(data))
        result = audit(self.out)
        self.assertFalse(result['recheck']['passed'])
        self.assertIn('pbix', str(result['errors']))

    def test_cache_without_data_and_explicit_source_consent(self):
        with self.assertRaisesRegex(ValueError, 'include-data'):
            pack(self.zip, spec=self.spec)
        result = pack(self.zip, pbix=self.pbix)
        self.assertNotIn('recheck', result)
        with ZipFile(self.zip) as z:
            self.assertEqual(set(z.namelist()), {'report/SalesDemo.pbix', 'README.md', 'manifest.json'})
        self.assertTrue(unpack(self.zip, out=self.out)['passed'])
        self.assertFalse(audit(self.out, local=self.local)['passed'])

    def test_manual_files_not_adopted_and_unrelated_files_excluded(self):
        visual = Path('SalesDemo.Report/definition/pages/p1/visuals/c1/visual.json')
        node = json.loads((self.src / visual).read_text(encoding='utf8'))
        node['custom'] = '保留手工修改'
        (self.src / visual).write_text(json.dumps(node))
        for name in ['.pbi/cache.abf', 'definition/credentials.json', 'logs/error.log',
                     'StaticResources/credentials.json', 'definition/temp.work/report.json']:
            file = self.src / 'SalesDemo.Report' / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(b'private')
        self.assertTrue(pack(self.zip, project=self.entry, spec=self.spec, include_data=True)['passed'])
        self.assertTrue(unpack(self.zip, out=self.out, local=self.local)['passed'])
        self.assertEqual((self.local / visual).read_bytes(), (self.src / visual).read_bytes())
        self.assertFalse((self.local / '.SalesDemo.pbipgen.json').exists())
        with ZipFile(self.zip) as z:
            self.assertNotIn(b'private', [z.read(n) for n in z.namelist()])

    def test_external_manual_query_and_original_paths_listed(self):
        file = self.src / self.table
        file.write_text(file.read_text(encoding='utf8').replace('Columns=', 'Extra=true, Columns='), encoding='utf8')
        old = file.read_bytes()
        failed = pack(self.zip, project=self.entry, spec=self.spec, include_data=True)
        self.assertFalse(failed['passed'])
        self.assertIn('手工 M', str(failed['errors']))
        self.assertFalse(self.zip.exists())
        info = pack(self.zip, project=self.entry)
        self.assertIn('sales.csv', str(info['project']['external']))
        self.assertEqual(file.read_bytes(), old)

    def test_custom_source_is_reported_without_fetching_or_collecting_it(self):
        doc = json.loads(self.spec.read_text(encoding='utf8'))
        doc.pop('csv')
        doc['m'] = 'Csv.Document(File.Contents("C:/original/sales.csv"))'
        self.spec.write_text(json.dumps(doc))
        result = pack(self.zip, spec=self.spec)
        self.assertTrue(result['passed'], result)
        self.assertIn('Sales 自定义 M', result['project']['external'])
        self.assertIn('C:/original/sales.csv', str(result['project']['external']))
        self.assertEqual(result['csv'], {})
        with ZipFile(self.zip) as z:
            self.assertFalse(any(k.endswith('.csv') for k in z.namelist()))

    def test_only_move_csv_root_never_change_relative_mapping(self):
        file = self.src / self.table
        original = file.read_text(encoding='utf8')
        old_path = str((self.src / 'data/sales.csv').resolve())
        for wrong in (r'D:\old\manual\sales.csv', r'D:\old\data\other.csv'):
            file.write_text(original.replace(old_path, wrong), encoding='utf8')
            result = pack(self.zip, project=self.entry, spec=self.spec, include_data=True)
            self.assertIn('原 CSV 路径', str(result['errors']))
            self.assertFalse(self.zip.exists())
        file.write_text(original.replace(old_path, r'D:\old\data\sales.csv'), encoding='utf8')
        self.assertTrue(pack(self.zip, project=self.entry, spec=self.spec, include_data=True)['passed'])

    def test_embedded_credentials_stop_publication_without_echoing_the_value(self):
        doc = json.loads(self.spec.read_text(encoding='utf8'))
        doc.pop('csv')
        for fragment in ('Password=synthetic-marker;', 'Authorization="Bearer synthetic-marker"',
                         '#"X-API-Key"="synthetic-marker"'):
            with self.subTest(fragment=fragment):
                doc['m'] = 'let config = [' + fragment + '] in config'
                self.spec.write_text(json.dumps(doc))
                result = pack(self.zip, spec=self.spec)
                self.assertFalse(result['passed'])
                self.assertIn('明文凭据', str(result['errors']))
                self.assertNotIn('synthetic-marker', str(result))
                self.assertFalse(self.zip.exists())

    def test_unrelated_file_rejected_even_if_added_to_inventory(self):
        self.assertTrue(pack(self.zip, pbix=self.pbix)['passed'])
        unpack(self.zip, out=self.out)
        extra = self.out / 'unrelated.log'
        extra.write_bytes(b'extra')
        manifest = self.out / 'manifest.json'
        data = json.loads(manifest.read_text(encoding='utf8'))
        data['files'][extra.name] = fingerprint(extra)
        manifest.write_text(json.dumps(data))
        self.assertIn('用途不一致', str(audit(self.out)['errors']))

    def test_spec_only_and_no_ownership_of_existing_directories(self):
        self.assertTrue(pack(self.zip, spec=self.spec, include_data=True)['passed'])
        with self.assertRaisesRegex(ValueError, '新'):
            pack(self.zip, pbix=self.pbix)
        self.out.mkdir()
        with self.assertRaises(FileExistsError):
            unpack(self.zip, out=self.out)
        self.out.rmdir()
        self.assertTrue(unpack(self.zip, out=self.out, local=self.local)['passed'])
        self.assertTrue((self.local / self.entry.name).is_file())
        self.assertFalse(audit(self.out, local=self.local)['passed'])
        self.assertTrue((self.local / self.entry.name).is_file())

    def test_paths_and_duplicate_members(self):
        for names in [['../outside'], ['C:/device'], ['/absolute'], ['x\\file'], ['a/CON.csv'],
                      ['a/b', 'a/B'], ['a', 'a/b'], ['a/b', 'a'], ['a/.pbi/key']]:
            with self.subTest(names=names), ZipFile(self.zip, 'w') as z:
                z.writestr('manifest.json', '{}')
                for name in names:
                    z.writestr(name, b'bad')
            with self.assertRaises(ValueError):
                unpack(self.zip, out=self.out)
            self.assertFalse(self.out.exists())
        with ZipFile(self.zip, 'w') as z:
            z.writestr('manifest.json', '{}')
            link = ZipInfo('link')
            link.external_attr = (stat.S_IFLNK | 0o777) << 16
            z.writestr(link, '../outside')
        with self.assertRaisesRegex(ValueError, 'ZIP'):
            unpack(self.zip, out=self.out)

    def test_run_mismatch_and_spec_escapes(self):
        options = self.evidence()
        (self.src / 'capture.json').write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError, 'verify'):
            pack(self.zip, **options)
        for name in ('../private.csv', '/private.csv', 'D:/private.csv', 'data/../private.csv'):
            self.spec.write_text(json.dumps({'table': 'Sales', 'csv': name}))
            with self.assertRaises(ValueError):
                pack(self.zip, spec=self.spec, include_data=True)
        self.assertFalse(self.zip.exists())

    def test_manifest_and_unlisted_files(self):
        self.assertTrue(pack(self.zip, pbix=self.pbix)['passed'])
        unpack(self.zip, out=self.out)
        (self.out / 'unexpected.txt').write_text('extra')
        self.assertIn('未登记', str(audit(self.out)['errors']))
        (self.out / 'manifest.json').write_text('{"files": {},"files": {}}')
        self.assertIn('重复', str(audit(self.out)['errors']))
