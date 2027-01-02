"""Command exits and error records at the embedding boundary."""
import io
import json
import os
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import skipUnless
from unittest.mock import patch

from scripts import snip
from scripts.commands import plugin
from scripts.plugins import PluginRegistry
from scripts.plugins.lifecycle import generation
from test_plugin_manager import PluginHome


class HostErrors(PluginHome):
    def setUp(self):
        super().setUp()
        self.registry = PluginRegistry(self.root / 'embedded')

    def call(self, *args, status=0):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            code = self.registry.run(list(args))
        self.assertEqual(code, status, (out.getvalue(), err.getvalue()))
        self.assertEqual(err.getvalue(), '')
        return out.getvalue()

    def error(self, *args):
        reply = json.loads(self.call(*args, status=2))
        self.assertIs(reply['ok'], False)
        self.assertTrue(reply['error'])
        return reply

    def test_worker_is_not_a_host_command_and_leaves_file_descriptors_intact(self):
        # Use a disposable host and a seekable stdout to catch both truncate() and dup2().
        code = '''import os, sys
from scripts.plugins import PluginRegistry
os.write(1, b'before')
status = PluginRegistry().run(['_plugin_worker'])
os.write(1, b'after')
assert sys.stdin.buffer.read() == b'{}'
raise SystemExit(status)
'''
        with (self.root / 'host.log').open('w+b') as output:
            run = subprocess.run([sys.executable, '-B', '-c', code], cwd=Path(snip.__file__).resolve().parents[1],
                                 input=b'{}', stdout=output, stderr=subprocess.PIPE, timeout=10)
            output.seek(0)
            self.assertEqual(output.read(), b'beforeafter')
        self.assertEqual(run.returncode, 2, run.stderr)
        self.assertIn(b'_plugin_worker', run.stderr)
        self.assertIn('未知命令', self.error('_plugin_worker', '--json')['error'])

    @skipUnless(os.name == 'posix', 'executable Fontconfig fixtures')
    def test_fontconfig_failures_return_json_in_cli_and_host(self):
        output = self.root / 'unused.png'
        for tool in ('fc-match', 'fc-list'):
            folder = self.root / tool
            folder.mkdir()
            binary = folder / tool
            binary.write_text('#!/bin/sh\necho diagnostic >&2\nexit 1\n')
            binary.chmod(0o755)
            search_path = os.pathsep.join((str(folder), os.environ['PATH']))
            cases = [(['doctor', '--json'], 1)]
            if tool == 'fc-match':
                cases.append((['render', '--font', 'FailedFontProbe', '--text', 'x', '-o', str(output), '--json'], 2))
            for args, status in cases:
                with self.subTest(tool=tool, command=args[0]), patch.dict(os.environ, PATH=search_path):
                    run = subprocess.run([sys.executable, '-B', snip.__file__, *args], cwd=self.root,
                                         text=True, capture_output=True, timeout=30)
                    self.assertEqual(run.returncode, status, run.stderr)
                    self.assertEqual(run.stderr, '')
                    for reply in (json.loads(run.stdout), json.loads(self.call(*args, status=status))):
                        self.assertIs(reply['ok'], False)
                        if args[0] == 'doctor':
                            self.assertIn('plugins', reply)
                            message = '\n'.join(reply['errors'])
                        else:
                            self.assertEqual(reply['command'], 'render')
                            message = reply['error']
                        self.assertIn(tool, message)
                        self.assertIn('退出码 1', message)
        self.assertFalse(output.exists())

    def test_doctor_rechecks_fonts_without_discarding_render_caches(self):
        from scripts import fonts

        def doctor(status):
            reply = json.loads(self.call('doctor', '--json', status=status))
            self.assertEqual(reply['ok'], status == 0)
            self.assertIn('plugins', reply)
            return reply

        def render_font():
            return fonts.FontSet('M', None, 16).for_char('M').getname()

        warm = render_font()
        expected = doctor(0)['fonts']
        # Both commands can succeed with no matches. A file can also change at the same path.
        for failure in (patch.object(fonts, '_fontconfig', return_value=''),
                        patch.object(fonts, 'TTFont', side_effect=OSError('font unavailable'))):
            with failure:
                self.assertIn('No usable font found', doctor(1)['errors'])
                self.assertEqual(render_font(), warm)
            self.assertEqual(doctor(0)['fonts'], expected)

    def test_help_returns_to_the_host_and_restores_the_outer_registry(self):
        previous = generation()
        for command in ('plugin check', 'plugin build', 'plugin', 'render', 'batch', 'doctor',
                        'verify', 'benchmark', 'version'):
            with self.subTest(command=command):
                self.assertIn(f'snip {command}', self.call(*command.split(), '--help'))
                self.assertIs(generation(), previous)
        self.assertIn('snip doctor', self.call('doctor', '-h'))
        self.assertTrue(json.loads(self.call('version', '--json'))['ok'])

    def test_unrelated_exits_and_programming_errors_propagate(self):
        previous = generation()
        for failure in (SystemExit(0), SystemExit(7), TypeError('unexpected')):
            with self.subTest(failure=failure), patch.object(plugin, 'run', side_effect=failure):
                with self.assertRaises(type(failure)) as caught:
                    self.registry.run(['plugin', 'check', '--json'])
                self.assertIs(caught.exception, failure)
                self.assertIs(generation(), previous)

    def test_plugin_errors_name_the_selected_operation(self):
        archive = self.root / 'broken.zip'
        archive.write_bytes(b'invalid')
        for args, command in ((['--json'], 'plugin'), (['unknown', '--json'], 'plugin'),
                              (['--json', 'install'], 'install'), (['check', '--bad', '--json'], 'check'),
                              (['info', 'missing', '--json'], 'info'),
                              (['validate', str(archive), '--json'], 'validate')):
            with self.subTest(args=args):
                self.assertEqual(self.error('plugin', *args)['command'], command)
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            self.assertEqual(self.registry.run(['plugin', 'info', '--', '--json']), 2)
        self.assertEqual(out.getvalue(), '')
        self.assertIn('--json', err.getvalue())

    def test_invalid_manifest_values_produce_a_single_located_error(self):
        path = self.root / 'jobs.json'
        for version in ({}, {'version': 2}):
            for key, value in (('preset', ['jy']), ('preset', {}), ('theme', []), ('mode', {}),
                               ('output', 'bad\x00.png'), ('output', 'bad\ud800.png')):
                with self.subTest(version=version, key=key, value=value):
                    item = dict(text='abc', output='abc.png')
                    item[key] = value
                    path.write_text(json.dumps(dict(version, items=[item])), encoding='utf-8')
                    reply = self.error('batch', str(path), '--json')
                    self.assertEqual(reply['command'], 'batch')
                    self.assertRegex(reply['error'], rf'^item 1: .*{key}')
        self.assertFalse((self.root / 'abc.png').exists())

    def test_errors_are_encodable_before_the_single_stdout_write(self):
        for encoding, name in (('ascii', '未识别'), ('utf-8', 'bad\ud800'), ('utf-8', 'bad\udc80')):
            with self.subTest(encoding=encoding, name=name):
                data = io.BytesIO()
                with io.TextIOWrapper(data, encoding=encoding, errors='surrogateescape', write_through=True) as stream:
                    with redirect_stdout(stream):
                        self.assertEqual(self.registry.run([name, '--json']), 2)
                    reply = json.loads(data.getvalue().decode('utf-8'))
                self.assertEqual(reply['command'], name)
                self.assertIn(name, reply['error'])
