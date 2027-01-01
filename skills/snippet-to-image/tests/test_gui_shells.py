import json
import tempfile
import unittest
from pathlib import Path

from scripts.apps.catalog import DEFAULT_VIEWS, lookup
from scripts.batch import batch_items
from scripts.cli import make_parser
from scripts.commands.render import manifest_requests, read_requests
from scripts.core.plan import make_plans
from scripts.core.request import Request
from workspace_case import WorkspaceCase


class ShellPlans(unittest.TestCase):
    def plan(self, *args):
        req = next(read_requests([*args, '--output', 'unused.png'], make_parser()))
        return next(make_plans(req))

    def test_app_defaults_to_workspace_and_terminal_none_keeps_document(self):
        for preset in ('cmd', 'powershell'):
            with self.subTest(preset=preset):
                self.assertNotIn(preset, DEFAULT_VIEWS)
                args = ('--app', preset, '--command', 'echo hi')
                self.assertEqual(self.plan(*args).frame, 'workspace')
                self.assertIsNone(self.plan(*args, '--frame', 'none').spec.template)
                for frame in (None, 'none'):
                    self.assertIsNone(lookup(preset, 'terminal', frame).template)
                for frame, expected in [('session', 'console'), ('workspace', 'windows-terminal')]:
                    plan = self.plan('--app', preset, '--view', 'terminal', '--frame', frame, '--text', 'ok')
                    self.assertEqual(plan.spec.template.configure(plan)['view'], expected)

    def test_split_requires_windows_terminal_and_second_log(self):
        for extra in [('--focus', 'right'), ('--split', '30'), ('--right-box', '1')]:
            with self.subTest(extra=extra), self.assertRaisesRegex(ValueError, 'right-input'):
                self.plan('--app', 'cmd', '--view', 'windows-terminal', '--command', 'cd', *extra)
        with self.assertRaisesRegex(ValueError, 'right-text'):
            self.plan('--app', 'powershell', '--view', 'console', '--text', 'a', '--right-text', 'b')
        with self.assertRaisesRegex(ValueError, 'active-tab'):
            self.plan('--app', 'cmd', '--view', 'windows-terminal', '--tabs', 'A,B', '--active-tab', '3', '--text', 'a')
        with self.assertRaisesRegex(ValueError, 'current-line'):
            plan = self.plan('--app', 'powershell', '--view', 'ise', '--editor-text', 'x', '--current-line', '2')
            plan.spec.template.configure(plan)

    def test_batch_local_paths_and_independent_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            manifest = base / 'shells.json'
            script = r'Write-Host "C:\new\test"'
            (base / 'demo.ps1').write_text(script, encoding='utf-16')
            (base / 'right.txt').write_text('右侧\r\n', encoding='utf-8')
            (base / 'main.txt').write_text(r'one\ntwo', encoding='utf-8')
            manifest.write_text(json.dumps(dict(version=2, defaults=dict(input='main.txt', decode_escapes=True), items=[
                dict(preset='cmd', view='windows-terminal', right_input='right.txt', output='a.png'),
                dict(preset='powershell', view='ise', editor_input='demo.ps1', output='b.png'),
            ])), encoding='utf-8')
            requests = manifest_requests(manifest, make_parser())
            configs = [plan.spec.template.configure(plan) for req in requests for plan in make_plans(req)]
            self.assertEqual([p['text'] for p in configs[0]['panes']], ['one\ntwo', '右侧\n'])
            self.assertEqual(configs[1]['tabs'], ['demo.ps1'])
            self.assertEqual(''.join(span['text'] for span in configs[1]['code'][0]), script)
            self.assertEqual(configs[1]['panes'][0]['text'], 'one\ntwo')

    def test_batch_frame_switch_preserves_right_log_until_explicitly_cleared(self):
        def plan(**changes):
            defaults = dict(preset='cmd', view='terminal', frame='workspace', text='a', right_text='b', split=40)
            item = dict(frame='session', output='unused.png', **changes)
            data = dict(version=2, defaults=defaults, items=[item])
            _, values, _ = next(batch_items(Path('shells.json'), make_parser(), data=data))
            return next(make_plans(Request.from_values(values)))

        with self.assertRaisesRegex(ValueError, 'right-text'):
            plan()
        self.assertIsNone(plan(right_text=None).request.split)


