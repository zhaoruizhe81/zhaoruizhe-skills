import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import install


class CliInstallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / "user's home $HOME"
        self.home.mkdir()
        self.source = self.root / 'source'
        for folder in ('scripts', 'agents', 'gui', 'references'):
            (self.source / folder).mkdir(parents=True)
        for name in ('requirements.txt', 'requirements-gui.txt'):
            (self.source / name).touch()
        (self.source / 'SKILL.md').write_text('---\nname: snippet-to-image\n---\n', encoding='utf-8')
        self.entry = self.source / 'scripts/snip.py'
        self.entry.write_text('import json, os, sys\n'
                              'print(json.dumps([sys.executable, os.getcwd(), sys.argv]))\n'
                              'sys.exit(37)\n', encoding='utf-8')
        for modifier in (patch.dict(os.environ, HOME=str(self.home)), patch.object(install, 'ROOT', self.source)):
            modifier.start()
            self.addCleanup(modifier.stop)
        self.target = self.home / '.config/opencode/skills/snippet-to-image'
        self.command = self.home / '.local/bin/snip'

    def call(self, *args, code=0):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            try:
                result = install.main(list(map(str, args)))
            except SystemExit as exc:
                result = exc.code
        self.assertEqual(result, code, output.getvalue())
        return output.getvalue()

    def bundle(self):
        tools = self.source / 'tools'
        tools.mkdir()
        for name in ('verify.py', 'benchmark.py', 'visual_diff.py', 'suites.json', '__init__.py', 'install.py'):
            (tools / name).touch()
        examples = self.source / 'examples'
        (examples / 'creative').mkdir(parents=True)
        for name in ('ide.json', 'creative/source.png', 'creative/extra.jpg', 'test.json', 'output.png'):
            (examples / name).write_bytes(b'sample')
        manifest = self.source / 'references/verification.json'
        manifest.write_text(json.dumps({'inputs': ['ide.json', 'creative/source.png'], 'images': {}}),
                            encoding='utf-8')
        return manifest

    def test_verification_allowlist_upgrade_and_reversible_restore(self):
        self.call('--apply')
        old = install.inventory(self.target)
        self.bundle()
        self.call('--cli', '--apply')
        self.call('--cli', '--check')
        new = install.inventory(self.target)
        self.assertEqual(new.keys() - old.keys(), {
            'references/verification.json', 'tools', 'tools/__init__.py', 'tools/verify.py', 'tools/benchmark.py',
            'tools/visual_diff.py', 'tools/suites.json', 'examples', 'examples/ide.json',
            'examples/creative', 'examples/creative/source.png'})
        backups = self.target.parents[1] / 'snippet-to-image-backups'
        previous, = backups.iterdir()
        self.call('--restore', previous, '--apply')
        self.assertEqual(install.inventory(self.target), old)
        latest, = set(backups.iterdir()) - {previous}
        self.call('--restore', latest, '--apply', '--cli')
        self.assertEqual(install.inventory(self.target), new)
        self.call('--cli', '--check')

    def test_v7_upgrade_removes_retired_scripts_and_can_restore_both_versions(self):
        self.bundle()
        self.call('--cli', '--apply')
        scripts = self.target / 'scripts'
        (scripts / 'snip.py').write_text('import sys\nassert sys.argv[1:] == ["version"]\nprint("snip 7.0.0")\n',
                                         encoding='utf-8')
        for name in ('render_snippet.py', 'plugin.py', 'doctor.py', 'inspect_cli.py'):
            (scripts / name).write_text('# retired\n', encoding='utf-8')
        baseline = self.root / 'v7'
        shutil.copytree(self.target, baseline)
        old = install.inventory(baseline)
        self.call('--cli', '--check', code=1)
        self.assertIn('--expect', self.call('--cli', '--apply', code=2))
        self.call('--cli', '--expect', baseline, '--apply')
        self.call('--cli', '--check')
        self.assertEqual(list(scripts.iterdir()), [scripts / 'snip.py'])
        backups = self.target.parents[1] / 'snippet-to-image-backups'
        previous, = backups.iterdir()
        self.assertEqual(install.inventory(previous / 'original'), old)
        self.call('--cli', '--restore', previous, '--apply')
        self.assertEqual(install.inventory(self.target), old)
        self.assertEqual(subprocess.check_output([self.command, 'version'], text=True), 'snip 7.0.0\n')
        latest, = set(backups.iterdir()) - {previous}
        self.call('--cli', '--restore', latest, '--apply')
        self.call('--cli', '--check')

    def test_incomplete_bundle_remains_optional(self):
        manifest = self.bundle()
        data = manifest.read_bytes()
        manifest.unlink()
        self.call('--apply')
        self.assertFalse((self.target / 'tools').exists())
        self.assertFalse((self.target / 'examples').exists())
        manifest.write_bytes(data)
        (self.source / 'tools/visual_diff.py').unlink()
        self.call('--apply')
        self.assertFalse((self.target / 'tools').exists())
        self.assertFalse((self.target / 'examples').exists())
        (self.source / 'tools/visual_diff.py').touch()
        (self.source / 'tools/__init__.py').unlink()
        self.call('--apply')
        self.call('--check')
        self.assertTrue((self.target / 'tools/verify.py').is_file())
        self.assertTrue((self.target / 'examples/ide.json').is_file())

    def test_unknown_runtime_extras_are_protected_even_with_expect(self):
        self.bundle()
        self.call('--apply')
        for name in ('tools/install.py', 'examples/test.json', 'examples/creative/extra.jpg', 'examples/output.png'):
            with self.subTest(name=name):
                extra = self.target / name
                extra.write_bytes(b'private')
                self.call('--check', code=1)
                with patch.object(install, 'digest', wraps=install.digest) as digest:
                    self.call('--apply', code=2)
                    self.assertNotIn((extra,), [call.args for call in digest.call_args_list])
                baseline = self.root / 'old copy'
                shutil.copytree(self.target, baseline, dirs_exist_ok=True)
                self.call('--expect', baseline, '--apply', code=2)
                self.assertEqual(extra.read_bytes(), b'private')
                extra.unlink()
                (baseline / name).unlink()
        self.call('--check')

    def test_invalid_inputs_and_links_never_leave_the_allowlist(self):
        manifest = self.bundle()
        examples = self.source / 'examples'
        (examples / 'linked').symlink_to(self.source / 'scripts')
        (examples / 'link').symlink_to(self.entry)
        for inputs in (None, 'ide.json', [None], [''], ['../scripts/snip.py'], [str(self.entry)],
                       ['..\\scripts\\snip.py'], ['C:/data'], ['creative/../ide.json'], ['creative//source.png'],
                       ['output.png'], ['missing.json'], ['linked/snip.py'], ['link'], ['creative'],
                       ['creative', 'creative/source.png'], ['creative/source.png', 'creative']):
            with self.subTest(inputs=inputs):
                manifest.write_text(json.dumps({'inputs': inputs}), encoding='utf-8')
                self.call('--cli', '--apply', code=2)
                self.assertFalse(self.target.exists())
                self.assertFalse(self.command.exists())
        manifest.write_text('{"inputs": []}', encoding='utf-8')
        tool = self.source / 'tools/verify.py'
        tool.unlink()
        tool.symlink_to(self.entry)
        self.call('--apply', code=2)
        self.assertFalse(self.target.exists())

    def test_explicit_opt_in_preview_and_install_over_identical_skill(self):
        self.call('--bin-dir', self.root / 'bin', '--apply', code=2)
        self.assertIn(str(self.command), self.call('--cli'))
        self.call('--cli', '--check', code=1)
        self.assertEqual(list(self.home.iterdir()), [])
        self.call('--apply')
        self.call('--check')
        self.call('--cli', '--check', code=1)
        self.assertFalse(self.command.parent.exists())
        self.call('--cli', '--apply')
        self.call('--cli', '--check')
        old = self.command.stat()
        self.call('--cli', '--apply')
        self.assertEqual(self.command.stat().st_ino, old.st_ino)
        self.assertEqual(self.command.stat().st_mtime_ns, old.st_mtime_ns)
        self.assertFalse((self.target.parents[1] / 'snippet-to-image-backups').exists())

    def test_exec_preserves_interpreter_cwd_arguments_and_exit_status(self):
        python = self.root / "python's executable"
        python.symlink_to(sys.executable)
        bin_dir = self.root / 'custom bin'
        with patch.object(sys, 'executable', str(python)):
            self.call('--cli', '--bin-dir', bin_dir, '--apply')
            self.call('--cli', '--bin-dir', bin_dir, '--check')
        self.assertFalse(self.command.exists())
        for args in (['render', '--app', 'mysql', '--frame', 'none', '--text', '', '-o', '图 1.png'],
                     ['batch', '图 1.json'], ['doctor', '--gui'], ['verify', '--report', '"$HOME"'],
                     ['benchmark', '--skill', '*']):
            result = subprocess.run([bin_dir / 'snip', *args], cwd=self.root, capture_output=True, text=True)
            self.assertEqual(result.returncode, 37, result.stderr)
            self.assertEqual(json.loads(result.stdout), [str(python), str(self.root),
                                                        [str(self.target / 'scripts/snip.py'), *args]])
        self.call('--cli', '--bin-dir', bin_dir, '--check', code=1)
        self.call('--cli', '--bin-dir', bin_dir, '--apply')
        self.call('--cli', '--bin-dir', bin_dir, '--check')

    def test_check_detects_permission_or_content_changes_without_writes(self):
        self.call('--cli', '--apply')
        original = self.command.read_bytes()
        self.command.chmod(0o600)
        self.call('--cli', '--check', code=1)
        self.assertFalse(os.access(self.command, os.X_OK))
        self.call('--cli', '--apply')
        self.assertTrue(os.access(self.command, os.X_OK))
        self.command.write_bytes(original + b'# edited\n')
        self.call('--cli', '--check', code=1)
        self.call('--cli')
        self.assertNotEqual(self.command.read_bytes(), original)
        self.call('--cli', '--apply')
        self.assertEqual(self.command.read_bytes(), original)
        self.call('--cli', '--check')

    def test_conflicts_abort_before_skill_update(self):
        self.call('--apply')
        original = install.inventory(self.target)
        self.entry.write_bytes(b'updated')
        self.command.parent.mkdir(parents=True)
        other = self.root / 'unrelated'
        other.write_bytes(b'private')
        for create in (lambda: self.command.write_bytes(b'#!/bin/sh\nexit 1\n'),
                       lambda: self.command.symlink_to(other), lambda: self.command.symlink_to(self.root / 'missing'),
                       lambda: os.link(other, self.command), lambda: os.mkfifo(self.command)):
            create()
            before = self.command.lstat()
            self.call('--cli', '--apply', code=2)
            self.assertEqual(self.command.lstat().st_ino, before.st_ino)
            self.command.unlink()
        self.command.mkdir()
        self.call('--cli', '--apply', code=2)
        self.assertTrue(self.command.is_dir())
        self.assertEqual(other.read_bytes(), b'private')
        self.assertEqual(install.inventory(self.target), original)

    def test_protected_directories_and_other_installations(self):
        link = self.root / 'alias'
        link.symlink_to(self.home)
        other = self.root / 'other'
        other.mkdir()
        (other / 'SKILL.md').touch()
        backups = self.root / 'copies'
        for folder in (self.target / 'scripts', self.source / 'gui', self.target.parent / 'different',
                       other / 'bin', link / 'bin', backups, self.root / 'missing/../bin'):
            with self.subTest(folder=folder):
                self.call('--cli', '--bin-dir', folder, '--backup-dir', backups, '--apply', code=2)
                self.assertFalse((folder / 'snip').exists())
                self.assertFalse(self.target.exists())
        self.call('--cli', '--apply')
        original = self.command.read_bytes()
        self.call('--cli', '--target', self.root / 'second', '--apply', code=2)
        self.assertEqual(self.command.read_bytes(), original)
        self.assertFalse((self.root / 'second').exists())

    def test_missing_entry_and_intervening_edit(self):
        self.entry.unlink()
        for flags in ([], ['--cli']):
            self.assertIn('scripts/snip.py', self.call(*flags, '--apply', code=2))
        self.assertFalse(self.target.exists())
        self.assertFalse(self.command.exists())
        self.entry.touch()
        publish = install.publish

        def edit(*args):
            publish(*args)
            self.command.parent.mkdir(parents=True)
            self.command.write_bytes(b'new unrelated command')

        with patch.object(install, 'publish', side_effect=edit):
            self.call('--cli', '--apply', code=2)
        self.assertEqual(self.command.read_bytes(), b'new unrelated command')
        self.assertEqual(list(self.command.parent.iterdir()), [self.command])


if __name__ == '__main__':
    unittest.main()
