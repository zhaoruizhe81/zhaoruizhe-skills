import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from scripts.pbip import pbix
from scripts.pbip.cli import main
from scripts.pbip.differences import compare_reports
from scripts.pbip.fingerprints import fingerprint
from scripts.pbip.verify import verify_model
from scripts.pbip.visuals import lit


def visual(page, name='c1'):
    return f'Report/definition/pages/{page}/visuals/{name}/visual.json'


class RepairTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.src = self.root / '原件.pbix'
        self.out = self.root / '返修 1.1.pbix'
        self.config = self.root / 'patch.json'
        self.report = self.root / '返修 1.1.pbix.changes.json'
        self.put({'p1/c1': {'title': "O'Brien"}})
        self.node = {
            'name': 'c1', 'position': {'x': 8, 'y': 5, 'width': 210, 'height': 120},
            'visual': {'visualType': 'lineChart', 'visualContainerObjects': {'title': [{
                'properties': {'text': dict(lit("'旧标题'"), metadata=7), 'fontSize': lit('16D'), 'bold': lit('false'),
                               'custom': 123}, 'selector': {'id': 2}}]},
                'query': {'queryState': {role: {'projections': [{'field': {'Column': {
                    'Expression': {'SourceRef': {'Entity': 'T'}}, 'Property': 'x'}}, 'queryRef': 'T.x'}]}
                    for role in ('Category', 'Y')}},
                'objects': {'valueAxis': [{'properties': {'end': lit('100D'), 'other': 7}}]}},
            'manual': {'note': '保留', 'enabled': True},
        }
        with ZipFile(self.src, 'w') as z:
            z.writestr('DataModel', b'model')
            z.writestr('Report/StaticResources/pic.png', b'picture')
            z.writestr('Report/definition/report.json', '{}')
            z.writestr('Report/definition/pages/pages.json', '{"pageOrder":["p1","p2"]}')
            for name in ('p1', 'p2'):
                z.writestr(f'Report/definition/pages/{name}/page.json',
                           json.dumps(dict(name=name, width=800, height=600)))
                z.writestr(visual(name), json.dumps(self.node))
            z.writestr(visual('p2', 'manual'), json.dumps(dict(self.node, name='manual')))

    def put(self, obj):
        self.config.write_text(json.dumps(obj), encoding='utf-8')

    def cli(self, *options, title=False, failure=None):
        args = ['title', self.src, self.config, self.out] if title else ['patch', self.src, self.out, self.config]
        out, err = io.StringIO(), io.StringIO()
        with patch.object(sys, 'argv', ['pbipgen.py', *map(str, [*args, *options])]), \
                redirect_stdout(out), redirect_stderr(err):
            if failure:
                with self.assertRaises(SystemExit) as stop:
                    main()
                self.assertEqual(stop.exception.code, 1)
                self.assertIn(failure, err.getvalue())
                return
            main()
        return json.loads(out.getvalue())

    def native(self):
        with ZipFile(self.src, 'a') as z:
            z.writestr('Version', b'fixture')

    def test_preview_paths_values_no_desktop_or_writes(self):
        self.native()
        old = {p: fingerprint(p) for p in self.root.iterdir()}
        with patch.object(pbix, 'run_desktop') as run:
            r = self.cli('--preview')
            run.assert_not_called()
        self.assertEqual(old, {p: fingerprint(p) for p in self.root.iterdir()})
        self.assertTrue(r['desktopRequired'])
        self.assertEqual(r['changed'], 1)
        target, = r['targets']
        self.assertEqual((target['page'], target['visual']), ('p1', 'c1'))
        self.assertEqual(target['changes']['changed'], [{
            'path': '/pages/p1/visuals/c1/visual/visualContainerObjects/title/0/properties/text/expr/Literal/Value',
            'before': "'旧标题'", 'after': "'O''Brien'", 'category': 'title'}])

    def test_title_keeps_unspecified_styles_and_does_not_move_pages(self):
        self.put({'pages': [{'name': 'p1', 'visuals': [{'name': 'manual', 'title': '错页'}]}]})
        self.cli(title=True, failure='未匹配')
        self.put({'visuals': [{'name': 'c1', 'title': '3D'}]})
        view = self.cli('--preview', title=True)
        result = self.cli(title=True)
        self.assertEqual(view['targets'], result['targets'])
        self.assertEqual(result, json.loads(self.report.read_bytes()))
        changes = compare_reports(self.src, self.out)['changes']
        self.assertEqual(changes, view['targets'][0]['changes'])
        self.assertEqual([c['after'] for c in changes['changed']], ["'3D'"])

    def test_only_targeted_properties_and_repeating_is_byte_exact(self):
        before = self.src.read_bytes()
        order = {'sort': [{'direction': 'Descending', 'field': {'Column': {'Property': 'x'}}}]}
        self.put({'p1/c1': {'title': '新版', 'titleSize': 17, 'position': {'x': 11}, 'sort': order,
                            'xAxis': {'start': 2006, 'end': 2021}, 'yAxis': {'start': 0}}})
        view = self.cli('--preview')
        report = self.cli('--expect-sha256', view['files']['source']['sha256'])
        self.assertEqual(self.src.read_bytes(), before)
        self.assertEqual(report['files']['output'], fingerprint(self.out))
        self.assertEqual(compare_reports(self.src, self.out)['changes'], view['targets'][0]['changes'])
        with ZipFile(self.src) as src, ZipFile(self.out) as z:
            for path in src.namelist():
                if path != visual('p1'):
                    self.assertEqual(src.read(path), z.read(path))
            node = json.loads(z.read(visual('p1')))
            self.assertEqual(node['position'], dict(self.node['position'], x=11))
            self.assertEqual(node['manual'], self.node['manual'])
            v = node['visual']
            self.assertEqual(v['query']['sortDefinition'], order)
            self.assertEqual(v['objects']['valueAxis'][0]['properties'],
                             {'start': lit('0D'), 'end': lit('100D'), 'other': 7})
            self.assertEqual(v['objects']['categoryAxis'][0]['properties']['start'], lit('2006D'))
            title = v['visualContainerObjects']['title'][0]
            self.assertEqual(title['selector'], {'id': 2})
            self.assertEqual(title['properties']['text']['metadata'], 7)
            self.assertEqual(title['properties']['fontSize'], lit('17D'))
        self.src, self.out = self.out, self.root / '再次.pbix'
        self.assertEqual(self.cli()['changed'], 0)
        self.assertEqual(self.src.read_bytes(), self.out.read_bytes())

    def test_bar_chart_uses_physical_axes_and_retains_nested_style(self):
        v = self.node['visual']
        v['visualType'] = 'clusteredBarChart'
        v['objects']['categoryAxis'] = [{'properties': {'axisType': lit("'Categorical'")}}]
        title = v['visualContainerObjects']['title'][0]['properties']
        title['fontColor'] = {'solid': {'color': lit("'#112233'"), 'manual': 15}}
        with self.assertRaisesRegex(ValueError, '连续轴'):
            pbix.plan_visual(self.node, {'yAxis': {'start': 2000}}, 'p1', 'c1')
        updated, _ = pbix.plan_visual(self.node, {'xAxis': {'start': 2}, 'titleColor': '#abcdef',
                                     'yAxis': {'type': 'continuous', 'start': 2000}}, 'p1', 'c1')
        v = updated['visual']
        self.assertEqual(v['objects']['valueAxis'][0]['properties']['start'], lit('2D'))
        self.assertEqual(v['objects']['categoryAxis'][0]['properties'],
                         {'start': lit('2000D'), 'axisType': lit("'Scalar'")})
        self.assertEqual(v['visualContainerObjects']['title'][0]['properties']['fontColor'],
                         {'solid': {'color': lit("'#abcdef'"), 'manual': 15}})

    def test_check_position_before_export(self):
        self.native()
        with patch.object(pbix, 'run_desktop') as run:
            self.put({'p1/c1': {'position': {'x': 800}}})
            self.cli(failure='完全越界')
            self.put({'p1/c1': {'position': {'y': -1}}})
            self.assertIn('部分越界', self.cli('--preview')['targets'][0]['warnings'][0])
            run.assert_not_called()

    def test_before_conditions_and_invalid_options_stop_before_desktop(self):
        self.native()
        with patch.object(pbix, 'run_desktop') as run:
            self.cli('--expect-sha256', '0' * 64, failure='指纹')
            self.config.write_text('{"c1":{},"c1":{}}', encoding='utf-8')
            self.cli(failure='重复键')
            for obj, text in [({'expect': {'title': '过期'}, 'title': '新'}, '前提'),
                              ({'expect': {'position': {'x': 4}}, 'title': '新'}, '前提'),
                              ({'titleSize': True}, 'titleSize'), ({'position': {'width': 0}}, 'width'),
                              ({'position': {'x': float('inf')}}, 'position'),
                              ({'position': {'w': 120}}, 'position'), ({'yAxis': {'start': 120}}, 'start'),
                              ({'yAxis': {'start': 0}, 'objects': {'valueAxis': []}}, '冲突'),
                              ({'title': '新', 'vco': {'title': []}}, '冲突')]:
                with self.subTest(obj=obj):
                    self.put({'p1/c1': obj})
                    self.cli(failure=text)
            self.put({'p1/c1': {'expect': {'title': '旧标题', 'position': {'x': 8}}, 'title': '新'}})
            self.assertEqual(self.cli('--preview')['changed'], 1)
            run.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_output_collisions_do_not_start_desktop(self):
        self.native()
        with patch.object(pbix, 'run_desktop') as run:
            self.cli('--report', self.out, failure='冲突')
            self.cli('--report', self.config, failure='已存在')
            self.report.write_bytes(b'prior')
            self.cli('--preview', failure='已存在')
            self.out.write_bytes(b'prior')
            self.cli(failure='已存在')
            run.assert_not_called()
        self.assertEqual(self.report.read_bytes(), b'prior')
        self.assertEqual(self.out.read_bytes(), b'prior')

    def test_native_extra_edits_or_lost_resource_abort_publication(self):
        self.native()
        before = self.src.read_bytes()

        def desktop(path, action):
            target = path.with_suffix('.Report') / visual('p1').split('/', 1)[1]
            if action == 'pbip':
                cache = path.with_suffix('.SemanticModel') / '.pbi/cache.abf'
                cache.parent.mkdir(parents=True)
                cache.write_bytes(b'model')
                target.parent.mkdir(parents=True)
                target.write_text(json.dumps(self.node), encoding='utf-8')
            elif action == 'pbix':
                with ZipFile(self.src) as src, ZipFile(path.with_suffix('.pbix'), 'w') as dst:
                    for name in src.namelist():
                        raw = target.read_bytes() if name == visual('p1') else src.read(name)
                        if name == bad:
                            if name.endswith('.png'):
                                continue
                            raw = json.dumps({**json.loads(raw), 'manual': {'enabled': 1, 'note': '保留'}})
                        dst.writestr(name, raw)

        for bad in (visual('p2'), visual('p2', 'manual'), visual('p1'), 'Report/definition/report.json',
                    'Report/StaticResources/pic.png'):
            with self.subTest(bad=bad), patch.object(pbix, 'run_desktop', side_effect=desktop):
                self.cli(failure='增减' if bad.endswith('.png') else '回读不符')
                self.assertEqual(self.src.read_bytes(), before)
                self.assertEqual(set(self.root.iterdir()), {self.src, self.config})

    def test_racing_output_and_config_change_keep_other_writers_files(self):
        link = Path.hardlink_to

        def race(path, source):
            if path == self.out:
                path.write_bytes(b'other')
            link(path, source)

        with patch.object(Path, 'hardlink_to', race), self.assertRaises(OSError):
            pbix.repair_file('patch', self.src, self.out, self.config)
        self.assertFalse(self.report.exists())
        self.assertEqual(self.out.read_bytes(), b'other')
        self.out = self.root / 'retry.pbix'
        with patch.object(pbix, '_verify_definitions', side_effect=lambda *args: self.put({'other': {}})):
            self.cli(failure='输入变化')
        self.assertFalse(self.out.exists())

    def test_mandatory_checks_run_on_candidate_and_replay_against_final_bytes(self):
        checks = self.root / 'checks.json'
        checks.write_text(json.dumps({'checks': [{'name': 'n', 'dax': 'EVALUATE ROW("n",1)',
                                                  'expected': [{'n': 1}]}]}), encoding='utf-8')

        def query(path, queries, capture):
            self.assertNotEqual(path, self.src)
            self.assertFalse(self.out.exists())
            capture['desktopVersion'] = 'mock'
            return [{'name': 'n', 'columns': ['n'], 'rows': [{'n': count}]}]

        with patch('scripts.pbip.verify._query', side_effect=query):
            count = 2
            self.cli('--checks', checks, failure='未通过')
            self.assertFalse(self.report.exists())
            self.assertFalse(self.out.exists())
            count = 1
            result = self.cli('--checks', checks)
        evidence = self.root / 'capture.json'
        evidence.write_text(json.dumps(result['verification']), encoding='utf-8')
        self.assertTrue(verify_model(self.out, checks, evidence=evidence)['passed'])
        self.assertFalse(verify_model(self.src, checks, evidence=evidence)['passed'])
