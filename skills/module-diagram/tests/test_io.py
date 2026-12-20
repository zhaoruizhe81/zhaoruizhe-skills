"""Focused checks for the module diagram I/O boundary."""

import base64
import errno
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from scripts.diagram_io import _copy_svg, export_diagram, load_tree


SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="8" height="6"><title>图</title></svg>'
PNG = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUB'
    'AScY42YAAAAASUVORK5CYII='
)


class IOCase(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.config = self.root / 'tree.json'
        self.config.write_text('"root"', encoding='utf-8')
        self.output = self.root / '图 # 10%.svg'
        self.png = self.root / '图 # 10%.png'


class LoadTests(IOCase):
    def read(self, tree):
        self.config.write_text(json.dumps(tree), encoding='utf-8-sig')
        return load_tree(self.config)

    def test_bom_preserves_labels_style_and_empty_children(self):
        tree = {'label': '  甲\n\t🛰  ', 'style': {'future': 1},
                'children': ['<&>', {'label': '乙'}, {'label': '丙', 'children': []}]}
        self.assertEqual(self.read(tree), tree)
        self.assertEqual(self.read('single'), 'single')

    @unittest.skipUnless(os.path.exists('/dev/stdin'), 'requires /dev/stdin')
    def test_stdin_pipe(self):
        result = subprocess.run(
            [sys.executable, '-B', '-c',
             'from scripts.diagram_io import load_tree; print(load_tree("/dev/stdin"))'],
            cwd=Path(__file__).resolve().parents[1], input=b'\xef\xbb\xbf"leaf"',
            capture_output=True, check=True,
        )
        self.assertEqual(result.stdout.strip(), b'leaf')

    def test_bad_nodes_identify_field(self):
        cases = [
            (None, ''), (False, ''), ([], ''), ('\u3000 ', ''), ('x\x00', ''),
            ('\ud800', ''), ('a\ufffe', ''), ({}, '.label'), ({'label': 1}, '.label'),
            ({'label': '\n '}, '.label'), ({'label': 'a\x1f'}, '.label'),
            ({'label': 'a', 'children': None}, '.children'),
            ({'label': 'a', 'children': 'child'}, '.children'),
            ({'label': 'a', 'style': {}}, '.style'),
        ]
        for child, field in cases:
            with self.subTest(child=child), self.assertRaises(ValueError) as error:
                self.read({'label': 'root', 'children': ['first', child]})
            self.assertIn('$.children[1]' + field + ':', str(error.exception))
        with self.assertRaisesRegex(ValueError, r'\$\.style:'):
            self.read({'label': 'a', 'style': []})

    def test_unknown_fields_point_to_typo_and_suggest_allowed_keys(self):
        with self.assertRaisesRegex(ValueError, r'^\$\.childen: .*did you mean .children'):
            self.read({'label': 'root', 'childen': ['lost']})
        with self.assertRaisesRegex(ValueError, r'^\$\.children\[0\]\.lable: .*label'):
            self.read({'label': 'root', 'children': [{'lable': 'lost'}]})
        with self.assertRaisesRegex(ValueError, r'^\$\.children\[0\]\.extra: .*label, children'):
            self.read({'label': 'root', 'children': [{'label': 'leaf', 'extra': 1}]})

    def test_depth_boundary_and_parser_overflow(self):
        tree = 'leaf'
        for _ in range(199):
            tree = {'label': 'a', 'children': [tree]}
        self.assertEqual(self.read(tree), tree)
        with self.assertRaisesRegex(ValueError, r'\.children\[0\]: .*200'):
            self.read({'label': 'a', 'children': [tree]})
        self.config.write_text('[' * 3000 + ']' * 3000, encoding='utf-8')
        with self.assertRaisesRegex(ValueError, r'^\$:'):
            load_tree(self.config)

    def test_encoding_and_syntax_errors(self):
        for data in (b'\xff', b'{'):
            self.config.write_bytes(data)
            with self.assertRaisesRegex(ValueError, r'^\$:'):
                load_tree(self.config)


class ExportTests(IOCase):
    def test_svg_only_creates_parents(self):
        dest = self.root / 'dir' / self.output.name
        export_diagram(SVG, self.config, dest)
        self.assertEqual(dest.read_bytes(), SVG.encode())

    def test_existing_aliases_and_new_output_collisions(self):
        link = self.root / 'link'
        link.symlink_to(self.config)
        hard = self.root / 'hard'
        os.link(self.config, hard)
        self.output.write_bytes(b'old')
        os.link(self.output, self.png)
        new = self.root / 'new'
        dangling = self.root / 'dangling'
        dangling.symlink_to(new)
        for svg, png in [(self.config, None), (link, None), (self.output, hard),
                         (self.output, self.png), (new, new), (new, dangling),
                         (new, self.root / 'missing' / '..' / 'new'), (new, new / 'png')]:
            with self.subTest(svg=svg, png=png), self.assertRaises(ValueError):
                export_diagram(SVG, self.config, svg, png)
        self.assertEqual(self.config.read_bytes(), b'"root"')
        self.assertEqual(self.output.read_bytes(), b'old')
        self.assertTrue(link.is_symlink() and dangling.is_symlink())
        self.assertFalse(new.exists())

    def test_font_is_protected_from_both_outputs(self):
        font = self.root / 'font.ttf'
        font.write_bytes(b'original font')
        link = self.root / 'font-link'
        link.symlink_to(font)
        hard = self.root / 'font-hard'
        os.link(font, hard)
        for alias in (font, link, hard, self.root / 'missing' / '..' / font.name):
            for svg, png in ((alias, None), (self.output, alias)):
                with self.subTest(svg=svg, png=png), self.assertRaisesRegex(ValueError, 'font_path'):
                    export_diagram(SVG, self.config, svg, png, font_path=font)
        with self.assertRaisesRegex(ValueError, 'font_path'):
            export_diagram(SVG, self.config, font, font_path=link)
        with self.assertRaisesRegex(ValueError, 'config'):
            export_diagram(SVG, self.config, self.config, font_path=font)
        self.assertFalse(self.output.exists())
        self.assertTrue(link.is_symlink() and hard.samefile(font))
        self.assertEqual(font.read_bytes(), b'original font')
        export_diagram(SVG, self.config, self.output, font_path=font)
        self.assertEqual(self.output.read_bytes(), SVG.encode())

    def test_new_names_follow_local_filesystem_rules(self):
        cairo = Mock()
        cairo.svg2png.return_value = PNG
        for index, (left, right) in enumerate([
            ('Chart', 'chart'), ('caf\u00e9', 'cafe\u0301'),
        ]):
            with self.subTest(names=(left, right)), patch.dict(sys.modules, cairosvg=cairo):
                sample = self.root / left
                sample.touch()
                aliases = (self.root / right).exists()
                sample.unlink()
                before = set(self.root.iterdir())
                parent = self.root / f'new-{index}'
                svg, png = parent / left, parent / right
                if aliases:
                    with self.assertRaisesRegex(ValueError, 'output and png'):
                        export_diagram(SVG, self.config, svg, png)
                    self.assertEqual(set(self.root.iterdir()), before)
                else:
                    export_diagram(SVG, self.config, svg, png)
                    self.assertEqual(svg.read_bytes(), SVG.encode())
                    self.assertEqual(png.read_bytes(), PNG)
                    self.assertEqual(set(self.root.iterdir()), before | {parent})

    def test_cairo_uses_bytes_and_scale(self):
        cairo = Mock()
        cairo.svg2png.return_value = PNG
        target = self.root / 'png dir' / self.png.name
        with patch.dict(sys.modules, cairosvg=cairo):
            export_diagram(SVG, self.config, self.output, target, scale=1.5)
        cairo.svg2png.assert_called_once_with(bytestring=SVG.encode(), scale=1.5)
        self.assertEqual(target.read_bytes(), PNG)

    def test_fallback_uses_stdin_and_argv(self):
        with patch.dict(sys.modules, cairosvg=None), patch('subprocess.run') as run:
            run.return_value.stdout = PNG
            export_diagram(SVG, self.config, self.output, self.png, scale=2)
        run.assert_called_once_with(['rsvg-convert', '-f', 'png', '-z', '2'],
                                    input=SVG.encode(), capture_output=True, check=True)
        self.assertEqual(self.png.read_bytes(), PNG)

    def test_failures_preserve_both_files(self):
        self.output.write_bytes(b'old svg')
        self.png.write_bytes(b'old png')
        cairo = Mock()
        with patch.dict(sys.modules, cairosvg=cairo), patch('subprocess.run') as run:
            cairo.svg2png.side_effect = RuntimeError('bad svg')
            with self.assertRaisesRegex(ValueError, 'CairoSVG.*bad svg'):
                export_diagram(SVG, self.config, self.output, self.png)
            run.assert_not_called()
        with patch.dict(sys.modules, cairosvg=None), patch('subprocess.run') as run:
            run.side_effect = FileNotFoundError('missing')
            with self.assertRaisesRegex(ValueError, 'dependencies.*CairoSVG.*rsvg-convert'):
                export_diagram(SVG, self.config, self.output, self.png)
            run.side_effect = subprocess.CalledProcessError(2, 'rsvg-convert', stderr=b'bad input')
            with self.assertRaisesRegex(ValueError, 'rsvg-convert.*exit 2.*bad input'):
                export_diagram(SVG, self.config, self.output, self.png)
            run.side_effect = None
            for data in (b'', PNG[:-1]):
                run.return_value.stdout = data
                with self.assertRaisesRegex(ValueError, 'incomplete PNG'):
                    export_diagram(SVG, self.config, self.output, self.png)
        self.assertEqual(self.output.read_bytes(), b'old svg')
        self.assertEqual(self.png.read_bytes(), b'old png')

    def test_second_stage_failure_cleans_up_first(self):
        self.output.write_bytes(b'old')
        before = set(self.root.iterdir())
        cairo = Mock()
        cairo.svg2png.return_value = PNG
        first = tempfile.NamedTemporaryFile(dir=self.root, delete=False)
        self.addCleanup(first.close)
        with patch.dict(sys.modules, cairosvg=cairo), patch(
            'tempfile.NamedTemporaryFile', side_effect=[first, OSError('disk full')]
        ), self.assertRaisesRegex(OSError, 'disk full'):
            export_diagram(SVG, self.config, self.output, self.png)
        self.assertEqual(set(self.root.iterdir()), before)
        self.assertEqual(self.output.read_bytes(), b'old')

    def export_with_failures(self, *calls):
        real_replace = os.replace
        cairo = Mock()
        cairo.svg2png.return_value = PNG

        def replace(source, target):
            if mocked.call_count in calls:
                raise OSError(f'replace {mocked.call_count} failed')
            real_replace(source, target)

        with patch.dict(sys.modules, cairosvg=cairo), patch('os.replace', side_effect=replace) as mocked:
            export_diagram(SVG, self.config, self.output, self.png)

    def test_second_replace_failure_restores_original_through_symlink(self):
        original = self.root / 'original.svg'
        original.write_bytes(b'old svg')
        self.output.symlink_to(original)
        self.png.write_bytes(b'old png')
        before = {p: p.stat().st_ino for p in self.root.iterdir()}
        with self.assertRaisesRegex(OSError, 'replace 2 failed'):
            self.export_with_failures(2)
        self.assertTrue(self.output.is_symlink())
        self.assertEqual(self.output.read_bytes(), b'old svg')
        self.assertEqual(self.png.read_bytes(), b'old png')
        self.assertEqual({p: p.stat().st_ino for p in self.root.iterdir()}, before)

    def test_second_replace_failure_removes_new_svg(self):
        self.png.write_bytes(b'old png')
        before = set(self.root.iterdir())
        with patch('os.link') as link, patch('scripts.diagram_io._copy_svg') as copy:
            with self.assertRaisesRegex(OSError, 'replace 2 failed'):
                self.export_with_failures(2)
            link.assert_not_called()
            copy.assert_not_called()
        self.assertEqual(set(self.root.iterdir()), before)
        self.assertEqual(self.png.read_bytes(), b'old png')

    def test_copy_backup_on_unsupported_or_denied_link(self):
        self.output.write_bytes(b'old svg')
        self.png.write_bytes(b'old png')
        before = set(self.root.iterdir())
        for code in (errno.ENOTSUP, errno.EPERM, errno.EACCES):
            with self.subTest(code=code), patch('os.link', side_effect=OSError(code, 'no link')):
                self.export_with_failures()
                self.assertEqual(self.output.read_bytes(), SVG.encode())
                self.assertEqual(self.png.read_bytes(), PNG)
                self.assertEqual(set(self.root.iterdir()), before)

    def test_copy_backup_restores_complete_svg_after_second_replace_failure(self):
        old = b'x' * 1_000_000 + b'tail'
        self.output.write_bytes(old)
        self.png.write_bytes(b'old png')
        before = set(self.root.iterdir())
        with patch('os.link', side_effect=OSError(errno.ENOTSUP, 'no link')):
            with self.assertRaisesRegex(OSError, 'replace 2 failed'):
                self.export_with_failures(2)
        self.assertEqual(self.output.read_bytes(), old)
        self.assertEqual(self.png.read_bytes(), b'old png')
        self.assertEqual(set(self.root.iterdir()), before)

    def test_partial_copy_is_removed_without_publishing(self):
        def fail_copy(source, dest, size):
            dest.write(source.read(3))
            raise OSError(errno.ENOSPC, 'copy interrupted')

        self.output.write_bytes(b'old svg')
        self.png.write_bytes(b'old png')
        before = set(self.root.iterdir())
        with patch('os.link', side_effect=OSError(errno.ENOTSUP, 'no link')), patch(
            'scripts.diagram_io._copy_svg', side_effect=fail_copy
        ), self.assertRaisesRegex(OSError, 'copy interrupted'):
            self.export_with_failures()
        self.assertEqual(self.output.read_bytes(), b'old svg')
        self.assertEqual(self.png.read_bytes(), b'old png')
        self.assertEqual(set(self.root.iterdir()), before)

    def test_backup_collision_preserves_unrelated_file(self):
        def occupied(source, backup):
            backup.write_bytes(b'unrelated')
            raise OSError(errno.ENOTSUP, 'no link')

        self.output.write_bytes(b'old svg')
        before = set(self.root.iterdir())
        with patch('os.link', side_effect=occupied), self.assertRaises(FileExistsError):
            self.export_with_failures()
        other, = set(self.root.iterdir()) - before
        self.assertEqual(other.read_bytes(), b'unrelated')
        self.assertEqual(self.output.read_bytes(), b'old svg')
        self.assertFalse(self.png.exists())

    def test_unrelated_link_error_propagates(self):
        self.output.write_bytes(b'old svg')
        with patch('os.link', side_effect=OSError(errno.EIO, 'link error')):
            with self.assertRaisesRegex(OSError, 'link error'):
                self.export_with_failures()
        self.assertEqual(self.output.read_bytes(), b'old svg')
        self.assertFalse(self.png.exists())

    def test_large_backup_rate_limit_without_large_disk_write(self):
        data = b'x' * 1_000_100
        dest = BytesIO()
        with patch('scripts.diagram_io.time.sleep') as sleep:
            _copy_svg(BytesIO(data), dest, 200_000_000)
        self.assertEqual(dest.getvalue(), data)
        self.assertAlmostEqual(sum(call.args[0] for call in sleep.call_args_list),
                               len(data) / 20_000_000)

    def test_rollback_failure_preserves_backup_and_reports_path(self):
        self.output.write_bytes(b'old svg')
        self.png.write_bytes(b'old png')
        before = set(self.root.iterdir())
        with self.assertRaisesRegex(OSError, 'replace 2 failed.*rollback failed.*replace 3') as error:
            self.export_with_failures(2, 3)
        backup, = set(self.root.iterdir()) - before
        self.assertIn(str(backup.resolve()), str(error.exception))
        self.assertEqual(backup.read_bytes(), b'old svg')
        self.assertEqual(self.output.read_bytes(), SVG.encode())
        self.assertEqual(self.png.read_bytes(), b'old png')

    def test_backup_cleanup_on_first_failure_and_success(self):
        self.output.write_bytes(b'old svg')
        self.png.write_bytes(b'old png')
        before = set(self.root.iterdir())
        with self.assertRaisesRegex(OSError, 'replace 1 failed'):
            self.export_with_failures(1)
        self.assertEqual(set(self.root.iterdir()), before)
        self.assertEqual(self.output.read_bytes(), b'old svg')
        self.assertEqual(self.png.read_bytes(), b'old png')
        self.export_with_failures()
        self.assertEqual(set(self.root.iterdir()), before)
        self.assertEqual(self.output.read_bytes(), SVG.encode())
        self.assertEqual(self.png.read_bytes(), PNG)

    def test_invalid_scale(self):
        for value in (0, -1, float('inf'), float('nan'), True, '2'):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'scale'):
                export_diagram(SVG, self.config, self.output, self.png, value)

    def check_dimensions(self):
        export_diagram(SVG, self.config, self.output, self.png, scale=2)
        self.assertEqual(self.png.read_bytes()[16:24], b'\0\0\0\x10\0\0\0\x0c')

    def test_installed_cairo(self):
        try:
            import cairosvg
        except (ImportError, OSError):
            self.skipTest('CairoSVG unavailable')
        self.check_dimensions()

    @unittest.skipUnless(shutil.which('rsvg-convert'), 'rsvg-convert unavailable')
    def test_installed_rsvg(self):
        with patch.dict(sys.modules, cairosvg=None):
            self.check_dimensions()


if __name__ == '__main__':
    unittest.main()
