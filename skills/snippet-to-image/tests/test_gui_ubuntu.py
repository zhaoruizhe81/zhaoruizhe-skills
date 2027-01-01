import json
import unittest
from pathlib import Path

from scripts.batch import batch_items
from scripts.cli import make_parser
from scripts.commands.render import manifest_requests
from scripts.core.plan import make_plans
from workspace_case import WorkspaceCase


class UbuntuGui(WorkspaceCase, unittest.TestCase):
    def ubuntu(self, view, *args):
        return self.page('--app', 'ubuntu', '--view', view, *args)

    def test_terminal_defaults_to_workspace_and_none_preserves_document_prompt(self):
        for args in [(), ('--view', 'terminal')]:
            with self.subTest(args=args):
                flags = ('--app', 'ubuntu', '--command', 'pwd', '--text', '/home/admin', *args)
                self.assertEqual(self.plan(*flags).frame, 'workspace')
                plan = self.plan(*flags, '--frame', 'none')
                self.assertIsNone(plan.spec.template)
                self.assertEqual(plan.prompt, 'admin@ubuntu:~$ pwd')
                self.assertEqual(plan.boundary, 'ink')
        for frame in ('workspace', 'session'):
            plan = self.plan('--app', 'ubuntu', '--view', 'terminal', '--frame', frame, '--text', 'ok')
            self.assertEqual(plan.ui_os, 'linux')
            self.assertEqual(plan.spec.template.folder, 'ubuntu')

    def test_desktop_local_art_and_clock(self):
        with self.ubuntu('desktop', '--locale', 'en-US', '--ui-os', 'linux', '--ui-version', '22.04',
                         '--text', '{"time":"Apr 21  11:30"}') as page:
            self.assertEqual(page.locator('.clock').inner_text(), 'Apr 21  11:30')
            self.assertEqual(page.locator('.activities').inner_text(), 'Activities')
            self.assertEqual(page.locator('.filename').inner_text(), 'Home')
            self.assertGreater(page.locator('.dock .icon').count(), 6)
            self.assertTrue(page.locator('.wallpaper use').is_visible())
            self.assertEqual(page.locator('#workspace').bounding_box()['height'], 720)
        with self.ubuntu('desktop', '--frame', 'none', '--width', '480') as page:
            self.assertFalse(page.locator('.topbar,.dock').count())
            self.assertTrue(page.locator('.wallpaper').is_visible())

    def test_terminal_prompt_ansi_and_restored_tab(self):
        with self.ubuntu('terminal', '--frame', 'workspace', '--os', 'linux', '--width', '680',
                         '--tabs', 'a,b,c,d,e,f,g,h', '--active-tab', '8', '--username', 'lin',
                         '--cwd', '/home/lin/lab', '--command', 'echo "$PWD"', '--rows', '3',
                         '--text', 'old\r\033[2K\033[32m/home/lin/lab\033[0m\n完成', '--box', '完成') as page:
            self.assertTrue(page.locator('.dock .running').is_visible())
            active = page.locator('.tab.active')
            self.assertEqual(active.inner_text(), 'h')
            self.assertLessEqual(active.bounding_box()['x'] + active.bounding_box()['width'],
                                 page.locator('.search').bounding_box()['x'] + 1)
            rows = page.locator('.xterm-rows')
            content = rows.inner_text().replace('\xa0', ' ')
            self.assertIn('lin@ubuntu:~/lab$ echo "$PWD"', content)
            self.assertNotIn('old', content)
            self.assertIn('/home/lin/lab', content)
            self.assertIn('完成', content)
            self.assertTrue(page.locator('.xterm-fg-2').count())
            self.assertAlmostEqual(page.locator('.mark').bounding_box()['height'], rows.bounding_box()['height'] / 3,
                                   delta=1)
        with self.ubuntu('terminal', '--frame', 'session', '--rows', '2', '--text', 'first\nsecond\nthird') as page:
            self.assertFalse(page.locator('.desktop,.dock').count())
            self.assertTrue(page.locator('.tabs').is_visible())
            self.assertNotIn('first', page.locator('.xterm-rows').inner_text())

    def test_files_are_labels_only_and_selection_is_exact(self):
        scene = {'path': '/not/a/real/location', 'files': ['tmp/', '<img src=x>',
                  {'name': 'plot.py', 'size': '22 kB', 'modified': '10:04'}], 'selected': 'tmp'}
        with self.ubuntu('files', '--text', json.dumps(scene), '--panel', 'list', '--node', 'plot.py',
                         '--width', '480') as page:
            self.assertEqual(page.locator('.crumb').all_inner_texts(), ['/', 'not', 'a', 'real', 'location'])
            self.assertIn('<img src=x>', page.locator('.file-list').inner_text())
            self.assertEqual(page.locator('.selected .filename').inner_text(), 'plot.py')
            self.assertIn('22 kB', page.locator('.selected').inner_text())
        with self.ubuntu('files', '--text', json.dumps(scene), '--frame', 'none') as page:
            self.assertFalse(page.locator('.toolbar,.sidebar').count())
            self.assertEqual(page.locator('.icons .selected .filename').inner_text(), 'tmp')
        with self.ubuntu('files', '--text', '{"files":[]}') as page:
            self.assertTrue(page.locator('.empty-folder').is_visible())
            self.assertFalse(page.locator('.file').count())

    def test_settings_regions_and_localization(self):
        with self.ubuntu('settings', '--locale', 'en-US', '--node', 'OS Name') as page:
            self.assertEqual(page.locator('.current').inner_text(), 'About')
            self.assertEqual(page.locator('.selected .value').inner_text(), 'Ubuntu 22.04.5 LTS')
        data = json.dumps({'panel': 'network', 'settings': [{'name': '网卡', 'value': '有线连接 1'}]})
        args = ('--text', data, '--node', '网卡', '--width', '800')
        with self.ubuntu('settings', *args) as page:
            self.assertEqual(page.locator('.current').inner_text(), '网络')
            self.assertEqual(page.locator('.selected .value').inner_text(), '有线连接 1')
        plan = self.plan('--app', 'ubuntu', '--view', 'settings', *args, '--region', 'settings-panel',
                         '--annotations', '[{"target":"selected-setting","color":"#ee0011"}]')
        template = plan.spec.template
        with self.gui.image(template, template.configure(plan), 1, request=plan.request) as image:
            self.assertLess(image.width, plan.width)
            self.assertIn((238, 0, 17), {rgb for _, rgb in image.convert('RGB').getcolors(100000)})

    def test_compact_workspaces_and_tab_region(self):
        for view, selected in [('files', '下载'), ('settings', '内存')]:
            with self.subTest(view=view), self.ubuntu(view, '--frame', 'workspace', '--width', '480',
                                                     '--node', selected) as page:
                self.assertTrue(page.locator('.selected').is_visible())
                self.assertTrue(page.locator('.window').evaluate('el => el.scrollWidth === el.clientWidth'))
                self.assertTrue(page.locator('.toolbar').evaluate('el => el.scrollWidth === el.clientWidth'))
        args = ('--app', 'ubuntu', '--view', 'terminal', '--frame', 'session', '--width', '640',
                '--ui-scale', '1.25', '--tabs', 'one,two,three', '--active-tab', '3', '--rows', '2')
        plan = self.plan(*args, '--region', 'tabs', '--annotations', '[{"target":"active-tab"}]')
        template = plan.spec.template
        with self.gui.image(template, template.configure(plan), 1, request=plan.request) as image:
            self.assertLess(image.width, 640)
            self.assertIn((230, 0, 18), {rgb for _, rgb in image.convert('RGB').getcolors(100000)})

    def test_invalid_inputs(self):
        for view, args, reason in [
            ('files', ('--panel', 'about'), 'icons or list'),
            ('files', ('--text', '{"files":["a","a"]}'), 'unique'),
            ('files', ('--text', '{"files":[{"name":"a","src":"test"}]}'), 'unknown field'),
            ('settings', ('--node', 'missing'), 'must match'),
            ('settings', ('--text', '{"settings":[{"name":"a","value":2}]}'), 'requires str'),
            ('terminal', ('--frame', 'session', '--tabs', 'a,,b'), 'nonempty'),
            ('terminal', ('--frame', 'session', '--rows', '513'), '512'),
            ('terminal', ('--frame', 'session', '--os', 'windows'), 'linux'),
        ]:
            with self.subTest(view=view, args=args), self.assertRaisesRegex(ValueError, reason):
                plan = self.plan('--app', 'ubuntu', '--view', view, *args)
                plan.spec.template.configure(plan)

    def test_batch_view_changes_clear_inherited_selection(self):
        defaults = dict(preset='ubuntu', view='files', panel='list', node='draft', text='{"files":["draft"]}')
        items = [dict(view='settings'), dict(text='{"files":[]}'), dict(panel='icons'), dict(view='desktop')]
        data = dict(version=2, defaults=defaults, items=items)
        jobs = batch_items(Path('ubuntu.json'), make_parser(), data=data)
        self.assertEqual([values for _, values, _ in jobs], [
            dict(preset='ubuntu', view='settings'),
            dict(preset='ubuntu', view='files', panel='list', text='{"files":[]}'),
            dict(preset='ubuntu', view='files', panel='icons', text=defaults['text']),
            dict(preset='ubuntu', view='desktop'),
        ])

    def test_version_two_examples(self):
        path = Path(__file__).resolve().parents[1] / 'examples' / 'ubuntu.json'
        requests = manifest_requests(path, make_parser())
        plans = [next(make_plans(req)) for req in requests]
        self.assertEqual({p.spec.view for p in plans}, {'desktop', 'files', 'settings', 'terminal'})
        self.assertEqual({p.frame for p in plans if p.spec.view == 'terminal'}, {'session', 'workspace'})
        for plan in plans:
            self.assertEqual(plan.output.parent, path.parent)
            self.assertTrue(plan.output.match('ubuntu-*.png'))
            self.assertEqual(plan.spec.template.configure(plan)['view'], plan.spec.view)