class ShellWindows(WorkspaceCase, unittest.TestCase):
    def test_classic_profiles_and_prompt(self):
        for preset, color, prefix in [('cmd', 'rgb(0, 0, 0)', 'D:\\Lab>'),
                                      ('powershell', 'rgb(1, 36, 86)', 'PS D:\\Lab> ')]:
            with self.subTest(preset=preset), self.page('--app', preset, '--view', 'console', '--rows', '3',
                    '--command', 'echo <img>', '--cwd', 'D:/Lab', '--text', '10%\r20%') as page:
                screen = page.locator('.shell-console')
                self.assertEqual(screen.evaluate('n=>getComputedStyle(n).backgroundColor'), color)
                self.assertEqual(page.locator('.xterm-rows > div').count(), 3)
                text = page.locator('.xterm-rows').text_content().replace('\xa0', ' ')
                self.assertIn(prefix + 'echo <img>', text)
                self.assertIn('20%', text)
                self.assertNotIn('10%', text)
                self.assertFalse(page.locator('.shell-tabs').count())
                self.assertTrue(page.locator('.shell-scroll').is_visible())

    def test_windows_terminal_split_focus_and_tail(self):
        with self.page('--app', 'cmd', '--view', 'terminal', '--frame', 'workspace', '--width', '760',
                       '--tabs', 'Windows PowerShell,命令提示符,PowerShell 7', '--active-tab', '2', '--focus', 'right',
                       '--text', 'old\nnew\nleft', '--right-text', 'first\nother\nright', '--split', '40', '--rows', '2',
                       '--box', 'left', '--right-box', 'other..right') as page:
            self.assertEqual(page.locator('.shell-tab[aria-selected=true]').text_content(), '命令提示符')
            self.assertEqual(page.locator('.wt-bar .shell-tab').count(), 3)
            self.assertTrue(page.locator('.wt-add svg').is_visible())
            self.assertEqual(page.locator('.shell-tty .mark').count(), 2)
            self.assertTrue(page.locator('.right.focused .xterm.focus').count())
            self.assertAlmostEqual(page.locator('.shell-pane.left').bounding_box()['width'], 758 * .4, delta=1)
            self.assertNotIn('old', page.locator('.left .xterm-rows').text_content())
            self.assertIn('right', page.locator('.right .xterm-rows').text_content())
            self.assertNotIn('first', page.locator('.right .xterm-rows').text_content())

    def test_narrow_terminal_scrolls_to_active_tab_and_none_hides_tabs(self):
        args = ('--app', 'powershell', '--view', 'windows-terminal', '--width', '260', '--text', 'hello',
                '--tabs', 'One,Two,Three,Four,<img>', '--active-tab', '5')
        with self.page(*args) as page:
            tab = page.locator('.shell-tab.active')
            self.assertEqual(tab.text_content(), '<img>')
            rect = tab.bounding_box()
            self.assertGreaterEqual(rect['x'], 0)
            self.assertLessEqual(rect['x'] + rect['width'], page.locator('.wt-add').bounding_box()['x'])
        with self.page(*args, '--frame', 'none') as page:
            self.assertFalse(page.locator('.wt-bar, .shell-scroll').count())
            self.assertEqual(page.locator('.xterm-screen').bounding_box()['y'], 0)

    def test_ise_script_above_recorded_output(self):
        script = '# 演示\n$message = "<img>"\nWrite-Host $message'
        with self.page('--app', 'powershell', '--view', 'ise', '--width', '480', '--locale', 'en-US',
                       '--editor-text', script, '--current-line', '3', '--tabs', 'one.ps1,src\\two.ps1',
                       '--active-tab', '2', '--text', 'saved log', '--rows', '2') as page:
            self.assertEqual(page.locator('.ise-text').all_text_contents(), script.splitlines())
            self.assertEqual(page.locator('.ise-line.current .ise-text').text_content(), 'Write-Host $message')
            self.assertEqual(page.locator('.shell-tab.active').text_content(), 'two.ps1')
            self.assertEqual(page.locator('.ise-ready').text_content(), 'Ready')
            self.assertTrue(page.locator('.ise-toolbar svg').count())
            source = page.locator('.ise-source').bounding_box()
            self.assertGreater(page.locator('.shell-console').bounding_box()['y'], source['y'] + source['height'])
            log = page.locator('.xterm-rows').text_content().replace('\xa0', ' ')
            self.assertIn('saved log', log)
            self.assertNotIn('Write-Host', log)
        with self.page('--app', 'powershell', '--view', 'ise', '--frame', 'none', '--editor-text', script) as page:
            self.assertFalse(page.locator('.ise-menu, .ise-toolbar, .ise-status, .shell-tab, .shell-scroll').count())
            self.assertFalse(page.locator('.xterm-rows').text_content().strip())

    def test_region_and_annotations_follow_zoom(self):
        def render(*args):
            plan = self.plan('--app', 'powershell', '--width', '800', '--ui-scale', '1.25',
                             '--scale', '2', '--text', 'recorded', *args)
            t = plan.spec.template
            return self.gui.image(t, t.configure(plan), plan.request.scale, request=plan.request)

        with render('--view', 'ise', '--editor-text', 'Write-Host hi', '--current-line', '1', '--region', 'editor',
                    '--annotations', '[{"target":"current-line"}]') as image:
            self.assertEqual(image.width, 1600)
            self.assertIn((230, 0, 18), {rgb for _, rgb in image.convert('RGB').getcolors(65536)})
        with render('--view', 'windows-terminal', '--right-text', 'right', '--region', 'right') as image:
            self.assertAlmostEqual(image.width, 798, delta=2)
        with self.assertRaisesRegex(ValueError, 'not visible'):
            render('--view', 'console', '--region', 'tabs')
