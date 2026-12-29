import io
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

from scripts.check import check
from scripts.pbip.pbix import inspect_pbix
from scripts.pbipgen import _load_spec, build, validate


ROOT = Path(__file__).resolve().parents[1]


def card(name='a', **props):
    return dict(name=name, type='card', values='Sales[销售额合计]', **props)


class LayoutTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.file = self.root / 'sample.json'
        self.spec = _load_spec(ROOT / 'examples/sales/spec.json')[1]
        self.page = self.spec['pages'][0]
        self.out = self.root / 'report'
        self.project = self.out / 'SalesDemo.pbip'
        self.pages = self.out / 'SalesDemo.Report/definition/pages'

    def generate(self, *visuals):
        if visuals:
            self.page['visuals'] = list(visuals)
        self.file.write_text(json.dumps(self.spec), encoding='utf-8')
        build(self.spec, self.out)

    def cli(self, script, *args, code):
        run = subprocess.run([sys.executable, '-B', ROOT / 'scripts' / script, *args],
                             cwd=self.root, capture_output=True, text=True)
        output = run.stdout + run.stderr
        self.assertNotIn('Traceback', output)
        self.assertEqual(run.returncode, code, output)
        return output

    def test_canvas_edges_and_defaults(self):
        self.spec['pages'] = [{'visuals': [card(x=880, y=520)]}]
        page = self.spec['pages'][0]
        self.assertEqual(validate(self.spec), ([], []))
        for props in [dict(x=3000), dict(x=1280), dict(y=720), dict(x=-400), dict(y=-200)]:
            with self.subTest(props=props):
                page['visuals'] = [card(**props)]
                errors, warnings = validate(self.spec)
                self.assertIn('p1/a: 完全越界', str(errors))
                self.assertFalse(warnings)
        for props in [dict(x=-1), dict(y=-1), dict(y=521), dict(x=1200, w=200)]:
            with self.subTest(props=props):
                page['visuals'] = [card(**props)]
                errors, warnings = validate(self.spec)
                self.assertFalse(errors)
                self.assertIn('部分越界', str(warnings))
        self.assertIn('可见范围 x=1200, y=0, w=80', str(warnings))
        page.update(width=1400, height=200)
        self.assertEqual(validate(self.spec), ([], []))

    def test_strict_preflight_and_disk_canvas(self):
        self.page['visuals'] = [card(x=1200, w=200)]
        self.file.write_text(json.dumps(self.spec), encoding='utf-8')
        args = ['pbipgen.py', 'gen', self.file, '--out', self.out]
        self.assertIn('部分越界', self.cli(*args, '--strict', code=1))
        self.assertFalse(self.out.exists())
        self.assertIn('部分越界', self.cli(*args, code=0))
        self.assertIn('部分越界', self.cli('check.py', self.project, code=0))
        self.assertIn('部分越界', self.cli('check.py', self.project, '--strict', code=1))
        file = self.pages / 'p1/page.json'
        data = json.loads(file.read_bytes())
        file.write_text(json.dumps(dict(data, width=1200)), encoding='utf-8')
        for spec in [None, self.file]:
            self.assertIn('p1/a: 完全越界', str(check(self.project, spec)[0]))
        file.write_text(json.dumps(dict(data, width=1400)), encoding='utf-8')
        self.cli('check.py', self.project, '--strict', code=0)

    def test_readback_rejects_missing_or_invalid_position(self):
        self.generate(card())
        path = self.pages / 'p1/visuals/a/visual.json'
        v = json.loads(path.read_bytes())
        for changes in [{'height': 0}, {'width': -1}, {'x': True}, {'y': '1'}, {'x': float('inf')}]:
            with self.subTest(changes=changes):
                path.write_text(json.dumps(dict(v, position={**v['position'], **changes})), encoding='utf-8')
                self.assertIn('p1/a: position', str(check(self.project)[0]))
        del v['position']
        path.write_text(json.dumps(v), encoding='utf-8')
        self.assertIn('p1/a: position', str(check(self.project)[0]))

    def test_overlap_only_on_visible_area_of_same_page(self):
        self.page['visuals'] = [card(x=-20), card('b', x=380), card('c', y=200)]
        self.spec['pages'].append({'visuals': [card('b', x=380)]})
        _, warnings = validate(self.spec)
        self.assertEqual(len(warnings), 1, warnings)
        self.page['visuals'][1].update(x=-5, y=190, h=10)
        self.assertIn('p1/a 与 p1/b: 相互遮挡风险，交叠范围 x=0, y=190, w=380, h=10',
                      validate(self.spec)[1])

    def test_fractional_edges_survive_json_round_trip(self):
        self.page['width'] = 400.3
        self.generate(card(x=.1, w=.2), card('b', x=.3, w=400))
        self.assertEqual(validate(self.spec), ([], []))
        warnings = []
        self.assertEqual(check(self.project, warnings=warnings), ([], 2))
        self.assertFalse(warnings)
        self.page.update(width=.3, visuals=[card(x=.1, w=.2)])
        self.assertEqual(validate(self.spec), ([], []))

    def test_pair_exception_preserves_other_conflicts(self):
        background = dict(name='bg', type='shape', shapeType='rectangle', w=900, h=700)
        line = dict(name='sep', type='shape', h=5)
        self.generate(background, card(allowOverlapWith=['b']), line, card('b'), card('c'))
        errors, warnings = validate(self.spec)
        self.assertFalse(errors)
        self.assertEqual(len(warnings), 2, warnings)
        self.assertIn('p1/a 与 p1/c: 完全重合', str(warnings))
        self.assertIn('p1/b 与 p1/c: 完全重合', str(warnings))
        issues = []
        self.assertEqual(check(self.project, self.file, warnings=issues), ([], 5))
        self.assertEqual(issues, warnings)
        issues = []
        check(self.project, warnings=issues)
        self.assertEqual(len(issues), 3)
        self.page['visuals'] = [card(), background]
        self.assertIn('交叠范围', str(validate(self.spec)[1]))

    def test_bad_overlap_exception(self):
        for value in ['b', True, ['a'], ['missing'], [{}]]:
            self.page['visuals'] = [card(allowOverlapWith=value), card('b')]
            self.assertIn('p1/a: allowOverlapWith', str(validate(self.spec)[0]))

    def test_finance_title_and_sales_table(self):
        finance = _load_spec(ROOT / 'examples/finance/spec.json')[1]
        self.assertEqual(validate(finance), ([], []))
        self.assertEqual(validate(self.spec), ([], []))
        finance['pages'][0]['visuals'][2].update(w=200, h=105, showCategoryLabel=True)
        errors, warnings = validate(finance)
        self.assertFalse(errors)
        for message in ['p1/c3: 卡片标题可能换行或截断', '类别标签与标题重复']:
            self.assertIn(message, str(warnings))
        v5 = self.page['visuals'][-1]
        v5['w'] = 120
        self.generate()
        issues = []
        self.assertEqual(check(self.project, self.file, warnings=issues), ([], 8))
        self.assertEqual(issues, validate(self.spec)[1])
        self.assertIn('p1/v5: 表格列宽可能不足（3 列', str(issues))

    def test_contrast_requires_known_opaque_colors(self):
        v = card(title='销售', titleColor='#FFFFFF', backgroundColor='#F8F8F8')
        text = dict(name='t', type='textbox', text='文字', color='#FFFFFF', x=500, backgroundColor='#FFFFFF')
        self.generate(v, text)
        warnings = []
        self.assertEqual(check(self.project, self.file, warnings=warnings), ([], 2))
        self.assertEqual(validate(self.spec), ([], warnings))
        self.assertIn('p1/a: 标题对比度低', str(warnings))
        self.assertIn('p1/t: 文本框对比度低', str(warnings))
        text.pop('backgroundColor')
        v['backgroundColor'] = '#000000'
        self.assertEqual(validate(self.spec), ([], []))
        v['backgroundColor'] = 'white'
        self.assertIn('backgroundColor', str(validate(self.spec)[0]))
        path = self.pages / 'p1/visuals/a/visual.json'
        node = json.loads(path.read_bytes())
        props = node['visual']['visualContainerObjects']['background'][0]['properties']
        props['transparency']['expr']['Literal']['Value'] = '50D'
        path.write_text(json.dumps(node), encoding='utf-8')
        warnings = []
        self.assertIn('.background', str(check(self.project, self.file, warnings=warnings)[0]))
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn('p1/t', warnings[0])

    def test_pbix_uses_archived_positions_and_styles(self):
        self.generate(card(title='销售额合计', titleSize=16), card('b', x=500))
        path = self.pages / 'p1/visuals/a/visual.json'
        node = json.loads(path.read_bytes())
        node['position'].update(width=60, x=490)
        node['visual']['objects']['categoryLabels'][0]['properties']['show']['expr']['Literal']['Value'] = 'true'
        archive = self.root / 'test.pbix'
        for x in [490, 3000]:
            node['position']['x'] = x
            with zipfile.ZipFile(archive, 'w') as z:
                for f in self.pages.rglob('*.json'):
                    z.writestr('Report/definition/pages/' + f.relative_to(self.pages).as_posix(),
                               json.dumps(node) if f == path else f.read_bytes())
            with redirect_stdout(io.StringIO()) as output:
                if x == 3000:
                    with self.assertRaisesRegex(ValueError, 'p1/a: 完全越界'):
                        inspect_pbix(archive, self.file)
                else:
                    inspect_pbix(archive, self.file)
                    for msg in ['卡片标题', '类别标签与标题重复', '交叠范围']:
                        self.assertIn(msg, output.getvalue())


if __name__ == '__main__':
    unittest.main()
