import unittest

from scripts.prompts import make_prompt, resolve_os


class PromptTests(unittest.TestCase):
    def test_inference_priority(self):
        cases = [
            ('linux', 'zsh', r'C:\work', 'cmd', 'linux'),
            (None, 'bash', 'd:/work', 'ubuntu', 'windows'),
            (None, None, r'\\server\share', None, 'windows'),
            (None, None, '//server/share', None, 'windows'),
            (None, 'bash', '/Users/alice', 'ubuntu', 'macos'),
            (None, 'zsh', '/home', 'cmd', 'linux'),
            (None, 'bash', '/tmp', 'powershell', 'linux'),
            (None, 'zsh', '~', 'ubuntu', 'macos'),
            (None, 'cmd', None, None, 'windows'),
            (None, 'powershell', None, None, 'windows'),
            (None, None, None, 'powershell', 'windows'),
            (None, None, '/', 'ubuntu', 'linux'),
        ]
        for *args, expected in cases:
            with self.subTest(args=args):
                self.assertEqual(resolve_os(*args), expected)

    def test_ambiguous_inputs(self):
        for path, preset in [(None, None), ('/Users2', 'idea'), ('/homework', 'mysql'), ('~', 'vscode-dark')]:
            with self.subTest(path=path):
                self.assertIsNone(resolve_os(None, None, path, preset))
                with self.assertRaises(ValueError):
                    make_prompt(None, None, None, None, path, 'ls', preset)

    def test_defaults(self):
        for system, preset, expected in [
            ('windows', None, r'PS C:\Users\admin> dir'),
            (None, 'cmd', r'C:\Users\admin>dir'),
            ('linux', None, 'admin@ubuntu:~$ dir'),
            ('macos', None, 'admin@Mac ~ % dir'),
        ]:
            with self.subTest(system=system):
                self.assertEqual(make_prompt(system, None, None, None, None, 'dir', preset), expected)

    def test_custom_paths_and_shells(self):
        cases = [
            ('windows', 'powershell', 'A B', None, None, 'cmd', r'PS C:\Users\A B> ls'),
            (None, 'cmd', None, None, 'D:/My Files', None, r'D:\My Files>ls'),
            (None, None, None, None, r'\\srv\a b', None, r'PS \\srv\a b> ls'),
            (None, None, 'a', 'h', '/home/a/src dir', None, 'a@h:~/src dir$ ls'),
            (None, None, 'a', 'h', '/home/ab', None, 'a@h:/home/ab$ ls'),
            (None, None, 'a', 'h', '/Users/a/', None, 'a@h ~ % ls'),
            ('linux', None, 'root', None, '/root', None, 'root@ubuntu:~# ls'),
            ('macos', None, 'root', None, '/var/root/x', None, 'root@Mac ~/x # ls'),
            ('macos', 'bash', None, None, '/', None, 'admin@Mac:/$ ls'),
            ('linux', 'zsh', None, None, '/tmp', None, 'admin@ubuntu /tmp % ls'),
        ]
        for *args, preset, expected in cases:
            with self.subTest(args=args):
                self.assertEqual(make_prompt(*args, 'ls', preset), expected)

    def test_literal_command(self):
        command = r'  echo "$(whoami)" && echo C:\new\test  '
        self.assertEqual(make_prompt('linux', None, None, None, None, command, None),
                         'admin@ubuntu:~$ ' + command)

    def test_invalid_inputs(self):
        for system, shell, cwd in [
            ('windows', None, '/tmp'), ('linux', None, r'C:\src'),
            ('macos', None, r'\\srv\share'), ('linux', None, '/Users/a'),
            ('macos', None, '/home/a'), ('windows', 'bash', None),
            ('linux', 'cmd', None), ('other', None, None), ('linux', 'other', None),
        ]:
            with self.subTest(system=system, shell=shell, cwd=cwd), self.assertRaises(ValueError):
                make_prompt(system, shell, None, None, cwd, 'ls', None)
        with self.assertRaises(ValueError):
            make_prompt('linux', None, None, None, None, None, None)

    def test_control_characters_in_all_fields(self):
        for index, char in enumerate(['\r', '\n', '\x00', '\x1b', '\t', '\x7f', '\x85']):
            args = ['linux', 'bash', 'admin', 'ubuntu', '~', 'ls', 'ubuntu']
            args[index] += char
            with self.subTest(index=index), self.assertRaises(ValueError):
                make_prompt(*args)
        for char in ('\u2028', '\u2029', '\x9b'):
            with self.assertRaises(ValueError):
                make_prompt('linux', None, None, None, None, 'ls' + char, None)
