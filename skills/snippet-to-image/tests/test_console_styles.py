import unittest

from scripts.console_styles import style_console
from scripts.parsers import parse_lines
from scripts.presets import PRESETS


class ConsoleStyleTests(unittest.TestCase):
    def colors(self, preset, rows):
        parsed = parse_lines('\n'.join(rows), PRESETS[preset])
        lines = style_console(parsed, preset)
        self.assertEqual([''.join(span.text for span in row) for row in lines], rows)
        return [row[0].fg if row else None for row in lines]

    def test_pycharm_run(self):
        normal, blank, trace, frame, exception, failure, success = self.colors('pycharm', [
            'Error rate: 0%', '', 'Traceback (most recent call last):',
            r'  File "C:\new\实验\main.py", line 2, in <module>',
            'ValueError: bad input', 'Process finished with exit code 1',
            'Process finished with exit code 0',
        ])
        self.assertEqual(normal, PRESETS['pycharm'].foreground)
        self.assertIsNone(blank)
        self.assertEqual(trace, exception)
        self.assertEqual(exception, failure)
        self.assertGreater(failure[0], failure[2])
        self.assertGreater(frame[2], frame[0])
        self.assertNotIn(success, (normal, failure))

    def test_keil_arm_and_c51(self):
        normal, target, warn, err, c51, failed, warnings, clean = self.colors('keil', [
            'compiling main.c...', "Build target 'Target 1'",
            r'.\Src\main.c(8): warning: #177-D: variable "x" was declared but never referenced',
            'main.c(9): error: #65: expected a ";"',
            '*** ERROR C141 IN LINE 10 OF MAIN.C: syntax error near int',
            '"demo.axf" - 2 Error(s), 1 Warning(s).',
            '"demo.axf" - 0 Error(s), 1 Warning(s).',
            '"demo.axf" - 0 Error(s), 0 Warning(s).',
        ])
        self.assertEqual(normal, PRESETS['keil'].foreground)
        self.assertEqual(c51, err)
        self.assertEqual(err, failed)
        self.assertEqual(warn, warnings)
        self.assertEqual(len({normal, target, warn, err, clean}), 5)
        self.assertGreater(clean[1], clean[0])
        self.assertGreater(err[0], err[1])

    def test_embedded_ansi_is_preserved(self):
        for preset, diagnostic in [('keil', 'main.c(1): error: #65'), ('pycharm', 'ValueError: x')]:
            text = f'\x1b[32m{diagnostic}\x1b[0m\n\x1b[1m{diagnostic}\x1b[0m more'
            lines = parse_lines(text, PRESETS[preset], ansi=True)
            self.assertEqual(style_console(lines, preset), parse_lines(text, PRESETS[preset], ansi=True))

    def test_keil_diagnostic_requires_a_separator_or_code(self):
        plain, linker = self.colors('keil', ['Error rate: 1%', 'demo.axf: Error: L6218E: Undefined symbol'])
        self.assertEqual(plain, PRESETS['keil'].foreground)
        self.assertNotEqual(linker, plain)

    def test_unrelated_presets_keep_original_output(self):
        text = 'ValueError: x\n\nProcess finished with exit code 1\nmain.c(1): error: #65'
        for preset in ('devcpp', 'idea', None):
            lines = parse_lines(text, PRESETS[preset or 'cmd'])
            self.assertEqual(style_console(lines, preset), lines)
