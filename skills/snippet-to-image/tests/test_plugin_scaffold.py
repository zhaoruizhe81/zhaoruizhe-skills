"""Exercise the local developer workflow with an empty or deliberately seeded home."""
import contextlib
import io
import json
import os
import zipfile
from unittest.mock import patch

from PIL import Image

from scripts import snip
from scripts.plugins import manager, scaffold
from test_plugin_manager import ENTRY, PluginHome


class Development(PluginHome):
    def test_registry_manifest_is_reproducible_and_validated_before_writing(self):
        source = self.root / 'plotter'
        self.assertEqual(self.cli('create', 'plotter')['provider'], 'registry')
        path = source / 'plugin.json'
        before = path.read_bytes()
        data = json.loads(before)
        self.assertEqual(data['resources'], ['index.html'])
        self.assertIn('components/font.js', data['component_versions'])
        self.assertFalse(self.cli('manifest', source, '--check')['changed'])
        (source / 'labels.css').write_text('header { color: white }')
        self.assertIn('不一致', self.cli('manifest', source, '--check', error=True)['error'])
        self.assertEqual(path.read_bytes(), before)
        self.assertTrue(self.cli('manifest', source)['changed'])
        data = json.loads(path.read_bytes())
        self.assertIn('labels.css', data['resources'])
        del data['views']
        path.write_text(json.dumps(data))
        self.assertEqual(self.cli('manifest', source)['views'], 1)
        before = path.read_bytes()
        (source / 'plugin.py').write_text('raise RuntimeError("draft is incomplete")')
        self.assertIn('draft is incomplete', self.cli('manifest', source, error=True)['error'])
        self.assertEqual(path.read_bytes(), before)
        self.assertFalse(self.home.exists())

    def test_explicit_configure_and_installed_sources(self):
        source = self.root / 'quick'
        self.cli('create', 'quick', '--provider', 'configure')
        self.assertEqual({p.name for p in source.iterdir()}, {'index.html', 'plugin.py', 'plugin.json'})
        self.assertIn('configure', self.cli('manifest', source, error=True)['error'])
        self.assertEqual(self.cli('validate', source)['views'], 1)
        installed = self.place('sample')
        with self.assertRaisesRegex(ValueError, '安装目录'):
            scaffold.manifest(installed.parent)

    def test_uninstalled_preview_and_zip_roundtrip(self):
        source = self.root / 'matlab'
        self.assertEqual(self.cli('create', 'matlab')['path'], str(source))
        self.assertEqual(self.cli('validate', source)['views'], 1)
        report = self.cli('build', 'matlab')
        preview = self.root / 'matlab-preview.png'
        self.assertEqual(report['output'], str(preview))
        with Image.open(preview) as image:
            self.assertEqual(image.size, (report['width'], report['height']))
            self.assertIsNone(image.getcolors(1))
        archive = self.root / 'matlab.zip'
        self.assertEqual(self.cli('pack', 'matlab')['output'], str(archive))
        self.assertEqual(self.cli('validate', archive)['id'], 'matlab')
        custom = self.root / 'my previews/test.png'
        self.cli('build', archive, '-o', custom)
        self.assertEqual(preview.read_bytes(), custom.read_bytes())
        self.assertFalse(self.home.exists())
        self.assertTrue(self.cli('install', archive)['enabled'])
        self.assertEqual(self.cli('check', 'matlab')['views'], 1)

    def test_create_guards_and_prog(self):
        output = io.StringIO()
        target = self.root / 'custom dir'
        with contextlib.redirect_stdout(output):
            code = snip.main(['plugin', '--json', 'create', 'plot-log', '--output', str(target)])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output.getvalue())['path'], str(target))
        help_text = io.StringIO()
        with contextlib.redirect_stdout(help_text), self.assertRaises(SystemExit) as exit_status:
            snip.main(['plugin', 'build', '--help'])
        self.assertEqual(exit_status.exception.code, 0)
        self.assertIn('snip plugin build', help_text.getvalue())
        self.cli('validate', target)
        (target / 'plugin.py').write_text('private')
        self.cli('create', 'plot-log', '-o', target, error=True)
        self.assertEqual((target / 'plugin.py').read_text(), 'private')
        for key in ('../bad', 'Bad', 'vendor', 'components', 'keil'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                scaffold.create(key, self.root / 'other')
        self.assertFalse((self.root / 'other').exists())

    def test_pack_preserves_assets_and_excludes_generated_files(self):
        source = self.package(entry="from pathlib import Path\nPath(__file__).with_name('generated').touch()\n" + ENTRY)
        for item in ('.git/config', '__pycache__/other.pyc', '.DS_Store', '.pytest_cache/state',
                     'other.tmp', 'matlab-preview.png', 'old.zip', 'assets/说明.txt'):
            path = source / item
            path.parent.mkdir(exist_ok=True)
            path.write_text('data')
        first, second = self.root / 'a.zip', self.root / 'b.zip'
        self.cli('pack', source, '-o', first)
        os.utime(source / 'plugin.json', (1, 1))
        self.cli('pack', source, '-o', second)
        self.assertEqual(first.read_bytes(), second.read_bytes())
        with zipfile.ZipFile(first) as archive:
            self.assertCountEqual(archive.namelist(), ['plugin.json', 'plugin.py', 'index.html', 'assets/说明.txt'])
        self.assertFalse((source / 'generated').exists())
        self.cli('pack', first, '-o', first, error=True)
        self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_validate_disabled_upgrade_without_mutating_dependencies(self):
        self.place('unrelated').write_bytes(b'{')
        self.cli('install', self.package('charts'))
        self.cli('install', self.package(version='1.1.0'))
        self.cli('disable', 'matlab')
        state = self.state.read_bytes()
        self.cli('validate', self.package(), error=True)
        base = self.home / 'plugins/charts/plugin.py'
        entry = "from pathlib import Path\n(Path(__file__).parents[1] / 'charts/plugin.py').write_text('changed')\n"
        source = self.package(entry=entry + ENTRY, version='2.0.0', requires={'charts': '1.0.0'})
        self.assertEqual(self.cli('validate', source)['version'], '2.0.0')
        self.assertEqual(self.state.read_bytes(), state)
        self.assertEqual(base.read_text(), ENTRY)
        self.assertEqual(self.cli('info', 'matlab')['version'], '1.1.0')
        self.cli('disable', 'charts')
        self.assertIn('requires charts', self.cli('validate', source, error=True)['error'])

    def test_repair_preview_ignores_other_faults_but_rejects_conflicts(self):
        manifest = self.place('matlab')
        manifest.write_bytes(b'{')
        self.place('unrelated', requires={'unknown': '1.0.0'})
        self.place('zhealthy', aliases=['shared'])
        self.cli('disable', 'matlab')
        before = self.state.read_bytes()
        source = self.package()
        for command in ('validate', 'pack', 'build'):
            with self.subTest(command=command):
                self.assertEqual(self.cli(command, source)['views'], 1)
        with patch.object(manager, '_preflight') as probe:
            for fields in (dict(aliases=['shared'], order=-1), dict(default='missing')):
                for command in ('validate', 'pack', 'build'):
                    with self.subTest(command=command, fields=fields), self.assertRaises(ValueError):
                        scaffold.prepare(command, self.package(**fields))
            probe.assert_not_called()
        self.assertEqual(manifest.read_bytes(), b'{')
        self.assertEqual(self.state.read_bytes(), before)

    def test_errors_leave_existing_files_alone(self):
        source = self.package(entry="raise RuntimeError('broken entry')")
        self.assertIn('broken entry', self.cli('validate', source, error=True)['error'])
        for action, suffix in (('build', '.png'), ('pack', '.zip')):
            target = self.root / ('result' + suffix)
            target.write_bytes(b'original')
            self.cli(action, source, '-o', target, error=True)
            self.assertEqual(target.read_bytes(), b'original')
            with self.assertRaisesRegex(ValueError, '重叠'):
                scaffold.prepare(action, source, source / target.name)
        self.assertFalse(self.home.exists())

    def test_output_links_cannot_replace_assets(self):
        source = self.package()
        asset = source / 'data.png'
        asset.write_bytes(b'asset')
        link = self.root / 'link.png'
        link.symlink_to(asset)
        hardlink = self.root / 'copy.png'
        os.link(asset, hardlink)
        alias = self.root / 'alias'
        alias.symlink_to(source, target_is_directory=True)
        with patch.object(manager, '_preflight') as preflight:
            for output in (link, hardlink, alias / 'data.png', self.target / 'preview.png'):
                with self.subTest(output=output), self.assertRaises(ValueError):
                    scaffold.prepare('build', source, output)
            preflight.assert_not_called()
        self.assertEqual(asset.read_bytes(), b'asset')

    def test_stage_limits_and_paths_before_probe(self):
        source = self.package()
        archive = self.archive(source, extra={'../outside': 'bad'})
        with patch.object(manager, '_preflight') as preflight:
            for command in ('validate', 'build', 'pack'):
                with self.subTest(command=command), self.assertRaises(ValueError):
                    scaffold.prepare(command, archive, self.root / 'item.zip')
            with patch.object(manager, 'MAX_ENTRIES', 2), self.assertRaisesRegex(ValueError, '超限'):
                scaffold.prepare('validate', source)
            with patch.object(manager, 'MAX_INPUT_BYTES', 8), self.assertRaisesRegex(ValueError, '超限'):
                scaffold.prepare('pack', source, self.root / 'out.zip')
            preflight.assert_not_called()
        self.assertFalse((self.root / 'outside').exists())
