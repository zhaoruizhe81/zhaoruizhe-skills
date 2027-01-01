import contextlib
import io
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import install


class InstallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / 'home'
        self.home.mkdir()
        self.source = self.root / 'development'
        self.config = self.home / '.config/opencode'
        self.target = self.config / 'skills/snippet-to-image'
        self.backups = self.config / 'snippet-to-image-backups'
        self.baseline = self.root / 'old copy'
        self.entry = Path('scripts/snip.py')
        self.write(self.source / 'SKILL.md', b'---\nname: snippet-to-image\n---\n# Test\n')
        for name in ('requirements.txt', 'requirements-gui.txt', 'agents/openai.yaml',
                     'references/manual.md', self.entry, 'scripts/version.py', 'gui/vendor/LICENSE'):
            self.write(self.source / name, b'v1')
        for modifier in (patch.dict(os.environ, HOME=str(self.home)), patch.object(install, 'ROOT', self.source)):
            modifier.start()
            self.addCleanup(modifier.stop)

    @staticmethod
    def write(path, data=b'private'):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def call(self, *args, code=0):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            result = install.main(['--target', str(self.target), *map(str, args)])
        self.assertEqual(result, code, output.getvalue())
        return output.getvalue()

    def prepare_update(self):
        self.call('--apply')
        shutil.copytree(self.target, self.baseline)
        self.write(self.source / self.entry, b'v2')

    def test_standalone_cli_uses_temporary_home_no_dependencies(self):
        tool = self.source / 'tools/install.py'
        tool.parent.mkdir()
        shutil.copy2(install.__file__, tool)

        def cli(*args, code=0):
            result = subprocess.run([sys.executable, '-B', '-S', tool, *args], cwd=self.root,
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, code, result.stderr)
            return result.stdout

        self.assertIn(str(self.target), cli())
        cli('--check', code=1)
        cli('--check', '--apply', code=2)
        cli('--app', code=2)
        self.assertFalse(self.config.exists())
        cli('--apply')
        cli('--check')
        self.assertEqual((self.target / self.entry).read_bytes(), b'v1')
        self.assertFalse(self.backups.exists())

    def test_check_ignores_volatile_bytecode_but_backup_keeps_it(self):
        self.call('--apply')
        caches = {base / 'scripts/__pycache__' for base in (self.source, self.target)}
        for folder in caches:
            self.write(folder / 'version.cpython-314.pyc.12345')
        original = Path.iterdir

        def concurrent_import(folder):
            if folder in caches:
                raise FileNotFoundError('temporary bytecode was renamed')
            return original(folder)

        with patch.object(Path, 'iterdir', concurrent_import):
            self.call('--check')
            self.write(self.target / self.entry, b'changed')
            self.call('--check', code=1)
        self.assertIn('scripts/__pycache__/version.cpython-314.pyc.12345', install.current(self.target))

    def test_release_allowlist_caches_and_idempotence(self):
        for name in ('README.md', 'AGENTS.md', 'output.png', 'tools/install.py', 'tests/test.py',
                     'examples/test.json', 'docs/notes.md', 'scripts/__pycache__/x.pyc',
                     'gui/.DS_Store', 'scripts/t.pyc', 'scripts/.pytest_cache/file'):
            self.write(self.source / name)
        self.target.mkdir(parents=True)
        self.call('--apply')
        self.assertEqual({p.name for p in self.target.iterdir()}, {
            'SKILL.md', 'requirements.txt', 'requirements-gui.txt', 'agents', 'references', 'scripts', 'gui'})
        self.assertEqual({p.name for p in (self.target / 'scripts').iterdir()}, {'snip.py', 'version.py'})
        self.assertEqual({p.name for p in (self.target / 'gui').iterdir()}, {'vendor'})
        cache = self.target / 'scripts/__pycache__/compiled.pyc'
        self.write(cache)
        self.call('--check')
        self.call('--apply')
        self.assertTrue(cache.exists())
        self.assertFalse(self.backups.exists())

    def test_check_detects_bytes_missing_extra_and_empty_directory_without_writes(self):
        self.call('--apply')
        entry = self.target / self.entry
        old = entry.stat()
        self.write(entry, b'v0')
        os.utime(entry, ns=(old.st_atime_ns, old.st_mtime_ns))
        (self.target / 'requirements.txt').unlink()
        self.write(self.target / 'gui/my notes.txt')
        (self.target / 'empty').mkdir()
        before = install.inventory(self.target)
        output = self.call('--check', code=1)
        for name in ('snip.py', 'requirements.txt', 'my notes.txt', 'empty'):
            self.assertIn(name, output)
        self.assertEqual(install.inventory(self.target), before)
        self.assertFalse(self.backups.exists())

    def test_release_preserves_directory_modes_and_times_after_copying_children(self):
        self.write(self.source / 'gui/jupyter/index.html')
        (self.source / 'gui/jupyter/empty').mkdir()
        modes = {'.': 0o750, 'gui': 0o755, 'gui/jupyter': 0o700, 'gui/jupyter/empty': 0o1750}
        for i, (key, mode) in enumerate(modes.items()):
            folder = self.source / key
            folder.chmod(mode)
            stamp = 1_600_000_000_123_456_789 + i * 1_000_000_000
            os.utime(folder, ns=(stamp, stamp))
        self.call('--apply')
        for key, mode in modes.items():
            with self.subTest(directory=key):
                info = (self.target / key).stat()
                self.assertEqual(stat.S_IMODE(info.st_mode), mode & 0o777)
                self.assertEqual(info.st_mtime_ns, (self.source / key).stat().st_mtime_ns)

    def test_update_and_restore_do_not_widen_private_directories(self):
        for key in ('.', 'gui', 'gui/vendor'):
            (self.source / key).chmod(0o755)
        self.prepare_update()
        for key in ('.', 'gui/vendor'):
            (self.target / key).chmod(0o700)
        os.utime(self.target / 'gui', (1_500_000_000, 1_500_000_000))
        self.call('--expect', self.baseline, '--apply')
        backup, = self.backups.iterdir()
        for key in ('.', 'gui/vendor'):
            self.assertEqual(stat.S_IMODE((self.target / key).stat().st_mode), 0o700)
        (self.target / 'gui').chmod(0o700)
        (self.target / 'gui/vendor').chmod(0o755)
        self.call('--check')
        self.call('--restore', backup, '--apply')
        for key in ('.', 'gui', 'gui/vendor'):
            with self.subTest(directory=key):
                info = (self.target / key).stat()
                self.assertEqual(stat.S_IMODE(info.st_mode), 0o700)
                self.assertEqual(info.st_mtime_ns, (backup / 'original' / key).stat().st_mtime_ns)

    def test_empty_private_target_and_staging_root_stay_private(self):
        self.target.mkdir(parents=True, mode=0o700)
        self.source.chmod(0o755)
        copy = shutil.copy2

        def check_stage(src, dst, **kwargs):
            stage = dst.parents[len(src.relative_to(self.source).parts) - 1]
            self.assertEqual(stat.S_IMODE(stage.stat().st_mode), 0o700)
            return copy(src, dst, **kwargs)

        with patch.object(shutil, 'copy2', side_effect=check_stage):
            self.call('--apply')
        self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o700)

    def test_backup_is_independent_outside_discovery_and_restore_is_reversible(self):
        self.prepare_update()
        self.write(self.source / 'gui/new.js')
        self.write(self.target / 'scripts/__pycache__/old.pyc')
        original = install.inventory(self.target)
        self.assertIn(str(self.backups), self.call('--expect', self.baseline))
        self.assertFalse(self.backups.exists())
        output = self.call('--expect', self.baseline, '--apply')
        backup, = self.backups.iterdir()
        self.assertIn(str(backup), output)
        self.assertEqual(install.inventory(backup / 'original'), original)
        self.assertEqual(list(self.target.parent.rglob('SKILL.md')), [self.target / 'SKILL.md'])
        self.call('--check')
        self.call('--restore', backup)
        self.assertEqual((self.target / self.entry).read_bytes(), b'v2')
        self.call('--restore', backup, '--apply')
        self.assertEqual(install.inventory(self.target), install.inventory(self.baseline))
        self.write(self.target / self.entry, b'v3')
        self.assertEqual(install.inventory(backup / 'original'), original)
        latest, = set(self.backups.iterdir()) - {backup}
        self.call('--restore', latest, '--apply')
        self.call('--check')
        self.assertEqual(len(list(self.backups.iterdir())), 3)

    def test_custom_backup_and_tampering(self):
        self.prepare_update()
        directory = self.root / 'custom backups'
        self.call('--apply', '--backup-dir', directory)
        self.assertFalse(self.backups.exists())
        backup, = directory.iterdir()
        self.write(backup / 'original' / self.entry, b'unexpected')
        self.call('--restore', backup, '--apply', code=2)
        self.call('--restore', self.baseline, '--apply', code=2)
        self.write(backup / 'backup.json', b'[]')
        self.call('--restore', backup, '--apply', code=2)
        self.call('--check')

    def test_expect_rejects_new_edits_even_with_matching_size(self):
        self.prepare_update()
        self.write(self.target / self.entry, b'v3')
        self.assertIn('--expect', self.call('--expect', self.baseline, '--apply', code=2))
        self.assertEqual((self.target / self.entry).read_bytes(), b'v3')
        self.assertFalse(self.backups.exists())

    def test_untracked_files_and_confirmed_obsolete_files(self):
        self.prepare_update()
        self.write(self.target / 'scripts/obsolete.py')
        self.call('--apply', code=2)
        self.call('--expect', self.baseline, '--apply', code=2)
        self.write(self.baseline / 'scripts/obsolete.py')
        self.call('--expect', self.baseline, '--apply')
        self.assertFalse((self.target / 'scripts/obsolete.py').exists())
        backup, = self.backups.iterdir()
        self.call('--restore', backup, '--apply')
        self.assertEqual(install.inventory(self.target), install.inventory(self.baseline))
        for root in (self.target, self.baseline):
            self.write(root / 'personal.txt')
        self.call('--expect', self.baseline, '--apply', code=2)
        self.assertTrue((self.target / 'personal.txt').is_file())

    def test_refuses_foreign_or_invalid_targets_and_incomplete_sources(self):
        self.write(self.target / 'SKILL.md', b'---\nname: different\n---\nname: snippet-to-image')
        self.write(self.target / self.entry)
        self.call('--apply', code=2)
        (self.target / 'SKILL.md').unlink()
        self.call('--apply', code=2)
        self.assertEqual((self.target / self.entry).read_bytes(), b'private')
        (self.source / 'requirements-gui.txt').unlink()
        self.call('--target', self.root / 'fresh', '--apply', code=2)
        self.assertFalse((self.root / 'fresh').exists())

    def test_refuses_unsafe_and_overlapping_paths(self):
        self.prepare_update()
        for path in (self.home, self.config, self.source, self.source / 'nested', self.target.parent,
                     self.source / 'SKILL.md', self.root / 'missing/../test'):
            with self.subTest(target=path):
                self.call('--target', path, '--apply', code=2)
        for option, path in (('--backup-dir', self.target / 'backup'), ('--backup-dir', self.target.parent / 'backup'),
                             ('--backup-dir', self.source), ('--restore', self.target), ('--expect', self.target),
                             ('--expect', self.target / 'scripts'), ('--expect', self.target.parent)):
            with self.subTest(option=option, path=path):
                self.call(option, path, '--apply', code=2)
        self.assertEqual(install.inventory(self.target), install.inventory(self.baseline))
        self.assertFalse(self.backups.exists())

    def test_unknown_top_level_is_rejected_before_reading_private_data(self):
        folder = self.target / 'private'
        self.write(folder / 'data')
        digest = install.digest

        def read(path):
            self.assertFalse(path.is_relative_to(self.target))
            return digest(path)

        with patch.object(install, 'digest', side_effect=read):
            self.call('--apply', code=2)

    def test_native_temporary_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'separate'
            self.call('--target', path, '--apply')
            self.call('--target', path, '--check')
            self.assertEqual((path / self.entry).read_bytes(), b'v1')

    def test_refuses_links_at_all_levels_and_special_files(self):
        self.prepare_update()
        link = self.root / 'link'
        link.symlink_to(self.baseline)
        for option, path in (('--target', link), ('--target', link / 'new'), ('--backup-dir', link),
                             ('--expect', link), ('--restore', link)):
            with self.subTest(option=option):
                self.call(option, path, '--apply', code=2)
        for root in (self.source, self.target):
            child = root / 'scripts/link'
            child.symlink_to(self.root / 'absent')
            self.call('--apply', code=2)
            child.unlink()
        os.mkfifo(self.target / 'scripts/fifo')
        self.call('--apply', code=2)
        self.assertFalse(self.backups.exists())

    def test_backup_write_failure_never_moves_target(self):
        self.prepare_update()
        with patch.object(shutil, 'copytree', side_effect=OSError('disk full')):
            self.assertIn('disk full', self.call('--apply', code=2))
        self.assertEqual(install.inventory(self.target), install.inventory(self.baseline))
        self.assertEqual(list(self.backups.iterdir()), [])
        self.assertEqual(list(self.config.glob('.snippet-to-image-*')), [])

    def test_intervening_edit_during_backup_is_preserved(self):
        self.prepare_update()
        save = install.save_backup

        def edit(*args):
            save(*args)
            self.write(self.target / self.entry, b'edited')

        with patch.object(install, 'save_backup', side_effect=edit):
            self.call('--expect', self.baseline, '--apply', code=2)
        self.assertEqual((self.target / self.entry).read_bytes(), b'edited')

    def test_change_between_last_check_and_rename_is_recovered(self):
        self.prepare_update()
        rename = os.rename

        def edit(src, dst):
            if src == self.target:
                self.write(src / self.entry, b'edited just now')
            rename(src, dst)

        with patch.object(os, 'rename', side_effect=edit):
            self.call('--expect', self.baseline, '--apply', code=2)
        self.assertEqual((self.target / self.entry).read_bytes(), b'edited just now')

    def test_failed_switch_recovers_or_keeps_original_if_rollback_fails(self):
        self.prepare_update()
        rename = os.rename
        for fail_rollback in (False, True):
            def fail(src, dst):
                if dst == self.target and (src.name == 'new' or fail_rollback):
                    raise OSError('switch failed')
                rename(src, dst)

            with patch.object(os, 'rename', side_effect=fail):
                output = self.call('--apply', code=2)
            if fail_rollback:
                original, = self.config.glob('.snippet-to-image-*/old')
                self.assertIn(str(original), output)
            else:
                original = self.target
                self.assertEqual(list(self.config.glob('.snippet-to-image-*')), [])
            self.assertEqual(install.inventory(original), install.inventory(self.baseline))


if __name__ == '__main__':
    unittest.main()
