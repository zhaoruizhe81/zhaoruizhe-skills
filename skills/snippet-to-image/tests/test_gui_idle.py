import tempfile
import unittest
from pathlib import Path

from workspace_case import WorkspaceCase


IDLE = ('--app', 'python-idle')


class IdleWindows(WorkspaceCase, unittest.TestCase):
    def test_idle_keeps_document_routes_and_adds_framed_variants(self):
        self.assertEqual(self.plan(*IDLE, '--text', 'x = 2').frame, 'workspace')
        self.assertIsNone(self.plan(*IDLE, '--frame', 'none', '--text', 'x = 2').spec.template)
        for view in ('editor', 'terminal'):
            args = (*IDLE, '--view', view, '--text', 'print(2)')
            for frame in ('none', 'session', 'workspace'):
                with self.subTest(view=view, frame=frame):
                    plan = self.plan(*args, '--frame', frame)
                    self.assertEqual(plan.spec.template is None, frame == 'none')
        for view in ('run', 'shell'):
            plan = self.plan(*IDLE, '--view', view, '--text', '2')
            self.assertEqual(plan.spec.template.folder, 'python-idle')
            self.assertNotEqual(plan.frame, 'none')

    def test_idle_editor_classic_colors_and_cursor(self):
        code = 'def greet(name):\n    # 问候\n    print("Hi", name)\n\ngreet("小明")\n'
        with self.page(*IDLE, '--view', 'editor', '--frame', 'session', '--line-numbers',
                       '--current-line', '3', '--text', code) as page:
            self.assertEqual(page.locator('.menubar span').all_text_contents(),
                             ['File', 'Edit', 'Format', 'Run', 'Options', 'Window', 'Help'])
            self.assertFalse(page.locator('.shell, .titlebar, .tabs').count())
            self.assertEqual(page.locator('.line-number').all_text_contents(), list('12345'))
            self.assertEqual(page.locator('.line-text').all_text_contents(), code.splitlines())
            self.assertEqual(page.locator('.current .line-text').text_content(), code.splitlines()[2])
            self.assertEqual(page.locator('.status-bar span').all_text_contents(), ['Ln: 3', 'Col: 21'])
            colors = page.locator('.source span').evaluate_all(
                'spans => spans.map(s => [s.textContent, getComputedStyle(s).color])')
            for token, color in [('def', '255, 119, 0'), ('greet', '0, 0, 255'), ('# 问候', '221, 0, 0'),
                                 ('print', '144, 0, 144'), ('Hi', '0, 170, 0')]:
                self.assertIn([token, f'rgb({color})'], colors)

    def test_idle_shell_prompt_sidebar_and_literal_output(self):
        log = ('Python 3.12.4 on win32\n>>> for i in range(1):\n...     print(i)\n... \n0\n'
               '>>> bad\nTraceback (most recent call last):\n  File "<pyshell#2>", line 1\n'
               'NameError: bad\n>>> ')
        with self.page(*IDLE, '--view', 'shell', '--text', log) as page:
            self.assertEqual(page.locator('.menubar span').all_text_contents(),
                             ['File', 'Edit', 'Shell', 'Debug', 'Options', 'Window', 'Help'])
            self.assertEqual(page.locator('.shell-line').all_text_contents(), log.splitlines())
            self.assertEqual(page.locator('.prompt').all_text_contents(), ['>>> ', '... ', '... ', '>>> ', '>>> '])
            self.assertEqual(page.locator('.stdout').evaluate('e => getComputedStyle(e).color'), 'rgb(0, 0, 255)')
            self.assertEqual(page.locator('.stderr').count(), 3)
            self.assertEqual(page.locator('.stderr').first.evaluate('e => getComputedStyle(e).color'), 'rgb(255, 0, 0)')
            self.assertEqual(page.locator('.status-bar span').all_text_contents(), ['Ln: 10', 'Col: 0'])
        with self.page(*IDLE, '--view', 'shell') as page:
            self.assertEqual(page.locator('.console').text_content(), '>>>')

    def test_idle_run_uses_separate_source_and_supplied_results(self):
        module = r'C:\new\test.py'
        code = 'raise RuntimeError("<img src=https://example.invalid/>")'
        log = '结果由调用方提供\n>>> '
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'input.py'
            path.write_text(code, encoding='utf-8')
            with self.page(*IDLE, '--view', 'run', '--editor-input', str(path), '--text', log,
                           '--run-name', module, '--width', '320') as page:
                self.assertEqual(page.locator('.menubar').count(), 2)
                self.assertEqual(page.locator('.status-bar').count(), 2)
                self.assertEqual(page.locator('.source .line-text').text_content(), code)
                self.assertIn('RESTART: ' + module, page.locator('.restart').text_content())
                self.assertEqual(page.locator('.stdout').text_content(), '结果由调用方提供')
                self.assertFalse(page.locator('.stderr').count())

        supplied = f'=== RESTART: {module} ===\n42\n= RESTART: Shell =\n>>> '
        with self.page(*IDLE, '--view', 'run', '--run-name', module, '--text', supplied,
                       '--editor-text', 'print(42)') as page:
            self.assertEqual(page.locator('.restart').count(), 2)
            self.assertEqual(page.locator('.shell-line').all_text_contents(), supplied.splitlines())

    def test_idle_tail_status_and_unframed_display(self):
        with self.page(*IDLE, '--view', 'terminal', '--frame', 'workspace', '--text', 'a\nb\nc\n>>> ',
                       '--rows', '2', '--current-line', '3') as page:
            self.assertEqual(page.locator('.shell-line').all_text_contents(), ['c', '>>> '])
            self.assertEqual(page.locator('.status-bar span').all_text_contents(), ['Ln: 3', 'Col: 1'])
        with self.page(*IDLE, '--view', 'shell', '--frame', 'none', '--command', 'print(12)',
                       '--text', r'C:\new\test.py') as page:
            self.assertFalse(page.locator('.menubar, .scrollbar, .status-bar').count())
            self.assertEqual(page.locator('.shell-line').all_text_contents(), ['>>> print(12)', r'C:\new\test.py'])
        plan = self.plan(*IDLE, '--view', 'run', '--editor-text', 'print(1)', '--current-line', '2')
        with self.assertRaisesRegex(ValueError, 'current-line'):
            plan.spec.template.configure(plan)

    def test_idle_ansi_restart_and_prompt_across_style_changes(self):
        log = '\033[31m= RESTART: Shell =\033[0m\n>\033[32m>> print(1)\033[0m\n1'
        with self.page(*IDLE, '--view', 'run', '--run-name', 'unused.py', '--text', log) as page:
            self.assertEqual(page.locator('.restart').all_text_contents(), ['= RESTART: Shell ='])
            self.assertEqual(page.locator('.prompt').text_content(), '>>> ')
            self.assertEqual(page.locator('.stdin .line-text').text_content(), 'print(1)')
            self.assertEqual(page.locator('.stdin .line-text span').evaluate('s => getComputedStyle(s).color'),
                             'rgb(0, 188, 0)')

    def test_idle_capture_targets_and_markup(self):
        plan = self.plan(*IDLE, '--view', 'run', '--editor-text', 'print(12)', '--text', '12\n>>> ',
                         '--run-name', 'example.py', '--region', 'shell', '--annotations',
                         '[{"target":"restart"},{"target":"prompt"}]')
        template = plan.spec.template
        with self.gui.image(template, template.configure(plan), 1, request=plan.request) as image:
            self.assertEqual(image.width, plan.width)
            self.assertIn((230, 0, 18), {rgb for _, rgb in image.convert('RGB').getcolors(100000)})
