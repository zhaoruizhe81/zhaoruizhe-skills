"""Local plugin lifecycle. Every command runs with a private plugin home."""
import contextlib
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts import snip
from scripts.plugins import manager


ENTRY = "def configure(plan, clock=None):\n    return {'text': plan.raw}\n"
HTML = '''<!doctype html><meta charset="utf-8"><div id="workspace"></div>
<script>window.renderWorkspace = data => {document.querySelector('#workspace').textContent=data.text}</script>'''


class PluginHome(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.home = self.root / 'plugin home'
        self.target = self.home / 'plugins/matlab'
        self.state = self.home / 'disabled.json'
        env = patch.dict(os.environ, SNIPPET_PLUGIN_HOME=str(self.home))
        env.start()
        self.addCleanup(env.stop)

    def package(self, name='matlab', *, entry=ENTRY, **fields):
        source = self.root / f'{name} source'
        source.mkdir(exist_ok=True)
        data = dict(id=name, name=name.title(), version='1.0.0', api_version=1, entry='plugin.py',
                    default='main', views=[dict(view='main', options=['width'])])
        data.update(fields)
        (source / 'plugin.json').write_text(json.dumps(data), encoding='utf-8')
        (source / 'plugin.py').write_text(entry, encoding='utf-8')
        (source / 'index.html').write_text(HTML, encoding='utf-8')
        return source

    def archive(self, source, *, prefix='', extra=None):
        path = self.root / 'matlab.zip'
        with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as archive:
            for item in source.iterdir():
                archive.write(item, prefix + item.name)
            for key, value in (extra or {}).items():
                archive.writestr(key, value)
        return path

    def place(self, name, **fields):
        folder = self.home / 'plugins' / name
        folder.parent.mkdir(parents=True, exist_ok=True)
        self.package(name, **fields).rename(folder)
        return folder / 'plugin.json'

    def cli(self, *args, error=False):
        run = subprocess.run([sys.executable, '-B', snip.__file__, 'plugin', *args, '--json'], cwd=self.root,
                             capture_output=True, text=True, timeout=90)
        self.assertEqual(run.returncode, 2 if error else 0, run.stdout + run.stderr)
        data = json.loads(run.stdout)
        self.assertIs(data['ok'], not error)
        if error:
            self.assertTrue(data['error'])
        return data


class Commands(PluginHome):
    def test_builtin_metadata_and_state(self):
        info = self.cli('info', 'keil')
        self.assertTrue(info['builtin'] and info['enabled'] and info['views'])
        self.assertTrue(any(p['id'] == 'keil' for p in self.cli('list')['plugins']))
        self.assertFalse(self.home.exists())
        self.cli('uninstall', 'keil', error=True)
        self.cli('install', self.package('keil'), error=True)
        self.assertFalse(self.cli('disable', 'keil')['enabled'])
        self.assertEqual(json.loads(self.state.read_text()), ['keil'])
        self.cli('test', 'keil', error=True)
        self.assertTrue(self.cli('enable', 'keil')['enabled'])
        self.assertEqual(json.loads(self.state.read_text()), [])
        self.assertEqual(self.cli('check', 'keil')['id'], 'keil')

    def test_zip_directory_upgrade_render_and_uninstall(self):
        source = self.package(entry="print('plugin startup')\n" + ENTRY)
        marker = self.root / 'unexpected-test'
        (source / 'test.py').write_text(f'from pathlib import Path\nPath({str(marker)!r}).touch()')
        archive = self.archive(source, prefix='matlab-1.0/')
        initial = archive.read_bytes()
        installed = self.cli('install', archive)
        self.assertTrue(installed['enabled'])
        self.assertEqual(installed['path'], str(self.target))
        self.assertEqual(archive.read_bytes(), initial)
        self.assertEqual(self.cli('check', 'matlab')['id'], 'matlab')
        rendered = self.cli('test', 'matlab')
        self.assertEqual(rendered['id'], 'matlab')
        self.assertGreater(min(rendered['width'], rendered['height']), 1)
        self.assertFalse(marker.exists())
        self.cli('disable', 'matlab')
        (self.target / 'notes.txt').write_text('private')
        updated = self.cli('install', self.package(version='1.10.0'))
        self.assertFalse(updated['enabled'])
        self.assertEqual((Path(updated['backup']) / 'notes.txt').read_text(), 'private')
        self.cli('install', self.package(version='1.9.0'), error=True)
        self.assertEqual(self.cli('info', 'matlab')['version'], '1.10.0')
        self.cli('enable', 'matlab')
        self.cli('disable', 'matlab')
        result = self.cli('uninstall', 'matlab')
        self.assertTrue((Path(result['backup']) / 'plugin.py').is_file())
        self.assertFalse(self.target.exists())
        self.assertEqual(json.loads(self.state.read_text()), [])
        self.cli('info', 'matlab', error=True)

    def test_runtime_failure_does_not_publish_or_prevent_recovery(self):
        broken = "raise RuntimeError('entry broken')\n"
        self.cli('install', self.package(entry=broken), error=True)
        self.assertFalse(self.target.exists())
        self.cli('install', self.package())
        self.cli('install', self.package(entry=broken, version='2.0.0'), error=True)
        self.assertEqual((self.target / 'plugin.py').read_text(), ENTRY)
        (self.target / 'plugin.py').write_text(broken)
        self.cli('check', 'matlab', error=True)
        self.assertTrue(self.cli('info', 'matlab')['enabled'])
        self.cli('disable', 'matlab')
        before = self.state.read_bytes()
        self.cli('install', self.package(entry=broken, version='2.0.0'), error=True)
        self.assertEqual(self.cli('info', 'matlab')['version'], '1.0.0')
        self.cli('enable', 'matlab', error=True)
        self.assertEqual(self.state.read_bytes(), before)
        self.cli('uninstall', 'matlab')
        self.assertFalse(self.target.exists())

    def test_uninstall_disabled_plugin_with_missing_entry(self):
        self.cli('install', self.package())
        self.cli('disable', 'matlab')
        (self.target / 'plugin.py').unlink()
        self.cli('enable', 'matlab', error=True)
        self.assertFalse(self.cli('info', 'matlab')['enabled'])
        result = self.cli('uninstall', 'matlab')
        self.assertFalse(self.target.exists())
        self.assertTrue((Path(result['backup']) / 'plugin.json').exists())
        self.assertEqual(json.loads(self.state.read_text()), [])

    def test_dependency_and_version_guards(self):
        self.place('unrelated').write_bytes(b'{')
        child = self.package('plots', requires={'matlab': '1.1.0'})
        self.cli('install', child, error=True)
        self.cli('install', self.package())
        self.cli('install', child, error=True)
        self.cli('install', self.package(version='1.1.0'))
        self.cli('install', child)
        self.cli('disable', 'matlab', error=True)
        self.cli('uninstall', 'matlab', error=True)
        self.assertTrue(self.cli('info', 'matlab')['enabled'])
        self.cli('disable', 'plots')
        self.cli('disable', 'matlab')
        self.cli('enable', 'plots', error=True)
        self.cli('enable', 'matlab')
        self.cli('enable', 'plots')
        self.assertEqual(self.cli('check', 'plots')['id'], 'plots')


class Faults(PluginHome):
    def test_list_and_info_distinguish_quarantine_from_disabled(self):
        def text(*args):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(snip.main(['plugin', *args]), 0)
            return output.getvalue()

        self.place('matlab').write_bytes(b'{')
        for status, label, enabled in [('quarantined', '已隔离', True), ('disabled', '禁用', False)]:
            if not enabled:
                self.assertEqual(self.cli('disable', 'matlab')['status'], status)
            rows = {p['id']: p for p in self.cli('list')['plugins']}
            self.assertEqual(rows['keil']['status'], 'active')
            for item in (rows['matlab'], self.cli('info', 'matlab')):
                self.assertEqual((item['status'], item['enabled'], item['stage']), (status, enabled, 'manifest'))
            for output in (text('list'), text('info', 'matlab')):
                self.assertIn(f'matlab  未知版本  外接  {label}', output)
        self.state.write_bytes(b'{')
        report = self.cli('list')
        self.assertNotIn('@state', {p['id'] for p in report['plugins']})
        self.assertIn('@state', {i['id'] for i in report['issues']})
        self.assertIn('全局故障  @state', text('list'))

    def test_repair_and_remove_a_broken_directory_while_another_is_faulty(self):
        manifest = self.place('matlab')
        manifest.write_bytes(b'{')
        self.place('other', default='missing')
        rows = {p['id']: p for p in self.cli('list')['plugins']}
        self.assertEqual(rows['matlab']['stage'], 'manifest')
        self.assertTrue(rows['other']['error'])
        info = self.cli('info', 'matlab')
        self.assertEqual(info['path'], str(self.target))
        self.assertTrue(info['hint'])
        self.cli('check', 'matlab', error=True)
        self.assertFalse(self.cli('disable', 'matlab')['enabled'])
        self.cli('enable', 'matlab', error=True)
        self.cli('install', self.package(aliases=['keil']), error=True)
        self.cli('install', self.package(entry="raise RuntimeError('broken')"), error=True)
        self.assertEqual(manifest.read_bytes(), b'{')
        self.assertEqual(json.loads(self.state.read_text()), ['matlab'])

        fixed = self.cli('install', self.archive(self.package()))
        self.assertFalse(fixed['enabled'])
        self.assertEqual(fixed['status'], 'disabled')
        self.assertEqual((Path(fixed['backup']) / 'plugin.json').read_bytes(), b'{')
        self.assertTrue(self.cli('enable', 'matlab')['enabled'])
        self.assertEqual(self.cli('check', 'matlab')['views'], 1)
        manifest.write_bytes(b'')
        self.cli('disable', 'matlab')
        removed = self.cli('uninstall', 'matlab')
        self.assertEqual((Path(removed['backup']) / 'plugin.json').read_bytes(), b'')
        self.assertFalse(self.target.exists())
        self.assertEqual(json.loads(self.state.read_text()), [])

    def test_check_survives_abrupt_exit_and_keeps_builtin_ownership(self):
        self.place('matlab', entry='import os\nos._exit(17)')
        self.place('broken').write_bytes(b'{')
        self.place('unmet', requires={'broken': '1.0.0'})
        self.place('skipped').write_bytes(b'')
        self.place('zhealthy')
        shadow = self.place('keil', entry="raise RuntimeError('shadow loaded')")
        self.cli('disable', 'skipped')
        self.assertTrue(self.cli('info', 'keil')['builtin'])
        self.assertGreater(self.cli('check', 'keil')['views'], 0)
        self.cli('uninstall', 'keil', error=True)
        self.cli('install', self.package('keil'), error=True)
        self.assertTrue(shadow.is_file())
        result = self.cli('check', error=True)
        self.assertEqual(result['disabled'], ['skipped'])
        faults = {row['id']: row for row in result['checks'] if not row['ok']}
        passed = {row['id'] for row in result['checks'] if row['ok']}
        self.assertEqual(set(faults), {'matlab', 'broken', 'unmet', 'keil'})
        self.assertIn('17', faults['matlab']['error'])
        self.assertEqual(faults['keil']['path'], str(shadow.parent))
        self.assertTrue({'zhealthy', 'keil'} <= passed)
        self.assertTrue(all(name in result['error'] for name in faults))

    def test_missing_manifest_repair_and_probe_writes_are_isolated(self):
        manifest = self.place('matlab')
        manifest.unlink()
        base = self.place('base').with_name('plugin.py')
        entry = ("from pathlib import Path\n"
                 "Path(__file__).with_name('plugin.json').write_text('')\n"
                 "(Path(__file__).parents[1] / 'base/plugin.py').write_text('changed')\n" + ENTRY)
        result = self.cli('install', self.package(entry=entry, requires={'base': '1.0.0'}))
        self.assertEqual(json.loads(manifest.read_text())['id'], 'matlab')
        self.assertEqual(base.read_text(), ENTRY)
        self.assertEqual((Path(result['backup']) / 'plugin.py').read_text(), ENTRY)

    def test_corrupt_disabled_state_blocks_writes_and_keeps_builtin_checks(self):
        installed = self.place('matlab')
        self.state.write_bytes(b'{')
        self.assertEqual(self.cli('check', 'keil')['id'], 'keil')
        self.assertIn('disabled.json', self.cli('check', error=True)['error'])
        for args in (('install', self.package()), ('disable', 'keil'), ('enable', 'matlab'),
                     ('uninstall', 'matlab')):
            with self.subTest(args=args):
                self.assertIn('disabled.json', self.cli(*args, error=True)['error'])
        self.assertEqual(self.state.read_bytes(), b'{')
        self.assertTrue(installed.exists())
        self.assertFalse((self.home / '.plugin-update').exists())

    def test_conflict_cannot_displace_a_healthy_plugin(self):
        self.place('zhealthy', aliases=['shared'])
        self.place('unrelated').write_bytes(b'{')
        conflict = dict(aliases=['shared'], order=-1)
        with patch.object(manager, '_preflight') as probe:
            with self.assertRaises(ValueError):
                manager.install(self.package('alpha', **conflict))
            existing = self.place('alpha')
            upgrade = self.package('alpha', version='2.0.0', **conflict)
            with self.assertRaises(ValueError):
                manager.install(upgrade)
            self.assertEqual(json.loads(existing.read_text())['version'], '1.0.0')
            manager.set_enabled('alpha', False)
            existing.write_bytes((upgrade / 'plugin.json').read_bytes())
            with self.assertRaises(ValueError):
                manager.set_enabled('alpha', True)
            self.assertEqual(json.loads(self.state.read_text()), ['alpha'])
            probe.assert_not_called()

    def test_full_check_reports_timeouts_and_bad_output_in_text_mode(self):
        self.place('timeout')
        self.place('wrong-output')
        broken = self.place('broken')
        broken.write_bytes(b'')

        from scripts.plugins import runtime, worker
        original = runtime._implementation

        def probe(payload, timeout):
            task = json.loads(payload)
            self.assertEqual(task['hook'], 'check')
            self.assertGreater(timeout, 0)
            if task['data']['id'] == 'timeout':
                raise ValueError('插件进程超时')
            raise ValueError('插件进程异常退出或返回无效 JSON')

        def verify(key):
            if key == 'keil':
                raise SystemExit('entry stopped')
            return original(key)

        output = io.StringIO()
        with (patch.object(runtime, '_implementation', verify),
              patch.object(worker, '_exchange', probe), contextlib.redirect_stdout(output)):
            self.assertEqual(snip.main(['plugin', 'info', 'broken']), 0)
            self.assertEqual(snip.main(['plugin', 'check']), 2)
        for text in (str(broken.parent), '超时', '异常退出', 'entry stopped', '检查通过'):
            self.assertIn(text, output.getvalue())


class Probe(PluginHome):
    def test_incomplete_success_report_cannot_publish(self):
        report = subprocess.CompletedProcess([], 0, '{"ok":true,"id":"matlab"}', '')
        with patch.object(subprocess, 'run', return_value=report), self.assertRaises(ValueError):
            manager.install(self.package())
        self.assertFalse(self.target.exists())

    def test_preflight_uses_private_home_and_only_publishes_on_success(self):
        def probe(args, *, cwd, env, **kwargs):
            self.assertIn('-B', args)
            self.assertEqual(args[-5:], [Path(snip.__file__), 'plugin', 'check', 'matlab', '--json'])
            home = Path(env['SNIPPET_PLUGIN_HOME'])
            self.assertEqual(home, cwd)
            self.assertNotEqual(home, self.home)
            self.assertEqual(json.loads((home / 'disabled.json').read_text()), [])
            entry = home / 'plugins/matlab/plugin.py'
            self.assertEqual(entry.read_text(), ENTRY)
            if self.target.exists():
                self.assertFalse(entry.samefile(self.target / 'plugin.py'))
                self.assertEqual(json.loads(self.state.read_text()), ['matlab'])
                entry.write_text('changed by failed probe')
                return subprocess.CompletedProcess(args, 2, '{"ok":false,"error":"failed"}', '')
            return subprocess.CompletedProcess(args, 0, '{"ok":true,"id":"matlab","views":1}', '')

        with patch.object(subprocess, 'run', side_effect=probe):
            manager.install(self.package())
            manager.set_enabled('matlab', False)
            with self.assertRaisesRegex(ValueError, 'failed'):
                manager.set_enabled('matlab', True)
        self.assertEqual((self.target / 'plugin.py').read_text(), ENTRY)
        self.assertEqual(json.loads(self.state.read_text()), ['matlab'])
        self.assertFalse((self.home / '.plugin-update').exists())


class Filesystem(PluginHome):
    """Exercise publication and rollback independently of the registration engine."""
    def setUp(self):
        super().setUp()
        probe = patch.object(manager, '_preflight')
        probe.start()
        self.addCleanup(probe.stop)

    def test_invalid_metadata_never_reaches_the_entry(self):
        for fields in (dict(api_version=2), dict(default='missing'), dict(aliases=['keil']),
                       dict(requires={'missing': '1.0.0'}), dict(requires={'matlab': '1.0.0'}),
                       dict(views=[dict(view='main', options=['undefined_field'])])):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                manager.install(self.package(**fields))
        self.assertFalse(self.target.exists())
        manager._preflight.assert_not_called()

    def test_json_both_positions_and_check_only_enabled(self):
        manager.install(self.archive(self.package()))
        manager.set_enabled('matlab', False)
        calls = []

        def check_plugin(key, *, render, preview):
            self.assertIsNone(preview)
            calls.append((key, render))
            print('plugin output', file=sys.stderr)
            return {'value': 'tested'}

        with patch.dict(sys.modules, {'scripts.plugins.runtime': SimpleNamespace(check_plugin=check_plugin)}):
            for args in (['--json', 'check'], ['test', 'keil', '--json'], ['--json', 'info', 'unknown'],
                         ['install', '--json']):
                out = io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                    code = snip.main(['plugin', *args])
                result = json.loads(out.getvalue())
                self.assertIs(result['ok'], code == 0)
                if 'check' in args:
                    self.assertEqual(result['disabled'], ['matlab'])
                    self.assertTrue(result['checks'])
                if 'test' in args:
                    self.assertEqual(result['value'], 'tested')
        self.assertNotIn(('matlab', False), calls)
        self.assertIn(('keil', False), calls)
        self.assertIn(('keil', True), calls)

    def test_unsafe_zip_names_links_and_size(self):
        source = self.package()
        outside = self.root / 'outside'
        link = zipfile.ZipInfo('link')
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for key in ('../outside', str(outside), 'C:/other', '..\\outside', 'sub/../../outside', 'PLUGIN.py',
                    'x//y', './file', link):
            with self.subTest(key=key), self.assertRaises(ValueError):
                manager.install(self.archive(source, extra={key: 'other'}))
            self.assertFalse(self.target.exists() or outside.exists())
        with patch.object(manager, 'MAX_INPUT_BYTES', 1024), self.assertRaises(ValueError):
            manager.install(self.archive(source, extra={'large': 'x' * 1025}))
        with patch.object(manager, 'MAX_ENTRIES', 2), self.assertRaises(ValueError):
            manager.install(source)
        self.assertFalse((self.home / '.plugin-update').exists())
        manager._preflight.assert_not_called()

    def test_reject_unrelated_targets_special_files_and_links(self):
        source = self.package()
        self.target.mkdir(parents=True)
        private = self.target / 'notes.txt'
        private.write_text('private')
        with self.assertRaises(ValueError):
            manager.install(source)
        with self.assertRaises(ValueError):
            manager.uninstall('matlab')
        self.assertEqual(private.read_text(), 'private')
        other = self.root / 'other'
        self.target.rename(other)
        self.target.symlink_to(other, target_is_directory=True)
        with self.assertRaises(ValueError):
            manager.install(source)
        self.target.unlink()
        link = source / 'link'
        link.symlink_to(other / 'notes.txt')
        with self.assertRaises(ValueError):
            manager.install(source)
        link.unlink()
        if hasattr(os, 'mkfifo'):
            os.mkfifo(link)
            with self.assertRaises(ValueError):
                manager.install(source)
            link.unlink()
        self.state.symlink_to(other / 'notes.txt')
        with self.assertRaises(ValueError):
            manager.set_enabled('keil', False)
        self.assertEqual((other / 'notes.txt').read_text(), 'private')
        self.assertFalse(self.target.exists())

    def test_local_only_overlap_and_busy_writer(self):
        for path in ('https://example.invalid/matlab.zip', '//host/share', self.root, self.home):
            with self.subTest(path=path), self.assertRaises(ValueError):
                manager.install(path)
        source = self.package()
        manager.install(source)
        with self.assertRaises(ValueError):
            manager.install(self.target)
        work = self.home / '.plugin-update'
        work.mkdir()
        (work / 'private').touch()
        with self.assertRaises(ValueError):
            manager.uninstall('matlab')
        self.assertTrue((work / 'private').exists())
        self.assertTrue(self.target.is_dir())

    def test_recheck_the_destination_after_a_long_probe(self):
        def intervene(*_):
            self.target.mkdir(parents=True)

        manager._preflight.side_effect = intervene
        with self.assertRaises(ValueError):
            manager.install(self.package())
        self.assertEqual(list(self.target.iterdir()), [])
        self.target.rmdir()
        manager._preflight.side_effect = None
        manager.install(self.package())
        manifest = self.target / 'plugin.json'
        manager._preflight.side_effect = lambda *_: manifest.write_text('{}')
        with self.assertRaises(ValueError):
            manager.install(self.package(version='2.0.0'))
        self.assertEqual(manifest.read_text(), '{}')

    def test_failed_replace_restores_original_or_keeps_backup(self):
        manager.install(self.package())
        source = self.package(version='2.0.0')
        rename = os.rename
        for rollback_error in (False, True):
            def fail(src, dst):
                if dst == self.target and (src.parent.name == 'plugins' or rollback_error):
                    raise OSError('publish failed')
                rename(src, dst)

            with patch.object(os, 'rename', side_effect=fail), self.assertRaises((ValueError, OSError)) as error:
                manager.install(source)
            if rollback_error:
                original, = (self.home / 'backups').glob('*/matlab')
                self.assertIn(str(original), str(error.exception))
            else:
                original = self.target
            self.assertEqual(json.loads((original / 'plugin.json').read_text())['version'], '1.0.0')
            self.assertFalse((self.home / '.plugin-update').exists())

    def test_failed_state_write_restores_uninstalled_plugin(self):
        manager.install(self.package())
        manager.set_enabled('keil', False)
        manager.set_enabled('matlab', False)
        before = self.state.read_bytes()
        with patch.object(os, 'replace', side_effect=OSError('disk full')), self.assertRaises(OSError):
            manager.uninstall('matlab')
        self.assertEqual(self.state.read_bytes(), before)
        self.assertTrue((self.target / 'plugin.json').is_file())
        manager.uninstall('matlab')
        self.assertEqual(json.loads(self.state.read_text()), ['keil'])


if __name__ == '__main__':
    unittest.main()
